"""Главное окно плеера."""
from __future__ import annotations

import os
import wave

import numpy as np
from PySide6.QtCore import QSettings, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QRadialGradient, QShortcut
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QScrollArea, QSlider, QVBoxLayout, QWidget)

from .. import __version__
from ..audio import Mixer, Output
from ..engine import MOODS, MOODS_GROUP, SHOW, SR
from ..worker import Generator, new_seed
from .widgets import MoodTile, RoundButton, ThinProgress, Visualizer, font

STYLE = """
QWidget { color: #f2f2f7; }
QLabel#muted { color: rgba(255,255,255,0.55); }
QLabel#section { color: rgba(255,255,255,0.5); letter-spacing: 1px; }
QLabel#chip { background: rgba(255,255,255,0.07); border-radius: 9px; padding: 3px 9px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.14); border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.12); border-radius: 2px; }
QSlider::sub-page:horizontal { background: ACCENT; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QListWidget { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.06);
              border-radius: 12px; padding: 4px; outline: none; }
QListWidget::item { padding: 6px 8px; border-radius: 8px; }
QListWidget::item:hover { background: rgba(255,255,255,0.07); }
QListWidget::item:selected { background: rgba(255,255,255,0.12); color: #fff; }
QToolTip { background: #24242e; color: #fff; border: 1px solid #3a3a48; padding: 4px 6px; }
"""


class Backdrop(QWidget):
    """Тёмный фон со световым пятном в цвет настроения."""

    def __init__(self):
        super().__init__()
        self.accent = QColor("#FFB020")

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101016"))
        g = QRadialGradient(self.width() * 0.5, -40, max(self.width(), 420) * 0.95)
        c = QColor(self.accent)
        c.setAlpha(70)
        g.setColorAt(0, c)
        c2 = QColor(self.accent)
        c2.setAlpha(0)
        g.setColorAt(1, c2)
        p.fillRect(self.rect(), g)
        p.end()


def fmt_time(sec: float) -> str:
    sec = max(0, int(sec))
    return f"{sec // 60}:{sec % 60:02d}"


class MainWindow(QMainWindow):
    trackReady = Signal(object)
    trackStarted = Signal(object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Moodbox — музыка по настроению")
        self.settings = QSettings("Moodbox", "Moodbox")
        self.mixer = Mixer()
        self.mixer.volume = float(self.settings.value("volume", 0.8))
        self.mixer.on_track_started = self.trackStarted.emit
        self.out = Output(self.mixer)
        self.gen = Generator()

        self.mood_id = str(self.settings.value("mood", "show"))
        if self.mood_id not in MOODS:
            self.mood_id = "show"
        self.intensity = float(self.settings.value("intensity", 1.0))
        self.epoch = 0             # растёт при смене настроения — старые заказы выбрасываются
        self.prefetching = False   # заказан следующий трек
        self.waiting_jump = False  # ждём трек, на который сразу перейти
        self.track_no = 0
        self.tiles: dict[str, MoodTile] = {}

        self.trackReady.connect(self._on_ready)
        self.trackStarted.connect(self._on_started)
        self._build()
        self._select_mood(self.mood_id, initial=True)

        self.timer = QTimer(self, interval=250, timeout=self._tick)
        self.timer.start()
        self.resize(470, 880)
        self.setMinimumSize(420, 620)

    # ---------------- интерфейс ----------------
    def _build(self):
        root = Backdrop()
        self.backdrop = root
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(12)

        # шапка
        head = QHBoxLayout()
        logo = QLabel("MOODBOX")
        logo.setFont(font(9.5, QFont.Weight.Bold))
        logo.setObjectName("section")
        head.addWidget(logo)
        head.addStretch()
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setFont(font(8.5))
        head.addWidget(self.status)
        lay.addLayout(head)

        # сейчас играет
        now = QHBoxLayout()
        now.setSpacing(12)
        self.np_emoji = QLabel("🎤")
        self.np_emoji.setFont(font(30, emoji=True))
        now.addWidget(self.np_emoji)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.np_title = QLabel("")
        self.np_title.setFont(font(17, QFont.Weight.Bold))
        self.np_sub = QLabel("")
        self.np_sub.setObjectName("muted")
        self.np_sub.setFont(font(9.5))
        col.addWidget(self.np_title)
        col.addWidget(self.np_sub)
        now.addLayout(col, 1)
        lay.addLayout(now)

        self.viz = Visualizer(self.mixer)
        lay.addWidget(self.viz)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_bpm, self.chip_key, self.chip_inst = QLabel(), QLabel(), QLabel()
        for c in (self.chip_bpm, self.chip_key, self.chip_inst):
            c.setObjectName("chip")
            c.setFont(font(8.5))
            chips.addWidget(c)
        chips.addStretch()
        lay.addLayout(chips)

        prog = QHBoxLayout()
        self.t_pos = QLabel("0:00")
        self.t_len = QLabel("∞")
        for lab in (self.t_pos, self.t_len):
            lab.setObjectName("muted")
            lab.setFont(font(8))
        self.progress = ThinProgress()
        prog.addWidget(self.t_pos)
        prog.addWidget(self.progress, 1)
        prog.addWidget(self.t_len)
        lay.addLayout(prog)

        # транспорт
        tr = QHBoxLayout()
        tr.setSpacing(18)
        self.btn_save = RoundButton("save", 44)
        self.btn_save.setToolTip("Сохранить текущий трек в WAV (Ctrl+S)")
        self.btn_play = RoundButton("play", 76, primary=True)
        self.btn_play.setToolTip("Играть / пауза (пробел)")
        self.btn_next = RoundButton("next", 44)
        self.btn_next.setToolTip("Новый случайный трек (N или →)")
        tr.addStretch()
        tr.addWidget(self.btn_save)
        tr.addWidget(self.btn_play)
        tr.addWidget(self.btn_next)
        tr.addStretch()
        lay.addLayout(tr)
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_next.clicked.connect(self.next_track)
        self.btn_save.clicked.connect(self.save_track)

        # громкость и напор
        sliders = QGridLayout()
        sliders.setHorizontalSpacing(10)
        sliders.setVerticalSpacing(6)
        self.vol = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=int(self.mixer.volume * 100))
        self.vol.valueChanged.connect(self._on_volume)
        self.energy = QSlider(Qt.Orientation.Horizontal, minimum=60, maximum=125, value=int(self.intensity * 100))
        self.energy.setToolTip("Насколько активно играет: меньше — тише и без ударных, больше — драйв.\n"
                               "Применяется со следующего трека.")
        self.energy.sliderReleased.connect(self._on_intensity)
        for row, (left, slider, right) in enumerate((("🔈", self.vol, "🔊"), ("🌙", self.energy, "⚡"))):
            a, b = QLabel(left), QLabel(right)
            a.setFont(font(11, emoji=True))
            b.setFont(font(11, emoji=True))
            sliders.addWidget(a, row, 0)
            sliders.addWidget(slider, row, 1)
            sliders.addWidget(b, row, 2)
        lay.addLayout(sliders)

        # настроения (прокрутка)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 4, 4, 4)
        il.setSpacing(8)

        def section(text):
            s = QLabel(text.upper())
            s.setObjectName("section")
            s.setFont(font(8.5, QFont.Weight.DemiBold))
            il.addWidget(s)

        section(SHOW)
        show_row = QHBoxLayout()
        show_row.setSpacing(8)
        for m in MOODS.values():
            if m.group == SHOW:
                t = MoodTile(m, big=True)
                t.clicked.connect(lambda _=False, mid=m.id: self._select_mood(mid))
                self.tiles[m.id] = t
                show_row.addWidget(t)
        il.addLayout(show_row)
        il.addSpacing(6)

        section(MOODS_GROUP)
        grid = QGridLayout()
        grid.setSpacing(8)
        i = 0
        for m in MOODS.values():
            if m.group == MOODS_GROUP:
                t = MoodTile(m)
                t.clicked.connect(lambda _=False, mid=m.id: self._select_mood(mid))
                self.tiles[m.id] = t
                grid.addWidget(t, i // 2, i % 2)
                i += 1
        il.addLayout(grid)
        il.addSpacing(6)

        section("История — двойной клик, чтобы вернуть трек")
        self.history = QListWidget()
        self.history.setFont(font(9))
        self.history.setMinimumHeight(150)
        self.history.itemDoubleClicked.connect(self._replay)
        il.addWidget(self.history)
        il.addStretch()
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        # горячие клавиши
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_N), self, self.next_track)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, self.next_track)
        QShortcut(QKeySequence("Ctrl+S"), self, self.save_track)
        for k, mid in enumerate(list(MOODS)[:9]):
            QShortcut(QKeySequence(str(k + 1)), self, lambda mid=mid: self._select_mood(mid))

        # клавиатура целиком для горячих клавиш: пробел/стрелки не уходят в кнопки и ползунки
        for wdg in root.findChildren(QWidget):
            if isinstance(wdg, (QSlider, MoodTile, RoundButton)):
                wdg.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.setStyleSheet(STYLE)
        self._set_status()

    def _set_status(self, extra: str = ""):
        if not self.out.ok:
            self.status.setText("⚠ нет звука")
            self.status.setToolTip(self.out.error)
            return
        self.status.setText(extra or f"v{__version__}")
        self.status.setToolTip(f"Звук: {self.out.backend} · генерация: {self.gen.kind}")

    def _apply_accent(self, color: str):
        self.backdrop.accent = QColor(color)
        self.backdrop.update()
        self.viz.set_color(color)
        self.btn_play.set_color(color)
        self.progress.set(self.progress.value, color)
        self.setStyleSheet(STYLE.replace("ACCENT", color))

    # ---------------- логика ----------------
    def _select_mood(self, mid: str, initial=False, seed: str | None = None):
        m = MOODS[mid]
        for k, t in self.tiles.items():
            t.setChecked(k == mid)
        self._apply_accent(m.color)
        if initial:
            self.np_emoji.setText(m.emoji)
            self.np_title.setText(m.name)
            self.np_sub.setText("Нажми ▶ — музыка будет играть бесконечно")
            self._set_chips(None)
            return
        if mid == self.mood_id and seed is None and (self.mixer.current() or self.waiting_jump):
            return
        self.mood_id = mid
        self.settings.setValue("mood", mid)
        self.epoch += 1
        self.mixer.clear_pending()
        self.prefetching = False
        if not self.mixer.paused or seed:
            self._request(jump=True, seed=seed)
            if seed and self.mixer.paused:
                self._play(True)
        else:
            self.mixer.reset()  # на паузе: старый трек больше не нужен
            self.np_emoji.setText(m.emoji)
            self.np_title.setText(m.name)
            self.np_sub.setText("Нажми ▶ — музыка будет играть бесконечно")
            self._set_chips(None)

    def _request(self, jump: bool, seed: str | None = None):
        epoch = self.epoch
        seed = seed or new_seed()
        if jump:
            self.waiting_jump = True
            self.np_sub.setText(f"Собираю трек «{MOODS[self.mood_id].name}»…")
        else:
            self.prefetching = True
        fut = self.gen.submit(self.mood_id, seed, self.intensity)
        fut.add_done_callback(lambda f: self.trackReady.emit((epoch, jump, f)))

    def _on_ready(self, payload):
        epoch, jump, fut = payload
        if not jump:
            self.prefetching = False
        if epoch != self.epoch:
            return
        try:
            audio, info = fut.result()
        except Exception as e:  # noqa: BLE001
            self.waiting_jump = False
            self.np_sub.setText(f"Ошибка генерации: {e}")
            return
        if jump or self.waiting_jump:
            self.waiting_jump = False
            self.mixer.jump(audio, info, epoch, fade=1.2 if not self.mixer.paused else 0.02)
        else:
            self.mixer.queue(audio, info, epoch)

    def _on_started(self, info):
        self.track_no += 1
        self.np_emoji.setText(info["emoji"])
        self.np_title.setText(info["name"])
        self.np_sub.setText(f"Трек {self.track_no} · зерно {info['seed']}")
        self._set_chips(info)
        item = QListWidgetItem(f"{info['emoji']}  {info['name']}  ·  {info['seed']}  ·  {info['bpm']} BPM, {info['key']}")
        item.setData(Qt.ItemDataRole.UserRole, info)
        self.history.insertItem(0, item)
        while self.history.count() > 50:
            self.history.takeItem(self.history.count() - 1)

    def _set_chips(self, info):
        if not info:
            m = MOODS[self.mood_id]
            self.chip_bpm.setText(f"{m.bpm[0]}–{m.bpm[1]} BPM")
            self.chip_key.setText(m.hint)
            self.chip_inst.hide()
            return
        self.chip_inst.show()
        self.chip_bpm.setText(f"{info['bpm']} BPM")
        self.chip_key.setText(info["key"])
        lead = f" + {info['lead']}" if info["lead"] != "—" else ""
        self.chip_inst.setText(f"{info['chords']}{lead}")

    def _tick(self):
        v = self.mixer.current()
        if v is not None:
            self.progress.set(v.pos / max(1, len(v.data)))
            self.t_pos.setText(fmt_time(v.pos / SR))
            self.t_len.setText(fmt_time(len(v.data) / SR))
        if not self.mixer.paused and not self.prefetching and not self.waiting_jump and v is not None \
                and self.mixer.needs_more():
            self._request(jump=False)

    def _play(self, on: bool):
        self.mixer.paused = not on
        self.btn_play.set_icon("pause" if on else "play")

    def toggle_play(self):
        if self.mixer.paused:
            self._play(True)
            if self.mixer.current() is None and not self.waiting_jump:
                self._request(jump=True)
        else:
            self._play(False)

    def next_track(self):
        if self.mixer.paused:
            self._play(True)
        with self.mixer.lock:
            nxt = self.mixer.pending.pop(0) if self.mixer.pending else None
            if nxt is not None:
                self.mixer._start(nxt, 1.0)
        if nxt is None and not self.waiting_jump:
            if self.prefetching:
                self.waiting_jump = True  # ближайший готовый трек сразу пойдёт в эфир
                self.np_sub.setText("Сейчас будет новый трек…")
            else:
                self._request(jump=True)

    def _on_volume(self, v):
        self.mixer.volume = v / 100
        self.settings.setValue("volume", self.mixer.volume)

    def _on_intensity(self):
        self.intensity = self.energy.value() / 100
        self.settings.setValue("intensity", self.intensity)
        # заготовленный трек был с прежним напором — закажем новый
        self.epoch += 1
        self.mixer.clear_pending()
        self.prefetching = False
        self._set_status("напор применится со следующего трека")
        QTimer.singleShot(3000, self._set_status)

    def _replay(self, item: QListWidgetItem):
        info = item.data(Qt.ItemDataRole.UserRole)
        if info.get("intensity"):
            self.intensity = info["intensity"]
            self.energy.setValue(int(self.intensity * 100))
        self._select_mood(info["mood"], seed=info["seed"])

    def save_track(self):
        v = self.mixer.current()
        if v is None:
            self._set_status("нечего сохранять — включи музыку")
            QTimer.singleShot(2500, self._set_status)
            return
        info = v.info
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation) or os.path.expanduser("~")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить трек", os.path.join(folder, f"{info['mood']}-{info['seed']}.wav"),
                                              "WAV (*.wav)")
        if not path:
            return
        data = v.data.copy()
        fin, fout = int(0.05 * SR), int(2.5 * SR)
        data[:fin] *= np.linspace(0, 1, fin)[:, None]
        data[-fout:] *= np.linspace(1, 0, fout)[:, None]
        pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        self._set_status(f"сохранено: {os.path.basename(path)}")
        QTimer.singleShot(4000, self._set_status)

    def closeEvent(self, e):  # noqa: N802
        self.mixer.paused = True
        self.out.close()
        self.gen.shutdown()
        super().closeEvent(e)

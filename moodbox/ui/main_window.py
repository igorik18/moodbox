"""The player window."""
from __future__ import annotations

import os

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QRadialGradient, QShortcut
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget)

from .. import __version__, i18n
from ..audio import Mixer, Output
from ..engine import MOODS, MOODS_GROUP, SHOW, SR, words
from ..export import save_midi, save_wav
from ..i18n import inst_name, key_name, mood_hint, mood_name, tr
from ..orders import OrdersClient
from ..worker import Generator, new_seed
from .lineup import LineupDialog, effective_palette
from .orders import OrderPlayer, OrdersDialog, OrdersPanel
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
QPushButton#lang { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.12);
                   border-radius: 9px; padding: 2px 8px; color: rgba(255,255,255,0.8); }
QLineEdit#word { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12);
                 border-radius: 12px; padding: 8px 12px; selection-background-color: ACCENT; }
QLineEdit#word:focus { border: 1px solid ACCENT; }
QPushButton#wordPlay { background: rgba(255,255,255,0.1); border: none; border-radius: 12px; padding: 8px 16px; }
QPushButton#wordPlay:hover { background: rgba(255,255,255,0.18); }
QFrame#orders { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; }
QPushButton#small { background: rgba(255,255,255,0.1); border: none; border-radius: 8px; padding: 4px 10px; }
QPushButton#small:hover { background: rgba(255,255,255,0.2); }
QPushButton#lang:hover { background: rgba(255,255,255,0.14); color: #fff; }
"""


class Backdrop(QWidget):
    """Dark background with a glow in the mood colour."""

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
        self.epoch = 0             # grows on mood change — results of older requests are dropped
        self.prefetching = False   # the next track has been requested
        self.waiting_jump = False  # waiting for a track to switch to right away
        self.word_wait: str | None = None  # the word being composed, if waiting_jump is for one
        self.track_no = 0
        self.tiles: dict[str, MoodTile] = {}

        # music orders from the stream chat
        self.orders_on = str(self.settings.value("orders/on", "true")) == "true"
        self.orders = OrderPlayer(self, OrdersClient(self))
        self.orders.client.failed.connect(self._order_failed)

        self.trackReady.connect(self._on_ready)
        self.trackStarted.connect(self._on_started)
        self._build()
        self._select_mood(self.mood_id, initial=True)

        self.timer = QTimer(self, interval=250, timeout=self._tick)
        self.timer.start()
        self.resize(470, 880)
        self.orders.client.start(str(self.settings.value("orders/token", "")))
        self.setMinimumSize(420, 620)

    # ---------------- interface ----------------
    def _build(self):
        root = Backdrop()
        self.backdrop = root
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(12)

        # header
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
        self.btn_lang = QPushButton()
        self.btn_lang.setObjectName("lang")
        self.btn_lang.setFont(font(8.5, QFont.Weight.DemiBold))
        self.btn_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lang.clicked.connect(self.toggle_lang)
        head.addWidget(self.btn_lang)
        lay.addLayout(head)

        # now playing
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

        # transport
        row = QHBoxLayout()
        row.setSpacing(14)
        self.btn_lineup = RoundButton("lineup", 40)
        self.btn_save = RoundButton("save", 44)
        self.btn_play = RoundButton("play", 76, primary=True)
        self.btn_next = RoundButton("next", 44)
        self.btn_midi = RoundButton("midi", 40)
        row.addStretch()
        for b in (self.btn_lineup, self.btn_save, self.btn_play, self.btn_next, self.btn_midi):
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        lay.addLayout(row)
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_next.clicked.connect(self.next_track)
        self.btn_save.clicked.connect(self.save_track)
        self.btn_midi.clicked.connect(self.save_midi)
        self.btn_lineup.clicked.connect(self.open_lineup)

        # music from a word
        word_row = QHBoxLayout()
        word_row.setSpacing(8)
        self.word = QLineEdit()
        self.word.setObjectName("word")
        self.word.setFont(font(10.5))
        self.word.setMaxLength(words.MAX_WORD)
        self.word.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.word.returnPressed.connect(self.play_word)
        self.btn_word = QPushButton()
        self.btn_word.setObjectName("wordPlay")
        self.btn_word.setFont(font(10, QFont.Weight.DemiBold))
        self.btn_word.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_word.clicked.connect(self.play_word)
        word_row.addWidget(self.word, 1)
        word_row.addWidget(self.btn_word)
        lay.addLayout(word_row)

        # volume and intensity
        sliders = QGridLayout()
        sliders.setHorizontalSpacing(10)
        sliders.setVerticalSpacing(6)
        self.vol = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=int(self.mixer.volume * 100))
        self.vol.valueChanged.connect(self._on_volume)
        self.energy = QSlider(Qt.Orientation.Horizontal, minimum=60, maximum=125, value=int(self.intensity * 100))
        self.energy.sliderReleased.connect(self._on_intensity)
        for row, (left, slider, right) in enumerate((("🔈", self.vol, "🔊"), ("🌙", self.energy, "⚡"))):
            a, b = QLabel(left), QLabel(right)
            a.setFont(font(11, emoji=True))
            b.setFont(font(11, emoji=True))
            sliders.addWidget(a, row, 0)
            sliders.addWidget(slider, row, 1)
            sliders.addWidget(b, row, 2)
        lay.addLayout(sliders)

        # moods (scrolling)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 4, 4, 4)
        il.setSpacing(8)

        self.sections = {}

        def section(key):
            s = QLabel()
            s.setObjectName("section")
            s.setFont(font(8.5, QFont.Weight.DemiBold))
            il.addWidget(s)
            self.sections[key] = s

        section("section_orders")
        self.orders_panel = OrdersPanel(self.orders)
        self.orders_panel.openSettings.connect(self.open_orders)
        self.orders_panel.toggled.connect(self._toggle_orders)
        self.orders_panel.skipped.connect(self.next_track)
        il.addWidget(self.orders_panel)
        il.addSpacing(6)

        section("section_show")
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

        section("section_moods")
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

        section("section_history")
        self.history = QListWidget()
        self.history.setFont(font(9))
        self.history.setMinimumHeight(150)
        self.history.itemDoubleClicked.connect(self._replay)
        il.addWidget(self.history)
        il.addStretch()
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        # hotkeys
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.toggle_play)
        QShortcut(QKeySequence(Qt.Key.Key_N), self, self.next_track)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, self.next_track)
        QShortcut(QKeySequence("Ctrl+S"), self, self.save_track)
        QShortcut(QKeySequence("Ctrl+M"), self, self.save_midi)
        QShortcut(QKeySequence(Qt.Key.Key_I), self, self.open_lineup)
        QShortcut(QKeySequence(Qt.Key.Key_W), self, self._focus_word)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.word, self.word.clearFocus)
        esc.setContext(Qt.ShortcutContext.WidgetShortcut)
        root.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # a click outside the field gives the keys back
        for k, mid in enumerate(list(MOODS)[:9]):
            QShortcut(QKeySequence(str(k + 1)), self, lambda mid=mid: self._select_mood(mid))

        # the keyboard belongs to the hotkeys: space/arrows never go to buttons or sliders
        for wdg in root.findChildren(QWidget):
            if isinstance(wdg, (QSlider, MoodTile, RoundButton, QPushButton)):
                wdg.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.setStyleSheet(STYLE)
        self.retranslate()

    def retranslate(self):
        """Put every text in the current language (also used after switching it)."""
        self.setWindowTitle(tr("app_title"))
        self.btn_lang.setText("EN" if i18n.lang() == "en" else "RU")
        self.btn_lang.setToolTip(tr("tip_lang"))
        self.btn_save.setToolTip(tr("tip_save"))
        self.btn_midi.setToolTip(tr("tip_midi"))
        self.btn_play.setToolTip(tr("tip_play"))
        self.btn_next.setToolTip(tr("tip_next"))
        self.btn_lineup.setToolTip(tr("tip_lineup"))
        self.energy.setToolTip(tr("tip_energy"))
        self.word.setPlaceholderText(tr("word_hint"))
        self.word.setToolTip(tr("tip_word"))
        self.btn_word.setText(tr("word_play"))
        self.btn_word.setToolTip(tr("tip_word"))
        for key, lab in self.sections.items():
            lab.setText(tr(key).upper())
        self.orders_panel.refresh()
        for t in self.tiles.values():
            t.retranslate()
        for k in range(self.history.count()):
            item = self.history.item(k)
            item.setText(self._history_text(item.data(Qt.ItemDataRole.UserRole)))
        v = self.mixer.current()
        if v is not None:
            self._show_info(v.info)
        elif hasattr(self, "np_title"):
            self._show_idle()
        self._set_status()

    def toggle_lang(self):
        i18n.set_lang("ru" if i18n.lang() == "en" else "en")
        self.settings.setValue("lang", i18n.lang())
        self.retranslate()

    def _set_status(self, extra: str = ""):
        if not self.out.ok:
            self.status.setText(tr("no_sound"))
            self.status.setToolTip(self.out.error)
            return
        self.status.setText(extra or f"v{__version__}")
        self.status.setToolTip(tr("status_tip", backend=self.out.backend, kind=tr(self.gen.kind)))

    def _flash(self, text: str, ms: int = 3000):
        self._set_status(text)
        QTimer.singleShot(ms, self._set_status)

    def _apply_accent(self, color: str):
        self.backdrop.accent = QColor(color)
        self.backdrop.update()
        self.viz.set_color(color)
        self.btn_play.set_color(color)
        self.progress.set(self.progress.value, color)
        self.setStyleSheet(STYLE.replace("ACCENT", color))

    # ---------------- logic ----------------
    def _select_mood(self, mid: str, initial=False, seed: str | None = None,
                     word: str | None = None):
        m = MOODS[mid]
        for k, t in self.tiles.items():
            t.setChecked(k == mid)
        self._apply_accent(m.color)
        if initial:
            self._show_idle()
            return
        if mid == self.mood_id and seed is None and (self.mixer.current() or self.waiting_jump):
            return
        self.mood_id = mid
        self.settings.setValue("mood", mid)
        self.epoch += 1
        self.mixer.clear_pending()
        self.prefetching = False
        self.orders.outdated()
        if self.orders.on_air and not seed:  # a paid order plays to its end, the new mood starts after it
            self._flash(tr("mood_later"))
            return
        if not self.mixer.paused or seed:
            self._request(jump=True, seed=seed, word=word)
            if seed and self.mixer.paused:
                self._play(True)
        else:
            self.waiting_jump = False  # a track still being composed belongs to the old mood
            self.word_wait = None
            self.mixer.reset()  # paused: the old track is not needed any more
            self._show_idle()

    def _request(self, jump: bool, seed: str | None = None, word: str | None = None):
        epoch = self.epoch
        seed = seed or new_seed()
        if jump:
            self.waiting_jump = True
            self.word_wait = word
            self.np_sub.setText(tr("building_word", word=word) if word
                                else tr("building", name=mood_name(self.mood_id)))
        else:
            self.prefetching = True
        fut = self.gen.submit(self.mood_id, seed, self.intensity, effective_palette(self.settings, self.mood_id),
                              word)
        fut.add_done_callback(lambda f: self.trackReady.emit((epoch, jump, f)))

    def play_word(self):
        """Switch to a track composed from the word in the field; random tracks follow it."""
        word = words.clean(self.word.text())
        if not words.normalize(word):
            self._flash(tr("word_empty"))
            return
        self.word.clearFocus()
        self._select_mood(self.mood_id, seed=words.normalize(word), word=word)

    def _focus_word(self):
        self.word.setFocus()
        self.word.selectAll()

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
            self.word_wait = None
            self.np_sub.setText(tr("gen_error", e=e))
            return
        if jump or self.waiting_jump:
            self.waiting_jump = False
            self.word_wait = None
            self.mixer.jump(audio, info, epoch, fade=1.2 if not self.mixer.paused else 0.02)
        else:
            self.mixer.queue(audio, info, epoch)

    def _on_started(self, info):
        self.track_no += 1
        info["no"] = self.track_no
        self._show_info(info)
        item = QListWidgetItem(self._history_text(info))
        item.setData(Qt.ItemDataRole.UserRole, info)
        self.history.insertItem(0, item)
        while self.history.count() > 50:
            self.history.takeItem(self.history.count() - 1)

    @staticmethod
    def _word_text(info) -> str:
        order = info.get("order")
        return (info.get("word") or "") + (f" ({order['user']})" if order else "")

    @staticmethod
    def _history_text(info) -> str:
        return f"{info['emoji']}  {mood_name(info['mood'])}  ·  {MainWindow._word_text(info) or info['seed']}  ·  {info['bpm']} BPM, {key_name(info)}"

    def _show_idle(self):
        m = MOODS[self.mood_id]
        self.np_emoji.setText(m.emoji)
        self.np_title.setText(mood_name(m.id))
        self.np_sub.setText(tr("press_play"))
        self._set_chips(None)

    def _show_info(self, info):
        self.np_emoji.setText(info["emoji"])
        self.np_title.setText(mood_name(info["mood"]))
        no = info.get("no", self.track_no)
        if info.get("order"):
            self.np_sub.setText(tr("track_order", word=info["word"], user=info["order"]["user"]))
            self._set_chips(info)
            return
        self.np_sub.setText(tr("track_word", n=no, word=info["word"]) if info.get("word")
                            else tr("track_n", n=no, seed=info["seed"]))
        self._set_chips(info)

    def _set_chips(self, info):
        if not info:
            m = MOODS[self.mood_id]
            self.chip_bpm.setText(f"{m.bpm[0]}–{m.bpm[1]} BPM")
            self.chip_key.setText(mood_hint(m.id))
            self.chip_inst.hide()
            return
        self.chip_inst.show()
        self.chip_bpm.setText(f"{info['bpm']} BPM")
        self.chip_key.setText(key_name(info))
        lead = f" + {inst_name(info['lead'])}" if info["lead"] else ""
        self.chip_inst.setText(f"{inst_name(info['chords'])}{lead}")
        parts = [(tr("role_chords"), info["chords"]), (tr("role_lead"), info["lead"]), (tr("role_bass"), info["bass"])]
        if info.get("perc"):
            parts.append((tr("role_perc"), info["perc"]))
        tip = "\n".join(f"{role}: {inst_name(i)}" for role, i in parts)
        if info.get("fx"):
            tip += f"\n{tr('role_fx')}: " + ", ".join(inst_name(i) for i in info["fx"])
        self.chip_inst.setToolTip(tip)

    def _tick(self):
        self.orders.tick()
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
        self.orders.tick()  # orders are not accepted while the player is paused
        self.orders_panel.refresh()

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
        if self.orders.skip():
            return
        with self.mixer.lock:
            nxt = self.mixer.pending.pop(0) if self.mixer.pending else None
            if nxt is not None:
                self.mixer._start(nxt, 1.0)
        if nxt is None and not self.waiting_jump:
            if self.prefetching:
                self.waiting_jump = True  # the next finished track goes on air right away
                self.np_sub.setText(tr("coming"))
            else:
                self._request(jump=True)

    def _on_volume(self, v):
        self.mixer.volume = v / 100
        self.settings.setValue("volume", self.mixer.volume)

    def _on_intensity(self):
        self.intensity = self.energy.value() / 100
        self.settings.setValue("intensity", self.intensity)
        # the prepared track used the old intensity — order a new one
        self._drop_prefetch()
        self._flash(tr("intensity_later"))

    def _drop_prefetch(self):
        was_waiting, word = self.waiting_jump, self.word_wait
        self.epoch += 1
        self.mixer.clear_pending()
        self.prefetching = False
        self.waiting_jump = False
        if was_waiting:  # the track being composed is now outdated — compose a fresh one
            self._request(jump=True, word=word)

    # ---------------- chat orders ----------------
    def order_compose(self, order: dict):
        word = order["word"]
        return self.gen.submit(self.mood_id, words.normalize(word), self.intensity,
                               effective_palette(self.settings, self.mood_id), word)

    def order_jump(self, audio, info, fade: float):
        """Cut to an ordered track; whatever was being composed for the air is dropped."""
        self.epoch += 1
        self.prefetching = False
        self.waiting_jump = False
        self.word_wait = None
        self.mixer.jump(audio, info, self.epoch, fade=fade)

    def _toggle_orders(self, on: bool):
        self.orders_on = on
        self.settings.setValue("orders/on", "true" if on else "false")
        self.orders.tick()
        self.orders_panel.refresh()

    def _order_failed(self, action: str):
        self._flash(tr("orders_failed_test" if action == "test" else "orders_failed"), 5000)

    def open_orders(self):
        token = str(self.settings.value("orders/token", ""))
        dlg = OrdersDialog(self.orders, token, MOODS[self.mood_id].color, self)
        if dlg.exec():
            new, cfg = dlg.values()
            if new != token or self.orders.status in ("off", "denied", "replaced"):
                self.settings.setValue("orders/token", new)
                self.orders.client.start(new)
            elif self.orders.status == "online":
                self.orders.client.send("cfg", cfg=cfg)

    def open_lineup(self):
        dlg = LineupDialog(self.settings, self.mood_id, MOODS[self.mood_id].color, self)
        dlg.changed.connect(lambda: (self._drop_prefetch(), self._flash(tr("lineup_later"))))
        dlg.packsChanged.connect(self.gen.packs_changed)
        dlg.exec()

    def _replay(self, item: QListWidgetItem):
        info = item.data(Qt.ItemDataRole.UserRole)
        if info.get("intensity"):
            self.intensity = info["intensity"]
            self.energy.setValue(int(self.intensity * 100))
        self._select_mood(info["mood"], seed=info["seed"], word=info.get("word"))

    def _save_path(self, title: str, ext: str, filt: str):
        v = self.mixer.current()
        if v is None:
            self._flash(tr("nothing_to_save"), 2500)
            return None, None
        info = v.info
        folder = (QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
                  or os.path.expanduser("~"))
        name = "".join(c if c.isalnum() or c in "-_" else "_" for c in info["seed"])  # a word may hold / or ?
        path, _ = QFileDialog.getSaveFileName(self, title, os.path.join(folder, f"{info['mood']}-{name}.{ext}"), filt)
        return (path or None), v

    def save_track(self):
        path, v = self._save_path(tr("save_track"), "wav", "WAV (*.wav)")
        if path:
            save_wav(path, v.data)
            self._flash(tr("saved", name=os.path.basename(path)), 4000)

    def save_midi(self):
        path, v = self._save_path(tr("save_midi"), "mid", "MIDI (*.mid)")
        if path:
            save_midi(path, v.info, names=lambda i: inst_name(i, "en"))
            self._flash(tr("saved", name=os.path.basename(path)), 4000)

    def closeEvent(self, e):  # noqa: N802
        self.mixer.paused = True
        self.orders.client.stop()
        self.out.close()
        self.gen.shutdown()
        super().closeEvent(e)

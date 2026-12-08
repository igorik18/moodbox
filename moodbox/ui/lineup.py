"""The “Instruments” dialog: which instruments a mood may pick, and instrument packs."""
from __future__ import annotations

import json

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLayout, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..engine import MOODS, sampler
from ..engine.composer import default_palette
from ..i18n import inst_name, lang, mood_name, tr
from .widgets import font

RELEASES = "https://github.com/igorik18/moodbox/releases/latest"
ROLES = ("chords", "lead", "bass", "perc", "fx")


# ---------------------------------------------------------------- stored choices

def _load(settings, mood: str) -> dict:
    try:
        return json.loads(str(settings.value(f"lineup/{mood}", "") or "{}"))
    except ValueError:
        return {}


def effective_palette(settings, mood: str) -> dict | None:
    """Defaults minus what the user unticked plus what they added; None when nothing was changed."""
    saved = _load(settings, mood)
    if not saved:
        return None
    pal = default_palette(mood)
    out = {}
    for role in ROLES:
        off = set(saved.get("off", {}).get(role, []))
        add = [i for i in saved.get("add", {}).get(role, []) if i not in pal[role]]
        out[role] = [i for i in pal[role] if i not in off] + add
    return out


def all_for_role(role: str) -> list:
    """Every instrument that can play a role: built-in synths of all moods + all installed pack instruments."""
    ids: list = []
    if role in ("chords", "lead", "bass"):
        for m in MOODS.values():
            for i in getattr(m, role):
                if i is not None and i not in ids:
                    ids.append(i)
    ids += [i for i, inst in sampler.registry().items() if role in inst.roles and i not in ids]
    return ids


# ---------------------------------------------------------------- flow layout

class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):  # noqa: N802
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):  # noqa: N802
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, w):  # noqa: N802
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        s = QSize()
        for it in self.items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _do(self, rect, test):
        x, y, line = rect.x(), rect.y(), 0
        sp = self.spacing()
        for it in self.items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() and line > 0:
                x, y, line = rect.x(), y + line + sp, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + sp
            line = max(line, hint.height())
        return y + line - rect.y()


# ---------------------------------------------------------------- dialog

CHIP_STYLE = """
QPushButton#chip { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10);
                   border-radius: 13px; padding: 4px 11px; color: rgba(255,255,255,0.55); }
QPushButton#chip:hover { background: rgba(255,255,255,0.11); }
QPushButton#chip:checked { background: ACCENT33; border: 1px solid ACCENT; color: #ffffff; }
QPushButton#flat { background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.12);
                   border-radius: 9px; padding: 6px 14px; color: #fff; }
QPushButton#flat:hover { background: rgba(255,255,255,0.15); }
QPushButton#primary { background: ACCENT; border: none; border-radius: 9px; padding: 6px 18px;
                      color: #14141b; font-weight: 600; }
QCheckBox { color: rgba(255,255,255,0.75); }
QDialog { background: #16161e; }
QLabel { color: #f2f2f7; }
QLabel#muted { color: rgba(255,255,255,0.55); }
QLabel#section { color: rgba(255,255,255,0.5); letter-spacing: 1px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.14); border-radius: 4px; min-height: 30px; }
"""


class LineupDialog(QDialog):
    changed = Signal()
    packsChanged = Signal()

    def __init__(self, settings, mood: str, accent: str, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.mood = mood
        self.setWindowTitle(tr("lineup_title", mood=mood_name(mood)))
        self.setMinimumSize(440, 560)
        self.resize(500, 680)
        c = QColor(accent)
        soft = f"rgba({c.red()},{c.green()},{c.blue()},0.22)"
        self.setStyleSheet(CHIP_STYLE.replace("ACCENT33", soft).replace("ACCENT", accent))
        self.chips: dict[str, list[QPushButton]] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        title = QLabel(f"{MOODS[mood].emoji}  {mood_name(mood)}")
        title.setFont(font(15, QFont.Weight.Bold))
        lay.addWidget(title)
        hint = QLabel(tr("lineup_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        hint.setFont(font(9))
        lay.addWidget(hint)

        self.show_all = QCheckBox(tr("show_all"))
        self.show_all.setFont(font(9))
        self.show_all.setChecked(bool(_load(settings, mood).get("add")))
        self.show_all.toggled.connect(self._fill)
        lay.addWidget(self.show_all)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lay.addWidget(self.scroll, 1)

        # packs
        self.packs_label = QLabel()
        self.packs_label.setObjectName("muted")
        self.packs_label.setWordWrap(True)
        self.packs_label.setFont(font(8.5))
        lay.addWidget(self.packs_label)
        row = QHBoxLayout()
        add = QPushButton(tr("add_pack"))
        add.setObjectName("flat")
        add.clicked.connect(self._add_pack)
        get = QPushButton(tr("get_packs"))
        get.setObjectName("flat")
        get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES)))
        row.addWidget(add)
        row.addWidget(get)
        row.addStretch()
        lay.addLayout(row)

        bottom = QHBoxLayout()
        reset = QPushButton(tr("reset"))
        reset.setObjectName("flat")
        reset.clicked.connect(self._reset)
        done = QPushButton(tr("done"))
        done.setObjectName("primary")
        done.setDefault(True)
        done.clicked.connect(self.accept)
        bottom.addWidget(reset)
        bottom.addStretch()
        bottom.addWidget(done)
        lay.addLayout(bottom)

        self._fill()

    # ---------------- content
    def _fill(self):
        self._update_packs()
        pal = default_palette(self.mood)
        eff = effective_palette(self.settings, self.mood) or pal
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 4, 6, 4)
        il.setSpacing(6)
        self.chips = {}
        for role in ROLES:
            ids = list(pal[role])
            if self.show_all.isChecked():
                ids += [i for i in all_for_role(role) if i not in ids]
            ids += [i for i in eff[role] if i not in ids]
            sec = QLabel(tr("role_" + role).upper())
            sec.setObjectName("section")
            sec.setFont(font(8.5, QFont.Weight.DemiBold))
            il.addWidget(sec)
            box = QWidget()
            flow = FlowLayout(box)
            self.chips[role] = []
            if not ids:
                empty = QLabel(tr("empty_role"))
                empty.setObjectName("muted")
                empty.setFont(font(8.5))
                flow.addWidget(empty)
            for iid in ids:
                b = QPushButton(inst_name(iid) if iid is None or "." in iid else "∿ " + inst_name(iid))
                b.setObjectName("chip")
                b.setCheckable(True)
                b.setChecked(iid in eff[role])
                b.setFont(font(9))
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setToolTip(self._source(iid))
                b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                b.setProperty("iid", iid)
                b.toggled.connect(self._save)
                flow.addWidget(b)
                self.chips[role].append(b)
            il.addWidget(box)
            il.addSpacing(6)
        il.addStretch()
        self.scroll.setWidget(inner)

    def _source(self, iid) -> str:
        if iid is None:
            return tr("no_melody")
        if "." not in iid:
            return tr("builtin")
        inst = sampler.registry().get(iid)
        if inst is None:
            return iid
        p = sampler.packs().get(inst.pack, {})
        return (p.get("name") or {}).get(lang(), inst.pack)

    def _update_packs(self):
        ps = sampler.packs()
        if not ps:
            self.packs_label.setText(tr("packs_none"))
        else:
            names = [f"{(p.get('name') or {}).get(lang(), pid)} ({p['count']})" for pid, p in ps.items()]
            self.packs_label.setText(tr("packs_installed", packs=", ".join(names)))

    # ---------------- changes
    def _save(self):
        pal = default_palette(self.mood)
        off, add = {}, {}
        for role, chips in self.chips.items():
            on = [b.property("iid") for b in chips if b.isChecked()]
            off_r = [i for i in pal[role] if i not in on]
            add_r = [i for i in on if i not in pal[role]]
            if off_r:
                off[role] = off_r
            if add_r:
                add[role] = add_r
        if off or add:
            self.settings.setValue(f"lineup/{self.mood}", json.dumps({"off": off, "add": add}))
        else:
            self.settings.remove(f"lineup/{self.mood}")
        self.changed.emit()

    def _reset(self):
        self.settings.remove(f"lineup/{self.mood}")
        self.show_all.setChecked(False)
        self._fill()
        self.changed.emit()

    def _add_pack(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("choose_pack"), "", "Moodbox pack (*.zip)")
        if not paths:
            return
        added = []
        try:
            for p in paths:
                added += sampler.install_zip(p)
        except Exception as e:  # noqa: BLE001
            self.packs_label.setText(tr("pack_error", e=e))
            return
        self.packsChanged.emit()
        self._fill()
        names = ", ".join(sorted({a.replace("\\", "/").rsplit("/", 1)[-1] for a in added}))
        self.packs_label.setText(tr("pack_added", name=names) + " · " + self.packs_label.text())

"""Chat orders in the window: the logic of the queue, its panel and the settings dialog."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from ..engine import SR, words
from ..i18n import tr
from ..orders import OrdersClient, parse_token
from .widgets import font

CUT = 0.06          # s: a hard cut, just long enough not to click
AHEAD = 2           # how many orders are composed in advance
DEFAULTS = {"price": 5, "cdMin": 10, "queueMax": 10, "shortSec": 40}


class OrderPlayer(QObject):
    """Decides which order plays when. The hub owns the queue; here are only the composed tracks.

    host (the main window) provides: mixer, order_compose(order) → Future, order_jump(audio, info, order)."""
    ready = Signal(object)
    changed = Signal()

    def __init__(self, host, client: OrdersClient):
        super().__init__(host)
        self.host, self.client = host, client
        self.hub: dict = {"queue": [], "now": None, "cfg": dict(DEFAULTS)}
        self.status = "off"
        self.on_air: dict | None = None
        self.tracks: dict[str, object] = {}  # order id → None while composing, then (audio, info)
        self.gone: dict[str, str] = {}       # order id → done/remove/failed: settled here, the hub may not know yet
        self.resync = False                  # just connected: repeat what the hub may have missed
        self.sent_ready = None
        self.gen = 0                         # grows when composed tracks become outdated (mood change)
        client.state.connect(self._on_state)
        client.status.connect(self._on_status)
        self.ready.connect(self._on_track)

    # ---------- hub ----------
    def _on_status(self, status: str):
        self.status = status
        self.resync = status == "online"
        if status != "online":
            self.sent_ready = None
        if status in ("off", "replaced", "denied"):  # the queue is not ours any more; what plays may finish
            self.hub = dict(self.hub, queue=[], now=None)
            self.tracks.clear()
        self.changed.emit()

    def _on_state(self, state: dict):
        self.hub = state
        ids = {o["id"] for o in state["queue"]} | ({state["now"]["id"]} if state["now"] else set())
        self.gone = {k: v for k, v in self.gone.items() if k in ids}
        self.tracks = {k: v for k, v in self.tracks.items() if k in ids}
        if self.on_air and self.on_air["id"] not in ids and self.on_air.get("told"):
            self.on_air = None  # settled by the hub (removed after a long disconnect)
        now = state["now"]
        if self.on_air and now and now["id"] == self.on_air["id"]:
            self.on_air["told"] = True
        if self.resync:
            self.resync = False
            for oid, action in self.gone.items():
                self.client.send(action, oid)
            if self.on_air and (not now or now["id"] != self.on_air["id"]):
                self.client.send("playing", self.on_air["id"])
        self.tick()
        self.changed.emit()

    # ---------- queue ----------
    def waiting(self) -> list[dict]:
        """Orders still to be played. An interrupted one (Moodbox was restarted) goes first again."""
        skip = set(self.gone) | ({self.on_air["id"]} if self.on_air else set())
        now = [self.hub["now"]] if self.hub.get("now") else []
        return [o for o in now + self.hub["queue"] if o["id"] not in skip]

    def outdated(self):
        """The mood changed: tracks composed for the old one are dropped, the orders stay."""
        self.gen += 1
        self.tracks.clear()

    def tick(self):
        """Called four times a second and on every queue change."""
        mixer = self.host.mixer
        accept = not mixer.paused and self.host.orders_on
        if self.status == "online" and accept != self.sent_ready:
            self.sent_ready = accept
            self.client.send("ready", on=accept)
        voice = mixer.current()
        if self.on_air and (voice is None or (voice.info.get("order") or {}).get("id") != self.on_air["id"]):
            self.finish()
        wait = self.waiting()
        for o in wait[:AHEAD]:
            if o["id"] not in self.tracks:
                self.tracks[o["id"]] = None
                gen, fut = self.gen, self.host.order_compose(o)
                fut.add_done_callback(lambda f, o=o, gen=gen: self.ready.emit((gen, o, f)))
        if mixer.paused or not wait or self.tracks.get(wait[0]["id"]) is None:
            return
        if self.on_air:  # the next one waits for a fair share of the current order, or for its end
            short = self.hub["cfg"].get("shortSec", DEFAULTS["shortSec"])
            if voice.pos < short * SR and voice.remaining > (mixer.xfade + 0.6) * SR:
                return
            self.finish()
        self._play(wait[0])

    def _on_track(self, payload):
        gen, order, fut = payload
        if gen != self.gen or order["id"] not in self.tracks:
            return
        try:
            self.tracks[order["id"]] = fut.result()
        except Exception:  # noqa: BLE001 — the hub gives the points back
            self.gone[order["id"]] = "failed"
            self.client.send("failed", order["id"])
        self.tick()

    def _play(self, order: dict):
        audio, info = self.tracks.pop(order["id"])
        self.on_air = dict(order, told=False)
        self.host.order_jump(audio, dict(info, order={"id": order["id"], "user": order["user"]}), CUT)
        self.client.send("playing", order["id"])
        self.changed.emit()

    def finish(self):
        """The order on air is over (played, cut by the next one, or skipped)."""
        if self.on_air:
            self.gone[self.on_air["id"]] = "done"
            self.client.send("done", self.on_air["id"])
            self.on_air = None
            self.changed.emit()

    def skip(self) -> bool:
        """Next order right now. False if none is ready — then the player goes on with random music."""
        wait = self.waiting()
        self.finish()
        if wait and self.tracks.get(wait[0]["id"]) is not None:
            self._play(wait[0])
            return True
        return False

    def remove(self, oid: str):
        """Take an order off the queue; the hub returns the points."""
        self.gone[oid] = "remove"
        self.tracks.pop(oid, None)
        self.client.send("remove", oid)
        self.changed.emit()


class OrdersPanel(QFrame):
    """Queue in the main window."""
    openSettings = Signal()
    toggled = Signal(bool)
    skipped = Signal()

    def __init__(self, player: OrderPlayer):
        super().__init__()
        self.player = player
        self.setObjectName("orders")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.state = QLabel()
        self.state.setFont(font(9.5))
        self.state.setWordWrap(True)
        head.addWidget(self.state, 1)
        self.btn_on, self.btn_set = self._button(), self._button()
        self.btn_on.clicked.connect(lambda: self.toggled.emit(not self.player.host.orders_on))
        self.btn_set.clicked.connect(self.openSettings)
        head.addWidget(self.btn_on)
        head.addWidget(self.btn_set)
        lay.addLayout(head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(4)
        lay.addLayout(self.rows)
        player.changed.connect(self.refresh)

    @staticmethod
    def _button(text=""):
        b = QPushButton(text)
        b.setObjectName("small")
        b.setFont(font(8.5, QFont.Weight.DemiBold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return b

    def _row(self, text: str, button: str, tip: str, act, strong=False):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        lab = QLabel(text)
        lab.setTextFormat(Qt.TextFormat.PlainText)  # nicknames and words come from the chat
        lab.setFont(font(10, QFont.Weight.DemiBold if strong else QFont.Weight.Normal))
        h.addWidget(lab, 1)
        b = self._button(button)
        b.setToolTip(tip)
        b.clicked.connect(act)
        h.addWidget(b)
        self.rows.addWidget(w)

    def refresh(self):
        p = self.player
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        configured = p.status != "off"
        self.btn_on.setVisible(configured)
        self.btn_on.setText(tr("orders_off_btn" if p.host.orders_on else "orders_on_btn"))
        self.btn_set.setText(tr("orders_settings" if configured else "orders_connect"))
        status = p.status
        if status == "online":
            status = "closed" if not p.host.orders_on else "paused" if p.host.mixer.paused else "online"
        self.state.setText(tr("orders_" + status, price=p.hub["cfg"].get("price", 0)))
        if p.on_air:
            o = p.on_air
            self._row(f"▶  {o['word']} — {o['user']}", tr("orders_skip"), tr("orders_skip_tip"), self.skipped.emit, True)
        for n, o in enumerate(p.waiting(), 1):
            self._row(f"{n}.  {o['word']} — {o['user']}", "✕", tr("orders_remove_tip"),
                      lambda _=False, oid=o["id"]: p.remove(oid))


class OrdersDialog(QDialog):
    def __init__(self, player: OrderPlayer, token: str, color: str, parent=None):
        super().__init__(parent)
        self.player = player
        self.setWindowTitle(tr("orders_title"))
        self.setMinimumWidth(420)
        self.setStyleSheet("""
            QDialog { background: #17171f; }
            QLineEdit, QSpinBox { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.14);
                                  border-radius: 8px; padding: 6px 8px; }
            QPushButton { background: rgba(255,255,255,0.1); border: none; border-radius: 9px; padding: 8px 14px; }
            QPushButton:hover { background: rgba(255,255,255,0.18); }
            QPushButton#main { background: %s; color: #101016; }""" % color)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        hint = QLabel(tr("orders_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.token = QLineEdit(token)
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText(tr("orders_token"))
        lay.addWidget(self.token)

        form = QFormLayout()
        form.setSpacing(8)
        cfg = dict(DEFAULTS, **player.hub["cfg"])
        self.spin = {}
        for key, lo, hi in (("price", 0, 1000), ("cdMin", 0, 240), ("queueMax", 1, 30), ("shortSec", 15, 120)):
            s = QSpinBox(minimum=lo, maximum=hi, value=int(cfg[key]))
            s.setEnabled(player.status == "online")
            form.addRow(tr("orders_" + key), s)
            self.spin[key] = s
        lay.addLayout(form)

        row = QHBoxLayout()
        self.btn_test = QPushButton(tr("orders_test"))
        self.btn_test.clicked.connect(self._test)
        self.btn_link = QPushButton(tr("orders_link"))
        self.btn_link.clicked.connect(self._copy)
        for b in (self.btn_test, self.btn_link):
            b.setAutoDefault(False)
            row.addWidget(b)
        lay.addLayout(row)
        ok = QPushButton(tr("orders_save"))
        ok.setObjectName("main")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)
        player.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        online = self.player.status == "online"
        self.btn_test.setEnabled(online and not self.player.host.mixer.paused and self.player.host.orders_on)
        self.btn_test.setToolTip("" if self.btn_test.isEnabled() else tr("orders_test_tip"))
        self.btn_link.setEnabled(online)

    def _test(self):
        text = self.parent().word.text() if hasattr(self.parent(), "word") else ""
        self.player.client.test(words.clean(text) or tr("orders_test_word"), tr("orders_test_user"))

    def _copy(self):
        QGuiApplication.clipboard().setText(self.player.client.widget_url())
        self.btn_link.setText(tr("orders_copied"))

    def values(self) -> tuple[str, dict]:
        return parse_token(self.token.text()), {k: s.value() for k, s in self.spin.items()}

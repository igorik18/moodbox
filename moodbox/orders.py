"""Music orders from the stream chat: a connection to the hub that holds the queue.

The player opens one long-lived HTTPS request (server-sent events) and gets the whole queue every time it
changes, so nothing has to be opened on this computer and a lost connection only needs a reconnect."""
from __future__ import annotations

import json
import os
import queue
import re
import secrets
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal

from . import __version__

HUB = os.environ.get("MOODBOX_HUB", "https://panel.chat-bridge.fun/zalipalki-api").rstrip("/")
WIDGET = os.environ.get("MOODBOX_WIDGET", "https://panel.chat-bridge.fun/widgets/zalipalki/music.html")


def parse_token(text: str) -> str:
    """The token itself, or the panel link that contains it (?t=…)."""
    text = text.strip()
    m = re.search(r"[?&#]t=([^&#\s]+)", text)
    return m.group(1) if m else text


class OrdersClient(QObject):
    """States: off, connecting, online, denied (bad token), replaced (another Moodbox took over), lost."""
    status = Signal(str)
    state = Signal(dict)
    failed = Signal(str)  # a command was refused or did not get through

    def __init__(self, parent=None):
        super().__init__(parent)
        self.inst = "mb-" + secrets.token_hex(6)
        self.token = ""
        self.widget_key = ""
        self._run = 0                   # grows on every start/stop: threads of older runs quit
        self._wake = threading.Event()
        self._resp = None
        self._out: queue.Queue = queue.Queue()
        threading.Thread(target=self._sender, daemon=True).start()

    # ---------- control (GUI thread) ----------
    def start(self, token: str):
        self.stop()
        self.token = parse_token(token)
        if not self.token:
            return
        self._wake = threading.Event()
        threading.Thread(target=self._listen, args=(self._run, self._wake), daemon=True).start()

    def stop(self):
        self._run += 1
        self._wake.set()
        resp, self._resp = self._resp, None
        if resp is not None:
            threading.Thread(target=self._close, args=(resp,), daemon=True).start()
        self.status.emit("off")

    def send(self, action: str, oid: str = "", **extra):
        self._out.put((self._run, "/music/player", dict(extra, action=action, id=oid)))

    def test(self, word: str, user: str):
        self._out.put((self._run, "/music/test", {"word": word, "user": user}))

    def widget_url(self) -> str:
        return f"{WIDGET}?k={self.widget_key}" if self.widget_key else ""

    # ---------- threads ----------
    @staticmethod
    def _close(resp):
        try:  # shutting the socket down wakes the reader up; close() alone would wait for it
            import socket
            resp.fp.raw._sock.shutdown(socket.SHUT_RDWR)
        except Exception:  # noqa: BLE001
            pass

    def _auth(self) -> dict:
        # "c:<channel>" is a hub channel without an account, for local tests
        return {"c": self.token[2:]} if self.token.startswith("c:") else {"t": self.token}

    def _listen(self, run: int, wake: threading.Event):
        delay = 2
        while run == self._run:
            self.status.emit("connecting")
            url, headers = f"{HUB}/music/events?role=player&i={self.inst}", {"User-Agent": f"Moodbox/{__version__}"}
            auth = self._auth()
            if "c" in auth:
                url += "&c=" + auth["c"]
            else:
                headers["Authorization"] = "Bearer " + auth["t"]
            end = "lost"
            try:
                # the hub pings every 5 s: silence for 20 s means the connection is dead
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
                    if run != self._run:
                        return
                    self._resp = resp
                    delay = 2
                    end = self._read(run, resp)
            except urllib.error.HTTPError as e:
                if e.code in (400, 401, 403):
                    end = "denied"
            except Exception:  # noqa: BLE001 — network trouble of any kind: try again
                pass
            if run != self._run:
                return
            self._resp = None
            self.status.emit(end)
            if end == "replaced":
                return
            wake.wait(30 if end == "denied" else delay)
            delay = min(30, delay * 2)

    def _read(self, run: int, resp) -> str:
        event, data = "", ""
        for raw in resp:
            if run != self._run:
                return "off"
            line = raw.decode("utf-8").rstrip("\r\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
            elif not line and event:
                if event == "replaced":
                    return "replaced"
                payload = json.loads(data or "{}")
                if event == "hello":
                    self.widget_key = payload.get("widgetKey", "")
                    self.status.emit("online")
                if event in ("hello", "state"):
                    self.state.emit(payload)
                event, data = "", ""
        return "lost"

    def _sender(self):
        """Commands go one by one, in order."""
        while True:
            run, path, body = self._out.get()
            for attempt in range(4):
                if run != self._run:
                    break
                data = json.dumps(dict(body, i=self.inst, **self._auth())).encode("utf-8")
                req = urllib.request.Request(HUB + path, data=data, method="POST", headers={
                    "Content-Type": "application/json", "User-Agent": f"Moodbox/{__version__}"})
                try:
                    with urllib.request.urlopen(req, timeout=15) as r:
                        r.read()
                    break
                except urllib.error.HTTPError as e:
                    if e.code < 500:
                        self.failed.emit(body.get("action") or "test")
                        break
                except Exception:  # noqa: BLE001
                    pass
                if attempt == 3:
                    self.failed.emit(body.get("action") or "test")
                else:
                    threading.Event().wait(1 + attempt * 2)

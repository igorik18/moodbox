"""Endless playback: a mixer with smooth crossfades between tracks, and audio output.

Output: sounddevice (PortAudio, bundled with the package on Windows), or, if unavailable,
Qt's QAudioSink. The mixer does not care who asks it for samples.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np

from .engine import SR


@dataclass
class Voice:
    data: np.ndarray            # (N, 2) float32
    info: dict
    pos: int = 0
    gain: float = 1.0
    target: float = 1.0
    step: float = 0.0           # gain change per sample
    tid: int = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.pos


@dataclass
class Mixer:
    """Holds the current track and the ones fading out. A new track comes in with a crossfade."""
    xfade: float = 3.0
    volume: float = 0.8
    paused: bool = True
    voices: list = field(default_factory=list)
    scope: np.ndarray = field(default_factory=lambda: np.zeros(4096, np.float32))

    def __post_init__(self):
        self.lock = threading.Lock()
        self.pending: list[Voice] = []   # ready next tracks (queue)
        self._jump: Voice | None = None  # track to switch to immediately
        self.on_track_started = None     # callback(info) — called from the audio thread

    # ---------- control (from the GUI) ----------
    def queue(self, data: np.ndarray, info: dict, tid: int):
        with self.lock:
            self.pending.append(Voice(data, info, tid=tid))

    def jump(self, data: np.ndarray, info: dict, tid: int, fade: float = 1.2):
        """Switch to this track right away (mood change, "next")."""
        with self.lock:
            self.pending.clear()
            self._start(Voice(data, info, tid=tid), fade)

    def clear_pending(self):
        with self.lock:
            self.pending.clear()

    def reset(self):
        with self.lock:
            self.pending.clear()
            self.voices.clear()

    def has_pending(self) -> bool:
        with self.lock:
            return bool(self.pending)

    def current(self) -> Voice | None:
        with self.lock:
            return self.voices[-1] if self.voices and self.voices[-1].target > 0 else None

    def needs_more(self) -> bool:
        """Whether the next track should be prepared now."""
        with self.lock:
            return not self.pending

    # ---------- internals ----------
    def _start(self, v: Voice, fade: float):
        n = max(1, int(fade * SR))
        for old in self.voices:
            old.target, old.step = 0.0, -1.0 / n
        v.gain, v.target, v.step = (0.0, 1.0, 1.0 / n) if self.voices else (1.0, 1.0, 0.0)
        self.voices.append(v)
        cb = self.on_track_started
        if cb:
            try:
                cb(v.info)
            except Exception:  # noqa: BLE001 — a callback must never break the audio
                pass

    def render(self, frames: int) -> np.ndarray:
        """Return `frames` stereo samples (float32). Called from the audio thread."""
        out = np.zeros((frames, 2), np.float32)
        if self.paused:
            return out
        with self.lock:
            main = self.voices[-1] if self.voices else None
            # time to bring in the next track?
            if self.pending and (main is None or main.remaining <= self.xfade * SR):
                self._start(self.pending.pop(0), self.xfade if main else 0.01)
            alive = []
            for v in self.voices:
                m = min(frames, v.remaining)
                if m > 0:
                    chunk = v.data[v.pos:v.pos + m]
                    if v.step:
                        g = v.gain + v.step * np.arange(1, m + 1, dtype=np.float32)
                        g = np.clip(g, 0.0, 1.0)
                        out[:m] += chunk * g[:, None]
                        v.gain = float(g[-1])
                        if (v.step > 0 and v.gain >= 1.0) or (v.step < 0 and v.gain <= 0.0):
                            v.step = 0.0
                    else:
                        out[:m] += chunk * v.gain
                    v.pos += m
                if v.remaining > 0 and not (v.target == 0 and v.gain <= 0):
                    alive.append(v)
            self.voices = alive
        out *= self.volume ** 2  # perceptual volume curve
        np.clip(out, -1, 1, out=out)
        mono = out.mean(axis=1)
        k = min(len(mono), len(self.scope))
        self.scope = np.roll(self.scope, -k)
        self.scope[-k:] = mono[-k:]
        return out


class Output:
    """Audio output: sounddevice when available, Qt Multimedia otherwise."""

    def __init__(self, mixer: Mixer):
        self.mixer = mixer
        self.backend = "none"
        self.error = ""
        self._stream = None
        self._sink = None
        self._dev = None
        try:
            import sounddevice as sd

            def cb(outdata, frames, _time, _status):
                outdata[:] = mixer.render(frames)

            self._stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32", callback=cb,
                                           blocksize=1024, latency="high")
            self._stream.start()
            self.backend = "PortAudio"
            return
        except Exception as e:  # noqa: BLE001
            self.error = f"sounddevice: {e}"
        try:
            self._start_qt()
            self.backend = "Qt Multimedia"
        except Exception as e:  # noqa: BLE001
            self.error += f"; Qt: {e}"

    def _start_qt(self):
        from PySide6.QtCore import QIODevice
        from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

        mixer = self.mixer

        class Pull(QIODevice):
            def readData(self, maxlen):  # noqa: N802 (Qt API)
                frames = max(0, maxlen // 8)
                return mixer.render(frames).tobytes() if frames else b""

            def writeData(self, _data):  # noqa: N802
                return 0

            def bytesAvailable(self):  # noqa: N802
                return 1 << 16

        fmt = QAudioFormat()
        fmt.setSampleRate(SR)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
        dev = QMediaDevices.defaultAudioOutput()
        if dev.isNull():
            raise RuntimeError("no output device")
        self._dev = Pull()
        self._dev.open(QIODevice.OpenModeFlag.ReadOnly)
        self._sink = QAudioSink(dev, fmt)
        self._sink.setBufferSize(SR * 8 // 4)  # ~250 ms
        self._sink.start(self._dev)

    @property
    def ok(self) -> bool:
        return self.backend != "none"

    def close(self):
        try:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
            if self._sink is not None:
                self._sink.stop()
        except Exception:  # noqa: BLE001
            pass

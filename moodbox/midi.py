"""Minimal Standard MIDI File (type 1) writer — no third-party dependencies."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

PPQ = 480


def _vlq(n: int) -> bytes:
    """Variable-length quantity used for MIDI delta times."""
    n = max(0, int(n))
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


@dataclass
class MidiTrack:
    name: str
    channel: int = 0
    program: int | None = 0
    events: list = field(default_factory=list)  # (tick, order, bytes)

    def note(self, beat: float, length_beats: float, pitch: int, velocity: int = 96):
        on = int(round(beat * PPQ))
        off = max(on + 1, int(round((beat + length_beats) * PPQ)))
        pitch = max(0, min(127, int(pitch)))
        velocity = max(1, min(127, int(velocity)))
        self.events.append((on, 1, bytes([0x90 | self.channel, pitch, velocity])))
        self.events.append((off, 0, bytes([0x80 | self.channel, pitch, 0])))

    def encode(self, bpm: float | None = None) -> bytes:
        body = bytearray()
        name = self.name.encode("utf-8")[:120]
        body += _vlq(0) + b"\xff\x03" + _vlq(len(name)) + name
        if bpm:
            tempo = int(round(60_000_000 / bpm))
            body += _vlq(0) + b"\xff\x51\x03" + tempo.to_bytes(3, "big")
            body += _vlq(0) + b"\xff\x58\x04\x04\x02\x18\x08"  # 4/4
        if self.program is not None:
            body += _vlq(0) + bytes([0xC0 | self.channel, self.program & 0x7F])
        last = 0
        for tick, _, data in sorted(self.events, key=lambda e: (e[0], e[1])):
            body += _vlq(tick - last) + data
            last = tick
        body += _vlq(0) + b"\xff\x2f\x00"
        return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def write_midi(path: str, tracks: list[MidiTrack], bpm: float):
    """Write a type-1 file; the first (conductor) track carries the tempo."""
    conductor = MidiTrack("Moodbox", program=None)
    chunks = [conductor.encode(bpm)] + [t.encode() for t in tracks]
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ))
        for c in chunks:
            f.write(c)

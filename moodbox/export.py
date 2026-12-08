"""Saving tracks: WAV audio and the notes as a MIDI file."""
from __future__ import annotations

import wave

import numpy as np

from .engine import SR
from .engine import sampler
from .midi import MidiTrack, write_midi

# built-in synth instruments → General MIDI programs
BUILTIN_GM = {
    "string": 24, "epiano": 4, "piano": 0, "musicbox": 10, "kalimba": 108, "marimba": 12, "xylo": 13, "glock": 9,
    "vibes": 11, "pizz": 45, "strings": 48, "pad": 89, "choir": 52, "organ": 16, "chip": 80, "brass": 61,
    "whistle": 78, "sub": 38, "bass": 33, "upright": 32, "synthbass": 38, "808": 38, "drone": 89, "swell": 49,
}
ROLE_ORDER = {"lead": 0, "ding": 1, "chords": 2, "pad": 3, "bass": 4, "drums": 5}


def save_wav(path: str, audio: np.ndarray, fade_in: float = 0.05, fade_out: float = 2.5):
    data = audio.copy()
    fin, fout = int(fade_in * SR), min(len(data), int(fade_out * SR))
    data[:fin] *= np.linspace(0, 1, fin)[:, None]
    data[len(data) - fout:] *= np.linspace(1, 0, fout)[:, None]
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def program_for(name: str) -> int:
    if "." in name:
        inst = sampler.registry().get(name)
        if inst is not None and inst.gm is not None:
            return int(inst.gm)
        return sampler.GM.get(name.split(".", 1)[1], 0)
    return BUILTIN_GM.get(name, 0)


def save_midi(path: str, info: dict, names=None):
    """One MIDI track per instrument (melody, chords, bass, drums on channel 10), tempo from the track.

    names: optional callable id → display name for track titles (keep it ASCII-friendly for DAWs)."""
    bpm = float(info["bpm"])
    beat = 60.0 / bpm
    tracks = []
    channel = 0
    for role, inst, notes in sorted(info.get("events", []), key=lambda e: ROLE_ORDER.get(e[0], 9)):
        if not notes:
            continue
        if role == "drums":
            tr = MidiTrack("Drums", channel=9, program=None)
        else:
            if channel == 9:
                channel += 1
            title = names(inst) if names else inst
            tr = MidiTrack(f"{role.capitalize()} - {title}", channel=channel % 16, program=program_for(inst))
            channel += 1
        for t, m, d, vel in notes:
            tr.note(t / beat, max(d / beat, 0.05), m, vel)
        tracks.append(tr)
    write_midi(path, tracks, bpm)

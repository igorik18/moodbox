"""Командная строка: отрендерить трек в WAV без окна.

    python main.py --list
    python main.py --render show --seed K7Q2X --seconds 60 --out show.wav
"""
from __future__ import annotations

import argparse
import sys
import wave

import numpy as np

from .engine import MOODS, SR, compose


def run(argv: list[str]) -> int:
    # консоль Windows по умолчанию в cp1252/cp866 — кириллица и эмодзи иначе роняют print
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap =argparse.ArgumentParser(prog="moodbox", description="Moodbox: генератор фоновой музыки по настроению")
    ap.add_argument("--list", action="store_true", help="показать настроения")
    ap.add_argument("--render", metavar="MOOD", help="настроение, например show")
    ap.add_argument("--seed", default="default", help="зерно: то же зерно → тот же трек")
    ap.add_argument("--seconds", type=float, default=None, help="длина; без неё — как в плеере")
    ap.add_argument("--intensity", type=float, default=1.0, help="напор 0.6–1.25")
    ap.add_argument("--out", default="track.wav")
    a = ap.parse_args(argv)
    if a.list:
        for m in MOODS.values():
            print(f"{m.id:9s} {m.emoji}  {m.name} — {m.hint}")
        return 0
    if not a.render:
        ap.print_help()
        return 1
    tr = compose(a.render, a.seed, a.seconds, intensity=a.intensity, fades=True)
    pcm = (np.clip(tr.audio, -1, 1) * 32767).astype("<i2")
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    i = tr.info
    print(f"{i['emoji']} {i['name']}: {i['bpm']} BPM, {i['key']}, {i['chords']} + {i['lead']}, бас {i['bass']}; "
          f"{i['seconds']} с → {a.out}")
    return 0

"""Command line: render a track to WAV / MIDI without the window.

    python main.py --list
    python main.py --render show --seed K7Q2X --seconds 60 --out show.wav --midi show.mid
"""
from __future__ import annotations

import argparse
import sys

from . import i18n
from .engine import MOODS, compose, sampler, words
from .export import save_midi, save_wav


def run(argv: list[str]) -> int:
    # the Windows console defaults to cp1252/cp866 — Cyrillic and emoji would crash print otherwise
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="moodbox", description="Moodbox: endless background music by mood")
    ap.add_argument("--list", action="store_true", help="list moods and installed instruments")
    ap.add_argument("--render", metavar="MOOD", help="mood id, e.g. show")
    ap.add_argument("--seed", default="default", help="same seed → same track")
    ap.add_argument("--word", help="compose from a word or a nickname: it replaces the seed, its letters are the melody")
    ap.add_argument("--seconds", type=float, default=None, help="length; by default the same as in the player")
    ap.add_argument("--intensity", type=float, default=1.0, help="0.6–1.25")
    ap.add_argument("--out", default="track.wav", help="WAV file")
    ap.add_argument("--midi", metavar="FILE", help="also save the notes as a MIDI file")
    ap.add_argument("--no-packs", action="store_true", help="use only the built-in synths")
    ap.add_argument("--lang", choices=i18n.LANGS, default="en")
    ap.add_argument("--test-packs", metavar="REPORT", help="play one note on every installed pack instrument, "
                                                          "write a report; exit code 1 if any failed")
    a = ap.parse_args(argv)
    i18n.set_lang(a.lang)
    if a.list:
        for m in MOODS.values():
            print(f"{m.id:9s} {m.emoji}  {i18n.mood_name(m.id)} — {i18n.mood_hint(m.id)}")
        reg = sampler.registry()
        print(f"\n{len(reg)} instruments from packs" + (":" if reg else
              " — put moodbox-pack-*.zip contents into an instruments/ folder"))
        for iid, inst in sorted(reg.items()):
            print(f"  {iid:28s} {', '.join(inst.roles):14s} {inst.name(a.lang)}")
        return 0
    if a.test_packs:
        return _test_packs(a.test_packs)
    if not a.render:
        ap.print_help()
        return 1
    if a.word is not None and not words.normalize(a.word):
        ap.error("--word needs at least one letter or digit")
    palette = {"chords": [], "lead": [], "bass": [], "perc": [], "fx": []} if a.no_packs else None
    if a.no_packs:
        m = MOODS.get(a.render) or MOODS["show"]
        palette.update(chords=list(m.chords), lead=list(m.lead), bass=list(m.bass))
    tr = compose(a.render, a.seed, a.seconds, intensity=a.intensity, fades=True, palette=palette,
                 word=a.word)
    save_wav(a.out, tr.audio, fade_in=0, fade_out=0)
    if a.midi:
        save_midi(a.midi, tr.info, names=lambda i: i18n.inst_name(i, "en"))
    i = tr.info
    lead = f" + {i18n.inst_name(i['lead'])}" if i["lead"] else ""
    print(f"{i['emoji']} {i18n.mood_name(i['mood'])}: {i['bpm']} BPM, {i18n.key_name(i)}, "
          f"{i18n.inst_name(i['chords'])}{lead}, bass: {i18n.inst_name(i['bass'])}; {i['seconds']} s → {a.out}"
          + (f" + {a.midi}" if a.midi else ""))
    return 0


def _test_packs(report: str) -> int:
    reg = sampler.registry()
    lines, failed = [], 0
    for iid, inst in sorted(reg.items()):
        try:
            buf = sampler.render(inst, 220.0 if inst.pitched else None, 0.5)
            ok = len(buf) > 0 and float(abs(buf).max()) > 0
        except Exception as e:  # noqa: BLE001
            ok, buf = False, e
        failed += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} {iid}" + ("" if ok else f"  {buf}"))
    lines.append(f"{len(reg)} instruments, {failed} failed")
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(lines[-1])
    return 1 if failed or not reg else 0

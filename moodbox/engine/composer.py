"""Composing a track: the seed picks key, tempo, harmony, instruments, rhythm and motif from the
mood's palette. Same seed → same track, different seeds → different tracks."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from . import sampler, words
from .dsp import SR, biquad, clamp, hz, pingpong, reverb
from .instruments import Kit
from .moods import MOODS, PROG, Q, SCALES

ROLES = sampler.ROLES
# MIDI velocity reference: the gain a role uses at full energy
_REF = {"chords": 0.11, "lead": 0.12, "bass": 0.2, "perc": 0.07}
_SAMPLE_BOOST = {"chords": 1.7, "lead": 2.0, "bass": 2.4}
# built-in drum sounds → General MIDI drum notes
_GM_DRUM = {"kick": 36, "kick_soft": 35, "snare": 38, "clap": 39, "rim": 37, "hat": 42, "shaker": 70, "brush": 38,
            "ride": 51, "heart": 35, "tick": 76, "block": 77, "chip_noise": 38}


def default_palette(mood: str) -> dict[str, list]:
    """Instruments a mood picks from: its built-in set plus installed pack instruments tagged for it."""
    M = MOODS.get(mood) or MOODS["show"]
    pal = {"chords": list(M.chords), "lead": list(M.lead), "bass": list(M.bass), "perc": [], "fx": []}
    for role in ROLES:
        for iid in sampler.candidates(M.id, role):
            if iid not in pal[role]:
                pal[role].append(iid)
    return pal


def _usable(name) -> bool:
    return name is None or "." not in name or name in sampler.registry()


def _hash(text: str) -> int:
    """32-bit FNV-1a — stable between runs (unlike hash())."""
    h = 2166136261
    for ch in text:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def voice(root: int, quality: str, prev, low=52, high=76):
    """Voice leading: the chord inversion that moves the voices least from the previous chord."""
    base = [root + i for i in Q[quality]]
    best, best_cost = None, math.inf
    for inv in range(len(base)):
        for octv in range(-2, 3):
            v = sorted(m + 12 * octv + (12 if k < inv else 0) for k, m in enumerate(base))
            if v[0] < low or v[-1] > high:
                continue
            if prev:
                cost = sum(abs(m - prev[min(k, len(prev) - 1)]) for k, m in enumerate(v))
            else:
                cost = abs(v[0] - (low + high) / 2 + 6)
            if cost < best_cost:
                best, best_cost = v, cost
    return best or base


def place_in(m: int, lo: int, hi: int) -> int:
    while m < lo:
        m += 12
    while m > hi:
        m -= 12
    return m


@dataclass
class Track:
    audio: np.ndarray  # (N, 2) float32
    info: dict


def compose(mood: str = "show", seed: str = "default", seconds: float | None = None,
            intensity: float = 1.0, fades: bool = True, tail: float = 2.5,
            palette: dict | None = None, word: str | None = None) -> Track:
    """Build a track. seconds=None picks the length itself (whole bars + tail).

    palette: role → list of instrument ids to choose from (see default_palette); missing or empty roles
    fall back to the mood's defaults. Pack instruments are "<pack>.<inst>".

    word: compose from a word or a nickname — it replaces the seed and its letters become the melody
    (see words.py). Such a track always has a melody, even if the palette allows none."""
    M = MOODS.get(mood) or MOODS["show"]
    pal = default_palette(M.id)
    for role, ids in (palette or {}).items():
        ids = [i for i in ids if _usable(i)]
        if role in pal and (ids or role in ("perc", "fx")):
            pal[role] = ids
    for role in ("chords", "bass"):
        pal[role] = pal[role] or list(getattr(M, role))
    pal["lead"] = pal["lead"] or [None]
    if word is not None:
        seed = words.normalize(word)
        if not seed:
            raise ValueError("the word has no letters or digits")
        pal["lead"] = [i for i in pal["lead"] if i] or [i for i in M.lead if i]
    R = random.Random(_hash(f"{seed}|{M.id}"))
    kit = Kit(np.random.default_rng(_hash(seed) ^ 0x9E3779B9))

    pick = R.choice
    between = R.uniform
    chance = lambda p: R.random() < p  # noqa: E731

    # ---- choices from the palette
    key = pick([0, 2, 3, 5, 7, 8, 10, -2, -3])
    tonic = 48 + key
    bpm = round(between(*M.bpm))
    beat = 60 / bpm
    bar = beat * 4
    swing = between(*M.swing)
    scale_name = pick(M.scale)
    prog_kind = pick(M.prog)
    prog = pick(PROG[prog_kind])
    if chance(0.35) and len(PROG[prog_kind]) > 1:  # eight bars
        prog = prog + pick([p for p in PROG[prog_kind] if p is not prog])
    chord_inst = pick(pal["chords"])
    chord_style = pick(M.chord_style)
    lead_inst = pick(pal["lead"])
    bass_inst = pick(pal["bass"])
    bass_style = pick(M.bass_style)

    if seconds is None:
        n_bars = pick([24, 28, 32, 32, 36]) if bar < 3 else pick([16, 20, 24])
        seconds = n_bars * bar + tail
    N = int(SR * seconds)
    bars = math.ceil(seconds / bar) + 1

    dry = np.zeros((2, N), np.float32)
    wet = np.zeros((2, N), np.float32)
    dly = np.zeros((2, N), np.float32)

    def put(buf, start, gain, pan=0.5, verb=None, delay=0.0):
        verb = M.verb if verb is None else verb
        s0 = int(start * SR)
        if s0 >= N or gain == 0:
            return
        src = buf
        if s0 < 0:
            src, s0 = buf[-s0:], 0
        m = min(len(src), N - s0)
        if m <= 0:
            return
        v = src[:m] * gain
        gl, gr = math.cos(pan * math.pi / 2) * 1.41, math.sin(pan * math.pi / 2) * 1.41
        dry[0, s0:s0 + m] += v * gl
        dry[1, s0:s0 + m] += v * gr
        if verb:
            wet[0, s0:s0 + m] += v * (gl * verb)
            wet[1, s0:s0 + m] += v * (gr * verb)
        if delay:
            dly[0, s0:s0 + m] += v * (gl * delay)
            dly[1, s0:s0 + m] += v * (gr * delay)

    # ---- energy curve: arc, build-up, or a break in the middle
    shape = pick(["arc", "build", "break", "arc"])
    S = seconds
    anchors = {
        "arc": [(0, 0.7), (S * 0.15, 0.9), (S * 0.5, 1.0), (S * 0.85, 0.9), (S, 0.75)],
        "build": [(0, 0.62), (S * 0.3, 0.8), (S * 0.6, 1.0), (S * 0.9, 1.0), (S, 0.8)],
        "break": [(0, 0.75), (S * 0.2, 1.0), (S * 0.42, 1.0), (S * 0.47, 0.5), (S * 0.6, 0.5),
                  (S * 0.64, 1.0), (S * 0.9, 0.95), (S, 0.8)],
    }[shape]

    def energy(t):
        if t <= anchors[0][0]:
            e = anchors[0][1]
        else:
            e = anchors[-1][1]
            for (t0, v0), (t1, v1) in zip(anchors, anchors[1:]):
                if t0 <= t <= t1:
                    k = (t - t0) / max(0.001, t1 - t0)
                    e = v0 + (v1 - v0) * k * k * (3 - 2 * k)
                    break
        return clamp(e * intensity, 0.25, 1.15)

    def sw(t, step):  # eighth-note swing
        return t + (swing * beat * 0.5 if step % 2 == 1 else 0)

    def inst(name, f, d, v):
        if name == "musicbox" and M.detune:
            return kit.note(name, f, d, v, detune=1)
        return kit.note(name, f, d, v)

    events: dict[tuple, list] = {}  # (role, instrument) → [(t, midi, dur, velocity)] for the MIDI export

    def rec(role, name, t, m, d, gain):
        vel = int(clamp(110 * gain / _REF.get(role, 0.1), 25, 127))
        events.setdefault((role, name), []).append((round(t, 4), int(m), round(d, 4), vel))

    def play(role, name, m, t, d, v, gain, pan=0.5, verb=None, delay=0.0):
        """One pitched note: audio + MIDI event."""
        rec(role, name, t, m, d, gain)
        if "." in name:  # samples are level-matched to ≈0.13 RMS, the synths sit louder
            gain *= _SAMPLE_BOOST.get(role, 1.7)
        put(inst(name, hz(m), d, v), t, gain, pan, verb=verb, delay=delay)

    # ---- chords with voice leading
    chords = []
    prev = None
    lo, hi = (60, 84) if chord_inst == "chip" else (52, 76)
    for b in range(bars):
        rel, q = prog[b % len(prog)]
        root = tonic + rel
        v = voice(root, q, prev, lo, hi)
        prev = v
        chords.append({"root": root, "q": q, "v": v, "tones": [root + i for i in Q[q]]})

    # ---- accompaniment
    for b in range(bars):
        c, t0 = chords[b], b * bar
        e = energy(t0)
        g = 0.11 * e
        nv = len(c["v"])
        pans = [0.3 + 0.4 * (k / max(1, nv - 1)) for k in range(nv)]
        if chord_style == "long" or (M.sparse and chord_style != "arp"):
            for k, m in enumerate(c["v"]):
                play("chords", chord_inst, m, t0, bar * (1.9 if M.sparse else 1), 0.8, g * 0.9, pans[k])
        elif chord_style == "lazy":
            for h, bt in enumerate((0, 2.5)):
                for k, m in enumerate(c["v"]):
                    play("chords", chord_inst, m, sw(t0 + bt * beat + k * 0.012, 1), beat * (1.6 if h else 2.4), 0.7,
                        g, pans[k])
        elif chord_style == "comp":
            hits = pick([[0, 1.5, 3], [0.5, 2, 3.5], [0, 2.5], [1, 2.5, 3.5]])
            for bt in hits:
                for k, m in enumerate(c["v"]):
                    play("chords", chord_inst, m, sw(t0 + bt * beat, round(bt * 2)), beat * 0.9, 0.7, g, pans[k])
        elif chord_style == "stabs":
            pat = pick(["x..x..x.", "x.x..x..", "..x...x.", "x...x.x."])
            for s, ch in enumerate(pat):
                if ch == "x":
                    for k, m in enumerate(c["v"]):
                        play("chords", chord_inst, m, t0 + s * beat / 2, beat * 0.35, 0.8, g, pans[k])
        elif chord_style == "ostinato":
            for s in range(16):
                m = c["v"][[0, 1, 2, 1][s % 4] % nv]
                play("chords", chord_inst, m, t0 + s * beat / 4, beat * 0.22, 0.6 if s % 4 else 0.9, g * 0.7,
                    0.35 + 0.3 * (s % 2))
        elif chord_style == "bounce":
            for s in range(1, 8, 2):
                for k, m in enumerate(c["v"]):
                    play("chords", chord_inst, m, sw(t0 + s * beat / 2, s), beat * 0.4, 0.7, g * 0.85, pans[k])
        else:  # arp
            order = pick([[0, 1, 2, 3, 2, 1, 3, 1], [0, 2, 1, 3, 0, 2, 1, 3], [0, 1, 2, 3, 4, 3, 2, 1]])
            for s in range(8):
                o = order[s]
                m = c["v"][o % nv] + (12 if o >= nv else 0)
                play("chords", chord_inst, m, sw(t0 + s * beat / 2, s), beat * 0.45, 0.7, g * 0.8,
                    0.3 + 0.4 * ((s * 3) % 8) / 8, delay=0.15)
        if M.sparse or chord_style == "long":
            continue
        if chord_inst != "chip" and chance(0.5):  # a quiet pad underneath
            for k, m in enumerate(c["v"]):
                play("pad", "pad", m, t0, bar, 0.5, 0.025 * e, pans[k])

    # ---- bass
    for b in range(bars):
        c, t0 = chords[b], b * bar
        e = energy(t0)
        r = place_in(c["root"], 33, 45)

        def B(m, t, d, v=1.0):
            play("bass", bass_inst, m, t, d, v, 0.2 * e, 0.5, verb=0.03)

        if bass_style == "drone":
            if b % 2 == 0 and "." in bass_inst:  # a sampled bass (cellos…) holds the root instead of the drone
                play("bass", bass_inst, place_in(c["root"], 36, 48), t0, bar * 2.0, 0.8, 0.16, 0.5, verb=0.25)
            elif b % 2 == 0:
                rec("bass", "drone", t0, place_in(c["root"], 28, 40), bar * 2.2, 0.13)
                put(kit.i_drone(hz(place_in(c["root"], 28, 40)), bar * 2.2, 1), t0, 0.13, 0.5, verb=0.2)
        elif bass_style == "roots":
            B(r, t0, bar * 0.62)
            B(r + (7 if chance(0.5) else 12), t0 + bar * 0.62, bar * 0.4, 0.7)
        elif bass_style == "bounce":
            for i, bt in enumerate((0, 1.5, 2, 3.5)):
                B(r + (7 if i == 2 else 0), sw(t0 + bt * beat, 1 if bt % 1 else 0), beat * 0.8)
        elif bass_style == "octaves":
            for s in range(8):
                B(r + (12 if s % 2 else 0), t0 + s * beat / 2, beat * 0.4, 0.8)
        elif bass_style == "trap":
            pat = pick([[0, 2.75], [0, 1.5, 3], [0, 0.75, 2.5]])
            for i, bt in enumerate(pat):
                ln = 1 if i == len(pat) - 1 else pat[i + 1] - bt
                play("bass", "808", r - (12 if r > 40 else 0), t0 + bt * beat, beat * ln * 0.95, 1, 0.3 * e, 0.5,
                     verb=0)
        elif bass_style == "walking":
            nxt = place_in(chords[(b + 1) % len(chords)]["root"], 33, 45)
            sc = [tonic - 12 + s for s in SCALES[pick(M.scale)]]
            third, fifth = place_in(c["tones"][1], 33, 47), place_in(c["tones"][2], 33, 47)
            approach = nxt + (-1 if nxt > fifth else 1)
            notes = [r, third if chance(0.5) else place_in(pick(sc), 33, 47), fifth, approach]
            for qn, m in enumerate(notes):
                B(m, sw(t0 + qn * beat, 0), beat * 0.95, 0.8 if qn else 1)

    # ---- melody: a 2-bar motif, repeat, variation, answer (AABA')
    if lead_inst and word is not None:  # the letters of the word, again and again
        scale = SCALES.get(M.mel_scale, SCALES["major"])
        L = len(scale)
        low = tonic + (24 if tonic <= 50 else 12)
        notes, total = words.motif(seed)
        # a phrase takes 2 bars, or 4 for a long word; very long words are said twice as fast
        base = 1.0 if M.sparse else 0.5
        unit, span = next(((base / k, n) for k in (1, 2, 4) for n in (2, 4) if total * base / k <= n * 4 - 0.5))
        short = total * unit <= 4  # fits in one bar: the second bar can echo it
        for b in range(1, bars, span):
            phrase = ((b - 1) // span) % 4  # 0 the word, 1 again with an echo, 2 a third higher, 3 again + tonic
            says = [0, 4] if short and phrase in (1, 3) else [0]
            for n_say, offset in enumerate(says):
                for i, (start, n, deg) in enumerate(notes):
                    last = i == len(notes) - 1
                    bt = offset + start * unit
                    t = b * bar + bt * beat
                    dd = deg + (2 if phrase == 2 else 0)
                    if last and phrase == 3 and n_say == len(says) - 1:
                        dd = 0 if deg < 4 else L
                    m = low + scale[dd % L] + 12 * (dd // L)
                    ln = n * unit
                    if last:  # the last letter rings
                        ln = max(ln, min(2.0, (offset + 4 if short else span * 4) - bt))
                    c = chords[min(bars - 1, int(bt // 4) + b)]
                    pcs = {x % 12 for x in c["tones"]}
                    if (bt % 1 == 0 or ln >= 1) and m % 12 not in pcs:  # a semitone clash → the chord tone next to it
                        m += next((s for s in (-1, 1) if (m + s) % 12 in pcs), 0)
                    gain = (0.24 if M.sparse else 0.15) * max(energy(t), 0.6) * (0.65 if n_say else 1)
                    play("lead", lead_inst, m, sw(t, 1 if bt % 1 == 0.5 else 0), ln * beat * 0.92, 0.9, gain,
                         0.4 + 0.2 * R.random(), delay=0.18)
    elif lead_inst:
        scale = SCALES.get(M.mel_scale, SCALES["major"])
        L = len(scale)

        def deg2midi(d):
            return tonic + 12 + scale[d % L] + 12 * (d // L)

        rhythms = ([[0, 3], [0, 1.5, 4.5], [1, 5]] if M.sparse else
                   [[0, 0.5, 1, 2, 3, 3.5, 4, 6], [0, 1, 1.5, 2.5, 4, 5, 5.5], [0, 0.75, 1.5, 3, 4, 4.75, 5.5, 6.5],
                    [0, 2, 2.5, 3, 4, 6]])
        rhythm = pick(rhythms)
        steps = [pick([-2, -1, -1, 0, 1, 1, 2, 3]) for _ in rhythm]
        start_bar = 1 if M.sparse else (2 if chance(0.5) else 1)
        d = L + pick([0, 2, 4])
        for b in range(start_bar, bars, 2):
            phrase = ((b - start_bar) // 2) % 4  # 0 A, 1 A, 2 B, 3 A'
            if phrase == 2 and chance(0.4):
                continue  # a breath
            dd = d + (2 if phrase == 2 else 0)
            for i, bt in enumerate(rhythm):
                t = b * bar + bt * beat
                e = energy(t)
                if e < 0.55 and i % 2:
                    continue
                dd += steps[i] * (-1 if phrase == 3 and i > len(rhythm) / 2 else 1)
                dd = clamp(dd, 2, L * 2 + 3)
                m = deg2midi(dd)
                c = chords[min(bars - 1, int(bt // 4) + b)]
                if bt % 2 == 0:  # strong beat — snap to a chord tone
                    m = sorted((place_in(x, m - 6, m + 6) for x in c["tones"]), key=lambda x: abs(x - m))[0]
                ln = (rhythm[i + 1] if i + 1 < len(rhythm) else 8) - bt
                play("lead", lead_inst, m, sw(t, round(bt * 2)), min(ln, 2) * beat * 0.9, 0.9,
                    (0.22 if M.sparse else 0.12) * e, 0.4 + 0.2 * R.random(), delay=0.18)

    # ---- "ding": correct-answer bells at phrase starts
    if "ding" in M.extras:
        for b in range(8, bars - 1, 8):
            if chance(0.65):
                top = sorted(place_in(x, 72, 84) for x in chords[b]["tones"][:3])
                for k, m in enumerate(top + [top[0] + 12]):
                    play("ding", "glock", m, b * bar + k * 0.075, 0.6, 0.9, 0.09, 0.35 + 0.1 * k, verb=0.4)

    # ---- drums
    drums = M.drums
    for b in range(bars):
        t0 = b * bar
        for s in range(16):
            t = sw(t0 + s * beat / 4, 1 if s % 4 == 2 else 0)
            e = energy(t)
            if t < 1.5 and fades:
                continue
            on = e > 0.6

            def D(name, buf, g, pan=0.5, verb=0.06):
                if name in _GM_DRUM:
                    events.setdefault(("drums", "drums"), []).append(
                        (round(t, 4), _GM_DRUM[name], 0.1, int(clamp(g * 400, 30, 120))))
                put(buf, t, g, pan, verb=verb)

            if drums == "playful" and on:
                if s in (0, 8):
                    D("kick_soft", kit.kick_soft(), 0.3)
                if s in (4, 12):
                    D("clap", kit.clap(), 0.12, 0.55, 0.15)
                if s % 2 == 0:
                    D("shaker", kit.shaker(), 0.06, 0.65)
            elif drums == "pop" and on:
                if s in (0, 8) or (s == 10 and b % 2):
                    D("kick", kit.kick(), 0.32)
                if s in (4, 12):
                    D("snare", kit.snare(), 0.16, 0.5, 0.12)
                if s % 2 == 0:
                    D("hat", kit.hat(), 0.05, 0.62)
            elif drums == "boombap" and on:
                if s in (0, 7, 10):
                    D("kick", kit.kick(1, tone=48, punch=60), 0.3)
                if s in (4, 12):
                    D("snare", kit.snare(), 0.13, 0.5, 0.1)
                if s % 2 == 0:
                    D("hat", kit.hat(), 0.03 if s % 4 else 0.05, 0.6)
            elif drums == "brushes":
                if s % 4 == 0:
                    D("ride", kit.ride(), 0.05 * e, 0.65, 0.1)
                if s % 4 == 3 and s != 15:
                    D("ride", kit.ride(), 0.03 * e, 0.65, 0.1)
                if on and s % 2 == 0:
                    D("brush", kit.brush(), 0.07, 0.4)
                if on and s in (0, 8):
                    D("kick_soft", kit.kick_soft(), 0.16)
                if on and b % 4 == 3 and s == 14:
                    D("rim", kit.rim(), 0.08)
            elif drums == "trap":
                if on and s == 8:
                    D("clap", kit.clap(), 0.16, 0.5, 0.12)
                if e > 0.5:
                    D("hat", kit.hat(), 0.04, 0.62)
                    if b % 2 == 1 and s >= 12:
                        put(kit.hat(), t + beat / 8, 0.03, 0.62, verb=0)
            elif drums == "news" and on:
                if s % 4 == 0:
                    D("kick", kit.kick(), 0.3)
                if s in (4, 12):
                    D("snare", kit.snare(), 0.15, 0.5, 0.15)
                D("hat", kit.hat(), 0.025 if s % 2 else 0.045, 0.6)
                if s == 0 and b % 4 == 0:
                    D("timpani", kit.timpani(1, hz(place_in(tonic, 36, 47))), 0.35, 0.5, 0.25)
            elif drums == "chip" and on:
                if s in (0, 6, 8):
                    D("kick", kit.kick(1, tone=60, punch=120, length=0.12), 0.25)
                if s in (4, 12):
                    D("chip_noise", kit.chip_noise(), 0.12)
                if s % 2 == 0:
                    D("tick", kit.tick(), 0.05, 0.6)
            elif drums == "horror":
                if s == 0 and b % 2 == 1 and e > 0.55:
                    D("heart", kit.heart(), 0.4, 0.5, 0.05)
                if s == 0 and b % 4 == 3:
                    put(kit.i_swell(hz(place_in(chords[b]["root"], 60, 72)), bar * 0.95, 1), t0, 0.06, 0.5, verb=0.6)
            elif drums == "quiz":
                # the clock always ticks, the rest follows the energy
                if s % 4 == 0 and e > 0.4:
                    D("block", kit.block(1, 1250 if (s // 4) % 2 == 0 else 950), 0.07, 0.3 + 0.4 * ((s // 4) % 2), 0.1)
                if on:
                    if s in (0, 8) or (s == 10 and b % 2) or (s == 6 and b % 4 == 3):
                        D("kick", kit.kick(1, tone=52, punch=80), 0.3)
                    if s in (4, 12):
                        D("clap", kit.clap(), 0.13, 0.52, 0.14)
                        D("snare", kit.snare(0.6), 0.07)
                    if s % 2 == 1:
                        D("shaker", kit.shaker(), 0.045, 0.7)
                    if s == 14 and b % 4 == 3:
                        D("hat", kit.hat(1, True), 0.04, 0.6, 0.1)
            elif drums == "clock":
                if s % 4 == 0:
                    D("block", kit.block(1, 1300 if (s // 4) % 2 == 0 else 900), 0.085, 0.3 + 0.4 * ((s // 4) % 2), 0.12)
                if on:
                    if s == 0:
                        D("kick_soft", kit.kick_soft(), 0.22)
                    if s == 12 and b % 2:
                        D("rim", kit.rim(), 0.06)
                    if s % 4 == 2:
                        D("hat", kit.hat(), 0.025, 0.65)

    # ---- extra percussion from the packs (triangle, tambourine, congas…)
    perc_inst = pick(pal["perc"]) if pal["perc"] and not M.sparse and chance(0.7) else None
    if perc_inst:
        pi = sampler.registry()[perc_inst]
        patterns = {"offbeat": [2, 6, 10, 14], "eighths": [0, 2, 4, 6, 8, 10, 12, 14], "backbeat": [4, 12],
                    "quarters": [0, 4, 8, 12], "clave": [0, 3, 6, 10, 12], "tumbao": [4, 6, 7, 12, 14, 15]}
        steps16 = patterns.get(pi.pattern, patterns["offbeat"])
        pan = 0.25 + 0.5 * R.random()
        drum_note = sampler.GM_DRUM.get(perc_inst.split(".", 1)[1])
        for b in range(bars):
            for k, s in enumerate(steps16):
                t = sw(b * bar + s * beat / 4, 1 if s % 4 == 2 else 0)
                e = energy(t)
                if e <= 0.62 or (t < 1.5 and fades):
                    continue
                g = 0.065 * e * (1.0 if s % 4 == 0 or len(steps16) <= 5 else 0.75)
                put(kit.note(perc_inst, None, 0.5, 1.0, variant=(b * 7 + k) % 4), t, g, pan, verb=0.12)
                if drum_note:
                    events.setdefault(("drums", "drums"), []).append((round(t, 4), drum_note, 0.1,
                                                                      int(clamp(g * 1500, 30, 120))))

    # ---- effects from the packs at phrase starts: accents, risers into the downbeat, applause at the end
    fx_used = []
    if pal["fx"]:
        reg = sampler.registry()
        fx = [reg[i] for i in pal["fx"]]
        inner = [f for f in fx if f.place in ("accent", "riser")]
        for b in range(8, bars - 2, 8):
            if not inner or not chance(0.5):
                continue
            f = pick(inner)
            target = place_in(chords[b]["root"], 55, 67) if f.pitched else None
            buf = kit.note(f.id, hz(target) if target else None, 2.0, 1.0, variant=b // 8)
            start = b * bar - (len(buf) / SR if f.place == "riser" else 0)
            put(buf, start, 0.11 * energy(b * bar), 0.35 + 0.3 * R.random(), verb=0.3)
            fx_used.append(f.id)
        outro = [f for f in fx if f.place == "outro"]
        if outro and chance(0.55):
            f = pick(outro)
            buf = kit.note(f.id, None, 2.0, 1.0)
            put(buf, max(bar, seconds - tail - 2.2 * bar), 0.09, 0.5, verb=0.2)
            fx_used.append(f.id)

    # ---- vinyl noise
    if M.vinyl:
        crackle = kit.noise(N)
        pops = kit.rng.random(N) > 0.997
        put(crackle * np.where(pops, 3.0, 0.25), 0, 0.012, 0.5, verb=0)

    # ---- effects: tempo-synced echo and reverb
    d_samples = int(beat * 0.75 * SR)
    dl, dr = pingpong(dly[0].astype(np.float64), dly[1].astype(np.float64), d_samples)
    dl, dr = biquad(dl, "lp", 3500), biquad(dr, "lp", 3500)
    room = 0.9 if M.verb > 0.4 else 0.8
    vl, vr = reverb(wet[0].astype(np.float64), room, 0), reverb(wet[1].astype(np.float64), room, 23)
    out_l = dry[0] + dl * 0.5 + vl * 0.5
    out_r = dry[1] + dr * 0.5 + vr * 0.5
    if M.lofi_tone:
        out_l, out_r = biquad(out_l, "lp", 5200), biquad(out_r, "lp", 5200)
    out_l, out_r = biquad(out_l, "hp", 35), biquad(out_r, "hp", 35)

    # ---- soft limiting and loudness matching (≈ −16 dBFS RMS)
    st = np.stack([out_l, out_r], axis=1)
    peak = float(np.max(np.abs(st))) or 1.0
    st = np.tanh(st * (1.4 / peak)) * 0.85
    rms = float(np.sqrt(np.mean(st ** 2))) or 1.0
    st *= min(0.158 / rms, 0.97 / float(np.max(np.abs(st)) or 1.0))
    if fades:
        fin, fout = int(0.8 * SR), int(1.6 * SR)
        st[:fin] *= np.linspace(0, 1, fin)[:, None]
        st[-fout:] *= np.linspace(1, 0, fout)[:, None]

    info = {
        "mood": M.id, "emoji": M.emoji, "seed": seed,
        "word": words.clean(word) if word is not None else None, "bpm": bpm, "tonic": tonic % 12, "scale": scale_name,
        "chords": chord_inst, "chord_style": chord_style, "lead": lead_inst, "bass": bass_inst,
        "bass_style": bass_style, "perc": perc_inst, "fx": sorted(set(fx_used)), "drums": drums,
        "prog": prog_kind, "shape": shape, "seconds": round(seconds, 2), "intensity": round(intensity, 2),
        "events": [(role, name, notes) for (role, name), notes in events.items()],
    }
    return Track(st.astype(np.float32), info)

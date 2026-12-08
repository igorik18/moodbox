"""Synth instruments and drums. Each instrument: (frequency, duration, velocity) → mono buffer."""
from __future__ import annotations

import numpy as np

from .dsp import (SR, TAU, biquad, env, karplus, saw, sq, sweep_lp, taxis, tri)


class Kit:
    """Instrument kit with its own noise generator (so a track is reproducible from its seed)."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self._cache: dict = {}

    # ---------- helpers ----------
    def noise(self, n: int) -> np.ndarray:
        return self.rng.random(n) * 2 - 1

    def note(self, name: str, f: float, dur: float, vel: float = 1.0, **opts) -> np.ndarray:
        """A cached note: identical notes in a track are rendered once.
        Names with a dot ("vsco2.harp") are sampled instruments from the installed packs."""
        key = (name, None if f is None else round(f, 2), round(dur, 2), round(vel, 2), tuple(sorted(opts.items())))
        buf = self._cache.get(key)
        if buf is None:
            if "." in name:
                from . import sampler
                buf = sampler.render(sampler.registry()[name], f, dur, vel, **opts)
            else:
                buf = getattr(self, "i_" + name)(f, dur, vel, **opts)
            if len(self._cache) < 4000:
                self._cache[key] = buf
        return buf

    # ---------- melodic ----------
    def i_string(self, f, dur, vel=1.0, bright=0.5, decay=0.996):
        """Plucked string (Karplus–Strong): guitar, ukulele, harp."""
        n = int((dur + 0.3) * SR)
        period = max(2, round(SR / f))
        first = biquad(self.noise(period), "lp", 1500 + bright * 6000)
        return karplus(first, n, decay, int(dur * SR)) * vel

    def i_epiano(self, f, dur, vel=1.0):
        """Electric piano (FM, Rhodes-like)."""
        d = dur + 0.6
        t = taxis(d)
        idx = (1.6 + vel) * np.exp(-t * 3.5)
        mod = np.sin(TAU * f * t) * idx
        bell = 0.12 * np.sin(TAU * f * 14 * t) * np.exp(-t * 30)
        return ((np.sin(TAU * f * t + mod) + bell) * np.exp(-t * 1.1) * env(t, d, 0.004, 0.4)
                * vel * (1 + 0.08 * np.sin(TAU * 4.5 * t)))

    def i_piano(self, f, dur, vel=1.0):
        d = dur + 0.8
        t = taxis(d)
        v = np.zeros_like(t)
        slow = 1.6 if f > 600 else 1.0
        for k, amp in enumerate((1, 0.55, 0.32, 0.2, 0.12, 0.07, 0.04)):
            n = k + 1
            fk = f * n * np.sqrt(1 + 0.0004 * n * n)
            if fk > SR * 0.45:
                break
            v += amp * np.sin(TAU * fk * t) * np.exp(-t * (0.8 + n * 0.9) * slow)
        h = int(0.01 * SR)
        hammer = np.zeros_like(t)
        m = min(h, len(t))
        hammer[:m] = self.noise(m) * 0.15 * (1 - t[:m] / 0.01)
        return (v * 0.6 + hammer) * env(t, d, 0.002, 0.3) * vel

    def i_musicbox(self, f, dur, vel=1.0, detune=0):
        ff = f * (1 + detune * (self.rng.random() - 0.5) * 0.03)
        t = taxis(max(dur, 1.6))
        return ((np.sin(TAU * ff * t) + 0.35 * np.sin(TAU * ff * 3.01 * t) * np.exp(-t * 6)
                 + 0.2 * np.sin(TAU * ff * 5.93 * t) * np.exp(-t * 11))
                * np.exp(-t * 2.4) * np.minimum(1, t / 0.002) * vel)

    def i_kalimba(self, f, dur, vel=1.0):
        t = taxis(max(dur, 1.2))
        return ((np.sin(TAU * f * t) + 0.3 * np.sin(TAU * f * 5.4 * t) * np.exp(-t * 25)
                 + 0.15 * np.sin(TAU * f * 2 * t) * np.exp(-t * 6))
                * np.exp(-t * 3.2) * np.minimum(1, t / 0.002) * vel)

    def i_marimba(self, f, dur, vel=1.0):
        t = taxis(max(dur, 0.7))
        return ((np.sin(TAU * f * t) + 0.4 * np.sin(TAU * f * 4 * t) * np.exp(-t * 14))
                * np.exp(-t * 6) * np.minimum(1, t / 0.002) * vel)

    def i_xylo(self, f, dur, vel=1.0):
        """Xylophone: brighter and shorter than the marimba."""
        t = taxis(max(dur, 0.5))
        return ((np.sin(TAU * f * t) + 0.5 * np.sin(TAU * f * 3 * t) * np.exp(-t * 20)
                 + 0.25 * np.sin(TAU * f * 6.3 * t) * np.exp(-t * 40))
                * np.exp(-t * 9) * np.minimum(1, t / 0.001) * vel)

    def i_glock(self, f, dur, vel=1.0):
        """Glockenspiel — the correct-answer "ding"."""
        t = taxis(max(dur, 1.4))
        return ((np.sin(TAU * f * t) + 0.4 * np.sin(TAU * f * 2.76 * t) * np.exp(-t * 5)
                 + 0.2 * np.sin(TAU * f * 5.4 * t) * np.exp(-t * 12))
                * np.exp(-t * 2.2) * np.minimum(1, t / 0.001) * vel * 0.8)

    def i_vibes(self, f, dur, vel=1.0):
        d = dur + 1
        t = taxis(d)
        return ((np.sin(TAU * f * t) + 0.25 * np.sin(TAU * f * 4 * t) * np.exp(-t * 4))
                * np.exp(-t * 1.3) * (1 + 0.35 * np.sin(TAU * 5.5 * t)) * env(t, d, 0.003, 0.5) * vel)

    def i_pizz(self, f, dur, vel=1.0):
        return self.i_string(f, min(dur, 0.35), vel, bright=0.25, decay=0.985)

    def i_strings(self, f, dur, vel=1.0):
        d = dur + 0.6
        t = taxis(d)
        v = np.zeros_like(t)
        for det in (-0.012, -0.005, 0, 0.006, 0.013):
            v += saw(self.rng.random() + f * (1 + det) * t)
        buf = v * 0.2 * env(t, d, 0.5, 0.6) * vel * (1 + 0.04 * np.sin(TAU * 5 * t))
        return biquad(biquad(buf, "lp", 1800 + f * 1.5), "hp", 120)

    def i_pad(self, f, dur, vel=1.0):
        d = dur + 0.8
        t = taxis(d)
        return (tri(f * t) * 0.5 + tri(f * 1.004 * t + 0.3) * 0.5) * env(t, d, 0.7, 0.8) * vel

    def i_choir(self, f, dur, vel=1.0):
        d = dur + 0.8
        t = taxis(d)
        src = ((saw(f * t * (1 + 0.004 * np.sin(TAU * 5.2 * t))) + saw(f * 1.006 * t + 0.4))
               * env(t, d, 0.6, 0.8))
        a = biquad(src, "bp", 750, 2.2)
        b = biquad(src, "bp", 1150, 2.6)
        c = biquad(src, "bp", 2600, 3)
        return biquad((a + b * 0.6 + c * 0.2) * 0.9 * vel, "lp", 2800)

    def i_organ(self, f, dur, vel=1.0):
        d = dur + 0.1
        t = taxis(d)
        return ((np.sin(TAU * f * t) + 0.5 * np.sin(TAU * f * 2 * t) + 0.3 * np.sin(TAU * f * 3 * t)
                 + 0.15 * np.sin(TAU * f * 4 * t)) * 0.45 * env(t, d, 0.01, 0.08)
                * (1 + 0.1 * np.sin(TAU * 6.5 * t)) * vel)

    def i_chip(self, f, dur, vel=1.0, width=0.25):
        t = taxis(dur)
        vib = np.where(t > 0.12, 0.006 * np.sin(TAU * 6 * t), 0.0)
        return sq(f * t * (1 + vib), width) * 0.3 * env(t, dur, 0.002, 0.03) * vel

    def i_brass(self, f, dur, vel=1.0):
        d = dur + 0.15
        t = taxis(d)
        buf = (saw(f * t) + saw(f * 1.004 * t + 0.2)) * 0.4 * env(t, d, 0.03, 0.12) * vel
        return sweep_lp(buf, lambda s: 400 + 3800 * min(1, s / 0.08) * np.exp(-s * 2))

    def i_whistle(self, f, dur, vel=1.0):
        t = taxis(dur)
        return (np.sin(TAU * f * t + 0.004 * f / 5 * np.sin(TAU * 5 * t) * np.minimum(1, t / 0.25))
                * env(t, dur, 0.03, 0.08) * 0.6 * vel)

    # ---------- basses ----------
    def i_sub(self, f, dur, vel=1.0):
        t = taxis(dur)
        return (np.sin(TAU * f * t) + 0.2 * np.sin(TAU * 2 * f * t)) * env(t, dur, 0.01, 0.06) * vel

    def i_bass(self, f, dur, vel=1.0):
        t = taxis(dur)
        return ((np.sin(TAU * f * t) + 0.25 * np.sin(TAU * 2 * f * t) + 0.08 * np.sin(TAU * 3 * f * t))
                * np.exp(-t * 2.5) * env(t, dur, 0.006, 0.05) * vel)

    def i_upright(self, f, dur, vel=1.0):
        return biquad(self.i_string(f, dur, vel, bright=0.05, decay=0.993), "lp", 900)

    def i_synthbass(self, f, dur, vel=1.0):
        t = taxis(dur)
        buf = (saw(f * t) * 0.6 + sq(f * 0.5 * t) * 0.3) * env(t, dur, 0.004, 0.04) * vel
        return sweep_lp(buf, lambda s: 180 + 1600 * np.exp(-s * 9))

    def i_808(self, f, dur, vel=1.0):
        t = taxis(dur)
        ph = np.cumsum(f * (1 + 1.5 * np.exp(-t * 40)) / SR)
        return np.tanh(np.sin(TAU * ph) * 1.8) * env(t, dur, 0.002, 0.08) * np.exp(-t * 0.8) * vel

    def i_drone(self, f, dur, vel=1.0):
        """Horror drone: detuned saws with a "breathing" filter, plus wind."""
        t = taxis(dur)
        e = env(t, dur, 2, 2)
        buf = (saw(f * t) + saw(f * 1.007 * t + 0.3) + saw(f * 1.498 * t + 0.6) * 0.5) * 0.3 * e * vel
        buf = sweep_lp(buf, lambda s: 220 + 260 * (0.5 + 0.5 * np.sin(TAU * 0.07 * s)), block=512)
        wind = biquad(self.noise(len(t)), "bp", 500, 1.2)
        return buf + wind * 0.03 * (0.6 + 0.4 * np.sin(TAU * 0.11 * t)) * e * vel

    def i_swell(self, f, dur, vel=1.0):
        t = taxis(dur)
        tail = np.where(t > dur - 0.03, (dur - t) / 0.03, 1.0)
        return (np.sin(TAU * f * t) + 0.3 * np.sin(TAU * f * 2.01 * t)) * (t / dur) ** 2.5 * vel * tail

    # ---------- drums ----------
    def kick(self, v=1.0, tone=50, punch=90, length=0.35):
        t = taxis(length)
        return np.sin(TAU * (punch * np.exp(-t * 25) + tone) * t) * np.exp(-t * 9) * v

    def kick_soft(self, v=1.0):
        return self.kick(v * 0.8, tone=55, punch=50, length=0.25)

    def snare(self, v=1.0):
        t = taxis(0.22)
        n = biquad(self.noise(len(t)), "hp", 1200)
        return (n * 0.6 * np.exp(-t * 18) + np.sin(TAU * 185 * t) * 0.35 * np.exp(-t * 25)) * v

    def clap(self, v=1.0):
        t = taxis(0.25)
        n = biquad(self.noise(len(t)), "bp", 1300, 1.5)
        shape = np.where(t < 0.03, np.exp(-((t * 1000) % 10) / 3), np.exp(-(t - 0.03) * 16))
        return n * v * 1.4 * shape

    def rim(self, v=1.0):
        t = taxis(0.06)
        return (np.sin(TAU * 1700 * t) * 0.5 + np.sin(TAU * 820 * t) * 0.4) * np.exp(-t * 70) * v

    def hat(self, v=1.0, open_=False):
        t = taxis(0.35 if open_ else 0.06)
        return biquad(self.noise(len(t)) * np.exp(-t * (9 if open_ else 70)) * v, "hp", 7000)

    def shaker(self, v=1.0):
        t = taxis(0.09)
        return biquad(self.noise(len(t)) * np.sin(np.pi * t / 0.09) * v * 0.7, "hp", 5000)

    def brush(self, v=1.0):
        t = taxis(0.18)
        return biquad(self.noise(len(t)) * np.sin(np.pi * t / 0.18) * v * 0.5, "bp", 3500, 0.8)

    def ride(self, v=1.0):
        t = taxis(0.6)
        x = (self.noise(len(t)) * 0.5 + np.sin(TAU * 5100 * t) * 0.3 + np.sin(TAU * 7300 * t) * 0.2)
        return biquad(x * np.exp(-t * 6) * v, "hp", 3000)

    def timpani(self, v=1.0, f=70):
        t = taxis(1.2)
        x = (np.sin(TAU * f * t) + 0.5 * np.sin(TAU * f * 1.5 * t)) * np.exp(-t * 3.5) * v
        m = int(0.02 * SR)
        x[:m] += self.noise(m) * 0.3 * v
        return x

    def heart(self, v=1.0):
        t = taxis(0.5)
        t2 = np.maximum(0, t - 0.22)
        second = np.where(t > 0.22, np.sin(TAU * 44 * t2) * np.exp(-t2 * 18) * 0.7, 0.0)
        return (np.sin(TAU * 48 * t) * np.exp(-t * 18) + second) * v

    def tick(self, v=1.0, f=3200):
        t = taxis(0.03)
        return np.sin(TAU * f * t) * np.exp(-t * 200) * v

    def block(self, v=1.0, f=900):
        """Wood block — the show's ticking clock."""
        t = taxis(0.08)
        body = np.sin(TAU * f * t) * np.exp(-t * 60) + 0.4 * np.sin(TAU * f * 2.3 * t) * np.exp(-t * 90)
        click = biquad(self.noise(len(t)) * np.exp(-t * 400), "bp", 2500, 1.2)
        return (body + click * 0.5) * v

    def chip_noise(self, v=1.0):
        t = taxis(0.1)
        return biquad(self.noise(len(t)) * np.exp(-t * 30), "hp", 2000) * v

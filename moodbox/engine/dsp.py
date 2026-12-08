"""Basic audio processing: filters, envelopes, echo, reverb.

Everything is vectorised with numpy/scipy so a minute of music renders in a couple of seconds.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.signal import lfilter, oaconvolve

SR = 44100
TAU = 2 * np.pi


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def clamp(v, a, b):
    return max(a, min(b, v))


def taxis(dur: float) -> np.ndarray:
    """Time axis in seconds for a buffer of length dur."""
    n = max(1, int(dur * SR))
    return np.arange(n, dtype=np.float64) / SR


def env(t: np.ndarray, dur: float, a: float, r: float) -> np.ndarray:
    """Trapezoid envelope: attack a, release r towards the end of dur."""
    return np.maximum(0.0, np.minimum(np.minimum(t / a, 1.0), (dur - t) / r))


def saw(ph):
    return 2.0 * (ph - np.floor(ph + 0.5))


def tri(ph):
    return 2.0 * np.abs(2.0 * (ph - np.floor(ph + 0.5))) - 1.0


def sq(ph, w=0.5):
    return np.where((ph - np.floor(ph)) < w, 1.0, -1.0)


def biquad(x: np.ndarray, kind: str, freq: float, q: float = 0.707) -> np.ndarray:
    """RBJ biquad filter. kind: lp | hp | bp."""
    w = TAU * clamp(freq, 20, SR * 0.45) / SR
    cos, alpha = np.cos(w), np.sin(w) / (2 * q)
    if kind == "lp":
        b = [(1 - cos) / 2, 1 - cos, (1 - cos) / 2]
    elif kind == "hp":
        b = [(1 + cos) / 2, -(1 + cos), (1 + cos) / 2]
    else:
        b = [alpha, 0.0, -alpha]
    a = [1 + alpha, -2 * cos, 1 - alpha]
    return lfilter(b, a, x)


def sweep_lp(x: np.ndarray, cutoff, block: int = 128) -> np.ndarray:
    """One-pole low-pass whose cutoff(t) changes over the sound."""
    out = np.empty_like(x)
    y = 0.0
    for s in range(0, len(x), block):
        a = 1 - np.exp(-TAU * cutoff(s / SR) / SR)
        seg, _ = lfilter([a], [1, -(1 - a)], x[s:s + block], zi=[(1 - a) * y])
        out[s:s + block] = seg
        y = seg[-1]
    return out


def karplus(first: np.ndarray, n: int, decay: float, end: int) -> np.ndarray:
    """Karplus–Strong plucked string. first — the initial noise burst, one period long."""
    p = len(first)
    blocks = n // p + 2
    out = np.empty(blocks * p)
    out[:p] = first
    prev_last = 0.0
    shifted = np.empty(p)
    for k in range(1, blocks):
        blk = out[(k - 1) * p:k * p]
        shifted[0] = prev_last
        shifted[1:] = blk[:-1]
        d = decay if k * p <= end else 0.95
        prev_last = blk[-1]
        out[k * p:(k + 1) * p] = d * 0.5 * (blk + shifted)
    return out[:n]


def pingpong(left: np.ndarray, right: np.ndarray, d: int, fb: float = 0.38):
    """Ping-pong echo between channels: L[n] += fb·R[n−d], R[n] += fb·L[n−d]."""
    n = len(left)
    for s in range(d, n, d):
        e = min(n, s + d)
        left[s:e] += right[s - d:e - d] * fb
        right[s:e] += left[s - d:e - d] * fb
    return left, right


# ---------- Freeverb: its impulse response is computed once, then convolved ----------

def _comb(x: np.ndarray, d: int, room: float, damp: float) -> np.ndarray:
    n = len(x)
    y = np.zeros(n)
    f_prev = np.zeros(d)
    f_last = 0.0
    xin = np.concatenate([np.zeros(d), x])
    for s in range(0, n, d):
        e = min(n, s + d)
        m = e - s
        yb = xin[s:s + m] + room * f_prev[:m]
        fb, _ = lfilter([1 - damp], [1, -damp], yb, zi=[damp * f_last])
        y[s:e] = yb
        f_prev = np.zeros(d)
        f_prev[:m] = fb
        f_last = fb[-1]
    return y


def _allpass(x: np.ndarray, d: int) -> np.ndarray:
    n = len(x)
    out = np.empty(n)
    w_prev = np.zeros(d)
    for s in range(0, n, d):
        e = min(n, s + d)
        m = e - s
        wb = x[s:e] + 0.5 * w_prev[:m]
        out[s:e] = w_prev[:m] - x[s:e]
        w_prev = np.zeros(d)
        w_prev[:m] = wb
    return out


@lru_cache(maxsize=8)
def freeverb_ir(room: float, spread: int, seconds: float) -> np.ndarray:
    imp = np.zeros(int(seconds * SR))
    imp[0] = 0.015
    acc = np.zeros_like(imp)
    for d in (1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617):
        acc += _comb(imp, d + spread, room, 0.3)
    for d in (556, 441, 341, 225):
        acc = _allpass(acc, d + spread)
    return acc


def reverb(x: np.ndarray, room: float, spread: int) -> np.ndarray:
    ir = freeverb_ir(round(room, 2), spread, 3.5 if room > 0.85 else 2.2)
    return oaconvolve(x, ir)[:len(x)]

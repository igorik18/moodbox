"""Sampled instruments from optional packs.

A pack is a folder (or the content of moodbox-pack-*.zip) inside one of the instrument folders:

    instruments/
      vsco2/
        pack.json                 {"id": "vsco2", "name": {"en": …, "ru": …}, "license": …}
        harp/
          inst.json               {"id": "harp", "en": "Harp", "ru": "Арфа", "kind": "pluck",
                                   "roles": ["chords", "lead"], "moods": ["think", …],
                                   "samples": [{"file": "45.flac", "root": 45}, …]}
          45.flac …

kind:  pluck   — note rings out naturally, cut with a release after its length
       sustain — held note, looped with a crossfade when longer than the sample
       oneshot — percussion / effects; `root` set → tuned to the requested pitch, otherwise played as is
roles: chords, lead, bass, perc, fx.  Instrument ids inside the engine are "<pack>.<inst>".
"""
from __future__ import annotations

import json
import os
import sys
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from .dsp import SR

ROLES = ("chords", "lead", "bass", "perc", "fx")

# General MIDI programs for the MIDI export (packs may override with "gm")
GM = {
    "harp": 46, "violins_pizz": 45, "violins": 48, "violins_trem": 44, "cello_pizz": 45, "cellos": 42,
    "contrabass_pizz": 43, "horn": 60, "horn_stac": 60, "trumpet": 56, "trumpet_stac": 56, "tuba": 58,
    "flute": 73, "flute_stac": 73, "clarinet": 71, "clarinet_stac": 71, "oboe": 68, "glock": 9, "xylophone": 13,
    "marimba": 12, "celesta": 8, "musicbox": 10, "vibraphone": 11, "rhodes": 4, "harpsichord": 6, "clavinet": 7,
    "accordion": 21, "harmonica": 22, "nylon_guitar": 24, "steel_guitar": 25, "jazz_guitar": 26,
    "clean_guitar": 27, "muted_guitar": 28, "acoustic_bass": 32, "finger_bass": 33, "fretless_bass": 35,
    "slap_bass": 36, "synth_bass": 38, "choir": 52, "voice_oohs": 53, "brass_section": 61, "muted_trumpet": 59,
    "alto_sax": 65, "tenor_sax": 66, "pan_flute": 75, "whistle": 78, "ocarina": 79, "square_lead": 80,
    "saw_lead": 81, "warm_pad": 89, "banjo": 105, "kalimba": 108, "steel_drums": 114,
}
# percussion one-shots → General MIDI drum notes (channel 10)
GM_DRUM = {"triangle": 81, "sleighbells": 83, "tambourine": 54, "shaker_tamb": 70, "claves": 75, "cowbell": 56,
           "conga": 63, "guiro": 73}


@dataclass
class SampledInstrument:
    id: str                 # "<pack>.<inst>"
    pack: str
    names: dict
    kind: str
    roles: tuple
    moods: tuple
    folder: str
    samples: list           # [(root | None, filename)]
    place: str = "accent"   # fx: accent | riser | outro
    pattern: str = "offbeat"  # perc pattern
    gain: float = 1.0
    gm: int | None = None
    roots: np.ndarray = field(default=None, repr=False)

    def name(self, lang: str) -> str:
        return self.names.get(lang) or self.names.get("en") or self.id

    @property
    def pitched(self) -> bool:
        return any(r is not None for r, _ in self.samples)


def user_dir() -> str:
    """Where packs installed from the app go."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Moodbox", "instruments")


def search_dirs() -> list[str]:
    dirs = []
    env = os.environ.get("MOODBOX_INSTRUMENTS")
    if env:
        dirs += env.split(os.pathsep)
    dirs.append(user_dir())
    if getattr(sys, "frozen", False):
        dirs.append(os.path.join(os.path.dirname(sys.executable), "instruments"))
    else:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        dirs += [os.path.join(root, "instruments"), os.path.join(root, "build", "packs")]
    return [d for d in dirs if os.path.isdir(d)]


def _scan_pack(folder: str) -> list[SampledInstrument]:
    try:
        meta = json.load(open(os.path.join(folder, "pack.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []
    pid = str(meta.get("id") or os.path.basename(folder))
    out = []
    for sub in sorted(os.listdir(folder)):
        d = os.path.join(folder, sub)
        try:
            j = json.load(open(os.path.join(d, "inst.json"), encoding="utf-8"))
        except (OSError, ValueError, NotADirectoryError):
            continue
        samples = [(s.get("root"), s["file"]) for s in j.get("samples", [])
                   if os.path.exists(os.path.join(d, s["file"]))]
        if not samples:
            continue
        iid = j.get("id", sub)
        inst = SampledInstrument(
            id=f"{pid}.{iid}", pack=pid, names={"en": j.get("en", iid), "ru": j.get("ru", j.get("en", iid))},
            kind=j.get("kind", "pluck"), roles=tuple(j.get("roles", ["lead"])), moods=tuple(j.get("moods", [])),
            folder=d, samples=samples, place=j.get("place", "accent"), pattern=j.get("pattern", "offbeat"),
            gain=float(j.get("gain", 1.0)), gm=j.get("gm", GM.get(iid)))
        if inst.pitched:
            inst.roots = np.array([r for r, _ in samples if r is not None], dtype=float)
        out.append(inst)
    return out


_registry: dict[str, SampledInstrument] | None = None


def registry(refresh: bool = False) -> dict[str, SampledInstrument]:
    """All installed sampled instruments, first folder wins on duplicate ids."""
    global _registry
    if _registry is None or refresh:
        reg: dict[str, SampledInstrument] = {}
        for base in search_dirs():
            for name in sorted(os.listdir(base)):
                for inst in _scan_pack(os.path.join(base, name)):
                    reg.setdefault(inst.id, inst)
        _registry = reg
        _load.cache_clear()
    return _registry


def packs() -> dict[str, dict]:
    """pack id → {"name": …, "count": n, "folder": …} for the installed packs."""
    out: dict[str, dict] = {}
    for inst in registry().values():
        p = out.setdefault(inst.pack, {"count": 0, "folder": os.path.dirname(inst.folder)})
        p["count"] += 1
    for pid, p in out.items():
        try:
            p.update(json.load(open(os.path.join(p["folder"], "pack.json"), encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def install_zip(path: str) -> list[str]:
    """Unpack a moodbox-pack-*.zip into the user folder. Returns the pack folders added."""
    dest = user_dir()
    os.makedirs(dest, exist_ok=True)
    added = set()
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if not any(n.endswith("pack.json") for n in names):
            raise ValueError("not a Moodbox instrument pack (pack.json missing)")
        for n in names:
            target = os.path.realpath(os.path.join(dest, n))
            if not target.startswith(os.path.realpath(dest) + os.sep):
                raise ValueError(f"unsafe path in archive: {n}")
            if n.endswith("pack.json"):
                added.add(os.path.dirname(target))
        z.extractall(dest)
    registry(refresh=True)
    return sorted(added)


# ---------------------------------------------------------------- rendering

@lru_cache(maxsize=512)
def _load(path: str) -> np.ndarray:
    import soundfile as sf  # imported lazily: the app works without packs or soundfile
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != SR:
        n = int(len(x) * SR / sr)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def _midi(f: float) -> float:
    return 69 + 12 * np.log2(max(f, 1.0) / 440.0)


def _repitch(x: np.ndarray, ratio: float, n_out: int) -> np.ndarray:
    pos = np.arange(n_out, dtype=np.float64) * ratio
    pos = pos[pos < len(x) - 1]
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)


def _loop_to(x: np.ndarray, n: int) -> np.ndarray:
    """Stretch a held note to n samples by crossfade-looping its middle part."""
    if len(x) >= n:
        return x[:n]
    xf = int(0.12 * SR)
    a, b = int(len(x) * 0.35), int(len(x) * 0.85)
    if b - a < 3 * xf:
        return np.concatenate([x, np.zeros(n - len(x), np.float32)])
    body = x[a:b]
    out = x[:b].copy()
    ramp = np.linspace(0, 1, xf, dtype=np.float32)
    while len(out) < n:
        tail = out[-xf:] * (1 - ramp) + body[:xf] * ramp
        out = np.concatenate([out[:-xf], tail, body[xf:]])
    return out[:n]


def render(inst: SampledInstrument, f: float | None, dur: float, vel: float = 1.0, variant: int = 0) -> np.ndarray:
    """One note (or hit) as a mono buffer at SR."""
    if not inst.pitched or f is None:
        _, fn = inst.samples[variant % len(inst.samples)]
        x = _load(os.path.join(inst.folder, fn))
        return x * (vel * inst.gain)

    m = _midi(f)
    pitched = [(r, fn) for r, fn in inst.samples if r is not None]
    if inst.kind == "oneshot":  # tuned effect: closest sample, shifted at most ±6 semitones
        root, fn = min(pitched, key=lambda s: abs(s[0] - m))
        while m - root > 6:
            m -= 12
        while root - m > 6:
            m += 12
    else:
        root, fn = min(pitched, key=lambda s: (abs(s[0] - m), s[0] < m))
    x = _load(os.path.join(inst.folder, fn))
    ratio = 2 ** ((m - root) / 12)

    if inst.kind == "sustain":
        release = 0.3
        n = int((dur + release) * SR)
        src = _loop_to(x, int(n * ratio) + 2)
    elif inst.kind == "pluck":
        release = 0.45
        n = int((dur + release) * SR)
        src = x
    else:
        n = int(len(x) / ratio)
        src, release = x, 0.0
    y = _repitch(src, ratio, n)
    if release and len(y):
        k0 = min(len(y), int(dur * SR))
        rl = len(y) - k0
        if rl > 0:
            y[k0:] *= np.linspace(1, 0, rl, dtype=np.float32) ** 2
    a = min(len(y), 64)
    y[:a] *= np.linspace(0, 1, a, dtype=np.float32)  # no click if a sample starts off zero
    return y * (vel * inst.gain)


def candidates(mood: str, role: str) -> list[str]:
    """Installed instruments that fit a mood in a role (tagged by the pack)."""
    return [i.id for i in registry().values() if role in i.roles and (mood in i.moods or "*" in i.moods)]

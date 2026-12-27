"""Build the optional instrument packs that are published next to Moodbox.exe in each release.

    python tools/build_packs.py                       # all packs
    python tools/build_packs.py --only vsco2 --out dist/packs

Packs:
  vsco2     orchestra from VSCO 2 Community Edition (CC0) — downloaded from GitHub
  fluidr3   32 General MIDI instruments rendered from FluidR3_GM.sf2 (MIT) with fluidsynth
  freesound one-shot effects (gong, chimes, applause, risers…) from Freesound.org, CC0 only

Every pack is a folder of FLAC samples plus pack.json / inst.json (see moodbox/engine/sampler.py),
zipped as moodbox-pack-<id>.zip. Needs: numpy, scipy, soundfile; fluidsynth + FluidR3_GM.sf2 for fluidr3.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from moodbox.midi import MidiTrack, write_midi  # noqa: E402

SR = 44100
ALL = ["show", "think", "finale", "playful", "comic", "lofi", "noir", "trap", "horror", "sitcom", "news",
       "chiptune", "bright"]
UA = {"User-Agent": "moodbox-pack-builder/1.1"}

# ---------------------------------------------------------------- helpers

NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
DYN = {"ppp": 1, "pp": 2, "p": 3, "mp": 4, "mf": 5, "f": 6, "ff": 7, "fff": 8, "loud": 6}


def note_to_midi(name: str) -> int:
    m = re.fullmatch(r"([A-G])(#|b)?(-?\d)", name)
    n = NOTE[m.group(1)] + (1 if m.group(2) == "#" else -1 if m.group(2) == "b" else 0)
    return 12 * (int(m.group(3)) + 1) + n


def fetch(url: str, cache: str) -> str:
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, urllib.parse.quote(url, safe="")[-180:])
    if not os.path.exists(path):
        headers = dict(UA)
        token = os.environ.get("GITHUB_TOKEN")
        if token and url.startswith("https://api.github.com/"):
            headers["Authorization"] = f"Bearer {token}"  # anonymous API calls share one limit per CI address
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r, \
                        open(path + ".part", "wb") as f:
                    shutil.copyfileobj(r, f)
                break
            except OSError as e:  # includes HTTP errors and timeouts
                if attempt == 3 or getattr(e, "code", 0) == 404:
                    raise
                print(f"   ! {e}, trying again", flush=True)
                time.sleep(5 * (attempt + 1))
        os.replace(path + ".part", path)
    return path


def load_mono(path: str) -> np.ndarray:
    x, sr = sf.read(path, dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    if sr != SR:
        g = np.gcd(int(sr), SR)
        x = resample_poly(x, SR // g, int(sr) // g)
    return x


def prepare(x: np.ndarray, max_len: float, fade: float = 0.25, keep_pre: float = 0.004) -> np.ndarray:
    """Trim leading silence, cap length with a fade-out, normalise attack loudness."""
    peak = np.max(np.abs(x)) or 1.0
    above = np.nonzero(np.abs(x) > peak * 0.02)[0]
    start = max(0, (above[0] if len(above) else 0) - int(keep_pre * SR))
    x = x[start:]
    # drop the silent tail
    env = np.abs(x)
    above = np.nonzero(env > peak * 0.0015)[0]
    end = min(len(x), (above[-1] if len(above) else len(x)) + int(0.05 * SR))
    x = x[:min(end, int(max_len * SR))].copy()
    nf = min(len(x), int(fade * SR))
    x[len(x) - nf:] *= np.linspace(1, 0, nf) ** 2
    head = x[: int(0.4 * SR)]
    rms = np.sqrt(np.mean(head ** 2)) or 1.0
    x *= 0.18 / rms
    p = np.max(np.abs(x))
    if p > 0.98:
        x *= 0.98 / p
    return x.astype(np.float32)


def estimate_pitch(x: np.ndarray) -> int:
    """Rough fundamental via harmonic product spectrum — for pitched one-shots (bells, bowls, timpani)."""
    seg = x[int(0.05 * SR): int(0.05 * SR) + 2 ** 16]
    if len(seg) < 4096:
        seg = x[:2 ** 15]
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 2 ** 17))
    freqs = np.fft.rfftfreq(2 ** 17, 1 / SR)
    hps = spec.copy()
    for h in (2, 3):
        dec = spec[::h]
        hps[: len(dec)] *= dec
    lo, hi = np.searchsorted(freqs, 50), np.searchsorted(freqs, 2000)
    f0 = freqs[lo + int(np.argmax(hps[lo:hi]))]
    return int(round(69 + 12 * np.log2(f0 / 440)))


def save_instrument(pack_dir: str, spec: dict, samples: list[tuple[int | None, np.ndarray]]):
    d = os.path.join(pack_dir, spec["id"])
    os.makedirs(d, exist_ok=True)
    items = []
    for i, (root, x) in enumerate(sorted(samples, key=lambda s: (s[0] is None, s[0] or 0))):
        name = f"{root}.flac" if root is not None else f"{i + 1}.flac"
        sf.write(os.path.join(d, name), x, SR, subtype="PCM_16")
        items.append({"file": name, "root": root})
    meta = {k: v for k, v in spec.items() if k not in ("path", "pick", "vel", "max_len", "program", "range",
                                                          "step", "url", "urls", "pitched", "hold", "shift")}
    if "program" in spec:
        meta["gm"] = spec["program"]
    meta["samples"] = items
    with open(os.path.join(d, "inst.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"  {spec['id']:16s} {len(items):3d} samples")


def write_pack(pack_dir: str, meta: dict, license_text: str):
    with open(os.path.join(pack_dir, "pack.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    with open(os.path.join(pack_dir, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write(license_text)


def zip_pack(pack_dir: str, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    pid = os.path.basename(pack_dir)
    path = os.path.join(out_dir, f"moodbox-pack-{pid}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # FLAC is already compressed
        for root, _, files in os.walk(pack_dir):
            for fn in sorted(files):
                full = os.path.join(root, fn)
                z.write(full, os.path.join(pid, os.path.relpath(full, pack_dir)))
    print(f"→ {path}  {os.path.getsize(path) / 1e6:.1f} MB")
    return path


# ---------------------------------------------------------------- VSCO 2 CE (CC0)

VSCO_REPO = "sgossner/VSCO-2-CE"
VSCO_RAW = f"https://raw.githubusercontent.com/{VSCO_REPO}/master/"

# kind: pluck — natural decay; sustain — held notes (looped when longer than the sample)
# VSCO names notes with middle C = C3, so roots are shifted up an octave (shift=12) — except the harp,
# whose files use C4 (checked by pitch analysis of every sample).
VSCO = [
    dict(id="harp", ru="Арфа", en="Harp", path="Strings/Harp/", kind="pluck", max_len=4.0, shift=0,
         roles=["chords", "lead"], moods=["think", "finale", "bright", "playful", "horror", "lofi", "sitcom"]),
    dict(id="violins_pizz", ru="Скрипки пиццикато", en="Violins pizzicato", path="Strings/Violin Section/Pizz/",
         vel=2, kind="pluck", max_len=1.6, roles=["chords", "lead"],
         moods=["show", "think", "playful", "sitcom", "comic", "bright"]),
    dict(id="violins", ru="Скрипки", en="Violins", path="Strings/Violin Section/susVib/", vel=2, kind="sustain",
         max_len=6.0, roles=["chords", "lead"], moods=["finale", "news", "horror", "trap", "bright", "think"]),
    dict(id="violins_trem", ru="Скрипки тремоло", en="Violins tremolo", path="Strings/Violin Section/Trem/",
         vel=2, kind="sustain", max_len=6.0, roles=["chords"], moods=["horror", "news", "think"]),
    dict(id="cello_pizz", ru="Виолончели пиццикато", en="Cellos pizzicato", path="Strings/Cello Section/pizzT/",
         vel=2, kind="pluck", max_len=2.0, roles=["bass"], moods=["think", "sitcom", "playful", "noir", "show"]),
    dict(id="cellos", ru="Виолончели", en="Cellos", path="Strings/Cello Section/susvib/", vel=3, kind="sustain",
         max_len=6.0, roles=["bass", "chords"], moods=["horror", "finale", "news", "think"]),
    dict(id="contrabass_pizz", ru="Контрабас пиццикато", en="Double bass pizzicato",
         path="Strings/Solo Contrabass/Pizz/", vel=3, kind="pluck", max_len=2.5, roles=["bass"],
         moods=["noir", "lofi", "think", "sitcom", "show"]),
    dict(id="horn", ru="Валторна", en="French horn", path="Brass/F Horn/sus/", vel=2, kind="sustain", max_len=5.0,
         roles=["chords", "lead"], moods=["finale", "news", "think", "horror"]),
    dict(id="horn_stac", ru="Валторна стаккато", en="French horn staccato", path="Brass/F Horn/stac/", vel=2,
         kind="pluck", max_len=1.5, roles=["chords"], moods=["finale", "news", "comic"]),
    dict(id="trumpet", ru="Труба", en="Trumpet", path="Brass/Trumpet/sus/", vel=2, kind="sustain", max_len=5.0,
         roles=["lead"], moods=["finale", "news", "show"]),
    dict(id="trumpet_stac", ru="Труба стаккато", en="Trumpet staccato", path="Brass/Trumpet/stac/", vel=2,
         kind="pluck", max_len=1.2, roles=["lead", "chords"], moods=["finale", "show", "comic", "news"]),
    dict(id="tuba", ru="Туба", en="Tuba", path="Brass/Tuba/stac/", vel=2, kind="pluck", max_len=1.5,
         roles=["bass"], moods=["comic", "finale", "playful", "sitcom"]),
    dict(id="flute", ru="Флейта", en="Flute", path="Woodwinds/Flute/susvib/", kind="sustain", max_len=5.0,
         roles=["lead"], moods=["bright", "playful", "think", "lofi", "horror"]),
    dict(id="flute_stac", ru="Флейта стаккато", en="Flute staccato", path="Woodwinds/Flute/stac/", vel=2,
         kind="pluck", max_len=1.0, roles=["lead"], moods=["playful", "comic", "show", "sitcom"]),
    dict(id="clarinet", ru="Кларнет", en="Clarinet", path="Woodwinds/Clarinet/susLong/", vel=2, kind="sustain",
         max_len=5.0, roles=["lead"], moods=["noir", "lofi", "sitcom", "think"]),
    dict(id="clarinet_stac", ru="Кларнет стаккато", en="Clarinet staccato", path="Woodwinds/Clarinet/stac/",
         vel=2, kind="pluck", max_len=1.0, roles=["lead"], moods=["playful", "sitcom", "comic", "show"]),
    dict(id="oboe", ru="Гобой", en="Oboe", path="Woodwinds/Oboe/Vib/", vel=1, kind="sustain", max_len=5.0,
         roles=["lead"], moods=["bright", "think", "horror"]),
    dict(id="glock", ru="Глокеншпиль", en="Glockenspiel", path="Percussion/Glock/", kind="pluck", max_len=3.0,
         roles=["lead"], moods=["show", "bright", "playful", "finale"]),
    dict(id="xylophone", ru="Ксилофон", en="Xylophone", path="Percussion/Xylo/", kind="pluck", max_len=1.5,
         roles=["lead"], moods=["show", "playful", "comic", "sitcom"]),
    dict(id="marimba", ru="Маримба", en="Marimba", path="Percussion/Marimba/", kind="pluck", max_len=2.0,
         roles=["lead", "chords"], moods=["show", "playful", "bright", "think", "lofi"]),
]

# unpitched one-shots: role perc (pattern hits) or fx (accents, risers)
VSCO_ONESHOTS = [
    dict(id="triangle", ru="Треугольник", en="Triangle", role="perc", files=["Percussion/Triangle3-HitM_v1_rr1_Sum.wav"],
         max_len=2.0, moods=["show", "bright", "playful", "finale"], pattern="offbeat"),
    dict(id="sleighbells", ru="Бубенцы", en="Sleigh bells", role="perc",
         files=["Percussion/Sleighbells_Hit_v1_rr1_Mid.wav", "Percussion/Sleighbells_Hit_v1_rr2_Mid.wav"],
         max_len=1.2, moods=["playful", "bright", "show"], pattern="eighths"),
    dict(id="tambourine", ru="Бубен", en="Tambourine", role="perc",
         files=["Percussion/Tamb1-Hit_v1_rr1_Sum.wav", "Percussion/Tamb1-Hit_v1_rr2_Sum.wav"], max_len=1.0,
         moods=["show", "comic", "playful", "sitcom", "finale"], pattern="backbeat"),
    dict(id="shaker_tamb", ru="Шейкер-бубен", en="Tambourine shake", role="perc",
         files=["Percussion/Tamb1-Shake_v1_rr1_Sum.wav", "Percussion/Tamb1-Shake_v1_rr2_Sum.wav"], max_len=0.8,
         moods=["lofi", "sitcom", "bright"], pattern="eighths"),
    dict(id="claves", ru="Клавесы", en="Claves", role="perc",
         files=["Percussion/Claves1_Hit_v1_rr1_Sum.wav", "Percussion/Claves1_Hit_v1_rr2_Sum.wav"], max_len=0.6,
         moods=["think", "noir", "playful", "sitcom"], pattern="clave"),
    dict(id="cowbell", ru="Ковбелл", en="Cowbell", role="perc",
         files=["Percussion/Cowbell1_Hit_v2_rr1_Sum.wav", "Percussion/Cowbell1_Hit_v2_rr2_Sum.wav"], max_len=0.8,
         moods=["comic", "show"], pattern="quarters"),
    dict(id="conga", ru="Конга", en="Conga", role="perc",
         files=["Percussion/Conga-HitN_v2_rr1_Sum.wav", "Percussion/Conga-HitN_v2_rr2_Sum.wav",
                "Percussion/Quinto-HitN_v2_rr1_Sum.wav", "Percussion/Tumba-HitN_v2_rr1_Sum.wav"], max_len=0.9,
         moods=["show", "sitcom", "lofi", "playful", "bright"], pattern="tumbao"),
    dict(id="guiro", ru="Гуиро", en="Guiro", role="perc",
         files=["Percussion/Guiro-Hit_v1_rr1_Sum.wav", "Percussion/Guiro-Hit_v1_rr2_Sum.wav"], max_len=0.8,
         moods=["sitcom", "playful", "comic"], pattern="backbeat"),
    dict(id="gong", ru="Гонг", en="Gong", role="fx", place="accent", files=["Percussion/gongHit_f.wav"],
         max_len=7.0, moods=["finale", "horror", "noir", "trap"]),
    dict(id="crash", ru="Тарелка", en="Crash cymbal", role="fx", place="accent",
         files=["Percussion/cymbal-crash1_mf_rr1.wav", "Percussion/cymbal-crash1_mf_rr2.wav"], max_len=4.0,
         moods=["finale", "news", "comic", "show"]),
    dict(id="cymbal_swell", ru="Нарастание тарелки", en="Cymbal swell", role="fx", place="riser",
         files=["Percussion/susCymb1-cresc-Short_v1.wav", "Percussion/susCymb1-cresc-Median_v1.wav"], max_len=8.0,
         moods=["finale", "news", "horror", "think", "trap"]),
    dict(id="bell_tree", ru="Бубенцовое дерево", en="Bell tree", role="fx", place="accent",
         files=["Percussion/BellTree_Stroke1_v1_Sum.wav", "Percussion/BellTree_Stroke2_v1_Sum.wav"], max_len=4.0,
         moods=["show", "bright", "playful", "think", "finale"]),
    dict(id="ratchet", ru="Трещотка", en="Ratchet", role="fx", place="accent",
         files=["Percussion/Ratchet1-Fast_v1_rr1_Sum.wav"], max_len=2.0, moods=["comic", "sitcom"]),
]

# pitched one-shots (pitch estimated, then tuned to the chord when played)
VSCO_PITCHED_FX = [
    dict(id="timpani_roll", ru="Литавры тремоло", en="Timpani roll", role="fx", place="riser",
         files=["Percussion/Timpani/Rolls/Timpani2_Roll_v3_rr1_Sum.wav",
                "Percussion/Timpani/Rolls/Timpani3_Roll_v3_rr1_Sum.wav"], max_len=6.0,
         moods=["finale", "news", "horror"]),
    dict(id="timpani", ru="Литавры", en="Timpani", role="fx", place="accent",
         files=["Percussion/Timpani/Timpani1_Hit_v3_rr1_Sum.wav", "Percussion/Timpani/Timpani2_Hit_v3_rr1_Sum.wav",
                "Percussion/Timpani/Timpani3_Hit_v3_rr1_Sum.wav"], max_len=4.0, moods=["finale", "news", "horror"]),
    dict(id="tubular_bells", ru="Колокола", en="Tubular bells", role="fx", place="accent",
         files=["Percussion/TB_hit_C4_v4_rr1.wav", "Percussion/TB_hit_G4_v4_rr1.wav",
                "Percussion/TB_hit_C5_v4_rr1.wav", "Percussion/TB_hit_F5_v3_rr1.wav"], max_len=7.0,
         moods=["finale", "horror", "think"], roots=[72, 79, 84, 89]),
]

VSCO_LICENSE = """Samples from VSCO 2 Community Edition by Versilian Studios (Sam Gossner)
https://github.com/sgossner/VSCO-2-CE — released under Creative Commons Zero (CC0 1.0), public domain.
Converted to mono FLAC, trimmed and level-matched for Moodbox.
"""


def vsco_tree(cache: str) -> list[str]:
    path = fetch(f"https://api.github.com/repos/{VSCO_REPO}/git/trees/master?recursive=1", cache)
    tree = json.load(open(path, encoding="utf-8"))
    return [t["path"] for t in tree["tree"] if t["type"] == "blob" and t["path"].lower().endswith(".wav")]


def pick_layers(files: list[str], vel: int | None) -> dict[int, str]:
    """One file per note: the velocity layer closest to `vel` (or mf/middle), first round-robin."""
    by_note: dict[int, list] = {}
    for p in files:
        base = os.path.basename(p)
        m = re.search(r"_([A-G]#?-?\d)(?=[_.])", base)
        if not m:
            continue
        midi = note_to_midi(m.group(1))
        lv = re.search(r"_v(\d+)", base)
        dyn = re.search(r"_(ppp|pp|p|mp|mf|f|ff|fff|loud)(?=[_.])", base)
        layer = int(lv.group(1)) if lv else DYN.get(dyn.group(1), 5) if dyn else 5
        rr = re.search(r"(?:rr|RR|_)(\d+)(?:_sum|_Sum|_Main)?\.wav$", base)
        by_note.setdefault(midi, []).append((layer, int(rr.group(1)) if rr else 1, p))
    out = {}
    for midi, opts in by_note.items():
        target = vel if vel is not None else 5
        opts.sort(key=lambda o: (abs(o[0] - target), o[1]))
        out[midi] = opts[0][2]
    return out


def build_vsco(work: str, cache: str) -> str:
    pack = os.path.join(work, "vsco2")
    shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack)
    files = vsco_tree(cache)
    print("VSCO 2 CE")
    for spec in VSCO:
        chosen = pick_layers([f for f in files if f.startswith(spec["path"])], spec.get("vel"))
        samples = []
        for midi, p in sorted(chosen.items()):
            x = load_mono(fetch(VSCO_RAW + urllib.parse.quote(p), cache))
            samples.append((midi + spec.get("shift", 12), prepare(x, spec["max_len"], fade=0.3 if spec["kind"] == "sustain" else 0.15)))
        save_instrument(pack, spec, samples)
    for spec in VSCO_ONESHOTS + VSCO_PITCHED_FX:
        samples = []
        for i, p in enumerate(spec["files"]):
            x = prepare(load_mono(fetch(VSCO_RAW + urllib.parse.quote(p), cache)), spec["max_len"], fade=0.4)
            root = None
            if spec in VSCO_PITCHED_FX:
                root = spec["roots"][i] if "roots" in spec else estimate_pitch(x)
            samples.append((root, x))
        s = dict(spec, kind="oneshot", roles=[spec["role"]])
        del s["role"]
        s.pop("files")
        s.pop("roots", None)
        save_instrument(pack, s, samples)
    write_pack(pack, {"id": "vsco2", "name": {"ru": "Оркестр VSCO 2", "en": "VSCO 2 Orchestra"},
                      "license": "CC0-1.0", "source": "https://github.com/sgossner/VSCO-2-CE"}, VSCO_LICENSE)
    return pack


# ---------------------------------------------------------------- FluidR3 GM (MIT), rendered with fluidsynth

# program numbers are General MIDI (0-based)
FLUID = [
    dict(id="celesta", program=8, ru="Челеста", en="Celesta", kind="pluck", range=(60, 96),
         roles=["chords", "lead"], moods=["show", "think", "bright", "playful", "horror"]),
    dict(id="musicbox", program=10, ru="Музыкальная шкатулка", en="Music box", kind="pluck", range=(60, 96),
         roles=["lead"], moods=["playful", "horror", "bright", "trap"]),
    dict(id="vibraphone", program=11, ru="Вибрафон", en="Vibraphone", kind="pluck", range=(53, 89),
         roles=["chords", "lead"], moods=["noir", "lofi", "think", "sitcom"]),
    dict(id="rhodes", program=4, ru="Родес", en="Rhodes", kind="pluck", range=(41, 84),
         roles=["chords"], moods=["lofi", "noir", "think", "sitcom", "trap"]),
    dict(id="harpsichord", program=6, ru="Клавесин", en="Harpsichord", kind="pluck", range=(41, 84),
         roles=["chords", "lead"], moods=["playful", "comic", "sitcom"]),
    dict(id="clavinet", program=7, ru="Клавинет", en="Clavinet", kind="pluck", range=(41, 84),
         roles=["chords"], moods=["show", "comic", "sitcom"]),
    dict(id="accordion", program=21, ru="Аккордеон", en="Accordion", kind="sustain", range=(48, 84),
         roles=["chords", "lead"], moods=["sitcom", "playful"]),
    dict(id="harmonica", program=22, ru="Губная гармошка", en="Harmonica", kind="sustain", range=(55, 84),
         roles=["lead"], moods=["sitcom", "lofi"]),
    dict(id="nylon_guitar", program=24, ru="Классическая гитара", en="Nylon guitar", kind="pluck", range=(40, 79),
         roles=["chords", "lead"], moods=["lofi", "bright", "playful", "sitcom", "think"]),
    dict(id="steel_guitar", program=25, ru="Акустическая гитара", en="Steel guitar", kind="pluck", range=(40, 79),
         roles=["chords"], moods=["bright", "playful", "sitcom"]),
    dict(id="jazz_guitar", program=26, ru="Джазовая гитара", en="Jazz guitar", kind="pluck", range=(40, 79),
         roles=["chords", "lead"], moods=["noir", "lofi", "sitcom"]),
    dict(id="clean_guitar", program=27, ru="Электрогитара", en="Clean electric guitar", kind="pluck",
         range=(40, 79), roles=["chords", "lead"], moods=["show", "lofi", "comic", "trap"]),
    dict(id="muted_guitar", program=28, ru="Гитара с приглушением", en="Muted guitar", kind="pluck",
         range=(40, 72), roles=["chords"], moods=["show", "comic", "news", "think"]),
    dict(id="acoustic_bass", program=32, ru="Акустический бас", en="Acoustic bass", kind="pluck", range=(28, 55),
         roles=["bass"], moods=["noir", "lofi", "sitcom", "think"]),
    dict(id="finger_bass", program=33, ru="Бас-гитара", en="Electric bass", kind="pluck", range=(28, 55),
         roles=["bass"], moods=["show", "comic", "bright", "playful"]),
    dict(id="fretless_bass", program=35, ru="Безладовый бас", en="Fretless bass", kind="pluck", range=(28, 55),
         roles=["bass"], moods=["lofi", "think", "noir"]),
    dict(id="slap_bass", program=36, ru="Слэп-бас", en="Slap bass", kind="pluck", range=(28, 55),
         roles=["bass"], moods=["show", "comic"]),
    dict(id="synth_bass", program=38, ru="Синтезаторный бас", en="Synth bass", kind="pluck", range=(28, 55),
         roles=["bass"], moods=["news", "chiptune", "comic"]),
    dict(id="choir", program=52, ru="Хор «а»", en="Choir aahs", kind="sustain", range=(48, 79),
         roles=["chords"], moods=["horror", "finale", "trap"]),
    dict(id="voice_oohs", program=53, ru="Голоса «у»", en="Voice oohs", kind="sustain", range=(48, 79),
         roles=["chords"], moods=["lofi", "think", "trap", "bright"]),
    dict(id="brass_section", program=61, ru="Духовая секция", en="Brass section", kind="sustain", range=(48, 79),
         roles=["chords"], moods=["finale", "news", "comic", "show"]),
    dict(id="muted_trumpet", program=59, ru="Труба с сурдиной", en="Muted trumpet", kind="sustain",
         range=(55, 84), roles=["lead"], moods=["noir", "sitcom", "show"]),
    dict(id="alto_sax", program=65, ru="Альт-саксофон", en="Alto sax", kind="sustain", range=(49, 81),
         roles=["lead"], moods=["noir", "lofi", "sitcom"]),
    dict(id="tenor_sax", program=66, ru="Тенор-саксофон", en="Tenor sax", kind="sustain", range=(44, 76),
         roles=["lead"], moods=["noir", "lofi"]),
    dict(id="pan_flute", program=75, ru="Пан-флейта", en="Pan flute", kind="sustain", range=(60, 91),
         roles=["lead"], moods=["think", "bright", "lofi"]),
    dict(id="whistle", program=78, ru="Свист", en="Whistle", kind="sustain", range=(60, 91),
         roles=["lead"], moods=["playful", "sitcom", "show"]),
    dict(id="ocarina", program=79, ru="Окарина", en="Ocarina", kind="sustain", range=(60, 91),
         roles=["lead"], moods=["playful", "bright", "think"]),
    dict(id="square_lead", program=80, ru="Квадратный лид", en="Square lead", kind="sustain", range=(48, 91),
         roles=["lead", "chords"], moods=["chiptune", "comic"]),
    dict(id="saw_lead", program=81, ru="Пила-лид", en="Saw lead", kind="sustain", range=(48, 91),
         roles=["lead"], moods=["trap", "chiptune", "news"]),
    dict(id="warm_pad", program=89, ru="Тёплый пэд", en="Warm pad", kind="sustain", range=(41, 84),
         roles=["chords"], moods=["lofi", "trap", "horror", "think"]),
    dict(id="banjo", program=105, ru="Банджо", en="Banjo", kind="pluck", range=(48, 84),
         roles=["chords", "lead"], moods=["playful", "comic", "sitcom"]),
    dict(id="kalimba", program=108, ru="Калимба", en="Kalimba", kind="pluck", range=(55, 91),
         roles=["lead"], moods=["lofi", "bright", "playful", "think"]),
    dict(id="steel_drums", program=114, ru="Стил-драм", en="Steel drums", kind="pluck", range=(55, 91),
         roles=["lead", "chords"], moods=["bright", "playful", "show"]),
]

FLUID_LICENSE = """Instruments rendered from FluidR3_GM.sf2 by Frank Wen and contributors
(fluid-soundfont 3.1). Released under the MIT License:

Copyright (c) 2000-2002, 2008 Frank Wen <getfrank@gmail.com>
Copyright (c) 2008 Toby Smithe

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions
of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
IN THE SOFTWARE.
"""

SLOT = 7.0  # seconds between rendered notes


def build_fluid(work: str, sf2: str, fluidsynth: str) -> str:
    pack = os.path.join(work, "fluidr3")
    shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack)
    print("FluidR3 GM")
    tmp = tempfile.mkdtemp()
    for spec in FLUID:
        lo, hi = spec["range"]
        notes = list(range(lo, hi + 1, 3))
        held = 1.6 if spec["kind"] == "pluck" else 5.4
        bpm = 60.0  # one beat = one second → easy slicing
        tr = MidiTrack(spec["id"], channel=0, program=spec["program"])
        for i, m in enumerate(notes):
            tr.note(i * SLOT, held, m, 100)
        mid = os.path.join(tmp, spec["id"] + ".mid")
        wav = os.path.join(tmp, spec["id"] + ".wav")
        write_midi(mid, [tr], bpm)
        subprocess.run([fluidsynth, "-ni", "-q", "-g", "0.6", "-r", str(SR), "-o", "synth.reverb.active=0",
                        "-o", "synth.chorus.active=0", "-F", wav, sf2, mid], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        x = load_mono(wav)
        samples = []
        for i, m in enumerate(notes):
            seg = x[int(i * SLOT * SR): int((i + 1) * SLOT * SR)]
            samples.append((m, prepare(seg, 3.2 if spec["kind"] == "pluck" else 6.0,
                                       fade=0.2 if spec["kind"] == "pluck" else 0.35)))
        save_instrument(pack, spec, samples)
    shutil.rmtree(tmp, ignore_errors=True)
    write_pack(pack, {"id": "fluidr3", "name": {"ru": "General MIDI (FluidR3)", "en": "General MIDI (FluidR3)"},
                      "license": "MIT", "source": "https://member.keymusician.com/Member/FluidR3_GM/"},
               FLUID_LICENSE)
    return pack


# ---------------------------------------------------------------- Freesound (CC0 only)

# (sound id, user id, author, title) — every one is licensed CC0 on freesound.org
FREESOUND = [
    dict(id="black_gong", ru="Тёмный гонг", en="Dark gong", place="accent", max_len=9.0,
         moods=["horror", "noir", "think", "trap"], sounds=[(473523, "sleepCircle")]),
    dict(id="wind_chimes", ru="Музыка ветра", en="Wind chimes", place="accent", max_len=7.0,
         moods=["think", "bright", "lofi", "playful"], sounds=[(169281, "Mark_Ward")]),
    dict(id="singing_bowl", ru="Поющая чаша", en="Singing bowl", place="accent", max_len=8.0, pitched=True,
         moods=["think", "lofi", "horror"], sounds=[(616335, "Rimych")]),
    dict(id="crystal_bell", ru="Хрустальный колокольчик", en="Crystal bell", place="accent", max_len=2.5,
         pitched=True, moods=["show", "bright", "playful", "think"], sounds=[(614832, "arseniiv"),
                                                                            (549897, "Tairblenn")]),
    dict(id="harp_gliss", ru="Глиссандо арфы", en="Harp glissando", place="accent", max_len=6.0,
         moods=["show", "finale", "bright", "playful"], sounds=[(610703, "oggraphics")]),
    dict(id="reverse_cymbal", ru="Обратная тарелка", en="Reverse cymbal", place="riser", max_len=9.0,
         moods=["news", "trap", "finale", "comic"], sounds=[(383903, None), (774635, "loganzsound")]),
    dict(id="applause", ru="Аплодисменты", en="Applause", place="outro", max_len=6.0,
         moods=["finale", "show"], sounds=[(468302, "Kriptonauta001")]),
    dict(id="crowd_cheer", ru="Ликование зала", en="Crowd cheer", place="outro", max_len=8.0,
         moods=["finale"], sounds=[(678541, "mglennsound")]),
    dict(id="impact_roll", ru="Барабанная дробь", en="Drum roll", place="riser", max_len=4.0,
         moods=["show", "finale", "news"], sounds=[(535607, "XHALE303")]),
]


def freesound_preview(sound_id: int, cache: str) -> tuple[str, str]:
    """Resolve the HQ preview of a sound from its public page and check that it is CC0."""
    page = fetch(f"https://freesound.org/s/{sound_id}/", cache)
    html = open(page, encoding="utf-8", errors="replace").read()
    if "creativecommons.org/publicdomain/zero" not in html:
        raise RuntimeError(f"freesound {sound_id}: not CC0 any more — skipping")
    m = re.search(r'https://cdn\.freesound\.org/previews/\d+/' + str(sound_id) + r'_\d+-lq\.mp3', html)
    if not m:
        raise RuntimeError(f"freesound {sound_id}: preview not found")
    url = m.group(0).replace("-lq.mp3", "-hq.mp3")
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    return fetch(url, cache), (title.group(1).strip() if title else str(sound_id))


def build_freesound(work: str, cache: str) -> str:
    pack = os.path.join(work, "freesound")
    shutil.rmtree(pack, ignore_errors=True)
    os.makedirs(pack)
    print("Freesound CC0")
    credits = []
    for spec in FREESOUND:
        samples = []
        for sid, _user in spec["sounds"]:
            try:
                path, title = freesound_preview(sid, cache)
            except Exception as e:  # noqa: BLE001
                print("   !", e)
                continue
            x = prepare(load_mono(path), spec["max_len"], fade=0.6)
            samples.append((estimate_pitch(x) if spec.get("pitched") else None, x))
            credits.append(f"https://freesound.org/s/{sid}/  {title}")
        if samples:
            s = {k: v for k, v in spec.items() if k != "sounds"}
            s.update(kind="oneshot", roles=["fx"])
            save_instrument(pack, s, samples)
    write_pack(pack, {"id": "freesound", "name": {"ru": "Эффекты Freesound", "en": "Freesound effects"},
                      "license": "CC0-1.0", "source": "https://freesound.org"},
               "Sound effects from Freesound.org, all released under Creative Commons Zero (CC0 1.0).\n"
               "Attribution is not required; the sources are listed for reference:\n\n" + "\n".join(credits) + "\n")
    return pack


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", choices=["vsco2", "fluidr3", "freesound"])
    ap.add_argument("--work", default="build/packs", help="unpacked packs (can be used directly as instruments/)")
    ap.add_argument("--out", default="dist/packs", help="where the zip files go")
    ap.add_argument("--cache", default="build/pack-cache", help="download cache")
    ap.add_argument("--sf2", default="/usr/share/sounds/sf2/FluidR3_GM.sf2")
    ap.add_argument("--fluidsynth", default="fluidsynth")
    a = ap.parse_args(argv)
    todo = a.only or ["vsco2", "fluidr3", "freesound"]
    os.makedirs(a.work, exist_ok=True)
    for pid in todo:
        if pid == "vsco2":
            p = build_vsco(a.work, a.cache)
        elif pid == "fluidr3":
            p = build_fluid(a.work, a.sf2, a.fluidsynth)
        else:
            p = build_freesound(a.work, a.cache)
        zip_pack(p, a.out)


if __name__ == "__main__":
    main()

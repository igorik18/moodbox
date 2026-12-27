"""Track generation in separate processes so the UI and the audio never stutter."""
from __future__ import annotations

import secrets
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor

from .engine import compose
from .engine import sampler

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_packs_stamp = 0  # per process: which pack installation the registry reflects


def new_seed() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(5))


def job(mood: str, seed: str, intensity: float, palette: dict | None = None, packs_stamp: int = 0,
        word: str | None = None):
    global _packs_stamp
    if packs_stamp != _packs_stamp:  # a pack was added in the app: rescan the instrument folders
        sampler.registry(refresh=True)
        _packs_stamp = packs_stamp
    track = compose(mood, seed, None, intensity=intensity, fades=False, palette=palette, word=word)
    return track.audio, track.info


class Generator:
    def __init__(self):
        self.packs_stamp = 0
        try:
            self.pool = ProcessPoolExecutor(max_workers=2)
            self.pool.submit(int, 0).result(timeout=60)  # warm-up: processes start right away
            self.pool.submit(job, "chiptune", "warmup", 1.0)  # and import numpy/scipy
            self.kind = "processes"
        except Exception:  # noqa: BLE001
            self.pool = ThreadPoolExecutor(max_workers=1)
            self.kind = "threads"

    def packs_changed(self):
        self.packs_stamp += 1
        sampler.registry(refresh=True)

    def submit(self, mood: str, seed: str, intensity: float, palette: dict | None = None,
               word: str | None = None) -> Future:
        args = (job, mood, seed, intensity, palette, self.packs_stamp, word)
        try:
            return self.pool.submit(*args)
        except Exception:  # noqa: BLE001 — the pool broke (a process died): fall back to threads
            self.pool = ThreadPoolExecutor(max_workers=1)
            self.kind = "threads"
            return self.pool.submit(*args)

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

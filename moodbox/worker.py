"""Генерация треков в отдельных процессах, чтобы интерфейс и звук не подтормаживали."""
from __future__ import annotations

import secrets
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor

from .engine import compose

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_seed() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(5))


def job(mood: str, seed: str, intensity: float):
    track = compose(mood, seed, None, intensity=intensity, fades=False)
    return track.audio, track.info


class Generator:
    def __init__(self):
        try:
            self.pool = ProcessPoolExecutor(max_workers=2)
            self.pool.submit(int, 0).result(timeout=60)  # прогрев: процессы стартуют заранее
            self.pool.submit(job, "chiptune", "warmup", 1.0)  # и подгружают numpy/scipy
            self.kind = "процессы"
        except Exception:  # noqa: BLE001
            self.pool = ThreadPoolExecutor(max_workers=1)
            self.kind = "потоки"

    def submit(self, mood: str, seed: str, intensity: float) -> Future:
        try:
            return self.pool.submit(job, mood, seed, intensity)
        except Exception:  # noqa: BLE001 — пул сломался (процесс упал): переходим на потоки
            self.pool = ThreadPoolExecutor(max_workers=1)
            self.kind = "потоки"
            return self.pool.submit(job, mood, seed, intensity)

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

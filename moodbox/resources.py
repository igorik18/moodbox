"""Пути к ресурсам — и из исходников, и из собранного PyInstaller exe."""
from __future__ import annotations

import os
import sys


def base_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def icon_path() -> str | None:
    for name in ("icon.ico", "icon.png"):
        p = os.path.join(base_dir(), "assets", name)
        if os.path.exists(p):
            return p
    return None

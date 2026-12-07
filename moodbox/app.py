"""Запуск окна плеера."""
from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from .resources import icon_path
    from .ui.main_window import MainWindow

    if sys.platform == "win32":  # своя иконка в панели задач, а не иконка python.exe
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("moodbox.player")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setApplicationName("Moodbox")
    app.setStyle("Fusion")
    ip = icon_path()
    if ip:
        app.setWindowIcon(QIcon(ip))
    w = MainWindow()
    w.show()
    return app.exec()

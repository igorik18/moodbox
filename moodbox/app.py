"""Starting the player window."""
from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from . import i18n
    from .resources import icon_path
    from .ui.main_window import MainWindow

    i18n.set_lang(str(QSettings("Moodbox", "Moodbox").value("lang", "") or i18n.detect()))
    if sys.platform == "win32":  # our own taskbar icon instead of python.exe's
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

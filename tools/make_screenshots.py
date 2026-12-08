"""Window screenshots for the README, in English and Russian: docs/<lang>/screen-*.png.

    QT_QPA_PLATFORM=offscreen python tools/make_screenshots.py

Tracks are composed with fixed seeds and fed to the mixer by hand, so no sound card is needed."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from moodbox import i18n  # noqa: E402
from moodbox.engine import compose  # noqa: E402

SHOTS = [("show", "K7Q2X"), ("think", "MV3PA"), ("finale", "R8D2C"), ("lofi", "LZ4TW"), ("horror", "N7XQE"),
         ("chiptune", "C2HRP")]


def pump(w, seconds=1.2):
    for _ in range(int(seconds * 44100 / 1024)):
        w.mixer.render(1024)
    for _ in range(40):
        w.viz._tick()


def play(w, mood, seed):
    w._select_mood(mood, initial=True)
    w.mood_id = mood
    tr = compose(mood, seed, None, fades=False)
    w.mixer.paused = False
    w.mixer.jump(tr.audio, tr.info, w.epoch, fade=0.01)
    pump(w, 0.3)  # the mixer starts the track and reports it to the window
    w.mixer.current().pos = int(len(tr.audio) * 0.38)
    pump(w, 1.5)
    w._tick()
    w.btn_play.set_icon("pause")


def main():
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, os.path.join(ROOT, "build", "qs"))
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    from moodbox.ui.lineup import LineupDialog
    from moodbox.ui.main_window import MainWindow
    for lang in i18n.LANGS:
        i18n.set_lang(lang)
        out = os.path.join(ROOT, "docs", lang)
        os.makedirs(out, exist_ok=True)
        w = MainWindow()
        w.out.close()
        w.out.backend = "PortAudio"  # the build machine may have no sound card — show the normal status
        w._set_status()
        w.resize(470, 880)
        w.show()
        for mood, seed in SHOTS:
            w.history.clear()
            play(w, mood, seed)
            app.processEvents()
            w.grab().save(os.path.join(out, f"screen-{mood}.png"))
        # history: a few tracks in a row
        w.history.clear()
        for mood, seed in [("show", "T4K9P"), ("show", "B7WQX"), ("think", "Q2MZD"), ("show", "Y8LCR"),
                           ("finale", "H3NVA")]:
            play(w, mood, seed)
        scroll = w.history.parentWidget().parentWidget().parentWidget()
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        app.processEvents()
        w.grab().save(os.path.join(out, "screen-history.png"))
        # instruments dialog
        dlg = LineupDialog(w.settings, "show", "#FFB020", w)
        dlg.resize(500, 760)
        dlg.show()
        app.processEvents()
        dlg.grab().save(os.path.join(out, "screen-lineup.png"))
        dlg.close()
        w.gen.shutdown()
        w.close()
    print("ok")


if __name__ == "__main__":
    main()

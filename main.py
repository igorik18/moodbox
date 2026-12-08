"""Entry point: `python main.py` — the player, `python main.py --render show ...` — render to WAV/MIDI."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()  # needed in the exe: tracks are composed in child processes
    if len(sys.argv) > 1 and sys.argv[1].startswith("--"):
        from moodbox.cli import run
        sys.exit(run(sys.argv[1:]))
    from moodbox.app import main
    sys.exit(main())

"""Точка входа: `python main.py` — плеер, `python main.py --render show ...` — рендер в WAV."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()  # нужно для exe: генерация идёт в дочерних процессах
    if len(sys.argv) > 1 and sys.argv[1].startswith("--"):
        from moodbox.cli import run
        sys.exit(run(sys.argv[1:]))
    from moodbox.app import main
    sys.exit(main())

import sys

from .cli import run
from .app import main

if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]) if len(sys.argv) > 1 else main())

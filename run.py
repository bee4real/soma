"""Start Soma.  pythonw run.py            open Soma and show the bubble
               pythonw run.py --startup  only the bubble (used at Windows sign-in)
               python  run.py --server   server only, no bubble (for testing)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from soma import desktop  # noqa: E402

if __name__ == "__main__":
    desktop.main(sys.argv[1:])

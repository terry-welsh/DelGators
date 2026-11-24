"""DelGators checkout entry point (Python 3.11+)."""
import sys

if sys.version_info < (3, 11):
    sys.exit("DelGators requires Python 3.11 or newer. Install Python, then retry.")

from delgators_app.cli import main

if __name__ == "__main__":
    main()

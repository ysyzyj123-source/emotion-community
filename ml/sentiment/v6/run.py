"""Run the V6 experiment end to end, always refreshing frozen-model predictions."""

from pathlib import Path
import subprocess
import sys


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    for stage in ("infer.py", "evaluate.py"):
        subprocess.run([sys.executable, "-u", str(here / stage)], check=True)

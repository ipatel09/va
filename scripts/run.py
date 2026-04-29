#!/usr/bin/env python3
"""
HIK — Development launcher.
Convenience script for running HIK with common configurations.

Usage:
    python scripts/run.py                  # Full mode
    python scripts/run.py --text           # Text-only mode
    python scripts/run.py --no-gui         # No Electron
    python scripts/run.py --offline        # Force offline
"""

import sys
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    args = sys.argv[1:]
    cmd = [sys.executable, str(PROJECT_ROOT / "main.py")] + args

    print(f"🚀 Starting HIK...")
    print(f"   Command: {' '.join(cmd)}")
    print()

    try:
        subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    except KeyboardInterrupt:
        print("\n👋 HIK stopped.")


if __name__ == "__main__":
    main()

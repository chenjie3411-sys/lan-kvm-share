#!/usr/bin/env python3
"""Launcher for lan-kvm-share (Windows-first).

Usage (from this folder, in Command Prompt / PowerShell)::

    python main.py server --config config.json
    python main.py client --config config.json

This file only puts ``src/`` on ``sys.path`` and hands over to the
real CLI in ``src/lan_kvm/cli.py``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from lan_kvm.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

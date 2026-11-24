#!/usr/bin/env python3
"""Backwards-compatible wrapper: ``python run_eu_weekly.py`` == EU source only.

The unified runner is ``run_weekly.py``.  This file stays so existing notes and
commands keep working.
"""
from __future__ import annotations

import sys

from run_weekly import main

if __name__ == "__main__":
    sys.exit(main(["--sources", "eu", *sys.argv[1:]]))

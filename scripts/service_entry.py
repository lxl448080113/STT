#!/usr/bin/env python3
"""Bundled app entry point for the Local Whisper background service."""

from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if SRC_DIR.exists() and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from whisper_voice.app import service_main


if __name__ == "__main__":
    service_main()

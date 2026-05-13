# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Local Whisper Lite - Local Chinese voice input for macOS.

Double-tap Right Option -> record -> tap to stop -> local ASR -> light cleanup ->
paste at the cursor. All processing runs locally.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("local-whisper")
except PackageNotFoundError:
    __version__ = "0.0.0"

from .cli import cli_main as main

__all__ = ["main", "__version__"]

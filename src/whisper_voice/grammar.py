# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Text enhancement module for Local Whisper Lite.
"""

from typing import Optional, Tuple

from .backends import GrammarBackend, create_backend
from .utils import log


class Grammar:
    """Unified local Gemma text enhancement interface."""

    def __init__(self):
        self._backend: GrammarBackend = create_backend("local_gemma")
        log(f"Text enhancement backend: {self._backend.name}", "INFO")

    def close(self) -> None:
        self._backend.close()

    def running(self) -> bool:
        return self._backend.running()

    def start(self) -> bool:
        return self._backend.start()

    def fix(self, text: str) -> Tuple[str, Optional[str]]:
        return self._backend.fix(text)

    def fix_with_mode(self, text: str, mode_id: str) -> Tuple[str, Optional[str]]:
        return self._backend.fix_with_mode(text, mode_id)

    def warmup(self) -> bool:
        warmup = getattr(self._backend, "warmup", None)
        if callable(warmup):
            return bool(warmup())
        return self._backend.start()

    @property
    def name(self) -> str:
        return self._backend.name

    @property
    def backend(self) -> GrammarBackend:
        return self._backend

# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Text enhancement backends for Local Whisper Lite.
"""

from dataclasses import dataclass
from typing import Callable, Dict, Optional

from .base import GrammarBackend


@dataclass
class BackendInfo:
    id: str
    name: str
    description: str
    factory: Callable[[], GrammarBackend]


def _create_local_gemma() -> GrammarBackend:
    from .local_gemma import LocalGemmaBackend
    return LocalGemmaBackend()


BACKEND_REGISTRY: Dict[str, BackendInfo] = {
    "local_gemma": BackendInfo(
        id="local_gemma",
        name="Local Gemma",
        description="On-device MLX text cleanup via a local Gemma model path",
        factory=_create_local_gemma,
    ),
}


def create_backend(backend_type: str) -> GrammarBackend:
    if backend_type not in BACKEND_REGISTRY:
        available = ", ".join(BACKEND_REGISTRY.keys())
        raise ValueError(f"Unknown backend: {backend_type}. Available: {available}")
    return BACKEND_REGISTRY[backend_type].factory()


def get_backend_info(backend_type: str) -> Optional[BackendInfo]:
    return BACKEND_REGISTRY.get(backend_type)


__all__ = ["GrammarBackend", "BackendInfo", "BACKEND_REGISTRY", "create_backend", "get_backend_info"]

# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Transcription engines for Local Whisper Lite.
"""

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from .base import TranscriptionEngine


@dataclass
class EngineInfo:
    id: str
    name: str
    description: str
    factory: Callable[[], TranscriptionEngine]


def _create_qwen3_asr_zh() -> TranscriptionEngine:
    from .qwen3_asr_zh import Qwen3ASRZHEngine
    return Qwen3ASRZHEngine()


ENGINE_REGISTRY: Dict[str, EngineInfo] = {
    "qwen3_asr_zh": EngineInfo(
        id="qwen3_asr_zh",
        name="Qwen3-ASR Chinese",
        description="On-device MLX transcription from a local model path",
        factory=_create_qwen3_asr_zh,
    ),
}


def create_engine(engine_id: str) -> TranscriptionEngine:
    if engine_id not in ENGINE_REGISTRY:
        raise ValueError(f"Unsupported transcription engine in Lite build: {engine_id}")
    return ENGINE_REGISTRY[engine_id].factory()


def get_engine_info(engine_id: str) -> Optional[EngineInfo]:
    return ENGINE_REGISTRY.get(engine_id)


def get_engine_choices() -> List[Tuple[str, str]]:
    return [(info.id, info.name) for info in ENGINE_REGISTRY.values()]


__all__ = [
    "TranscriptionEngine",
    "EngineInfo",
    "ENGINE_REGISTRY",
    "create_engine",
    "get_engine_info",
    "get_engine_choices",
]

# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Transcription wrapper for Local Whisper Lite.

Lite build only supports the local ``qwen3_asr_zh`` engine. No WhisperKit,
Parakeet, or other transcription backend is available in this build.
"""

from pathlib import Path
from typing import Optional, Tuple

from .config import get_config
from .engines import TranscriptionEngine, create_engine
from .utils import log


class Transcriber:
    """Lifecycle wrapper around the single supported Lite ASR engine."""

    def __init__(self, engine_id: str | None = None):
        config = get_config()
        engine_id = engine_id or config.transcription.engine or "qwen3_asr_zh"
        if engine_id != "qwen3_asr_zh":
            raise ValueError(f"Lite build only supports qwen3_asr_zh, got: {engine_id}")
        try:
            self._engine: TranscriptionEngine = create_engine("qwen3_asr_zh")
            log(f"Transcription engine: {self._engine.name}", "INFO")
        except ValueError as e:
            log(f"Failed to create transcription engine '{engine_id}': {e}", "ERR")
            raise

    def start(self) -> bool:
        """Initialize and verify engine availability."""
        return self._engine.start()

    def running(self) -> bool:
        """Check if the engine is ready to accept transcription requests."""
        return self._engine.running()

    def transcribe(self, path: Path) -> Tuple[Optional[str], Optional[str]]:
        """
        Transcribe an audio file.

        Args:
            path: Path to the audio file to transcribe.

        Returns:
            Tuple of (text, error_message).
            On success, error_message is None.
            On error, text is None and error_message describes the failure.
        """
        return self._engine.transcribe(path)

    def unload(self) -> None:
        """Release engine model from RAM. Call start() to reload."""
        if hasattr(self._engine, 'unload'):
            self._engine.unload()

    def ensure_loaded(self) -> bool:
        """Reload engine if it was unloaded. Returns True if ready."""
        if self._engine.running():
            return True
        log("Reloading Qwen3 ASR engine...", "INFO")
        ok = self._engine.start()
        if ok:
            log("Qwen3 ASR engine ready", "OK")
        return ok

    def reload(self) -> bool:
        """Force close + start. Use after an abandoned transcription to reset MLX state."""
        log(f"Forcing {self._engine.name} reload after pipeline abandonment", "WARN")
        try:
            self._engine.close()
        except Exception as e:
            log(f"Close during reload failed: {e}", "WARN")
        return self._engine.start()

    def close(self) -> None:
        """Release all engine resources."""
        self._engine.close()

    @property
    def name(self) -> str:
        """Human-readable name of the active engine."""
        return self._engine.name

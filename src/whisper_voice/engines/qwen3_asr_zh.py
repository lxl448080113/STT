# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Local-path Qwen3-ASR engine tuned for Chinese dictation.

Uses ``mlx_qwen3_asr`` so we can load either the official Qwen3-ASR model
repository or a quantized MLX-exported local directory without starting any
external service.
"""

import concurrent.futures
import gc
import json
import time
from pathlib import Path
from typing import Optional, Tuple

from ..config import get_config
from ..utils import log
from .base import TranscriptionEngine


def _quick_duration(path: str) -> Optional[float]:
    try:
        import wave
        with wave.open(path, "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            if rate <= 0:
                return None
            return frames / float(rate)
    except Exception:
        return None


class Qwen3ASRZHEngine(TranscriptionEngine):
    _LEAK_LOG_THRESHOLD = 2

    def __init__(self):
        self._session = None
        self._timeout = 0
        self._leaked_workers = 0
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._loader_kind = "mlx_qwen3_asr"

    @property
    def name(self) -> str:
        return "Qwen3-ASR Chinese"

    def start(self) -> bool:
        cfg = get_config().qwen3_asr_zh
        model_path = Path(cfg.model_path).expanduser()
        self._timeout = cfg.timeout

        if not model_path.exists():
            log(f"Qwen3-ASR model not found: {model_path}", "ERR")
            return False

        log(f"Loading Qwen3-ASR model ({model_path})...", "INFO")
        load_start = time.monotonic()
        self._ensure_executor()
        try:
            self._loader_kind = self._detect_loader_kind(model_path)
            future = self._executor.submit(self._load_session_worker, str(model_path))
            future.result()
        except ImportError:
            log(f"{self._loader_kind} dependency is not installed. Install it to enable local ASR.", "ERR")
            return False
        except Exception as e:
            log(f"Qwen3-ASR load failed: {e}", "ERR")
            return False

        log(f"Qwen3-ASR model loaded in {time.monotonic() - load_start:.1f}s", "INFO")
        return True

    def running(self) -> bool:
        return self._session is not None

    def transcribe(self, path: Path) -> Tuple[Optional[str], Optional[str]]:
        if self._session is None:
            return None, "Model not loaded"

        start = time.monotonic()
        duration_seconds: Optional[float] = None
        try:
            cfg = get_config().qwen3_asr_zh
            timeout = cfg.timeout if cfg.timeout > 0 else self._timeout
            kwargs = {
                "language": cfg.language,
                "temperature": 0.0,
                "top_p": 1.0,
                "top_k": 0,
                "repetition_penalty": 1.05,
                "repetition_context_size": 80,
                "chunk_duration": 1200.0,
            }
            text, err = self._invoke(str(path), kwargs, timeout)
            if err:
                return None, err
            if not text:
                return None, "Empty transcription"
            self._leaked_workers = 0
            duration_seconds = _quick_duration(str(path))
            self._log_timing(start, duration_seconds)
            return text, None
        except Exception as e:
            return None, str(e)
        finally:
            pass

    @staticmethod
    def _log_timing(start: float, duration: Optional[float]) -> None:
        elapsed = time.monotonic() - start
        if duration and duration > 0:
            rtf = elapsed / duration
            log(f"Qwen3-ASR zh: {elapsed:.2f}s for {duration:.1f}s audio (RTF={rtf:.2f})", "INFO")
        else:
            log(f"Qwen3-ASR zh: {elapsed:.2f}s", "INFO")

    def _invoke(self, path: str, kwargs: dict, timeout: int):
        if self._executor is None:
            return "", "ASR worker not initialized"
        timeout_val = timeout if timeout and timeout > 0 else None
        future = self._executor.submit(
            self._transcribe_worker,
            path,
            self._mlx_audio_kwargs(kwargs)
            if self._loader_kind == "mlx_audio"
            else self._session_kwargs(kwargs),
        )
        try:
            if timeout_val is None:
                result = future.result()
            else:
                result = future.result(timeout=timeout_val)
        except concurrent.futures.TimeoutError:
            self._leaked_workers += 1
            if self._leaked_workers >= self._LEAK_LOG_THRESHOLD:
                log(
                    f"Qwen3-ASR zh: {self._leaked_workers} abandoned workers; reload pending",
                    "WARN",
                )
            return "", f"Transcription timed out after {timeout_val}s"
        text = result.text.strip() if result and hasattr(result, "text") and result.text else ""
        return text, None

    def _ensure_executor(self) -> None:
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="qwen3-zh-worker",
            )

    def _load_session_worker(self, model_path: str) -> None:
        if self._loader_kind == "mlx_audio":
            from mlx_audio.stt import load as mlx_audio_load

            self._session = mlx_audio_load(model_path)
            return

        from mlx_qwen3_asr import Session

        self._session = Session(model=model_path)

    def _transcribe_worker(self, path: str, kwargs: dict):
        if self._session is None:
            raise RuntimeError("Model not loaded")
        if self._loader_kind == "mlx_audio":
            return self._session.generate(path, **kwargs)
        return self._session.transcribe(path, **kwargs)

    @staticmethod
    def _session_kwargs(kwargs: dict) -> dict:
        """Translate legacy engine kwargs into mlx-qwen3-asr session args."""
        return {
            "language": kwargs.get("language"),
            "verbose": False,
            # Keep generation bounded on short dictation clips.
            "max_new_tokens": 256,
        }

    @staticmethod
    def _mlx_audio_kwargs(kwargs: dict) -> dict:
        return {
            "language": kwargs.get("language"),
            "verbose": False,
            "max_tokens": 256,
            "chunk_duration": 1200.0,
        }

    def _detect_loader_kind(self, model_path: Path) -> str:
        config_file = model_path / "config.json"
        if not config_file.exists():
            return "mlx_qwen3_asr"
        try:
            config = json.loads(config_file.read_text(encoding="utf-8"))
        except Exception:
            return "mlx_qwen3_asr"

        has_quant = bool(config.get("quantization") or config.get("quantization_config"))
        has_single_mlx_weights = (model_path / "model.safetensors").exists()
        if has_quant and has_single_mlx_weights:
            return "mlx_audio"
        return "mlx_qwen3_asr"

    def unload(self) -> None:
        self._session = None
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self._clear_runtime_cache()
        self._leaked_workers = 0
        log("Qwen3-ASR Chinese model unloaded", "INFO")

    def close(self) -> None:
        self.unload()

    def _clear_runtime_cache(self) -> None:
        gc.collect()
        try:
            import mlx.core as mx

            mx.clear_cache()
        except Exception:
            pass

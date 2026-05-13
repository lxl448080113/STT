# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Local Gemma backend implemented as a dedicated helper process.

The main Local Whisper service keeps the same GrammarBackend interface, but the
actual MLX / mlx-vlm model lifecycle now lives in a short-lived child process.
This allows idle unload to terminate the helper entirely so unified memory can
be returned to the system more reliably than in-process cache clearing.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Optional, Tuple

from ..config import get_config
from ..utils import log
from .base import ERROR_TRUNCATE_LENGTH, GrammarBackend
from .local_gemma_shared import resolve_prompt

_MLX_VLM_AVAILABLE = importlib.util.find_spec("mlx_vlm") is not None
_HELPER_MODULE = "whisper_voice.backends.local_gemma_helper"
_HELPER_SHUTDOWN_TIMEOUT = 2.0


class LocalGemmaBackend(GrammarBackend):
    """Text cleanup via a managed helper subprocess."""

    def __init__(self):
        self._lock = threading.RLock()
        self._process: Optional[subprocess.Popen] = None
        self._loaded = False
        self._stderr_thread: Optional[threading.Thread] = None

    @property
    def name(self) -> str:
        return "Local Gemma"

    def close(self) -> None:
        self.unload()

    def unload(self, shutdown_executor: bool = False) -> None:  # noqa: ARG002 - kept for compat
        with self._lock:
            self._reap_if_exited_locked()
            process = self._process
            running_before = self._loaded and self._is_process_alive_locked()
            pid_before = process.pid if process is not None else None
            rss_before = _process_rss_mb(pid_before) if pid_before else None
            shutdown_request_ok = True
            if process is not None and self._is_process_alive_locked():
                try:
                    self._send_request_locked({"type": "shutdown"})
                except Exception as e:
                    shutdown_request_ok = False
                    log(f"Local Gemma helper shutdown request failed: {e}", "WARN")
            self._loaded = False

        process_exit_ok = True
        if process is not None:
            process_exit_ok = self._terminate_process(process)

        with self._lock:
            if self._process is process:
                self._process = None
            running_after = self._loaded and self._is_process_alive_locked()
            pid_after = self._process.pid if self._process is not None else None
        rss_after = _process_rss_mb(pid_after) if pid_after else 0.0
        rss_delta = (
            (rss_after - rss_before)
            if rss_before is not None and rss_after is not None
            else None
        )
        memory_release_verified = (
            rss_before is not None
            and rss_after is not None
            and rss_after < rss_before
        )
        reason = None
        if not memory_release_verified:
            reason = "helper RSS did not decrease or process exited before sampling"

        log(
            "[gemma_unload_effect] "
            f"running_before={str(running_before).lower()} "
            f"running_after={str(running_after).lower()} "
            f"executor_before=false "
            f"executor_after=false "
            f"logical_unload={str((not running_after)).lower()} "
            f"memory_release_verified={str(memory_release_verified).lower()} "
            f"helper_pid_before={pid_before if pid_before is not None else 'na'} "
            f"helper_pid_after={pid_after if pid_after is not None else 'na'} "
            f"rss_before_mb={_fmt_mb(rss_before)} "
            f"rss_after_mb={_fmt_mb(rss_after)} "
            f"rss_delta_mb={_fmt_mb(rss_delta)} "
            f"shutdown_request_ok={str(shutdown_request_ok).lower()} "
            f"process_exit_ok={str(process_exit_ok).lower()} "
            f"{'' if reason is None else f'reason={reason}'}".strip(),
            "INFO",
        )

    def running(self) -> bool:
        with self._lock:
            self._reap_if_exited_locked()
            return self._loaded and self._is_process_alive_locked()

    def start(self) -> bool:
        cfg = get_config().text_enhancement
        if not cfg.enabled:
            return False
        model_path = Path(cfg.model_path).expanduser()
        if not _MLX_VLM_AVAILABLE:
            log("mlx-vlm not installed. Install it to enable local Gemma cleanup.", "ERR")
            return False
        if not model_path.exists():
            log("Text enhancement model not found. Check text_enhancement.model_path", "WARN")
            return False
        return True

    def warmup(self) -> bool:
        ok, err = self._ensure_loaded()
        if not ok and err:
            log(err, "WARN")
        return ok

    def fix(self, text: str) -> Tuple[str, Optional[str]]:
        return self.fix_with_mode(text, "transcription")

    def fix_with_mode(self, text: str, mode_id: str) -> Tuple[str, Optional[str]]:  # noqa: ARG002
        if not text or len(text.strip()) < 2:
            return text, None

        ok, err = self._ensure_loaded()
        if not ok:
            return text, err

        prompt, prompt_hash, prompt_kind = _current_prompt()
        log(
            f"[prompt_source] source=config.text_enhancement.prompt len={len(prompt)} hash={prompt_hash}",
            "INFO",
        )
        log(
            f"Local Gemma prompt loaded ({prompt_kind}, len={len(prompt)} hash={prompt_hash})",
            "INFO",
        )
        log(
            f"[gemma_cleanup_start] prompt_len={len(prompt)} prompt_hash={prompt_hash}",
            "INFO",
        )

        try:
            response = self._request(
                {
                    "type": "fix",
                    "text": text,
                    "prompt": prompt,
                    "model_path": str(Path(get_config().text_enhancement.model_path).expanduser()),
                }
            )
        except Exception as e:
            log(f"Local Gemma cleanup failed: {e}", "ERR")
            return text, str(e)[:ERROR_TRUNCATE_LENGTH]

        cleaned = str(response.get("text") or "").strip()
        if not cleaned:
            return text, "Empty response"
        return cleaned, None

    def _ensure_loaded(self) -> tuple[bool, Optional[str]]:
        cfg = get_config().text_enhancement
        model_path = Path(cfg.model_path).expanduser()
        if not model_path.exists():
            return False, "Text enhancement model not found. Check text_enhancement.model_path"

        prompt, _, _ = _current_prompt()

        with self._lock:
            self._ensure_process_locked()
            if self._loaded and self._is_process_alive_locked():
                return True, None
            log(f"Loading local Gemma model from {model_path}...", "INFO")
            try:
                self._send_request_locked(
                    {
                        "type": "warmup",
                        "model_path": str(model_path),
                        "prompt": prompt,
                    }
                )
            except Exception as e:
                self._loaded = False
                return False, f"Failed to load text enhancement model: {e}"
            self._loaded = True
            log("Local Gemma ready", "OK")
            return True, None

    def _ensure_process_locked(self) -> None:
        self._reap_if_exited_locked()
        if self._process is not None and self._is_process_alive_locked():
            return

        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        process = subprocess.Popen(
            [sys.executable, "-m", _HELPER_MODULE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
        )
        self._process = process
        self._loaded = False
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr,
            args=(process,),
            daemon=True,
            name="local-gemma-helper-stderr",
        )
        self._stderr_thread.start()
        log(f"Local Gemma helper started (pid {process.pid})", "INFO")

    def _request(self, payload: dict) -> dict:
        with self._lock:
            self._ensure_process_locked()
            return self._send_request_locked(payload)

    def _send_request_locked(self, payload: dict) -> dict:
        process = self._process
        if process is None or process.stdin is None or process.stdout is None:
            raise RuntimeError("Local Gemma helper is not available")
        if process.poll() is not None:
            raise RuntimeError(f"Local Gemma helper exited with code {process.returncode}")

        process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        process.stdin.flush()
        line = process.stdout.readline()
        if not line:
            raise RuntimeError("Local Gemma helper closed stdout unexpectedly")
        try:
            message = json.loads(line)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Invalid helper response: {e}") from e
        if not message.get("ok"):
            raise RuntimeError(str(message.get("error") or "Unknown helper error"))
        return message

    def _terminate_process(self, process: subprocess.Popen) -> bool:
        try:
            process.wait(timeout=_HELPER_SHUTDOWN_TIMEOUT)
            return True
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=1.0)
                return True
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=1.0)
                    return True
                except subprocess.TimeoutExpired:
                    return False

    def _reap_if_exited_locked(self) -> None:
        if self._process is None:
            return
        if self._process.poll() is not None:
            self._process = None
            self._loaded = False

    def _is_process_alive_locked(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _drain_stderr(self, process: subprocess.Popen) -> None:
        if process.stderr is None:
            return
        try:
            for raw_line in process.stderr:
                line = raw_line.strip()
                if line:
                    log(f"Local Gemma helper: {line}", "WARN")
        except Exception:
            return


def _current_prompt() -> tuple[str, str, str]:
    raw_prompt = (get_config().text_enhancement.prompt or "").strip()
    prompt = resolve_prompt(raw_prompt)
    prompt_hash = hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:8]
    prompt_kind = "custom" if raw_prompt else "fallback"
    return prompt, prompt_hash, prompt_kind


def _process_rss_mb(pid: Optional[int]) -> Optional[float]:
    if pid is None:
        return None
    try:
        out = subprocess.run(
            ["ps", "-o", "rss=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
        rss_kb = out.stdout.strip()
        if not rss_kb:
            return 0.0
        return int(rss_kb) / 1024.0
    except Exception:
        return None


def _fmt_mb(value: Optional[float]) -> str:
    if value is None:
        return "na"
    return f"{value:.1f}"

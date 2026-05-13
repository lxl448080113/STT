# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Audio recording functionality for Local Whisper.
"""

import threading
import time

import numpy as np
import sounddevice as sd

from .config import get_config
from .utils import log


class Recorder:
    """Microphone audio recorder with thread-safe start/stop."""

    def __init__(self):
        self._recording = threading.Event()
        self._chunks = []
        self._chunks_lock = threading.Lock()
        self._stream = None
        self._state_lock = threading.Lock()
        self._start_time = None
        self._current_rms: float = 0.0

    @property
    def recording(self) -> bool:
        return self._recording.is_set()

    @property
    def duration(self) -> float:
        if self._start_time and self._recording.is_set():
            return time.time() - self._start_time
        return 0.0

    @property
    def rms_level(self) -> float:
        return self._current_rms

    def start(self) -> bool:
        """Start recording audio from microphone."""
        config = get_config()
        with self._state_lock:
            if self._recording.is_set():
                return False
            try:
                with self._chunks_lock:
                    self._chunks = []
                self._start_time = time.time()
                if self._open_stream_locked(config.audio.sample_rate):
                    self._recording.set()
                    return True

                log("Retrying microphone open after audio backend reset", "WARN")
                self._reset_audio_backend_locked("open_failed")
                if self._open_stream_locked(config.audio.sample_rate):
                    self._recording.set()
                    return True
                self._recording.clear()
                return False
            except Exception as e:
                log(f"Mic error: {e}", "ERR")
                self._recording.clear()
                return False

    def stop(self) -> np.ndarray:
        """Stop recording and return audio data."""
        with self._state_lock:
            if not self._recording.is_set():
                return np.array([], dtype=np.float32)
            self._recording.clear()
            if self._stream:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception as e:
                    log(f"Stream cleanup warning: {e}", "WARN")
                self._stream = None
            with self._chunks_lock:
                if self._chunks:
                    audio = np.concatenate(self._chunks)
                    self._chunks = []
                    return audio
                self._chunks = []
                return np.array([], dtype=np.float32)

    def resync_audio(self, reason: str = "manual") -> None:
        """Reinitialize the PortAudio backend after input-device changes or wake."""
        with self._state_lock:
            if self._recording.is_set():
                log("Audio resync skipped — recording in progress", "INFO")
                return
            self._reset_audio_backend_locked(reason)

    def _open_stream_locked(self, sample_rate: int) -> bool:
        """Open the active microphone stream using the current system default input."""
        try:
            self._stream = sd.InputStream(
                samplerate=sample_rate,
                channels=1,
                dtype=np.float32,
                callback=self._callback,
                blocksize=1024,
            )
            self._stream.start()
            return True
        except Exception as e:
            log(f"Mic error: {e}", "ERR")
            self._close_stream_locked()
            return False

    def _close_stream_locked(self) -> None:
        """Close the current input stream if one exists."""
        if self._stream is None:
            return
        try:
            self._stream.stop()
        except Exception:
            pass
        try:
            self._stream.close()
        except Exception:
            pass
        self._stream = None

    def _reset_audio_backend_locked(self, reason: str) -> None:
        """Reset sounddevice/PortAudio state after device changes or idle failures."""
        log(f"Resetting audio backend ({reason})", "WARN")
        self._close_stream_locked()
        try:
            sd.stop()
        except Exception:
            pass
        terminate = getattr(sd, "_terminate", None)
        if callable(terminate):
            try:
                terminate()
            except Exception as e:
                log(f"Audio backend terminate warning: {e}", "WARN")
        initialize = getattr(sd, "_initialize", None)
        if callable(initialize):
            try:
                initialize()
            except Exception as e:
                log(f"Audio backend initialize warning: {e}", "WARN")
        time.sleep(0.15)

    def _callback(self, data, frames, time_info, status):
        """Audio stream callback - accumulate chunks (thread-safe)."""
        if status:
            log(f"Audio input callback status: {status}", "WARN")
        with self._chunks_lock:
            if self._recording.is_set():
                self._chunks.append(data[:, 0].copy())
        self._current_rms = float(np.sqrt(np.mean(data ** 2)))

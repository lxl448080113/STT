# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""App coordinator. Loads the service mixins and owns `service_main`."""

import atexit
import fcntl
import hashlib
import os
import signal
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Optional

from pynput import keyboard

from .app_audio_health import AudioHealthMixin
from .app_commands import CommandsMixin
from .app_ipc import IPCMixin
from .app_pipeline import PipelineMixin
from .app_recording import RecordingMixin
from .app_recovery import RecoveryMixin
from .audio import Recorder
from .audio_processor import AudioProcessor
from .backup import Backup
from .cmd_server import CommandServer
from .config import CONFIG_FILE, get_config
from .grammar import Grammar
from .ipc_server import IPCServer
from .key_interceptor import KeyInterceptor
from .transcriber import Transcriber
from .utils import (
    C_BOLD,
    C_CYAN,
    C_DIM,
    C_GREEN,
    C_RESET,
    C_YELLOW,
    check_accessibility_trusted,
    check_microphone_permission,
    log,
    register_notification_sender,
    request_accessibility_permission,
)

warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")


KEY_MAP = {
    "alt_r": keyboard.Key.alt_r,
    "alt_l": keyboard.Key.alt_l,
    "ctrl_r": keyboard.Key.ctrl_r,
    "ctrl_l": keyboard.Key.ctrl_l,
    "cmd_r": keyboard.Key.cmd_r,
    "cmd_l": keyboard.Key.cmd_l,
    "shift_r": keyboard.Key.shift_r,
    "shift_l": keyboard.Key.shift_l,
    "caps_lock": keyboard.Key.caps_lock,
    "f1": keyboard.Key.f1,
    "f2": keyboard.Key.f2,
    "f3": keyboard.Key.f3,
    "f4": keyboard.Key.f4,
    "f5": keyboard.Key.f5,
    "f6": keyboard.Key.f6,
    "f7": keyboard.Key.f7,
    "f8": keyboard.Key.f8,
    "f9": keyboard.Key.f9,
    "f10": keyboard.Key.f10,
    "f11": keyboard.Key.f11,
    "f12": keyboard.Key.f12,
}


class App(IPCMixin, RecordingMixin, PipelineMixin, CommandsMixin, AudioHealthMixin, RecoveryMixin):
    """Headless service. No UI. All state changes go over IPC to Swift."""

    def __init__(self):
        self.config = get_config()
        self.backup = Backup()
        self.transcriber = Transcriber()
        self.grammar = Grammar() if self.config.text_enhancement.enabled else None
        self.recorder = Recorder()
        self.audio_processor = AudioProcessor(self.config)

        self._busy = False
        self._ready = False
        self._grammar_ready = False
        self._grammar_last_check: float = 0.0
        self._grammar_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._max_timer = None
        self._recording_grammar_prewarm_timer: Optional[threading.Timer] = None
        self._recording_grammar_prewarm_requested: bool = False
        self._last_tap_time = 0.0
        self._key_pressed = False
        self._hold_timer: Optional[threading.Timer] = None
        self._hold_recording: bool = False
        self._current_status = "启动中…"
        self._keyboard_listener = None
        self._record_key = KEY_MAP.get(self.config.hotkey.key, keyboard.Key.alt_r)

        self._key_interceptor: Optional[KeyInterceptor] = None
        self._swift_process = None

        self._stop_event = threading.Event()
        self._cleaned_up = False

        self._last_model_use: float = time.time()
        self._last_grammar_use: float = time.time()
        self._idle_timer: Optional[threading.Timer] = None
        self._grammar_idle_timer: Optional[threading.Timer] = None
        self._models_loaded: bool = False
        self._transcriber_load_lock = threading.Lock()
        self._grammar_load_lock = threading.Lock()
        self._transcriber_prime_active = False
        self._grammar_prime_active = False
        self._idle_timer_generation: int = 0
        self._grammar_idle_timer_generation: int = 0
        self._recording_grammar_prewarm_generation: int = 0

        self.ipc = IPCServer()
        self.ipc.set_on_connect(self._on_swift_connect)
        self.ipc.set_message_handler(self._handle_ipc_message)
        self.ipc.start()

        self._cmd_server = CommandServer(self._handle_command)
        self._cmd_server.start()

        register_notification_sender(
            lambda title, body: self.ipc.send({"type": "notification", "title": title, "body": body})
        )

        threading.Thread(target=self._init, daemon=True).start()

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def _init(self):
        """Initialize services (runs in background thread)."""
        log("Starting...")
        self._current_status = "正在启动服务…"
        self._send_state_update()

        # Preload Qwen immediately at startup so the first dictation has less
        # cold-start delay, but do it on a background thread so the service
        # can finish initializing in parallel.
        log(f"Scheduling {self.transcriber.name} preload at startup", "INFO")
        self._ready = True
        self._prime_transcriber_async("startup")

        # Keep Gemma lazy-loaded in Lite build. The wrapper is available for
        # config updates and recording-duration-based prewarm, but the model
        # itself should only load after the gate says cleanup is required or a
        # long recording crosses the cleanup threshold.
        if self.config.text_enhancement.enabled and self.grammar is not None:
            self._grammar_ready = False
            log("Text enhancement enabled (Gemma lazy load)", "INFO")
        else:
            log("Text enhancement disabled", "INFO")

        # Always start KeyInterceptor for recording-mode key suppression
        self._key_interceptor = KeyInterceptor()
        self._key_interceptor.set_recording_handler(self._on_recording_key)

        if self._key_interceptor.start():
            log("Key interceptor started", "OK")
        else:
            log("Key interceptor failed to start", "WARN")

        self._current_status = "就绪"
        self._send_state_update()
        key_name = self.config.hotkey.key.upper().replace("_", " ")
        log(f"Double-tap {key_name} to record, tap to stop", "OK")

        # Check Accessibility permission
        if not check_accessibility_trusted():
            request_accessibility_permission()
            log("Accessibility permission required - System Settings opened", "WARN")
            log("Enable this process in Accessibility, then run: wh restart", "WARN")

        # Start idle unload timer
        self._schedule_idle_unload()
        self._schedule_grammar_idle_unload()

        # Start keyboard listener
        self._start_keyboard_listener()

        try:
            self._recover_pending_audio()
        except Exception as e:
            log(f"Recovery pass failed to start: {e}", "WARN")

    def _exit_app(self):
        """Exit the application from any thread."""
        threading.Timer(0.5, self._cleanup).start()

    # ------------------------------------------------------------------
    # Idle model management
    # ------------------------------------------------------------------

    def _touch_model_activity(self):
        """Mark models as recently used. Reloads if needed, resets idle timer."""
        self._last_model_use = time.time()
        if not self._models_loaded or not self.transcriber.running():
            self._reload_models()
        self._schedule_idle_unload()

    def _touch_grammar_activity(self):
        """Mark the cleanup model as recently used and reset its unload timer."""
        self._last_grammar_use = time.time()
        self._schedule_grammar_idle_unload()

    def _schedule_idle_unload(self):
        """(Re)schedule the idle unload timer."""
        timer_to_cancel = None
        timer_to_start = None
        minutes = self._idle_timeout_minutes()
        with self._state_lock:
            timer_to_cancel = self._idle_timer
            self._idle_timer = None
            self._idle_timer_generation += 1
            generation = self._idle_timer_generation
            if minutes > 0:
                timer_to_start = threading.Timer(
                    minutes * 60,
                    lambda gen=generation: self._idle_unload(gen),
                )
                timer_to_start.daemon = True
                self._idle_timer = timer_to_start
        if timer_to_cancel is not None:
            timer_to_cancel.cancel()
            log(f"[timer_cancel] type=qwen_idle generation<={generation}", "INFO")
        if minutes <= 0:
            log("[timer_skip] type=qwen_idle generation=%d reason=disabled" % generation, "INFO")
            return
        log(
            f"[timer_schedule] type=qwen_idle generation={generation} minutes={minutes}",
            "INFO",
        )
        timer_to_start.start()

    def _schedule_grammar_idle_unload(self):
        """(Re)schedule the cleanup-model idle unload timer."""
        timer_to_cancel = None
        timer_to_start = None
        minutes = self._grammar_idle_timeout_minutes()
        with self._state_lock:
            timer_to_cancel = self._grammar_idle_timer
            self._grammar_idle_timer = None
            self._grammar_idle_timer_generation += 1
            generation = self._grammar_idle_timer_generation
            if minutes > 0:
                timer_to_start = threading.Timer(
                    minutes * 60,
                    lambda gen=generation: self._grammar_idle_unload(gen),
                )
                timer_to_start.daemon = True
                self._grammar_idle_timer = timer_to_start
        if timer_to_cancel is not None:
            timer_to_cancel.cancel()
            log(f"[timer_cancel] type=gemma_idle generation<={generation}", "INFO")
        if minutes <= 0:
            log("[timer_skip] type=gemma_idle generation=%d reason=disabled" % generation, "INFO")
            return
        log(
            f"[timer_schedule] type=gemma_idle generation={generation} minutes={minutes}",
            "INFO",
        )
        timer_to_start.start()

    def _cancel_recording_grammar_prewarm(self, reason: str = "reschedule") -> None:
        timer_to_cancel = None
        with self._state_lock:
            timer_to_cancel = self._recording_grammar_prewarm_timer
            self._recording_grammar_prewarm_timer = None
            self._recording_grammar_prewarm_generation += 1
            generation = self._recording_grammar_prewarm_generation
        if timer_to_cancel is not None:
            timer_to_cancel.cancel()
            log(
                f"[timer_cancel] type=recording_gemma_prewarm generation<={generation} reason={reason}",
                "INFO",
            )

    def _schedule_recording_grammar_prewarm(self, seconds: float) -> None:
        timer_to_cancel = None
        timer_to_start = None
        with self._state_lock:
            timer_to_cancel = self._recording_grammar_prewarm_timer
            self._recording_grammar_prewarm_timer = None
            self._recording_grammar_prewarm_generation += 1
            generation = self._recording_grammar_prewarm_generation
            if seconds > 0:
                timer_to_start = threading.Timer(
                    seconds,
                    lambda gen=generation, threshold=seconds: self._prewarm_grammar_for_long_recording(gen, threshold),
                )
                timer_to_start.daemon = True
                self._recording_grammar_prewarm_timer = timer_to_start
        if timer_to_cancel is not None:
            timer_to_cancel.cancel()
            log(
                f"[timer_cancel] type=recording_gemma_prewarm generation<={generation}",
                "INFO",
            )
        if seconds <= 0:
            log(
                f"[timer_skip] type=recording_gemma_prewarm generation={generation} reason=disabled",
                "INFO",
            )
            return
        log(
            f"[timer_schedule] type=recording_gemma_prewarm generation={generation} seconds={seconds:.1f}",
            "INFO",
        )
        timer_to_start.start()

    def _idle_unload(self, generation: int):
        """Unload models after idle timeout.

        Must hold ``_state_lock`` around the busy check AND the unload so a
        concurrent ``_touch_model_activity`` → ``transcribe()`` path can't
        observe ``_busy=False``, start a transcription, and then have the
        engine nulled out from under it.
        """
        transcriber_to_unload = None
        with self._state_lock:
            valid = generation == self._idle_timer_generation
            busy = self._busy
            recording = self.recorder.recording
            running = self.transcriber.running()
            if valid and not busy and not recording and running:
                transcriber_to_unload = self.transcriber
                self._models_loaded = False
                self._idle_timer = None
        log(f"[timer_fire] type=qwen_idle generation={generation} valid={str(valid).lower()}", "INFO")
        if not valid:
            log(f"[timer_skip] type=qwen_idle generation={generation} reason=stale", "INFO")
            return
        if busy or recording:
            log(
                f"[timer_skip] type=qwen_idle generation={generation} reason={'busy' if busy else 'recording'}",
                "INFO",
            )
            self._schedule_idle_unload()
            return
        if not running:
            log(f"[model_unload_skip] type=qwen reason=not_loaded", "INFO")
            return
        log(f"[model_unload_start] type=qwen generation={generation}", "INFO")
        transcriber_to_unload.unload()
        log(f"[model_unload_done] type=qwen generation={generation}", "INFO")

    def _grammar_idle_unload(self, generation: int):
        """Unload only the cleanup model after its own idle timeout."""
        with self._state_lock:
            valid = generation == self._grammar_idle_timer_generation
            busy = self._busy
            recording = self.recorder.recording
            if valid:
                self._grammar_idle_timer = None
        log(f"[timer_fire] type=gemma_idle generation={generation} valid={str(valid).lower()}", "INFO")
        if not valid:
            log(f"[timer_skip] type=gemma_idle generation={generation} reason=stale", "INFO")
            return
        if busy or recording:
            log(
                f"[timer_skip] type=gemma_idle generation={generation} reason={'busy' if busy else 'recording'}",
                "INFO",
            )
            self._schedule_grammar_idle_unload()
            return
        with self._grammar_lock:
            grammar = self.grammar
        if grammar is None or not hasattr(grammar.backend, "unload"):
            log("[model_unload_skip] type=gemma reason=backend_unavailable", "INFO")
            return
        if not grammar.running():
            log("[model_unload_skip] type=gemma reason=not_loaded", "INFO")
            return
        log(f"[model_unload_start] type=gemma generation={generation}", "INFO")
        try:
            grammar.backend.unload()
        finally:
            with self._grammar_lock:
                self._grammar_ready = False
        log(f"[model_unload_done] type=gemma generation={generation}", "INFO")

    def _idle_timeout_minutes(self) -> int:
        """Return the shortest active idle timeout for loaded models."""
        minutes = self.config.qwen3_asr_zh.idle_unload_minutes
        return minutes if minutes > 0 else 0

    def _grammar_idle_timeout_minutes(self) -> int:
        """Return the cleanup-model idle timeout in minutes."""
        cfg = self.config.text_enhancement
        if not cfg.enabled:
            return 0
        return cfg.idle_unload_minutes if cfg.idle_unload_minutes > 0 else 0

    def _maybe_release_models_after_request(self):
        """Keep loaded models warm after a request and rely on idle timers to unload."""
        now = time.time()

        if self.transcriber.running():
            self._last_model_use = now
            self._models_loaded = True
            self._schedule_idle_unload()
            idle_minutes = self._idle_timeout_minutes()
            if idle_minutes > 0:
                log(f"Request finished — keeping ASR model loaded (idle unload in {idle_minutes}min)", "INFO")
            else:
                log("Request finished — keeping ASR model loaded (no auto-unload)", "INFO")

        with self._grammar_lock:
            grammar = self.grammar
        if (
            grammar is not None
            and self.config.text_enhancement.enabled
            and grammar.running()
            and hasattr(grammar.backend, "unload")
        ):
            self._last_grammar_use = now
            self._schedule_grammar_idle_unload()
            idle_minutes = self._grammar_idle_timeout_minutes()
            if idle_minutes > 0:
                log(f"Request finished — keeping cleanup model loaded (idle unload in {idle_minutes}min)", "INFO")
            else:
                log("Request finished — keeping cleanup model loaded (no auto-unload)", "INFO")

    def _reload_models(self):
        """Reload models that were unloaded due to idle timeout."""
        log("Reloading models...", "INFO")
        self._send_state_update("processing", status_text="正在重新加载模型…")
        if not self._ensure_transcriber_loaded("request"):
            log("Failed to reload transcription engine", "ERR")
            self._send_state_error("重新加载识别模型失败")
            return
        self._send_state_update()
        log("Models reloaded", "OK")

    def _ensure_transcriber_loaded(self, reason: str) -> bool:
        """Synchronously load the ASR model if needed."""
        with self._transcriber_load_lock:
            if self.transcriber.running():
                self._models_loaded = True
                self._last_model_use = time.time()
                self._schedule_idle_unload()
                return True
            log(f"Preloading {self.transcriber.name} ({reason})...", "INFO")
            ok = self.transcriber.ensure_loaded()
            if ok:
                self._models_loaded = True
                self._last_model_use = time.time()
                self._schedule_idle_unload()
                log(f"{self.transcriber.name} ready ({reason})", "OK")
            return ok

    def _prime_transcriber_async(self, reason: str) -> None:
        """Kick off a background ASR preload without blocking the hotkey path."""
        if self.transcriber.running():
            self._last_model_use = time.time()
            self._schedule_idle_unload()
            self._models_loaded = True
            return
        with self._state_lock:
            if self._transcriber_prime_active:
                return
            self._transcriber_prime_active = True

        def _worker():
            try:
                self._ensure_transcriber_loaded(reason)
            finally:
                with self._state_lock:
                    self._transcriber_prime_active = False

        threading.Thread(target=_worker, daemon=True, name=f"preload-{reason}").start()

    def _prime_grammar_async(self, reason: str) -> None:
        """Preload Gemma in the background so first cleanup is faster."""
        with self._grammar_lock:
            grammar = self.grammar
        if (
            not self.config.text_enhancement.enabled
            or grammar is None
        ):
            return
        log(f"Gemma prewarm scheduled: {reason}", "INFO")
        with self._state_lock:
            if self._grammar_prime_active:
                return
            self._grammar_prime_active = True

        def _worker():
            try:
                self._ensure_grammar_loaded(reason)
            finally:
                with self._state_lock:
                    self._grammar_prime_active = False

        threading.Thread(target=_worker, daemon=True, name=f"preload-grammar-{reason}").start()

    def _ensure_grammar_loaded(self, reason: str) -> bool:
        """Synchronously warm up Gemma if cleanup is about to run."""
        with self._grammar_lock:
            grammar = self.grammar
        if not self.config.text_enhancement.enabled or grammar is None:
            return False

        with self._grammar_load_lock:
            if grammar.running():
                with self._grammar_lock:
                    self._grammar_ready = True
                    self._grammar_last_check = time.monotonic()
                self._last_grammar_use = time.time()
                self._schedule_grammar_idle_unload()
                return True

            log(f"Preloading {grammar.name} ({reason})...", "INFO")
            ok = grammar.warmup()
            with self._grammar_lock:
                self._grammar_ready = ok
                self._grammar_last_check = time.monotonic()
            if ok:
                self._last_grammar_use = time.time()
                self._schedule_grammar_idle_unload()
                log(f"{grammar.name} ready ({reason})", "OK")
            else:
                log(f"{grammar.name} unavailable ({reason})", "WARN")
            return ok

    @staticmethod
    def _prompt_hash(prompt: str) -> str:
        return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:8]

    # ------------------------------------------------------------------
    # Swift UI subprocess
    # ------------------------------------------------------------------

    def _spawn_swift_ui(self):
        """Launch the Swift UI binary as a subprocess."""
        if os.environ.get("LOCAL_WHISPER_SKIP_UI_SPAWN") == "1":
            log("Swift UI spawn skipped by LOCAL_WHISPER_SKIP_UI_SPAWN=1", "INFO")
            return
        executable_path = Path(sys.executable).resolve()
        working_dir = Path.cwd().resolve()
        module_path = Path(__file__).resolve()
        bundle_root = self._current_bundle_root(executable_path)
        bundle_resources = bundle_root / "Contents" / "Resources" if bundle_root is not None else None
        log(f"Swift UI spawn: backend executable = {executable_path}", "INFO")
        log(f"Swift UI spawn: working directory = {working_dir}", "INFO")
        log(f"Swift UI spawn: module path = {module_path}", "INFO")
        log(f"Swift UI spawn: bundle root = {bundle_root if bundle_root else 'none'}", "INFO")
        log(f"Swift UI spawn: bundle resources = {bundle_resources if bundle_resources else 'none'}", "INFO")

        try:
            existing = subprocess.run(
                ["pgrep", "-x", "LocalWhisperUI"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            existing_pids = [pid for pid in existing.stdout.split() if pid.strip()] if existing.returncode == 0 else []
            if existing_pids:
                if self.ipc.has_client():
                    log(f"Swift UI already running and connected (pid(s): {', '.join(existing_pids)})", "INFO")
                    return
                if self._wait_for_swift_ui_connection(existing_pids):
                    return
                self._terminate_stale_swift_ui(existing_pids)
        except Exception:
            pass

        candidates = self._swift_ui_candidates(bundle_root, working_dir, module_path)
        for candidate in candidates:
            log(f"Swift UI candidate: {candidate} (exists={candidate.exists()})", "INFO")
        swift_binary = next((path for path in candidates if path.exists()), None)
        if swift_binary is None:
            log("Swift UI binary not found. Entering headless mode.", "WARN")
            for candidate in candidates:
                log(f"Checked Swift UI path: {candidate}", "WARN")
            return
        log(f"Swift UI spawn: selected binary = {swift_binary}", "INFO")
        try:
            swift_log = self._swift_ui_log_path()
            swift_log.parent.mkdir(parents=True, exist_ok=True)
            swift_handle = open(swift_log, "a", buffering=1, encoding="utf-8")
            self._swift_process = subprocess.Popen(
                [str(swift_binary)],
                stdout=swift_handle,
                stderr=swift_handle,
            )
            log(f"Swift UI started (pid {self._swift_process.pid}); logs -> {swift_log}", "INFO")
        except Exception as e:
            log(f"Failed to spawn Swift UI from {swift_binary}: {e}", "ERR")

    def _wait_for_swift_ui_connection(self, existing_pids: list[str], timeout_seconds: float = 1.5) -> bool:
        """Give an existing UI instance a brief chance to reconnect before replacing it."""
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            if self.ipc.has_client():
                log(
                    f"Swift UI connected during grace period (pid(s): {', '.join(existing_pids)})",
                    "INFO",
                )
                return True
            time.sleep(0.1)
        log(
            f"Swift UI process already exists (pid(s): {', '.join(existing_pids)}) but no IPC client is connected; treating as stale",
            "WARN",
        )
        return False

    def _terminate_stale_swift_ui(self, existing_pids: list[str]) -> None:
        """Terminate orphaned Swift UI instances before launching a fresh one."""
        current_pid = self._swift_process.pid if self._swift_process is not None else None
        stale_pids = [int(pid) for pid in existing_pids if pid.isdigit() and int(pid) != current_pid]
        if not stale_pids:
            return
        log(
            f"Terminating stale Swift UI process(es): {', '.join(str(pid) for pid in stale_pids)}",
            "WARN",
        )
        for pid in stale_pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                continue
            except Exception as e:
                log(f"Failed to terminate stale Swift UI pid {pid}: {e}", "WARN")
        deadline = time.time() + 2.0
        remaining = set(stale_pids)
        while remaining and time.time() < deadline:
            finished = set()
            for pid in remaining:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    finished.add(pid)
                except Exception:
                    finished.add(pid)
            remaining -= finished
            if remaining:
                time.sleep(0.1)
        if remaining:
            log(
                f"Stale Swift UI pid(s) still present after SIGTERM: {', '.join(str(pid) for pid in sorted(remaining))}",
                "WARN",
            )

    def run(self):
        """Spawn Swift UI and block until stop."""
        self._spawn_swift_ui()
        self._stop_event.wait()

    # ------------------------------------------------------------------
    # Swift UI helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _current_bundle_root(executable_path: Path) -> Optional[Path]:
        for parent in executable_path.parents:
            if parent.name == "MacOS" and parent.parent.name == "Contents" and parent.parent.parent.suffix == ".app":
                return parent.parent.parent
        return None

    @staticmethod
    def _swift_ui_log_path() -> Path:
        return Path.home() / "Library" / "Logs" / "LocalWhisper" / "swift-ui.log"

    @staticmethod
    def _workspace_swift_ui_bundle(project_root: Path) -> Path:
        return project_root / "dist" / "LocalWhisperUI.app"

    @classmethod
    def _workspace_swift_ui_binary(cls, project_root: Path) -> Path:
        return cls._workspace_swift_ui_bundle(project_root) / "Contents" / "MacOS" / "LocalWhisperUI"

    @staticmethod
    def _ensure_swift_ui_bundle(built_binary: Path, bundle_root: Path, icon_src: Optional[Path] = None) -> Optional[Path]:
        try:
            import shutil
            import stat

            macos_dir = bundle_root / "Contents" / "MacOS"
            resources_dir = bundle_root / "Contents" / "Resources"
            macos_dir.mkdir(parents=True, exist_ok=True)
            resources_dir.mkdir(parents=True, exist_ok=True)

            dest = macos_dir / "LocalWhisperUI"
            shutil.copy2(str(built_binary), str(dest))
            dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

            info_plist = bundle_root / "Contents" / "Info.plist"
            info_plist.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>LocalWhisperUI</string>
    <key>CFBundleIdentifier</key>
    <string>com.local-whisper.ui</string>
    <key>CFBundleName</key>
    <string>Local Whisper UI</string>
    <key>CFBundleDisplayName</key>
    <string>Local Whisper UI</string>
    <key>CFBundleVersion</key>
    <string>1.6.1</string>
    <key>CFBundleShortVersionString</key>
    <string>1.6.1</string>
    <key>NSPrincipalClass</key>
    <string>NSApplication</string>
    <key>LSUIElement</key>
    <true/>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
</dict>
</plist>
""",
                encoding="utf-8",
            )
            if icon_src is not None and icon_src.exists():
                shutil.copy2(str(icon_src), str(resources_dir / "AppIcon.icns"))
            return dest
        except Exception as e:
            log(f"Failed to assemble LocalWhisperUI.app at {bundle_root}: {e}", "ERR")
            return None

    @staticmethod
    def _project_root_candidates(working_dir: Path, module_path: Path) -> list[Path]:
        roots: list[Path] = []
        for origin in (working_dir, *working_dir.parents, module_path.parent, *module_path.parents):
            ui_package = origin / "LocalWhisperUI" / "Package.swift"
            if ui_package.exists():
                roots.append(origin)
        unique: list[Path] = []
        seen: set[Path] = set()
        for root in roots:
            if root in seen:
                continue
            seen.add(root)
            unique.append(root)
        return unique

    def _swift_ui_candidates(self, bundle_root: Optional[Path], working_dir: Path, module_path: Path) -> list[Path]:
        candidates: list[Path] = []
        if bundle_root is not None:
            candidates.extend([
                bundle_root / "Contents" / "MacOS" / "LocalWhisperUI",
                bundle_root / "Contents" / "Resources" / "LocalWhisperUI",
            ])
        project_roots = self._project_root_candidates(working_dir, module_path)
        project_binaries = [
            self._workspace_swift_ui_binary(project_root)
            for project_root in project_roots
        ]
        installed_binaries = [
            Path.home() / "Applications" / "Local Whisper.app" / "Contents" / "MacOS" / "LocalWhisperUI",
        ]
        if bundle_root is None:
            candidates.extend(project_binaries)
            candidates.extend(installed_binaries)
        else:
            candidates.extend(installed_binaries)
            candidates.extend(project_binaries)
        seen: set[Path] = set()
        unique: list[Path] = []
        for path in candidates:
            if path in seen:
                continue
            seen.add(path)
            unique.append(path)
        return unique

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def _update_service(self):
        """Pull latest changes, update dependencies, rebuild Swift targets, and restart."""
        import shutil

        repo_root = Path(__file__).resolve().parents[2]
        log("Update requested from Swift UI.")

        try:
            # Step 1: git pull
            self._send_state_update("processing", status_text="Updating: pulling latest code...")
            git = shutil.which("git")
            if git:
                result = subprocess.run(
                    [git, "pull"],
                    cwd=str(repo_root),
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if result.returncode != 0:
                    log(f"git pull failed: {result.stderr.strip()}", "ERR")
                    self._send_state_update("error", status_text="Update failed: git pull error")
                    return
            else:
                log("git not found - skipping pull")

            # Step 2: update Python dependencies
            self._send_state_update("processing", status_text="Updating: installing dependencies...")
            for candidate in [
                repo_root / ".venv" / "bin" / "python",
                repo_root / "venv" / "bin" / "python",
            ]:
                if candidate.exists():
                    python = str(candidate)
                    break
            else:
                python = sys.executable

            subprocess.run(
                [python, "-m", "pip", "install", "-e", str(repo_root),
                 "--upgrade", "--upgrade-strategy", "eager",
                 "--quiet"],
                timeout=120,
            )

            # Step 3: rebuild Swift targets
            swift = shutil.which("swift")
            if swift:
                # LocalWhisperUI
                self._send_state_update("processing", status_text="Updating: rebuilding...")
                ui_dir = repo_root / "LocalWhisperUI"
                if ui_dir.exists():
                    cache_root = Path.home() / ".whisper" / "swift-build-cache"
                    module_cache = cache_root / "module-cache"
                    clang_cache = cache_root / "clang-cache"
                    build_home = cache_root / "home"
                    module_cache.mkdir(parents=True, exist_ok=True)
                    clang_cache.mkdir(parents=True, exist_ok=True)
                    build_home.mkdir(parents=True, exist_ok=True)
                    build_env = os.environ.copy()
                    build_env["HOME"] = str(build_home)
                    build_env["SWIFT_MODULECACHE_PATH"] = str(module_cache)
                    build_env["CLANG_MODULE_CACHE_PATH"] = str(clang_cache)
                    result = subprocess.run(
                        [swift, "build", "-c", "release"],
                        cwd=str(ui_dir),
                        capture_output=True,
                        env=build_env,
                        timeout=300,
                    )
                    if result.returncode == 0:
                        built_binary = ui_dir / ".build" / "release" / "LocalWhisperUI"
                        if built_binary.exists():
                            bundle_dest = self._workspace_swift_ui_bundle(repo_root)
                            icon_src = repo_root / "src" / "whisper_voice" / "assets" / "LocalWhisper.icns"
                            ui_binary = self._ensure_swift_ui_bundle(built_binary, bundle_dest, icon_src)
                            if ui_binary is not None:
                                log(f"LocalWhisperUI rebuilt at {ui_binary}", "OK")
                    else:
                        log("LocalWhisperUI build failed - continuing", "ERR")
            else:
                log("swift not found - skipping Swift rebuild")

            # Step 4: restart via exec
            self._send_state_update("processing", status_text="Restarting...")
            self._restart_service()

        except Exception as e:
            log(f"Update failed: {e}", "ERR")
            self._send_state_update("error", status_text="Update failed")

    # ------------------------------------------------------------------
    # Restart
    # ------------------------------------------------------------------

    def _restart_service(self):
        """Restart the service process via exec."""
        log("Restart requested from Swift UI.")
        self._cleanup()
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    # ------------------------------------------------------------------
    # Quit / cleanup
    # ------------------------------------------------------------------

    def _quit(self, _):
        """Quit the application with cleanup."""
        self._cleanup()

    def _cleanup(self):
        """Clean up all resources before exit."""
        with self._state_lock:
            if self._cleaned_up:
                return
            self._cleaned_up = True
        log("Shutting down...", "INFO")

        # Cancel any running timer
        if self._max_timer:
            self._max_timer.cancel()
            self._max_timer = None

        with self._state_lock:
            self._idle_timer_generation += 1
            idle_timer = self._idle_timer
            self._idle_timer = None
            self._grammar_idle_timer_generation += 1
            grammar_idle_timer = self._grammar_idle_timer
            self._grammar_idle_timer = None
        if idle_timer is not None:
            idle_timer.cancel()
        if grammar_idle_timer is not None:
            grammar_idle_timer.cancel()

        self._cancel_recording_grammar_prewarm("cleanup")
        # Stop recording if active
        if self.recorder.recording:
            log("Stopping active recording...", "INFO")
            self.recorder.stop()

        # Stop keyboard listener
        if self._keyboard_listener:
            try:
                self._keyboard_listener.stop()
                log("Keyboard listener stopped", "OK")
            except Exception:
                pass

        # Stop key interceptor
        if self._key_interceptor:
            try:
                self._key_interceptor.stop()
                log("Key interceptor stopped", "OK")
            except Exception:
                pass

        # Clean up grammar resources
        with self._grammar_lock:
            grammar = self.grammar
            self.grammar = None
        if grammar is not None:
            try:
                grammar.close()
            except Exception as e:
                log(f"Error closing grammar: {e}", "WARN")

        # Shut down transcription engine
        try:
            self.transcriber.close()
        except Exception as e:
            log(f"Error closing transcription engine: {e}", "ERR")

        # Stop command server
        try:
            self._cmd_server.stop()
        except Exception:
            pass

        # Stop IPC server
        try:
            self.ipc.stop()
        except Exception:
            pass

        # Kill Swift UI process if running
        if self._swift_process is not None:
            try:
                self._swift_process.terminate()
                log("Swift UI process terminated", "OK")
            except Exception:
                pass

        log("Goodbye!", "OK")

        # Unblock run()
        self._stop_event.set()


# ---------------------------------------------------------------------------
# Service logging
# ---------------------------------------------------------------------------

LOG_FILE = Path.home() / ".whisper" / "service.log"
LOG_MAX_SIZE = 1_000_000  # ~1MB


def _setup_service_logging():
    """Redirect stdout/stderr to service log when not attached to a terminal."""
    if sys.stdout.isatty():
        return
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > LOG_MAX_SIZE:
        LOG_FILE.write_text("")
    log_fd = open(LOG_FILE, "a", buffering=1, encoding="utf-8")
    sys.stdout = log_fd
    sys.stderr = log_fd


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def service_main():
    """Entry point for the service (launched via LaunchAgent or wh start)."""
    _setup_service_logging()

    # Older installs shipped a LaunchAgent plist that hard-pinned
    # HF_HUB_OFFLINE=1, which blocked on-demand downloads when users switched
    # engines. Clear it in-process so those installs get the fix on next
    # restart without needing to re-run setup.sh.
    os.environ.pop("HF_HUB_OFFLINE", None)

    # Single-instance lock
    lock_path = str(Path.home() / ".whisper" / "service.lock")
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY, 0o600)
    lock_file = os.fdopen(lock_fd, "w")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Local Whisper is already running.", file=sys.stderr)
        sys.exit(0)
    atexit.register(lambda: (fcntl.flock(lock_file, fcntl.LOCK_UN), lock_file.close()))

    config = get_config()

    # Check Accessibility permission first
    if not check_accessibility_trusted():
        request_accessibility_permission()
        log("Accessibility permission required - System Settings opened", "WARN")
        log("Grant access to this process, then run: wh restart", "WARN")

    # Check microphone permission with retries to handle the race where
    # setup.sh just granted it and macOS TCC hasn't propagated yet
    mic_ok, mic_msg = check_microphone_permission()
    if not mic_ok:
        for attempt in range(3):
            delay = (attempt + 1) * 3  # 3s, 6s, 9s
            log(f"Microphone not yet granted, retrying in {delay}s... ({attempt + 1}/3)", "WARN")
            time.sleep(delay)
            mic_ok, mic_msg = check_microphone_permission()
            if mic_ok:
                break

    if not mic_ok:
        log(f"Microphone permission denied: {mic_msg}", "ERR")
        log("Grant access: System Settings -> Privacy & Security -> Microphone -> Python", "ERR")
        log("Then run: wh restart", "ERR")
        # Exit 0 so launchd's KeepAlive doesn't hot-loop on user action.
        sys.exit(0)

    key_name = config.hotkey.key.upper().replace("_", " ")

    grammar_info = "Local Gemma" if config.text_enhancement.enabled else "Off"

    print()
    print(f"  {C_BOLD}╭────────────────────────────────────────╮{C_RESET}")
    print(f"  {C_BOLD}│{C_RESET}  {C_CYAN}Whisper{C_RESET} · Voice -> Text + Cleanup    {C_BOLD}│{C_RESET}")
    print(f"  {C_BOLD}│{C_RESET}  {C_GREEN}100% Local{C_RESET} · No Cloud · Private      {C_BOLD}│{C_RESET}")
    print(f"  {C_BOLD}├────────────────────────────────────────┤{C_RESET}")
    print(f"  {C_BOLD}│{C_RESET}  Double-tap {C_YELLOW}{key_name}{C_RESET} to start       {C_BOLD}│{C_RESET}")
    print(f"  {C_BOLD}│{C_RESET}  Tap once to stop -> copy to clipboard {C_BOLD}│{C_RESET}")
    print(f"  {C_BOLD}╰────────────────────────────────────────╯{C_RESET}")
    print()
    print(f"  {C_DIM}Engine:{C_RESET}  {config.transcription.engine}")
    print(f"  {C_DIM}Cleanup:{C_RESET} {grammar_info}")
    print(f"  {C_DIM}Config:{C_RESET}  {CONFIG_FILE}")
    print(f"  {C_DIM}Backup:{C_RESET}  {config.backup.path}")
    print()

    app = App()

    def handle_signal(*_):
        app._stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    app.run()
    app._cleanup()


if __name__ == "__main__":
    service_main()

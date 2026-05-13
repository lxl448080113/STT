# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""IPC mixin: Lite config/state/history sync for the Swift client."""

import copy
import hashlib
import subprocess
import threading

from .audio_processor import AudioProcessor
from .config import (
    add_replacement,
    reload_config,
    remove_replacement,
    update_config_field,
    update_config_fields,
)
from .grammar import Grammar
from .transcriber import Transcriber
from .utils import log


class IPCMixin:
    """Handles all IPC communication with the Swift client."""

    def _on_swift_connect(self):
        self._send_config_snapshot()
        self._send_state_update()
        self._send_history_update()

    def _send_state_update(self, phase: str = None, status_text: str = None):
        """Send current state to Swift client."""
        if phase is None:
            if self.recorder.recording:
                phase = "recording"
            elif self._busy:
                phase = "processing"
            else:
                phase = "idle"
        self.ipc.send({
            "type": "state_update",
            "phase": phase,
            "duration_seconds": self.recorder.duration if self.recorder.recording else 0.0,
            "rms_level": self.recorder.rms_level if self.recorder.recording else 0.0,
            "text": None,
            "status_text": status_text if status_text is not None else self._current_status,
        })

    def _send_state_done(self, text: str, status: str = "Copied!"):
        """Send done state with final text."""
        self._current_status = status
        self.ipc.send({
            "type": "state_update",
            "phase": "done",
            "duration_seconds": 0.0,
            "rms_level": 0.0,
            "text": text,
            "status_text": status,
        })

    def _send_state_error(self, msg: str):
        """Send error state."""
        self._current_status = msg
        self.ipc.send({
            "type": "state_update",
            "phase": "error",
            "duration_seconds": 0.0,
            "rms_level": 0.0,
            "text": None,
            "status_text": msg,
        })

    def _send_history_update(self):
        """Send history entries to Swift client."""
        entries = self.backup.get_history(limit=100)
        serialized = []
        audio_history = self.backup.get_audio_history()
        audio_by_stem = {a["path"].stem: str(a["path"]) for a in audio_history}
        for e in entries:
            entry_id = e["path"].stem
            audio_path = audio_by_stem.get(entry_id)
            ts = e["timestamp"]
            ts_float = ts.timestamp() if hasattr(ts, "timestamp") else float(ts)
            serialized.append({
                "id": entry_id,
                "text": e.get("fixed") or e.get("raw", ""),
                "timestamp": ts_float,
                "audio_path": audio_path,
            })
        self.ipc.send({"type": "history_update", "entries": serialized})

    def _send_config_snapshot(self):
        """Send full config snapshot to Swift client."""
        cfg = self.config
        self.ipc.send({"type": "config_snapshot", "config": {
            "hotkey": {
                "key": cfg.hotkey.key,
                "double_tap_threshold": cfg.hotkey.double_tap_threshold,
            },
            "transcription": {"engine": cfg.transcription.engine},
            "qwen3_asr_zh": {
                "model_path": cfg.qwen3_asr_zh.model_path,
                "language": cfg.qwen3_asr_zh.language,
                "timeout": cfg.qwen3_asr_zh.timeout,
                "idle_unload_minutes": cfg.qwen3_asr_zh.idle_unload_minutes,
            },
            "text_enhancement": {
                "enabled": cfg.text_enhancement.enabled,
                "model_path": cfg.text_enhancement.model_path,
                "mode": cfg.text_enhancement.mode,
                "idle_unload_minutes": cfg.text_enhancement.idle_unload_minutes,
                "auto_cleanup": cfg.text_enhancement.auto_cleanup,
                "force_cleanup": cfg.text_enhancement.force_cleanup,
                "min_cleanup_recording_seconds": cfg.text_enhancement.min_cleanup_recording_seconds,
                "prompt": cfg.text_enhancement.prompt,
            },
            "audio": {
                "sample_rate": cfg.audio.sample_rate,
                "min_duration": cfg.audio.min_duration,
                "max_duration": cfg.audio.max_duration,
                "min_rms": cfg.audio.min_rms,
                "vad_enabled": cfg.audio.vad_enabled,
                "noise_reduction": cfg.audio.noise_reduction,
                "normalize_audio": cfg.audio.normalize_audio,
            },
            "ui": {
                "show_overlay": cfg.ui.show_overlay,
                "overlay_opacity": cfg.ui.overlay_opacity,
                "sounds_enabled": cfg.ui.sounds_enabled,
                "notifications_enabled": cfg.ui.notifications_enabled,
                "auto_paste": cfg.ui.auto_paste,
                "copy_to_clipboard": cfg.ui.copy_to_clipboard,
            },
            "backup": {
                "directory": str(cfg.backup.directory),
                "history_limit": cfg.backup.history_limit,
            },
            "dictation": {
                "enabled": cfg.dictation.enabled,
                "commands": cfg.dictation.commands,
            },
            "replacements": {
                "enabled": cfg.replacements.enabled,
                "rules": cfg.replacements.rules,
            },
        }})

    def _reload_runtime_config(self):
        """Reload config from disk and refresh lightweight runtime objects."""
        self.config = reload_config()
        self.audio_processor = AudioProcessor(self.config)

    def _send_config_update_result(self, ok: bool, message: str = None):
        self.ipc.send({
            "type": "config_update_result",
            "ok": ok,
            "message": message,
        })

    @staticmethod
    def _prompt_hash(prompt: str) -> str:
        return hashlib.sha1((prompt or "").encode("utf-8")).hexdigest()[:8]

    def _apply_text_enhancement_update(self, key: str, old_cfg, new_cfg):
        """Apply text-enhancement config changes to the live runtime."""
        old_te = old_cfg.text_enhancement
        new_te = new_cfg.text_enhancement

        if key == "enabled":
            if new_te.enabled:
                if self.grammar is None:
                    self.grammar = Grammar()
                self._grammar_ready = False
                self._last_grammar_use = 0.0
                self._schedule_grammar_idle_unload()
                log("Text enhancement enabled (Gemma lazy load)", "INFO")
            else:
                self._schedule_grammar_idle_unload()
                self._cancel_recording_grammar_prewarm("text-enhancement-disabled")
                with self._grammar_lock:
                    grammar = self.grammar
                    self._grammar_ready = False
                if grammar is not None:
                    try:
                        grammar.close()
                    except Exception as e:
                        log(f"Gemma close during disable failed: {e}", "WARN")
                self.grammar = None
                self._grammar_prime_active = False
                log("Text enhancement disabled", "INFO")
            return

        if not new_te.enabled:
            return

        if self.grammar is None:
            self.grammar = Grammar()
            self._grammar_ready = False

        if key == "model_path" and old_te.model_path != new_te.model_path:
            with self._grammar_lock:
                grammar = self.grammar
                self._grammar_ready = False
            if grammar is not None:
                try:
                    grammar.close()
                except Exception as e:
                    log(f"Gemma close before model-path switch failed: {e}", "WARN")
            self.grammar = Grammar()
            log("Text enhancement model path updated; Gemma will reload on next cleanup", "INFO")
            return

        if key == "mode" and new_te.mode != "light_cleanup":
            log("Lite build only supports light_cleanup; config was normalized", "WARN")
            return

        if key == "idle_unload_minutes":
            self._schedule_grammar_idle_unload()
            minutes = new_te.idle_unload_minutes
            if minutes > 0:
                log(f"Gemma idle unload updated to {minutes}min", "INFO")
            else:
                log("Gemma auto-unload disabled", "INFO")
            return

        if key == "prompt":
            prompt = (new_te.prompt or "").strip()
            log(
                f"Text enhancement prompt updated ({'custom' if prompt else 'fallback'}, len={len(prompt)} hash={self._prompt_hash(prompt) if prompt else 'fallback'})",
                "INFO",
            )
            return

        if key == "auto_cleanup":
            log(f"Text enhancement auto_cleanup set to {new_te.auto_cleanup}", "INFO")
            return

        if key == "force_cleanup":
            log(f"Text enhancement force_cleanup set to {new_te.force_cleanup}", "INFO")
            return

        if key == "min_cleanup_recording_seconds":
            log(
                f"Text enhancement duration gate updated to {new_te.min_cleanup_recording_seconds:.1f}s",
                "INFO",
            )
            return

    def _apply_qwen_config_update(self, key: str, old_cfg, new_cfg):
        """Apply qwen config changes to the live runtime."""
        old_qwen = old_cfg.qwen3_asr_zh
        new_qwen = new_cfg.qwen3_asr_zh

        if key == "idle_unload_minutes":
            self._schedule_idle_unload()
            minutes = new_qwen.idle_unload_minutes
            if minutes > 0:
                log(f"Qwen idle unload updated to {minutes}min", "INFO")
            else:
                log("Qwen auto-unload disabled", "INFO")
            return

        if key == "model_path" and old_qwen.model_path != new_qwen.model_path:
            try:
                self.transcriber.close()
            except Exception as e:
                log(f"Qwen close before model-path switch failed: {e}", "WARN")
            self.transcriber = Transcriber()
            self._models_loaded = False
            self._last_model_use = 0.0
            self._schedule_idle_unload()
            log("Qwen model path updated; ASR engine will reload on next request", "INFO")
            return

        if key == "timeout":
            log(f"Qwen timeout updated to {new_qwen.timeout}", "INFO")
            return

        if key == "language":
            log(f"Qwen language updated to {new_qwen.language}", "INFO")

    def _handle_config_update(self, section: str, key: str, value):
        """Legacy single-field config update path. Internally handled as batch."""
        log(f"[config_update_legacy] section={section} key={key}", "INFO")
        self._handle_config_update_batch([
            {"section": section, "key": key, "value": value},
        ])

    def _handle_config_update_batch(self, changes: list[dict]):
        """Persist config changes, reload once, and apply runtime updates."""
        old_config = copy.deepcopy(self.config)
        if not changes or not update_config_fields(changes):
            self._send_config_update_result(False, "配置保存失败")
            self._send_state_error("配置保存失败")
            return

        changed_key_labels = [
            f"{str(change.get('section', ''))}.{str(change.get('key', ''))}"
            for change in changes
        ]
        log(f"[config_update_batch] changed_keys={changed_key_labels}", "INFO")
        for change in changes:
            if (
                str(change.get("section", "")) == "text_enhancement"
                and str(change.get("key", "")) == "prompt"
            ):
                prompt_value = str(change.get("value") or "")
                log(
                    f"[prompt_update] len={len(prompt_value)} hash={self._prompt_hash(prompt_value)}",
                    "INFO",
                )

        self._reload_runtime_config()

        changed_keys = {(str(change.get("section", "")), str(change.get("key", ""))) for change in changes}
        text_enhancement_order = [
            "enabled",
            "model_path",
            "mode",
            "idle_unload_minutes",
            "auto_cleanup",
            "force_cleanup",
            "min_cleanup_recording_seconds",
            "prompt",
        ]
        qwen_order = [
            "model_path",
            "language",
            "timeout",
            "idle_unload_minutes",
        ]

        for key in text_enhancement_order:
            if ("text_enhancement", key) in changed_keys:
                self._apply_text_enhancement_update(key, old_config, self.config)
        for key in qwen_order:
            if ("qwen3_asr_zh", key) in changed_keys:
                self._apply_qwen_config_update(key, old_config, self.config)
        if ("hotkey", "key") in changed_keys:
            log(f"Hotkey updated to {self.config.hotkey.key}", "INFO")
        if ("hotkey", "double_tap_threshold") in changed_keys:
            log(
                f"Hotkey double-tap threshold updated to {self.config.hotkey.double_tap_threshold:.2f}s",
                "INFO",
            )

        self._send_config_snapshot()
        self._send_config_update_result(True, None)

    def _handle_ipc_message(self, msg: dict):
        """Handle incoming message from Swift client."""
        msg_type = msg.get("type")
        if msg_type == "action":
            action = msg.get("action")
            if action == "retry":
                threading.Thread(target=self._retry, args=(None,), daemon=True).start()
            elif action == "copy":
                threading.Thread(target=self._copy, args=(None,), daemon=True).start()
            elif action == "quit":
                self._quit(None)
            elif action == "reveal":
                file_id = msg.get("id", "")
                audio_path = self.backup.audio_history_dir / f"{file_id}.wav"
                if audio_path.exists():
                    subprocess.Popen(["open", "-R", str(audio_path)])
            elif action == "restart":
                threading.Thread(target=self._restart_service, daemon=True).start()
            elif action == "update":
                threading.Thread(target=self._update_service, daemon=True).start()
            elif action == "resync_audio":
                threading.Thread(target=self._resync_audio, daemon=True).start()
        elif msg_type == "config_update":
            section = msg.get("section", "")
            key = msg.get("key", "")
            value = msg.get("value")
            if section and key and value is not None:
                self._handle_config_update(section, key, value)
        elif msg_type == "config_update_batch":
            changes = msg.get("changes")
            if isinstance(changes, list) and changes:
                self._handle_config_update_batch(changes)
        elif msg_type == "replacement_add":
            spoken = msg.get("spoken", "").strip()
            replacement = msg.get("replacement", "").strip()
            if spoken and replacement:
                add_replacement(spoken, replacement)
                self._reload_runtime_config()
                self._send_config_snapshot()
        elif msg_type == "replacement_remove":
            spoken = msg.get("spoken", "").strip()
            if spoken:
                remove_replacement(spoken)
                self._reload_runtime_config()
                self._send_config_snapshot()
        elif msg_type in {"engine_switch", "engine_remove_cache", "backend_switch"}:
            log(f"Ignoring unsupported IPC message in Lite build: {msg_type}", "WARN")

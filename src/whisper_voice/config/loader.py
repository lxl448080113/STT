# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Configuration loader: reads config.toml and returns a Config instance.
"""

import sys
import threading
import tomllib
from typing import Optional

from . import schema as _schema
from .schema import (
    AudioConfig,
    BackupConfig,
    Config,
    DictationConfig,
    HotkeyConfig,
    Qwen3ASRZHConfig,
    ReplacementsConfig,
    TextEnhancementConfig,
    TranscriptionConfig,
    UIConfig,
)


def _is_valid_url(url: str) -> bool:
    """Legacy helper retained for import compatibility."""
    return isinstance(url, str) and url.startswith(("http://", "https://"))


def _validate_config(config: Config):
    """Validate and sanitize configuration values."""
    if config.transcription.engine != "qwen3_asr_zh":
        print(
            "Config note: only qwen3_asr_zh is supported; resetting transcription.engine",
            file=sys.stderr,
        )
        config.transcription.engine = "qwen3_asr_zh"

    if config.qwen3_asr_zh.idle_unload_minutes < 0:
        config.qwen3_asr_zh.idle_unload_minutes = 0

    if config.text_enhancement.idle_unload_minutes < 0:
        config.text_enhancement.idle_unload_minutes = 0
    if config.text_enhancement.min_cleanup_recording_seconds < 0:
        config.text_enhancement.min_cleanup_recording_seconds = 0.0

    if config.text_enhancement.mode != "light_cleanup":
        print(
            f"Config warning: invalid text_enhancement.mode '{config.text_enhancement.mode}', using 'light_cleanup'",
            file=sys.stderr,
        )
        config.text_enhancement.mode = "light_cleanup"

    valid_keys = {
        "alt_r", "alt_l", "ctrl_r", "ctrl_l", "cmd_r", "cmd_l",
        "shift_r", "shift_l", "caps_lock",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    }
    if config.hotkey.key not in valid_keys:
        print(f"Config warning: Invalid hotkey '{config.hotkey.key}', using 'alt_r'", file=sys.stderr)
        config.hotkey.key = "alt_r"

    if config.hotkey.double_tap_threshold <= 0:
        config.hotkey.double_tap_threshold = 0.4

    if config.audio.sample_rate <= 0:
        config.audio.sample_rate = 16000
    if config.audio.min_duration < 0:
        config.audio.min_duration = 0
    if isinstance(config.audio.max_duration, float):
        config.audio.max_duration = int(config.audio.max_duration)
    if config.audio.max_duration < 0:
        config.audio.max_duration = 0
    if not 0.0 <= config.audio.min_rms <= 1.0:
        config.audio.min_rms = 0.005
    if not 0.0 <= config.ui.overlay_opacity <= 1.0:
        config.ui.overlay_opacity = 0.92

    if not isinstance(config.backup.history_limit, int) or config.backup.history_limit < 0:
        config.backup.history_limit = 0
    elif config.backup.history_limit > 1000:
        config.backup.history_limit = 1000


def _load_hotkey(config: Config, data: dict) -> None:
    if "hotkey" not in data:
        return
    section = data["hotkey"]
    config.hotkey = HotkeyConfig(
        key=section.get("key", config.hotkey.key),
        double_tap_threshold=section.get("double_tap_threshold", config.hotkey.double_tap_threshold),
    )


def _load_transcription(config: Config, data: dict) -> None:
    if "transcription" in data:
        config.transcription = TranscriptionConfig(
            engine=data["transcription"].get("engine", config.transcription.engine),
        )

    if "qwen3_asr_zh" not in data:
        return
    section = data["qwen3_asr_zh"]
    config.qwen3_asr_zh = Qwen3ASRZHConfig(
        model_path=section.get("model_path", config.qwen3_asr_zh.model_path),
        language=section.get("language", config.qwen3_asr_zh.language),
        timeout=section.get("timeout", config.qwen3_asr_zh.timeout),
        idle_unload_minutes=section.get(
            "idle_unload_minutes",
            config.qwen3_asr_zh.idle_unload_minutes,
        ),
    )


def _load_text_enhancement(config: Config, data: dict) -> None:
    section = data.get("text_enhancement")
    if not isinstance(section, dict):
        return

    legacy_idle_seconds = section.get("idle_unload_seconds")
    idle_minutes = section.get(
        "idle_unload_minutes",
        config.text_enhancement.idle_unload_minutes,
    )
    if "idle_unload_minutes" not in section and legacy_idle_seconds is not None:
        try:
            idle_minutes = max(1, int((int(legacy_idle_seconds) + 59) // 60))
        except (TypeError, ValueError):
            idle_minutes = config.text_enhancement.idle_unload_minutes

    legacy_always_cleanup = section.get("always_cleanup")
    force_cleanup = section.get("force_cleanup", config.text_enhancement.force_cleanup)
    if "force_cleanup" not in section and legacy_always_cleanup is not None:
        force_cleanup = bool(legacy_always_cleanup)

    config.text_enhancement = TextEnhancementConfig(
        enabled=section.get("enabled", config.text_enhancement.enabled),
        model_path=section.get("model_path", config.text_enhancement.model_path),
        mode=section.get("mode", config.text_enhancement.mode),
        idle_unload_minutes=idle_minutes,
        auto_cleanup=section.get("auto_cleanup", config.text_enhancement.auto_cleanup),
        force_cleanup=force_cleanup,
        min_cleanup_recording_seconds=section.get(
            "min_cleanup_recording_seconds",
            config.text_enhancement.min_cleanup_recording_seconds,
        ),
        prompt=section.get("prompt", config.text_enhancement.prompt),
    )


def _load_audio(config: Config, data: dict) -> None:
    if "audio" not in data:
        return
    section = data["audio"]
    config.audio = AudioConfig(
        sample_rate=section.get("sample_rate", config.audio.sample_rate),
        min_duration=section.get("min_duration", config.audio.min_duration),
        max_duration=section.get("max_duration", config.audio.max_duration),
        min_rms=section.get("min_rms", config.audio.min_rms),
        vad_enabled=section.get("vad_enabled", config.audio.vad_enabled),
        noise_reduction=section.get("noise_reduction", config.audio.noise_reduction),
        normalize_audio=section.get("normalize_audio", config.audio.normalize_audio),
    )


def _load_ui(config: Config, data: dict) -> None:
    output_data = data.get("output") or data.get("ui")
    if not isinstance(output_data, dict):
        return
    config.ui = UIConfig(
        show_overlay=output_data.get("show_overlay", config.ui.show_overlay),
        overlay_opacity=output_data.get("overlay_opacity", config.ui.overlay_opacity),
        sounds_enabled=output_data.get("sounds_enabled", config.ui.sounds_enabled),
        notifications_enabled=output_data.get("notifications_enabled", config.ui.notifications_enabled),
        auto_paste=output_data.get("auto_paste", config.ui.auto_paste),
        copy_to_clipboard=output_data.get("copy_to_clipboard", config.ui.copy_to_clipboard),
    )


def _load_backup(config: Config, data: dict) -> None:
    if "backup" not in data:
        return
    section = data["backup"]
    config.backup = BackupConfig(
        directory=section.get("directory", config.backup.directory),
        history_limit=section.get("history_limit", config.backup.history_limit),
    )


def _load_replacements(config: Config, data: dict) -> None:
    if "replacements" not in data:
        return
    section = data["replacements"]
    rules = section.get("rules", {})
    if not isinstance(rules, dict):
        rules = {}
    rules = {str(k): str(v) for k, v in rules.items()}
    config.replacements = ReplacementsConfig(
        enabled=section.get("enabled", config.replacements.enabled),
        rules=rules,
    )


def _load_dictation(config: Config, data: dict) -> None:
    if "dictation" not in data:
        return
    section = data["dictation"]
    commands = section.get("commands", {})
    if not isinstance(commands, dict):
        commands = {}
    commands = {str(k): str(v) for k, v in commands.items()}
    config.dictation = DictationConfig(
        enabled=section.get("enabled", config.dictation.enabled),
        commands=commands,
    )


def load_config() -> Config:
    """Load configuration from file, creating default if missing."""
    _schema.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        _schema.CONFIG_DIR.chmod(0o700)
    except OSError:
        pass

    if not _schema.CONFIG_FILE.exists():
        _schema.CONFIG_FILE.write_text(_schema.DEFAULT_CONFIG, encoding="utf-8")

    try:
        if (_schema.CONFIG_FILE.stat().st_mode & 0o777) != 0o600:
            _schema.CONFIG_FILE.chmod(0o600)
    except OSError:
        pass

    data = {}
    try:
        with open(_schema.CONFIG_FILE, "rb") as f:
            data = tomllib.load(f)
    except Exception as e:
        print(f"Config parse error: {e}", file=sys.stderr)

    config = Config()
    _load_hotkey(config, data)
    _load_transcription(config, data)
    _load_text_enhancement(config, data)
    _load_audio(config, data)
    _load_ui(config, data)
    _load_backup(config, data)
    _load_replacements(config, data)
    _load_dictation(config, data)

    _validate_config(config)
    return config


_config: Optional[Config] = None
_config_lock = threading.Lock()


def get_config() -> Config:
    """Get the global configuration instance (thread-safe)."""
    global _config
    if _config is None:
        with _config_lock:
            if _config is None:
                _config = load_config()
    return _config


def reload_config() -> Config:
    """Reload configuration from disk and replace the global cache."""
    global _config
    with _config_lock:
        _config = load_config()
        return _config

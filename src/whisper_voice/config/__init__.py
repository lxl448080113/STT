# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Configuration package for Local Whisper Lite.
"""

from .loader import (
    _is_valid_url,
    _validate_config,
    get_config,
    load_config,
    reload_config,
)
from .mutations import (
    _read_replacements_rules,
    _write_replacements_rules,
    add_replacement,
    remove_replacement,
    update_config_field,
    update_config_fields,
)
from .schema import (
    CONFIG_DIR,
    CONFIG_FILE,
    DEFAULT_CONFIG,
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
from .toml_helpers import (
    _find_in_section,
    _replace_in_section,
    _serialize_toml_value,
)

__all__ = [
    "CONFIG_DIR",
    "CONFIG_FILE",
    "DEFAULT_CONFIG",
    "TranscriptionConfig",
    "Qwen3ASRZHConfig",
    "HotkeyConfig",
    "TextEnhancementConfig",
    "AudioConfig",
    "UIConfig",
    "BackupConfig",
    "ReplacementsConfig",
    "DictationConfig",
    "Config",
    "load_config",
    "get_config",
    "reload_config",
    "_is_valid_url",
    "_validate_config",
    "_find_in_section",
    "_replace_in_section",
    "_serialize_toml_value",
    "_read_replacements_rules",
    "_write_replacements_rules",
    "add_replacement",
    "remove_replacement",
    "update_config_field",
    "update_config_fields",
]

# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""
Configuration schema: constants, defaults, and dataclasses.
"""

from dataclasses import dataclass, field
from pathlib import Path

CONFIG_DIR = Path.home() / ".whisper"
CONFIG_FILE = CONFIG_DIR / "config.toml"

DEFAULT_CONFIG = """# Local Whisper Lite Configuration

[hotkey]
key = "alt_r"
double_tap_threshold = 0.4

[transcription]
engine = "qwen3_asr_zh"

[qwen3_asr_zh]
model_path = "~/.whisper/models/qwen3-asr-1.7b-4bit"
language = "zh"
timeout = 0
idle_unload_minutes = 5

[text_enhancement]
enabled = true
model_path = "~/.whisper/models/gemma-4-e2b-4bit"
mode = "light_cleanup"
idle_unload_minutes = 1
auto_cleanup = true
force_cleanup = false
min_cleanup_recording_seconds = 10.0
prompt = ""

[audio]
sample_rate = 16000
min_duration = 0
max_duration = 0
min_rms = 0.005
vad_enabled = true
noise_reduction = true
normalize_audio = true

[ui]
show_overlay = true
overlay_opacity = 0.92
sounds_enabled = false
notifications_enabled = false
auto_paste = true
copy_to_clipboard = true

[backup]
directory = "~/.whisper"
history_limit = 0

[replacements]
enabled = false

[dictation]
enabled = true

[dictation.commands]
"""


@dataclass
class HotkeyConfig:
    key: str = "alt_r"
    double_tap_threshold: float = 0.4


@dataclass
class TranscriptionConfig:
    engine: str = "qwen3_asr_zh"


@dataclass
class Qwen3ASRZHConfig:
    model_path: str = "~/.whisper/models/qwen3-asr-1.7b-4bit"
    language: str = "zh"
    timeout: int = 0
    idle_unload_minutes: int = 5


@dataclass
class TextEnhancementConfig:
    enabled: bool = True
    model_path: str = "~/.whisper/models/gemma-4-e2b-4bit"
    mode: str = "light_cleanup"
    idle_unload_minutes: int = 1
    auto_cleanup: bool = True
    force_cleanup: bool = False
    min_cleanup_recording_seconds: float = 10.0
    prompt: str = ""


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    min_duration: float = 0
    max_duration: int = 0
    min_rms: float = 0.005
    vad_enabled: bool = True
    noise_reduction: bool = True
    normalize_audio: bool = True


@dataclass
class UIConfig:
    show_overlay: bool = True
    overlay_opacity: float = 0.92
    sounds_enabled: bool = False
    notifications_enabled: bool = False
    auto_paste: bool = True
    copy_to_clipboard: bool = True


@dataclass
class BackupConfig:
    directory: str = "~/.whisper"
    history_limit: int = 0

    @property
    def path(self) -> Path:
        return Path(self.directory).expanduser()


@dataclass
class ReplacementsConfig:
    enabled: bool = False
    rules: dict[str, str] = field(default_factory=dict)


@dataclass
class DictationConfig:
    enabled: bool = True
    commands: dict[str, str] = field(default_factory=dict)


@dataclass
class Config:
    hotkey: HotkeyConfig = field(default_factory=HotkeyConfig)
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    qwen3_asr_zh: Qwen3ASRZHConfig = field(default_factory=Qwen3ASRZHConfig)
    text_enhancement: TextEnhancementConfig = field(default_factory=TextEnhancementConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    ui: UIConfig = field(default_factory=UIConfig)
    backup: BackupConfig = field(default_factory=BackupConfig)
    replacements: ReplacementsConfig = field(default_factory=ReplacementsConfig)
    dictation: DictationConfig = field(default_factory=DictationConfig)

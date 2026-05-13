# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""Build and restart commands for the LocalWhisperUI Swift package."""

import shutil
import subprocess
import sys
import time
from pathlib import Path

from .constants import C_DIM, C_GREEN, C_RED, C_RESET, C_YELLOW, INSTALL_BREW, get_install_method
from .lifecycle import _is_running, cmd_start, cmd_stop


def _local_whisper_ui_dir() -> Path:
    """Return the LocalWhisperUI Swift package source directory."""
    candidates: list[Path] = []
    cwd = Path.cwd()
    candidates.extend([
        cwd / "repo" / "LocalWhisperUI",
        cwd / "LocalWhisperUI",
        Path(__file__).resolve().parent.parent.parent.parent / "LocalWhisperUI",
    ])
    for parent in cwd.parents:
        candidates.append(parent / "repo" / "LocalWhisperUI")
        candidates.append(parent / "LocalWhisperUI")
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if (resolved / "Package.swift").exists():
            return resolved
    return Path(__file__).resolve().parent.parent.parent.parent / "LocalWhisperUI"


def _local_whisper_ui_binary() -> Path:
    """Return the expected path of the development LocalWhisperUI bundle executable."""
    return _local_whisper_ui_bundle() / "Contents" / "MacOS" / "LocalWhisperUI"


def _local_whisper_ui_bundle() -> Path:
    """Return the development LocalWhisperUI.app bundle path."""
    return _local_whisper_ui_dir().parent / "dist" / "LocalWhisperUI.app"


def _local_whisper_ui_sources_newer_than_binary() -> bool:
    """Return True if any LocalWhisperUI Swift source is newer than the installed binary."""
    binary = _local_whisper_ui_binary()
    if not binary.exists():
        return True
    binary_mtime = binary.stat().st_mtime
    sources_dir = _local_whisper_ui_dir() / "Sources"
    if not sources_dir.exists():
        return False
    for src in sources_dir.rglob("*.swift"):
        if src.stat().st_mtime > binary_mtime:
            return True
    return False


def _build_local_whisper_ui(swift: str) -> bool:
    """Build the LocalWhisperUI Swift package.

    Returns True on success, False on failure.
    """
    ui_dir = _local_whisper_ui_dir()
    if not ui_dir.exists():
        print(f"{C_RED}LocalWhisperUI directory not found: {ui_dir}{C_RESET}", file=sys.stderr)
        return False

    print(f"{C_DIM}Building LocalWhisperUI...{C_RESET}")
    result = subprocess.run(
        [swift, "build", "-c", "release"],
        cwd=str(ui_dir),
    )
    if result.returncode != 0:
        print(f"{C_RED}LocalWhisperUI build failed{C_RESET}", file=sys.stderr)
        return False

    built_binary = ui_dir / ".build" / "release" / "LocalWhisperUI"
    if not built_binary.exists():
        print(f"{C_RED}Built binary not found: {built_binary}{C_RESET}", file=sys.stderr)
        return False

    bundle_root = _local_whisper_ui_bundle()
    macos_dir = bundle_root / "Contents" / "MacOS"
    resources_dir = bundle_root / "Contents" / "Resources"
    macos_dir.mkdir(parents=True, exist_ok=True)
    resources_dir.mkdir(parents=True, exist_ok=True)

    dest_binary = macos_dir / "LocalWhisperUI"
    shutil.copy2(str(built_binary), str(dest_binary))
    dest_binary.chmod(0o755)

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
    icon_src = ui_dir.parent / "src" / "whisper_voice" / "assets" / "LocalWhisper.icns"
    if icon_src.exists():
        shutil.copy2(str(icon_src), str(resources_dir / "AppIcon.icns"))

    print(f"{C_GREEN}LocalWhisperUI built:{C_RESET} {bundle_root}")
    return True


def _homebrew_ui_binary() -> Path:
    """Return the expected path of the LocalWhisperUI binary in a Homebrew Cellar install."""
    return Path(sys.prefix).parent / "LocalWhisperUI.app" / "Contents" / "MacOS" / "LocalWhisperUI"


def cmd_build():
    """Build the LocalWhisperUI Swift package."""
    if get_install_method() == INSTALL_BREW:
        # Homebrew builds the Swift UI during formula install
        cellar_bin = _homebrew_ui_binary()
        home_bin = _local_whisper_ui_binary()
        if cellar_bin.exists() or home_bin.exists():
            print(f"{C_GREEN}LocalWhisperUI already installed{C_RESET} (Homebrew)")
        else:
            print(f"{C_YELLOW}LocalWhisperUI not available.{C_RESET}")
            print(f"  {C_DIM}Reinstall with: brew reinstall local-whisper{C_RESET}")
        return

    swift = shutil.which("swift")
    if not swift:
        print(f"{C_RED}swift not found - install Xcode or Xcode Command Line Tools{C_RESET}", file=sys.stderr)
        sys.exit(1)

    if not _build_local_whisper_ui(swift):
        sys.exit(1)


def cmd_restart(rebuild: bool = False):
    """Stop then start, optionally rebuilding LocalWhisperUI first."""
    is_brew = get_install_method() == INSTALL_BREW

    if not is_brew:
        needs_ui_rebuild = rebuild or _local_whisper_ui_sources_newer_than_binary()

        swift = None
        if needs_ui_rebuild:
            swift = shutil.which("swift")
            if not swift:
                print(f"{C_RED}swift not found - install Xcode or Xcode Command Line Tools{C_RESET}", file=sys.stderr)
                sys.exit(1)

        if needs_ui_rebuild:
            if not rebuild:
                print(f"{C_YELLOW}LocalWhisperUI sources changed - rebuilding...{C_RESET}")
            if not _build_local_whisper_ui(swift):
                sys.exit(1)

    cmd_stop()
    # Wait for lock to actually release (up to 3s)
    for _ in range(30):
        time.sleep(0.1)
        running, _ = _is_running()
        if not running:
            break
    cmd_start()

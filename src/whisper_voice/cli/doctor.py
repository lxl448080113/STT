# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""Doctor and update commands."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from .constants import (
    C_BOLD,
    C_CYAN,
    C_DIM,
    C_GREEN,
    C_RED,
    C_RESET,
    C_YELLOW,
    INSTALL_BREW,
    INSTALL_SOURCE,
    MODEL_DIR,
    get_install_method,
)
from .lifecycle import _get_config_path, _is_running


def _doctor_pass(msg: str):
    print(f"  {C_GREEN}✓{C_RESET}  {msg}")

def _doctor_fail(msg: str, hint: str = ""):
    print(f"  {C_RED}✗{C_RESET}  {msg}")
    if hint:
        print(f"      {C_DIM}→ {hint}{C_RESET}")

def _doctor_warn(msg: str, hint: str = ""):
    print(f"  {C_YELLOW}⚠{C_RESET}  {msg}")
    if hint:
        print(f"      {C_DIM}→ {hint}{C_RESET}")

def _doctor_info(msg: str):
    print(f"  {C_DIM}›{C_RESET}  {msg}")

def _doctor_fixing(msg: str):
    print(f"      {C_CYAN}→ {msg}{C_RESET}")


def _get_macos_major() -> Optional[int]:
    """Return the major macOS version number, or None."""
    try:
        result = subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True)
        return int(result.stdout.strip().split(".")[0])
    except Exception:
        return None


def _get_venv_python() -> Optional[str]:
    """Return the python interpreter for this installation."""
    if get_install_method() == INSTALL_BREW:
        return sys.executable

    # Source install: look for project venv
    try:
        project_root = Path(__file__).resolve().parents[3]
        for candidate in [
            project_root / ".venv" / "bin" / "python",
            project_root / "venv" / "bin" / "python",
        ]:
            if candidate.exists():
                return str(candidate)
    except (IndexError, OSError):
        pass
    return sys.executable


def cmd_doctor(args: list):
    """Check system health and optionally fix issues.

    Flags:
        --fix               Attempt automatic repair for fixable issues.
        --report [PATH]     Write a redacted, shareable diagnostic report.
                            Defaults to ~/Desktop/local-whisper-doctor.md.
    """
    fix = "--fix" in args
    report_idx = -1
    for flag in ("--report", "-r"):
        if flag in args:
            report_idx = args.index(flag)
            break
    if report_idx >= 0:
        report_path: Path
        if report_idx + 1 < len(args) and not args[report_idx + 1].startswith("-"):
            report_path = Path(args[report_idx + 1]).expanduser()
        else:
            report_path = Path.home() / "Desktop" / "local-whisper-doctor.md"
        from .doctor_report import write_doctor_report
        write_doctor_report(report_path)
        return

    core_ok = True
    install_method = get_install_method()
    python = _get_venv_python()

    print()
    print(f"  {C_BOLD}Core{C_RESET}")
    print()

    # 1. Python version
    v = sys.version_info
    if v >= (3, 11):
        _doctor_pass(f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        _doctor_fail(f"Python {v.major}.{v.minor}.{v.micro}", "Python 3.11+ required")
        core_ok = False

    # 2. Virtual environment (source installs only)
    if install_method == INSTALL_SOURCE:
        project_root = Path(__file__).resolve().parents[3]
        venv_dir = project_root / ".venv"
        if venv_dir.is_dir():
            _doctor_pass("Virtual environment")
        else:
            _doctor_fail("Virtual environment not found", f"Run: python3 -m venv {venv_dir}")
            core_ok = False
    elif install_method == INSTALL_BREW:
        _doctor_pass("Homebrew installation")

    # 3. Core Python packages
    missing_pkgs = []
    for pkg in ["sounddevice", "numpy", "pynput", "requests", "soundfile", "mlx_audio", "mlx_vlm"]:
        try:
            __import__(pkg)
        except ImportError:
            missing_pkgs.append(pkg)
    if not missing_pkgs:
        _doctor_pass("Core Python packages")
    else:
        if install_method == INSTALL_BREW:
            hint = "Run: brew reinstall local-whisper"
        elif not fix:
            hint = "Run: wh doctor --fix"
        else:
            hint = ""
        _doctor_fail(f"Missing packages: {', '.join(missing_pkgs)}", hint)
        if fix and install_method == INSTALL_SOURCE:
            project_root = Path(__file__).resolve().parents[3]
            install_path = str(project_root)
            _doctor_fixing(f"pip install -e {install_path}")
            result = subprocess.run(
                [python, "-m", "pip", "install", "-e", install_path],
                capture_output=True,
            )
            if result.returncode == 0:
                _doctor_pass("Packages installed")
            else:
                _doctor_fail("pip install failed")
                core_ok = False
        elif install_method != INSTALL_BREW:
            core_ok = False

    # 4. Active Qwen ASR model path only. Lite build always uses qwen3_asr_zh.
    try:
        from whisper_voice.config import load_config
        active_model_path = Path(load_config().qwen3_asr_zh.model_path).expanduser()
    except Exception:
        active_model_path = MODEL_DIR / "qwen3-asr-1.7b-4bit"

    if active_model_path.is_dir():
        _doctor_pass("Qwen3-ASR model path")
    else:
        hint = "Place your local Qwen model at the configured path" if not fix else ""
        _doctor_fail(f"Qwen3-ASR model not found: {active_model_path}", hint)
        core_ok = False

    # 6. Config file
    config_path = _get_config_path()
    if config_path.exists():
        _doctor_pass("Config file")
    else:
        hint = "Run: wh doctor --fix" if not fix else ""
        _doctor_fail("Config file not found", hint)
        if fix:
            _doctor_fixing("Creating default config...")
            try:
                from whisper_voice.config import CONFIG_DIR, DEFAULT_CONFIG
                CONFIG_DIR.mkdir(parents=True, exist_ok=True)
                config_path.write_text(DEFAULT_CONFIG, encoding="utf-8")
                _doctor_pass("Config file created")
            except Exception as e:
                _doctor_fail(f"Failed: {e}")
                core_ok = False
        else:
            core_ok = False

    # 10. Swift UI binary
    from .build import _homebrew_ui_binary
    from .constants import LAUNCHAGENT_PLIST
    from .build import _local_whisper_ui_binary
    ui_binary = _local_whisper_ui_binary()
    ui_found = ui_binary.exists() or (install_method == INSTALL_BREW and _homebrew_ui_binary().exists())
    if ui_found:
        _doctor_pass("LocalWhisperUI")
    else:
        _doctor_warn("LocalWhisperUI not found", "Service will run headless without it")
        if fix:
            _doctor_fixing("Building Swift UI...")
            from .build import cmd_build
            cmd_build()
            if ui_binary.exists() or _homebrew_ui_binary().exists():
                _doctor_pass("LocalWhisperUI built")
            else:
                _doctor_warn("Swift UI build failed (service works without it)")

    # 11. LaunchAgent / Homebrew service
    if install_method == INSTALL_BREW:
        brew_plist = Path.home() / "Library" / "LaunchAgents" / "homebrew.mxcl.local-whisper.plist"
        if brew_plist.exists():
            _doctor_pass("Homebrew service plist installed")
        else:
            _doctor_warn("Homebrew service not installed", "Run: brew services start local-whisper")
    elif LAUNCHAGENT_PLIST.exists():
        result = subprocess.run(
            ["launchctl", "list", "com.local-whisper"],
            capture_output=True,
        )
        if result.returncode == 0:
            _doctor_pass("LaunchAgent installed and loaded")
        else:
            hint = f"Run: launchctl load {LAUNCHAGENT_PLIST}" if not fix else ""
            _doctor_warn("LaunchAgent plist exists but not loaded", hint)
            if fix:
                _doctor_fixing("launchctl load")
                load_result = subprocess.run(
                    ["launchctl", "load", str(LAUNCHAGENT_PLIST)],
                    capture_output=True,
                    text=True,
                )
                if load_result.returncode == 0:
                    _doctor_pass("LaunchAgent loaded")
                else:
                    stderr = (load_result.stderr or "").strip()
                    _doctor_fail(
                        "launchctl load failed",
                        stderr or "Check the plist and permissions manually",
                    )
                    core_ok = False
    else:
        _doctor_fail("LaunchAgent not installed", "Run ./setup.sh to install")
        core_ok = False

    # 12. Accessibility permission
    try:
        from whisper_voice.utils import check_accessibility_trusted
        if check_accessibility_trusted():
            _doctor_pass("Accessibility permission")
        else:
            _doctor_fail("Accessibility permission not granted",
                         "System Settings → Privacy & Security → Accessibility")
            core_ok = False
    except Exception:
        _doctor_warn("Could not check Accessibility permission")

    # 13. Microphone permission
    try:
        from whisper_voice.utils import check_microphone_permission
        mic_ok, _ = check_microphone_permission()
        if mic_ok:
            _doctor_pass("Microphone permission")
        else:
            _doctor_fail("Microphone permission not granted",
                         "System Settings → Privacy & Security → Microphone")
            core_ok = False
    except Exception:
        _doctor_warn("Could not check Microphone permission")

    # 14. Service status
    running, pid = _is_running()
    if running:
        pid_str = str(pid) if pid else "unknown"
        _doctor_pass(f"Service running (pid {pid_str})")
    else:
        hint = "Run: wh start" if not fix else ""
        _doctor_fail("Service not running", hint)
        if fix:
            _doctor_fixing("Starting service...")
            from .lifecycle import cmd_start
            cmd_start()
            time.sleep(2)
            running, pid = _is_running()
            if running:
                _doctor_pass(f"Service started (pid {pid})")
            else:
                _doctor_fail("Service failed to start")
                core_ok = False
        else:
            core_ok = False

    # --- Optional ---
    print()
    print(f"  {C_BOLD}Optional{C_RESET}")
    print()

    _doctor_info("Lite build optional checks are intentionally minimal")

    # Summary
    print()
    if core_ok:
        print(f"  {C_GREEN}{C_BOLD}All core checks passed.{C_RESET}")
    else:
        print(f"  {C_RED}{C_BOLD}Some core checks failed.{C_RESET}")
        if not fix:
            print(f"  {C_DIM}Run: wh doctor --fix{C_RESET}")
    print()

    sys.exit(0 if core_ok else 1)


def cmd_update():
    """Pull latest code, update dependencies, check model, rebuild Swift, and restart."""
    install_method = get_install_method()

    if install_method == INSTALL_BREW:
        print(f"\n  {C_BOLD}Updating via Homebrew...{C_RESET}")
        result = subprocess.run(["brew", "upgrade", "local-whisper"])
        if result.returncode != 0:
            print(f"{C_YELLOW}  brew upgrade returned non-zero (may already be up to date){C_RESET}")
        else:
            print(f"  {C_GREEN}Done{C_RESET}")

        # Still check models (brew upgrade doesn't download them)
        _update_models()

        print(f"\n  {C_BOLD}Restarting service...{C_RESET}")
        subprocess.run(["brew", "services", "restart", "local-whisper"])
        print(f"\n  {C_GREEN}{C_BOLD}Update complete.{C_RESET}")
        return

    project_root = Path(__file__).resolve().parents[3]
    python = _get_venv_python()

    # Step 1: git pull. Capture the pre-pull HEAD so a later step failure can
    # surface a "roll back to <sha>" hint rather than leaving the user guessing.
    print(f"\n  {C_BOLD}1/5  Pulling latest code...{C_RESET}")
    git = shutil.which("git")
    pre_pull_sha = None
    pulled = False
    if git:
        try:
            pre_pull_sha = subprocess.check_output(
                [git, "-C", str(project_root), "rev-parse", "HEAD"],
                text=True,
            ).strip()
        except Exception:
            pre_pull_sha = None
        result = subprocess.run(
            [git, "-C", str(project_root), "pull"],
        )
        if result.returncode != 0:
            print(f"{C_RED}  git pull failed. Aborting update so the service stays on known-good code.{C_RESET}", file=sys.stderr)
            print(f"  {C_DIM}Resolve the issue (conflicts, auth, or network) and rerun: wh update{C_RESET}", file=sys.stderr)
            sys.exit(1)
        pulled = True
        print(f"  {C_GREEN}Done{C_RESET}")
    else:
        print(f"  {C_YELLOW}git not found, skipping source refresh{C_RESET}")

    # Step 2: pip install -e . --upgrade
    print(f"\n  {C_BOLD}2/5  Updating Python dependencies...{C_RESET}")
    result = subprocess.run(
        [python, "-m", "pip", "install", "-e", str(project_root), "--upgrade", "--upgrade-strategy", "eager"],
    )
    if result.returncode != 0:
        print(f"{C_RED}  pip install failed{C_RESET}", file=sys.stderr)
        if pulled and pre_pull_sha and git:
            print(
                f"{C_DIM}  Local code was updated but dependencies failed. To roll back:{C_RESET}",
                file=sys.stderr,
            )
            print(
                f"{C_DIM}    git -C {project_root} reset --hard {pre_pull_sha}{C_RESET}",
                file=sys.stderr,
            )
        sys.exit(1)
    print(f"  {C_GREEN}Done{C_RESET}")

    # Step 3: check for model updates
    print(f"\n  {C_BOLD}3/5  Checking models...{C_RESET}")
    _update_models()

    # Step 4: rebuild LocalWhisperUI if sources newer than binary
    print(f"\n  {C_BOLD}4/5  Rebuilding LocalWhisperUI if needed...{C_RESET}")
    from .build import _build_local_whisper_ui, _local_whisper_ui_sources_newer_than_binary
    swift = shutil.which("swift")
    needs_ui_rebuild = _local_whisper_ui_sources_newer_than_binary()

    if not swift and needs_ui_rebuild:
        print(f"  {C_YELLOW}swift not found - skipping LocalWhisperUI rebuild{C_RESET}")
    else:
        if needs_ui_rebuild and swift:
            if not _build_local_whisper_ui(swift):
                print(f"  {C_RED}LocalWhisperUI build failed{C_RESET}", file=sys.stderr)
        elif not needs_ui_rebuild:
            print(f"  {C_DIM}LocalWhisperUI up to date{C_RESET}")

    # Step 5: restart the service
    print(f"\n  {C_BOLD}5/5  Restarting service...{C_RESET}")
    from .build import cmd_restart
    cmd_restart()
    print(f"\n  {C_GREEN}{C_BOLD}Update complete.{C_RESET}")


def _update_models():
    """Check and download updates for the active engine's model."""
    python = _get_venv_python()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    model_env = os.environ.copy()
    model_env["HF_HUB_OFFLINE"] = "0"
    model_env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    model_env["HF_HUB_CACHE"] = str(MODEL_DIR)

    print(f"{C_DIM}  Lite build uses the configured local Qwen3-ASR model path; no auto-download step is run.{C_RESET}")

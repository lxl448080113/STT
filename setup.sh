#!/bin/bash
#
# Local Whisper Setup Script
# Installs all dependencies for local voice transcription
#

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m' # No Color

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

log_step() { echo -e "\n${CYAN}▶${NC} $1"; }
log_ok()   { echo -e "  ${GREEN}✓${NC} $1"; }
log_warn() { echo -e "  ${YELLOW}⚠${NC} $1"; }
log_info() { echo -e "  ${DIM}›${NC} $1"; }

fail() {
    echo ""
    echo -e "  ${RED}✗${NC} $1"
    echo -e "\n${RED}Setup failed.${NC} Fix the issue above and run this script again.\n"
    exit 1
}

resolve_service_command() {
    BUNDLED_APP_EXEC="$HOME/Applications/Local Whisper.app/Contents/MacOS/Local Whisper"
    if [[ -x "$BUNDLED_APP_EXEC" ]]; then
        SERVICE_COMMAND_1="$BUNDLED_APP_EXEC"
        SERVICE_COMMAND_2=""
    else
        SERVICE_COMMAND_1="$VENV_DIR/bin/wh"
        SERVICE_COMMAND_2="_run"
    fi
}

write_plist() {
    resolve_service_command

    local program_args="        <string>$SERVICE_COMMAND_1</string>"
    if [[ -n "${SERVICE_COMMAND_2:-}" ]]; then
        program_args="$program_args
        <string>$SERVICE_COMMAND_2</string>"
    fi

    # KeepAlive={SuccessfulExit=false} restarts on crash but honors `wh stop`.
    cat > "$PLIST_PATH" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.local-whisper</string>
    <key>ProgramArguments</key>
    <array>
$program_args
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        <key>HF_HUB_CACHE</key>
        <string>$HOME/.whisper/models</string>
        <key>HF_HUB_DISABLE_TELEMETRY</key>
        <string>1</string>
    </dict>
    <key>RunAtLoad</key>
    <${1}/>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>
    <key>ThrottleInterval</key>
    <integer>10</integer>
    <key>ExitTimeOut</key>
    <integer>30</integer>
    <key>ProcessType</key>
    <string>Interactive</string>
    <key>StandardOutPath</key>
    <string>$LOG_PATH</string>
    <key>StandardErrorPath</key>
    <string>$HOME/.whisper/service.err.log</string>
</dict>
</plist>
PLIST_EOF
}

install_launcher_app_fallback() {
    local launcher_dest="$HOME/Applications/Local Whisper.app"
    local launcher_macos="$launcher_dest/Contents/MacOS"
    local launcher_res="$launcher_dest/Contents/Resources"
    local launcher_exec="$launcher_macos/LocalWhisperLauncher"

    mkdir -p "$HOME/Applications" "$HOME/.whisper/bin" "$launcher_macos" "$launcher_res"
    ln -sf "$WH_BIN" "$HOME/.whisper/bin/wh"

    cat > "$launcher_exec" <<'LAUNCHER_EOF'
#!/bin/zsh
set -u

LABEL="com.local-whisper"
PLIST="$HOME/Library/LaunchAgents/com.local-whisper.plist"
WH_BIN="$HOME/.whisper/bin/wh"
IPC_SOCK="$HOME/.whisper/ipc.sock"

service_running() {
    ps -ax -o command= | grep -F "$HOME/Applications/Local Whisper.app/Contents/MacOS/Local Whisper" >/dev/null 2>&1 || \
    pgrep -f "wh _run" >/dev/null 2>&1
}

ui_running() {
    pgrep -x "LocalWhisperUI" >/dev/null 2>&1
}

if ! service_running; then
    rm -f "$HOME/.whisper/service.lock" "$HOME/.whisper/ipc.sock" "$HOME/.whisper/cmd.sock" 2>/dev/null || true
fi

if ! service_running; then
    if [[ -f "$PLIST" ]]; then
        UID_NUM=$(id -u)
        launchctl bootstrap "gui/$UID_NUM" "$PLIST" >/dev/null 2>&1 || \
            launchctl load "$PLIST" >/dev/null 2>&1 || true
        launchctl kickstart "gui/$UID_NUM/$LABEL" >/dev/null 2>&1 || \
            launchctl start "$LABEL" >/dev/null 2>&1 || true
    fi
fi

for _ in {1..20}; do
    if service_running && [[ -S "$IPC_SOCK" ]]; then
        break
    fi
    sleep 0.25
done

if ! service_running && [[ -x "$WH_BIN" ]]; then
    "$WH_BIN" start >/dev/null 2>&1 || true
fi

for _ in {1..20}; do
    if service_running && [[ -S "$IPC_SOCK" ]]; then
        break
    fi
    sleep 0.25
done

exit 0
LAUNCHER_EOF
    chmod 755 "$launcher_exec"

    cat > "$launcher_dest/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>LocalWhisperLauncher</string>
    <key>CFBundleIdentifier</key>
    <string>com.local-whisper.launcher</string>
    <key>CFBundleName</key>
    <string>Local Whisper</string>
    <key>CFBundleDisplayName</key>
    <string>Local Whisper</string>
    <key>CFBundleVersion</key>
    <string>1.6.1</string>
    <key>CFBundleShortVersionString</key>
    <string>1.6.1</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSUIElement</key>
    <true/>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
</dict>
</plist>
PLIST

    cp "$SCRIPT_DIR/src/whisper_voice/assets/LocalWhisper.icns" "$launcher_res/AppIcon.icns"
    log_ok "Launcher app installed at ~/Applications/Local Whisper.app"
}

install_clickable_app() {
    local launcher_dest="$HOME/Applications/Local Whisper.app"
    mkdir -p "$HOME/Applications" "$HOME/.whisper/bin"
    ln -sf "$WH_BIN" "$HOME/.whisper/bin/wh"

    if "$SCRIPT_DIR/scripts/build_app.sh" >/dev/null 2>&1; then
        rm -rf "$launcher_dest"
        cp -R "$SCRIPT_DIR/dist/Local Whisper.app" "$launcher_dest"
        log_ok "Clickable app installed at ~/Applications/Local Whisper.app"
    else
        log_warn "Native app build failed; falling back to launcher shell app"
        install_launcher_app_fallback
    fi
}

check_ax() {
    "$VENV_DIR/bin/python3" -c "
from whisper_voice.utils import check_accessibility_trusted
print('yes' if check_accessibility_trusted() else 'no')
" 2>/dev/null
}

check_mic() {
    "$VENV_DIR/bin/python3" -c "
from whisper_voice.utils import check_microphone_permission
ok, _ = check_microphone_permission()
print('yes' if ok else 'no')
" 2>/dev/null
}

# ============================================================================
# Header
# ============================================================================

echo ""
echo -e "${BOLD}╭────────────────────────────────────────╮${NC}"
echo -e "${BOLD}│${NC}  ${CYAN}Local Whisper${NC} · Setup                 ${BOLD}│${NC}"
echo -e "${BOLD}│${NC}  ${DIM}Transcription · Grammar${NC}               ${BOLD}│${NC}"
echo -e "${BOLD}╰────────────────────────────────────────╯${NC}"

# ============================================================================
# System requirements
# ============================================================================

log_step "Checking system requirements..."

if [[ "$OSTYPE" != "darwin"* ]]; then
    fail "macOS required. Detected: $OSTYPE"
fi

ARCH=$(uname -m)
if [[ "$ARCH" != "arm64" ]]; then
    fail "Apple Silicon required. Detected: $ARCH"
fi

MACOS_VERSION=$(sw_vers -productVersion)
MACOS_MAJOR=$(echo "$MACOS_VERSION" | cut -d'.' -f1)
if [[ "$MACOS_MAJOR" -lt 15 ]]; then
    log_ok "macOS $MACOS_VERSION (Apple Intelligence requires macOS 15+)"
else
    log_ok "macOS $MACOS_VERSION"
fi

# ============================================================================
# Homebrew
# ============================================================================

log_step "Checking Homebrew..."

if ! command -v brew &> /dev/null; then
    log_info "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || \
        fail "Homebrew install failed. Visit https://brew.sh"
    eval "$(/opt/homebrew/bin/brew shellenv)"
fi
log_ok "Homebrew ready"

# ============================================================================
# Python
# ============================================================================

log_step "Checking Python..."

# Find a compatible Python (3.11 or 3.12).
PYTHON_BIN=""
for candidate in python3.12 python3.11 python3; do
    if command -v "$candidate" &> /dev/null; then
        _VER=$("$candidate" --version 2>&1 | cut -d' ' -f2)
        _MAJ=$(echo "$_VER" | cut -d'.' -f1)
        _MIN=$(echo "$_VER" | cut -d'.' -f2)
        if [[ "$_MAJ" -eq 3 && "$_MIN" -ge 11 && "$_MIN" -lt 13 ]]; then
            PYTHON_BIN=$(command -v "$candidate")
            PYTHON_VERSION="$_VER"
            break
        fi
    fi
done

if [[ -z "$PYTHON_BIN" ]]; then
    log_info "No compatible Python found. Installing python@3.12 via Homebrew..."
    brew install python@3.12 || fail "Failed to install Python 3.12"
    PYTHON_BIN="$(brew --prefix python@3.12)/bin/python3.12"
    PYTHON_VERSION=$("$PYTHON_BIN" --version 2>&1 | cut -d' ' -f2)
fi
log_ok "Python $PYTHON_VERSION ($PYTHON_BIN)"

# ============================================================================
# Virtual environment + package install
# ============================================================================

log_step "Installing local-whisper..."

VENV_DIR="$SCRIPT_DIR/.venv"

# Recreate venv if it exists but uses an incompatible Python
if [[ -d "$VENV_DIR" ]]; then
    VENV_PY_VER=$("$VENV_DIR/bin/python3" --version 2>&1 | cut -d' ' -f2 || echo "0.0.0")
    VENV_PY_MIN=$(echo "$VENV_PY_VER" | cut -d'.' -f2)
    if [[ "$VENV_PY_MIN" -lt 11 || "$VENV_PY_MIN" -ge 13 ]]; then
        log_info "Recreating venv (was Python $VENV_PY_VER, need 3.11-3.12)..."
        rm -rf "$VENV_DIR"
    fi
fi

if [[ ! -d "$VENV_DIR" ]]; then
    "$PYTHON_BIN" -m venv "$VENV_DIR" || fail "Failed to create virtual environment"
fi

source "$VENV_DIR/bin/activate" || fail "Failed to activate virtual environment"

pip install --upgrade pip -q || fail "Failed to upgrade pip"
pip install -e "$SCRIPT_DIR" -q || fail "Failed to install package"
log_ok "Package installed"

# ============================================================================
# Configuration
# ============================================================================

log_step "Configuring..."
mkdir -p "$HOME/.whisper"

"$VENV_DIR/bin/python" -c "
import re
from whisper_voice.config import DEFAULT_CONFIG
from pathlib import Path

config_path = Path.home() / '.whisper' / 'config.toml'

if not config_path.exists():
    config_path.write_text(DEFAULT_CONFIG, encoding='utf-8')
    print('created')
else:
    existing = config_path.read_text(encoding='utf-8')
    existing_sections = set(re.findall(r'^\[([^\]]+)\]', existing, re.MULTILINE))
    default_blocks = re.split(r'(?=^\[[^\]]+\])', DEFAULT_CONFIG, flags=re.MULTILINE)
    appended = []
    for block in default_blocks:
        m = re.match(r'^\[([^\]]+)\]', block)
        if m and m.group(1) not in existing_sections:
            appended.append(block.rstrip())
    if appended:
        with config_path.open('a', encoding='utf-8') as f:
            f.write('\n')
            f.write('\n'.join(appended))
            f.write('\n')
        print('updated')
    else:
        print('current')
" 2>/dev/null && log_ok "Config at ~/.whisper/config.toml" || log_warn "Could not write config"

MODEL_DIR="$HOME/.whisper/models"
mkdir -p "$MODEL_DIR"

# ============================================================================
# Models
# ============================================================================

log_step "Preparing model directories..."
log_info "No speech or text models are downloaded automatically in the lite build."
log_info "Place your local Qwen and Gemma MLX model folders under ~/.whisper/models and configure their paths in Settings."

if ! command -v ffmpeg &>/dev/null; then
    brew install ffmpeg -q 2>/dev/null || log_warn "ffmpeg install failed (some audio paths may not work)"
fi

# ============================================================================
# Build Swift UI
# ============================================================================

log_step "Building UI..."

SWIFT_UI_DIR="$SCRIPT_DIR/LocalWhisperUI"
SWIFT_UI_BUNDLE="$SCRIPT_DIR/dist/LocalWhisperUI.app"
SWIFT_CACHE_ROOT="$HOME/.whisper/swift-build-cache"
SWIFT_MODULE_CACHE="$SWIFT_CACHE_ROOT/module-cache"
CLANG_MODULE_CACHE="$SWIFT_CACHE_ROOT/clang-cache"
SWIFT_BUILD_HOME="$SWIFT_CACHE_ROOT/home"

if [[ -d "$SWIFT_UI_DIR" ]]; then
    if ! command -v swift &> /dev/null; then
        log_warn "Swift not found. Service will run headless (rebuild later: wh build)"
    else
        cd "$SWIFT_UI_DIR"
        mkdir -p "$SWIFT_MODULE_CACHE" "$CLANG_MODULE_CACHE" "$SWIFT_BUILD_HOME"

        SWIFT_BUILD_LOG=$(mktemp)
        if HOME="$SWIFT_BUILD_HOME" \
           SWIFT_MODULECACHE_PATH="$SWIFT_MODULE_CACHE" \
           CLANG_MODULE_CACHE_PATH="$CLANG_MODULE_CACHE" \
           swift build -c release >"$SWIFT_BUILD_LOG" 2>&1; then
            # Surface compiler warnings even on success so they don't silently pile up.
            if grep -iq "warning:" "$SWIFT_BUILD_LOG"; then
                log_warn "Swift build produced warnings:"
                grep -i "warning:" "$SWIFT_BUILD_LOG" >&2 || true
            fi
            rm -f "$SWIFT_BUILD_LOG"
            SWIFT_BIN="$SWIFT_UI_DIR/.build/release/LocalWhisperUI"
            if [[ -f "$SWIFT_BIN" ]]; then
                rm -rf "$SWIFT_UI_BUNDLE"
                APP_MACOS="$SWIFT_UI_BUNDLE/Contents/MacOS"
                APP_RES="$SWIFT_UI_BUNDLE/Contents/Resources"
                mkdir -p "$APP_MACOS" "$APP_RES"
                cp "$SWIFT_BIN" "$APP_MACOS/LocalWhisperUI"

                cat > "$SWIFT_UI_BUNDLE/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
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
PLIST

                cp "$SCRIPT_DIR/src/whisper_voice/assets/LocalWhisper.icns" "$SWIFT_UI_BUNDLE/Contents/Resources/AppIcon.icns"
                log_ok "LocalWhisperUI built at $SWIFT_UI_BUNDLE"
            else
                log_warn "Build produced no binary. Service will run headless."
            fi
        else
            log_warn "Swift build failed (requires macOS 26+ SDK). Service will run headless."
            log_info "Build log: $SWIFT_BUILD_LOG"
        fi

        cd "$SCRIPT_DIR"
    fi
else
    log_warn "LocalWhisperUI source not found. Service will run headless."
fi

# ============================================================================
# LaunchAgent
# ============================================================================

log_step "Installing service..."

# Legacy cleanup
osascript -e 'tell application "System Events" to delete (login items whose name is "Local Whisper")' 2>/dev/null || true
if [[ -f "$HOME/Library/LaunchAgents/info.gabrimatic.local-whisper.plist" ]]; then
    launchctl unload "$HOME/Library/LaunchAgents/info.gabrimatic.local-whisper.plist" 2>/dev/null || true
    rm -f "$HOME/Library/LaunchAgents/info.gabrimatic.local-whisper.plist"
fi

# Stop any running instance
if [[ -f "$HOME/Library/LaunchAgents/com.local-whisper.plist" ]]; then
    launchctl unload "$HOME/Library/LaunchAgents/com.local-whisper.plist" 2>/dev/null || true
fi
pkill -f "wh _run" 2>/dev/null || true
pkill -f "whisper_voice" 2>/dev/null || true
pkill -x "Local Whisper" 2>/dev/null || true
pkill -x "LocalWhisperUI" 2>/dev/null || true
sleep 1

# Clean stale runtime files
rm -f "$HOME/.whisper/service.lock" "$HOME/.whisper/ipc.sock" "$HOME/.whisper/cmd.sock"

WH_BIN="$VENV_DIR/bin/wh"
if [[ ! -f "$WH_BIN" ]]; then
    fail "wh binary not found at $WH_BIN"
fi

PLIST_PATH="$HOME/Library/LaunchAgents/com.local-whisper.plist"
LOG_PATH="$HOME/.whisper/service.log"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.whisper"

log_ok "Service prepared"

# ============================================================================
# Launcher App
# ============================================================================

log_step "Installing clickable app..."
install_clickable_app

# ============================================================================
# Permissions
# ============================================================================
# Both permissions are requested from the venv Python binary (the same one the
# LaunchAgent runs). macOS TCC grants apply per-binary path, so granting here
# means the service inherits the same access.
#
# The permission dialogs will show "Python" as the app name. That's expected.

log_step "Checking permissions..."
log_info "macOS will show \"Python\" in permission dialogs. That is the correct app."

# Request Accessibility (opens System Settings if not granted)
AX_OK=$("$VENV_DIR/bin/python3" -c "
from whisper_voice.utils import check_accessibility_trusted, request_accessibility_permission
if check_accessibility_trusted():
    print('yes')
else:
    request_accessibility_permission()
    print('no')
" 2>/dev/null) || AX_OK="no"

if [ "$AX_OK" = "yes" ]; then
    log_ok "Accessibility"
fi

# Request Microphone (shows system dialog if not determined, may block up to 30s)
log_info "If a microphone dialog appears, click Allow."
MIC_OK=$(check_mic) || MIC_OK="no"

if [ "$MIC_OK" = "yes" ]; then
    log_ok "Microphone"
fi

# If either is missing, enter verification loop
if [ "$AX_OK" != "yes" ] || [ "$MIC_OK" != "yes" ]; then
    echo ""
    [ "$AX_OK" != "yes" ] && log_warn "Accessibility: not yet granted"
    [ "$MIC_OK" != "yes" ] && log_warn "Microphone: not yet granted"
    echo ""
    log_info "Grant the permissions above in System Settings, then press Enter."
    log_info "Look for \"Python\" in the permission lists."
    [ "$AX_OK" != "yes" ] && log_info "  → Privacy & Security → Accessibility"
    [ "$MIC_OK" != "yes" ] && log_info "  → Privacy & Security → Microphone"

    ATTEMPT=0
    while [ $ATTEMPT -lt 3 ]; do
        echo ""
        read -r -p "  Press Enter to verify... "

        AX_OK=$(check_ax) || AX_OK="no"
        MIC_OK=$(check_mic) || MIC_OK="no"

        if [ "$AX_OK" = "yes" ] && [ "$MIC_OK" = "yes" ]; then
            break
        fi

        ATTEMPT=$((ATTEMPT + 1))

        [ "$AX_OK" != "yes" ] && log_warn "Accessibility: still not granted"
        [ "$MIC_OK" != "yes" ] && log_warn "Microphone: still not granted"

        if [ $ATTEMPT -ge 3 ]; then
            echo ""
            log_warn "Continuing without full permissions. The service may not work."
            log_info "Grant permissions later, then run: wh restart"
        fi
    done
fi

PERMISSIONS_OK=false
if [ "$AX_OK" = "yes" ] && [ "$MIC_OK" = "yes" ]; then
    PERMISSIONS_OK=true
    log_ok "All permissions granted"
fi

# ============================================================================
# Start the service
# ============================================================================

log_step "Starting service..."

# Rewrite plist with RunAtLoad=true for login auto-start
write_plist "true"
launchctl load "$PLIST_PATH" 2>/dev/null || true
launchctl start com.local-whisper 2>/dev/null || true
sleep 2

if pgrep -f "wh _run" > /dev/null 2>&1; then
    _SVC_PID=$(pgrep -f "wh _run" | head -1)
    log_ok "Service running (pid $_SVC_PID)"
else
    log_warn "Service not yet running. Check: wh log"
fi

# Shell alias
WH_ALIAS="alias wh='$VENV_DIR/bin/wh'"
touch "$HOME/.zshrc"

for RC in "$HOME/.zshrc" "$HOME/.bashrc"; do
    if [[ -f "$RC" ]] && ! grep -q "alias wh=" "$RC" 2>/dev/null; then
        echo "" >> "$RC"
        echo "# Local Whisper CLI" >> "$RC"
        echo "$WH_ALIAS" >> "$RC"
    fi
done

if command -v fish &>/dev/null && [[ -d "$HOME/.config/fish" ]]; then
    FISH_CONFIG="$HOME/.config/fish/config.fish"
    if ! grep -q "alias wh=" "$FISH_CONFIG" 2>/dev/null; then
        log_info "Fish: add manually: alias wh='$VENV_DIR/bin/wh'"
    fi
fi

# ============================================================================
# Done
# ============================================================================

echo ""
if [ "$PERMISSIONS_OK" = "true" ]; then
    echo -e "${GREEN}${BOLD}  ✓ Setup complete!${NC}"
else
    echo -e "${YELLOW}${BOLD}  ⚠ Setup complete (permissions pending)${NC}"
    echo -e "  ${DIM}Grant missing permissions in System Settings, then: ${NC}${BOLD}wh restart${NC}"
fi
echo ""
echo -e "  ${BOLD}Usage:${NC} Double-tap ${YELLOW}Right Option (⌥)${NC} → speak → tap to stop"
echo -e "  ${BOLD}CLI:${NC}   ${DIM}wh${NC} (manage service)  ${DIM}wh transcribe FILE${NC} (file transcription)"
echo ""
echo -e "  ${DIM}Starts automatically at login. Run 'wh' in a new terminal.${NC}"
echo ""

#!/bin/bash
#
# Install the built Local Whisper.app into ~/Applications and wire LaunchAgent
# to the bundled executable.
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_BUNDLE="$SCRIPT_DIR/dist/Local Whisper.app"
TARGET_APP="$HOME/Applications/Local Whisper.app"
PLIST="$HOME/Library/LaunchAgents/com.local-whisper.plist"
SERVICE_EXEC="$TARGET_APP/Contents/MacOS/Local Whisper"

if [[ ! -d "$APP_BUNDLE" ]]; then
    echo "Error: $APP_BUNDLE not found. Run ./scripts/build_app.sh first." >&2
    exit 1
fi

mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents" "$HOME/.whisper"

launchctl unload "$PLIST" >/dev/null 2>&1 || true
pkill -x "Local Whisper" >/dev/null 2>&1 || true
pkill -f "wh _run" >/dev/null 2>&1 || true
pkill -x "LocalWhisperUI" >/dev/null 2>&1 || true
rm -f "$HOME/.whisper/service.lock" "$HOME/.whisper/ipc.sock" "$HOME/.whisper/cmd.sock"

rm -rf "$TARGET_APP"
cp -R "$APP_BUNDLE" "$TARGET_APP"
echo "Installed: $TARGET_APP"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.local-whisper</string>
    <key>ProgramArguments</key>
    <array>
        <string>$SERVICE_EXEC</string>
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
    <true/>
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
    <string>$HOME/.whisper/service.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/.whisper/service.err.log</string>
</dict>
</plist>
PLIST

launchctl load "$PLIST" >/dev/null 2>&1 || launchctl bootstrap "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
launchctl kickstart -k "gui/$(id -u)/com.local-whisper" >/dev/null 2>&1 || launchctl start com.local-whisper >/dev/null 2>&1 || true

open "$TARGET_APP"
echo "Local Whisper launched"

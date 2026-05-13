#!/bin/bash
#
# Build a native Local Whisper.app launcher that embeds Python in-process.
# This keeps macOS permissions attached to the app bundle while still reusing
# the existing repo source tree and virtual environment on this machine.
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV_DIR="${VENV_DIR:-$SCRIPT_DIR/.venv}"
BUILD_ROOT="$(mktemp -d /tmp/local-whisper-native-app.XXXXXX)"
DIST_DIR="$SCRIPT_DIR/dist"
APP_BUNDLE="$DIST_DIR/Local Whisper.app"
MACOS_DIR="$APP_BUNDLE/Contents/MacOS"
RESOURCES_DIR="$APP_BUNDLE/Contents/Resources"
LAUNCHER_BIN="$MACOS_DIR/Local Whisper"
ICON_PATH="$SCRIPT_DIR/src/whisper_voice/assets/LocalWhisper.icns"
INFO_PLIST="$APP_BUNDLE/Contents/Info.plist"

cleanup() {
    rm -rf "$BUILD_ROOT"
}
trap cleanup EXIT

cd "$SCRIPT_DIR"

BASE_PREFIX="$("$VENV_DIR/bin/python" -c 'import sys; print(sys.base_prefix)')"
INCLUDE_DIR="$("$VENV_DIR/bin/python" -c 'import sysconfig; print(sysconfig.get_path("include"))')"
LIB_DIR="$("$VENV_DIR/bin/python" -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')"
LIB_NAME="$("$VENV_DIR/bin/python" -c 'import sysconfig; print(sysconfig.get_config_var("LDLIBRARY"))')"
SITE_PACKAGES="$("$VENV_DIR/bin/python" -c 'import site; print(next(p for p in site.getsitepackages() if "site-packages" in p))')"

mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"
rm -rf "$DIST_DIR"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

cat > "$BUILD_ROOT/launcher_config.h" <<EOF
#define APP_PYTHONHOME "$BASE_PREFIX"
#define APP_PYTHONPATH "$SCRIPT_DIR/src:$SITE_PACKAGES"
#define APP_SERVICE_ROOT "$SCRIPT_DIR"
EOF

clang \
  -O2 \
  -Wall \
  -Wextra \
  -I"$INCLUDE_DIR" \
  -include "$BUILD_ROOT/launcher_config.h" \
  "$SCRIPT_DIR/scripts/macos_service_launcher.c" \
  -L"$LIB_DIR" \
  -lpython3.11 \
  -Wl,-rpath,"$LIB_DIR" \
  -o "$LAUNCHER_BIN"

cp "$ICON_PATH" "$RESOURCES_DIR/AppIcon.icns"

cat > "$INFO_PLIST" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>Local Whisper</string>
    <key>CFBundleIdentifier</key>
    <string>com.local-whisper</string>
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
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>LSUIElement</key>
    <true/>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSMicrophoneUsageDescription</key>
    <string>Local Whisper needs microphone access for voice transcription.</string>
    <key>NSAppleEventsUsageDescription</key>
    <string>Local Whisper needs accessibility access for hotkeys and auto-paste.</string>
</dict>
</plist>
PLIST

codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true

echo "Built: $APP_BUNDLE"

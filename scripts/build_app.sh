#!/bin/bash
# Installs Beluga.
#
#   scripts/build_app.sh && open ~/Applications/Beluga.app
#
# Beluga.app in ~/Applications holds only a small native launcher, Info.plist and
# run.sh. It is rebuilt only when those change, so macOS keeps recognizing it and
# the permissions you allowed stay allowed. Beluga's code (app/, scripts/, skills/)
# is copied to ~/Library/Application Support/Beluga/code on every run.
# It runs on Beluga's own Python 3.11 (venv in the same folder, with PyObjC),
# signed locally so macOS accepts its Accessibility requests.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/Library/Application Support/Beluga"
CODE="$STATE/code"
PY="$STATE/venv/bin/python"
DEST="${BELUGA_APP_DIR:-$HOME/Applications}/Beluga.app"

# Apple's compiler: Xcode if it's here, else the Command Line Tools.
X=/Applications/Xcode.app/Contents/Developer
if [ -d "$X" ]; then
  CC="$X/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang"
  SDK="$X/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
  GIT="$X/usr/bin/git"
elif xcode-select -p >/dev/null 2>&1; then
  CC="$(xcrun --sdk macosx --find clang)"
  SDK="$(xcrun --sdk macosx --show-sdk-path)"
  GIT="$(xcrun --find git)"
else
  echo "Beluga needs Apple's Command Line Tools. Run this, click Install, and wait until it's done:  xcode-select --install" >&2
  exit 1
fi
mkdir -p "$STATE"
"$SRC/scripts/setup_python.sh"

# 1. Code: replaced on every build, outside the app bundle.
pkill -f "Beluga/code/scripts/beluga_" 2>/dev/null || true
pkill -f "Beluga.app/Contents/Resources/beluga/scripts/beluga_" 2>/dev/null || true
rm -rf "$CODE.new"
mkdir -p "$CODE.new/scripts"
cp -R "$SRC/app" "$CODE.new/app"
cp -R "$SRC/skills" "$CODE.new/skills"
cp -R "$SRC/workflows" "$CODE.new/workflows"     # shared by other people; yours stay in $STATE/skills
cp "$SRC/memory/README.md" "$STATE/README.md"      # says what is in this folder, and that it never leaves the Mac
cp "$SRC"/scripts/*.py "$CODE.new/scripts/"
cp -R "$SRC/scripts/hum2midi" "$CODE.new/scripts/hum2midi"
# Beluga's ears for calls: compiled once, and again only when its source changes.
EARS="$STATE/ears-build/hear_apps"
if [ ! -x "$EARS" ] || [ "$SRC/scripts/hear_apps.m" -nt "$EARS" ]; then
  mkdir -p "$STATE/ears-build"
  "$CC" \
    -isysroot "$SDK" -mmacosx-version-min=13.0 -fobjc-arc -O2 \
    -framework Foundation -framework ScreenCaptureKit -framework CoreMedia -framework CoreGraphics \
    "$SRC/scripts/hear_apps.m" -o "$EARS"
  codesign --force --sign - --identifier dev.beluga.ears "$EARS" 2>/dev/null
fi
mkdir -p "$CODE.new/bin"
cp "$EARS" "$CODE.new/bin/hear_apps"
"$GIT" -C "$SRC" rev-parse --short HEAD > "$CODE.new/VERSION" 2>/dev/null || echo "local" > "$CODE.new/VERSION"
echo "$SRC" > "$CODE.new/SOURCE"
rm -rf "$CODE"
mv "$CODE.new" "$CODE"

# 2. The app bundle: generated into a temp folder, installed only if it differs.
TMP="$(mktemp -d)"
APP="$TMP/Beluga.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$SRC/scripts/bundle/Info.plist" "$APP/Contents/Info.plist"
cp "$SRC/scripts/bundle/run.sh" "$APP/Contents/Resources/run.sh"
chmod +x "$APP/Contents/Resources/run.sh"

"$CC" -isysroot "$SDK" -O2 -mmacosx-version-min=13.0 -o "$APP/Contents/MacOS/Beluga" "$SRC/scripts/launcher.c"

fingerprint() { cat "$1/Contents/Info.plist" "$1/Contents/Resources/run.sh" "$1/Contents/MacOS/Beluga" | shasum | cut -d' ' -f1; }
NEW="$(fingerprint "$APP")"
OLD=""
if [ -f "$DEST/Contents/Resources/fingerprint" ]; then OLD="$(cat "$DEST/Contents/Resources/fingerprint")"; fi
if [ "$NEW" = "$OLD" ]; then
  echo "Beluga.app unchanged: your permissions stay as they are"
else
  echo "$NEW" > "$APP/Contents/Resources/fingerprint"
  codesign --force --sign - "$APP"
  pkill -f "Beluga.app/Contents/MacOS/Beluga" 2>/dev/null || true
  rm -rf "$DEST"
  mkdir -p "$(dirname "$DEST")"
  mv "$APP" "$DEST"
  echo "Beluga.app rebuilt: macOS will ask for permissions once more"
fi
rm -rf "$TMP"
echo "Code: $CODE"

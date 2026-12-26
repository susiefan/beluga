#!/bin/bash
# Makes the download: dist/Beluga-<version>.dmg, for Apple silicon and Intel, macOS 13 and later.   scripts/make_dmg.sh [version]
#
# The app in it holds Beluga's code and a small native program (launcher.m) that shows the setup the first time. Python, the packages and the speech models
# aren't in it: the setup downloads them, so the disk image stays small and each kind of Mac gets only its own. Nothing of yours is in it either: the code
# comes from the files Git knows, never from ~/Library/Application Support/Beluga.
#
# To open without a warning on other people's Macs, it has to be signed and checked by Apple. That needs a paid Apple Developer account:
#   BELUGA_SIGN="Developer ID Application: …"   the certificate in your keychain
#   BELUGA_NOTARY="<profile>"                   made once with: xcrun notarytool store-credentials <profile>
# Without them it is signed for this Mac only, and the image has a note that says how to open it.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-0.2.0}"
OUT="$SRC/dist"
X=/Applications/Xcode.app/Contents/Developer
if [ -d "$X" ]; then
  CC="$X/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang"; SDK="$X/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"; GIT="$X/usr/bin/git"
elif xcode-select -p >/dev/null 2>&1; then
  CC="$(xcrun --sdk macosx --find clang)"; SDK="$(xcrun --sdk macosx --show-sdk-path)"; GIT="$(xcrun --find git)"
else
  echo "This needs Apple's Command Line Tools:  xcode-select --install" >&2; exit 1
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
APP="$TMP/image/Beluga.app"; IN="$APP/Contents"; CODE="$IN/Resources/code"
mkdir -p "$IN/MacOS" "$CODE/bin"

# 1. Beluga's code, as Git has it plus what you've changed in those files
(cd "$SRC" && "$GIT" ls-files -z app scripts skills workflows | while IFS= read -r -d '' f; do mkdir -p "$CODE/$(dirname "$f")"; cp "$f" "$CODE/$f"; done)
rm -rf "$CODE/scripts/bundle"
cp "$SRC/memory/README.md" "$CODE/MEMORY.md"
python3 - "$SRC" "$IN/Resources/setup.html" <<'PY'
import os, re, sys
sys.path.insert(0, os.path.join(sys.argv[1], "scripts"))
import whale_svg
page = open(os.path.join(sys.argv[1], "app", "setup.html"), encoding="utf-8").read()
assert page.count("<!--WHALE-->") == 1
whale = re.sub(r"\n<title>.*?</title>", "", whale_svg.svg())
open(sys.argv[2], "w", encoding="utf-8").write(page.replace("<!--WHALE-->", whale))
PY

# 2. The two native programs, each for both kinds of Mac
BOTH=(-isysroot "$SDK" -arch arm64 -arch x86_64 -mmacosx-version-min=13.0 -fobjc-arc -O2)
"$CC" "${BOTH[@]}" -framework Cocoa -framework WebKit "$SRC/scripts/launcher.m" -o "$IN/MacOS/Beluga" &
ONE=$!
"$CC" "${BOTH[@]}" -framework Foundation -framework ScreenCaptureKit -framework CoreMedia -framework CoreGraphics "$SRC/scripts/hear_apps.m" -o "$CODE/bin/hear_apps" &
TWO=$!
wait $ONE
wait $TWO

# 3. The bundle
cp "$SRC/scripts/bundle/Info.plist" "$IN/Info.plist"
cp "$SRC/scripts/bundle/run.sh" "$IN/Resources/run.sh"
cp "$SRC/scripts/bundle/Beluga.icns" "$IN/Resources/Beluga.icns"
chmod +x "$IN/Resources/run.sh" "$CODE/scripts/"*.sh
plutil -replace CFBundleIconFile -string Beluga "$IN/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$IN/Info.plist"
plutil -replace CFBundleVersion -string "$VERSION" "$IN/Info.plist"
(cd "$IN/Resources" && find . -type f ! -name VERSION -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -c1-16 | sed "s/^/$VERSION /") > "$CODE/VERSION"      # new code, new version

# 4. Signed
if [ -n "${BELUGA_SIGN:-}" ]; then
  codesign --force --timestamp --options runtime --sign "$BELUGA_SIGN" --identifier dev.beluga.ears "$CODE/bin/hear_apps"
  codesign --force --timestamp --options runtime --entitlements "$SRC/scripts/bundle/entitlements.plist" --sign "$BELUGA_SIGN" "$APP"
else
  codesign --force --sign - --identifier dev.beluga.ears "$CODE/bin/hear_apps" 2>/dev/null
  codesign --force --sign - "$APP" 2>/dev/null
  cp "$SRC/scripts/bundle/How to open Beluga.txt" "$TMP/image/"
fi
codesign --verify --deep --strict "$APP"

# 5. The disk image
ln -s /Applications "$TMP/image/Applications"
python3 "$SRC/scripts/dmg_layout.py" "$TMP/image" "Beluga.app=150,150" "Applications=410,150" "How to open Beluga.txt=280,290"
mkdir -p "$OUT"
DMG="$OUT/Beluga-$VERSION.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "Beluga" -srcfolder "$TMP/image" -fs HFS+ -format UDZO -imagekey zlib-level=9 "$DMG"
if [ -n "${BELUGA_SIGN:-}" ]; then
  codesign --force --timestamp --sign "$BELUGA_SIGN" "$DMG"
  if [ -n "${BELUGA_NOTARY:-}" ]; then
    "$X/usr/bin/notarytool" submit "$DMG" --keychain-profile "$BELUGA_NOTARY" --wait
    "$X/usr/bin/stapler" staple "$DMG"
  fi
fi
echo "$DMG ($(du -h "$DMG" | cut -f1 | tr -d ' '))"

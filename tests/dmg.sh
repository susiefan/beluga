#!/bin/bash
# The download, as a new person gets it: what's in the disk image, and its first run, from the language to the code in place. An empty home folder, no window
# on the screen, no network: Python comes from this Mac's own earlier download, the packages and speech models are borrowed from the installed Beluga.
#   scripts/make_dmg.sh && bash tests/dmg.sh [folder for pictures of the screens]
S="$(cd "$(dirname "$0")/.." && pwd)"; REAL="$HOME/Library/Application Support/Beluga"
DMG="$(ls -t "$S"/dist/Beluga-*.dmg | head -1)"; T="$(mktemp -d)"; PICS="${1:-$T/pics}"; mkdir -p "$T/mnt" "$T/bin" "$PICS"
trap 'hdiutil detach -quiet "$T/mnt" 2>/dev/null; rm -rf "$T"' EXIT
OK=0; ALL=0
check() { ALL=$((ALL+1)); if [ "$2" = 0 ]; then OK=$((OK+1)); echo "PASS $1"; else echo "FAIL $1"; [ -n "${3:-}" ] && echo "     $3"; fi; }
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$T/mnt" "$DMG"; check "the image opens" $?
APP="$T/mnt/Beluga.app"; CODE="$APP/Contents/Resources/code"; LIPO=/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/lipo
[ -L "$T/mnt/Applications" ] && [ -f "$T/mnt/How to open Beluga.txt" ]; check "it has Applications to drag onto, and how to open an app Apple hasn't checked" $?
python3 - "$S" "$T/mnt/.DS_Store" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/scripts")
import dmg_layout as d
rows = d.read(open(sys.argv[2], "rb").read())
sys.exit(not {("Beluga.app", "Iloc"), ("Applications", "Iloc"), (".", "icvp"), (".", "bwsp")} <= {(n, k) for n, k, _ in rows})
PY
check "Finder is told where to put the icons" $?
codesign --verify --deep --strict "$APP" 2>/dev/null; check "nothing in the app was changed after signing" $?
[ "$("$LIPO" -archs "$APP/Contents/MacOS/Beluga" | tr ' ' '\n' | sort | xargs)" = "arm64 x86_64" ] && [ "$("$LIPO" -archs "$CODE/bin/hear_apps" | tr ' ' '\n' | sort | xargs)" = "arm64 x86_64" ]; check "both programs run on Apple silicon and Intel" $?
! find "$T/mnt" \( -name '*.sqlite*' -o -name '*.jsonl' -o -name '*.log' -o -name '__pycache__' -o -name 'facts*' \) | grep -q . && ! grep -rqI "$(id -un)" "$T/mnt"; check "nothing personal is in it: no memory, no logs, not even the builder's name" $? "$(grep -rlI "$(id -un)" "$T/mnt" | head -3)"
[ "$(grep -c 'id="tail"' "$APP/Contents/Resources/setup.html")" = 1 ]; check "the setup has the panel's own whale" $?
python3 - "$APP/Contents/Resources/setup.html" <<'PY'
import re, sys
ids = re.findall(r'\bid="([^"]+)"', open(sys.argv[1], encoding="utf-8").read())
sys.exit(len(ids) != len(set(ids)) or not {"whale", "rows", "tail", "body", "eye"} <= set(ids))
PY
check "no part of the whale has the same name as a part of the page" $?

# what happens when a download fails, and then the whole way
H="$T/home"; N="$H/Library/Application Support/Beluga"; mkdir -p "$N/dl"
printf '#!/bin/bash\nexit 6\n' > "$T/bin/curl"; chmod +x "$T/bin/curl"; mkdir -p "$T/fail"
try() { ( HOME="$H" PATH="$T/bin:$PATH" HF_HUB_OFFLINE=1 PIP_NO_INDEX=1 "$@" > "$T/out" 2>&1 ) & P=$!; for _ in $(seq 600); do kill -0 $P 2>/dev/null || break; [ -f "$T/fail/failed.png" ] && break; sleep 0.1; done; }
try env BELUGA_SETUP_TEST="$T/fail" "$APP/Contents/MacOS/Beluga"
[ -f "$T/fail/failed.png" ] && grep -q "couldn't be downloaded" "$N/setup.log" && [ ! -e "$N/code" ]; check "without internet it says what failed, and offers to try again" $? "$(cat "$T/out")"
pkill -f "$T/mnt/Beluga.app" 2>/dev/null; wait 2>/dev/null; cp "$T/fail/failed.png" "$PICS/" 2>/dev/null; rm -f "$T/fail/failed.png"
cp "$REAL/dl/py311.tar.gz" "$N/dl/"; mkdir -p "$N/models"; ln -s "$REAL/models/hub" "$N/models/hub"
try env BELUGA_SETUP_TEST="$PICS" PYTHONPATH="$REAL/venv/lib/python3.11/site-packages" "$APP/Contents/MacOS/Beluga"; wait $P; R=$?
[ $R = 0 ] && grep -q ready "$T/out"; check "then it goes all the way through" $? "$(cat "$T/out" "$N/setup.log")"
[ "$(cat "$N/language")" = en ]; check "it keeps the language you picked" $?
! grep -q "cut off" "$T/out"; check "every screen and its buttons fit in the window" $? "$(grep "cut off" "$T/out")"
[ -x "$N/venv/bin/python" ] && cmp -s "$N/code/VERSION" "$CODE/VERSION" && [ -f "$N/code/scripts/beluga_app.py" ] && [ -f "$N/README.md" ]; check "Beluga's code and its Python are in place" $?
HOME="$H" bash "$CODE/scripts/setup_python.sh" --check; check "the next start goes straight to Beluga" $?
[ "$(ls "$PICS" | grep -c '^\(hello\|need-zh\|need-en\|get\|done\)\.png$')" = 5 ]; check "there's a picture of every screen" $? "$(ls "$PICS" | xargs)"
echo "$OK of $ALL passed"; [ $OK = $ALL ]

#!/bin/bash
# The first run on a new Mac, without the network and without touching the Beluga that's installed: a temporary home folder, the Python this Mac already
# downloaded, and no packages to be had.   bash tests/setup.sh
REAL="$HOME/Library/Application Support/Beluga"
S="$(cd "$(dirname "$0")/.." && pwd)/scripts/setup_python.sh"
T="$(mktemp -d)"; N="$T/home/Library/Application Support/Beluga"; mkdir -p "$N/dl" "$T/bin"
trap 'rm -rf "$T"' EXIT
OK=0; ALL=0
check() { ALL=$((ALL+1)); if [ "$2" = 0 ]; then OK=$((OK+1)); echo "PASS $1"; else echo "FAIL $1"; tail -3 "$T/out"; fi; }
run() { HOME="$T/home" PATH="$T/bin:$PATH" PIP_NO_INDEX=1 HF_HUB_OFFLINE=1 bash "$S" > "$T/out" 2>&1; }
printf '#!/bin/bash\necho "$@" >> "%s/asked"\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && echo junk > "$2"; shift; done\n' "$T" > "$T/bin/curl"; chmod +x "$T/bin/curl"

run; R=$?; [ $R -ne 0 ] && grep -q "isn't the one Beluga expects" "$T/out" && [ ! -e "$N/python" ] && [ ! -e "$N/dl/py311.tar.gz" ]; check "a download that isn't the expected Python is thrown away" $?
grep -q "https://github.com/astral-sh/.*$(uname -m | sed s/arm64/aarch64/)-apple-darwin-install_only" "$T/asked"; check "it asked for the build for this kind of Mac" $?
cp "$REAL/dl/py311.tar.gz" "$N/dl/"; rm "$T/asked"
run; R=$?; [ $R -ne 0 ] && grep -q "Some packages couldn't be installed" "$T/out" && [ ! -e "$T/asked" ] && [ ! -e "$N/venv/.beluga-packages" ]; check "without the packages it stops and says what to do" $?
echo "$REAL/venv/lib/python3.11/site-packages" > "$N/venv/lib/python3.11/site-packages/real.pth"
run; R=$?; [ $R -ne 0 ] && grep -q "speech models couldn't be downloaded" "$T/out" && [ -e "$N/venv/.beluga-packages" ]; check "run again, it goes on from there, and says when the speech models are missing" $?
mkdir -p "$N/models"; ln -s "$REAL/models/hub" "$N/models/hub"
run; R=$?; [ $R -eq 0 ] && [ ! -e "$N/models/game-1.0.3-small" ] && grep -q "Everything else works" "$T/out"; check "a wrong humming model is thrown away, and stops nothing" $?
ln -s "$REAL/models/game-1.0.3-small" "$N/models/game-1.0.3-small"
run; check "with everything there, it's done" $?
run; R=$?; [ $R -eq 0 ] && [ ! -s "$T/out" ]; check "and from then on it has nothing to do" $?
rm "$N/venv/bin/python"; run; R=$?; [ $R -eq 0 ] && [ -x "$N/venv/bin/python" ]; check "a half-made install is repaired" $?
echo "$OK of $ALL passed"; [ $OK = $ALL ]

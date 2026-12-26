#!/bin/bash
# Gets what Beluga runs on, once: its own Python 3.11, the packages in requirements.txt, and the speech models. build_app.sh runs this every time; it
# returns at once when everything is there, and repairs an install that stopped halfway. Everything stays in ~/Library/Application Support/Beluga.
#
#   setup_python.sh --check     is everything there? (exit 0) Downloads nothing.
#   BELUGA_STEPS=1              prints "@python 40", "@packages 75", "@voice 10" or "@error python" for the setup window (scripts/launcher.m)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STATE="$HOME/Library/Application Support/Beluga"
PY="$STATE/venv/bin/python"
WANT="$(shasum -a 256 "$HERE/requirements.txt" | cut -d' ' -f1)"
READY="$STATE/venv/.beluga-packages"
if [ "${1:-}" = --check ]; then
  [ -x "$PY" ] && [ "$(cat "$READY" 2>/dev/null)" = "$WANT" ] || exit 1
  for m in base small; do ls "$STATE/models/hub/models--Systran--faster-whisper-$m/snapshots/"*/model.bin >/dev/null 2>&1 && [ -f "$STATE/models/hub/models--Systran--faster-whisper-$m/refs/main" ] || exit 1; done
  exit 0
fi
step() { if [ -n "${BELUGA_STEPS:-}" ]; then echo "@$1 $2"; fi; }
fail() { step error "$1"; echo "$2" >&2; exit 1; }
RELEASE=20261215
VERSION=3.11.18
case "$(uname -m)" in
  arm64)  ARCH=aarch64; SUM=d9fcb9ccd4e3bc66bc775bdf595789bc5bd1a12716d2742a0f071e7f8502446f ;;
  x86_64) ARCH=x86_64;  SUM=7131faaefc67e6ac91fe6358c332997b1978e8bffc4d7f876f6c4cc9405b9be3 ;;
  *) fail mac "Beluga doesn't know this kind of Mac: $(uname -m)" ;;
esac

works() { "$PY" -c 'import objc, AppKit, AVFoundation, Quartz, WebKit, ApplicationServices, faster_whisper, numpy, mido, pedalboard' 2>/dev/null; }

if [ ! -x "$PY" ] || { [ "$(cat "$READY" 2>/dev/null || true)" != "$WANT" ] && ! works; }; then
  if [ -z "${BELUGA_STEPS:-}" ]; then echo "Getting Beluga's own Python and its packages (about 120 MB, once)…"; fi
  step python 0
  mkdir -p "$STATE/dl"
  if ! "$STATE/python/bin/python3.11" -c 'import venv, ssl' 2>/dev/null; then
    FILE="$STATE/dl/py311.tar.gz"
    sum() { shasum -a 256 "$FILE" 2>/dev/null | cut -d' ' -f1; }
    if [ "$(sum)" != "$SUM" ]; then
      rm -f "$FILE"
      curl -fsSL --retry 3 -o "$FILE" "https://github.com/astral-sh/python-build-standalone/releases/download/$RELEASE/cpython-$VERSION%2B$RELEASE-$ARCH-apple-darwin-install_only.tar.gz" &
      GETTING=$!
      while kill -0 $GETTING 2>/dev/null; do step python $(( $(stat -f %z "$FILE" 2>/dev/null || echo 0) / 250000 )); sleep 0.3; done      # 25 MB
      wait $GETTING || fail python "Python couldn't be downloaded. Check your internet connection, then run this again."
    fi
    if [ "$(sum)" != "$SUM" ]; then
      rm -f "$FILE"
      fail python "The downloaded Python isn't the one Beluga expects, so it wasn't used. Run this again."
    fi
    rm -rf "$STATE/python.new"
    mkdir -p "$STATE/python.new"
    tar -xzf "$FILE" -C "$STATE/python.new"
    rm -rf "$STATE/python"
    mv "$STATE/python.new/python" "$STATE/python"
    rm -rf "$STATE/python.new"
  fi
  "$STATE/python/bin/python3.11" -m venv "$STATE/venv" || { "$STATE/python/bin/python3.11" -m venv --clear "$STATE/venv"; }
fi
if [ "$(cat "$READY" 2>/dev/null || true)" != "$WANT" ]; then
  if [ -e "$READY" ] || ! works; then
    ALL=$(grep -c "==" "$HERE/requirements.txt")
    "$PY" -m pip install --disable-pip-version-check --cache-dir "$STATE/dl/pip" --only-binary :all: -r "$HERE/requirements.txt" | {
      n=0
      while IFS= read -r line; do
        case "$line" in
          Collecting*) n=$((n + 1)); step packages $((n * 75 / ALL)) ;;
          "Installing collected packages"*) step packages 80 ;;
        esac
        if [ -z "${BELUGA_STEPS:-}" ]; then echo "$line"; fi
      done; } || fail packages "Some packages couldn't be installed. Check your internet connection, then run this again; it goes on from here."
    rm -rf "$STATE/dl/pip"
  fi
  works || { step error start; echo "Beluga's packages are installed, but they don't start on this Mac:" >&2; "$PY" -c 'import objc, AppKit, Quartz, WebKit, faster_whisper, mido, pedalboard' 2>&1 | tail -1 >&2; exit 1; }
  echo "$WANT" > "$READY"
fi
step python 100
step packages 100

# The speech models, at the versions Beluga was tested with. Speech is recognized on the Mac, so they have to be here.
HF_HOME="$STATE/models" "$PY" - <<'PY' || fail voice "The speech models couldn't be downloaded. Check your internet connection, then run this again; it goes on from here."
import glob, os, sys, threading, time
os.environ["HF_HUB_DISABLE_XET"] = "1"             # plain downloads, so the size on the disk says how far it is
steps, hub = bool(os.environ.get("BELUGA_STEPS")), os.path.join(os.environ["HF_HOME"], "hub")


def how_far():
    while True:
        size = sum(os.lstat(os.path.join(d, f)).st_size for d, _, files in os.walk(hub, followlinks=True) for f in files if not os.path.islink(os.path.join(d, f)))
        print("@voice %d" % min(99, size / 6340000), flush=True)      # 634 MB
        time.sleep(0.5)


if steps:
    threading.Thread(target=how_far, daemon=True).start()
for name, version in (("base", "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"), ("small", "536b0662742c02347bc0e980a01041f333bce120")):
    home = os.path.join(os.environ["HF_HOME"], "hub", "models--Systran--faster-whisper-" + name)
    if glob.glob(os.path.join(home, "snapshots", "*", "model.bin")) and os.path.exists(os.path.join(home, "refs", "main")):
        continue
    if not steps:
        print("Getting the speech model \"%s\" (about %s MB, once)…" % (name, {"base": 145, "small": 465}[name]), flush=True)
    try:
        from huggingface_hub import snapshot_download
        snapshot_download("Systran/faster-whisper-" + name, revision=version)
    except Exception as e:
        sys.exit("%s: %s" % (type(e).__name__, str(e).split("\n")[0][:200]))
    os.makedirs(os.path.join(home, "refs"), exist_ok=True)
    with open(os.path.join(home, "refs", "main"), "w") as f:      # Beluga looks for "main" and never goes online for it
        f.write(version)
PY

# The model that reads humming (GAME, 46 MB; its license doesn't allow commercial use, so it's downloaded from its own project). Beluga works without it:
# then hum2midi reads the melodies, less exactly. So a failure here stops nothing, and the next run tries again.
SING="$STATE/models/game-1.0.3-small"
SING_SUM=00ba0c64115b6b874d9ea4afd3e6cf822abda2a04e52569233b0a044fd40e4e8
if [ ! -f "$SING/segmenter.onnx" ]; then
  mkdir -p "$STATE/dl"
  ZIP="$STATE/dl/game.zip"
  if curl -fsSL --retry 3 -o "$ZIP" "https://github.com/openvpi/GAME/releases/download/v1.0.3/GAME-1.0.3-small-onnx.zip" && [ "$(shasum -a 256 "$ZIP" | cut -d' ' -f1)" = "$SING_SUM" ]; then
    rm -rf "$SING" "$SING.new"
    mkdir -p "$SING.new"
    if unzip -qj "$ZIP" -d "$SING.new"; then mv "$SING.new" "$SING"; fi
  else
    echo "The model for humming couldn't be downloaded. Everything else works, and Beluga tries again next time." >&2
  fi
  rm -rf "$ZIP" "$SING.new"
fi
step voice 100

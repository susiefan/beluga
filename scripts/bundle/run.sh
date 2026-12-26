#!/bin/bash
# Starts Beluga's panel from its code folder with Beluga's own Python.
export BELUGA_STATE="$HOME/Library/Application Support/Beluga"
export PYTHONUNBUFFERED=1
export BELUGA_BUNDLE="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$BELUGA_STATE"
cd "$BELUGA_STATE"
for v in $(env | grep -o -E '^(CLAUDE[A-Z_]*|ANTHROPIC_[A-Z_]*)='); do unset "${v%=}"; done
exec "$BELUGA_STATE/venv/bin/python" "$BELUGA_STATE/code/scripts/beluga_app.py" >> "$BELUGA_STATE/app.log" 2>&1

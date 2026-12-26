"""Ears for 修音: notes sung off pitch by known amounts must be measured right.   <Beluga's python> tests/pitch.py"""
import os
import subprocess
import sys
import tempfile
import wave
import json

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 44100
SUNG = [("A3", 57, 0), ("C4", 60, 40), ("D4", 62, -35), ("E4", 64, 5), ("G4", 67, -20), ("E4", 64, 30), ("C4", 60, -45), ("A3", 57, 10)]


def sing(path):
    out = [np.zeros(SR // 3)]
    for _, midi, cents in SUNG:
        n = int(0.75 * SR)
        t = np.arange(n) / SR
        slide = -0.6 * np.exp(-t / 0.035)                         # slides up into the note, as singers do
        vibrato = 0.18 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.25) / 0.2, 0, 1)
        f = 440 * 2 ** ((midi + cents / 100.0 + slide + vibrato - 69) / 12)
        ph = 2 * np.pi * np.cumsum(f) / SR
        tone = np.sin(ph) + .5 * np.sin(2 * ph) + .25 * np.sin(3 * ph) + .1 * np.sin(4 * ph)
        out += [tone * np.clip(np.minimum(t / .03, (0.75 - t) / .06), 0, 1), np.zeros(int(.12 * SR))]
    x = np.concatenate(out)
    x = .4 * x / np.abs(x).max() + .002 * np.random.default_rng(2).standard_normal(len(x))
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR), w.writeframes((x * 32767).astype("<i2").tobytes())


with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "v.wav")
    sing(path)
    r = json.loads(subprocess.check_output([sys.executable, "-I", os.path.join(ROOT, "scripts", "beluga_pitch.py"), path]))
bad = len(r["notes"]) != len(SUNG)
for (note, _, cents), got in zip(SUNG, r["notes"]):
    ok = got["note"] == note and abs(got["cents"] - cents) <= 6 and got["off"] == (abs(cents) > 25)
    bad = bad or not ok
    print("PASS" if ok else "FAIL", "%s sung %+d cents, measured %s %+d%s" % (note, cents, got["note"], got["cents"], ", off" if got["off"] else ""))
print("FAIL" if bad else "PASS: every note right within 6 cents")
sys.exit(bool(bad))

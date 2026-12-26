"""Humming in the real app, out loud: a made-up voice hums through the speakers to Beluga's click, and the Mac's own microphone hears both. Checks
the steps on the screen and the notes that come out. Stops before Logic. Needs some speaker volume; waits until the Mac is idle.

  <Beluga's python> tests/hum_aloud.py
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np

import menu as M
import notes as N
import skydive as K

TUNE, SPB, SR = [69, 71, 73, 74, 76, 76, 73, 69], 60 / 70.0, 44100        # high enough for a Mac's small speakers to play the note itself
LONG = [1, 0.6, 0.9, 0.7, 1, 0.8, 0.6, 1]
TAKES = os.path.expanduser("~/Library/Application Support/Beluga/music")
press, button, words, until = M.press, M.button, M.words, N.until


def hum(path):
    """Eight notes of different lengths with soft starts, like "da"."""
    x = np.zeros(int((len(TUNE) + 1) * SPB * SR))
    for i, (midi, part) in enumerate(zip(TUNE, LONG)):
        t = np.arange(int((SPB * part - 0.09) * SR)) / SR
        ph = 2 * np.pi * np.cumsum(440 * 2 ** ((midi - 69) / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5 * t))) / SR
        at = int(i * SPB * SR)
        x[at:at + len(t)] += (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * np.clip(np.minimum(t / 0.03, (t[-1] - t) / 0.06), 0, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x / np.abs(x).max() * 0.6 * 32767).astype("<i2").tobytes())


def main():
    path = os.path.join(tempfile.mkdtemp(), "hum.wav")
    hum(path)
    before = set(glob.glob(TAKES + "/*"))
    M.open_panel()
    K.post("/api/ask", {"text": "Let me hum a melody at 70 BPM for Logic Pro", "fresh": True})
    N.check("asking for it opens the steps", until(lambda: "Say “ready”" in words() and "70 BPM in 2/4" in words(), 40), words()[:200])
    press(button("^Start$"))
    N.check("it counts, then says to hum", until(lambda: "Hum now!" in words(), 12, 0.02), words()[:160])
    subprocess.check_call(["afplay", path])
    N.check("it stops by itself when the hum stops", until(lambda: "Writing down" in words() or "I heard" in words(), 7, 0.1), words()[:160])
    until(lambda: re.search("I heard|couldn’t find", words()), 40)
    said = words()
    new = sorted(set(glob.glob(TAKES + "/*")) - before)
    a = json.load(open(new[-1] + "/analysis.json")) if new and os.path.exists(new[-1] + "/analysis.json") else {"notes": []}
    got = a["notes"]
    print("   ", [n["midi"] for n in got], "late", a.get("late"), "left out", a.get("left_out"), flush=True)
    N.check("eight notes, the right ones", [n["midi"] for n in got] == TUNE, (said[:160], [n["midi"] for n in got]))
    if len(got) == len(TUNE):
        long = [n["end"] - n["start"] for n in got]
        N.check("each as long as it was hummed", all(abs(d - (SPB * p - 0.09)) < 0.16 for d, p in zip(long, LONG)), [round(d, 2) for d in long])
        gaps = [b["start"] - a_["start"] for a_, b in zip(got, got[1:])]
        N.check("each where it was hummed", all(abs(g - SPB) < 0.1 for g in gaps), [round(g, 2) for g in gaps])
    N.check("then it offers Logic", button("^Open in Logic$"), said[:200])
    until(lambda: False, len(TUNE) * SPB + 2)                          # its own playback
    N.check("its own playback changes nothing", button("^Open in Logic$") and "didn’t catch" not in words(), words()[:200])
    press(button("^Done$"))
    press(button("^Turn the mic off$") or None)
    for folder in new:                                                 # the made-up take doesn't stay among the person's own
        if os.path.dirname(folder) == TAKES:
            shutil.rmtree(folder)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "60")))
    try:
        main()
    finally:
        press(button("^Cancel$") or None)
        press(button("^Turn the mic off$") or None)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

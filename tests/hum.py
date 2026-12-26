"""Checks hum-to-MIDI with a made-up hum whose notes and tempo are known. Run with Beluga's Python.

  python tests/hum.py            check the reader and the MIDI file
  python tests/hum.py --wav F    also keep the test hum at F
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import mido
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.environ.get("BELUGA_CODE") or ROOT
MUSIC = os.path.join(CODE, "scripts", "beluga_music.py")
BPM = 108
MELODY = [60, 62, 64, 65, 67, 67, 64, 60]  # one note a beat
SR = 44100


def make_hum(path):
    beat = 60.0 / BPM
    rng = np.random.default_rng(1)
    out = [np.zeros(int(0.4 * SR))]
    for midi in MELODY:
        n = int(beat * SR)
        t = np.arange(n) / SR
        f = 440 * 2 ** ((midi - 69) / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5.2 * t))  # a little vibrato
        phase = 2 * np.pi * np.cumsum(f) / SR
        tone = np.sin(phase) + 0.35 * np.sin(2 * phase) + 0.12 * np.sin(3 * phase)
        out.append(tone * np.clip(np.minimum(t / 0.03, (beat - 0.09 - t) / 0.05), 0, 1))
    out.append(np.zeros(int(0.4 * SR)))
    x = np.concatenate(out)
    x = 0.35 * x / np.abs(x).max() + 0.002 * rng.standard_normal(len(x))
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def run(*args):
    p = subprocess.run([sys.executable, "-I", MUSIC] + [str(a) for a in args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=300)
    return json.loads(p.stdout.decode().strip().splitlines()[-1])


tmp = tempfile.mkdtemp()
wav = os.path.join(tmp, "hum.wav")
make_hum(wav)
if "--wav" in sys.argv:
    shutil.copy(wav, sys.argv[sys.argv.index("--wav") + 1])
a = run("analyze", wav, os.path.join(tmp, "out"))
assert not a.get("error"), a
got = [n["midi"] for n in a["notes"]]
print("notes:", got, "expected:", MELODY)
print("measured BPM:", a["measured_bpm"], "true:", BPM)
assert got == MELODY
assert a["measured_bpm"] and abs(a["measured_bpm"] - BPM) <= 2
for bpm in (BPM, 112, 120):
    mid = os.path.join(tmp, "%d.mid" % bpm)
    print("write:", run("write", os.path.join(tmp, "out", "analysis.json"), bpm, mid))
    msgs = [m for t in mido.MidiFile(mid).tracks for m in t]
    assert [m.note for m in msgs if m.type == "note_on" and m.velocity] == MELODY
    assert abs(mido.tempo2bpm([m for m in msgs if m.type == "set_tempo"][0].tempo) - bpm) < 0.1
# ---- sung to Beluga's click: one bar of count-in, then the melody from bar 1, at tempos a voice alone wouldn't give away
def click_take(path, bpm, beats, bar, slack):
    """Like the real thing: ticks all the way through, a voice a little early or late, room noise."""
    spb, rng = 60.0 / bpm, np.random.default_rng(7)
    length = bar + (len(MELODY) + 2) * spb
    x = 0.0015 * rng.standard_normal(int(length * SR))
    for k in range(int((length + beats * spb - bar) / spb)):            # Beluga's click, with the room's echo of it
        for late, loud in ((0, 1), (0.013, 0.4), (0.031, 0.25)):
            at, n = int((bar - beats * spb + k * spb + late) * SR), int(0.05 * SR)
            if 0 <= at < len(x) - n:
                s = np.arange(n) / SR
                x[at:at + n] += 0.08 * loud * np.sin(2 * np.pi * (2000 if k % beats == 0 else 1600) * s) * np.exp(-s / 0.009)
    low = np.cumsum(rng.standard_normal(len(x)))                                  # the rumble of a room
    x += 0.01 * (low - np.convolve(low, np.ones(2001) / 2001, "same")) / 12
    for i, midi in enumerate(MELODY):
        n = int((spb - 0.07) * SR)
        t = np.arange(n) / SR
        f = 440 * 2 ** ((midi - 12 - 69) / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5.2 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        at = int((bar + i * spb + slack * rng.uniform(-1, 1)) * SR)
        x[at:at + n] += 0.1 * (np.sin(ph) + 0.35 * np.sin(2 * ph)) * np.clip(np.minimum(t / 0.03, (t[-1] - t) / 0.05), 0, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


for bpm, beats, late in ((70, 2, 0.055), (100, 2, 0.0), (72, 4, 0.03), (140, 4, 0.055), (90, 3, 0.1)):      # late: the way through speakers and microphone
    take, out, mid = (os.path.join(tmp, "c%d%s" % (bpm, e)) for e in (".wav", "", ".mid"))
    bar = beats * 60.0 / bpm + 0.41
    click_take(take, bpm, beats, bar, 0.03)
    a = run("analyze", take, out, bpm, beats, bar - late)
    assert a.get("late") is not None and abs(a["late"] - late) < 0.012, (late, a.get("late"))
    assert not a.get("error"), a
    run("write", os.path.join(out, "analysis.json"), a["bpm"], mid)
    track = [m for t in mido.MidiFile(mid).tracks for m in t]
    now, starts = 0, []
    for m in track:
        now += m.time
        if m.type == "note_on" and m.velocity:
            starts.append((now / 480.0, m.note + 12))
    tempo = mido.tempo2bpm([m for m in track if m.type == "set_tempo"][0].tempo)
    print("%d BPM, %d beats:" % (bpm, beats), [s for s, _ in starts], "tempo %.0f" % tempo)
    assert a["bpm"] == bpm and abs(tempo - bpm) < 0.1 and a["meter"][0] == beats, a
    assert [n for _, n in starts] == MELODY, starts
    off = [(s - i) * 60 / bpm for i, (s, _) in enumerate(starts)]                 # seconds from the beat, as the voice was
    assert max(map(abs, off)) < 0.07, off
    assert len({round(o, 3) for o in off}) > 4, "the notes were moved to the beat: %s" % off
# ---- sounds that aren't humming are left out: a word before the start, a squeak, a soft knock in the room
take, out = os.path.join(tmp, "stray.wav"), os.path.join(tmp, "stray")
bar = 2 * 60.0 / 60 + 0.41
click_take(take, 60, 2, bar, 0.03)
with wave.open(take) as w:
    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32767
x = np.concatenate([x, 0.0015 * np.random.default_rng(2).standard_normal(2 * SR)])


def put(at, long, hz, loud):
    s = np.arange(int(long * SR)) / SR
    k = int(at * SR)
    x[k:k + len(s)] += loud * np.sin(2 * np.pi * hz * s) * np.clip(np.minimum(s / 0.01, (s[-1] - s) / 0.01), 0, 1)


put(bar - 1.5, 0.12, 620, 0.1)                       # a high bit of a word
put(bar - 1.3, 0.12, 350, 0.1)
put(bar + 8.6, 0.15, 830, 0.12)                      # a squeak
put(bar + 8.9, 0.12, 150, 0.008)                     # the room
with wave.open(take, "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
a = run("analyze", take, out, 60, 2, bar)
print("left out:", a.get("left_out"), "kept:", [n["midi"] + 12 for n in a["notes"]])
assert [n["midi"] + 12 for n in a["notes"]] == MELODY and (len(a["left_out"]) >= 3 or a["checks"] == "read by GAME"), a      # GAME hardly hears them in the first place
short = os.path.join(tmp, "short.wav")
with wave.open(short, "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
    w.writeframes(np.zeros(int(1.8 * SR), "<i2").tobytes())
said = run("analyze", short, os.path.join(tmp, "s"), 100, 4, 2.4)
print(said)
assert "only 1.8 seconds" in said["error"]
shutil.rmtree(tmp)
print("PASS")

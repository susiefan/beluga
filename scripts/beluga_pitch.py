"""Which sung notes are off pitch, and by how much: ears for pitch correction (修音).

  python beluga_pitch.py <audio file> [--off 25]

Uses hum2midi's pitch tracker. Each note's middle part is compared with the nearest semitone at A = 440 Hz, which is what
Logic's Flex Pitch shows, and with the singer's own tuning, for songs without a backing track. Slides into a note and
vibrato are part of singing: only the settled pitch counts. The file is only read.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hum2midi import audio as H  # noqa: E402


def name(midi):
    return "%s%d" % (H.NAMES[int(midi) % 12], int(midi) // 12 - 1)


def check(path, off=25):
    x, sr = H.load_audio(path)
    t, m, v, r = H.contour(x, sr)
    notes = []
    for n in H.segment(t, m, v, r):
        a, b = n["start"], n["end"]
        edge = min(0.06, (b - a) * 0.25)               # leave out the slide in and the fall at the end
        inside = (t >= a + edge) & (t <= b - edge) & v
        if inside.sum() < 6:
            continue
        notes.append({"start": round(float(a), 2), "end": round(float(b), 2), "sung": float(np.median(m[inside]))})
    if not notes:
        raise RuntimeError("No sung notes found in that file.")
    tuning = float(np.median([(n["sung"] - round(n["sung"])) for n in notes]))
    for n in notes:
        n["note"] = name(round(n["sung"]))
        n["cents"] = int(round((n["sung"] - round(n["sung"])) * 100))
        n["cents_own_tuning"] = int(round((n["sung"] - tuning - round(n["sung"] - tuning)) * 100))
        n["off"] = abs(n["cents"]) > off
        del n["sung"]
    return {"notes": notes, "off": sum(n["off"] for n in notes), "limit_cents": off, "tuning_cents": int(round(tuning * 100))}


if __name__ == "__main__":
    limit = float(sys.argv[sys.argv.index("--off") + 1]) if "--off" in sys.argv else 25
    try:
        print(json.dumps(check(sys.argv[1], limit)))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)

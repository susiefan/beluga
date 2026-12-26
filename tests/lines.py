"""Do Beluga's recorded lines say what they should? Beluga's own speech recognition reads each one back. No screen, no sound.

  <Beluga's python> tests/lines.py
"""
import difflib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("BELUGA_URL", "http://127.0.0.1:8770")
plain = lambda t: re.sub(r"[\W_]+", "", t.lower()).replace("啦", "了")      # the same word to the ear


def padded(path):
    """Half a second of quiet on both sides: these lines start at once, and the recognizer can miss the first word."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.check_call(["afconvert", "-f", "WAVE", "-d", "LEI16", path, d + "/a.wav"])
        w = wave.open(d + "/a.wav")
        quiet = b"\0" * (w.getframerate() // 2 * 2)
        out = io.BytesIO()
        with wave.open(out, "wb") as o:
            o.setnchannels(1), o.setsampwidth(2), o.setframerate(w.getframerate())
            o.writeframes(quiet + w.readframes(w.getnframes()) + quiet)
        return out.getvalue()


bad = 0
lines = json.load(open(os.path.join(ROOT, "app", "voice", "lines.json")))["lines"]
for name, text in sorted(lines.items()):
    audio = padded(os.path.join(ROOT, "app", "voice", name + ".wav"))
    req = urllib.request.Request(BASE + "/api/transcribe?mode=notes", data=audio, headers={"Content-Type": "audio/wav"})
    heard = json.loads(urllib.request.urlopen(req, timeout=60).read()).get("text", "")
    score = difflib.SequenceMatcher(None, plain(heard), plain(text)).ratio()
    bad += score < 0.75
    print("%s %-18s %.2f  %s  <-  %s" % ("PASS" if score >= 0.75 else "FAIL", name, score, text, heard), flush=True)
print("%d of %d lines heard as written" % (len(lines) - bad, len(lines)))
sys.exit(bool(bad))

"""Beluga's speech reading with Mac voices: the right words, the language found out once, people who switch language in the middle of a sentence, and half
sentences that must not get it stuck. Silent; about a minute.     <Beluga's python> tests/speech.py"""
import array
import json
import os
import random
import subprocess
import sys
import tempfile
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = tempfile.mkdtemp()
env = dict(os.environ, HF_HOME=os.path.expanduser("~/Library/Application Support/Beluga/models"))
worker = subprocess.Popen([sys.executable, "-B", os.path.join(ROOT, "scripts", "beluga_whisper.py")], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL)
worker.stdout.readline()
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def voice(name, who, words):
    path = os.path.join(D, name)
    subprocess.run(["say", "-v", who, "-o", path + ".aiff", words], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", path + ".aiff", path + ".wav"], check=True)
    with wave.open(path + ".wav") as w:
        a = array.array("h", w.readframes(w.getnframes()))
    loud = [i for i, v in enumerate(a) if abs(v) > 300]
    return a[loud[0]:loud[-1]]


def ask(sound, mode, said="", quiet=0.5):
    random.seed(3)
    path = os.path.join(D, "sound.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)                                    # noqa: E702
        w.writeframes(array.array("h", [v + random.randint(-40, 40) if abs(v) < 32000 else v for v in [0] * 6400 + list(sound) + [0] * int(16000 * quiet)]).tobytes())
    worker.stdin.write((json.dumps({"path": path, "mode": mode, "said": said}) + "\n").encode())
    worker.stdin.flush()
    return json.loads(worker.stdout.readline())


en, zh = voice("en", "Samantha", "Open Notes and write, my voice works."), voice("zh", "Tingting", "帮我打开备忘录，然后写今天天气很好。")
for name, sound, language, want in (("English", en, "en", "voice works"), ("Chinese", zh, "zh", "天气很好")):
    cap = ask(sound, "partial", name, 0)
    full = ask(sound, "command", name)
    check("%s: the careful reading is told the language, and the words are right" % name, not cap["told"] and full["told"] and full["language"] == language and want in full["text"], [cap, full])
    again = ask(sound, "command", "another sentence")
    check("%s: the next sentence starts fresh" % name, not again["told"] and again["text"] == full["text"], again)

both = en[:] + array.array("h", [0] * 3200) + zh
ask(en, "partial", "switch", 0)
alone, after = ask(both, "command"), ask(both, "command", "switch")
check("English that goes on in Chinese: the language isn't taken from the first half", not after["told"] and after["text"] == alone["text"], [alone, after])

slow = []
for k in range(12, 34, 2):                             # cut off in the middle, as a breath does
    r = ask(en[:1600 * k], "command")
    slow.append((r["seconds"], r["tries"], r["text"]))
check("half a sentence never gets it stuck", max(s[1] for s in slow) <= 2 and max(s[0] for s in slow) < 3.5 * sorted(s[0] for s in slow)[len(slow) // 2] and all(len(s[2]) < 160 for s in slow), slow)
print("     half sentences, seconds and readings: " + ", ".join("%.1f (%d)" % s[:2] for s in slow))
worker.stdin.close()
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)

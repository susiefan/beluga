"""Speech in, decision out: does Beluga wake for its name, and only for its name? No microphone, nothing sent to Claude.

  <Beluga's python> tests/wake.py        Beluga must be running

Mac voices speak each sentence, Beluga's own Whisper reads it, and the panel's own rule decides.
"""
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
EN, ZH = ("Samantha", "Alex", "Daniel", "Karen"), ("Tingting", "Meijia")
CASES = [(EN, "Beluga, what is two plus three?", True), (EN, "Hey Beluga.", True), (EN, "Open the calendar, Beluga.", True),
         (ZH, "Beluga，帮我打开备忘录。", True), (ZH, "白鲸，帮我打开备忘录。", True), (ZH, "白鲸。", True),
         (ZH, "你好白鲸，明天天气怎么样？", True), (ZH, "嘿，白鲸，现在几点了？", True),
         (EN, "We should order pizza tonight for the kids.", False), (EN, "Beluga whales live in the cold arctic sea.", False),
         (EN, "The blogger wrote about balloons.", False), (ZH, "北京明天天气怎么样？", False), (ZH, "白金戒指很贵。", False),
         (ZH, "我们去北京玩吧。", False), (ZH, "帮我打开备忘录。", False)]

# Its name alone, in the accents of many countries, and short things that aren't its name.
MANY = ("Alex", "Alice", "Amélie", "Anna", "Daniel", "Jacques", "Joana", "Karen", "Kyoko", "Lekha", "Luciana", "Meijia", "Milena", "Moira", "Mónica", "Paulina", "Rishi", "Samantha",
        "Tessa", "Thomas", "Tingting", "Yelda", "Zosia", "Kanya", "Linh", "Damayanti")
have = subprocess.check_output(["say", "-v", "?"]).decode()
ACCENTS = [v for v in MANY if v in have]
SHORT = [(EN, t, False) for t in ("Okay.", "Thank you.", "Hello there.", "A blue car.", "Below the table.", "Look at that.", "Blogger.")] + [(ZH, t, False) for t in ("好的。", "不了。", "谢谢你。", "白金的。", "背后。")]
CASES += [(ACCENTS, "Beluga.", True)] + SHORT

JS = """var s = read(%s), a = s.indexOf("  const NAME = "), b = s.indexOf("  const asleep = ");
var f = new Function(s.slice(a, b) + '; return [maybeName, wakeWord];')();
print(JSON.stringify(%s.map(function (t) { var r = f[%d](t); return r === true || r === false ? r : r ? r.rest : null; })));"""


def rule(which, texts, tmp):
    path = os.path.join(tmp, "rule.js")
    open(path, "w").write(JS % (json.dumps(os.path.join(ROOT, "app", "beluga.js")), json.dumps(texts), which))
    return json.loads(subprocess.check_output([JSC, path]))


def read(wav, mode):
    req = urllib.request.Request("http://127.0.0.1:8770/api/transcribe?mode=" + mode, data=open(wav, "rb").read(),
                                 headers={"Content-Type": "audio/wav"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def speak(job):
    n, voice, text, tmp = job
    aiff, wav = os.path.join(tmp, "%d.aiff" % n), os.path.join(tmp, "%d.wav" % n)
    subprocess.check_call(["say", "-v", voice, "-o", aiff, text])
    subprocess.check_call(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", aiff, wav])
    return wav


said = [(v, t, w) for voices, t, w in CASES for v in voices]
with tempfile.TemporaryDirectory() as tmp:
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        wavs = list(pool.map(speak, [(i, v, t, tmp) for i, (v, t, _) in enumerate(said)]))
    quick = [read(w, "wake") for w in wavs]
    short = [subprocess.run(["afinfo", "-b", w], stdout=subprocess.PIPE).stdout.decode().split(" sec")[0].split()[-1] for w in wavs]
    maybe = [not q.get("text", "").lower().startswith("blog") and (m or float(sec) < 3 and len(q.get("text", "").replace("，", " ").split()) <= 5 and len(q.get("text", "")) < 34 and q.get("no_speech", 0) <= 0.85)
             for m, q, sec in zip(rule(0, [q.get("text", "") for q in quick], tmp), quick, short)]       # as perhaps() in the panel does
    careful = [read(w, "command").get("text", "") if m else "" for w, m in zip(wavs, maybe)]
    decided = [c if c is not None else q if m else None for c, q, m in zip(
        rule(1, careful, tmp), rule(1, [q.get("text", "") for q in quick], tmp), maybe)]
heard = [(v, t, w, "%s / %s" % (q.get("text"), c or "-"), q.get("seconds")) for (v, t, w), q, c in zip(said, quick, careful)]
good = 0
for (voice, text, want, got, seconds), rest in zip(heard, decided):
    ok = (rest is not None) == want
    good += ok
    print("PASS" if ok else "FAIL", "%-9s %-46s heard %r -> %s" % (voice, text, got, "ignored" if rest is None else "awake, request %r" % rest))
print("%d of %d right, %.2f s per sentence" % (good, len(heard), sum(h[4] or 0 for h in heard) / len(heard)))
sys.exit(good != len(heard))

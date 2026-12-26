"""A recording that's already on the Mac, turned into notes: finding the file, the MIDI file, and what is said when it can't be done.
Uses a throwaway Beluga folder and made-up recordings; nothing plays and no app opens.

  <Beluga's python> tests/recording.py          finding, reading and writing
  <Beluga's python> tests/recording.py real     also asks Claude Code and Codex, with tools that only write down which one was called
"""
import concurrent.futures
import json
import os
import shutil
import sys
import tempfile
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import mido  # noqa: E402
import numpy as np  # noqa: E402
import beluga_brain as B  # noqa: E402
import beluga_memory as M  # noqa: E402
import beluga_recording as R  # noqa: E402
import beluga_server as S  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def sound(path, notes, beat=0.5, sr=22050, loud=0.1):
    """A made-up voice singing one note a beat."""
    rng = np.random.default_rng(3)
    out = [np.zeros(int(0.4 * sr))]
    for midi in notes:
        t = np.arange(int(beat * sr)) / sr
        ph = 2 * np.pi * np.cumsum(440 * 2 ** ((midi - 69) / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5.2 * t))) / sr
        out.append((np.sin(ph) + 0.35 * np.sin(2 * ph)) * np.clip(np.minimum(t / 0.03, (beat - 0.09 - t) / 0.05), 0, 1))
    x = np.concatenate(out + [np.zeros(int(0.4 * sr))]) * loud + 0.0002 * rng.standard_normal(int(0.4 * sr) * 2 + len(notes) * int(beat * sr))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


# ---- finding it: the home folder is a made-up one
home = R.HOME = os.path.join(STATE, "home")
TUNE = [57, 59, 61, 62, 64, 64, 61, 57]
sound(home + "/Downloads/Harbor.wav", TUNE)
shutil.copy2(home + "/Downloads/Harbor.wav", home + "/Downloads/copy.tmp")
os.makedirs(home + "/Documents/old")
shutil.move(home + "/Downloads/copy.tmp", home + "/Documents/old/Harbor.wav")
sound(home + "/Documents/Harbor second verse.wav", TUNE[::-1])
sound(home + "/Desktop/Blue Kite.wav", TUNE[:5], 0.6)
sound(home + "/Music/Blue Lantern.wav", TUNE[:6], 0.6)
sound(home + "/Downloads/quiet.wav", TUNE, loud=0.0)
sound(home + "/Downloads/tiny.wav", [60], beat=0.5)
open(home + "/Downloads/Harbor.txt", "w").write("not a sound")
everything = [os.path.join(d, f) for d, _, fs in os.walk(home) for f in fs]
spot = lambda word: [p for p in everything if word in os.path.basename(p).lower()]
off = lambda word: []
folders = [os.path.join(home, d) for d in R.PLACES]
base = lambda ps: [os.path.relpath(p, home) for p in ps]
for label, search in (("Spotlight", spot), ("no Spotlight", off)):
    f = lambda n: base(R.find(n, search, folders))
    check("by its name, once though it's there twice (%s)" % label, f("Harbor") == ["Downloads/Harbor.wav"], f("Harbor"))
    check("the way people say it (%s)" % label, f("my harbor recording") == ["Downloads/Harbor.wav"] and f("Harbor.wav") == ["Downloads/Harbor.wav"], f("my harbor recording"))
    check("a longer name finds the other one (%s)" % label, f("harbor second verse") == ["Documents/Harbor second verse.wav"], f("harbor second verse"))
    check("several that fit are all offered (%s)" % label, sorted(f("blue")) == ["Desktop/Blue Kite.wav", "Music/Blue Lantern.wav"], f("blue"))
    check("one that isn't there finds nothing (%s)" % label, f("sunrise") == [] and f("") == [], f("sunrise"))
check("a full path works", base(R.find(home + "/Desktop/Blue Kite.wav", off)) == ["Desktop/Blue Kite.wav"])
check("a path to something that isn't a sound doesn't", R.find(home + "/Downloads/Harbor.txt", off) == [])

# ---- reading it
S.MUSIC_OUT, sent = os.path.join(STATE, "out"), []
S.Panel.send = classmethod(lambda cls, m: sent.append(m) or 1)
real_find, R.find = R.find, lambda n: real_find(n, spot, folders)
before = open(home + "/Downloads/Harbor.wav", "rb").read()
got = S.melody_from("harbor")
check("it reads the melody at its own tempo", got.get("notes") == 8 and got.get("bpm") == 120, got)
mid = os.path.join(S.MUSIC_OUT, "Harbor 120 BPM.mid")
heard = [m.note for t in mido.MidiFile(mid).tracks for m in t if m.type == "note_on" and m.velocity] if os.path.exists(mid) else None
check("the MIDI file has the recording's name and the right notes", heard is not None and [n - heard[0] for n in heard] == [n - TUNE[0] for n in TUNE], heard)
check("the panel gets it, to play it and offer Logic", sent and sent[-1]["kind"] == "take" and sent[-1]["take"]["name"] == "Harbor" and len(sent[-1]["take"]["notes"]) == 8)
check("the recording itself is untouched", open(home + "/Downloads/Harbor.wav", "rb").read() == before)
check("\"Open in Logic\" uses that same file", S.midi_name(os.path.join(STATE, "music", sent[-1]["take"]["id"]), 120) == mid)
S.time.sleep(1.1)
again = S.melody_from("harbor", 100)
check("a tempo they say is used", again.get("bpm") == 100 and os.path.exists(os.path.join(S.MUSIC_OUT, "Harbor 100 BPM.mid")), again)
S.time.sleep(1.1)
again = S.melody_from("harbor")
check("an earlier MIDI file is never written over", again.get("midi", "").endswith("Harbor 2 120 BPM.mid"), again)
n = len(sent)
many = S.melody_from("blue")
check("with several, it asks which one, with folder and date", len(many.get("choices", [])) == 2 and "Blue" in many["choices"][0] and len(sent) == n, many)
check("with none, it says so", S.melody_from("sunrise") == {"choices": []})
S.time.sleep(1.1)
check("a silent recording is named as that", "almost silent" in S.melody_from("quiet").get("error", ""))
S.time.sleep(1.1)
tiny = S.melody_from("tiny").get("error", "")
check("a very short one too, without telling anyone to hum", "seconds long" in tiny and "Hum" not in tiny, tiny)
check("the right procedure comes along", "melody_from_recording" in (M.procedure_for(M.scope_of("turn my Harbor recording into MIDI"), "turn my Harbor recording into MIDI") or ""))

# ---- does each backend pick the right tool? The tools here only write down what was called.
if "real" in sys.argv:
    stub = os.path.join(STATE, "stub.py")
    with open(stub, "w") as f:
        f.write("""import json, os, sys
sys.path.insert(0, %r)
import beluga_tools as T
def call(name, a):
    open(os.environ["CALLS"], "a").write(json.dumps([name, a]) + "\\n")
    if name == "melody_from_recording":
        return [{"type": "text", "text": "Harbor.wav: 8 notes in A major at 120 BPM, saved as ~/Music/Beluga/Harbor 120 BPM.mid. Beluga's panel now plays them and offers to open them in Logic Pro. Tell the user in one short sentence, then end your turn."}]
    return [{"type": "text", "text": "Done. Tell the user in one short sentence, then end your turn."}]
T.call = call
T.main()
""" % os.path.join(ROOT, "scripts"))
    CASES = [("Turn my Harbor recording into a MIDI file", "melody_from_recording", "harbor"),
             ("把我的 Harbor 录音变成 MIDI，在 Logic 里打开", "melody_from_recording", "harbor"),
             ("Let me hum a melody at 100 BPM", "start_hum_capture", "100")]

    def ask(brain, i):
        text, want, word = CASES[i]
        calls = os.path.join(STATE, "calls-%s-%d" % (brain, i))
        server = S.tool_server()
        server = dict(server, args=[stub], env=dict(server["env"], CALLS=calls))
        job = B.BRAINS[brain].job(text, S.SYSTEM_PROMPT + "\n\n" + M.context_block(text), server)
        proc = job.start()
        timer = S.threading.Timer(150, proc.kill)
        timer.start()
        out = proc.stdout.read()
        proc.wait()
        timer.cancel()
        job.done()
        done = [json.loads(line) for line in open(calls)] if os.path.exists(calls) else []
        return brain, text, want, word, done, out[-300:]

    for brain in ("claude", "codex"):                      # one backend at a time: its own questions share one settings file
        with concurrent.futures.ThreadPoolExecutor(1 if brain == "claude" else 3) as pool:
            for b, text, want, word, done, out in pool.map(lambda i: ask(brain, i), range(len(CASES))):
                names = [d[0] for d in done if d[0] not in ("recall", "taught_tasks", "hands_off")]
                check("%s: %s" % (b, text), names == [want] and word in json.dumps(done).lower(), (done, out))

shutil.rmtree(STATE, ignore_errors=True)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

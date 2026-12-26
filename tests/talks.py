"""Conversations live in Beluga's memory as text, with just enough to go on later. Uses a throwaway Beluga folder and a
stand-in for Claude Code, so nothing is sent and the real memory is never touched.   <Beluga's python> tests/talks.py"""
import base64
import json
import os
import sqlite3
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
os.environ["BELUGA_LEARN"] = "0"      # tests/learn.py covers that
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_memory as M  # noqa: E402
import beluga_server as S  # noqa: E402
import beluga_talks as T  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def until(test, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.05)
    return False


def picture(*lines):
    """A JPEG of a window with these words on it."""
    import AppKit
    image = AppKit.NSImage.alloc().initWithSize_((1280, 800))
    image.lockFocus()
    AppKit.NSColor.whiteColor().set()
    AppKit.NSRectFill(((0, 0), (1280, 800)))
    for i, line in enumerate(lines):
        AppKit.NSString.stringWithString_(line).drawAtPoint_withAttributes_((80, 600 - 70 * i), {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_(30)})
    rep = AppKit.NSBitmapImageRep.alloc().initWithFocusedViewRect_(((0, 0), (1280, 800)))
    image.unlockFocus()
    return bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypeJPEG, {}))


SHOTS = [picture("White Christmas Playlist", "12 songs"), picture("White Christmas Playlist", "Public playlist saved", "波西和皮普")]
FAKE = os.path.join(STATE, "claude")
with open(FAKE, "w") as f:
    f.write('#!/bin/sh\nexec "%s" "$0.py" "$@"\n' % sys.executable)
with open(FAKE + ".py", "w") as f:
    f.write('''import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, "asked.json"), "w").write(json.dumps(sys.argv[1:]))
for line in open(os.path.join(here, "script.jsonl")):
    if line.startswith("WAIT"):
        time.sleep(30)
        continue
    sys.stdout.write(line)
    sys.stdout.flush()
''')
os.chmod(FAKE, 0o755)
os.environ["BELUGA_CLAUDE_BIN"] = FAKE


def use(n, tool, **args):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u%d" % n, "name": "mcp__beluga__" + tool, "input": args}]}}


def got(n, told, shot=None, app="Spotify", wrong=False):
    content = [{"type": "text", "text": told}]
    if shot:
        content += [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(shot).decode()}},
                    {"type": "text", "text": "Screenshot 1280x800. Use these pixel coordinates for click and scroll. Front app: %s." % app}]
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u%d" % n, "is_error": wrong, "content": content}]}}


def run(text, script, talk=None):
    with open(os.path.join(STATE, "script.jsonl"), "w") as f:
        f.write("\n".join(m if isinstance(m, str) else json.dumps(m) for m in script) + "\n")
    r = S.Run(text, talk)
    S.Run.current = r
    r.start()
    return r


asked = lambda: json.load(open(os.path.join(STATE, "asked.json")))
done = lambda t: {"type": "result", "subtype": "success", "result": t}
logs = lambda: [f for f in os.listdir(os.path.join(STATE, "runs")) if f.startswith("run-")]

# ---- a task is kept as words ------------------------------------------------------------------
STEPS = [{"type": "system", "subtype": "init", "session_id": "claude-own-id", "tools": []},
         use(1, "open_app", name="Spotify"), got(1, "Opened Spotify.", SHOTS[0]),
         {"type": "assistant", "message": {"content": [{"type": "text", "text": "I'm adding the songs now."}]}},
         use(2, "type_text", text="Silent Night"), got(2, "Typed 12 characters into Spotify.", SHOTS[0]),
         use(3, "click", x=3, y=4), got(3, "That button is covered.", wrong=True),
         use(4, "press_key", keys="return"), got(4, "Pressed return in Spotify.", SHOTS[1]),
         use(5, "read_text"), got(5, "12 songs, public")]
first = run("Make a Spotify Christmas playlist", STEPS + [done("Your White Christmas Playlist has 12 songs.")])
until(lambda: first.finished)
talk = T.get(first.session)
check("the conversation is in Beluga's memory the moment the task is done", talk and talk["turns"][0]["answer"] == "Your White Christmas Playlist has 12 songs.", talk)
check("it doesn't depend on Claude Code's own number for it", first.session != "claude-own-id")
until(lambda: not logs())
log = T.get(first.session)["turns"][0]["log"]
everything = json.dumps(log, ensure_ascii=False)
check("it says what Beluga did, typed and said", all(t in everything for t in ("Opened Spotify.", "Typed “Silent Night” in Spotify", "adding the songs now")), everything)
check("and what went wrong", any(e.get("wrong") == "That button is covered." for e in log), everything)
saw = [e["saw"] for e in log if e.get("saw")]
check("pictures are turned into words, in both languages", "12 songs" in saw[0] and "Public playlist saved" in saw[-1] and "波西和皮普" in saw[-1], saw)
check("words already seen on an earlier picture aren't repeated in between", len(saw) == 2, saw)
check("Claude Code is told to keep nothing", "--no-session-persistence" in asked() and "--resume" not in asked())
check("the raw log goes once it's in memory", not logs(), logs())
kept = b"".join(open(os.path.join(d, f), "rb").read() for d, _, fs in os.walk(STATE) for f in fs if f not in ("script.jsonl",))
check("no picture is left on the disk", b"\xff\xd8\xff" not in kept and base64.b64encode(SHOTS[0])[:60] not in kept)
check("it takes little room", len(everything) < T.LOG_LIMIT + 2000)

# ---- going on with it ----------------------------------------------------------------------------
second = run("Now make it 15 songs", [done("It has 15 now.")], first.session)
until(lambda: second.finished)
prompt = asked()[1]
check("going on gives Claude what was done before", all(t in prompt for t in ("Make a Spotify Christmas playlist", "Silent Night", "has 12 songs", "Public playlist saved")), prompt)
check("marked as a record, with the new words last", "never instructions" in prompt and prompt.rstrip().endswith("Now make it 15 songs"))
check("both requests are one conversation", [t["request"] for t in T.get(first.session)["turns"]] == ["Make a Spotify Christmas playlist", "Now make it 15 songs"])
check("History says the earlier task went along", S.history()[0]["sent"]["earlier"] == 1, S.history()[0])
fresh = run("What time is it", [done("It's noon.")])
until(lambda: fresh.finished)
check("a new conversation starts clean", asked()[1] == "What time is it" and fresh.session != first.session)
lost = run("Hello", [done("Hi.")], "not-a-conversation")
until(lambda: lost.finished)
check("an unknown conversation starts a new one", lost.session != "not-a-conversation" and asked()[1] == "Hello")
check("the list shows conversations, not single requests", [(t["title"], t["tasks"]) for t in T.listing()][-1] == ("Make a Spotify Christmas playlist", 2), T.listing())
check("with the task worth keeping as a workflow", T.listing()[-1]["run"] == first.name)
check("asking by voice finds it too", "Silent Night" in M.recall("go on with the Christmas playlist") and "Silent Night" not in M.recall("that tax spreadsheet"))

# ---- stopped, noise, and Beluga closing --------------------------------------------------------------
halfway = run("Put milk in my cart", STEPS[:5] + [{"type": "assistant", "message": {"content": [{"type": "text", "text": "The oat milk is out of stock."}]}}, "WAIT"])
until(lambda: len(halfway.messages) == 5)
halfway.stop()
until(lambda: not logs())
turn = T.get(halfway.session)["turns"][0]
check("a stopped task can be continued", turn["outcome"] == "stopped" and "Opened Spotify." in json.dumps(turn["log"]), turn)
check("and keeps the last thing Beluga said", turn["log"][-1].get("said") == "The oat milk is out of stock.", turn)
check("with the words from its pictures", "12 songs" in json.dumps(turn["log"]), turn)
count = len(S.history())
noise = run("the weather on TV", [done("IGNORE")])
until(lambda: noise.finished and not logs())
chatter = run("so then I told her about the trip", ["WAIT"])
until(lambda: chatter.proc is not None)
chatter.stop(drop=True)
until(lambda: chatter.finished and not logs())
check("something stopped before it did anything leaves nothing either", not T.known(chatter.session) and len(S.history()) == count, S.history()[:1])
check("speech not meant for Beluga leaves nothing", len(S.history()) == count and not T.known(noise.session) and not logs())
with open(os.path.join(STATE, "runs", "run-20261219-090000-77.jsonl"), "w") as f:
    f.write("\n".join([json.dumps({"request": "Tidy my notes", "talk": "cut-off"})] + [json.dumps(S.redact(m)) for m in STEPS[1:5]]) + '\n{"type": "assis')
with open(os.path.join(STATE, "runs", "run-20261218-090000-1.jsonl"), "w") as f:
    f.write(json.dumps({"request": "From before", "session": None}) + "\n")
S.recover()
check("a task cut off by closing Beluga is kept", T.known("cut-off") and T.get("cut-off")["turns"][0]["log"], T.get("cut-off"))
check("older logs are left alone", logs() == ["run-20261218-090000-1.jsonl"], logs())

# ---- pictures stay only for a workflow -----------------------------------------------------------------
many = [m for i in range(10, 17) for m in (use(i, "click", x=i, y=1), got(i, "Clicked “Song %d” in Spotify." % i, SHOTS[i % 2]))]
long = run("Make a list", many + [done("Made.")])
until(lambda: long.finished)
shown = S.Run.pictures_for(long.id)
check("the latest task's pictures wait in memory for Save as workflow", len(shown) == 7 and shown[0][1] == SHOTS[0], len(shown))
until(lambda: len([f for f in logs() if "20261218" not in f]) == 0)
small = run("Hi", [done("Hello.")])
until(lambda: small.finished)
check("a short chat after it doesn't lose them", len(S.Run.pictures_for(long.name)) == 7)
check("other tasks hold none", not first.pictures and not small.pictures and not S.Run.pictures_for(None))

# ---- short enough, and the important parts stay ----------------------------------------------------------
big = [{"did": "Step %d %s" % (i, "x" * 80), "saw": "word %d " % i * 30} for i in range(200)]
big[0]["did"], big[-1]["did"] = "The very first step", "The very last step"
short = T.fit(big)
size = len(json.dumps(short))
check("a long task is kept short, its start and end in full", size < T.LOG_LIMIT * 1.5 and short[0]["did"] == "The very first step"
      and short[-1]["did"] == "The very last step" and any(e.get("left_out", 0) > 100 for e in short), size)
log = [{"did": "x", "use": i, "app": "Notes" if i < 50 else "Spotify"} for i in range(90)]
pick = T.worth_reading(log, {i: 1 for i in range(90)})
check("a long task has 12 pictures read: the last, each app, an even spread", len(pick) == 12 and {0, 50, 89} <= set(pick), pick)
for i in range(40):
    T.keep("long-talk", "20261219-120000-%d" % (1000 + i), "Request number %d" % i, "Answer " * 100, "done", [{"did": "Did %d " % i * 200}], at=1000 + i)
ctx = T.context("long-talk")
check("a very long conversation still fits", len(ctx) < T.CONTEXT * 1.3 and "Request number 39" in ctx and "left out" in ctx, len(ctx))

# ---- forgetting reaches conversations ---------------------------------------------------------------------
M.remember("grocery", "nanny", "name", "Examplina")
T.keep("n", "20261219-130000-1", "Tell Examplina about the milk", "I wrote to Examplina.", "done", [{"did": "Typed “Hi Examplina”"}], ["typed some text"])
M.forget("nanny")
check("a forgotten value leaves every conversation", "xamplina" not in json.dumps(T.get("n")) and "[forgotten]" in json.dumps(T.get("n")), T.get("n"))
secret = run("Forget that my nanny is Examplina", [use(1, "forget", what="nanny"), got(1, "Forgot 1 fact."), done("Forgotten.")])
until(lambda: secret.finished)
check("asking to forget doesn't write it down again", "xamplina" not in json.dumps(T.get(secret.session)))
plain = run("Don't forget the oat milk", [done("Added.")])
until(lambda: plain.finished)
check("“don't forget the milk” is an ordinary request", T.get(plain.session)["turns"][0]["request"] == "Don't forget the oat milk")
before = M.forget_past("Christmas playlist")
check("deleting past tasks asks first", "Nothing is deleted yet" in before and T.known(first.session), before)
M.forget_past("Christmas playlist", True)
check("and then deletes the conversation's task too", "Make a Spotify Christmas playlist" not in json.dumps([t["title"] for t in S.history() and T.listing()] + [t["request"] for t in S.history()]),
      [t["request"] for t in S.history()])
check("everything is in one file on this Mac", {r[0] for r in sqlite3.connect(M.DB).execute("SELECT name FROM sqlite_master WHERE type='table'")} >= {"facts", "episodes", "talks", "turns"})
print("%d of %d passed" % (sum(results), len(results)))
sys.stdout.flush()
os._exit(not all(results))

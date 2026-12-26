"""Checks live note-taking in the running Beluga app with a made-up two-person conversation.

  <Beluga's python> tests/notes.py

"Others" is played through the Mac and picked up by Beluga's call listener; "Me" is sent the way the panel sends the
microphone. The notes are read back from Apple Notes. It uses no mouse or keyboard. Two test notes stay in Notes.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

import AppKit

os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_notes as N  # noqa: E402

B = "http://127.0.0.1:8770"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, detail, flush=True)


def call(path, data=None, kind="application/json", headers=None):
    body = None if data is None else data if isinstance(data, bytes) else json.dumps(data).encode()
    req = urllib.request.Request(B + path, data=body, headers=dict({"Content-Type": kind}, **(headers or {})))
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def until(test, seconds, every=0.3):
    end = time.time() + seconds
    while time.time() < end:
        v = test()
        if v:
            return v
        time.sleep(every)
    return test()


def front():
    return AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().localizedName()


def shown():
    """The text of the note now open in Notes."""
    note = N.Note()
    note.app = note._app()
    note.area = note._find()
    return note.value()


def words():
    for said, want in (("Stop taking notes.", 1), ("Beluga, stop taking notes", 1), ("停止记录。", 1), ("记完了", 1),
                       ("please finish the notes", 1), ("We should stop taking notes on paper and buy tablets", 0),
                       ("He said stop", 0), ("别忘了停止记录服务器日志", 0)):
        check("end phrase %r" % said, bool(N.END.match(said)) == bool(want))
    check("echo of the call is recognized", N.same("The launch is moving to January 15th because the design review is late.",
                                                   "the launch is moving to January 15 because the design review's late"))
    check("different lines stay apart", not N.same("I will send the budget by Friday", "We decided to use Stripe for payments"))
    check("silence phrases are dropped", N.PHANTOM.match("Thanks for watching!") and not N.PHANTOM.match("Thank you for the budget"))


TALK = [("Others", "Samantha", "The launch is moving to January fifteenth, because the design review is late."),
        ("Me", "Alex", "Okay. I will send the new budget to Maria by Friday."),
        ("Others", "Tingting", "预算不能超过五千块，下周二我们再开一次会。"),
        ("Me", "Alex", "It was so nice and sunny last weekend, wasn't it?"),
        ("Others", "Samantha", "We decided to use Stripe for payments.")]


def speak(tmp, who, voice, text):
    aiff, wav = os.path.join(tmp, "a.aiff"), os.path.join(tmp, "a.wav")
    subprocess.check_call(["say", "-v", voice, "-o", aiff, text])
    if who == "Others":
        subprocess.check_call(["afplay", aiff])
        return
    subprocess.check_call(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", aiff, wav])
    call("/api/notes/audio", open(wav, "rb").read(), "audio/wav", {"X-Began-Ms-Ago": "0"})


def finish():
    call("/api/notes/stop", {})
    return until(lambda: call("/api/notes/status")["done"], 120)


def conversation():
    call("/api/notes/start", {"title": "Beluga notes test", "where": "everything", "quiet": True})
    app = front()
    check("a new note has the title", shown().startswith("Beluga notes test"), repr(shown()[:60]))
    check("hears what the Mac plays", until(lambda: call("/api/notes/status")["hears_call"], 15))
    start, first, moved = time.time(), None, set()
    with tempfile.TemporaryDirectory() as tmp:
        for i, (who, voice, text) in enumerate(TALK):
            speak(tmp, who, voice, text)
            heard = until(lambda: call("/api/notes/status")["lines"] > i, 30)
            print("   %-6s %s  %s" % (who, text[:50], "heard" if heard else "NOT heard"), flush=True)
            moved.add(front())
            if first is None and "•" in shown():
                first = time.time() - start
        live = until(lambda: "•" in shown() and shown(), 40)
        if first is None and live:
            first = time.time() - start
        check("notes appear while people talk", live, "first note after %.0f s" % (first or -1))
        speak(tmp, "Me", "Alex", "Stop taking notes.")
        check("saying stop taking notes ends it", until(lambda: call("/api/notes/status")["done"], 120))
    text, status = shown(), call("/api/notes/status")
    print(text)
    for name, want in (("launch date", r"15"), ("owner", r"Maria"), ("deadline", r"Friday|周五"), ("Chinese budget", r"五千|5,?000"),
                       ("decision", r"Stripe"), ("next meeting", r"周二|Tuesday"), ("summary", r"Summary|总结")):
        check("notes have the " + name, re.search(want, text))
    check("small talk is left out", not re.search(r"sunny|weekend|周末", text))
    check("your app stayed in front", moved == {app}, "%s, was %s" % (sorted(moved), app))
    check("transcript added on request", call("/api/notes/transcript", {})["added"] and "Transcript" in shown())
    script = [line.split(": ", 1)[-1] for line in shown().split("Transcript", 1)[-1].split("\n") if ": " in line]
    times = [sum(N.same(said, line) for line in script) for _, _, said in TALK]
    check("each sentence is written once", times[:2] + times[3:] == [1] * 4, "%s (your real microphone may add lines)" % times)
    check("an English sentence gives an English note", re.search(r"•[^\n]*(launch|January)", text, re.I))
    call("/api/notes/forget", {})


def press_new_note():
    note = N.Note()
    note.app = note._app()
    item = note._new_note_item()
    if N.attr(item, "AXEnabled"):              # greyed out while an empty note is open: pressing it only makes macOS beep
        N.AX.AXUIElementPerformAction(item, "AXPress")


def other_note():
    """You open another note in the middle: Beluga must not write in it."""
    call("/api/notes/start", {"title": "Beluga notes test 2", "where": "room", "quiet": True})
    press_new_note()
    if not until(lambda: not shown().strip(), 8):
        return check("could open another note", False)
    with tempfile.TemporaryDirectory() as tmp:
        speak(tmp, "Me", "Alex", "The plumber comes on Monday at nine, and it costs two hundred dollars.")
    held = until(lambda: call("/api/notes/status")["held"], 60)
    check("holds its lines when another note is open", held and not shown().strip(), repr(shown()[:40]))
    finish()
    check("the other note is untouched", not shown().strip(), repr(shown()[:40]))


def asking():
    """When does Beluga ask "Are you done?" The clock and Zoom's windows are made up here."""
    said = []
    s = N.Session("t", "call", None, lambda m: said.append(m["state"]), how="background")
    now = time.time()
    s.lines = [{"who": "Me", "text": "x", "at": now - 5, "used": True}] * 4
    s.check_end(now, ["Zoom Meeting"]); s.check_end(now + 1, []); s.check_end(now + 3, ["Zoom Meeting"]); s.check_end(now + 4, [])
    check("a blink of the Zoom window doesn't end the meeting", said == [], said)
    s.check_end(now + 10, [])
    check("asks when the Zoom call closes", said == ["ask"] and s.asked == "call", said)
    s.keep_going(); s.check_end(now + 400, [])
    check("doesn't nag after you say keep going", said == ["ask", "going-on"], said)
    s.no_ask_before = 0; s.check_end(now + 400, [])
    check("asks after a long silence", s.asked == "quiet", said)
    s.lines.append({"who": "Me", "text": "y", "at": now + 401, "used": True}); s.check_end(now + 402, [])
    check("takes the question back when people talk again", s.asked is None, said)
    check("understands the answer", all(N.YES.match(t) for t in ("Yes.", "We're done", "好了", "开完了", "Yes, please"))
          and all(N.NO.match(t) for t in ("Not yet.", "还没", "Keep going")) and not N.YES.match("Yes but the budget is late"))


def background():
    """Notes kept aside: nothing opens, then one tap puts the summary in Notes."""
    before = shown()
    call("/api/notes/start", {"title": "Beluga background test", "where": "room", "how": "background"})
    with tempfile.TemporaryDirectory() as tmp:
        for text in ("We agreed to paint the kitchen blue.", "Sam will buy the paint on Saturday, about ninety dollars."):
            speak(tmp, "Me", "Alex", text)
        until(lambda: call("/api/notes/status")["notes"] >= 1, 60)
        check("background notes open nothing", shown() == before and call("/api/notes/status")["notes"] >= 1)
        speak(tmp, "Me", "Alex", "Stop taking notes.")
    until(lambda: call("/api/notes/status")["done"], 120)
    check("the summary is ready to offer", re.search(r"blue|kitchen", call("/api/notes/status")["summary"] or "", re.I))
    call("/api/notes/paste", {})
    text = shown()
    print(text)
    check("saying yes puts summary and notes in Notes", text.startswith("Beluga background test") and "Sam" in text and "•" in text)
    call("/api/notes/forget", {})


if __name__ == "__main__":
    words()
    asking()
    conversation()
    other_note()
    background()
    print("%d of %d passed" % (sum(results), len(results)))
    sys.exit(not all(results))

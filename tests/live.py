"""Live checks of the running Beluga app. They use the real mouse and keyboard, so they wait for an idle Mac.

  <Beluga's python> tests/live.py behaviors     drag, menu, Command+B, use the mouse meanwhile, Escape twice
  <Beluga's python> tests/live.py pet           drag the minimized whale, and click it
  <Beluga's python> tests/live.py demo          record a Calculator demo for tests/score_demos.py
  <Beluga's python> tests/live.py variations    ten ways to ask for a note, each read back from Notes
  <Beluga's python> tests/live.py correction    speak a correction (a Mac voice) while a task runs
  <Beluga's python> tests/live.py early         the same before its first step
  <Beluga's python> tests/live.py dictation     dictate into a new note, English and Chinese (Mac voices)
  <Beluga's python> tests/live.py signin        screen capture pauses on a real sign-in page; nothing is typed
  <Beluga's python> tests/live.py naming        the name Beluga would give a playlist; Spotify isn't opened
"""
import atexit
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

import Quartz

os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "scripts")]
import skydive as K  # noqa: E402
import beluga_tools as T  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, detail, flush=True)


def until(test, seconds=10, every=0.1):
    end = time.time() + seconds
    while time.time() < end:
        v = test()
        if v:
            return v
        time.sleep(every)
    return test()


def get(path):
    return json.loads(urllib.request.urlopen(K.BASE + path, timeout=60).read())


def beluga(layer=3):
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowOwnerName") == "Beluga" and w.get("kCGWindowLayer") == layer:
            b = w["kCGWindowBounds"]
            return b["X"], b["Y"], b["Width"], b["Height"]
    return None


def mouse(kind, x, y):      # untagged on purpose: to Beluga this is a person
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, kind, (x, y), 0))
    time.sleep(0.03)


def key(code, flags=0):
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(ev, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        time.sleep(0.03)


def drag(x, y, dx, dy):
    mouse(Quartz.kCGEventMouseMoved, x, y)
    mouse(Quartz.kCGEventLeftMouseDown, x, y)
    for i in range(1, 11):
        mouse(Quartz.kCGEventLeftMouseDragged, x + dx * i / 10.0, y + dy * i / 10.0)
    mouse(Quartz.kCGEventLeftMouseUp, x + dx, y + dy)


def interrupted(name, act):
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Notes, make a new note, and type the numbers from one to sixty in words, "
                                "ten at a time with a separate type action for each ten.", "fresh": True})
    started = until(lambda: K.latest()["id"] != before and K.latest()["steps"] >= 2, 60, 0.2)
    if not started:
        return check(name, False, "the task never started")
    if K.latest().get("stopped"):
        return check(name, False, "it stopped before anything was tried")
    t = time.time()
    act()
    item = until(lambda: K.latest().get("stopped") and K.latest(), 8, 0.1)
    check(name, item, "stopped after %.1f s, %s steps" % (time.time() - t, K.latest()["steps"]))


def behaviors():
    T.open_app("Finder")                       # another app in front, as in real use
    GAP, NAME, ROW = 205, 115, 73              # from the window's corner: empty header, the name, the header's middle
    x, y, w, h = beluga()
    drag(x + GAP, y + ROW, -160, 90)
    moved = until(lambda: beluga() and abs(beluga()[0] - (x - 160)) < 12 and abs(beluga()[1] - (y + 90)) < 12, 2)
    check("one-press drag", moved, "from %s to %s" % ((x, y), beluga()[:2]))
    nx, ny = beluga()[:2]
    drag(nx + GAP, ny + ROW, x - nx, y - ny)

    x, y, w, h = beluga()
    drag(x + GAP, y + ROW, 170, 0)                # past the right edge, then make it change size
    out = until(lambda: beluga()[0] > x + 150, 2)
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "What is two plus three? Just answer.", "fresh": True})
    until(lambda: K.latest()["id"] != before and K.latest()["ok"] is not None, 60, 0.3)
    wide = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.width
    back = until(lambda: beluga() and beluga()[0] + beluga()[2] <= wide + 30, 4)
    check("slides back onto the screen", out and back, "right edge %s of %s" % (beluga()[0] + beluga()[2] - 28, wide))

    x, y, w, h = beluga()
    mouse(Quartz.kCGEventMouseMoved, x + NAME, y + ROW)
    mouse(Quartz.kCGEventLeftMouseDown, x + NAME, y + ROW)
    mouse(Quartz.kCGEventLeftMouseUp, x + NAME, y + ROW)
    menu = until(lambda: beluga(101), 3)
    if menu:
        get("/api/snapshot?name=menu")
    key(53)
    check("click the name opens the menu", menu, str(menu))
    until(lambda: not beluga(101), 2)

    key(11, Quartz.kCGEventFlagMaskCommand)
    hidden = until(lambda: beluga() is None, 3)
    key(11, Quartz.kCGEventFlagMaskCommand)
    check("Command+B hides and shows", hidden and until(beluga, 3))

    def take():
        p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        for i in range(12):
            mouse(Quartz.kCGEventMouseMoved, p.x - 15 * i, p.y)
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Calculator, work out 7 times 8 with its buttons, and tell me the result.", "fresh": True})
    until(lambda: K.latest()["id"] != before and K.latest()["steps"] > 0, 30)
    for _ in range(4):
        take()
        time.sleep(0.4)
    until(lambda: K.latest()["ok"] is not None or K.latest().get("stopped"), 120, 0.3)
    check("using the mouse doesn't stop Beluga", K.latest()["ok"] and "56" in K.latest()["answer"], str(K.latest())[:200])
    until(beluga, 3)
    get("/api/snapshot?name=took-over")
    interrupted("Escape twice stops Beluga", lambda: (key(53), time.sleep(0.15), key(53)))


def pet():
    """The minimized whale: drag it somewhere else, and a click opens the panel right there. Then it goes back."""
    import menu as M
    beluga = lambda: globals()["beluga"]() or globals()["beluga"](25)      # minimized, it floats above everything
    M.open_panel()
    M.press(M.button("[Mm]inimi"))
    small = until(lambda: beluga() and beluga()[3] < 200 and beluga(), 4)
    time.sleep(0.5)
    x, y, w, h = beluga()
    body = lambda: (beluga()[0] + beluga()[2] - 28 - 59, beluga()[1] + 28 + 45)      # the middle of the whale, which sits at the right
    drag(*body(), -220, 160)
    moved = until(lambda: abs(beluga()[0] - (x - 220)) < 14 and abs(beluga()[1] - (y + 160)) < 14, 2)
    check("the whale goes where you drag it, and stays small", small and moved and beluga()[3] < 200, "from %s to %s" % ((x, y), beluga()))
    px, py = body()
    right, top = beluga()[0] + beluga()[2], beluga()[1]
    mouse(Quartz.kCGEventMouseMoved, px, py)
    mouse(Quartz.kCGEventLeftMouseDown, px, py)
    mouse(Quartz.kCGEventLeftMouseUp, px, py)
    opened = until(lambda: beluga() and beluga()[3] > 200, 3)
    check("a click on it opens the panel in that place", opened and abs(beluga()[0] + beluga()[2] - right) < 4 and abs(beluga()[1] - top) < 4, beluga())
    nx, ny = beluga()[:2]
    drag(nx + 205, ny + 73, x + w - beluga()[2] - nx, y - ny)
    check("and it is back where it was", until(lambda: abs(beluga()[0] + beluga()[2] - (x + w)) < 14 and abs(beluga()[1] - y) < 14, 2), beluga())


def demo():
    T.open_app("Calculator")
    until(lambda: (T.front_app() or {}).get("name") == "Calculator", 10)
    T.press_key("escape")
    K.post("/api/teach/start", {"name": "multiply two numbers in Calculator"})
    try:
        spots = {}
        for line in T.ui_elements().splitlines():
            m = re.match(r"button '(.+)' at \((\d+), (\d+)\)", line.strip(), re.I)
            if m:
                spots[m.group(1)] = (float(m.group(2)), float(m.group(3)))
        for word in ("7", "×", "8", "="):
            at = spots.get(word)
            if not at:
                check("demo: find " + word, False)
                continue
            n = get("/api/teach/status")["steps"]
            T.click(*at)
            check("demo: recorded " + word, until(lambda: get("/api/teach/status")["steps"] > n, 5))
    finally:
        req = urllib.request.Request(K.BASE + "/api/teach/stop", data=b"{}", headers={"Content-Type": "application/json"})
        res = json.loads(urllib.request.urlopen(req, timeout=240).read())
    check("demo: procedure written", res.get("procedure"), json.dumps(res))


WAYS = [
    ("write it worked in notepad", "it worked"),
    ("Make a new note that says buy stamps", "buy stamps"),
    ("note down call the dentist at 3", "call the dentist at 3"),
    ("在备忘录里写 明天开会", "明天开会"),
    ("open notes and write 你好 world", "你好 world"),
    ("Create a note with a two-line list: eggs, then milk", "eggs"),
    ("Put the phrase hello from Beluga in a new Apple Note", "hello from beluga"),
    ("new note: pick up kids 5:30 pm", "pick up kids 5:30 pm"),
    ("帮我新建一个笔记，内容是 buy oat milk", "buy oat milk"),
    ("Jot this in Notes: Beluga passed 100% of checks!", "beluga passed 100% of checks!"),
]


def variations():
    for i, (ask, want) in enumerate(WAYS):
        K.wait_until_free(3)
        before = K.latest()["id"]
        K.post("/api/ask", {"text": ask, "fresh": True})
        item = until(lambda: (lambda it: it["id"] != before and (it["ok"] is not None or it.get("stopped")) and it)(
            K.latest()), 120, 0.4)
        got = get("/api/readback")["text"]
        check("variation %d" % (i + 1), want in got.lower() and "in Notes" in got,
              "%r -> %r (%s steps, %s s)" % (ask, got.split("\n", 1)[-1][:60], (item or {}).get("steps"),
                                            (item or {}).get("seconds")))


def spoken(voice, text):
    """What Beluga hears when this is said: a Mac voice, read by Beluga's own speech recognition."""
    with tempfile.TemporaryDirectory() as tmp:
        aiff, wav = os.path.join(tmp, "a.aiff"), os.path.join(tmp, "a.wav")
        subprocess.check_call(["say", "-v", voice, "-o", aiff, text])
        subprocess.check_call(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", aiff, wav])
        req = urllib.request.Request(K.BASE + "/api/transcribe?mode=command", data=open(wav, "rb").read(), headers={"Content-Type": "audio/wav"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())["text"]


ended = lambda it: it["ok"] is not None or it.get("stopped")


def correction():
    words = spoken("Samantha", "Actually, stop counting. Just write the word pineapple on a new line.")
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Notes, make a new note, and type the numbers from one to sixty in words, "
                                "ten at a time with a separate type action for each ten.", "fresh": True})
    if not until(lambda: K.latest()["id"] != before and (K.latest().get("steps") or 0) >= 3 and "nine, ten" in get("/api/readback")["text"].lower(), 60, 0.1):
        return check("a correction", False, "the task never got going")
    first = K.latest()["id"]
    t = time.time()
    K.post("/api/ask", {"text": words, "correct": True})
    moved = until(lambda: K.latest()["id"] != first, 10, 0.05)
    took = time.time() - t
    last = until(lambda: ended(K.latest()) and K.latest(), 120, 0.4)
    old = next(i for i in get("/api/history?limit=5")["items"] if i["id"] == first)
    check("a spoken correction stops the task at once", moved and old.get("stopped"), "%.1f s, heard %r" % (took, words))
    text = get("/api/readback")["text"]
    check("and is done in the same note", last and last["ok"] and last["sent"]["earlier"] == 1 and "pineapple" in text.lower() and "ten" in text.lower()
          and "fifty" not in text.lower(), text[-160:])


def early():
    """Corrected, or paused, while Beluga is still thinking about the first step."""
    def begun(seen):
        return until(lambda: K.latest()["id"] != seen and K.latest()["ok"] is None, 20, 0.02)
    seen = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Calculator and work out 12 times 12 with its buttons, then tell me the result.", "fresh": True})
    begun(seen)
    first = K.latest()
    K.post("/api/ask", {"text": "no, make it 13 times 13", "correct": True})
    last = until(lambda: K.latest()["id"] != first["id"] and ended(K.latest()) and K.latest(), 120, 0.2)
    check("a correction before the first step knows what it corrects", last and last["ok"] and last["sent"]["earlier"] == 1 and "169" in last["answer"],
          (first.get("steps"), last and (last["answer"], last["sent"])))


def dictation():
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open a new note so I can dictate into it.", "fresh": True})
    ready = until(lambda: K.latest()["id"] != before and ended(K.latest()) and K.latest(), 120, 0.3)
    check("Beluga opens a note and gets ready", ready and ready["ok"], (ready or {}).get("answer"))
    time.sleep(1)
    said = [spoken("Samantha", "The launch is on January fifteenth."), spoken("Tingting", "我们明天下午三点开会。")]
    for words in said:
        have = get("/api/readback")["text"]
        K.post("/api/ask", {"text": words})
        until(lambda: get("/api/readback")["text"] != have, 10, 0.3)
        time.sleep(0.7)
    text = get("/api/readback")["text"]
    check("both languages land in the note, as heard", all(w.strip() in text for w in said), "%r -> %r" % (said, text[-160:]))
    last = K.latest()["id"]
    K.post("/api/ask", {"text": "I'm done."})
    time.sleep(1.5)
    check("“I'm done” ends it, without typing or asking Claude", "done" not in get("/api/readback")["text"].lower() and K.latest()["id"] == last)
    K.post("/api/ask", {"text": "stop"})


def signin():
    subprocess.check_call(["open", "-a", "Google Chrome", "https://en.wikipedia.org/w/index.php?title=Special:UserLogin"])
    title = lambda: T.R.text(T.R.ax_attr(T.R.ax_attr(T.AX.AXUIElementCreateApplication(T.front_app()["pid"]), "AXFocusedWindow"), "AXTitle"), 200) or ""
    here = until(lambda: (T.front_app() or {}).get("name") == "Google Chrome" and "Log in" in title(), 30, 0.3)
    ours = lambda: (T.front_app() or {}).get("name") == "Google Chrome" and "Log in" in title()
    if not here:
        return check("the sign-in page came to the front", False, "no key was pressed")      # never type into somebody's own window
    check("an ordinary part of the page doesn't pause it", here and not T.capture_paused(), T.capture_paused())
    for _ in range(40):                                    # walk with Tab until the password field has the cursor
        if T.capture_paused() or not ours():
            break
        T.press_key("tab")
        time.sleep(0.15)
    why = T.capture_paused()
    both = T.typing_is_secret(T.front_app()), "Secure" in str(T.R.ax_attr(T.focused(T.front_app()), "AXSubrole"))
    check("a real password field pauses screen capture", here and why, "%s; macOS says so: %s, Chrome says so: %s" % ((why,) + both))
    try:
        T.type_text("x") if why and ours() else None
        refused = False
    except PermissionError:
        refused = True
    check("Beluga refuses to type there", refused)
    shown = T.screenshot()
    check("Beluga gets no picture, only a reason to ask you", [b["type"] for b in shown] == ["text"] and "themselves" in shown[0]["text"], shown[0].get("text"))
    try:
        T.open_app("Calculator")
        said = ""
    except RuntimeError as e:
        said = str(e)
    check("and it says so when macOS lets no other app come forward", "password field is selected" in said or T.front_app().get("name") == "Calculator", said)
    # The page goes, and with it the selected field: while it's there, macOS lets nothing else come to the front.
    for w in K.tidy.windows(next(p for p, a in K.tidy.apps().items() if a.bundleIdentifier() == "com.google.Chrome")):
        for tab in K.tidy.tabs(w):
            if "Log in - Wikipedia" in K.tidy.title(tab):
                K.tidy.close_tab(tab)
    check("the sign-in page is closed again", until(lambda: not T.typing_is_secret(T.front_app()), 5, 0.2))


def naming():
    ask = ("Don't open any app or use any tool. Suppose I asked you to make a Spotify playlist of these songs and gave no name. "
           "Reply with only the exact name you would give it. Songs: %s")
    for songs, titles, plain in ((u"Yellow (Coldplay), Riptide (Vance Joy), Banana Pancakes (Jack Johnson), Ho Hey (The Lumineers), for cooking dinner",
                                  ("yellow", "riptide", "banana pancakes", "ho hey"), ("cook", "dinner", "playlist", "songs", "acoustic", "indie")),
                                 (u"晴天（周杰伦）、小幸运（田馥甄）、后来（刘若英）、遇见（孙燕姿），开车的时候听", ("晴天", "小幸运", "后来", "遇见"), ("开车", "歌", "华语", "中文", "国语"))):
        before = K.latest()["id"]
        K.post("/api/ask", {"text": ask % songs, "fresh": True})
        name = (until(lambda: K.latest()["id"] != before and ended(K.latest()) and K.latest(), 90, 0.4) or {}).get("answer", "")
        low = name.lower()
        check("a playlist is named after a song in it, plus what it is", any(t in low for t in titles) and any(p in low for p in plain) and len(name) < 60, name)


if __name__ == "__main__":
    flag = os.path.join(os.environ["BELUGA_STATE"], "test-mode")        # reading back what was typed works only in test mode
    if not os.path.exists(flag):
        open(flag, "a").close()
        atexit.register(lambda: os.path.exists(flag) and os.remove(flag))
    for part in sys.argv[1:] or ["behaviors", "demo", "variations"]:
        K.wait_until_free(K.IDLE if not results else 5)
        print("==", part, time.strftime("%H:%M"), flush=True)
        found = K.tidy.snapshot()
        {"behaviors": behaviors, "pet": pet, "demo": demo, "variations": variations, "correction": correction, "early": early,
         "dictation": dictation, "signin": signin, "naming": naming}[part]()
        K.tidy.close_new(found)
    print("%d of %d passed" % (sum(results), len(results)))

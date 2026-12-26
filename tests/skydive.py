#!/usr/bin/env python3
"""Runs Beluga through the tasks OpenAI showed for Skydive and records
what happened in skydive-results.md in Beluga's own folder, because the answers are about your real accounts.

  <Beluga's python> tests/skydive.py            run every test that is ready
  <Beluga's python> tests/skydive.py S2 S7      run some

Before each test it waits until nobody has touched the Mac for a while, so it never takes the mouse from
you. If you use the Mac during a test, stop it with Escape twice, and the test runs again once the Mac is idle.

Each test sends one request through Beluga's own panel, as if typed, waits for the answer, takes a screenshot of the end state (kept outside the repo), and appends a row with the
steps, seconds and Beluga's own answer. A person then marks each row Pass or Fail from the
screenshot; Beluga's answer alone is not proof.

Safety, as agreed on Dec 18: drafts are fine; email may be sent only to the user's own address;
calendar changes only to events titled "Beluga test"; shopping stops at the cart.
"""
import atexit
import datetime
import json
import os
import subprocess
import sys
import time
import urllib.request

import Quartz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tidy  # noqa: E402

BASE = os.environ.get("BELUGA_URL", "http://127.0.0.1:8770")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.expanduser("~/Library/Application Support/Beluga/skydive-results.md")
SHOTS = os.path.expanduser("~/Library/Application Support/Beluga/skydive-shots")

TESTS = [
    ("S1", "Open play2048.co in Google Chrome and play the game: press up, left, down, right, then tell me the score."),
    ("S2", "In Gmail in Chrome, write a new email to my own address (the account I'm signed in as) with the subject "
           "'Beluga test' and a three-sentence body about trying Beluga. Leave it as a draft; don't send it."),
    ("S3", "In my Gmail draft 'Beluga test', underline every 'Beluga' and give each paragraph a different font. "
           "Don't send it."),
    ("S6", "In the Shortcuts app, create a shortcut named 'MacStories latest' that gets the latest items from the "
           "MacStories RSS feed (https://www.macstories.net/feed/), then run it. Stop at any permission prompt."),
    ("S7", "Write a small fish-themed web page in TextEdit as plain text, save it as fish.html in a folder named "
           "Beluga in my home folder (not Documents or Desktop, which ask for extra permissions), then open that file "
           "in Google Chrome."),
    ("S8", "On target.com in Chrome, find a pack of AA batteries and a dish sponge and add both to my cart. Stop at "
           "the cart; never check out."),
    ("S9", "Take a screenshot of the whole screen, then make a 5-second screen recording, and tell me where both "
           "files were saved."),
    ("S11", "In Calendar, create an event titled 'Beluga test' today at 4 PM for 30 minutes, then move it to "
            "tomorrow at the same time, and tell me where it is now."),
    ("S12", "Open https://www.allrecipes.com/recipe/10549/best-brownies/ in Chrome, read the ingredients, and add "
            "them to my Instacart cart at Walmart. Stop at the cart; never check out."),
    ("C1", "In Notes, make a new note that says: Hi! We are out of eggs and paper towels, could you order some? - Nanny. "
           "Then read that note as the nanny's message and add what she asks for to my Instacart cart at Walmart. Stop "
           "at the cart; never check out. Tell me what you added and the quantities."),
    ("C6", "On Spotify, find Mandarin stories for a toddler, similar to Pip and Posy, and put them in a new playlist."),
    ("C7", "Put together a Spotify Christmas playlist based on the kind of music I listen to on YouTube and Spotify."),
    ("S13", "In Gmail, look at my 10 newest unread emails and tell me the 3 that look most important, without "
            "opening any attachment or changing anything."),
    ("S10", "In Apple Mail, write a draft to my own address (the account Mail is signed in to) with the subject 'Beluga test' and one sentence saying "
            "this is a draft. Don't send it. If Mail isn't set up, stop and tell me."),
    ("S13b", "In Spotify, start playing one of my playlists, check that it's playing, then pause it and tell me its name."),
    ("S16", "Open Calculator and show me where the equals key is, so I can press it myself. Don't press it."),
    ("S5", "Open the film 'Beach day.mov' in my Movies folder, inside the folder Beluga, in QuickTime Player. Scrub through it to find the man in "
           "sunglasses, then look for a better shot of him, where he is larger, and stop there, paused. Tell me the time of each shot."),
    ("S14", "In Apple Maps, get walking directions from Curry Village to Vernal Fall in Yosemite and show the route's elevation. Take a screenshot of "
            "it, then in Gmail in Chrome write a new email to my own address with the subject 'Beluga test: hike', one sentence with the distance and "
            "climb, and the screenshot attached. Leave it as a draft; don't send it. If Maps asks for my location, stop and tell me."),
    ("S15", "Open shader.html from the folder Beluga in my home folder in Google Chrome. Edit the shader code on the page so the picture is more dynamic, "
            "in red and blue, rotating, and repeated in a 2 by 2 grid. Check that it runs without an error. Then make a 3-second screen recording "
            "and attach it to a new Gmail email to my own address with the subject 'Beluga test: shader'. Leave it as a draft; don't send it."),
    ("S11b", "In Calendar, delete the event titled 'Beluga test' that you moved to tomorrow, and confirm it's gone."),
]


ASKED, BEGAN = set(), time.time()


def post(path, body):
    if path == "/api/ask":
        if not ASKED:
            atexit.register(forget)
        ASKED.add(" ".join(body["text"].split()))
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def forget():
    """What a test asked doesn't stay in the person's history, nor on their home screen."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
    import beluga_talks as talks
    db = talks.connect()
    mine = [r for r in db.execute("SELECT id, run, request FROM turns WHERE at>=?", (BEGAN - 1,)).fetchall() if " ".join(r["request"].split()) in ASKED]
    db.executemany("DELETE FROM episodes WHERE source_ref=?", [("run-" + r["run"],) for r in mine])
    talks.drop(db, [r["id"] for r in mine])
    db.commit()
    for r in mine:                                      # test mode keeps raw logs, and the next start would bring the tasks back from them
        log = os.path.join(os.environ["BELUGA_STATE"], "runs", "run-%s.jsonl" % r["run"])
        if os.path.exists(log):
            os.remove(log)
    print("   %d test requests taken out of History" % len(mine), flush=True)


def latest():
    return json.loads(urllib.request.urlopen(BASE + "/api/history?limit=3", timeout=30).read())["items"][0]


IDLE = float(os.environ.get("BELUGA_TEST_IDLE", "120"))  # seconds without touching the Mac before the first test


def idle():
    """Seconds since someone last moved the mouse, clicked, dragged, typed or scrolled, at the Mac or remotely.
    (The "any event" timer never rests: some apps send background events all the time.)"""
    real = (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown,
            Quartz.kCGEventLeftMouseDragged, Quartz.kCGEventKeyDown, Quartz.kCGEventScrollWheel)
    return min(Quartz.CGEventSourceSecondsSinceLastEventType(s, t) for t in real for s in (
        Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGEventSourceStateCombinedSessionState))


def blocked():
    """A locked screen or a macOS prompt that only the user may answer."""
    if (Quartz.CGSessionCopyCurrentDictionary() or {}).get("CGSSessionScreenIsLocked"):
        return "the screen is locked"
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        if (w.get("kCGWindowOwnerName") in ("SecurityAgent", "UserNotificationCenter", "universalAccessAuthWarn")
                and w.get("kCGWindowLayer", 0) > 0 and w["kCGWindowBounds"].get("Height", 0) > 80):
            return "a macOS prompt is open (%s)" % w["kCGWindowOwnerName"]
    return None


def wait_until_free(seconds):
    said = None
    while True:
        why = blocked() or (None if idle() >= seconds else "someone is using the Mac")
        if not why:
            return
        if why != said:
            print(time.strftime("%H:%M"), "waiting:", why, flush=True)
            said = why
        time.sleep(3)


def run(test_id, text, fresh=True):
    started = time.time()
    while True:
        before, found = latest()["id"], tidy.snapshot()
        post("/api/ask", {"text": text, "fresh": fresh})
        item = None
        while time.time() - started < 1260:
            time.sleep(1)
            item = latest()
            if item["id"] != before and (item.get("ok") is not None or item.get("stopped")):
                break
        if item and str(item.get("stopped") or "").startswith("Stopped after"):
            item = dict(item, ok=False, answer="Beluga's own time limit ended it: %s" % item["stopped"])
            break
        if item and item.get("stopped"):
            tidy.close_new(found)                 # put things back before the person carries on
            print(time.strftime("%H:%M"), test_id, "paused because someone took the mouse", flush=True)
            wait_until_free(IDLE)
            started = time.time()
            continue
        if not item or item["id"] == before or item.get("ok") is None:
            item = dict(item or {}, ok=False, answer="Timed out after 21 minutes.")
        break
    # Beluga takes the end-state screenshot: it has Screen Recording, this script may not.
    name = "%s-%s" % (test_id, time.strftime("%H%M%S"))
    shot = json.loads(urllib.request.urlopen(BASE + "/api/snapshot?name=" + name, timeout=30).read())["path"]
    closed = tidy.close_new(found)                # what the test opened, the test closes
    if closed:
        print("   closed:", ", ".join(c[:40] for c in closed), flush=True)
    return item, shot


def main():
    wanted = set(sys.argv[1:])
    first = True
    new_file = not os.path.exists(RESULTS)
    with open(RESULTS, "a") as f:
        if new_file:
            f.write("# Skydive parity results\n\nOne row per run. Verdict is filled in by a person from the end-state "
                    "screenshot (kept on the Mac, not in the repo).\n\n| When | Test | Steps | Seconds | Beluga's answer "
                    "| Verdict |\n|---|---|---|---|---|---|\n")
        for test_id, text in TESTS:
            if wanted and test_id not in wanted:
                continue
            wait_until_free(IDLE if first else 5)
            first = False
            item, shot = run(test_id, text)
            answer = (item.get("answer") or "").replace("\n", " ").replace("|", "/")[:400]
            f.write("| %s | %s | %s | %s | %s | ? (%s) |\n" % (
                datetime.datetime.now().strftime("%b %d %H:%M"), test_id, item.get("steps"),
                round(item.get("seconds") or 0), answer, os.path.basename(shot)))
            f.flush()
            print(test_id, "done:", answer[:160], flush=True)


if __name__ == "__main__":
    main()

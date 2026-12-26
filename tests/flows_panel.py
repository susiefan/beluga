"""The Workflows screens in the real panel: list, start, edit, go back, and keep a past task. Puts your workflows back as they
were. Works through Accessibility; only the last step lets Beluga use the screen.

  <Beluga's python> tests/flows_panel.py [shots]      shots: also save pictures of each screen (needs the test-mode file)
"""
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request

import AppKit
import ApplicationServices as AX
import Quartz

import menu as M
import notes as N
import skydive as K

LIBRARY = os.path.expanduser("~/Library/Application Support/Beluga/skills")


def boxes():
    w = M.panel()
    return [e for e in M.every(w) if M.attr(e, "AXRole") == "AXTextArea"] if w is not None else []


def steps():
    return next((str(M.attr(b, "AXValue") or "") for b in boxes()), "")


def shot(name):
    if "shots" in sys.argv:
        time.sleep(0.6)
        path = json.loads(urllib.request.urlopen(K.BASE + "/api/snapshot?name=flow-" + name, timeout=30).read())["path"]
        print("   picture:", path, flush=True)


def type_into(box, text):
    """A real click and real keys, as a person would: this is the only part that moves the pointer."""
    _, (x, y) = AX.AXValueGetValue(M.attr(box, "AXPosition"), AX.kAXValueCGPointType, None)
    here = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    spot = (x + 60, y + 22)
    for kind in (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, kind, spot, Quartz.kCGMouseButtonLeft))
        time.sleep(0.08)
    N.until(lambda: AppKit.NSWorkspace.sharedWorkspace().frontmostApplication() and str(M.attr(M.APP, "AXFrontmost")) in ("1", "True"), 3)
    time.sleep(0.3)
    for c in text:
        for down in (True, False):
            e = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventSetFlags(e, 0)
            Quartz.CGEventKeyboardSetUnicodeString(e, 1, c)
            Quartz.CGEventPostToPid(M.PID, e)
        time.sleep(0.01)
    Quartz.CGWarpMouseCursorPosition(here)


def flows():
    return {w["id"]: w for w in K.post("/api/workflows/list", {})["items"]}


def main():
    press, button, words, until = M.press, M.button, M.words, N.until
    M.open_panel()
    N.check("the home screen offers workflows", until(lambda: button("^Workflows$") and button("^Write a note$|^Make a Spotify playlist$"), 8), words()[:200])
    shot("home")
    press(button("^Workflows$"))
    N.check("the list has Start and Edit for each", until(lambda: button("^Start Order groceries$") and button("^Edit Order groceries$"), 5), words()[:300])
    shot("list")
    press(button("^Start Order groceries$"))
    N.check("Start asks what it needs first", until(lambda: "What should I order?" in words(), 4), words()[:200])
    press(button("^Back$"))
    N.check("Back leads from there to the list", until(lambda: button("^Edit Order groceries$"), 5), words()[:200])
    press(until(lambda: button("^Edit Make a Spotify playlist$"), 5) or None)
    before = until(steps, 5) or ""
    N.check("Edit shows the steps", "Spotify" in before, before[:80])
    shot("edit")
    type_into(boxes()[0], "Test line: aim for 15 songs. ")
    N.check("the steps can be typed in", until(lambda: "Test line" in steps(), 3), steps()[:200])
    press(button("^Save$"))
    N.check("Save keeps the change", until(lambda: "Saved." in words(), 5) and flows()["ready-playlist"]["edited"], words()[:200])
    press(until(lambda: button("^Use the original$"), 4) or None)
    N.check("the original comes back", until(lambda: "Back to the earlier" in words(), 5) and "Test line" not in steps() and not flows()["ready-playlist"]["edited"])
    K.post("/api/ask", {"text": "Always aim for exactly 15 songs instead of about 12."})      # said or typed while the steps are open
    N.check("telling Beluga what to change rewrites the steps", until(lambda: "Changed and saved" in words(), 120, 1) and "15" in steps(), words()[:200])
    press(until(lambda: button("^(Use the original|Go back one version)$"), 4) or None)
    N.check("and that can be undone too", until(lambda: "Back to the earlier" in words(), 5))
    press(button("^Back$"))
    N.check("Back returns to the list", until(lambda: button("^Edit Order groceries$"), 5))
    press(button("^Back$"))
    N.check("and from the list to the home screen", until(lambda: button("^Workflows$") and not button("^Back$"), 5), words()[:200])

    press(M.button("past requests"))
    save = until(lambda: next((e for e in M.every(M.panel()) if M.attr(e, "AXRole") == "AXButton" and M.name(e) == "Save as workflow"), None), 6)
    N.check("past requests can be kept as workflows", save)
    press(button("^Back$"))
    film = next((i["id"] for i in json.loads(urllib.request.urlopen(K.BASE + "/api/history?limit=100").read())["items"]
                 if "Beach day.mov" in i["request"] and i["ok"]), None)
    if film:
        made = K.post("/api/workflows/save", {"run": film})
        N.check("a past task becomes a workflow", made.get("steps") and made.get("ask"), str(made)[:200])
        press(until(lambda: button("^Workflows$"), 5) or None)
        press(until(lambda: button("^Start " + made["name"]), 6) or None)
        until(lambda: made["ask"][:20] in words(), 4)
        shot("ask")
        last = K.latest()["id"]
        found = K.tidy.snapshot()
        K.post("/api/ask", {"text": "Beach day.mov in the Beluga folder in my Movies folder; find the white-haired man with a beard"})
        item = until(lambda: (lambda i: i["id"] != last and (i["ok"] is not None or i.get("stopped")) and i)(K.latest()), 240, 1) or {}
        print("  ", item.get("request", "")[:160], "->", item.get("answer", "")[:300])
        N.check("starting it again finds someone else", item.get("ok") and any(t in item["answer"] for t in ("0:48", "0:49", "0:50", "0:51", "0:52", "0:53", "0:54")), str(item)[:300])
        N.check("it counts as used and moves to the top", flows()[made["id"]]["used"] == 1)
        shot("again")
        kept = K.post("/api/workflows/save", {"run": item["id"]})                       # while its pictures are still in memory
        folder = os.path.join(LIBRARY, "pictures", kept["id"])
        N.check("saved right after a task, a workflow keeps a few reference pictures", 3 <= kept["pictures"] <= 8
                and len([f for f in os.listdir(folder) if f.endswith(".jpg")]) == kept["pictures"], kept.get("pictures"))
        N.check("and one saved later keeps none", made["pictures"] == 0, made["pictures"])
        K.tidy.close_new(found)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    return not all(N.results)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "20")))
    keep = tempfile.mkdtemp()
    shutil.copytree(LIBRARY, keep + "/skills")
    try:
        code = main()
    finally:
        shutil.rmtree(LIBRARY)
        shutil.copytree(keep + "/skills", LIBRARY)
    sys.exit(code)

"""Live, in Apple Notes: a new note gets a title with the words below it, and something said in the middle goes into the same note. Makes one note and
leaves it there, named in the last line. Waits until the Mac is idle.

  <Beluga's python> tests/note_live.py
"""
import os
import re
import sys
import time

import AppKit
import ApplicationServices as AX

import notes as N
import skydive as K

R = K.tidy.R
FLAG = os.path.expanduser("~/Library/Application Support/Beluga/test-mode")


def note():
    """The text of the note that's open, from the screen's own description of itself."""
    for app in AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.Notes"):
        for w in R.ax_attr(AX.AXUIElementCreateApplication(app.processIdentifier()), "AXWindows") or []:
            el = K.tidy.find(w, lambda e: R.ax_attr(e, "AXRole") == "AXTextArea", depth=14)
            if el is not None:
                return str(R.ax_attr(el, "AXValue") or "")
    return ""


def finished(before, seconds=240):
    return N.until(lambda: (lambda i: i["id"] != before and (i["ok"] is not None or i.get("stopped")) and i)(K.latest()), seconds, 0.5) or {}


def main():
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Write a note: the tide comes in at seven, so we bring the blue bucket and leave at six", "fresh": True})
    item = finished(before)
    text = note()
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    print("   ", item.get("answer"), "|", lines[:4], flush=True)
    N.check("a new note has a short title", lines and 1 <= len(lines[0].split()) <= 7 and "bucket and leave" not in lines[0], lines[:3])
    N.check("with the words below it", len(lines) >= 2 and "blue bucket" in " ".join(lines[1:]) and "six" in " ".join(lines[1:]), lines[:4])
    title = lines[0] if lines else ""
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Now add the numbers from 1 to 400 to that note, each followed by a comma", "fresh": False})
    N.until(lambda: re.search(r"\b1, ?2, ?3, ?4", note()), 90, 0.3)
    first = K.latest()["id"]
    N.check("it goes on in the same note", first != before and note().startswith(title), note()[:80])
    K.post("/api/ask", {"text": "the moon is a quiet lantern over the sea", "fresh": False, "correct": True})
    item = finished(first)
    text = note()
    print("   ", item.get("answer"), flush=True)
    N.check("words said in the middle go into that note, not into the chat", "quiet lantern" in text and text.startswith(title), (text[:120], text[-160:]))
    N.check("below the title, on a line of their own", re.search(r"(?m)^.{0,3}the moon is a quiet lantern", text, re.I), text[-200:])
    print("One note was made for this test:", repr(title))


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "60")))
    made = not os.path.exists(FLAG)
    open(FLAG, "a").close()
    try:
        main()
    finally:
        if made:
            os.remove(FLAG)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

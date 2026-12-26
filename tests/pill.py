"""The minimized pill stays where the panel was, and never gets in Beluga's own way. Uses no pointer or keyboard.

  <Beluga's python> tests/pill.py
"""
import os
import subprocess
import sys
import time

import Quartz

os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
os.environ["BELUGA_APP_PID"] = subprocess.check_output(["pgrep", "-f", "Beluga/code/scripts/beluga_app.py"]).split()[0].decode()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "scripts")]
import beluga_tools as T  # noqa: E402
import notes as N  # noqa: E402
import skydive as K  # noqa: E402


def panel():
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowOwnerName") == "Beluga" and w.get("kCGWindowLayer") in (3, 25) and w["kCGWindowBounds"]["Height"] > 60:
            b = w["kCGWindowBounds"]
            return int(b["X"] + b["Width"]), int(b["Y"]), int(b["Width"]), int(b["Height"])


def ours(x, y):
    el = T.R.element_at(x, y)
    return el is not None and T.is_beluga(T.R.element_context(el)[0])


def open_spot(p):
    """A point on Beluga that nothing covers: a macOS notification can sit over the same corner."""
    return next(((p[0] - p[2] // 2, p[1] + dy) for dy in range(p[3] - 34, 20, -8) if ours(p[0] - p[2] // 2, p[1] + dy)), None)


before, seen, small = panel(), set(), None
covered = through = above = False
last = K.latest()["id"]
K.post("/api/ask", {"text": "Without touching my mouse, make a new note that says: the pill stays put", "fresh": True})
end = time.time() + 90
while time.time() < end:
    p = panel()
    if p:
        seen.add(p[:2])
        if p[3] < 200:
            above = above or any(w.get("kCGWindowOwnerName") == "Beluga" and w.get("kCGWindowLayer") == 25 for w in Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or [])
        if p[3] < 200 and small is None:
            small = p
            spot = open_spot(p)
            if spot is None:
                small = None                           # still shrinking: look again
                continue
            x, y = spot
            covered = True
            T.step_aside(x, y)
            el = T.R.element_at(x, y)
            through = el is None or not T.is_beluga(T.R.element_context(el)[0])
    i = K.latest()
    if i["id"] != last and i["ok"] is not None:
        break
    time.sleep(0.1)
N.until(lambda: panel() and panel()[3] > 200, 5)
after = panel()
N.check("it shrinks to a pill while working", small, small)
N.check("the pill is above every app", above, above)
N.check("top right corner never moves", seen == {before[:2]} and after[:2] == before[:2], "before %s, seen %s, after %s" % (before[:2], sorted(seen), after[:2]))
N.check("a click under the pill goes through it", covered and through)
time.sleep(1.3)
N.check("and then the pill is solid again", open_spot(after) is not None)
print("%d of %d passed" % (sum(N.results), len(N.results)))

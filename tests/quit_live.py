"""Quitting Beluga in the middle of a task stops the task, and opening it again brings everything back. Waits until the Mac is idle.

  <Beluga's python> tests/quit_live.py
"""
import os
import subprocess
import sys
import time
import urllib.request

import notes as N
import skydive as K


def at_work():
    """Programs Beluga started for a task."""
    out = subprocess.run(["pgrep", "-fl", "beluga_tools.py"], stdout=subprocess.PIPE).stdout.decode().splitlines()
    return [line for line in out if "pgrep" not in line]


def up():
    try:
        return b'"whisper": true' in urllib.request.urlopen(K.BASE + "/api/health", timeout=1).read()
    except OSError:
        return False


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "60")))
    found = K.tidy.snapshot()
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Calculator and add 1, 2, 3, 4, 5, 6, 7, 8 and 9 one by one with its buttons, looking at the screen after each.", "fresh": True})
    going = N.until(lambda: (lambda i: i["id"] != before and i["ok"] is None and (i.get("steps") or 0) >= 2)(K.latest()), 40, 0.1)
    N.check("a task is running", going and at_work(), at_work())
    subprocess.run(["osascript", "-e", 'quit app "Beluga"'])
    N.check("quitting stops what it was doing within seconds", N.until(lambda: not at_work(), 8, 0.1), at_work())
    N.check("and its server", N.until(lambda: not up(), 8, 0.2))
    subprocess.run(["open", os.path.expanduser("~/Applications/Beluga.app")])
    N.check("it opens again, ready to listen", N.until(up, 90, 0.5))
    item = K.latest()
    N.check("the task is in History as not finished", item["id"] != before and item.get("stopped"), str(item)[:300])
    server = subprocess.run(["pgrep", "-f", "Beluga/code/scripts/beluga_server.py"], stdout=subprocess.PIPE).stdout.split()
    subprocess.run(["kill", "-9", server[0].decode()])
    N.check("a server that crashes comes back by itself", N.until(lambda: not up(), 5, 0.05) and N.until(up, 90, 0.5))
    K.tidy.close_new(found)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

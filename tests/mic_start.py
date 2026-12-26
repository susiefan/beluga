"""How long after a click does the real microphone really hear? Clicks the mic in the real app on and off, says nothing, and reads Beluga's log.
Waits until the Mac is idle.     <Beluga's python> tests/mic_start.py [how many times]
"""
import os
import re
import sys
import time

import menu as M
import notes as N
import skydive as K

LOG = os.path.expanduser("~/Library/Application Support/Beluga/app.log")
MIC = "^(Start voice session|Turn the mic off|Stop|Start talking)"


def new(since):
    with open(LOG) as f:
        f.seek(since)
        return [line.strip()[6:] for line in f if line.startswith("page: mic:")]


def main(times):
    M.open_panel()
    took = []
    for i in range(times):
        since = os.path.getsize(LOG)
        M.press(M.button(MIC))
        N.until(lambda: [x for x in new(since) if "hears after" in x or "nothing arrives" in x], 9, 0.05)
        time.sleep(3.2 if i % 2 else 1.2)                  # long enough to see whether it goes quiet again once the captions start
        M.press(M.button(MIC))
        time.sleep(0.8)
        lines = new(since)
        print("  ", lines, flush=True)
        m = re.search(r"hears after (\d+) ms", " ".join(lines))
        took.append(int(m.group(1)) if m else 99999)
        N.check("click %d: it hears, and keeps hearing" % (i + 1), m and not any("again" in x for x in lines), lines)
    print("milliseconds:", sorted(took))
    N.check("within a second, every time", max(took) < 1000, took)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "8")))
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

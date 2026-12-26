"""Out loud, in the real app: Mac voices speak through the speakers, and Beluga has to hear them with the Mac's own microphone. Checks the
name in Always listening, a whole request, and live words. Needs a fairly quiet room and some speaker volume.

  <Beluga's python> tests/aloud.py
"""
import os
import re
import subprocess
import sys
import time

import menu as M
import notes as N
import skydive as K

LOG = os.path.expanduser("~/Library/Application Support/Beluga/app.log")
say = lambda voice, text: subprocess.check_call(["say", "-v", voice, text])
press, button, words, until = M.press, M.button, M.words, N.until


def logged(since):
    with open(LOG) as f:
        f.seek(since)
        return [line.strip()[6:] for line in f if line.startswith("page: ") and ("name:" in line or "mic:" in line)]


def main():
    M.open_panel()
    press(button("^Always listening$"))
    N.check("Always listening waits for the name", until(lambda: "Say “Beluga” when you need me" in words(), 6), words()[:200])
    time.sleep(2.5)
    for voice, text in (("Samantha", "Beluga."), ("Daniel", "Beluga."), ("Tingting", "白鲸。"), ("Tingting", "Beluga.")):
        since = os.path.getsize(LOG)
        say(voice, text)
        woke = until(lambda: re.search(r"I’m here|Yes\?|I’m listening|Go ahead", words()), 7, 0.15)
        N.check("%s says %s" % (voice, text), woke, (logged(since), words()[:160]))
        print("     ", logged(since), flush=True)
        until(lambda: "Say “Beluga” when you need me" in words(), 14, 0.3)          # it goes back to waiting when nothing follows
        time.sleep(0.8)
    since = os.path.getsize(LOG)
    say("Samantha", "It was a nice day, so we went to the park with the kids.")
    time.sleep(5)
    N.check("other talk doesn't wake it", "Say “Beluga” when you need me" in words(), (logged(since), words()[:160]))
    last = K.latest()["id"]
    saying = subprocess.Popen(["say", "-v", "Samantha", "Beluga, what is seven plus eight? Please just tell me the number, and nothing else at all."])
    live = until(lambda: re.search(r"seven|plus|eight|7|8", words()), 9, 0.05)
    still = saying.poll() is None
    saying.wait()
    item = until(lambda: (lambda i: i["id"] != last and i["ok"] is not None and i)(K.latest()), 40, 0.3) or {}
    if item.get("request"):                              # spoken, so the test notes it down itself to take it out of History at the end
        K.ASKED or K.atexit.register(K.forget)
        K.ASKED.add(" ".join(item["request"].split()))
    N.check("the name and a request in one sentence", "15" in item.get("answer", "") or "fifteen" in item.get("answer", "").lower(), str(item)[:250])
    N.check("with the words showing while it's said", live and still, "shown: %s, still talking: %s" % (bool(live), still))


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "8")))
    try:
        main()
    finally:
        press(until(lambda: button("^Tap to talk$"), 4) or None)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

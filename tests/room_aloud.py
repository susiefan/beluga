"""A real room, out loud, in the real app: a TV talks while Beluga works, then a person changes the task, pauses it, goes on and stops it; and a round of
成语接龙 by voice. Uses Calculator and one note. Makes sound; waits until the Mac is idle.

  <Beluga's python> tests/room_aloud.py [tv] [pause] [idiom] [camera]
"""
import os
import re
import subprocess
import sys
import time

import menu as M
import notes as N
import skydive as K

press, button, words, until = M.press, M.button, M.words, N.until
say = lambda voice, text: subprocess.check_call(["say", "-v", voice, text])
running = lambda: (lambda i: i if i["ok"] is None and not i.get("stopped") else None)(K.latest())
ended = lambda first, s=150: until(lambda: (lambda i: i["id"] != first and (i["ok"] is not None or i.get("stopped")) and i)(K.latest()), s, 0.3) or {}


def ears(on):
    if bool(button("^Turn the mic off$")) != on:
        press(button("^Turn the mic off$") if not on else button("^Start (voice session|talking)$"))
    return until(lambda: bool(button("^Turn the mic off$")) == on, 5)


def home():
    if not button("[Mm]inimi"):
        press(M.menu_item("Settings") or None)
        until(lambda: button("^Done$"), 4)
    press(button("^Done$") or None)
    ears(False)


def tv():
    home()
    ears(True)
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Calculator and work these out one after another with its buttons, clearing it in between: 12 times 12, 34 times 2, 56 plus 78, 91 minus 23. "
                                "Then tell me the four results.", "fresh": True})
    until(lambda: running() and K.latest()["id"] != before and (K.latest().get("steps") or 0) >= 2, 40, 0.1)
    mine = K.latest()["id"]
    for voice, text in (("Daniel", "Good evening. Heavy rain is expected along the coast tonight, with more on Sunday."), ("Samantha", "So I told her we should just go to the beach on Friday."),
                        ("Tingting", "今天晚上我们吃什么呀？要不要叫外卖？")):
        if running():
            say(voice, text)
    item = ended(before)
    N.check("a TV and people talking don't change or stop the task", item.get("id") == mine and item.get("ok") and all(n in item["answer"] for n in ("144", "68", "134")), str(item)[:420])
    K.ASKED.add(" ".join((item.get("request") or "").split()))


def pause():
    home()
    before = K.latest()["id"]
    K.post("/api/ask", {"text": "Open Calculator and work these out one after another with its buttons, clearing it in between: 21 times 3, 44 plus 55, 80 minus 17, 15 times 4, 99 minus 9. "
                                "Then tell me the five results.", "fresh": True})
    until(lambda: running() and K.latest()["id"] != before and (K.latest().get("steps") or 0) >= 3, 40, 0.1)
    first = K.latest()["id"]
    K.post("/api/ask", {"text": "pause", "correct": True})
    N.check("“pause” pauses it, without extra buttons", until(lambda: re.search("I’ve paused|Paused", words()), 6, 0.05) and not button("^(Resume|Cancel task)$"), words()[:200])
    time.sleep(1.5)
    N.check("nothing goes on meanwhile", not running(), str(K.latest())[:200])
    K.post("/api/ask", {"text": "resume"})
    item = ended(first)
    N.check("“resume” goes on and finishes it", item.get("ok") and all(n in item["answer"] for n in ("63", "99", "60", "90")), str(item)[:420])
    K.ASKED.add("Continue where you left off.")


def idiom():
    home()
    K.post("/api/ask", {"text": "我们来玩成语接龙", "fresh": True})
    N.check("asking for 成语接龙 opens the game", until(lambda: button("^(不玩了|你先来)$"), 8), words()[:200])
    press(button("^你先来$") or None)
    asked = until(lambda: re.search("用“(.)”", words()), 40)
    N.check("Beluga starts with one and says which character is next", asked, words()[:240])
    ears(True)
    before, heard = words(), None
    for _ in range(4):                                      # it doesn't listen while it reads its own idiom aloud, so say it again if need be
        say("Tingting", "一心一意")                          # very likely a wrong link: it has to say so
        heard = until(lambda: words() != before and re.search("一心一意|接不上|要用|不对|让我想想", words()), 5, 0.05)
        if heard:
            break
    N.check("an idiom said aloud is heard and judged", heard, words()[:260])
    press(button("^不玩了$") or None)
    N.check("不玩了 ends it", until(lambda: re.search("再来一局|下次再玩|完成", words()), 5), words()[:200])
    press(button("^完成$") or None)
    ears(False)


def camera():
    home()
    press(button("^Show Beluga something with the camera$"))
    N.check("the camera button opens the camera", until(lambda: button("^(Take the photo|Take photo|Cancel)$"), 8), words()[:240])
    press(button("^Cancel$") or None)
    N.check("and Cancel closes it, with no photo taken", until(lambda: not button("^(Take the photo|Take photo)$"), 5), words()[:200])


if __name__ == "__main__":
    flag = os.path.expanduser("~/Library/Application Support/Beluga/test-mode")      # words said while a task runs, sent by the test
    made = not os.path.exists(flag)
    open(flag, "a").close()
    try:
        for part in sys.argv[1:] or ["tv", "pause", "idiom", "camera"]:
            K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "60")))
            print("==", part, flush=True)
            found = K.tidy.snapshot()
            {"tv": tv, "pause": pause, "idiom": idiom, "camera": camera}[part]()
            K.tidy.close_new(found)
    finally:
        home()
        if made and os.path.exists(flag):
            os.remove(flag)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

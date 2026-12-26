"""Every item in Beluga's two menus, the small mic button on the minimized pill, and the reminder in long conversations.
Works through Accessibility: no pointer or keyboard. The mic opens for a moment and is closed again.

  <Beluga's python> tests/menu.py
"""
import os
import re
import subprocess
import sys
import threading
import time

import ApplicationServices as AX

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "scripts")]
import notes as N  # noqa: E402
import recorder as R  # noqa: E402
import skydive as K  # noqa: E402

JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
PID = int(subprocess.check_output(["pgrep", "-f", "Beluga/code/scripts/beluga_app.py"]).split()[0])
APP = AX.AXUIElementCreateApplication(PID)
AX.AXUIElementSetMessagingTimeout(APP, 3.0)
attr = R.ax_attr


def name(el):
    return str(attr(el, "AXTitle") or attr(el, "AXDescription") or attr(el, "AXValue") or "")


def every(root, depth=22):
    todo, seen = [(root, 0)], 0
    while todo and seen < 4000:
        el, d = todo.pop(0)
        seen += 1
        yield el
        if d < depth:
            todo += [(c, d + 1) for c in attr(el, "AXChildren") or []]


def panel():
    return next((w for w in attr(APP, "AXWindows") or [] if any(attr(e, "AXRole") == "AXWebArea" for e in every(w, 8))), None)


def words():
    w = panel()
    return " ".join(name(e) for e in every(w) if attr(e, "AXRole") in ("AXStaticText", "AXButton", "AXHeading")) if w is not None else ""


def button(want):
    w = panel()
    return next((e for e in every(w) if attr(e, "AXRole") in ("AXButton", "AXRadioButton") and re.search(want, name(e))), None) if w is not None else None


def press(el):
    """Pressing a menu item can open a dialog that holds up the answer, so don't wait for it."""
    if el is None:
        return False
    threading.Thread(target=AX.AXUIElementPerformAction, args=(el, "AXPress"), daemon=True).start()
    time.sleep(0.5)
    return True


def menu_item(title):
    """The items of the menu-bar menu exist only while it's open."""
    bar = attr(APP, "AXExtrasMenuBar")
    top = next((e for e in every(bar, 2) if attr(e, "AXRole") == "AXMenuBarItem"), None) if bar is not None else None
    if not press(top):
        return None
    return N.until(lambda: next((e for e in every(bar, 5) if attr(e, "AXRole") == "AXMenuItem" and name(e).startswith(title)), None), 3)


def dialog():
    return next((w for w in attr(APP, "AXWindows") or [] if not any(attr(e, "AXRole") == "AXWebArea" for e in every(w, 8))), None)


def close(w):
    ok = next((e for e in every(w, 5) if attr(e, "AXRole") == "AXButton" and name(e) == "OK"), None)
    press(ok if ok is not None else attr(w, "AXCloseButton"))


def open_panel():
    """From the small pill, or an old result, to the home screen."""
    if not button("[Mm]inimi"):
        press(menu_item("Settings") or None)
        N.until(lambda: button("^Done$"), 4)
    press(button("^Done$"))


def header(title):
    """Open the menu behind Beluga's name and choose an item."""
    w = panel()
    brand = next((e for e in every(w) if attr(e, "AXRole") in ("AXImage", "AXStaticText", "AXButton", "AXGroup") and name(e) == "Beluga"), None)
    if brand is None:
        return False
    press(brand)
    item = N.until(lambda: next((e for e in every(APP, 6) if attr(e, "AXRole") == "AXMenuItem" and name(e).startswith(title)), None), 3)
    return press(item) if item else False


def main():
    press(button("[Mm]inimi"))                        # Settings must also open from the small pill
    item = menu_item("Settings")
    N.check("the menu bar has Beluga's menu", item)
    press(item or None)
    N.check("Settings shows the permissions", N.until(lambda: re.search(r"[Pp]ermission", words()), 4), words()[:120])
    press(button("^Done$"))
    for title, want in (("About", "Beluga"), ("Check for Updates", "up to date|update is ready|Updating Beluga")):
        press(menu_item(title) or None)
        w = N.until(dialog, 5)
        N.check(title + " opens its window", w and re.search(want, " ".join(name(e) for e in every(w, 5))))
        if w:
            close(w)
            N.check(title + " closes again", N.until(lambda: dialog() is None, 4))
    press(menu_item("Hide Beluga") or None)
    N.check("Hide Beluga hides it", N.until(lambda: panel() is None, 4))
    press(menu_item("Show or Hide") or None)
    N.check("Show or Hide brings it back", N.until(lambda: panel() is not None, 4))

    for title, want, leave in (("Workflows", "Start one again", "^Back$"), ("Teach Beluga", "What should I learn", "^Cancel$")):
        opened = header(title)
        N.check(title + " opens from Beluga's name", opened and N.until(lambda: want in words(), 4), words()[:120])
        press(button(leave))
    N.check("the mic is off after cancelling a lesson", N.until(lambda: "Mic on" not in words(), 4), words()[:160])
    on = lambda: str(attr(button("^Always listening$"), "AXValue")) in ("1", "True")
    was = on()
    header("Always Listening")
    N.check("Always Listening switches from the menu", N.until(lambda: on() != was, 4))
    header("Always Listening")
    N.check("and switches back", N.until(lambda: on() == was, 4))

    press(button("[Mm]inimi"))
    mic = N.until(lambda: button("Start voice session|Start talking"), 4)
    N.check("the minimized pill has a mic button", mic)
    press(mic)
    N.check("clicking it starts listening", N.until(lambda: button("Turn the mic off"), 6), words()[:160])
    press(button("Turn the mic off"))
    N.check("and clicking it again turns it off", N.until(lambda: button("Turn the mic off") is None, 5), words()[:160])

    open_panel()                                      # leave it open, as it was
    js = open(os.path.join(os.path.dirname(HERE), "app", "beluga.js")).read()
    made = re.search(r"let sessionTasks = 0;[^\n]*\n  function longSession\(\) \{.*?\n  \}", js, re.S).group(0)
    out = subprocess.run([JSC, "-e", "let session = 'a';" + made + "; var r = []; for (var i = 1; i <= 31; i++) if (longSession()) r.push(i); print(r.join());"],
                         stdout=subprocess.PIPE).stdout.decode().strip()
    N.check("the reminder comes at 15 and 30 tasks, and not between", out == "15,30", out)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    return not all(N.results)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "20")))
    sys.exit(main())

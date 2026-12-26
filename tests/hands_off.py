"""Hands-off mode in the running Beluga app: does the work get done without your pointer, keyboard or front app?

  <Beluga's python> tests/hands_off.py

Beluga marks every pointer and key event it makes. This test listens for those marks, so it works even while someone is
using the Mac. If nobody is, it also wiggles the pointer, which would normally make Beluga pause.
"""
import os
import sys
import threading
import time

import AppKit
import Quartz

os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "scripts")]
import notes as N  # noqa: E402
import skydive as K  # noqa: E402

marked = []


def listen():
    kinds = (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown, Quartz.kCGEventKeyDown,
             Quartz.kCGEventScrollWheel, Quartz.kCGEventLeftMouseDragged)

    def seen(proxy, kind, event, _):
        if Quartz.CGEventGetIntegerValueField(event, Quartz.kCGEventSourceUserData) == 0xBE1:
            marked.append(kind)
        return event
    tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap, Quartz.kCGEventTapOptionListenOnly,
                                  sum(Quartz.CGEventMaskBit(k) for k in kinds), seen, None)
    assert tap, "this shell may not listen for events"
    loop = Quartz.CFRunLoopGetCurrent()
    Quartz.CFRunLoopAddSource(loop, Quartz.CFMachPortCreateRunLoopSource(None, tap, 0), Quartz.kCFRunLoopCommonModes)
    Quartz.CGEventTapEnable(tap, True)
    Quartz.CFRunLoopRun()


def wiggle(stop):
    at = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    n = 0
    while not stop.is_set():
        n += 1
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(
            None, Quartz.kCGEventMouseMoved, (at.x + (n % 12) * 8 - 44, at.y), 0))
        time.sleep(0.1)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, at, 0))


def ask(name, text, app, done):
    marked[:] = []
    for f in AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.finder"):      # you're somewhere else, not in the app it works in
        f.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
    N.until(lambda: (AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.05)), AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier() == "com.apple.finder")[1], 4, 0.05)
    fronts, stop = set(), threading.Event()
    front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier()
    alone = K.idle() > 20
    if alone:
        threading.Thread(target=wiggle, args=(stop,), daemon=True).start()
    before = K.latest()["id"]
    K.post("/api/ask", {"text": text, "fresh": True})

    def finished():
        fronts.add(AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier())
        i = K.latest()
        return i if i["id"] != before and (i["ok"] is not None or i.get("stopped")) else None
    AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.1))
    item = N.until(finished, 180, 0.3) or {}
    stop.set()
    N.check(name + ": done", item.get("ok") and done(), "%s steps, %s s: %s" % (item.get("steps"), item.get("seconds"), item.get("answer")))
    N.check(name + ": none of your pointer or keys used", not marked, "%d events" % len(marked))
    N.check(name + ": your front app didn't change", fronts == {front}, "%s, was %s" % (sorted(fronts), front))
    if alone:
        N.check(name + ": moving the mouse didn't pause it", not item.get("stopped"))


def calculator():
    for a in AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.calculator"):
        el = N.N.AX.AXUIElementCreateApplication(a.processIdentifier())
        todo = list(N.N.attr(el, "AXWindows") or [])
        while todo:
            e = todo.pop(0)
            if N.N.attr(e, "AXRole") == "AXStaticText" and "56" in str(N.N.attr(e, "AXValue") or ""):
                return True
            todo += N.N.attr(e, "AXChildren") or []
    return False


if __name__ == "__main__":
    threading.Thread(target=listen, daemon=True).start()
    time.sleep(0.3)
    ask("note", "I'll be moving my mouse around, so don't take control of my cursor. Make a new note that says: hands off works 你好",
        ("Notes", "com.apple.Notes"), lambda: "hands off works 你好" in N.shown())
    ask("calculator", "Without touching my mouse, work out 7 times 8 in the Calculator app.",
        ("Calculator", "com.apple.calculator"), calculator)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

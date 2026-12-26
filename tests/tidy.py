"""Leaves the Mac as a test found it: closes the windows, browser tabs and apps that appeared during the test.

    before = tidy.snapshot()
    ... the test ...
    tidy.close_new(before)

Works through Accessibility, so it never takes the pointer or keyboard. Anything that was open before stays open.
"""
import os
import sys
import time

import AppKit
import ApplicationServices as AX

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import recorder as R  # noqa: E402

LEAVE = {"com.anthropic.claudefordesktop", "dev.beluga.preview", "com.apple.Notes"}      # Notes has one window for all notes
attr = R.ax_attr


def apps():
    AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.05))
    return {a.processIdentifier(): a for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications()
            if a.activationPolicy() == 0 and a.bundleIdentifier() not in LEAVE}


def windows(pid):
    return [w for w in attr(AX.AXUIElementCreateApplication(pid), "AXWindows") or [] if attr(w, "AXRole") == "AXWindow"]


def find(el, want, depth=9, skip=("AXWebArea",)):
    todo, seen = [(el, 0)], 0
    while todo and seen < 2000:
        e, d = todo.pop(0)
        seen += 1
        if want(e):
            return e
        if d < depth and attr(e, "AXRole") not in skip:
            todo += [(c, d + 1) for c in attr(e, "AXChildren") or []]
    return None


def tabs(window):
    group = find(window, lambda e: attr(e, "AXRole") == "AXTabGroup")
    return [t for t in (attr(group, "AXChildren") or []) if attr(t, "AXRole") == "AXRadioButton"] if group is not None else []


def title(el):
    return str(attr(el, "AXTitle") or attr(el, "AXDescription") or "")


def press(el):
    return el is not None and AX.AXUIElementPerformAction(el, "AXPress") == 0


def snapshot():
    running = apps()
    return {"apps": set(running), "windows": [w for p in running for w in windows(p)],
            "tabs": [t for p, a in running.items() if a.bundleIdentifier() == "com.google.Chrome" for w in windows(p) for t in tabs(w)]}


def close_tab(tab):
    """Only the selected tab has a close button, so select it first."""
    name = title(tab)
    press(tab)
    end = time.time() + 3
    while time.time() < end:
        button = next((c for c in attr(tab, "AXChildren") or [] if attr(c, "AXRole") == "AXButton"), None)
        if button is not None:
            return name if press(button) else None
        time.sleep(0.1)
    return None


def close_window(window, discard=False):
    """discard: throw away an unsaved document. Only for a window the test itself made."""
    name = title(window) or "untitled window"
    if not press(attr(window, "AXCloseButton")):
        return None
    end = time.time() + 2.5
    while time.time() < end:
        time.sleep(0.15)
        sheet = next((c for c in attr(window, "AXChildren") or [] if attr(c, "AXRole") == "AXSheet"), None)
        if sheet is not None:
            no = find(sheet, lambda e: attr(e, "AXRole") == "AXButton" and (attr(e, "AXIdentifier") == "DontSaveButton" or
                                                                           title(e) in ("Delete", "Don’t Save", "Don't Save")))
            if not discard or not press(no):
                press(find(sheet, lambda e: attr(e, "AXRole") == "AXButton" and title(e) == "Cancel"))
                return None
        elif attr(window, "AXRole") is None:
            return name
    return name if attr(window, "AXRole") is None else None


def close_new(before):
    closed = []
    for pid, app in apps().items():
        if app.bundleIdentifier() == "com.google.Chrome":
            for w in windows(pid):
                if w in before["windows"]:
                    closed += [close_tab(t) for t in tabs(w) if t not in before["tabs"]]
        for w in windows(pid):
            if w not in before["windows"]:
                closed.append(close_window(w, discard=True))
        if pid not in before["apps"]:                # the test started this app, so the test quits it
            app.terminate()
            end = time.time() + 3
            while time.time() < end and not app.isTerminated():
                AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.1))
            if not app.isTerminated():               # a setup dialog can refuse a polite quit
                app.forceTerminate()
            closed.append(app.localizedName())
    return [c for c in closed if c]

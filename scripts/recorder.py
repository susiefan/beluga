#!/usr/bin/env python3
"""Beluga demo recorder.

Records one human demonstration of a task so Beluga can learn it:
for every click, drag, scroll, typed text and shortcut it saves
  - a screenshot taken at the moment of the action ("before")
  - a screenshot shortly after it ("after")
  - where the pointer was, in screen points, screenshot pixels and 0-1000 units
  - the control under the pointer as macOS Accessibility reports it
    (role, label, frame, app, window)

Everything stays on this Mac under memory/demos/ (never committed).

Controls while recording:
  Ctrl+Option+Cmd+P   pause / resume (use it before sign-in or payment screens)
  Ctrl+Option+Cmd+S   stop and save
  Ctrl+C in Terminal  stop and save

Privacy: typing into password fields is stored as [redacted], text-field
contents are never stored, and nothing is recorded while paused.

Needs macOS permissions for the app that launches it (Terminal):
Accessibility, Input Monitoring and Screen Recording.
"""

import argparse
import datetime
import json
import os
import platform
import queue
import re
import subprocess
import sys
import threading
import time

import AppKit
import ApplicationServices as AX
import Quartz
from Foundation import NSURL

VERSION = "0.1.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "memory", "demos")

AFTER_DELAY = 0.8        # seconds after an action to grab the "after" frame
TYPE_IDLE = 1.5          # seconds of no typing that ends a text step
SCROLL_IDLE = 1.0        # seconds of no scrolling that ends a scroll step
DRAG_MIN = 6.0           # points the pointer must move to count as a drag

CTRL = Quartz.kCGEventFlagMaskControl
ALT = Quartz.kCGEventFlagMaskAlternate
CMD = Quartz.kCGEventFlagMaskCommand
SHIFT = Quartz.kCGEventFlagMaskShift
CONTROL_COMBO = CTRL | ALT | CMD
KEY_P, KEY_S = 35, 1

SPECIAL_KEYS = {
    36: "return", 76: "enter", 48: "tab", 51: "delete", 53: "escape",
    117: "forward_delete", 123: "left", 124: "right", 125: "down", 126: "up",
    115: "home", 119: "end", 116: "page_up", 121: "page_down",
    122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6",
    98: "f7", 100: "f8", 101: "f9", 109: "f10", 103: "f11", 111: "f12",
}
# Roles whose AXValue is safe and useful to keep (labels, not user content).
VALUE_ROLES = {"AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton",
               "AXMenuItem", "AXMenuBarItem", "AXMenuButton", "AXStaticText",
               "AXTab", "AXLink", "AXDisclosureTriangle", "AXSlider",
               "AXIncrementor", "AXCell", "AXImage"}
TEXT_ROLES = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"}
CHROMIUM_HINTS = ("com.google.chrome", "com.microsoft.edgemac", "com.brave.browser",
                  "org.chromium", "com.github.electron", "com.tinyspeck.slackmacgap")
# Apps that launch the recorder; their clicks and keys are not part of the demo.
TERMINALS = {"com.apple.Terminal", "com.googlecode.iterm2", "com.anthropic.claudefordesktop"}


def macos_version():
    try:
        return subprocess.check_output(["sw_vers", "-productVersion"]).decode().strip()
    except Exception:
        return platform.mac_ver()[0]


def chime(name):
    path = "/System/Library/Sounds/%s.aiff" % name
    if os.path.exists(path):
        subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- screen ---

def display_at(x, y):
    err, ids, count = Quartz.CGGetDisplaysWithPoint(Quartz.CGPointMake(x, y), 4, None, None)
    if err == 0 and count:
        return ids[0]
    return Quartz.CGMainDisplayID()


def display_info(did):
    b = Quartz.CGDisplayBounds(did)
    return {"id": int(did), "x": b.origin.x, "y": b.origin.y,
            "w": b.size.width, "h": b.size.height}


def grab(did):
    """Snapshot of one display, taken now. Encoding happens later on a worker."""
    return Quartz.CGDisplayCreateImage(did)


def scale_image(img, w, h):
    cs = Quartz.CGColorSpaceCreateDeviceRGB()
    ctx = Quartz.CGBitmapContextCreate(None, int(w), int(h), 8, 0, cs,
                                       Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextSetInterpolationQuality(ctx, Quartz.kCGInterpolationHigh)
    Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, w, h), img)
    return Quartz.CGBitmapContextCreateImage(ctx)


def write_jpeg(img, path, quality=0.85):
    url = NSURL.fileURLWithPath_(path)
    dest = Quartz.CGImageDestinationCreateWithURL(url, "public.jpeg", 1, None)
    Quartz.CGImageDestinationAddImage(
        dest, img, {Quartz.kCGImageDestinationLossyCompressionQuality: quality})
    if not Quartz.CGImageDestinationFinalize(dest):
        raise IOError("could not write " + path)


# macOS 10.15+ permission checks. Older PyObjC releases do not wrap them, so load
# them from CoreGraphics directly.
_CG = {}
try:
    import objc
    from Foundation import NSBundle
    objc.loadBundleFunctions(NSBundle.bundleWithIdentifier_("com.apple.CoreGraphics"), _CG, [
        ("CGPreflightListenEventAccess", b"Z"), ("CGRequestListenEventAccess", b"Z"),
        ("CGPreflightScreenCaptureAccess", b"Z"), ("CGRequestScreenCaptureAccess", b"Z")])
except Exception:
    pass


def cg_permission(name, request=False):
    fn = _CG.get(("CGRequest" if request else "CGPreflight") + name)
    return bool(fn()) if fn else None


# --------------------------------------------------------- accessibility ---

SYSTEM = AX.AXUIElementCreateSystemWide()
if hasattr(AX, "AXUIElementSetMessagingTimeout"):
    AX.AXUIElementSetMessagingTimeout(SYSTEM, 0.5)


def ax_attr(el, name):
    try:
        err, value = AX.AXUIElementCopyAttributeValue(el, name, None)
    except Exception:
        return None
    return value if err == 0 else None


_AXVALUE_NUM = r"(-?[0-9.]+(?:e[-+]?[0-9]+)?)"


def ax_pair(value, a, b):
    """Read the two numbers out of an AXValue (a point or a size).

    PyObjC 5 wraps AXValueGetValue with the wrong signature and it segfaults, so
    parse the value's description instead, e.g.
    "<AXValue 0x7f...> {value = x:12.000000 y:34.000000 type = kAXValueCGPointType}".
    """
    if value is None:
        return None
    m = re.search(a + ":" + _AXVALUE_NUM + r"\s+" + b + ":" + _AXVALUE_NUM, str(value))
    return (float(m.group(1)), float(m.group(2))) if m else None


def ax_frame(el):
    pos = ax_pair(ax_attr(el, "AXPosition"), "x", "y")
    size = ax_pair(ax_attr(el, "AXSize"), "w", "h")
    if pos is None or size is None:
        return None
    return [round(pos[0], 1), round(pos[1], 1), round(size[0], 1), round(size[1], 1)]


def text(v, limit=120):
    if v is None:
        return None
    try:
        s = str(v).strip()
    except Exception:
        return None
    if not s:
        return None
    return s if len(s) <= limit else s[:limit] + "…"


def child_label(el, depth=0):
    """A button often carries its words on a child text or image."""
    if depth > 2:
        return None
    for child in (ax_attr(el, "AXChildren") or [])[:8]:
        role = ax_attr(child, "AXRole")
        for name in ("AXTitle", "AXDescription") + (("AXValue",) if role == "AXStaticText" else ()):
            s = text(ax_attr(child, name))
            if s:
                return s
        s = child_label(child, depth + 1)
        if s:
            return s
    return None


def describe(el):
    role = text(ax_attr(el, "AXRole"))
    info = {
        "role": role,
        "subrole": text(ax_attr(el, "AXSubrole")),
        "role_description": text(ax_attr(el, "AXRoleDescription")),
        "title": text(ax_attr(el, "AXTitle")),
        "description": text(ax_attr(el, "AXDescription")),
        "help": text(ax_attr(el, "AXHelp")),
        "identifier": text(ax_attr(el, "AXIdentifier")),
        "frame": ax_frame(el),
    }
    if role in VALUE_ROLES:
        info["value"] = text(ax_attr(el, "AXValue"))
    elif role in TEXT_ROLES:
        value = ax_attr(el, "AXValue")
        info["value_length"] = len(str(value)) if value is not None else 0
        info["placeholder"] = text(ax_attr(el, "AXPlaceholderValue"))
    info["label"] = (info["title"] or info["description"] or info.get("value")
                     or info.get("placeholder") or child_label(el) or info["help"])
    return {k: v for k, v in info.items() if v is not None}


def ancestry(el, levels=4):
    path, cur = [], ax_attr(el, "AXParent")
    while cur is not None and len(path) < levels:
        role = text(ax_attr(cur, "AXRole"))
        if role in ("AXApplication",):
            break
        label = text(ax_attr(cur, "AXTitle")) or text(ax_attr(cur, "AXDescription"))
        path.append({"role": role, "label": label} if label else {"role": role})
        cur = ax_attr(cur, "AXParent")
    return path


def app_for_pid(pid):
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return {"pid": pid}
    return {"name": app.localizedName(), "bundle": app.bundleIdentifier(), "pid": pid}


def element_context(el):
    if el is None:
        return None, None, None
    try:
        err, pid = AX.AXUIElementGetPid(el, None)
    except Exception:
        err, pid = 1, None
    app = app_for_pid(pid) if err == 0 else None
    window = ax_attr(el, "AXWindow")
    title = text(ax_attr(window, "AXTitle")) if window is not None else None
    return app, title, describe(el)


def element_at(x, y):
    try:
        err, el = AX.AXUIElementCopyElementAtPosition(SYSTEM, x, y, None)
    except Exception:
        return None
    return el if err == 0 else None


def focused_element():
    return ax_attr(SYSTEM, "AXFocusedUIElement")


def focus_now():
    """The focused control while recording. Asks the front app itself when the system-wide answer is missing (Chrome)."""
    el = focused_element()
    app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication() if el is None else None
    return el if app is None else ax_attr(AX.AXUIElementCreateApplication(app.processIdentifier()), "AXFocusedUIElement")


def secret_typing():
    """macOS says a password field is in use somewhere."""
    return bool((Quartz.CGSessionCopyCurrentDictionary() or {}).get("kCGSSessionSecureInputPID"))


_chromium_enabled = set()


def expose_web_controls(app):
    """Chrome and Electron apps hide page controls from Accessibility until asked."""
    if not app or not app.get("bundle") or app["pid"] in _chromium_enabled:
        return False
    if not app["bundle"].lower().startswith(CHROMIUM_HINTS):
        return False
    _chromium_enabled.add(app["pid"])
    try:
        AX.AXUIElementSetAttributeValue(AX.AXUIElementCreateApplication(app["pid"]),
                                        "AXManualAccessibility", True)
    except Exception:
        pass
    return True


def enable_web_controls_everywhere():
    for app in AppKit.NSWorkspace.sharedWorkspace().runningApplications():
        bundle = app.bundleIdentifier() or ""
        if bundle.lower().startswith(CHROMIUM_HINTS):
            expose_web_controls({"bundle": bundle, "pid": app.processIdentifier()})


# --------------------------------------------------------------- recorder ---

class Recorder(object):
    def __init__(self, out_dir, task, description, full_res, ignore_terminal):
        self.dir = out_dir
        self.frames = os.path.join(out_dir, "frames")
        os.makedirs(self.frames)
        self.full_res = full_res
        self.ignore_terminal = ignore_terminal
        self.started = time.time()
        self.meta = {
            "recorder": VERSION, "task": task, "description": description,
            "started_at": datetime.datetime.now().astimezone().isoformat(),
            "macos": macos_version(), "machine": platform.machine(),
            "displays": [], "pauses": [], "frame_scale": "full" if full_res else "points",
        }
        self.steps_path = os.path.join(out_dir, "steps.jsonl")
        self.steps_file = open(self.steps_path, "a")
        self.count = 0
        self.open = None          # step waiting for its "after" frame
        self.typing = None        # text step being collected
        self.drag = None          # mouse-down waiting for mouse-up
        self.paused = False
        self.running = True
        self.jobs = queue.Queue()
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()
        seen = set()
        err, ids, n = Quartz.CGGetActiveDisplayList(8, None, None)
        for did in (ids[:n] if err == 0 else []):
            if did not in seen:
                seen.add(did)
                info = display_info(did)
                img = grab(did)
                if img is not None:
                    info["pixels"] = [Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)]
                    info["scale"] = round(info["pixels"][0] / info["w"], 3)
                self.meta["displays"].append(info)
        self._save_meta()

    # -- files ---------------------------------------------------------------
    def _save_meta(self):
        with open(os.path.join(self.dir, "demo.json"), "w") as f:
            json.dump(self.meta, f, indent=2)

    def _work(self):
        while True:
            job = self.jobs.get()
            if job is None:
                return
            img, path, did = job
            try:
                if not self.full_res:
                    b = Quartz.CGDisplayBounds(did)
                    if Quartz.CGImageGetWidth(img) != int(b.size.width):
                        img = scale_image(img, b.size.width, b.size.height)
                write_jpeg(img, os.path.join(self.dir, path))
            except Exception as e:
                print("  ! frame not saved (%s): %s" % (path, e), file=sys.stderr)

    def _frame(self, did, suffix):
        img = grab(did)
        if img is None:
            return None
        path = "frames/%04d-%s.jpg" % (self.count, suffix)
        self.jobs.put((img, path, did))
        return path

    # -- steps ---------------------------------------------------------------
    def _new_step(self, action, x, y, el=None, extra=None):
        self._finish_open(next_before=None)
        self.count += 1
        did = display_at(x, y)
        d = display_info(did)
        step = {"i": self.count, "t": round(time.time() - self.started, 3), "action": action,
                "point": [round(x, 1), round(y, 1)],
                "point_norm": [round((x - d["x"]) / d["w"] * 1000), round((y - d["y"]) / d["h"] * 1000)],
                "display": int(did)}
        step["before"] = self._frame(did, "before")
        app, window, element = element_context(el)
        if expose_web_controls(app) and element and element.get("role") in (None, "AXGroup", "AXWebArea"):
            time.sleep(0.15)  # give Chrome a moment to build its page tree, then ask again
            el = element_at(x, y) or el
            app, window, element = element_context(el)
        if element and element.get("frame"):
            fx, fy, fw, fh = element["frame"]
            element["frame_norm"] = [round((fx - d["x"]) / d["w"] * 1000), round((fy - d["y"]) / d["h"] * 1000),
                                     round(fw / d["w"] * 1000), round(fh / d["h"] * 1000)]
        step.update({"app": app, "window": window, "element": element})
        if el is not None:
            step["context"] = ancestry(el)
        if extra:
            step.update(extra)
        self.open = step
        self.open_deadline = time.time() + AFTER_DELAY
        return step

    def _finish_open(self, next_before):
        """Close the waiting step. Its "after" frame is a fresh capture, or, if the
        next action already started, that action's "before" frame."""
        step = self.open
        if step is None:
            return
        self.open = None
        if step["action"] == "type" and self.typing is step:
            self.typing = None
        if "after" not in step:
            step["after"] = next_before or self._frame(step["display"], "after")
        self.steps_file.write(json.dumps(step, ensure_ascii=False) + "\n")
        self.steps_file.flush()
        print("  %3d  %s" % (step["i"], summary(step)))

    def tick(self):
        now = time.time()
        if self.open is None:
            return
        if self.open["action"] == "type":
            if now - self.typing_last >= TYPE_IDLE:
                self._finish_open(None)
        elif self.open["action"] == "scroll":
            if now - self.scroll_last >= SCROLL_IDLE:
                self._finish_open(None)
        elif self.drag is None and now >= self.open_deadline:
            self._finish_open(None)

    def _skip(self, app):
        if app and os.environ.get("BELUGA_APP_PID") and str(app.get("pid")) == os.environ["BELUGA_APP_PID"]:
            return True  # Beluga's own panel is not part of the demo
        return self.ignore_terminal and app and app.get("bundle") in TERMINALS

    # -- event handlers ------------------------------------------------------
    def mouse_down(self, event, button):
        loc = Quartz.CGEventGetLocation(event)
        clicks = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGMouseEventClickState)
        if (clicks >= 2 and self.open is not None and self.open["action"] in ("click", "double_click")
                and abs(self.open["point"][0] - loc.x) < 5 and abs(self.open["point"][1] - loc.y) < 5):
            self.open["action"] = "double_click" if clicks == 2 else "triple_click"
            self.open["clicks"] = int(clicks)
            self.open_deadline = time.time() + AFTER_DELAY
            return
        el = element_at(loc.x, loc.y)
        app = element_context(el)[0] if el is not None else None
        if self._skip(app):
            return
        flags = Quartz.CGEventGetFlags(event)
        extra = {"button": button}
        mods = modifier_names(flags)
        if mods:
            extra["modifiers"] = mods
        self._new_step("click" if button == "left" else button + "_click", loc.x, loc.y, el, extra)
        if button == "left":
            self.drag = (loc.x, loc.y)

    def mouse_up(self, event):
        if self.drag is None or self.open is None:
            self.drag = None
            return
        loc = Quartz.CGEventGetLocation(event)
        sx, sy = self.drag
        self.drag = None
        if abs(loc.x - sx) >= DRAG_MIN or abs(loc.y - sy) >= DRAG_MIN:
            d = display_info(self.open["display"])
            self.open["action"] = "drag"
            self.open["end_point"] = [round(loc.x, 1), round(loc.y, 1)]
            self.open["end_point_norm"] = [round((loc.x - d["x"]) / d["w"] * 1000),
                                           round((loc.y - d["y"]) / d["h"] * 1000)]
            self.open_deadline = time.time() + AFTER_DELAY

    def scroll(self, event):
        loc = Quartz.CGEventGetLocation(event)
        dy = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGScrollWheelEventPointDeltaAxis1)
        dx = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGScrollWheelEventPointDeltaAxis2)
        if self.open is not None and self.open["action"] == "scroll":
            self.open["delta"][0] += int(dx)
            self.open["delta"][1] += int(dy)
            self.scroll_last = time.time()
            return
        el = element_at(loc.x, loc.y)
        app = element_context(el)[0] if el is not None else None
        if self._skip(app):
            return
        self._new_step("scroll", loc.x, loc.y, el, {"delta": [int(dx), int(dy)]})
        self.scroll_last = time.time()

    def key_down(self, event):
        flags = Quartz.CGEventGetFlags(event)
        code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
        if flags & CONTROL_COMBO == CONTROL_COMBO and code in (KEY_P, KEY_S):
            return "pause" if code == KEY_P else "stop"
        ns = AppKit.NSEvent.eventWithCGEvent_(event)
        chars = ns.characters() if ns is not None else ""
        base = ns.charactersIgnoringModifiers() if ns is not None else ""
        focus = focus_now()
        loc = Quartz.CGEventGetLocation(event)
        hotkey = flags & (CMD | CTRL)
        special = SPECIAL_KEYS.get(code)

        if not hotkey and not special and chars and chars.isprintable():
            if self.typing is not None and self.open is self.typing:
                self.typing["text"] += "" if self.typing.get("secure") else chars
                self.typing_last = time.time()
                return None
            app = element_context(focus)[0] if focus is not None else None
            if self._skip(app):
                return None
            point = element_point(focus) or (loc.x, loc.y)
            step = self._new_step("type", point[0], point[1], focus)
            role = (step.get("element") or {}).get("role")
            subrole = (step.get("element") or {}).get("subrole")
            secure = "Secure" in (role or "") or "Secure" in (subrole or "") or secret_typing()
            step["secure"] = secure
            step["text"] = "[redacted]" if secure else chars
            self.typing = step
            self.typing_last = time.time()
            return None

        if special == "delete" and self.typing is not None and self.open is self.typing:
            if not self.typing.get("secure"):
                self.typing["text"] = self.typing["text"][:-1]
            self.typing_last = time.time()
            return None

        app = element_context(focus)[0] if focus is not None else None
        if self._skip(app):
            return None
        name = special or (base or "").lower() or "key%d" % code
        mods = modifier_names(flags)
        point = element_point(focus) or (loc.x, loc.y)
        self._new_step("hotkey" if hotkey else "key", point[0], point[1], focus,
                       {"key": "+".join(mods + [name]) if mods else name})
        return None

    def pause(self):
        self._finish_open(None)
        self.paused = not self.paused
        t = round(time.time() - self.started, 3)
        if self.paused:
            self.meta["pauses"].append({"from": t})
            chime("Bottle")
            print("  ‖  paused. Nothing is recorded. Ctrl+Option+Cmd+P resumes.")
        else:
            self.meta["pauses"][-1]["to"] = t
            chime("Pop")
            print("  ▶  recording again")
        self._save_meta()

    def finish(self):
        self._finish_open(None)
        self.jobs.put(None)
        self.worker.join(timeout=30)
        self.steps_file.close()
        self.meta["ended_at"] = datetime.datetime.now().astimezone().isoformat()
        self.meta["steps"] = self.count
        if self.paused and self.meta["pauses"] and "to" not in self.meta["pauses"][-1]:
            self.meta["pauses"][-1]["to"] = round(time.time() - self.started, 3)
        self._save_meta()


def element_point(el):
    if el is None:
        return None
    f = ax_frame(el)
    if not f:
        return None
    return (f[0] + f[2] / 2.0, f[1] + f[3] / 2.0)


def modifier_names(flags):
    names = []
    if flags & CTRL:
        names.append("ctrl")
    if flags & ALT:
        names.append("option")
    if flags & SHIFT:
        names.append("shift")
    if flags & CMD:
        names.append("cmd")
    return names


def summary(step):
    el = step.get("element") or {}
    target = el.get("label") or el.get("role_description") or el.get("role") or "unlabeled spot"
    app = (step.get("app") or {}).get("name") or "?"
    a = step["action"]
    if a == "type":
        return "type %r into %s · %s" % (step.get("text", ""), target, app)
    if a in ("key", "hotkey"):
        return "%s %s · %s" % (a, step.get("key"), app)
    if a == "scroll":
        return "scroll %s over %s · %s" % (step.get("delta"), target, app)
    if a == "drag":
        return "drag from %s to %s · %s" % (target, step.get("end_point"), app)
    return "%s %s (%s) · %s" % (a.replace("_", " "), target, el.get("role", "?"), app)


# ----------------------------------------------------------------- viewer ---

VIEWER = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Demo · __TITLE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--ink:#1d2433;--soft:#5d6880;--line:#dfe5f0;--bg:#f6f8fc;--accent:#5b7fe0;--warn:#c2571a}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,BlinkMacSystemFont,"Helvetica Neue",sans-serif;color:var(--ink);background:var(--bg)}
header{padding:18px 24px;border-bottom:1px solid var(--line);background:#fff;position:sticky;top:0;z-index:2}
h1{font-size:18px;margin:0 0 4px}header p{margin:0;color:var(--soft)}
.wrap{display:grid;grid-template-columns:340px 1fr;height:calc(100vh - 74px)}
ol{list-style:none;margin:0;padding:8px;overflow:auto;border-right:1px solid var(--line);background:#fff}
li{padding:8px 10px;border-radius:8px;cursor:pointer;display:grid;grid-template-columns:30px 1fr;gap:4px}
li:hover{background:#eef2fb}li.on{background:#e3eafc}
li .n{color:var(--soft);font-variant-numeric:tabular-nums}li .a{font-weight:600}li .s{grid-column:2;color:var(--soft);font-size:12px}
li.nolabel .a::after{content:" · no label";color:var(--warn);font-weight:500}
main{overflow:auto;padding:18px 24px}
.tabs{display:flex;gap:6px;margin-bottom:10px}.tabs button{border:1px solid var(--line);background:#fff;border-radius:7px;padding:5px 12px;cursor:pointer;font:inherit}
.tabs button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.shot{position:relative;display:inline-block;max-width:100%;border:1px solid var(--line);border-radius:6px;overflow:hidden;background:#000}
.shot img{display:block;max-width:100%;height:auto}
.box{position:absolute;border:2px solid #ffb020;border-radius:4px;box-shadow:0 0 0 2000px rgba(0,0,0,.12);pointer-events:none}
.dot{position:absolute;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;border:3px solid #ff2d55;background:rgba(255,45,85,.25);pointer-events:none}
.dot.end{border-color:#2d9cff;background:rgba(45,156,255,.25)}
dl{display:grid;grid-template-columns:120px 1fr;gap:4px 12px;margin:14px 0 0;max-width:900px}dt{color:var(--soft)}dd{margin:0;word-break:break-word}
.hint{color:var(--soft);margin-top:12px;font-size:12px}
@media(max-width:900px){.wrap{grid-template-columns:1fr;height:auto}ol{max-height:32vh;border-right:0;border-bottom:1px solid var(--line)}}
</style></head><body>
<header><h1>__TITLE__</h1><p id="meta"></p></header>
<div class="wrap"><ol id="list"></ol><main id="view"></main></div>
<script>
const META=__META__;
const STEPS=__STEPS__;
const $=id=>document.getElementById(id);
let cur=0, side="before";
const esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function label(s){const e=s.element||{};return e.label||e.role_description||e.role||"unlabeled spot"}
function line(s){
  if(s.action==="type")return `Type “${s.text||""}”`;
  if(s.action==="key"||s.action==="hotkey")return `Press ${s.key}`;
  if(s.action==="scroll")return `Scroll ${s.delta[1]<0?"down":"up"} over ${label(s)}`;
  if(s.action==="drag")return `Drag from ${label(s)}`;
  return `${s.action.replace("_"," ").replace(/^./,c=>c.toUpperCase())} ${label(s)}`;
}
$("meta").textContent=`${STEPS.length} steps · recorded ${META.started_at||""} · macOS ${META.macos||""}`+(META.description?` · ${META.description}`:"");
$("list").innerHTML=STEPS.map((s,i)=>`<li data-i="${i}" class="${(s.element||{}).label?"":"nolabel"}"><span class="n">${s.i}</span><span class="a">${esc(line(s))}</span><span class="s">${esc((s.app||{}).name||"")}${s.window?" · "+esc(s.window):""}</span></li>`).join("");
$("list").onclick=e=>{const li=e.target.closest("li");if(li)show(+li.dataset.i)};
function show(i){
  cur=Math.max(0,Math.min(STEPS.length-1,i));const s=STEPS[cur],e=s.element||{};
  document.querySelectorAll("li").forEach((li,k)=>li.classList.toggle("on",k===cur));
  document.querySelector("li.on")?.scrollIntoView({block:"nearest"});
  const img=s[side]||s.before, f=e.frame_norm, p=s.point_norm, q=s.end_point_norm;
  const box=f&&side==="before"?`<div class="box" style="left:${f[0]/10}%;top:${f[1]/10}%;width:${f[2]/10}%;height:${f[3]/10}%"></div>`:"";
  const dot=side==="before"&&p?`<div class="dot" style="left:${p[0]/10}%;top:${p[1]/10}%"></div>`:"";
  const end=side==="before"&&q?`<div class="dot end" style="left:${q[0]/10}%;top:${q[1]/10}%"></div>`:"";
  const rows=[["Action",line(s)],["App",(s.app||{}).name],["Window",s.window],["Control",[e.role,e.subrole].filter(Boolean).join(" / ")],
    ["Label",e.label],["Title",e.title],["Description",e.description],["Help",e.help],["Identifier",e.identifier],
    ["Inside",(s.context||[]).map(c=>c.label?`${c.role} “${c.label}”`:c.role).join(" › ")],
    ["Point",s.point&&`${s.point.join(", ")} pt · ${p.join(", ")} /1000`],["Control frame",e.frame&&`${e.frame.join(", ")} pt`],
    ["Modifiers",(s.modifiers||[]).join("+")],["Time",`${s.t}s`]].filter(r=>r[1]);
  $("view").innerHTML=`<div class="tabs"><button data-s="before" class="${side==="before"?"on":""}">At the action</button><button data-s="after" class="${side==="after"?"on":""}">Just after</button></div>
  <div class="shot">${img?`<img src="${esc(img)}" alt="Screenshot for step ${s.i}">`:"<p style='color:#fff;padding:20px'>No screenshot</p>"}${box}${dot}${end}</div>
  <dl>${rows.map(r=>`<dt>${esc(r[0])}</dt><dd>${esc(r[1])}</dd>`).join("")}</dl>
  <p class="hint">← → move between steps · B / A switch screenshots · red dot = your click · orange box = the control macOS reported</p>`;
  $("view").querySelectorAll(".tabs button").forEach(b=>b.onclick=()=>{side=b.dataset.s;show(cur)});
}
addEventListener("keydown",e=>{if(e.key==="ArrowDown"||e.key==="ArrowRight")show(cur+1);if(e.key==="ArrowUp"||e.key==="ArrowLeft")show(cur-1);
  if(e.key==="b")side="before",show(cur);if(e.key==="a")side="after",show(cur)});
STEPS.length?show(0):$("view").textContent="No steps were recorded.";
</script></body></html>
"""


def build_viewer(demo_dir):
    with open(os.path.join(demo_dir, "demo.json")) as f:
        meta = json.load(f)
    steps = []
    path = os.path.join(demo_dir, "steps.jsonl")
    if os.path.exists(path):
        with open(path) as f:
            steps = [json.loads(line) for line in f if line.strip()]
    safe = lambda obj: json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    html = (VIEWER.replace("__TITLE__", (meta.get("task") or "demo").replace("<", "&lt;"))
            .replace("__META__", safe(meta)).replace("__STEPS__", safe(steps)))
    out = os.path.join(demo_dir, "index.html")
    with open(out, "w") as f:
        f.write(html)
    return out


# ------------------------------------------------------------------- main ---

def ask_accessibility():
    """Show macOS's Accessibility prompt. PyObjC 5's wrapper for this call has the
    wrong signature and crashes with a prompt, so load the C function directly."""
    g = {}
    try:
        import objc
        from Foundation import NSBundle
        objc.loadBundleFunctions(NSBundle.bundleWithIdentifier_("com.apple.HIServices"), g,
                                 [("AXIsProcessTrustedWithOptions", b"Z@")])
        g["AXIsProcessTrustedWithOptions"]({"AXTrustedCheckOptionPrompt": True})
    except Exception:
        subprocess.call(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])


def check_permissions(prompt):
    """Ask macOS (and show its prompts when prompt=True). Returns three booleans."""
    if prompt and not AX.AXIsProcessTrusted():
        ask_accessibility()
    accessibility = bool(AX.AXIsProcessTrusted())
    keys = cg_permission("ListenEventAccess")
    if prompt and keys is False:
        keys = cg_permission("ListenEventAccess", request=True)
    screen = cg_permission("ScreenCaptureAccess")
    if prompt and screen is False:
        screen = cg_permission("ScreenCaptureAccess", request=True)
    return accessibility, keys, screen


def make_tap(callback):
    mask = 0
    for t in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGEventRightMouseDown,
              Quartz.kCGEventOtherMouseDown, Quartz.kCGEventScrollWheel, Quartz.kCGEventKeyDown):
        mask |= Quartz.CGEventMaskBit(t)
    return Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                   Quartz.kCGEventTapOptionListenOnly, mask, callback, None)


def slug(s):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s or "demo").strip("-").lower()
    return s[:40] or "demo"


def run_check(out_root):
    """No event tap: ask macOS for the permissions (it adds the app to each list),
    report them, and grab one frame and the control under the pointer."""
    trusted, keys, screen = check_permissions(prompt=True)
    loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    el = element_at(loc.x, loc.y) if trusted else None
    app, window, element = element_context(el)
    out_dir = os.path.join(out_root, "check-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    rec = Recorder(out_dir, "permission check", "One frame and the control under the pointer",
                   full_res=False, ignore_terminal=False)
    step = rec._new_step("check", loc.x, loc.y, el)
    rec.finish()
    print(json.dumps({"accessibility": trusted,
                      "input_monitoring": keys,
                      "screen_recording": screen,
                      "pointer": [round(loc.x), round(loc.y)],
                      "control": element, "app": app, "window": window,
                      "viewer": build_viewer(out_dir)}, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="Record one demonstration of a task for Beluga.")
    ap.add_argument("task", nargs="?", help='short name, e.g. "logic-open-midi"')
    ap.add_argument("-d", "--description", default="", help="what the task should achieve")
    ap.add_argument("-o", "--out", default=DEFAULT_OUT, help="where demos are saved")
    ap.add_argument("--full-res", action="store_true", help="keep Retina-resolution frames (4x the disk)")
    ap.add_argument("--include-terminal", action="store_true", help="also record clicks and keys in Terminal and Claude")
    ap.add_argument("--countdown", type=int, default=3, help="seconds before recording starts")
    ap.add_argument("--check", action="store_true", help="check permissions and capture one test frame")
    ap.add_argument("--viewer", metavar="DEMO_DIR", help="rebuild index.html for an existing demo")
    ap.add_argument("--no-prompt", action="store_true", help="don't show macOS permission prompts (Beluga's teaching mode)")
    args = ap.parse_args()

    if args.viewer:
        print(build_viewer(args.viewer))
        return
    if args.check:
        run_check(args.out)
        return
    if not args.task:
        ap.error("give the task a short name, e.g.  python3 scripts/recorder.py logic-open-midi")

    trusted, keys, screen = check_permissions(prompt=not args.no_prompt)
    where = "System Settings › Privacy & Security › %s › turn on " + ("Beluga" if args.no_prompt else "Terminal")
    problems = []
    if not trusted:
        problems.append("Accessibility: " + where % "Accessibility")
    if keys is False:
        problems.append("Input Monitoring: " + where % "Input Monitoring")
    if screen is False:
        problems.append("Screen Recording: " + where % "Screen Recording")
    rec_holder = {}

    def callback(proxy, etype, event, refcon):
        rec = rec_holder.get("rec")
        if etype in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
            Quartz.CGEventTapEnable(rec_holder["tap"], True)
            return event
        if rec is None or not rec.running:
            return event
        try:
            if etype == Quartz.kCGEventKeyDown:
                flags = Quartz.CGEventGetFlags(event)
                code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
                if flags & CONTROL_COMBO == CONTROL_COMBO and code == KEY_P:
                    rec.pause()
                elif flags & CONTROL_COMBO == CONTROL_COMBO and code == KEY_S:
                    rec.running = False
                elif not rec.paused:
                    rec.key_down(event)
            elif rec.paused:
                pass
            elif etype == Quartz.kCGEventLeftMouseDown:
                rec.mouse_down(event, "left")
            elif etype == Quartz.kCGEventRightMouseDown:
                rec.mouse_down(event, "right")
            elif etype == Quartz.kCGEventOtherMouseDown:
                rec.mouse_down(event, "middle")
            elif etype == Quartz.kCGEventLeftMouseUp:
                rec.mouse_up(event)
            elif etype == Quartz.kCGEventScrollWheel:
                rec.scroll(event)
        except Exception as e:
            print("  ! step skipped: %s" % e, file=sys.stderr)
        return event

    tap = make_tap(callback)
    if tap is None and not problems:
        problems.append("Input Monitoring: " + where % "Input Monitoring")
    if problems:
        print("Beluga needs permission before it can record:\n  - " + "\n  - ".join(problems))
        print("Turn these on, quit and reopen Beluga, then teach it again." if args.no_prompt else
              "Turn these on, quit and reopen Terminal, then run the same command again.")
        sys.exit(2)
    rec_holder["tap"] = tap

    enable_web_controls_everywhere()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(args.out, "%s-%s" % (stamp, slug(args.task)))
    for n in range(args.countdown, 0, -1):
        print("Recording “%s” starts in %d…  switch to the app you want to teach." % (args.task, n))
        time.sleep(1)
    rec = Recorder(out_dir, args.task, args.description, args.full_res, not args.include_terminal)
    rec_holder["rec"] = rec

    source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
    loop = Quartz.CFRunLoopGetCurrent()
    Quartz.CFRunLoopAddSource(loop, source, Quartz.kCFRunLoopCommonModes)
    Quartz.CGEventTapEnable(tap, True)
    chime("Pop")
    print("● Recording. Ctrl+Option+Cmd+P pauses, Ctrl+Option+Cmd+S (or Ctrl+C here) stops.")
    try:
        while rec.running:
            Quartz.CFRunLoopRunInMode(Quartz.kCFRunLoopDefaultMode, 0.1, True)
            rec.tick()
    except KeyboardInterrupt:
        pass
    rec.running = False
    Quartz.CGEventTapEnable(tap, False)
    rec.finish()
    chime("Glass")
    viewer = build_viewer(out_dir)
    print("■ Saved %d steps to %s" % (rec.count, out_dir))
    print("  Review it:  open %s" % viewer)


if __name__ == "__main__":
    main()

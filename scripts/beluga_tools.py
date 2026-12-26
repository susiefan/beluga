#!/usr/bin/env python3
"""Beluga computer-use tools, served over MCP (stdio) to Claude Code or Codex.

The model decides what to do; this process does it on the Mac:
screenshot, click, type, press keys, scroll, open an app, list the controls
in the front window and read the focused text.

Access: Beluga may use any app on this Mac except the ones you opt out of
(BELUGA_BLOCKED_APPS, or one app per line in blocked-apps.txt in Beluga's data
folder). It never clicks its own panel or macOS password and permission dialogs.
The name of each tool used is appended to runs/actions.jsonl; what was typed, remembered or forgotten is not (only in test mode).

Needs Accessibility and Screen Recording for the app that starts it.
Speaks MCP's JSON-RPC over stdin/stdout, one message per line.
"""

import base64
import datetime
import difflib
import glob
import io
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recorder as R  # shared Accessibility and screen helpers  # noqa: E402
import beluga_memory as memory  # noqa: E402
import beluga_keyboard  # noqa: E402
import beluga_quiet  # noqa: E402
import beluga_game  # noqa: E402

import AppKit  # noqa: E402
import ApplicationServices as AX  # noqa: E402
import Quartz  # noqa: E402
from Foundation import NSMutableData  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(os.environ.get("BELUGA_STATE") or os.path.join(ROOT, "memory"), "runs", "actions.jsonl")
SHOT_WIDTH = 1280            # screenshots sent to the model are this wide
STILL = 2.5                  # seconds a page may sit unchanged before Beluga stops waiting for it

APPS = {  # spoken names that are not the app's real name
    "notepad": "com.apple.Notes", "note pad": "com.apple.Notes",
}
STATE = os.environ.get("BELUGA_STATE") or os.path.join(ROOT, "memory")
GAME = beluga_game.Game(STATE)
SYSTEM_PROMPT_OWNERS = {"universalAccessAuthWarn": "Accessibility permission", "SecurityAgent": "password",
                        "UserNotificationCenter": "permission"}
# Never controlled, whatever the settings: macOS password and permission prompts.
PROTECTED = {"com.apple.SecurityAgent", "com.apple.LocalAuthentication.UIAgent", "com.apple.coreautha",
             "com.apple.UserNotificationCenter", "com.apple.accessibility.universalAccessAuthWarn"}


def blocked_apps():
    """Apps you opted out of: names or bundle ids, from the env var and blocked-apps.txt."""
    names = [n for n in os.environ.get("BELUGA_BLOCKED_APPS", "").split(",")]
    path = os.path.join(STATE, "blocked-apps.txt")
    if os.path.exists(path):
        with open(path) as f:
            names += [line.split("#")[0] for line in f]
    return {n.strip().lower() for n in names if n.strip()}


def is_beluga(app):
    pid = os.environ.get("BELUGA_APP_PID")
    return bool(app) and pid and str(app.get("pid")) == pid


def log(entry):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if not os.path.exists(os.path.join(STATE, "test-mode")):            # no words of yours: which tool, and whether it worked
            entry = {"tool": entry.get("tool"), "ok": entry.get("ok"), **({"took": entry["took"]} if "took" in entry else {}), **({"error": re.split(r"[:(\"']", str(entry["error"]))[0][:80]} if entry.get("error") else {})}
        entry["at"] = datetime.datetime.now().astimezone().isoformat()
        with open(LOG, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ------------------------------------------------------------ geometry ---

def main_display():
    did = Quartz.CGMainDisplayID()
    return did, R.display_info(did)


def shot_size(d):
    w = min(SHOT_WIDTH, int(d["w"]))
    return w, int(round(d["h"] * w / d["w"]))


def to_screen(x, y):
    """Screenshot pixels -> global screen points."""
    _, d = main_display()
    w, h = shot_size(d)
    return d["x"] + float(x) * d["w"] / w, d["y"] + float(y) * d["h"] / h


def to_shot(px, py):
    _, d = main_display()
    w, h = shot_size(d)
    return int(round((px - d["x"]) * w / d["w"])), int(round((py - d["y"]) * h / d["h"]))


# -------------------------------------------------------------- screen ---

# Window titles that clearly mean a password, payment or identity check is on screen.
SENSITIVE_TITLES = ("password", "verify it's you", "two-step", "2-step", "payment", "card number",
                    "密码", "支付", "验证身份", "结账", "结算", "付款", "收银台")
# A page that is a checkout, not one that mentions it ("Check out my new song", "How to checkout a branch").
CHECKOUT = re.compile(r"^(secure )?checkout\b(?! (a|an|the|to|from|of|your|my|this|and)\b)|[-–|·:] *(secure )?checkout *($|[-–|·:])|^billing (details|information|address)\b", re.I)
SENSITIVE_FIELDS = re.compile(r"card ?number|credit card|\bcvv\b|\bcvc\b|security code|卡号|安全码|验证码", re.I)


def title_is_secret(title):
    title = (title or "").lower()
    return any(w in title for w in SENSITIVE_TITLES) or bool(CHECKOUT.search(title))


def typing_is_secret(app):
    """macOS itself says which app has a password field in use. Terminals can leave this on all day, so they don't count."""
    pid = (Quartz.CGSessionCopyCurrentDictionary() or {}).get("kCGSSessionSecureInputPID")
    return bool(pid and app and pid == app.get("pid") and (app.get("bundle") or "") not in ("com.apple.Terminal", "com.googlecode.iterm2"))


def capture_paused():
    """Suspend screen capture during login and payment entry."""
    app = front_app()
    if typing_is_secret(app):
        return "a password field is selected"
    R.expose_web_controls(app)                              # otherwise Chrome doesn't say what is selected
    focus = focused(app)
    if focus is not None:
        role = (R.text(R.ax_attr(focus, "AXRole")) or "") + (R.text(R.ax_attr(focus, "AXSubrole")) or "")
        if "Secure" in role:
            return "a password field is selected"
        if any(SENSITIVE_FIELDS.search(R.text(R.ax_attr(focus, k), 200) or "") for k in ("AXTitle", "AXDescription", "AXPlaceholderValue")):
            return "a card or security code field is selected"
    app_el = R.ax_attr(R.SYSTEM, "AXFocusedApplication")
    if app_el is None and app:
        app_el = AX.AXUIElementCreateApplication(app["pid"])
    win = R.ax_attr(app_el, "AXFocusedWindow") if app_el is not None else None
    title = (R.text(R.ax_attr(win, "AXTitle"), 200) or "").lower() if win is not None else ""
    return "the front window looks like a sign-in or payment page" if title_is_secret(title) else None


def my_windows():
    """Beluga's own panel, pill and circles: [(window number, bounds)]."""
    me = os.environ.get("BELUGA_APP_PID")
    return [(w["kCGWindowNumber"], w["kCGWindowBounds"]) for w in Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
        if me and str(w.get("kCGWindowOwnerPID")) == me and w.get("kCGWindowLayer", 0) in (3, 25) and (w["kCGWindowBounds"]["Y"] > 24 or w["kCGWindowBounds"]["Height"] > 60)]      # not its name in the menu bar


def without_beluga(d):
    """The screen as if Beluga's pill weren't there, so nothing under it is hidden from Beluga; and without the apps the user opted out."""
    mine, private = {n for n, _ in my_windows()}, blocked_windows()
    mine |= private
    if not mine:
        return None
    others = [w["kCGWindowNumber"] for w in Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or [] if w["kCGWindowNumber"] not in mine]
    try:
        img = Quartz.CGWindowListCreateImageFromArray(Quartz.CGRectMake(d["x"], d["y"], d["w"], d["h"]), others,
                                                      Quartz.kCGWindowImageDefault)
    except Exception:
        img = None
    if img is None and private:
        raise RuntimeError("Screen capture failed, and the whole screen would show an app the user opted out of Beluga's view.")
    return img


def blocked_windows():
    """The windows of apps the user opted out: they aren't in any picture."""
    names = blocked_apps()
    if not names:
        return set()
    bundles = {a.processIdentifier(): (a.bundleIdentifier() or "").lower() for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications()}
    return {w["kCGWindowNumber"] for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
            if (w.get("kCGWindowOwnerName") or "").lower() in names or bundles.get(w.get("kCGWindowOwnerPID")) in names}


def step_aside(px, py):
    """Is this spot under Beluga's own pill? Then let the click through it."""
    if not any(b["X"] <= px <= b["X"] + b["Width"] and b["Y"] <= py <= b["Y"] + b["Height"] for _, b in my_windows()):
        return False
    req = urllib.request.Request("http://127.0.0.1:%s/api/aside" % os.environ.get("BELUGA_PORT", "8770"), data=b"{}",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()
    end = time.time() + 1
    while time.time() < end and is_beluga(R.element_context(R.element_at(px, py))[0] if R.element_at(px, py) is not None else None):
        time.sleep(0.05)
    return True


def can_see():
    """Without Screen Recording, macOS gives a picture of the desktop with no windows, and Beluga would work from that."""
    if R.cg_permission("ScreenCaptureAccess") is False:
        raise RuntimeError("Beluga can't see the screen. Ask the user to turn on Screen Recording for Beluga in System Settings › Privacy & Security, then "
                           "to quit Beluga and open it again.")


def screenshot():
    why = capture_paused()
    if why:
        return [{"type": "text", "text": "Screen capture is paused because %s. Ask the user to finish signing in or "
                 "paying themselves, then continue." % why}]
    can_see()
    did, d = main_display()
    img = without_beluga(d) or Quartz.CGDisplayCreateImage(did)
    if img is None:
        raise RuntimeError("Screen capture failed. Turn on Screen Recording for the app running Beluga.")
    w, h = shot_size(d)
    front = front_app() or {}
    return as_image(R.scale_image(img, w, h), "Screenshot %dx%d. Use these pixel coordinates for click and scroll. "
                    "Front app: %s.%s" % (w, h, front.get("name", "unknown"), elsewhere(front, d)))


def elsewhere(front, d):
    """Beluga sees the main display only. Says so when the front app's window is on another one."""
    el = AX.AXUIElementCreateApplication(front["pid"]) if front.get("pid") else None
    win = R.ax_attr(el, "AXFocusedWindow") if el is not None else None
    at = R.ax_pair(R.ax_attr(win, "AXPosition"), "x", "y") if win is not None else None
    size = R.ax_pair(R.ax_attr(win, "AXSize"), "w", "h") if win is not None else None
    return note_elsewhere(at, size, d)


def note_elsewhere(at, size, d):
    if not at or not size or (d["x"] <= at[0] + size[0] / 2 < d["x"] + d["w"] and d["y"] <= at[1] + size[1] / 2 < d["y"] + d["h"]):
        return ""
    return " Its window is on another display, which isn't in this picture: ask the user to move it to the main display."


def look_closer(x, y, width, height):
    """One part of the screen at full size, for small controls and text."""
    can_see()
    why = capture_paused()
    if why:
        raise RuntimeError("Screen capture is paused because %s." % why)
    did, d = main_display()
    sw, sh = shot_size(d)
    width, height = min(max(float(width), 60), sw), min(max(float(height), 40), sh)
    x, y = min(max(float(x), 0), sw - width), min(max(float(y), 0), sh - height)
    img = without_beluga(d) or Quartz.CGDisplayCreateImage(did)
    k = Quartz.CGImageGetWidth(img) / float(sw)
    part = Quartz.CGImageCreateWithImageInRect(img, Quartz.CGRectMake(x * k, y * k, width * k, height * k))
    big = min(1280.0 / width, 800.0 / height)
    w, h = int(width * big), int(height * big)
    return as_image(R.scale_image(part, w, h), "Closer look, %dx%d. A point (a, b) here is (%d + a / %.3f, %d + b / %.3f) in the "
                    "full screenshot; use full-screenshot coordinates for click, drag and scroll." % (w, h, x, big, y, big))


def as_image(img, note):
    data = NSMutableData.data()
    dest = Quartz.CGImageDestinationCreateWithData(data, "public.jpeg", 1, None)
    Quartz.CGImageDestinationAddImage(dest, img, {Quartz.kCGImageDestinationLossyCompressionQuality: 0.8})
    Quartz.CGImageDestinationFinalize(dest)
    return [{"type": "image", "data": base64.b64encode(bytes(data)).decode(), "mimeType": "image/jpeg"},
            {"type": "text", "text": note}]


# ---------------------------------------------------------------- apps ---

def front_window_owner():
    """The app that owns the frontmost normal window, from the window server's front-to-back order.
    Beluga's own panel and invisible windows are skipped."""
    me = os.environ.get("BELUGA_APP_PID")
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly |
                                               Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID) or []:
        b = w.get("kCGWindowBounds") or {}
        if w.get("kCGWindowLayer", 0) != 0 or w.get("kCGWindowAlpha", 1) < 0.05 or b.get("Width", 0) < 120 \
                or b.get("Height", 0) < 80:
            continue
        pid = w.get("kCGWindowOwnerPID")
        if me and str(pid) == me:
            continue
        return pid, w.get("kCGWindowOwnerName") or ""
    return None, None


def front_app():
    app_el = R.ax_attr(R.SYSTEM, "AXFocusedApplication")
    if app_el is not None:
        try:
            err, pid = AX.AXUIElementGetPid(app_el, None)
            if err == 0:
                return R.app_for_pid(pid)
        except Exception:
            pass
    # macOS sometimes stops answering "which app is focused" (a stale permission alert does this);
    # the window order still says which app is in front.
    pid, owner = front_window_owner()
    if pid is None or owner in SYSTEM_PROMPT_OWNERS:
        return None
    app = R.app_for_pid(pid)
    return app if app.get("bundle") else None


def open_system_prompt():
    """The name of a macOS permission or password window that is in front of the other windows, if any."""
    pid, owner = front_window_owner()
    if owner in SYSTEM_PROMPT_OWNERS:
        return SYSTEM_PROMPT_OWNERS[owner]
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        owner = w.get("kCGWindowOwnerName") or ""
        # Password and privacy prompts ("… would like to access files in your Documents folder") float above
        # every app window; a keypress could answer them.
        if owner in ("SecurityAgent", "UserNotificationCenter") and w.get("kCGWindowLayer", 0) > 0 \
                and w.get("kCGWindowBounds", {}).get("Height", 0) > 80:
            return SYSTEM_PROMPT_OWNERS[owner]
    return None


def screen_locked():
    info = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(info.get("CGSSessionScreenIsLocked"))


def check_allowed(app, what):
    if screen_locked():
        raise PermissionError("Refused: the screen is locked. Beluga only works while the Mac is unlocked.")
    if not AX.AXIsProcessTrusted():
        raise PermissionError("Accessibility is off for the app running Beluga, so it cannot act safely.")
    blocker = open_system_prompt()
    if blocker:
        raise PermissionError("Refused: a macOS %s window is open in front of everything, and a keypress or click "
                              "could answer it. Ask the user to answer it, then try again." % blocker)
    if not app or not app.get("pid"):
        if blocker:
            raise PermissionError("Refused: a macOS %s window is open, so macOS won't say which app is in front and "
                                  "a keypress could answer it. Ask the user to close it, then try again." % blocker)
        raise PermissionError("Refused: I can't tell which app %s would go to, so I won't send it." % what)
    name = app.get("name") or "an unknown app"
    bundle = app.get("bundle") or ""
    if is_beluga(app):
        raise PermissionError("Refused: that is Beluga's own panel. Act in the app behind it.")
    if bundle in PROTECTED:
        raise PermissionError("Refused: that is a macOS password or permission prompt. Ask the user to answer it.")
    if bundle.lower() in blocked_apps() or name.lower() in blocked_apps():
        raise PermissionError("Refused: the user opted %s out of Beluga's control." % name)


def app_title(path):
    return re.sub(r"\.app$", "", AppKit.NSFileManager.defaultManager().displayNameAtPath_(path) or os.path.basename(path))


def app_paths():
    for top in ("/Applications", os.path.expanduser("~/Applications"), "/System/Applications"):
        for depth in ("*.app", "*/*.app"):
            for path in glob.glob(os.path.join(top, depth)):
                yield path


def find_app(name, paths=None):
    """(the app someone means, close names when it isn't clear). Its name on the disk is often not the one people use."""
    plain = lambda t: re.sub(r"[\W_]+", "", re.sub(r"(?i)\.(app|us)\b|(?<=\w) +app$", "", t.strip()).lower())
    want = plain(name)
    if not want:
        return None, []
    names, words = {}, {}
    for path in (app_paths() if paths is None else paths):
        for title in {os.path.basename(path), app_title(path)}:
            names.setdefault(plain(title), path)
            words.setdefault(path, set()).update(re.findall(r"\w+", re.sub(r"\.app$", "", title.lower())))
    if want in names:
        return names[want], []
    starts = sorted({p for n, p in names.items() if len(want) >= 4 and n.startswith(want)})
    if not starts and len(want) >= 4:                # "Chrome" is Google Chrome, "Word" is Microsoft Word
        said = set(re.findall(r"\w+", name.lower()))
        starts = sorted(p for p, w in words.items() if said <= w)
    if len(starts) == 1:
        return starts[0], []
    near = starts or [names[n] for n in difflib.get_close_matches(want, list(names), 3, 0.75)]
    return None, [app_title(p) for p in near[:4]]


def open_app(name):
    target = APPS.get(name.strip().lower())
    if target is None and name.strip().lower() in blocked_apps():
        raise PermissionError("Refused: the user opted %s out of Beluga's control." % name)
    cmd = ["open", "-b", target] if target else ["open", "-a", name.strip()]
    if subprocess.call(cmd, stderr=subprocess.DEVNULL) != 0:
        path, near = find_app(name)                  # "Logic Pro" is Logic Pro X.app, "Zoom" is zoom.us.app
        if path is None:
            raise RuntimeError("No app called %r on this Mac.%s" % (name, " The closest: %s." % ", ".join(near) if near else ""))
        title, bundle = app_title(path), (AppKit.NSBundle.bundleWithPath_(path).bundleIdentifier() or "") if AppKit.NSBundle.bundleWithPath_(path) else ""
        if title.lower() in blocked_apps() or bundle.lower() in blocked_apps():
            raise PermissionError("Refused: the user opted %s out of Beluga's control." % title)
        if subprocess.call(["open", "-a", path]) != 0:
            raise RuntimeError("%s didn't open." % title)
        name, target = title, bundle or None
    for _ in range(20):
        time.sleep(0.25)
        front = front_app() or {}
        if target and front.get("bundle") == target or not target and name.strip().lower() in (front.get("name") or "").lower():
            break
    else:
        held = front_app()
        if held and typing_is_secret(held):              # macOS then lets no other app come to the front
            raise RuntimeError("%s is open, but macOS keeps %s in front, because a password field is selected there. Ask the user to finish signing in or to "
                               "click somewhere else in %s, then go on." % (name, held.get("name"), held.get("name")))
    return "Opened %s." % name


# --------------------------------------------------------------- input ---

SYNTHETIC = 0xBE1  # lets Beluga's own shortcut listener ignore keys Beluga types


def post(ev):
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGEventSourceUserData, SYNTHETIC)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def open_dialog(app):
    """The dialog or sheet that must be answered first in this app, as (element, frame), or None."""
    win = R.ax_attr(AX.AXUIElementCreateApplication(app["pid"]), "AXFocusedWindow") if app and app.get("pid") else None
    if win is None:
        return None
    if R.ax_attr(win, "AXModal"):
        return win, R.ax_frame(win)
    for child in R.ax_attr(win, "AXChildren") or []:
        if R.text(R.ax_attr(child, "AXRole")) == "AXSheet":
            return child, R.ax_frame(child)
    return None


def greyed_out(app, key, mods):
    """True when this shortcut belongs to a menu item that is greyed out: pressing it would only make macOS beep."""
    quiet = beluga_quiet.Quiet(sys.modules[__name__])
    quiet.app = app
    item = quiet.menu_item(key, set(mods))
    return item is not None and not R.ax_attr(item, "AXEnabled")


# Focused controls where typing only makes macOS beep.
KEYS_ONLY = {"com.apple.calculator"}     # apps without a text field, where typing means pressing keys
NOT_TYPABLE = {"AXButton", "AXWindow", "AXSplitGroup", "AXToolbar", "AXImage", "AXStaticText", "AXCheckBox", "AXRadioButton",
               "AXMenuButton", "AXSlider", "AXScrollBar"}


def app_at(px, py, el):
    """The app a click here would go to. Some drawing areas, such as Logic's note editor, don't name themselves now and then;
    then it's the app that owns the topmost window at that spot."""
    app = R.element_context(el)[0] if el is not None else None
    if app and app.get("pid"):
        return app
    _, screen = main_display()
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
                                               Quartz.kCGNullWindowID) or []:
        b = w.get("kCGWindowBounds") or {}
        if w.get("kCGWindowAlpha", 1) < 0.05 or not (b["X"] <= px <= b["X"] + b["Width"] and b["Y"] <= py <= b["Y"] + b["Height"]):
            continue
        whole = b["Width"] >= screen["w"] and b["Height"] >= screen["h"]
        if whole and w.get("kCGWindowLayer", 0) != 0 and w.get("kCGWindowOwnerName") in ("Notification Center", "Dock", "Window Server"):
            continue                                   # macOS keeps these see-through layers over everything
        if w.get("kCGWindowLayer", 0) != 0:
            return None                                # a menu, panel or system alert is on top: don't guess
        return R.app_for_pid(w.get("kCGWindowOwnerPID"))
    return None


def click(x, y, button="left", double=False):
    px, py = to_screen(x, y)
    step_aside(px, py)
    el = R.element_at(px, py)
    app = app_at(px, py, el)
    target = (R.describe(el).get("label") if el is not None else None) or "that spot"
    check_allowed(app, "a click on %s" % target)
    dialog = open_dialog(app)
    if dialog and dialog[1]:
        dx, dy, dw, dh = dialog[1]
        if not (dx <= px <= dx + dw and dy <= py <= dy + dh):
            raise RuntimeError("A dialog is open in %s in front of that spot, so the click would only make macOS beep. "
                               "Deal with the dialog first." % app.get("name"))
    down, up, btn = {
        "left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft),
        "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight),
    }[button]
    post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (px, py), btn))
    time.sleep(0.05)
    for n in ((1, 2) if double else (1,)):
        for t in (down, up):
            ev = Quartz.CGEventCreateMouseEvent(None, t, (px, py), btn)
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, n)
            post(ev)
            time.sleep(0.03)
    return "%s %s in %s." % ("Double-clicked" if double else "Clicked", target, app.get("name"))


def hover(x, y):
    """Rest the pointer somewhere, to bring up a tip or a value. Nothing is pressed."""
    px, py = to_screen(x, y)
    step_aside(px, py)
    app = app_at(px, py, R.element_at(px, py))
    check_allowed(app, "pointing there")
    for at in ((px - 3, py), (px, py)):
        post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, at, Quartz.kCGMouseButtonLeft))
        time.sleep(0.2)
    time.sleep(0.4)
    return "The pointer is resting there in %s." % app.get("name")


def drag(x, y, to_x, to_y):
    """Press at one spot, move, and let go at another: sliders, notes in an editor, anything without a button."""
    (px, py), (qx, qy) = to_screen(x, y), to_screen(to_x, to_y)
    for spot in ((px, py), (qx, qy)):
        step_aside(*spot)
    el, end = R.element_at(px, py), R.element_at(qx, qy)
    app, there = app_at(px, py, el), app_at(qx, qy, end)
    target = (R.describe(el).get("label") if el is not None else None) or "that spot"
    check_allowed(app, "dragging %s" % target)
    if there and app and there.get("pid") != app.get("pid"):
        check_allowed(there, "dropping onto it")
    left = Quartz.kCGMouseButtonLeft
    send = lambda kind, at: post(Quartz.CGEventCreateMouseEvent(None, kind, at, left))
    send(Quartz.kCGEventMouseMoved, (px, py))
    time.sleep(0.15)                                   # some handles only appear once the pointer is there
    send(Quartz.kCGEventLeftMouseDown, (px, py))
    try:
        time.sleep(0.12)
        steps = max(6, min(40, int(max(abs(qx - px), abs(qy - py)) / 4)))
        for i in range(1, steps + 1):
            send(Quartz.kCGEventLeftMouseDragged, (px + (qx - px) * i / steps, py + (qy - py) * i / steps))
            time.sleep(0.015)
        time.sleep(0.12)
    finally:
        send(Quartz.kCGEventLeftMouseUp, (qx, qy))     # never leave the button held down
    return "Dragged %s in %s." % (target, (app or {}).get("name"))


# US keyboard: character -> (key code, needs Shift). Apps such as Notes and WebKit
# ignore key events that carry only characters, so type with real key codes.
_KEYS = [  # (key code, character, character with Shift)
    (0, "a", "A"), (1, "s", "S"), (2, "d", "D"), (3, "f", "F"), (4, "h", "H"), (5, "g", "G"),
    (6, "z", "Z"), (7, "x", "X"), (8, "c", "C"), (9, "v", "V"), (11, "b", "B"), (12, "q", "Q"),
    (13, "w", "W"), (14, "e", "E"), (15, "r", "R"), (16, "y", "Y"), (17, "t", "T"), (18, "1", "!"),
    (19, "2", "@"), (20, "3", "#"), (21, "4", "$"), (22, "6", "^"), (23, "5", "%"), (24, "=", "+"),
    (25, "9", "("), (26, "7", "&"), (27, "-", "_"), (28, "8", "*"), (29, "0", ")"), (30, "]", "}"),
    (31, "o", "O"), (32, "u", "U"), (33, "[", "{"), (34, "i", "I"), (35, "p", "P"), (37, "l", "L"),
    (38, "j", "J"), (39, "'", '"'), (40, "k", "K"), (41, ";", ":"), (42, "\\", "|"), (43, ",", "<"),
    (44, "/", "?"), (45, "n", "N"), (46, "m", "M"), (47, ".", ">"), (50, "`", "~"),
]
_US = {" ": (49, False), "\n": (36, False), "\t": (48, False)}
for _code, _plain, _shifted in _KEYS:
    _US[_plain] = (_code, False)
    _US[_shifted] = (_code, True)


def _key(code, shift, flags=0):
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskShift if shift else flags)
        post(ev)


def _unicode(ch):
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
        Quartz.CGEventSetFlags(ev, 0)  # or a Command key from the last shortcut swallows the character
        Quartz.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
        post(ev)


def focused(app):
    """The focused control. Asks the front app itself when macOS's system-wide answer is missing."""
    el = R.focused_element()
    if el is None and app and app.get("pid"):
        el = R.ax_attr(AX.AXUIElementCreateApplication(app["pid"]), "AXFocusedUIElement")
    return el


def caret(el):
    """Where the cursor (or the start of the selection) is in a text field, or None."""
    value = R.ax_attr(el, "AXSelectedTextRange") if el is not None else None
    found = re.search(r"location[:=]\s*(\d+)", str(value)) if value is not None else None
    return int(found.group(1)) if found else None


def settled_caret(el):
    """The cursor, once a shortcut pressed just before (such as cmd+a) has taken effect."""
    last, since, end = caret(el), time.time(), time.time() + 0.6
    span = lambda: str(R.ax_attr(el, "AXSelectedTextRange")).split("{")[-1] if el is not None else ""
    was = span()
    while last is not None and time.time() < end and time.time() - since < 0.12:
        time.sleep(0.02)
        now = span()
        if now != was:
            was, since = now, time.time()
    return caret(el)


def same_text(a, b):
    """Equal, apart from what apps tidy up themselves: curly quotes, long dashes, dots and capitals at the start."""
    def plain(t):
        for x, y in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u2014", "--"), ("\u2013", "--"), ("\u2026", "..."), ("\u00a0", " "), ("\u2028", "\n"), ("\u000b", "\n"), ("\r", "\n")):
            t = t.replace(x, y)
        return t.strip().lower()
    return plain(a) == plain(b)


def typed_since(el, start):
    """What is in the field between where typing began and the cursor now. Chrome's own suggestion comes after the cursor."""
    value, now = R.ax_attr(el, "AXValue"), caret(el)
    if value is None or start is None or now is None or now < start:
        return ""
    return str(value).encode("utf-16-le")[start * 2:now * 2].decode("utf-16-le", "replace")


def surroundings(el):
    """What a field holds before and after the cursor (or selection), read before typing starts."""
    value, span = R.ax_attr(el, "AXValue") if el is not None else None, R.ax_attr(el, "AXSelectedTextRange") if el is not None else None
    found = re.search(r"location[:=]\s*(\d+)\D+length[:=]\s*(\d+)", str(span)) if span is not None else None
    if value is None or not found:
        return None
    raw, a = str(value).encode("utf-16-le"), int(found.group(1))
    return raw[:a * 2].decode("utf-16-le", "replace"), raw[(a + int(found.group(2))) * 2:].decode("utf-16-le", "replace")


def repair(el, start, text, around):
    """Read back what was typed. None: it's right, or can't be checked. True: it was scrambled and is right now. False: still wrong."""
    if start is None or around is None or "\n" in text or len(text) > 4000:
        return None
    # The last keys may still be on their way: wait until the text is right, or the cursor has stopped moving.
    still, last, end = time.time(), caret(el), time.time() + 2.5
    while time.time() < end and time.time() - still < 0.35:
        if same_text(typed_since(el, start), text):
            return None
        now = caret(el)
        if now != last:
            still, last = time.time(), now
        time.sleep(0.03)
    value = str(R.ax_attr(el, "AXValue") or "")
    if not same_text(value.encode("utf-16-le")[:start * 2].decode("utf-16-le", "replace"), around[0]):
        # What came before has changed too, so the starting point was wrong. Only a field that holds nothing but this text
        # (everything was selected and replaced) is safe to correct; anything else is left alone.
        if same_text(value, text) or difflib.SequenceMatcher(None, value.lower(), text.lower()).ratio() < 0.8:
            return None
        start, around = 0, ("", "")
    got = typed_since(el, start)
    if not got or same_text(got, text) or difflib.SequenceMatcher(None, got.lower(), text.lower()).ratio() < 0.5:
        return None                      # right, unreadable, or not our text at all (the user clicked somewhere else)
    if R.text(R.ax_attr(el, "AXRole")) == "AXTextArea":
        size = len(got.encode("utf-16-le")) // 2
        AX.AXUIElementSetAttributeValue(el, "AXSelectedTextRange", AX.AXValueCreate(AX.kAXValueCFRangeType, (start, size)))
        AX.AXUIElementSetAttributeValue(el, "AXSelectedText", text)
        right = lambda: same_text(typed_since(el, start), text)
    else:
        # One-line fields, such as Chrome's address bar, take only a whole new value. It is built from what was there before
        # typing: the field itself can't be trusted now, because the browser keeps adding its own suggestion.
        whole = around[0] + text + around[1]
        AX.AXUIElementSetAttributeValue(el, "AXValue", whole)
        right = lambda: same_text(str(R.ax_attr(el, "AXValue") or ""), whole)
    end = time.time() + 1
    while time.time() < end:
        if right():
            return True
        time.sleep(0.05)
    return False


CHATS = {"com.apple.MobileSMS", "com.tencent.xinWeChat", "com.tencent.qq", "com.tinyspeck.slackmacgap", "com.hnc.Discord", "net.whatsapp.WhatsApp", "WhatsApp",
         "ru.keepcoder.Telegram", "com.tdesktop.Telegram", "com.microsoft.teams", "com.microsoft.teams2", "us.zoom.xos", "com.skype.skype", "com.openai.chat",
         "com.anthropic.claudefordesktop", "com.facebook.archon", "com.alibaba.DingTalkMac", "com.electron.lark", "com.bytedance.macos.feishu", "jp.naver.line.mac"}
BROWSERS = {"com.google.Chrome", "com.apple.Safari", "org.mozilla.firefox", "com.microsoft.edgemac", "company.thebrowser.Browser", "com.brave.Browser"}


# An app that is a little behind reads Shift as it is now, not as it was when Return was pressed: with a capital letter right after it, Return became
# Shift+Return in Notes, and in a chat it could go the other way and send the message. So a line break gets a moment to itself.
BREAK = 0.06


# Web pages where Return is the line break, and Shift+Return does something else: the cell above, running the cell, a soft break.
OFFICE = re.compile(r"google (sheets|docs)|google 表格|google 文档|excel|colab|jupyter|notebook|airtable", re.I)


def line_break(app, role, last, title=""):
    """How a line break is typed here: 'return', or 'shift' or 'option' with it. In a chat, Return alone sends the message, so it is never typed as part
    of a text; sending takes its own press_key, when the user asked for it. last: the break at the very end, which can be meant as Return."""
    bundle = app.get("bundle") or ""
    if bundle == "com.apple.MobileSMS":
        return "option"
    if bundle in CHATS:
        return "shift"
    if bundle in BROWSERS:                             # a web page can be a chat too; Shift+Return is a line break in all of them
        if OFFICE.search(title or ""):
            return "return"
        return "return" if last and re.match("$|AXTextField|AXComboBox|AXSearchField", role) else "shift"
    return "return"


def window_title(app):
    win = R.ax_attr(AX.AXUIElementCreateApplication(app["pid"]), "AXFocusedWindow") if app.get("pid") else None
    return (R.text(R.ax_attr(win, "AXTitle"), 200) or "") if win is not None else ""


def type_text(text):
    app = front_app()
    check_allowed(app, "typing")
    focus = focused(app)
    role = (R.text(R.ax_attr(focus, "AXRole")) or "") + (R.text(R.ax_attr(focus, "AXSubrole")) or "") if focus is not None else ""
    if "Secure" in role or typing_is_secret(front_app()):
        raise PermissionError("Refused: the cursor is in a password field. Beluga never types there.")
    if focus is not None and R.text(R.ax_attr(focus, "AXRole")) in NOT_TYPABLE:
        if app.get("bundle") in KEYS_ONLY and len(text) <= 60 and all(c in "0123456789+-*/=.()%×÷−\n " for c in text):
            for c in text.replace(" ", ""):                      # it has no text field: it takes the keys themselves
                press_key("return" if c == "\n" else c)
            return "Pressed %d keys in %s." % (len(text.replace(" ", "")), app.get("name"))
        raise RuntimeError("No text field is selected in %s, so typing would only make macOS beep. Click the field first, or, for an app that "
                           "takes plain keys, use press_key for each key." % app.get("name"))
    title = window_title(app) if "\n" in text and app.get("bundle") in BROWSERS else ""
    start, units = settled_caret(focus), len(text.encode("utf-16-le")) // 2
    around = surroundings(focus)

    def landed():
        """Have all the letters arrived? The cursor says so: Chrome shows a finished address long before it is typed, but
        its cursor stays after the typed part. None when the cursor can't be read, or return may have closed the field."""
        if start is None or text.endswith("\n"):
            return None
        now = caret(focus)
        return None if now is None else now >= start + units
    with beluga_keyboard.plain(landed):
        for i, ch in enumerate(text):
            if ch == "\n":
                how = line_break(app, role, i == len(text) - 1, title)
                time.sleep(BREAK)
                _key(36, how == "shift") if how != "option" else _key(36, False, Quartz.kCGEventFlagMaskAlternate)
                time.sleep(BREAK)
            elif ch in _US:
                _key(*_US[ch])
            else:
                _unicode(ch)  # characters with no key on a US keyboard
            time.sleep(0.012)
    fixed = repair(focus, start, text, around)
    if fixed is False:
        raise RuntimeError("The text came out scrambled in %s and I couldn't correct it: it now reads %r. Select it, then type it "
                           "again." % (app.get("name"), typed_since(focus, start)[:200]))
    return "Typed %d characters into %s.%s" % (len(text), app.get("name"), " (It came out scrambled, so I corrected it.)" if fixed else "")


KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11,
    "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21,
    "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31,
    "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42,
    ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
    "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53, "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121, "forwarddelete": 117,
}
MODS = {"cmd": Quartz.kCGEventFlagMaskCommand, "command": Quartz.kCGEventFlagMaskCommand,
        "ctrl": Quartz.kCGEventFlagMaskControl, "control": Quartz.kCGEventFlagMaskControl,
        "option": Quartz.kCGEventFlagMaskAlternate, "alt": Quartz.kCGEventFlagMaskAlternate,
        "shift": Quartz.kCGEventFlagMaskShift}


SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', "1234567890-=[]\\;',./`"))
KEY_NAMES = {"minus": "-", "plus": "+", "equals": "=", "equal": "=", "comma": ",", "period": ".", "dot": ".", "slash": "/", "asterisk": "*", "star": "*",
             "multiply": "*", "times": "*", "divide": "/", "spacebar": "space", "arrowleft": "left", "arrowright": "right", "arrowup": "up",
             "arrowdown": "down", "leftarrow": "left", "rightarrow": "right", "uparrow": "up", "downarrow": "down", "⌘": "cmd", "⇧": "shift", "⌥": "option",
             "⌃": "ctrl", "×": "*", "÷": "/", "−": "-"}


def key_of(keys):
    """'cmd+shift+n', '*', 'cmd++' or 'cmd+minus' -> (the key, [modifiers])."""
    text = keys if keys == " " else keys.replace(" ", "")
    if not text:
        raise ValueError("No key given")
    plus = text == "+" or text.endswith("++")
    parts = [KEY_NAMES.get(p.lower(), p.lower()) for p in (text[:-1] if plus else text).split("+") if p] + (["+"] if plus else [])
    key, mods = ("space" if parts[-1] == " " else parts[-1]), parts[:-1]
    if key in SHIFTED:
        key, mods = SHIFTED[key], mods + ([] if "shift" in mods else ["shift"])
    if key not in KEYCODES or any(m not in MODS for m in mods):
        raise ValueError("Unknown key combination %r. Use names like cmd+n, return, escape, tab." % keys)
    return key, mods


def press_key(keys):
    key, mods = key_of(keys)
    app = front_app()
    check_allowed(app, "the key %s" % keys)
    if set(mods) - {"shift"} and app and app.get("pid") and greyed_out(app, key, mods):
        return "%s isn't available in %s right now (it's greyed out), so I didn't press it." % (keys, app.get("name"))
    flags = 0
    for m in mods:
        flags |= MODS[m]
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, KEYCODES[key], down)
        Quartz.CGEventSetFlags(ev, flags)
        post(ev)
        time.sleep(0.03)
    return "Pressed %s in %s." % (keys, app.get("name"))


def scroll(x, y, direction="down", amount=3):
    px, py = to_screen(x, y)
    step_aside(px, py)
    el = R.element_at(px, py)
    check_allowed(app_at(px, py, el), "scrolling")
    post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (px, py), Quartz.kCGMouseButtonLeft))
    time.sleep(0.1)
    for _ in range(min(abs(int(amount)), 60)):         # one notch at a time, as a mouse wheel does: Logic ignores one big jump
        ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 1, -1 if direction == "down" else 1)
        Quartz.CGEventSetLocation(ev, (px, py))
        post(ev)
        time.sleep(0.015)
    return "Scrolled %s %d." % (direction, int(amount))


# ------------------------------------------------------ accessibility ---

ACTIONABLE = {"AXButton", "AXTextField", "AXTextArea", "AXMenuItem", "AXMenuBarItem", "AXCheckBox",
              "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXLink", "AXTab", "AXComboBox",
              "AXSearchField", "AXCell", "AXRow"}


def ui_elements(limit=60, app=None, place=None):
    app, place = app or front_app(), place or to_shot
    if not app:
        return "No front app."
    check_allowed(app, "reading its controls")
    app_el = AX.AXUIElementCreateApplication(app["pid"])
    win = R.ax_attr(app_el, "AXFocusedWindow") or R.ax_attr(app_el, "AXMainWindow")
    if win is None:
        return "%s has no open window." % app["name"]
    rows, queue, seen = [], [(win, 0)], 0
    while queue and len(rows) < limit and seen < 800:
        el, depth = queue.pop(0)
        seen += 1
        role = R.text(R.ax_attr(el, "AXRole"))
        if role in ACTIONABLE:
            info = R.describe(el)
            f = info.get("frame")
            if f and f[2] > 0 and f[3] > 0:
                cx, cy = place(f[0] + f[2] / 2.0, f[1] + f[3] / 2.0)
                rows.append("%s %r at (%d, %d)" % (role.replace("AX", ""), info.get("label") or "", cx, cy))
        if depth < 12:
            for child in (R.ax_attr(el, "AXChildren") or [])[:40]:
                queue.append((child, depth + 1))
    title = R.text(R.ax_attr(win, "AXTitle")) or ""
    return "Controls in %s window %r (screenshot coordinates):\n%s" % (
        app["name"], title, "\n".join(rows) or "none found")


def read_text():
    front = front_app()
    el = focused(front)
    if el is None:
        return "Nothing is focused."
    app = R.element_context(el)[0]
    if not app.get("pid"):
        app = front
    check_allowed(app, "reading text")
    value = R.ax_attr(el, "AXValue")
    role = R.text(R.ax_attr(el, "AXRole"))
    s = "" if value is None else str(value)
    return "Focused %s in %s contains %d characters:\n%s" % (role, app.get("name"), len(s), s[:2000])


def point_at(x, y, label=""):
    """Circle a spot on screen for the user. Nothing is clicked."""
    px, py = QUIET.to_screen(x, y) if QUIET.on and QUIET.app else to_screen(x, y)
    body = json.dumps({"x": px, "y": py, "label": label}).encode()
    req = urllib.request.Request("http://127.0.0.1:%s/api/point" % os.environ.get("BELUGA_PORT", "8770"), data=body,
                                 headers={"Content-Type": "application/json"})
    shown = json.loads(urllib.request.urlopen(req, timeout=10).read()).get("shown")
    return "A circle is showing there now." if shown else "Beluga's panel isn't open, so no circle is showing."


def take_notes(title="", where="call", how="live"):
    body = json.dumps({"title": title, "where": where, "how": how, "quiet": QUIET.on}).encode()
    req = urllib.request.Request("http://127.0.0.1:%s/api/notes/start" % os.environ.get("BELUGA_PORT", "8770"), data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=40).read())
    except urllib.error.HTTPError as e:
        return "Not started: " + json.loads(e.read()).get("error", "unknown")
    if r.get("how") == "background":
        return ("Beluga is listening now and keeps the notes to itself. When they finish, it offers to put the summary in "
                "Notes. Tell the user in one short sentence.")
    return "The note %r is open and Beluga is listening now. Tell the user in one short sentence." % r["title"]


def listen(seconds=12):
    """Hear what the front app is playing, for a few seconds, and say which language it's in. The sound is deleted at once."""
    app = QUIET.app if QUIET.on and QUIET.app else front_app()
    check_allowed(app, "listening")
    bundle = app.get("bundle") or app.get("bundle_id")
    if not bundle:
        raise RuntimeError("Beluga can't tell which app is in front, so it can't listen to it.")
    seconds = min(max(float(seconds or 12), 4), 30)
    ears = subprocess.Popen([os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "hear_apps"), bundle], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    too_long = threading.Timer(seconds + 8, ears.kill)
    too_long.start()
    try:
        pcm = ears.stdout.read(int(seconds * 16000) * 2)
    finally:
        too_long.cancel()
        ears.kill()
        ears.wait()
    if len(pcm) < 16000 * 2 or max(pcm) == 0:
        return "%s isn't playing any sound." % app["name"]
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(pcm)
    req = urllib.request.Request("http://127.0.0.1:%s/api/transcribe?mode=notes" % os.environ.get("BELUGA_PORT", "8770"),
                                 data=out.getvalue(), headers={"Content-Type": "audio/wav"})
    r = json.loads(urllib.request.urlopen(req, timeout=60).read())
    words = (r.get("text") or "").strip()
    if not words or (r.get("no_speech", 1) > 0.6 and r.get("logprob", -9) < -0.7) or r.get("logprob", -9) < -1.2:
        return "Beluga heard sound but no clear words, perhaps music. Skip ahead a little and listen again."
    chinese, english = len(re.findall(r"[\u3400-\u9fff]", words)), len(re.findall(r"[A-Za-z]+", words))
    kind = "Chinese" if chinese > english * 2 else "English" if not chinese else "a mix of Chinese and English"
    return "Spoken in %s. Heard: %s" % (kind, words[:300])


def read_book(title, start_over=False):
    body = json.dumps({"title": title, "restart": bool(start_over)}).encode()
    req = urllib.request.Request("http://127.0.0.1:%s/api/book/open" % os.environ.get("BELUGA_PORT", "8770"), data=body,
                                 headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=10).read())
    if r.get("opened"):
        return "Opening %s (%d pages). Beluga reads it now. Tell the user in one short sentence." % (r["title"], r["pages"])
    if r.get("title"):
        return "Found %s, but Beluga's panel isn't open, so it can't be shown." % r["title"]
    if not r.get("titles"):
        return "There are no books in Beluga's library yet."
    hint = " %s sounds closest, and speech recognition often writes a title with other characters: if that fits, call this again with it." % r["perhaps"] if r.get("perhaps") else ""
    return "No single book matches %r.%s The library has:\n%s" % (title, hint, "\n".join(r["titles"]))


def melody_from_recording(file, bpm=None):
    req = urllib.request.Request("http://127.0.0.1:%s/api/melody" % os.environ.get("BELUGA_PORT", "8770"),
                                 data=json.dumps({"file": file, "bpm": bpm}).encode(), headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=280).read())
    if r.get("notes"):
        return ("%s: %d notes in %s at %d BPM, saved as %s. Beluga's panel now plays them and offers to open them in Logic Pro. Tell the user "
                "in one short sentence, then end your turn." % (r["name"], r["notes"], r["key"], r["bpm"], r["midi"]))
    if r.get("choices"):
        return "Several recordings fit. Call this again with the path of the one they clearly meant, or ask which one:\n" + "\n".join(r["choices"])
    if r.get("error"):
        return "That recording can't be turned into notes. Tell the user why, and don't try another way: " + r["error"]
    return "There is no recording with that name on this Mac. Ask the user what the file is called."


# ----------------------------------------------------------------- MCP ---

def schema(props=None, required=()):
    return {"type": "object", "properties": props or {}, "required": list(required),
            "additionalProperties": False}


XY = {"x": {"type": "integer", "description": "x in screenshot pixels"},
      "y": {"type": "integer", "description": "y in screenshot pixels"}}
TOOLS = [
    {"name": "screenshot", "description": "See the whole screen now.", "inputSchema": schema()},
    {"name": "click", "description": "Click at a point from the latest screenshot. Returns a new screenshot.",
     "inputSchema": schema(dict(XY, button={"type": "string", "enum": ["left", "right"]},
                                double={"type": "boolean"}), ["x", "y"])},
    {"name": "drag", "description": "Press at one point, move to another and let go, for sliders, handles, notes in a music editor "
     "or moving something. Returns a new screenshot. To undo a wrong drag, press cmd+z.",
     "inputSchema": schema(dict(XY, to_x={"type": "number"}, to_y={"type": "number"}), ["x", "y", "to_x", "to_y"])},
    {"name": "game_round", "description": "Rock, paper, scissors: counts down on screen and returns the picture of the user's hand from the "
     "front app's window at Shoot. new_game: true for the first round.",
     "inputSchema": schema({"new_game": {"type": "boolean"}})},
    {"name": "live_camera", "description": "Show the user their live camera in one step (QuickTime Player, nothing is recorded), or turn it off again "
     "when you are done with it. Returns a new screenshot when it turns on.", "inputSchema": schema({"on": {"type": "boolean"}}, ["on"])},
    {"name": "game_score", "description": "Rock, paper, scissors: give the hand the user showed, and the computer shows who won and keeps "
     "the score.", "inputSchema": schema({"hand": {"type": "string", "enum": ["rock", "paper", "scissors", "unclear"]}}, ["hand"])},
    {"name": "hover", "description": "Rest the pointer on a spot without clicking, to see a tooltip or a control's value. Returns a "
     "new screenshot.", "inputSchema": schema(XY, ["x", "y"])},
    {"name": "look_closer", "description": "See one part of the screen enlarged, to read small text or aim at small controls. x and y "
     "are the top left corner, in screenshot coordinates.",
     "inputSchema": schema(dict(XY, width={"type": "number"}, height={"type": "number"}), ["x", "y", "width", "height"])},
    {"name": "type_text", "description": "Type text into the focused field of the front app. Line breaks in it never send a chat message; to send one, when the user "
     "asked for that, press return with press_key. Returns a new screenshot.",
     "inputSchema": schema({"text": {"type": "string"}}, ["text"])},
    {"name": "press_key", "description": "Press a key or shortcut, e.g. cmd+n, return, escape. Returns a new screenshot.",
     "inputSchema": schema({"keys": {"type": "string"}}, ["keys"])},
    {"name": "scroll", "description": "Scroll at a point. Returns a new screenshot.",
     "inputSchema": schema(dict(XY, direction={"type": "string", "enum": ["up", "down"]},
                                amount={"type": "integer"}), ["x", "y", "direction"])},
    {"name": "open_app", "description": "Open or bring forward any app by its name, e.g. Notes, Logic Pro X, Google Chrome. Returns a new screenshot.",
     "inputSchema": schema({"name": {"type": "string"}}, ["name"])},
    {"name": "ui_elements", "description": "List buttons, fields and menus in the front window with their screenshot coordinates.",
     "inputSchema": schema()},
    {"name": "check_pitch", "description": "Measure a vocal recording: every sung note with its time, name and how many cents "
     "sharp (+) or flat (-) it is, for pitch correction (修音). Give the audio file's path. cents: how far off counts as off "
     "(25 unless the user's way says otherwise). before: the untuned file, to compare after tuning; it then lists which held notes still need work.",
     "inputSchema": schema({"file": {"type": "string"}, "cents": {"type": "number"}, "before": {"type": "string"}}, ["file"])},
    {"name": "capture_screen", "description": "Save a screenshot or a short screen recording as a file for the user, and get its "
     "location. Always use this instead of the Mac's own capture shortcuts or toolbar.",
     "inputSchema": schema({"kind": {"type": "string", "enum": ["screenshot", "recording"]}, "seconds": {"type": "number"}}, ["kind"])},
    {"name": "listen", "description": "Hear what the front app is playing (not the microphone) for a few seconds, and learn "
     "which language is spoken and some of the words. Works when the Mac is muted. Use it to check a story, episode or video "
     "really is in the language the user wants: start it playing first, and pause it afterwards.",
     "inputSchema": schema({"seconds": {"type": "number"}})},
    {"name": "wait_for_page", "description": "Wait until a page that is still loading has changed and settled (at most 15 "
     "seconds), then see it. Every action already waits for the screen to settle and shows it to you, so use this only when that picture shows "
     "a page still loading, never just to be safe.",
     "inputSchema": schema({"seconds": {"type": "number"}})},
    {"name": "hands_off", "description": "Turn hands-off on when the user says they're using their mouse or keyboard and you "
     "must not take it, or asks you to work in the background; turn it off when they say you may use it again.",
     "inputSchema": schema({"on": {"type": "boolean"}}, ["on"])},
    {"name": "take_notes", "description": "Take live notes of a conversation in a new Apple Note: Beluga listens to the "
     "people talking and writes short notes by itself until the user stops it. where: 'call' (the default: hears the "
     "room through the microphone plus Zoom, Teams, Webex, Slack, FaceTime and similar apps), 'browser' (a call in a web "
     "browser, such as Google Meet), 'room' (in person only), or 'everything' (all sound this Mac plays, such as a webinar). "
     "how: 'live' (the default: writes into Apple Notes, also called notepad, while people talk) or 'background' (opens "
     "nothing, and offers the summary for Notes when the meeting ends; use it when they say background, quietly, "
     "afterwards, or only want a summary).",
     "inputSchema": schema({"title": {"type": "string"}, "where": {"type": "string",
                            "enum": ["call", "browser", "room", "everything"]},
                            "how": {"type": "string", "enum": ["live", "background"]}})},
    {"name": "read_book", "description": "Read a picture book from this Mac to a child: shows each page, reads it aloud "
     "and asks the child questions. Give the title as the user said it, in any language.",
     "inputSchema": schema({"title": {"type": "string"}, "start_over": {"type": "boolean"}}, ["title"])},
    {"name": "point_at", "description": "Circle one spot on the user's screen with a short label, without clicking. "
     "Use it when the user asks where something is, or asks you to show or teach them how to do something themselves.",
     "inputSchema": schema({"x": {"type": "number"}, "y": {"type": "number"}, "label": {"type": "string"}}, ["x", "y"])},
    {"name": "read_text", "description": "Read the text of the focused text field or document, to check your work.",
     "inputSchema": schema()},
    {"name": "start_hum_capture", "description": "Record the user humming or singing a melody, to turn it into notes for Logic Pro. Beluga's own panel "
     "sets the tempo, clicks one bar as a metronome, records them singing to it, and has hum2midi write the notes. It plays them a C to start from. Give bpm, and start_note (like F sharp or B flat, when they want another one), only if they said them (slow is 50, medium 80, fast 110): the panel asks for the tempo if it's missing. "
     "Don't open Logic or make a beat first.", "inputSchema": schema({"bpm": {"type": "number"}, "start_note": {"type": "string"}})},
    {"name": "melody_from_recording", "description": "Turn the melody in a recording that is already on this Mac (a voice memo, a hummed or sung "
     "take, one instrument) into notes and a MIDI file. Beluga finds the file by its name; a full path works too. Give bpm only if they said a "
     "tempo. It works for one voice, not for a whole song with a band.",
     "inputSchema": schema({"file": {"type": "string"}, "bpm": {"type": "number"}}, ["file"])},
    {"name": "start_dictation", "description": "Use when the user wants to dictate: after the cursor is in the "
     "right text area (e.g. a new note), call this so Beluga types everything they say next, until they say done.",
     "inputSchema": schema()},
    {"name": "view_photo", "description": "See the photo the user just showed through the Mac's camera (for example their phone screen).",
     "inputSchema": schema()},
    {"name": "remember", "description": "Save a fact ONLY when the user explicitly asks you to remember it.",
     "inputSchema": schema({"scope": {"type": "string", "enum": ["grocery", "music", "playlist", "email", "notes", "general"]},
                            "subject": {"type": "string", "description": "who or what, e.g. household"},
                            "property": {"type": "string", "description": "e.g. oat milk preference"},
                            "value": {"type": "string", "description": "e.g. unsweetened"}},
                           ["scope", "subject", "property", "value"])},
    {"name": "undo_remember", "description": "Take back the last fact you saved, when the user says undo or that it was wrong.",
     "inputSchema": schema()},
    {"name": "forget", "description": "Delete what the user asks you to forget. kind 'facts' (the default) deletes saved facts so "
     "they are never used again. kind 'past tasks' deletes summaries of earlier tasks ('everything' for all): call it once to "
     "count, ask the user, and call it again with confirmed=true only after they say yes.",
     "inputSchema": schema({"what": {"type": "string"}, "kind": {"type": "string", "enum": ["facts", "past tasks"]},
                            "confirmed": {"type": "boolean"}}, ["what"])},
    {"name": "taught_tasks", "description": "Tasks the user taught you: list them, show one's steps, or roll_back to an earlier "
     "version (the previous one unless they give a number).",
     "inputSchema": schema({"action": {"type": "string", "enum": ["list", "show", "roll_back"]}, "name": {"type": "string"},
                            "version": {"type": "integer"}}, ["action"])},
    {"name": "workflow_picture", "description": "See one reference picture of a saved workflow, when its procedure lists any.",
     "inputSchema": schema({"workflow": {"type": "string"}, "number": {"type": "integer"}}, ["workflow", "number"])},
    {"name": "recall", "description": "Look up saved facts and past tasks, with source and date, to answer why or what happened before. "
     "It also returns what was done in the earlier conversation that fits best: call it first when the user wants to go on with "
     "something that isn't in this conversation.",
     "inputSchema": schema({"query": {"type": "string"}}, ["query"])},
]


def card(text, seconds=2.0):
    req = urllib.request.Request("http://127.0.0.1:%s/api/card" % os.environ.get("BELUGA_PORT", "8770"),
                                 data=json.dumps({"text": text, "seconds": seconds}).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()


CAMERA = os.path.join(STATE, "camera-window.json")     # while Beluga shows the live camera: what it opened
QUICKTIME = "com.apple.QuickTimePlayerX"


def _player():
    found = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(QUICKTIME)
    return found[0] if found else None


def _player_windows():
    app = _player()
    return [w for w in R.ax_attr(AX.AXUIElementCreateApplication(app.processIdentifier()), "AXWindows") or []] if app else []


def _camera_window(title=None):
    """The recording window: the one with this title, or else the standard window in front."""
    for w in _player_windows():
        size = R.ax_frame(w)
        if R.text(R.ax_attr(w, "AXSubrole")) == "AXStandardWindow" and R.ax_attr(w, "AXCloseButton") is not None and size and size[3] > 150 \
                and title in (None, R.text(R.ax_attr(w, "AXTitle")) or ""):
            return w
    return None


def live_camera(on=True):
    """The user's live camera in QuickTime Player's recording window, without recording. Photo Booth would also show their saved photos."""
    if on:
        was_open, before = _player() is not None, len(_player_windows())
        if "quicktime player" in blocked_apps():
            raise PermissionError("Refused: the user opted QuickTime Player out of Beluga's control.")
        if subprocess.call(["open", "-b", QUICKTIME]) != 0:
            raise RuntimeError("QuickTime Player isn't on this Mac.")
        item, end = None, time.time() + 6
        while item is None and time.time() < end:           # its own menu item, so the shortcut can't land in another app
            if _player() is not None:
                quiet = beluga_quiet.Quiet(sys.modules[__name__])
                quiet.app = R.app_for_pid(_player().processIdentifier())
                item = quiet.menu_item("n", {"cmd", "option"})
            if item is None:
                time.sleep(0.15)
        if item is None:
            raise RuntimeError("QuickTime Player has no New Movie Recording right now.")
        AX.AXUIElementPerformAction(item, "AXPress")
        window, end = None, time.time() + 6
        while window is None and time.time() < end:
            time.sleep(0.15)
            window = _camera_window()
        if window is None:
            raise RuntimeError("The camera window didn't open. Look at the screen: macOS may be asking for the camera.")
        with open(CAMERA, "w") as f:
            json.dump({"title": R.text(R.ax_attr(window, "AXTitle")) or "", "was_open": was_open and before > 0}, f)
        return "The live camera is on, in QuickTime Player. Nothing is being recorded."
    try:
        with open(CAMERA) as f:
            mine = json.load(f)
    except (OSError, ValueError):
        return "The camera wasn't on."
    os.remove(CAMERA)
    window = _camera_window(mine["title"])
    if window is not None:
        AX.AXUIElementPerformAction(R.ax_attr(window, "AXCloseButton"), "AXPress")
    if not mine["was_open"] and _player() is not None:
        time.sleep(0.4)
        if not _player_windows():
            _player().terminate()                          # nothing else is open in it, so it closes too
    return "The camera is off."


def game_round(fresh=False):
    """Pick first, count down, then look once. The picture is only of the app in front, and it isn't kept."""
    why = capture_paused()
    app = front_app()
    if why or not app:
        raise RuntimeError("Screen capture is paused because %s." % why if why else "Call live_camera first, so the camera shows.")
    check_allowed(app, "looking for your hand")
    hand, number = GAME.pick(bool(fresh))
    for word in ("Rock…", "Paper…", "Scissors…"):
        card(word, 1.2)
        time.sleep(0.8)
    card("Shoot!", 1.2)
    time.sleep(0.45)
    mine = [w for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
            if w.get("kCGWindowOwnerPID") == app["pid"] and w.get("kCGWindowLayer", 0) == 0 and w["kCGWindowBounds"]["Height"] > 120]
    if not mine:
        raise RuntimeError("%s has no window to look at." % app.get("name"))
    img = Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, mine[0]["kCGWindowNumber"],
                                         Quartz.kCGWindowImageBoundsIgnoreFraming)
    w, h = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
    k = min(1.0, 900.0 / max(w, h))
    return as_image(R.scale_image(img, int(w * k), int(h * k)), "Round %d, at the moment of Shoot. Beluga's hand was picked before this "
                    "picture and is kept secret until you score. Which hand does the user show? Call game_score." % number)


def view_photo():
    path = os.path.join(STATE, "camera", "photo.jpg")
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 15 * 60:
        return [{"type": "text", "text": "No recent photo. Ask the user to show it again with the camera button."}]
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    age = int(time.time() - os.path.getmtime(path))
    return [{"type": "image", "data": data, "mimeType": "image/jpeg"},
            {"type": "text", "text": "Photo the user showed through the camera %d seconds ago." % age}]


def after(message):
    settle()
    return [{"type": "text", "text": message}] + (QUIET.screenshot() if QUIET.on else screenshot())


def capture_screen(kind="screenshot", seconds=5):
    """Save a picture or a short video of the screen, and say exactly where it is."""
    why = capture_paused()
    if why:
        raise PermissionError("Refused: screen capture is paused because %s." % why)
    video = kind == "recording"
    folder = os.path.expanduser("~/Movies/Beluga" if video else "~/Pictures/Beluga")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d at %H.%M.%S")
    path = os.path.join(folder, ("Recording " if video else "Screenshot ") + stamp + (".mov" if video else ".png"))
    length = int(min(max(float(seconds or 5), 1), 60))
    subprocess.run(["screencapture", "-x"] + (["-v", "-V", str(length)] if video else []) + [path], timeout=length + 30,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(path) or os.path.getsize(path) < 1000:
        raise RuntimeError("The %s wasn't saved." % ("recording" if video else "screenshot"))
    where = path.replace(os.path.expanduser("~"), "~")
    return "Saved %s to %s (%.1f MB)." % ("a %d-second recording" % length if video else "the screenshot", where, os.path.getsize(path) / 1e6)


def check_pitch(path, off=25, before=""):
    """The sung notes of a recording, and with before (the untuned file) what changed, note by note."""
    paths = [os.path.expanduser(p.strip()) for p in (path, before or "") if p.strip()]
    for p in paths:
        if not os.path.isfile(p):
            raise RuntimeError("There is no file at %s." % p)
    runs = [subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "scripts", "beluga_pitch.py"), p, "--off", str(off)],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) for p in paths]
    read = []
    for run in runs:
        try:
            r = json.loads(run.communicate(timeout=240)[0].decode() or '{"error": "the file could not be read"}')
        except subprocess.TimeoutExpired:
            run.kill()
            raise RuntimeError("Measuring that file took too long.")
        if r.get("error"):
            raise RuntimeError(r["error"])
        read.append(r)
    return pitch_report(read[0], read[1] if before else None)


def pitch_report(now, was=None):
    long = lambda n: n["end"] - n["start"] >= 0.2
    count = lambda r: "%d of %d notes of 0.2 s or longer are more than %d cents off (all notes: %d of %d)" % (
        sum(n["off"] for n in r["notes"] if long(n)), sum(map(long, r["notes"])), r["limit_cents"], r["off"], len(r["notes"]))
    lines, again = [], []
    for n in now["notes"]:
        line = "%6.2f s  %.2f s long  %-4s %+d cents%s" % (n["start"], n["end"] - n["start"], n["note"], n["cents"], "  OFF" if n["off"] else "")
        if was:
            over = lambda m: min(m["end"], n["end"]) - max(m["start"], n["start"])
            old = max(was["notes"], key=over)
            if over(old) > 0:
                # semitones apart count too: a note that snapped to the wrong neighbour reads as in tune
                worse = old["note"] == n["note"] and abs(n["cents"]) > abs(old["cents"]) + 10
                line += "  (was %s %+d%s)" % (old["note"], old["cents"], ", WORSE" if worse else "" if old["note"] == n["note"] else ", another note now")
                if long(n) and (n["off"] or worse and abs(n["cents"]) > 15):
                    again.append(line.strip())
        lines.append(line)
    if not was:
        return "%s, at A = 440 Hz. The singer's overall tuning is %+d cents.\n%s" % (count(now), now["tuning_cents"], "\n".join(lines[:400]))
    return "Before: %s.\nNow: %s.\nNotes of 0.2 s or longer to look at again: %s\n\nEvery note now:\n%s" % (
        count(was), count(now), "none" if not again else "\n  " + "\n  ".join(again), "\n".join(lines[:400]))


def glance():
    """A tiny grey copy of what Beluga is looking at, to notice change."""
    if QUIET.on and QUIET.app:
        f = QUIET.frame()
        img = Quartz.CGWindowListCreateImage(Quartz.CGRectMake(*f), Quartz.kCGWindowListOptionOnScreenOnly, 0, 0)
    else:
        img = Quartz.CGDisplayCreateImage(main_display()[0])
    small = R.scale_image(img, 96, 60)
    return bytes(Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(small)))


def differs(a, b):
    return len(a) != len(b) or sum(abs(x - y) > 24 for x, y in zip(a[::4], b[::4])) > len(a) / 4 * 0.02


shown = {"at": 0, "look": None, "restless": False}     # what the model saw last, to notice what changed since


def settle():
    """After an action, until the screen holds still: 0.6 s when nothing moves, 1.5 s at most, and never long beside a video."""
    try:
        time.sleep(0.35)
        end, last = time.time() + (0.25 if shown["restless"] else 1.15), glance()
        while True:
            time.sleep(0.2)
            now = glance()
            still = not differs(last, now)
            last = now
            if still or time.time() >= end:
                break
        shown.update(at=time.time(), look=last, restless=not still)
    except Exception:
        time.sleep(0.25)              # no picture: the screenshot that follows says why
        shown["look"] = None


def wait_for_page(seconds=8):
    """Wait until the screen has changed since the picture before, and settled. A page that just sits there isn't waited for to the end:
    most often it was ready already."""
    start = time.time()
    last = glance()
    first = shown["look"] if shown["look"] and start - shown["at"] < 60 else last
    end, changed, calm = start + min(max(float(seconds), 1), 15), differs(first, last), 0
    while time.time() < end:
        time.sleep(0.3)
        now = glance()
        changed = changed or differs(first, now)
        calm = 0 if differs(last, now) else calm + 1
        last = now
        if calm >= 2 and (changed or time.time() - start >= STILL):
            break
    shown.update(at=time.time(), look=last)
    if changed:
        return "The page changed and settled." if calm >= 2 else "The page is still changing."
    return "Nothing changed in %d seconds. If the picture shows the page, go on. If it shows it's still loading, wait once more." % round(time.time() - start)


def hands_off(on):
    QUIET.on = bool(on)
    if QUIET.on:
        return ("Hands-off is on. Open the app again with open_app: from now on tools work in it behind the user's windows, "
                "without their pointer or keyboard.")
    return "Hands-off is off. Tools use the real pointer and keyboard again."


def quietly(name, a):
    """The same tools, hands-off."""
    if name == "screenshot":
        return QUIET.screenshot()
    if name in ("drag", "hover"):
        raise RuntimeError("That needs the pointer, and the user asked you not to take it. Use a menu or a field, or tell them.")
    if name == "look_closer":
        return QUIET.screenshot()          # the app being worked on may be behind others
    if name == "click":
        return after(QUIET.click(a["x"], a["y"], a.get("button", "left"), bool(a.get("double"))))
    if name == "type_text":
        return after(QUIET.type(a["text"]))
    if name == "press_key":
        return after(QUIET.press(a["keys"]))
    if name == "scroll":
        return after(QUIET.scroll(a["x"], a["y"], a.get("direction", "down"), a.get("amount", 3)))
    if name == "open_app":
        return after(QUIET.open(a["name"]))
    if name == "ui_elements":
        QUIET.need_app()
        return [{"type": "text", "text": ui_elements(app=QUIET.app, place=QUIET.to_shot)}]
    el = QUIET.target()
    text = QUIET.value(el) if el is not None else ""
    return [{"type": "text", "text": "The text field in %s contains %d characters:\n%s" % (QUIET.app["name"], len(text), text[:2000])}]


def call(name, a):
    if name == "hands_off":
        return [{"type": "text", "text": hands_off(a.get("on", True))}]
    if QUIET.on and name in ("screenshot", "hover", "drag", "look_closer", "click", "type_text", "press_key", "scroll", "open_app", "ui_elements", "read_text"):
        return quietly(name, a)
    if name == "screenshot":
        return screenshot()
    if name == "hover":
        return after(hover(a["x"], a["y"]))
    if name == "drag":
        return after(drag(a["x"], a["y"], a["to_x"], a["to_y"]))
    if name == "look_closer":
        return look_closer(a["x"], a["y"], a["width"], a["height"])
    if name == "click":
        return after(click(a["x"], a["y"], a.get("button", "left"), bool(a.get("double"))))
    if name == "type_text":
        return after(type_text(a["text"]))
    if name == "press_key":
        return after(press_key(a["keys"]))
    if name == "scroll":
        return after(scroll(a["x"], a["y"], a.get("direction", "down"), a.get("amount", 3)))
    if name == "open_app":
        return after(open_app(a["name"]))
    if name == "ui_elements":
        return [{"type": "text", "text": ui_elements()}]
    if name == "check_pitch":
        return [{"type": "text", "text": check_pitch(a["file"], a.get("cents", 25), a.get("before", ""))}]
    if name == "listen":
        return [{"type": "text", "text": listen(a.get("seconds", 12))}]
    if name == "capture_screen":
        return [{"type": "text", "text": capture_screen(a.get("kind", "screenshot"), a.get("seconds", 5))}]
    if name == "wait_for_page":
        return [{"type": "text", "text": wait_for_page(a.get("seconds", 8))}] + (QUIET.screenshot() if QUIET.on else screenshot())
    if name == "take_notes":
        return [{"type": "text", "text": take_notes(a.get("title", ""), a.get("where", "call"), a.get("how", "live"))}]
    if name == "read_book":
        return [{"type": "text", "text": read_book(a["title"], a.get("start_over"))}]
    if name == "point_at":
        return [{"type": "text", "text": point_at(a["x"], a["y"], a.get("label", ""))}]
    if name == "read_text":
        return [{"type": "text", "text": read_text()}]
    if name == "live_camera":
        said = live_camera(bool(a.get("on", True)))
        if QUIET.on and a.get("on", True) and _player() is not None:
            QUIET.app = R.app_for_pid(_player().processIdentifier())
        return after(said) if a.get("on", True) else [{"type": "text", "text": said}]
    if name == "game_round":
        return game_round(a.get("new_game"))
    if name == "game_score":
        shown, told = GAME.score(a.get("hand"))
        card(shown, 4)
        time.sleep(2.2)
        return [{"type": "text", "text": told}]
    if name == "view_photo":
        return view_photo()
    if name == "melody_from_recording":
        return [{"type": "text", "text": melody_from_recording(a["file"], a.get("bpm"))}]
    if name == "start_hum_capture":
        return [{"type": "text", "text": "Beluga's panel now takes them through it, step by step: tempo, clicks, humming, the notes, Logic Pro. "
                 "End your turn with one short sentence."}]
    if name == "start_dictation":
        if QUIET.on:
            raise RuntimeError("Dictation types where the user's own cursor is, so it can't run behind their windows. Ask them to click where the words should "
                               "go and say \"you can use my keyboard, take dictation here\".")
        app = front_app()
        check_allowed(app, "dictation")
        return [{"type": "text", "text": "Dictation is on: as the user talks, Beluga's panel types each phrase into %s "
                 "at the cursor until they say they're done. Tell them in one short sentence that you're ready, then "
                 "end your turn." % (app or {}).get("name", "the front app")}]
    if name == "remember":
        return [{"type": "text", "text": memory.remember(a.get("scope", "general"), a["subject"], a["property"], a["value"])}]
    if name == "forget":
        text = memory.forget_past(a["what"], bool(a.get("confirmed"))) if a.get("kind") == "past tasks" else memory.forget(a["what"])
        return [{"type": "text", "text": text}]
    if name == "undo_remember":
        return [{"type": "text", "text": memory.undo()}]
    if name == "taught_tasks":
        return [{"type": "text", "text": memory.procedures(a["action"], a.get("name", ""), a.get("version"))}]
    if name == "workflow_picture":
        import beluga_workflows as flows
        what, jpeg = flows.picture(str(a["workflow"]), a["number"])
        return [{"type": "image", "data": base64.b64encode(jpeg).decode(), "mimeType": "image/jpeg"},
                {"type": "text", "text": "An earlier time this worked, just after: %s. It is not the screen now." % what}]
    if name == "recall":
        return [{"type": "text", "text": memory.recall(a.get("query", ""))}]
    raise ValueError("Unknown tool %s" % name)


def reply(msg_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()


def handle(msg):
    method, msg_id = msg.get("method"), msg.get("id")
    if msg_id is None:
        return  # notifications such as notifications/initialized
    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
        reply(msg_id, {"protocolVersion": version, "capabilities": {"tools": {}},
                       "serverInfo": {"name": "beluga", "version": R.VERSION}})
    elif method == "tools/list":
        reply(msg_id, {"tools": TOOLS})
    elif method == "tools/call":
        params = msg.get("params") or {}
        name, args = params.get("name"), params.get("arguments") or {}
        began = time.time()
        try:
            content = call(name, args)
            log({"tool": name, "args": {k: v for k, v in args.items()}, "ok": True, "took": round(time.time() - began, 2)})
            reply(msg_id, {"content": content, "isError": False})
        except Exception as e:
            log({"tool": name, "args": args, "ok": False, "error": str(e), "took": round(time.time() - began, 2)})
            reply(msg_id, {"content": [{"type": "text", "text": str(e)}], "isError": True})
    elif method == "ping":
        reply(msg_id, {})
    else:
        reply(msg_id, error={"code": -32601, "message": "Method not found: %s" % method})


QUIET = beluga_quiet.Quiet(sys.modules[__name__])


def main():
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))       # Stop: your keyboard and the mouse button are put back on the way out
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        handle(msg)


if __name__ == "__main__":
    main()

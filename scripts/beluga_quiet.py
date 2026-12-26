"""Hands-off control: Beluga works in an app behind your windows while you keep your mouse and keyboard.

The normal tools move the real pointer and type real keys. These do the same jobs without either:
  - screenshots show only the target app's window, even when other windows cover it
  - a click presses the control under that point through Accessibility; the pointer stays where you have it
  - text goes straight into the field; shortcuts are pressed as menu items; other keys go to that app only
When an app offers no such way, the tool says so, and Beluga tells you which step needs your cursor.
"""
import os
import subprocess
import time

import AppKit
import ApplicationServices as AX
import Quartz

TEXT_ROLES = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"}
NEEDS_YOU = "This step needs the real cursor, which is yours right now. "


class Quiet(object):
    def __init__(self, tools):
        self.T, self.R = tools, tools.R
        self.on = os.environ.get("BELUGA_HANDS_OFF") == "1"
        self.app = None          # {"pid", "name", "bundle"} of the app Beluga is working in
        self.field = None        # the text field it last clicked into

    # ---- the app and its window -------------------------------------------
    def open(self, name):
        T = self.T
        target = T.APPS.get(name.strip().lower())
        if target is None and name.strip().lower() in T.blocked_apps():
            raise PermissionError("Refused: the user opted %s out of Beluga's control." % name)
        path = None
        if target is None:                               # the name people use, not only the one on the disk; and the app's id, because its name depends on the language
            path, near = T.find_app(name)
            bundle = AppKit.NSBundle.bundleWithPath_(path) if path else None
            target = bundle.bundleIdentifier() if bundle is not None else None
            if path and (T.app_title(path).lower() in T.blocked_apps() or (target or "").lower() in T.blocked_apps()):
                raise PermissionError("Refused: the user opted %s out of Beluga's control." % name)
        if subprocess.call(["open", "-g"] + (["-a", path] if path else ["-b", target] if target else ["-a", name.strip()]), stderr=subprocess.DEVNULL) != 0:
            raise RuntimeError("No app called %r on this Mac." % name)
        want, end = name.strip().lower(), time.time() + 20
        while time.time() < end:
            for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications():
                if (target and a.bundleIdentifier() == target) or (not target and want in (a.localizedName() or "").lower()
                                                                   and a.activationPolicy() == 0):
                    self.app = {"pid": a.processIdentifier(), "name": a.localizedName(), "bundle": a.bundleIdentifier()}
                    self.field = None
                    if self.window() is not None:
                        T.check_allowed(self.app, "opening")
                        return "Opened %s behind your windows." % name
            AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.2))
        raise RuntimeError("%s has no window I can use in the background." % name)

    def need_app(self):
        if self.app is None:
            raise RuntimeError("Open the app first with open_app; hands-off tools work in one app at a time.")
        self.T.check_allowed(self.app, "working in the background")
        return AX.AXUIElementCreateApplication(self.app["pid"])

    def window(self):
        app = AX.AXUIElementCreateApplication(self.app["pid"])
        wins = self.R.ax_attr(app, "AXWindows") or []
        for w in [self.R.ax_attr(app, "AXFocusedWindow"), self.R.ax_attr(app, "AXMainWindow")] + list(wins):
            f = self.R.ax_frame(w) if w is not None else None
            if f and f[2] > 120 and f[3] > 80 and not self.R.ax_attr(w, "AXMinimized"):
                return w, f
        return None

    def frame(self):
        found = self.window()
        if found is None:
            raise RuntimeError("%s has no open window (it may be minimized)." % self.app["name"])
        return found[1]

    def size(self, f):
        w = min(self.T.SHOT_WIDTH, int(f[2]))
        return w, int(round(f[3] * w / f[2]))

    def to_screen(self, x, y):
        f = self.frame()
        w, h = self.size(f)
        return f[0] + float(x) * f[2] / w, f[1] + float(y) * f[3] / h

    def to_shot(self, px, py):
        f = self.frame()
        w, h = self.size(f)
        return int(round((px - f[0]) * w / f[2])), int(round((py - f[1]) * h / f[3]))

    def secure(self, el):
        role = " ".join(self.R.text(self.R.ax_attr(el, k)) or "" for k in ("AXRole", "AXSubrole")) if el is not None else ""
        return "Secure" in role

    def screenshot(self):
        self.T.can_see()
        app = self.need_app()
        win, f = self.window() or (None, None)
        if win is None:
            raise RuntimeError("%s has no open window." % self.app["name"])
        title = (self.R.text(self.R.ax_attr(win, "AXTitle"), 200) or "").lower()
        if self.secure(self.R.ax_attr(app, "AXFocusedUIElement")) or self.T.title_is_secret(title):
            return [{"type": "text", "text": "Screen capture is paused because this looks like a sign-in or payment page. "
                     "Ask the user to finish that themselves."}]
        wid = None
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []:
            b = w.get("kCGWindowBounds") or {}
            if w.get("kCGWindowOwnerPID") == self.app["pid"] and w.get("kCGWindowLayer", 0) == 0 \
                    and abs(b.get("X", 0) - f[0]) < 3 and abs(b.get("Y", 0) - f[1]) < 3 and abs(b.get("Width", 0) - f[2]) < 3:
                wid = w["kCGWindowNumber"]
                break
        img = Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, wid,
                                             Quartz.kCGWindowImageBoundsIgnoreFraming) if wid else None
        if img is None:
            raise RuntimeError("I can't see %s's window in the background." % self.app["name"])
        w, h = self.size(f)
        return self.T.as_image(self.R.scale_image(img, w, h), "Hands-off: only %s's window, %dx%d. Use these pixel "
                               "coordinates. The user's own pointer and keyboard are not touched." % (self.app["name"], w, h))

    # ---- acting -------------------------------------------------------------
    def actions(self, el):
        try:
            err, names = AX.AXUIElementCopyActionNames(el, None)
        except Exception:
            return []
        return list(names or []) if err == 0 else []

    def at(self, px, py):
        err, el = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateApplication(self.app["pid"]), px, py, None)
        return el if err == 0 else None

    def click(self, x, y, button="left", double=False):
        self.need_app()
        px, py = self.to_screen(x, y)
        el = self.at(px, py)
        if el is None:
            raise RuntimeError("There's no control at that spot in %s." % self.app["name"])
        chain, up = [el], el
        for _ in range(5):
            up = self.R.ax_attr(up, "AXParent")
            if up is None or self.R.text(self.R.ax_attr(up, "AXRole")) in ("AXWindow", "AXApplication", "AXWebArea"):
                break
            chain.append(up)
        name = self.R.describe(el).get("label") or "that spot"
        for e in chain:
            if self.R.text(self.R.ax_attr(e, "AXRole")) in TEXT_ROLES:
                if self.secure(e):
                    raise PermissionError("Refused: that is a password field.")
                AX.AXUIElementSetAttributeValue(e, "AXFocused", True)
                self.field = e
                return "Put the cursor in %s, without your pointer." % name
        want = ["AXShowMenu"] if button == "right" else ["AXOpen", "AXPress", "AXConfirm"] if double else ["AXPress", "AXPick", "AXConfirm"]
        for e in chain:
            can = self.actions(e)
            for action in want:
                if action in can and AX.AXUIElementPerformAction(e, action) == 0:
                    return "Pressed %s in %s, without your pointer." % (name, self.app["name"])
        for e in chain:
            if self.R.text(self.R.ax_attr(e, "AXRole")) in ("AXRow", "AXCell", "AXOutlineRow"):
                if AX.AXUIElementSetAttributeValue(e, "AXSelected", True) == 0:
                    return "Selected %s, without your pointer." % name
        raise RuntimeError(NEEDS_YOU + "%s in %s can't be pressed from the background. Try ui_elements for another control, "
                           "or tell the user this step." % (name, self.app["name"]))

    def target(self):
        app = self.need_app()
        el = self.R.ax_attr(app, "AXFocusedUIElement")
        if el is not None and self.R.text(self.R.ax_attr(el, "AXRole")) in TEXT_ROLES:
            return el
        return self.field

    def value(self, el):
        v = self.R.ax_attr(el, "AXValue")
        return "" if v is None else str(v)

    def type(self, text):
        el = self.target()
        if el is None:
            raise RuntimeError("No text field is selected in %s. Click the field first, or use press_key for each key." % self.app["name"])
        if self.secure(el):
            raise PermissionError("Refused: the cursor is in a password field. Beluga never types there.")
        before = self.value(el)
        AX.AXUIElementSetAttributeValue(el, "AXSelectedText", text)
        if not self.landed(el, before, text):
            AX.AXUIElementSetAttributeValue(el, "AXValue", before + text)
            if not self.landed(el, before, text):
                self.keys(text)
                if not self.landed(el, before, text, 2.0):
                    raise RuntimeError(NEEDS_YOU + "%s doesn't accept text from the background." % self.app["name"])
        return "Wrote %d characters into %s, without your keyboard." % (len(text), self.app["name"])

    def landed(self, el, before, text, wait=0.6):
        end = time.time() + wait
        while time.time() < end:
            now = self.value(el)
            if now != before and text.strip()[:40] in now:
                return True
            time.sleep(0.05)
        return False

    def send(self, ev):
        Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGEventSourceUserData, self.T.SYNTHETIC)
        Quartz.CGEventPostToPid(self.app["pid"], ev)          # to this app only, never to the one you're using

    def keys(self, text):
        for ch in text:
            code, shift = self.T._US.get(ch, (0, False))
            for down in (True, False):
                ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
                Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskShift if shift else 0)
                if ch not in self.T._US:
                    Quartz.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
                self.send(ev)
            time.sleep(0.012)

    def menu_item(self, key, mods):
        """The menu item with this shortcut. AXMenuItemCmdModifiers: 1 shift, 2 option, 4 control, 8 no Command."""
        want = (1 if "shift" in mods else 0) | (2 if mods & {"option", "alt"} else 0) | (4 if mods & {"ctrl", "control"} else 0)
        if not mods & {"cmd", "command"}:
            want |= 8
        bar = self.R.ax_attr(AX.AXUIElementCreateApplication(self.app["pid"]), "AXMenuBar")
        for top in (self.R.ax_attr(bar, "AXChildren") or [])[1:]:
            for menu in self.R.ax_attr(top, "AXChildren") or []:
                for item in self.R.ax_attr(menu, "AXChildren") or []:
                    if str(self.R.ax_attr(item, "AXMenuItemCmdChar") or "").lower() == key \
                            and int(self.R.ax_attr(item, "AXMenuItemCmdModifiers") or 0) == want:
                        return item
        return None

    def press(self, keys):
        self.need_app()
        key, mods = self.T.key_of(keys)
        mods = set(mods)
        if mods - {"shift"}:
            item = self.menu_item(key, mods)
            if item is not None:
                if not self.R.ax_attr(item, "AXEnabled"):
                    return "%s isn't available in %s right now." % (keys, self.app["name"])
                if AX.AXUIElementPerformAction(item, "AXPress") == 0:
                    return "Chose %s (%s) in %s, without your keyboard." % (self.R.text(self.R.ax_attr(item, "AXTitle")), keys, self.app["name"])
        flags = 0
        for m in mods:
            flags |= self.T.MODS[m]
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, self.T.KEYCODES[key], down)
            Quartz.CGEventSetFlags(ev, flags)
            self.send(ev)
        return "Sent %s to %s only. Check the screenshot: some apps ignore keys in the background." % (keys, self.app["name"])

    def scroll(self, x, y, direction="down", amount=3):
        self.need_app()
        el = self.at(*self.to_screen(x, y))
        while el is not None and self.R.text(self.R.ax_attr(el, "AXRole")) != "AXScrollArea":
            el = self.R.ax_attr(el, "AXParent")
        bar = self.R.ax_attr(el, "AXVerticalScrollBar") if el is not None else None
        if bar is None:
            raise RuntimeError(NEEDS_YOU + "This part of %s can't be scrolled from the background." % self.app["name"])
        now = float(self.R.ax_attr(bar, "AXValue") or 0)
        step = 0.06 * int(amount) * (1 if direction == "down" else -1)
        AX.AXUIElementSetAttributeValue(bar, "AXValue", max(0.0, min(1.0, now + step)))
        return "Scrolled %s, without your pointer." % direction

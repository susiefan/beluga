#!/usr/bin/env python3
"""Beluga as a floating Mac panel.

- A borderless panel that floats above other windows on every Space and does
  not take focus away from the app you are working in.
- It shows the Beluga UI (app/index.html, served by scripts/beluga_server.py,
  which this app starts and stops).
- Command+B shows or hides it from anywhere (BELUGA_HOTKEY to change).
- A menu-bar item offers Show/Hide and Quit.

Run: python3 scripts/beluga_app.py   (or open Beluga.app built by scripts/build_app.sh)
Needs Accessibility (shortcut, clicks, typing) and Screen Recording (screenshots)
for the app that launches it.
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

import objc
import AppKit
import Quartz
import WebKit
from Foundation import NSObject, NSURL, NSURLRequest, NSMakeRect
from PyObjCTools import AppHelper

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beluga_brain as brain  # noqa: E402
import beluga_connect as connect  # noqa: E402
import beluga_permissions as P  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.get("BELUGA_STATE") or os.path.join(ROOT, "memory")
ONBOARDED = os.path.join(STATE, "onboarded")
PORT = int(os.environ.get("BELUGA_PORT") or 8770 + (os.getuid() - 501) % 200)      # its own for each person who uses this Mac
URL = "http://127.0.0.1:%d/?app=1%s" % (PORT, "&captions=1" if P.captions_stay_here() else "")
HOTKEY = os.environ.get("BELUGA_HOTKEY", "cmd+b")
SYNTHETIC = 0xBE1  # marks key events Beluga itself posts (see beluga_tools.post)
MARGIN = 20

KEYCODES = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11,
            "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "o": 31, "u": 32, "i": 34, "p": 35,
            "l": 37, "j": 38, "k": 40, "n": 45, "m": 46, "space": 49}
MODMASK = {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
           "option": Quartz.kCGEventFlagMaskAlternate, "ctrl": Quartz.kCGEventFlagMaskControl}
ALLMODS = sum(MODMASK.values())


ZH = {"About Beluga": "关于 Beluga", "Always Listening": "一直听着", "Workflows…": "工作流…", "Teach Beluga…": "教 Beluga…",
      "Type a Request…": "打字提问…", "Runs on": "运行于", "Language": "语言", "Settings…": "设置…", "Check for Updates…": "检查更新…", "Hide Beluga": "隐藏 Beluga", "Quit Beluga": "退出 Beluga",
      "Show or Hide": "显示或隐藏", " · Set up…": " · 去连接…", " · Reconnect…": " · 重新连接…"}


def language():
    """The language of Beluga's screens and menus, "en" or "zh"; chosen in the Beluga menu."""
    try:
        with open(os.path.join(STATE, "language")) as f:
            return "zh" if f.read().strip() == "zh" else "en"
    except OSError:
        return "en"


def say(title):
    if language() != "zh":
        return title
    for en, zh in ZH.items():
        if title == en or en == "Show or Hide" and title.startswith(en):
            return zh + title[len(en):]
    return title


def mark(state):
    """How a backend is connected, as a small picture: a green dot, a red ring, or a plug for one that was never set up."""
    if state == "new":
        plug = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_("powerplug", "not set up") if AppKit.NSImage.respondsToSelector_(
            "imageWithSystemSymbolName:accessibilityDescription:") else None
        if plug is not None:
            return plug
    size = 12
    image = AppKit.NSImage.alloc().initWithSize_((size, size))
    image.lockFocus()
    if state == "on":
        AppKit.NSColor.systemGreenColor().set()
        AppKit.NSBezierPath.bezierPathWithOvalInRect_(((2, 2), (8, 8))).fill()
    else:
        (AppKit.NSColor.systemRedColor() if state == "off" else AppKit.NSColor.systemGrayColor()).set()
        ring = AppKit.NSBezierPath.bezierPathWithOvalInRect_(((2.5, 2.5), (7, 7)))
        ring.setLineWidth_(1.5)
        ring.stroke()
    image.unlockFocus()
    image.setAccessibilityDescription_({"on": "connected", "off": "disconnected"}.get(state, "not set up"))
    return image


def parse_hotkey(s):
    parts = s.lower().replace(" ", "").split("+")
    mods = 0
    for p in parts[:-1]:
        mods |= MODMASK[p]
    return KEYCODES[parts[-1]], mods


def server_up():
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/health" % PORT, timeout=0.5) as r:
            return r.status == 200 and b'"owner": %d,' % os.getuid() in r.read()      # this person's Beluga, not another one's, nor some other program
    except Exception:
        return False


class Panel(AppKit.NSPanel):
    def canBecomeKeyWindow(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def canBecomeMainWindow(self):
        return False


_BLOCK_V_Q = {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}, 1: {"type": b"q"}}}
_BLOCK_V_Z = {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}}}
objc.registerMetaDataForSelector(
    b"NSObject", b"webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:",
    {"retval": {"type": b"v"}, "arguments": {2: {"type": b"@"}, 3: {"type": b"@"}, 4: {"type": b"@"},
                                             5: {"type": b"q"}, 6: {"type": b"@?", "callable": _BLOCK_V_Q}}})
objc.registerMetaDataForSelector(
    b"NSObject", b"_webView:requestSpeechRecognitionPermissionForOrigin:decisionHandler:",
    {"retval": {"type": b"v"}, "arguments": {2: {"type": b"@"}, 3: {"type": b"@"},
                                             4: {"type": b"@?", "callable": _BLOCK_V_Z}}})


class WebPermissions(NSObject):
    """The panel is Beluga's own page, so its mic and speech requests are allowed.
    macOS still asks you once for Beluga itself (see beluga_permissions)."""

    def webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
            self, web, origin, frame, kind, handler):
        mine = origin.host() in ("127.0.0.1", "localhost") and origin.port() == PORT
        handler(1 if mine else 2)  # WKPermissionDecisionGrant, or Deny

    def _webView_requestSpeechRecognitionPermissionForOrigin_decisionHandler_(self, web, origin, handler):
        handler(True)


class PanelWebView(WebKit.WKWebView):
    """The panel acts on the first click even when another app is active, so one press on the
    header starts a drag instead of only activating the panel."""

    def acceptsFirstMouse_(self, event):
        return True


class Bridge(NSObject):
    """Receives messages from the page: size, move, hide, dictate, log."""

    def initWithApp_(self, app):
        self = objc.super(Bridge, self).init()
        self.app = app
        return self

    def userContentController_didReceiveScriptMessage_(self, controller, message):
        try:
            data = json.loads(str(message.body()))
        except Exception:
            return
        self.app.on_message(data)


class BelugaApp(NSObject):
    def init(self):
        self = objc.super(BelugaApp, self).init()
        self.server = None
        self.working = False
        self.window = None
        self.web = None
        self.tap = None
        return self

    # ---- lifecycle ------------------------------------------------------------
    def applicationDidFinishLaunching_(self, note):
        print("permissions at start: %s" % json.dumps(P.status()))
        self.start_server()
        self.build_window()
        self.build_status_item()
        self.install_hotkey()
        threading.Thread(target=self.watch_server, daemon=True).start()

    @objc.python_method
    def watch_server(self):
        """A server that was slow to start, or stopped, doesn't leave an empty panel: start it again and load the page."""
        fresh, told = not server_up(), False             # fresh: the page has to be loaded, because the server is a new one
        while True:
            time.sleep(2)
            up = server_up() or server_up()
            if up and fresh:
                fresh = False
                AppHelper.callAfter(self.web.loadRequest_, NSURLRequest.requestWithURL_(NSURL.URLWithString_(URL)))
            if not up and not getattr(self, "leaving", False) and (self.server is None or self.server.poll() is not None):
                print("Beluga: the server stopped, starting it again", file=sys.stderr, flush=True)
                self.start_server()
                if not told and self.server.poll() is not None:
                    told = True
                    AppHelper.callAfter(self.say_stuck)
                fresh = True

    @objc.python_method
    def say_stuck(self):
        a = AppKit.NSAlert.alloc().init()
        a.setMessageText_("Beluga can't start")
        a.setInformativeText_("Another program may be using port %d on this Mac. Quit it, or restart the Mac, and Beluga comes up by itself." % PORT)
        a.runModal()

    def applicationWillTerminate_(self, note):
        self.leaving = True
        if self.server and self.server.poll() is None:
            self.server.terminate()

    @objc.python_method
    def start_server(self):
        if server_up():
            print("Beluga: using the server already running on port %d" % PORT)
            return
        env = dict(os.environ, BELUGA_APP_PID=str(os.getpid()))  # so Beluga never clicks its own panel
        self.server = subprocess.Popen([sys.executable, os.path.join(ROOT, "scripts", "beluga_server.py")],
                                       cwd=ROOT, env=env)
        for _ in range(50):
            if server_up():
                return
            time.sleep(0.1)
        print("Beluga: the server did not start", file=sys.stderr)

    # ---- window ---------------------------------------------------------------
    @objc.python_method
    def build_window(self):
        w, h = 440, 420
        screen = AppKit.NSScreen.mainScreen().visibleFrame()
        x = screen.origin.x + screen.size.width - w - MARGIN
        y = screen.origin.y + screen.size.height - h - MARGIN
        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        win = Panel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, w, h), style, AppKit.NSBackingStoreBuffered, False)
        win.setLevel_(AppKit.NSFloatingWindowLevel)
        win.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                   AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
        win.setOpaque_(False)
        win.setBackgroundColor_(AppKit.NSColor.clearColor())
        win.setHasShadow_(False)  # the page draws the panel's own shadow
        win.setHidesOnDeactivate_(False)
        win.setFloatingPanel_(True)
        win.setBecomesKeyOnlyIfNeeded_(False)  # a click on the panel gives it the keyboard

        config = WebKit.WKWebViewConfiguration.alloc().init()
        config.setMediaTypesRequiringUserActionForPlayback_(0)  # Mimi may speak without a click
        controller = config.userContentController()
        self.bridge = Bridge.alloc().initWithApp_(self)
        controller.addScriptMessageHandler_name_(self.bridge, "beluga")
        web = PanelWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, w, h), config)
        web.setValue_forKey_(False, "drawsBackground")
        self.web_permissions = WebPermissions.alloc().init()
        web.setUIDelegate_(self.web_permissions)
        web.setAutoresizingMask_(AppKit.NSViewWidthSizable | AppKit.NSViewHeightSizable)
        web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(URL)))
        win.setContentView_(web)
        win.orderFrontRegardless()
        self.window, self.web = win, web

    @objc.python_method
    def on_message(self, data):
        kind = data.get("type")
        if kind == "size":
            self.resize(float(data["w"]), float(data["h"]))
        elif kind == "move":
            f = self.window.frame()
            self.window.setFrameOrigin_((f.origin.x + float(data["dx"]), f.origin.y - float(data["dy"])))
        elif kind == "hide":
            self.window.orderOut_(None)
        elif kind == "focus":
            # Typing needs Beluga to be the active app. Remember where you were, to go back on send.
            front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            if front is not None and front.processIdentifier() != os.getpid():
                self.previous = front
            AppKit.NSApp.activateIgnoringOtherApps_(True)
            self.window.makeKeyAndOrderFront_(None)
            self.window.makeFirstResponder_(self.web)
            # Activation blurs the page; put the caret back in the field once activation is done.
            self.web.evaluateJavaScript_completionHandler_(
                "document.querySelector('.flows textarea').focus()" if data.get("on") == "steps" else "document.getElementById('entry').focus()", None)
        elif kind == "submitted":
            # Give up the keyboard, or Beluga's typing into other apps would land in this panel.
            self.window.makeFirstResponder_(None)
            self.window.resignKeyWindow()
            if getattr(self, "previous", None) is not None:
                self.previous.activateWithOptions_(0)  # hand focus back to the app you were using
                self.previous = None
        elif kind == "dictate":
            AppKit.NSApp.activateIgnoringOtherApps_(True)
            self.window.makeKeyAndOrderFront_(None)
            AppKit.NSApp.sendAction_to_from_("startDictation:", None, None)
        elif kind == "mini":                             # the pill stays above every app, so it can always be found
            self.window.setLevel_(AppKit.NSStatusWindowLevel if data.get("on") else AppKit.NSFloatingWindowLevel)
            if data.get("on") and self.window.isVisible():
                self.window.orderFrontRegardless()
        elif kind == "working":
            self.working = bool(data.get("on"))
            self.hands_off = bool(data.get("handsOff"))
        elif kind == "reader":
            self.open_reader(data.get("book") or "", bool(data.get("restart")), data.get("lang") or "en")
        elif kind == "reader-mic-is":                    # the book's mic opened or closed: the pill shows it
            self.js("window.belugaReaderMic && belugaReaderMic(%s)" % ("true" if data.get("on") else "false"))
        elif kind == "reader-mic":                       # the pill's button, while a book is open
            if getattr(self, "reader", None) is not None:
                self.reader_web.evaluateJavaScript_completionHandler_(
                    "window.belugaReaderMic && belugaReaderMic(%s)" % ("true" if data.get("on") else "false"), None)
        elif kind == "reader-close":
            if getattr(self, "reader", None) is not None:
                self.reader.close()
        elif kind == "always":
            self.always = bool(data.get("on"))
        elif kind == "overlay":
            self.show_circle(float(data["x"]), float(data["y"]), data.get("label") or "")
        elif kind == "card":
            self.show_card(str(data.get("text") or ""), float(data.get("seconds") or 2))
        elif kind == "aside":
            self.aside()
        elif kind == "release":
            # Dictation: keep the keyboard with the app Beluga is typing into.
            self.window.makeFirstResponder_(None)
            self.window.resignKeyWindow()
        elif kind == "permissions":
            self.push_permissions()
        elif kind == "permission-all":
            self.window.orderFrontRegardless()
            self.allow_all()
        elif kind == "menu":
            self.show_menu()
        elif kind == "edit-blocked":
            self.edit_blocked()
        elif kind == "permission":
            self.window.orderFrontRegardless()
            P.request(data.get("name"), lambda: AppHelper.callAfter(self.push_permissions))
            self.watch_permissions()
        elif kind == "onboarded":
            self.watching = False
            with open(ONBOARDED, "w") as f:
                f.write("ok\n")
        elif kind == "restart":
            self.restart()
        elif kind == "log":
            print("page:", data.get("text"))

    @objc.python_method
    def open_reader(self, book, restart, lang):
        """Story time gets a large window of its own: the page, the words and big buttons."""
        url = "%sread.html?%s" % (URL.split("?")[0], urllib.parse.urlencode(
            {"book": book, "restart": "1" if restart else "0", "lang": lang}))
        if getattr(self, "reader", None) is None:
            screen = AppKit.NSScreen.mainScreen().visibleFrame()
            w, h = min(1180, screen.size.width - 80), min(880, screen.size.height - 60)
            win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, w, h), AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable |
                AppKit.NSWindowStyleMaskResizable | AppKit.NSWindowStyleMaskMiniaturizable,
                AppKit.NSBackingStoreBuffered, False)
            win.setReleasedWhenClosed_(False)
            win.setTitle_("Beluga: story time")
            win.center()
            config = WebKit.WKWebViewConfiguration.alloc().init()
            config.setMediaTypesRequiringUserActionForPlayback_(0)
            config.userContentController().addScriptMessageHandler_name_(self.bridge, "beluga")
            web = WebKit.WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, w, h), config)
            web.setUIDelegate_(self.web_permissions)
            win.setContentView_(web)
            win.setDelegate_(self)
            self.reader, self.reader_web = win, web
        self.reader_web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(url)))
        AppKit.NSApp.activateIgnoringOtherApps_(True)
        self.reader.makeKeyAndOrderFront_(None)

    def windowWillClose_(self, note):
        if note.object() is getattr(self, "reader", None):  # closing the book stops Mimi and the microphone
            self.reader_web.evaluateJavaScript_completionHandler_("window.belugaReaderStop && belugaReaderStop()", None)
            self.reader_web.loadHTMLString_baseURL_("", None)
            self.js("window.belugaReaderClosed && belugaReaderClosed()")

    @objc.python_method
    def show_circle(self, x, y, label):
        """Circle a spot (screen points from the top left) for 6 seconds. Clicks pass straight through."""
        if getattr(self, "circle", None) is not None:
            self.circle.orderOut_(None)
        top = AppKit.NSScreen.screens()[0].frame().size.height
        w, h = 320, 110
        left = min(max(x - w / 2.0, 0), AppKit.NSScreen.screens()[0].frame().size.width - w)
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(left, top - y - 75, w, h), AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
        win.setOpaque_(False)
        win.setBackgroundColor_(AppKit.NSColor.clearColor())
        win.setIgnoresMouseEvents_(True)
        win.setReleasedWhenClosed_(False)
        win.setLevel_(AppKit.NSStatusWindowLevel)
        view = win.contentView()
        view.setWantsLayer_(True)
        blue = AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.33, 0.45, 0.96, 1)
        ring = AppKit.NSView.alloc().initWithFrame_(NSMakeRect(x - left - 27, 75 - 27, 54, 54))
        ring.setWantsLayer_(True)
        ring.layer().setCornerRadius_(27)
        ring.layer().setBorderWidth_(4)
        ring.layer().setBorderColor_(blue.CGColor())
        view.addSubview_(ring)
        if label:
            text = AppKit.NSTextField.labelWithString_(label)
            text.setFont_(AppKit.NSFont.systemFontOfSize_weight_(14, AppKit.NSFontWeightSemibold))
            text.setTextColor_(AppKit.NSColor.whiteColor())
            text.setAlignment_(AppKit.NSTextAlignmentCenter)
            text.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
            tw = min(text.fittingSize().width + 24, w)
            tx = min(max(x - left - tw / 2.0, 0), w - tw)
            pill = AppKit.NSView.alloc().initWithFrame_(NSMakeRect(tx, 8, tw, 28))
            pill.setWantsLayer_(True)
            pill.layer().setCornerRadius_(14)
            pill.layer().setBackgroundColor_(blue.CGColor())
            text.setFrame_(NSMakeRect(8, 4, tw - 16, 19))
            pill.addSubview_(text)
            view.addSubview_(pill)
        win.orderFrontRegardless()
        self.circle = win
        AppHelper.callLater(6, lambda: win.orderOut_(None))

    @objc.python_method
    def show_card(self, words, seconds):
        """Big words near the top middle of the screen, for a game or a countdown. Clicks pass straight through."""
        if getattr(self, "card", None) is not None:
            self.card.orderOut_(None)
        self.card = None
        if not words:
            return
        screen = AppKit.NSScreen.screens()[0].frame().size
        text = AppKit.NSTextField.labelWithString_(words)
        text.setFont_(AppKit.NSFont.systemFontOfSize_weight_(40, AppKit.NSFontWeightBold))
        text.setTextColor_(AppKit.NSColor.whiteColor())
        text.setAlignment_(AppKit.NSTextAlignmentCenter)
        size = text.fittingSize()
        w, h = min(size.width + 72, screen.width - 40), size.height + 36
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect((screen.width - w) / 2.0, screen.height - 70 - h, w, h), AppKit.NSWindowStyleMaskBorderless,
            AppKit.NSBackingStoreBuffered, False)
        win.setOpaque_(False)
        win.setBackgroundColor_(AppKit.NSColor.clearColor())
        win.setIgnoresMouseEvents_(True)
        win.setReleasedWhenClosed_(False)
        win.setLevel_(AppKit.NSStatusWindowLevel)
        view = win.contentView()
        view.setWantsLayer_(True)
        view.layer().setCornerRadius_(26)
        view.layer().setBackgroundColor_(AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.20, 0.33, 0.80, 0.94).CGColor())
        text.setFrame_(NSMakeRect(12, 18, w - 24, size.height))
        view.addSubview_(text)
        win.orderFrontRegardless()
        self.card = win
        AppHelper.callLater(min(max(seconds, 0.3), 8), lambda: win.orderOut_(None))

    @objc.python_method
    def aside(self):
        """Beluga has to click something under its own pill: fade and let clicks through for a moment, without moving."""
        self.window.setIgnoresMouseEvents_(True)
        self.window.setAlphaValue_(0.35)

        def back():
            self.window.setIgnoresMouseEvents_(False)
            self.window.setAlphaValue_(1.0)
        AppHelper.callLater(1.2, back)

    @objc.python_method
    def keep_on_screen(self):
        """After a change of size or place, slide back if any of Beluga is past the edge of its screen."""
        f = self.window.frame()
        screen = (self.window.screen() or AppKit.NSScreen.mainScreen()).visibleFrame()
        edge = 28  # the window is this much wider than the panel on each side, for its shadow
        x = min(f.origin.x, screen.origin.x + screen.size.width - f.size.width + edge)
        x = max(x, screen.origin.x - edge)
        y = min(f.origin.y, screen.origin.y + screen.size.height - f.size.height + edge)
        y = max(y, screen.origin.y - edge)
        if abs(x - f.origin.x) > 1 or abs(y - f.origin.y) > 1:
            self.window.setFrameOrigin_((x, y))

    @objc.python_method
    def resize(self, w, h):
        """Keep the top-right corner fixed so the panel grows down and left."""
        f = self.window.frame()
        top, right = f.origin.y + f.size.height, f.origin.x + f.size.width
        if abs(f.size.width - w) < 1 and abs(f.size.height - h) < 1:
            return
        self.window.setFrame_display_(NSMakeRect(right - w, top - h, w, h), True)
        self.keep_on_screen()

    @objc.python_method
    def allow_all(self):
        """Ask for every missing permission in a row: the macOS dialogs first (Microphone, Camera,
        Speech Recognition), then Accessibility and Screen Recording, which macOS only lets you turn on
        in System Settings; that page opens for the first one still missing."""
        status = P.status()
        dialogs = [n for n in ("microphone", "camera", "speech") if not status[n]["ok"]]

        def next_step():
            if dialogs:
                P.request(dialogs.pop(0), lambda: AppHelper.callAfter(next_step))
                return
            later = [n for n in ("accessibility", "screen") if not P.status()[n]["ok"]]
            for n in later:
                P.prompt_only(n)
            if later:
                P.open_settings({"accessibility": "Accessibility", "screen": "ScreenCapture"}[later[0]])
            self.push_permissions()

        next_step()
        self.watch_permissions()

    @objc.python_method
    def show_menu(self):
        """Beluga's app menu, opened by clicking the name or whale in the panel's header."""
        menu = AppKit.NSMenu.alloc().init()
        for title, action, key in (("About Beluga", "about:", ""), (None, None, None),
                                   ("Always Listening", "always:", ""), ("Type a Request…", "typeRequest:", ""), ("Workflows…", "workflows:", ""), ("Teach Beluga…", "teach:", ""),
                                   ("Runs on", "brain:", ""), ("Language", "language:", ""),
                                   ("Settings…", "settings:", ","), ("Check for Updates…", "checkUpdates:", ""),
                                   (None, None, None), ("Hide Beluga", "hideBeluga:", "b"),
                                   (None, None, None), ("Quit Beluga", "terminate:", "q")):
            if title is None:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            item = menu.addItemWithTitle_action_keyEquivalent_(say(title), action, key)
            item.setTarget_(AppKit.NSApp if action == "terminate:" else self)
            if action in ("brain:", "language:"):               # these only open a submenu; with an action of their own macOS greys them out
                item.setTarget_(None)
                item.setAction_(None)
            if action == "brain:":
                self.add_brains(menu, item)
            if action == "language:":
                self.add_languages(menu, item)
            if action == "always:":
                item.setState_(1 if getattr(self, "always", False) else 0)
        where = self.web.convertPoint_fromView_(self.window.mouseLocationOutsideOfEventStream(), None)
        menu.popUpMenuPositioningItem_atLocation_inView_(None, where, self.web)

    @objc.python_method
    def add_brains(self, menu, item):
        """Runs on: your own Claude Code or your own Codex, each with how it's connected. One that isn't gets connected when you pick it."""
        sub = AppKit.NSMenu.alloc().init()
        sub.setAutoenablesItems_(False)
        now = connect.status(ask=False)
        for b in now["all"]:
            row = sub.addItemWithTitle_action_keyEquivalent_(b["title"] + {"new": say(" · Set up…"), "off": say(" · Reconnect…")}.get(b["state"], ""), "runOn:", "")
            row.setTarget_(self)
            row.setRepresentedObject_(b["name"])
            row.setState_(1 if b["name"] == now["use"] and b["state"] != "new" else 0)
            row.setImage_(mark(b["state"]))
            row.setToolTip_(b["why"] or None)
        menu.setSubmenu_forItem_(sub, item)

    @objc.python_method
    def add_languages(self, menu, item):
        sub = AppKit.NSMenu.alloc().init()
        for code, name in (("en", "English"), ("zh", "中文")):
            row = sub.addItemWithTitle_action_keyEquivalent_(name, "speak:", "")
            row.setTarget_(self)
            row.setRepresentedObject_(code)
            row.setState_(1 if code == language() else 0)
        menu.setSubmenu_forItem_(sub, item)

    def speak_(self, sender):
        code = str(sender.representedObject())
        with open(os.path.join(STATE, "language"), "w") as f:
            f.write(code)
        self.name_status_items()
        self.js("window.belugaLanguage && belugaLanguage(%s)" % json.dumps(code))

    def runOn_(self, sender):
        self.window.orderFrontRegardless()
        self.js("window.belugaRunOn && belugaRunOn(%s)" % json.dumps(str(sender.representedObject())))      # sets it up first if it has to

    def about_(self, sender):
        AppKit.NSApp.activateIgnoringOtherApps_(True)
        AppKit.NSApp.orderFrontStandardAboutPanelWithOptions_({
            "ApplicationName": "Beluga", "ApplicationVersion": "0.1.0",
            "Version": "developer preview", "Copyright": "Alya in Tech · runs on your own %s" % brain.current().title})

    def always_(self, sender):
        self.js("window.belugaAlways && belugaAlways()")

    def teach_(self, sender):
        self.window.orderFrontRegardless()
        self.web.evaluateJavaScript_completionHandler_("window.belugaTeach && belugaTeach()", None)

    def workflows_(self, sender):
        self.window.orderFrontRegardless()
        self.js("window.belugaWorkflows && belugaWorkflows()")

    def typeRequest_(self, sender):
        self.window.orderFrontRegardless()
        self.web.evaluateJavaScript_completionHandler_("window.belugaType && belugaType()", None)

    def settings_(self, sender):
        self.window.orderFrontRegardless()
        self.web.evaluateJavaScript_completionHandler_("window.belugaSettings && belugaSettings()", None)

    def hideBeluga_(self, sender):
        self.window.orderOut_(None)

    def checkUpdates_(self, sender):
        """Compare the installed code with the project folder's latest commit, when that folder may be read. macOS guards
        Documents, Desktop and Downloads: reading one there brings up a permission prompt and holds everything up, so
        Beluga says how to update instead."""
        code = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        installed, source = "", ""
        try:
            installed = open(os.path.join(code, "VERSION")).read().strip()
            source = open(os.path.join(code, "SOURCE")).read().strip()
        except OSError:
            pass
        guarded = [os.path.expanduser("~/" + d) + "/" for d in ("Documents", "Desktop", "Downloads")]
        latest = ""
        git = "/Applications/Xcode.app/Contents/Developer/usr/bin/git"
        if source and os.path.exists(git) and not any((source + "/").startswith(g) for g in guarded):
            try:
                latest = subprocess.check_output([git, "-C", source, "rev-parse", "--short", "HEAD"], timeout=3).decode().strip()
            except Exception:
                latest = ""
        version = "Version 0.1.0 (%s), developer preview." % (installed or "local build")
        how = "Run scripts/build_app.sh in your project folder to install it. Your permissions stay as they are."
        alert = AppKit.NSAlert.alloc().init()
        if latest and installed and latest != installed:
            alert.setMessageText_("An update is ready")
            alert.setInformativeText_("Your project folder has a newer version (%s; installed %s). %s" % (latest, installed, how))
        elif latest:
            alert.setMessageText_("Beluga is up to date")
            alert.setInformativeText_(version)
        else:
            alert.setMessageText_("Updating Beluga")
            alert.setInformativeText_("%s Beluga can't look for a newer one by itself here. To update: %s"
                                      % (version, how[0].lower() + how[1:].replace("install it", "install the latest")))
        AppKit.NSApp.activateIgnoringOtherApps_(True)
        alert.runModal()

    @objc.python_method
    def edit_blocked(self):
        path = os.path.join(STATE, "blocked-apps.txt")
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write("# Apps Beluga must not use, one per line (name or bundle id), e.g.\n# 1Password\n")
        subprocess.call(["open", "-e", path])

    @objc.python_method
    def push_permissions(self):
        data = P.status()
        data["first"] = not os.path.exists(ONBOARDED)
        data["language"] = os.path.exists(os.path.join(STATE, "language"))      # the setup window has asked already
        self.web.evaluateJavaScript_completionHandler_(
            "window.belugaPermissions && belugaPermissions(%s)" % json.dumps(data), None)

    @objc.python_method
    def watch_permissions(self):
        """While you are in System Settings, keep the panel's checklist current."""
        if getattr(self, "watching", False):
            return
        self.watching = True

        def tick():
            if not self.watching:
                return
            self.push_permissions()
            AppHelper.callLater(1.5, tick)
        AppHelper.callLater(1.5, tick)

    @objc.python_method
    def restart(self):
        bundle = os.environ.get("BELUGA_BUNDLE")
        if bundle:
            subprocess.Popen(["/bin/sh", "-c", 'sleep 1.5; open -n "%s"' % bundle])
        AppKit.NSApp.terminate_(None)

    @objc.python_method
    def covered(self):
        """Is something in front of Beluga, or is it on a Space you're not looking at? Then it isn't really showing."""
        if not self.window.isOnActiveSpace():
            return True
        mine = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, self.window.windowNumber())
        if not mine:
            return True
        edge, b = 28, mine[0]["kCGWindowBounds"]                 # without the room for the shadow
        x, y, w, h = b["X"] + edge, b["Y"] + edge, b["Width"] - 2 * edge, b["Height"] - 2 * edge
        for above in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenAboveWindow | Quartz.kCGWindowListExcludeDesktopElements,
                                                       self.window.windowNumber()) or []:
            a = above["kCGWindowBounds"]
            if above.get("kCGWindowOwnerPID") == os.getpid() or not above.get("kCGWindowAlpha", 1) or above.get("kCGWindowOwnerName") in ("Window Server", "Dock"):
                continue
            wide = min(x + w, a["X"] + a["Width"]) - max(x, a["X"])
            high = min(y + h, a["Y"] + a["Height"]) - max(y, a["Y"])
            if wide > 0 and high > 0 and wide * high > 0.25 * w * h:
                return True
        return False

    @objc.python_method
    def toggle(self):
        """Command+B: bring Beluga to the front, also from behind something; hide it only when it's plainly in view."""
        if self.window.isVisible() and not self.covered():
            self.window.orderOut_(None)
        else:
            self.window.orderFrontRegardless()
            self.web.evaluateJavaScript_completionHandler_("window.belugaShown && belugaShown()", None)

    # ---- menu bar -------------------------------------------------------------
    @objc.python_method
    def build_status_item(self):
        self.status = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(AppKit.NSVariableStatusItemLength)
        self.status.button().setTitle_("Beluga")
        menu = AppKit.NSMenu.alloc().init()
        for title, action in (("Show or Hide  (%s)" % HOTKEY.replace("cmd", "⌘").replace("+", ""), "toggleFromMenu:"),
                              (None, None), ("About Beluga", "about:"), ("Settings…", "settings:"),
                              ("Check for Updates…", "checkUpdates:"), (None, None), ("Hide Beluga", "hideBeluga:"),
                              (None, None), ("Quit Beluga", "terminate:")):
            if title is None:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            item = menu.addItemWithTitle_action_keyEquivalent_(title, action, "q" if action == "terminate:" else "")
            item.setTarget_(AppKit.NSApp if action == "terminate:" else self)
        self.status.setMenu_(menu)
        self.name_status_items()

    @objc.python_method
    def name_status_items(self):
        for item in self.status.menu().itemArray():
            if not item.isSeparatorItem():
                if item.representedObject() is None:
                    item.setRepresentedObject_(item.title())       # the English name, to translate from
                item.setTitle_(say(str(item.representedObject())))

    def toggleFromMenu_(self, sender):
        self.toggle()

    # ---- shortcut -------------------------------------------------------------
    @objc.python_method
    def js(self, code):
        self.web.evaluateJavaScript_completionHandler_(code, None)

    @objc.python_method
    def install_hotkey(self):
        code, mods = parse_hotkey(HOTKEY)

        def callback(proxy, etype, event, refcon):
            if etype in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
                Quartz.CGEventTapEnable(self.tap, True)
                return event
            if Quartz.CGEventGetIntegerValueField(event, Quartz.kCGEventSourceUserData) == SYNTHETIC:
                return event  # Beluga's own input: let it through
            if etype != Quartz.kCGEventKeyDown:
                return event
            if (self.working and Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode) == 53
                    and not Quartz.CGEventGetFlags(event) & ALLMODS):
                now = time.time()
                if now - getattr(self, "last_escape", 0) < 0.6:
                    AppHelper.callAfter(self.js, "window.belugaStop && belugaStop()")  # Escape twice stops
                    self.last_escape = 0
                    return None  # meant for Beluga: the app in front never sees it, so it can't beep
                self.last_escape = now
            if (Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode) == code
                    and (Quartz.CGEventGetFlags(event) & ALLMODS) == mods):
                if not Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat):
                    AppHelper.callAfter(self.toggle)
                return None  # swallow the shortcut
            return event

        self._tap_callback = callback
        self.tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                           Quartz.kCGEventTapOptionDefault,
                                           Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown), callback, None)
        if self.tap is None:
            print("Beluga: %s needs Accessibility for this app; use the menu-bar item meanwhile." % HOTKEY,
                  file=sys.stderr)
            return
        source = Quartz.CFMachPortCreateRunLoopSource(None, self.tap, 0)
        Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetCurrent(), source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(self.tap, True)


def main():
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # no Dock icon
    delegate = BelugaApp.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()

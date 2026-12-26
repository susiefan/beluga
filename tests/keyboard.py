"""Typing with a Chinese keyboard on, in the hardest moment: the first text of a new process, right after a shortcut.

  <Beluga's python> tests/keyboard.py [repair [rounds]] [chrome] [notes] [settle seconds ...]      turns an installed Chinese keyboard on for the test

Types web addresses and punctuation into a new note and reads them back. With "chrome", types addresses into a new tab's
address bar instead, without opening them, and closes the tab. Waits until the Mac is idle.
"""
import ctypes
import os
import subprocess
import sys
import time

os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(HERE), "scripts")
sys.path[:0] = [HERE, CODE]
import Quartz  # noqa: E402
import beluga_keyboard as B  # noqa: E402
import beluga_tools as T  # noqa: E402
import skydive as K  # noqa: E402

TEXTS = ["instacart.com/store/walmart/storefront", "https://a.co/b?c=d&e=f", "eggs, milk; tea: 3.5 (two) [x]", "what's up? ok!", "a/b/c, 你好/再见",
         "This is a longer paragraph, typed in one go: it has commas, a link (example.com/a/b), numbers like 3.14 and 50%, and ends "
         "with a word that pinyin likes to split, such as storefront/women/tiananmen."]
ONE = "import sys; sys.path.insert(0, sys.argv[1]); import beluga_tools as T; T.press_key('cmd+a'); T.type_text(sys.argv[2])"


def pinyin():
    """The first Chinese input method installed here, as a TIS source, or None."""
    c, f = B._carbon, B._cf
    c.TISCreateInputSourceList.restype, c.TISCreateInputSourceList.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_bool]
    f.CFArrayGetCount.restype, f.CFArrayGetCount.argtypes = ctypes.c_long, [ctypes.c_void_p]
    f.CFArrayGetValueAtIndex.restype, f.CFArrayGetValueAtIndex.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_long]
    every = c.TISCreateInputSourceList(None, False)
    for i in range(f.CFArrayGetCount(every)):
        source = f.CFArrayGetValueAtIndex(every, i)
        if any(w in B._text(source, "kTISPropertyInputSourceID").lower() for w in ("sogou", "pinyin", "scim.itabc")) and B._text(
                source, "kTISPropertyInputSourceType") != "TISTypeKeyboardLayout" and c.TISSelectInputSource(source) == 0:
            return source
    return None


def repairs():
    """Scramble the keys on purpose, the way Pinyin does, and see whether the right text ends up in the field."""
    real, bad = T._key, 0
    for app, shortcut in (("Notes", "cmd+n"), ("Google Chrome", "cmd+t")):
        T.open_app(app)
        good = 0
        for text in ("instacart.com/store/walmart/storefront", "a.co/b?c=d&e=f", "eggs, milk and 3.5 pounds of flour"):
            T.press_key(shortcut if app != "Notes" or text.startswith("insta") else "cmd+a")
            end = time.time() + 2
            while value() and app != "Notes" and time.time() < end:
                time.sleep(0.05)
            typed = [0]

            def scrambled(code, shift):
                typed[0] += 1
                if typed[0] == len(text) - 4:
                    real(39, False)                                    # a stray apostrophe, as in "storefron't"
                if typed[0] != len(text) - 2:                          # and one letter lost, as in "&ef"
                    real(code, shift)
            T._key = scrambled
            try:
                said = T.type_text(text)
            except RuntimeError as e:
                said = str(e)
            finally:
                T._key = real
            ok = value().startswith(text) and "corrected" in said
            good += ok
            if not ok:
                print("   ", app, repr(text), "->", repr(value()), "|", said)
            if app != "Notes":
                T.press_key("escape")
                T.press_key("cmd+w")
        fine = 0
        for text in ("example.com/ordinary/typing", "no mistakes here, it's fine"):
            T.press_key("cmd+a" if app == "Notes" else "cmd+t")
            end = time.time() + 2
            while value() and app != "Notes" and time.time() < end:
                time.sleep(0.05)
            said = T.type_text(text)
            end = time.time() + 1
            while not value().startswith(text) and time.time() < end:
                time.sleep(0.03)
            fine += value().startswith(text) and "corrected" not in said
            if app != "Notes":
                T.press_key("escape")
                T.press_key("cmd+w")
        print("%s: %d of 3 scrambled texts put right, %d of 2 ordinary texts left alone" % (app, good, fine), flush=True)
        bad += 2 - fine
        if app == "Notes":
            T.press_key("cmd+a")
            T.press_key("delete")
        bad += 3 - good
    clean = [T.same_text(a, b) for a, b in (("it's", "it\u2019s"), ("Hello", "hello"), ("a--b", "a\u2014b"))] == [True] * 3 and not T.same_text("storefron't", "storefront")
    print("ordinary tidying is left alone:", clean)
    return bool(bad) or not clean


def tap_shift():
    """Shift alone switches Sogou between Chinese and English."""
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, 56, down)
        Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskShift if down else 0)
        T.post(ev)
        time.sleep(0.06)
    time.sleep(0.3)


def unprotected(text):
    """What these keys become with no protection: proof that Pinyin is really on."""
    T.press_key("cmd+a")
    for ch in text:
        T._key(*T._US[ch])
        time.sleep(0.012)
    time.sleep(0.5)
    got = value()
    T.press_key("escape")
    T.press_key("cmd+a")
    T.press_key("delete")
    return got


def value():
    text = str(T.R.ax_attr(T.focused(T.front_app()), "AXValue") or "").rstrip("\n")
    return text.replace("\u2019", "'").replace("\u2018", "'")          # Notes curls quotes by itself


def trial(app, code, text, settle, tries=3):
    """One text in a fresh process. If someone takes the Mac meanwhile, wait until it's free and do it again."""
    for _ in range(tries):
        if (T.front_app() or {}).get("name") != app:
            K.wait_until_free(15)
            T.open_app(app)
        done = subprocess.run([sys.executable, "-c", code, CODE, text], env=dict(os.environ, BELUGA_KEYBOARD_SETTLE=settle),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        end = time.time() + 1.2
        while not value().startswith(text) and time.time() < end:
            time.sleep(0.05)
        if done.returncode == 0 and (T.front_app() or {}).get("name") == app:
            return value()
    return "(interrupted)"


def chrome(settles):
    """The case that failed on Dec 18: cmd+t, then an address, from a process that hasn't typed before."""
    one = ONE.replace("cmd+a", "cmd+t")
    T.open_app("Google Chrome")
    bad = False
    for settle in settles:
        good, wrong = 0, []
        for text in ["instacart.com/store/walmart/storefront", "a.co/b?c=d&e=f", "example.com/x/y.html"] * 3:
            got = trial("Google Chrome", one, text, settle)
            good += got.startswith(text)                         # Chrome may add its own suggestion after it
            if not got.startswith(text):
                wrong.append((text, got))
            T.press_key("escape")
            T.press_key("cmd+w")
        bad = bool(wrong)
        print("chrome, settle %s s: %d of 9 exact" % (settle, good), wrong[:4], flush=True)
    return bad


places = [a for a in sys.argv[1:] if a in ("chrome", "notes", "repair")] or ["notes"]
settles = [a for a in sys.argv[1:] if a not in ("chrome", "notes", "repair")] or [str(B.SETTLE)]
K.wait_until_free(20)
if "repair" in sys.argv:
    found = K.tidy.snapshot()
    try:
        rounds = next((int(a) for a in sys.argv if a.isdigit()), 1)
        failed = any([repairs() for _ in range(rounds)])
        print("%d rounds: %s" % (rounds, "FAILED" if failed else "every one right"))
    finally:
        K.tidy.close_new(found)
    sys.exit(failed)
own = B._carbon.TISCopyCurrentKeyboardInputSource()
mine = B.current()[0]
failed, toggled = True, False
try:
    source = pinyin()
    assert source, "No Chinese keyboard is installed."
    T.open_app("Notes")
    T.press_key("cmd+n")
    end = time.time() + 5
    while value() and time.time() < end:
        time.sleep(0.05)
    raw = unprotected("storefront/women")
    if raw == "storefront/women":                # it was left in English mode
        tap_shift()
        toggled = True
        raw = unprotected("storefront/women")
    active = raw != "storefront/women"
    print("keyboard for the test:", B.current()[0], "| without protection, storefront/women becomes %r" % raw, flush=True)
    if not active:
        print("Pinyin is in English mode, so this run proves nothing.")
    else:
        failed = False
        for settle in settles if "notes" in places else []:
            good, wrong = 0, []
            for text in TEXTS * 2:
                B._carbon.TISSelectInputSource(source)
                got = trial("Notes", ONE, text, settle)
                good += got == text
                if got != text:
                    wrong.append((text, got))
            failed = failed or bool(wrong)
            print("notes, settle %s s: %d of %d exact" % (settle, good, len(TEXTS) * 2), wrong[:3], flush=True)
        if "notes" in places:
            T.press_key("cmd+a")
            T.press_key("delete")
        if "chrome" in places:
            failed = chrome(settles) or failed
finally:
    if toggled:
        tap_shift()
    B._carbon.TISSelectInputSource(own)
    print("your keyboard is back:", B.current()[0] == mine)
sys.exit(failed)

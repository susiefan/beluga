"""Typing with a Chinese keyboard on: Pinyin would turn typed letters into candidates, so Beluga types with a plain
layout and then puts the user's keyboard back."""
import contextlib
import ctypes
import os
import time

SETTLE = float(os.environ.get("BELUGA_KEYBOARD_SETTLE", "0.15"))

_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
_cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
for _name in ("TISCopyCurrentKeyboardInputSource", "TISCopyCurrentASCIICapableKeyboardLayoutInputSource"):
    getattr(_carbon, _name).restype = ctypes.c_void_p
_carbon.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_carbon.TISGetInputSourceProperty.restype = ctypes.c_void_p
_carbon.TISSelectInputSource.argtypes = [ctypes.c_void_p]
_cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
_cf.CFRelease.argtypes = [ctypes.c_void_p]


def _text(source, key):
    prop = _carbon.TISGetInputSourceProperty(source, ctypes.c_void_p.in_dll(_carbon, key))
    buf = ctypes.create_string_buffer(256)
    return buf.value.decode() if prop and _cf.CFStringGetCString(prop, buf, 256, 0x08000100) else ""


def current():
    """(id, True when it is an input method such as Pinyin rather than a plain layout)"""
    source = _carbon.TISCopyCurrentKeyboardInputSource()
    if not source:
        return "", False
    try:
        return _text(source, "kTISPropertyInputSourceID"), _text(source, "kTISPropertyInputSourceType") != "TISTypeKeyboardLayout"
    finally:
        _cf.CFRelease(source)


@contextlib.contextmanager
def plain(landed=None):
    """Type inside this. The user's own keyboard comes back even if typing fails.

    landed() says whether the text has arrived: True, False, or None when it can't be read. Switching back while the last
    keys are still on their way would hand them to Pinyin ("storefron't")."""
    if not current()[1]:
        yield False
        return
    mine = _carbon.TISCopyCurrentKeyboardInputSource()
    layout = _carbon.TISCopyCurrentASCIICapableKeyboardLayoutInputSource()
    try:
        _carbon.TISSelectInputSource(layout)
        end = time.time() + 1.5
        while current()[1] and time.time() < end:
            time.sleep(0.02)
        time.sleep(SETTLE)            # the front app hears about the change a little later than we do
        yield True
        start = time.time()
        while time.time() - start < 2.0:
            there = landed() if landed else None
            if there or (there is None and time.time() - start > 0.6):
                break
            time.sleep(0.03)
        time.sleep(0.05)
    finally:
        _carbon.TISSelectInputSource(mine)
        _cf.CFRelease(mine)
        _cf.CFRelease(layout)

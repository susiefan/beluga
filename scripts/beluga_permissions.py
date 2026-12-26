"""The macOS permissions Beluga needs, how to check them and how to ask for them.

  microphone     listen after you click the mic           (asks in a macOS dialog)
  camera         see what you hold up, e.g. your phone    (asks in a macOS dialog)
  speech         turn what you say into text              (asks in a macOS dialog)
  accessibility  click, type and use the Command+B key    (you switch it on in System Settings)
  screen         see the screen to know where to click    (you switch it on in System Settings)

Accessibility and Screen Recording take effect after Beluga restarts.
"""

import subprocess

import objc
import AVFoundation
import ApplicationServices as AX
from Foundation import NSBundle

SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_%s"

# --- Speech framework (not wrapped by this PyObjC): load it and describe its callback.
objc.registerMetaDataForSelector(b"SFSpeechRecognizer", b"requestAuthorization:", {
    "arguments": {2: {"callable": {"retval": {"type": b"v"},
                                   "arguments": {0: {"type": b"^v"}, 1: {"type": b"q"}}}}}})
try:
    objc.loadBundle("Speech", {}, bundle_path="/System/Library/Frameworks/Speech.framework")
    SFSpeechRecognizer = objc.lookUpClass("SFSpeechRecognizer")
except Exception:
    SFSpeechRecognizer = None

# --- CoreGraphics and HIServices calls missing from this PyObjC.
_C = {}
try:
    objc.loadBundleFunctions(NSBundle.bundleWithIdentifier_("com.apple.CoreGraphics"), _C, [
        ("CGPreflightScreenCaptureAccess", b"Z"), ("CGRequestScreenCaptureAccess", b"Z")])
    objc.loadBundleFunctions(NSBundle.bundleWithIdentifier_("com.apple.HIServices"), _C, [
        ("AXIsProcessTrustedWithOptions", b"Z@")])
except Exception:
    pass

# AVAuthorizationStatus and SFSpeechRecognizerAuthorizationStatus share these values.
NOT_ASKED, DENIED, RESTRICTED, ALLOWED = 0, 1, 2, 3


def mic_status():
    return AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(AVFoundation.AVMediaTypeAudio)


def camera_status():
    return AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(AVFoundation.AVMediaTypeVideo)


def speech_status():
    return SFSpeechRecognizer.authorizationStatus() if SFSpeechRecognizer else RESTRICTED


def captions_stay_here():
    """Can this Mac recognize English by itself? If not, WebKit would send the sound to Apple, so Beluga goes without the quick captions."""
    if SFSpeechRecognizer is None:
        return False
    from Foundation import NSLocale
    r = SFSpeechRecognizer.alloc().initWithLocale_(NSLocale.localeWithLocaleIdentifier_("en-US"))
    return bool(r is not None and r.supportsOnDeviceRecognition())


def screen_ok():
    fn = _C.get("CGPreflightScreenCaptureAccess")
    return bool(fn()) if fn else False


def status():
    """Current state of every permission, for the panel."""
    mic, speech, cam = mic_status(), speech_status(), camera_status()
    return {
        "microphone": {"ok": mic == ALLOWED, "asked": mic != NOT_ASKED},
        "camera": {"ok": cam == ALLOWED, "asked": cam != NOT_ASKED},
        "speech": {"ok": speech == ALLOWED, "asked": speech != NOT_ASKED},
        "accessibility": {"ok": bool(AX.AXIsProcessTrusted()), "asked": True},
        "screen": {"ok": screen_ok(), "asked": True},
    }


def open_settings(pane):
    subprocess.call(["open", SETTINGS % pane])


def prompt_only(name):
    """Show macOS's own prompt for Accessibility or Screen Recording, which adds Beluga to the list."""
    if name == "accessibility":
        fn = _C.get("AXIsProcessTrustedWithOptions")
        if fn:
            fn({"AXTrustedCheckOptionPrompt": True})
    elif name == "screen":
        fn = _C.get("CGRequestScreenCaptureAccess")
        if fn:
            fn()


def request(name, done):
    """Ask for one permission. done() runs when macOS answers, or right away when
    the answer happens in System Settings."""
    if name == "microphone":
        if mic_status() == NOT_ASKED:
            AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                AVFoundation.AVMediaTypeAudio, lambda granted: done())
            return
        open_settings("Microphone")
    elif name == "camera":
        if camera_status() == NOT_ASKED:
            AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                AVFoundation.AVMediaTypeVideo, lambda granted: done())
            return
        open_settings("Camera")
    elif name == "speech":
        if SFSpeechRecognizer and speech_status() == NOT_ASKED:
            SFSpeechRecognizer.requestAuthorization_(lambda result: done())
            return
        open_settings("SpeechRecognition")
    elif name == "accessibility":
        fn = _C.get("AXIsProcessTrustedWithOptions")
        if fn:
            fn({"AXTrustedCheckOptionPrompt": True})
        open_settings("Accessibility")
    elif name == "screen":
        fn = _C.get("CGRequestScreenCaptureAccess")
        if fn:
            fn()  # first time: macOS shows its own prompt and adds Beluga to the list
        open_settings("ScreenCapture")
    done()

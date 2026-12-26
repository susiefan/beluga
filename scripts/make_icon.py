"""Draws the app icon from the whale (scripts/whale_svg.py) into scripts/bundle/Beluga.icns. Only needed when the whale changes; the result is in the repo.

  <Beluga's python> scripts/make_icon.py
"""
import os
import subprocess
import sys
import tempfile

import AppKit
import objc
from Foundation import NSObject, NSMakeRect

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import whale_svg  # noqa: E402

objc.loadBundle("WebKit", globals(), "/System/Library/Frameworks/WebKit.framework")
import WebKit  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bundle", "Beluga.icns")


class Painter(NSObject):
    def webView_didFinishNavigation_(self, page, nav):
        page.takeSnapshotWithConfiguration_completionHandler_(None, self.paint)

    @objc.python_method
    def paint(self, image, error):
        with tempfile.TemporaryDirectory() as tmp:
            icons = os.path.join(tmp, "Beluga.iconset")
            os.mkdir(icons)
            for size in (16, 32, 128, 256, 512):
                for k in (1, 2):
                    px = size * k
                    rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
                        None, px, px, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, 0, 0)
                    AppKit.NSGraphicsContext.saveGraphicsState()
                    context = AppKit.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
                    context.setImageInterpolation_(AppKit.NSImageInterpolationHigh)
                    AppKit.NSGraphicsContext.setCurrentContext_(context)
                    image.drawInRect_(NSMakeRect(0, 0, px, px))
                    AppKit.NSGraphicsContext.restoreGraphicsState()
                    rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(
                        os.path.join(icons, "icon_%dx%d%s.png" % (size, size, "@2x" if k == 2 else "")), True)
            subprocess.check_call(["iconutil", "-c", "icns", icons, "-o", OUT])
        print(OUT)
        AppKit.NSApp.terminate_(None)


app = AppKit.NSApplication.sharedApplication()
app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyProhibited)
view = WebKit.WKWebView.alloc().initWithFrame_(NSMakeRect(0, 0, 1024, 1024))
view.setValue_forKey_(False, "drawsBackground")
painter = Painter.alloc().init()
view.setNavigationDelegate_(painter)
view.loadHTMLString_baseURL_("<style>body{margin:0;background:transparent}</style>" + whale_svg.svg(icon=True), None)
app.run()

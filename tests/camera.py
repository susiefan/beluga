"""The live camera comes on in one step and goes off again. Looks only at window titles: no picture is taken or kept.

  <Beluga's python> tests/camera.py
"""
import os
import sys
import time

import AppKit

import notes as N
import skydive as K

import beluga_tools as T  # noqa: E402  (notes puts scripts/ on the path)

if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "20")))
    had = len(T._player_windows())
    began = time.time()
    told = T.live_camera(True)
    took = time.time() - began
    N.check("the camera window opens in one step (%.1f s)" % took, "on" in told and took < 8 and os.path.exists(T.CAMERA), told)
    running = [str(r.bundleIdentifier()) for r in AppKit.NSWorkspace.sharedWorkspace().runningApplications()]
    N.check("in QuickTime Player, with Photo Booth closed", T._camera_window() is not None and "com.apple.PhotoBooth" not in running)
    time.sleep(1)
    told = T.live_camera(False)
    N.check("and closes again", "off" in told and not os.path.exists(T.CAMERA) and N.until(lambda: len(T._player_windows()) == had, 5), told)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

"""Command+B, as a person presses it: hides Beluga when it's in view, brings it back, and finds the minimized pill.   <Beluga's python> tests/hotkey.py"""
import os
import sys

import Quartz

import live as L
import menu as M
import notes as N
import skydive as K

CMD_B = (11, Quartz.kCGEventFlagMaskCommand)


def shown(layers=(3, 25)):
    """The panel or the pill, not Beluga's name in the menu bar."""
    return next((w for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
                 if w.get("kCGWindowOwnerName") == "Beluga" and w.get("kCGWindowLayer") in layers and w["kCGWindowBounds"]["Height"] > 60), None)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "60")))
    M.open_panel()
    N.check("the panel is there", N.until(shown, 4))
    L.key(*CMD_B)
    N.check("Command+B hides it", N.until(lambda: not shown(), 3, 0.05))
    L.key(*CMD_B)
    N.check("and brings it back", N.until(shown, 3, 0.05))
    M.press(M.button("[Mm]inimi"))
    N.check("the pill sits above other apps", N.until(lambda: shown((25,)), 3, 0.05))
    L.key(*CMD_B)
    N.check("Command+B hides the pill too", N.until(lambda: not shown(), 3, 0.05))
    L.key(*CMD_B)
    N.check("and brings the pill back", N.until(lambda: shown((25,)), 3, 0.05))
    M.open_panel()
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

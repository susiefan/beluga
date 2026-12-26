"""How long Beluga waits for the screen, with a made-up screen and clock. Nothing is looked at, clicked or sent.     <Beluga's python> tests/waiting.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_tools as B  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


class Clock(object):
    now = 1000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


clock = B.time = Clock()
page = lambda n: bytes([n * 40 % 250]) * (96 * 60 * 4)
screen = [lambda t: 0]                              # which page is on screen, by the clock
B.glance = lambda: (clock.sleep(0.06), page(screen[0](clock.now)))[1]


def timed(do, *a):
    start = clock.now
    said = do(*a)
    return said, round(clock.now - start, 2)


def fresh(f):
    B.shown.update(at=0, look=None, restless=False)
    start = clock.now
    screen[0] = lambda t: f(t - start)


fresh(lambda t: 0)
_, took = timed(B.settle)
check("a click that changes nothing is followed by a look after 0.8 s at most", took <= 0.8, took)
fresh(lambda t: int(min(t, 1.0) * 5))
_, took = timed(B.settle)
check("a page that keeps arriving for a second is waited for", 1.0 < took < 1.8, took)
fresh(lambda t: int(t * 10) % 5)
_, took = timed(B.settle)
check("a playing video holds it up 1.8 s at most", took <= 1.8, took)
_, took = timed(B.settle)
check("and only once", took <= 1.0, took)

# the page was ready before the model asked to wait: that used to take all 8 seconds
fresh(lambda t: 0 if t < 1.2 else 1)
B.settle()
clock.sleep(2)                                      # the model thinks, and meanwhile the page arrives
said, took = timed(B.wait_for_page, 8)
check("a page that came while the model was thinking is noticed at once", took <= 1.2 and "changed" in said, [said, took])
fresh(lambda t: 0)
B.settle()
clock.sleep(2)
said, took = timed(B.wait_for_page, 10)
check("a page that was ready already is waited for 3.2 s at most, not 10", took <= 3.2 and said.startswith("Nothing changed in"), [said, took])
said, took = timed(B.wait_for_page, 1)
check("a shorter wait stays short", took <= 1.5, took)
fresh(lambda t: 0 if t < 4.5 else 1)
B.settle()
said, took = timed(B.wait_for_page, 8)
more = timed(B.wait_for_page, 8)
check("a slow page is seen on the second wait", "Nothing changed" in said and "changed and settled" in more[0], [said, more])
fresh(lambda t: int(t * 10) % 5)
said, took = timed(B.wait_for_page, 5)
check("a page that never holds still ends on time, and it says so", took <= 5.6 and "still changing" in said, [said, took])


def broken():
    raise RuntimeError("no picture")


B.glance = broken
_, took = timed(B.settle)
check("without screen access it goes on, and the screenshot explains", took <= 0.8 and B.shown["look"] is None, took)

print("%d of %d" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)

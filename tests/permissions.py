"""Allow all, with stand-in permissions: every missing one is asked for once, one after another. No macOS prompt appears.
  <Beluga's python> tests/permissions.py"""
import os
import sys
import tempfile

os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import beluga_app as A  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail)


class Panel(object):
    pushed = watched = 0

    def push_permissions(self):
        self.pushed += 1

    def watch_permissions(self):
        self.watched += 1


class Fake(object):
    def __init__(self, missing, refuse=()):
        self.missing, self.refuse, self.asked, self.pages, self.open = set(missing), set(refuse), [], [], 0

    def status(self):
        return {n: {"ok": n not in self.missing} for n in ("microphone", "camera", "speech", "accessibility", "screen")}

    def request(self, name, done):
        self.open += 1
        assert self.open == 1, "two dialogs at once"
        self.asked.append(name)
        self.missing -= {name} - self.refuse
        self.open -= 1
        done()

    def prompt_only(self, name):
        self.asked.append(name)

    def open_settings(self, pane):
        self.pages.append(pane)


def allow_all(fake):
    A.P, panel = fake, Panel()
    A.AppHelper = type("Now", (), {"callAfter": staticmethod(lambda f, *a: f(*a))})
    method = next(v for k, v in vars(next(c for c in vars(A).values() if isinstance(c, type) and "allow_all" in vars(c))).items() if k == "allow_all")
    getattr(method, "callable", method)(panel)
    return panel


every = ("microphone", "camera", "speech", "accessibility", "screen")
f = Fake(every)
p = allow_all(f)
check("one click asks for all five, in order, each once", f.asked == list(every), f.asked)
check("System Settings opens once, at the first one left", f.pages == ["Accessibility"], f.pages)
check("the panel is told and keeps watching", p.pushed == 1 and p.watched == 1)
f = Fake(("camera", "screen"))
allow_all(f)
check("only missing ones are asked for", f.asked == ["camera", "screen"] and f.pages == ["ScreenCapture"], (f.asked, f.pages))
f = Fake(every, refuse=("microphone",))
allow_all(f)
check("a no to one still leads to the others", f.asked == list(every), f.asked)
f = Fake(())
allow_all(f)
check("nothing missing, nothing asked", not f.asked and not f.pages)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

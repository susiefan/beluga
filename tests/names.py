"""The names people use for apps and keys. No screen, nothing opens and no key is pressed.     <Beluga's python> tests/names.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_tools as T  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


top = tempfile.mkdtemp()
paths = []
for app in ("Logic Pro X", "zoom.us", "Microsoft Word", "Microsoft Excel", "Google Chrome", "Visual Studio Code", "NeteaseMusic", "NeteaseMusic 2", "R", "Notes"):
    paths.append(os.path.join(top, app + ".app"))
    os.makedirs(paths[-1])
base = lambda found: os.path.basename(found[0])[:-4] if found[0] else None
for said, want in (("Logic Pro", "Logic Pro X"), ("logic", "Logic Pro X"), ("Logic Pro X", "Logic Pro X"), ("Zoom", "zoom.us"), ("zoom.us", "zoom.us"),
                   ("google chrome", "Google Chrome"), ("GoogleChrome.app", "Google Chrome"), ("Visual Studio", "Visual Studio Code"), ("R", "R"), ("NeteaseMusic", "NeteaseMusic"), ("Chrome", "Google Chrome"), ("word", "Microsoft Word")):
    got = T.find_app(said, paths)
    check("%r is %s" % (said, want), base(got) == want, got)
got = T.find_app("Microsoft", paths)
check("two that fit: it doesn't guess, and names both", got[0] is None and sorted(got[1]) == ["Microsoft Excel", "Microsoft Word"], got)
got = T.find_app("Notse", paths)
check("a near miss is suggested, not opened", got[0] is None and got[1] == ["Notes"], got)
check("a short or made-up name opens nothing", T.find_app("Pro", paths)[0] is None and T.find_app("Sunrise", paths) == (None, []) and T.find_app("", paths) == (None, []))

for keys, want in (("cmd+n", ("n", ["cmd"])), ("cmd + shift + N", ("n", ["cmd", "shift"])), ("*", ("8", ["shift"])), ("cmd+minus", ("-", ["cmd"])), ("cmd+-", ("-", ["cmd"])),
                   ("cmd++", ("=", ["cmd", "shift"])), ("+", ("=", ["shift"])), ("cmd+plus", ("=", ["cmd", "shift"])), ("?", ("/", ["shift"])), ("shift+?", ("/", ["shift"])),
                   ("Return", ("return", [])), (" ", ("space", [])), ("⌘+s", ("s", ["cmd"])), ("×", ("8", ["shift"])), ("up arrow", ("up", []))):
    try:
        got = T.key_of(keys)
    except ValueError as e:
        got = str(e)
    check("%r" % keys, got == want, got)
for bad in ("", "cmd+banana", "hyper+n", "cmd+"):
    try:
        got = T.key_of(bad)
    except ValueError:
        got = None
    check("%r is refused" % bad, got is None or bad == "cmd+" and got is None, got)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

"""Finds a recording on this Mac by its name or path, to turn its melody into notes. Looks at names only; nothing leaves the Mac."""
import os
import re
import subprocess
import time

KINDS = (".m4a", ".wav", ".mp3", ".aif", ".aiff", ".aac", ".caf", ".flac", ".mp4")
HOME = os.path.expanduser("~")
PLACES = ("Downloads", "Desktop", "Music", "Documents", "Movies")


def _clean(name):
    """The words of a name: 'my Elm.m4a recording' gives 'elm'."""
    name = re.sub(r"(?i)\.(%s)(?![a-z0-9])" % "|".join(k[1:] for k in KINDS), " ", name)
    name = re.sub(r"(?<=[A-Za-z0-9])(?=[\u3400-\u9fff])|(?<=[\u3400-\u9fff])(?=[A-Za-z0-9])", " ", name)        # "我的Elm录音" is three words
    words = [w for w in re.split(r"[\s_\-.,'’\"“”()]+", name.lower()) if w]
    short = [w for w in words if w not in ("my", "the", "a", "file", "audio", "recording", "录音", "录音文件", "文件", "那个", "这个", "我的", "那段", "这段", "那个录音", "这个录音")]
    return short or words


def _spotlight(word):
    safe = re.sub(r"[\"\\*'$]", "", word)
    if not safe:
        return []
    try:
        out = subprocess.run(["mdfind", "-onlyin", HOME, 'kMDItemFSName == "*%s*"cd' % safe], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=15).stdout
        return out.decode("utf-8", "replace").splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return []


def _look(folders):
    """The top two levels of the usual folders, for a Mac where Spotlight is off."""
    for top in folders:
        for here, inside, files in os.walk(top):
            inside[:] = [] if here != top else [d for d in inside if not d.startswith(".")]
            for f in files:
                yield os.path.join(here, f)


def find(name, search=_spotlight, folders=None):
    """Every recording that fits, the best first. A path gives that file alone. The same file in two places counts once."""
    name = (name or "").strip().strip("\"'“”")
    path = os.path.expanduser(name)
    if os.path.isabs(path):
        return [path] if os.path.isfile(path) and path.lower().endswith(KINDS) else []
    words = _clean(name)
    if not words:
        return []
    fits = lambda p: p.lower().endswith(KINDS) and "/Library/" not in p and not os.path.basename(p).startswith(".") and \
        all(w in os.path.basename(p).lower() for w in words)
    found = [p for p in search(max(words, key=len)) if fits(p) and os.path.isfile(p)]
    if not found:
        found = [p for p in _look(folders or [os.path.join(HOME, d) for d in PLACES]) if fits(p)]
    exact = [p for p in found if _clean(os.path.basename(p)) == words]
    found = exact or found
    place = lambda p: next((i for i, d in enumerate(PLACES) if p.startswith(os.path.join(HOME, d) + os.sep)), len(PLACES))
    found.sort(key=lambda p: (place(p), -os.path.getmtime(p)))
    once, seen = [], set()
    for p in found:
        same = (os.path.basename(p).lower(), os.path.getsize(p))
        if same not in seen:
            seen.add(same)
            once.append(p)
    return once


def line(path):
    folder = os.path.dirname(path).replace(HOME, "~", 1)
    return "%s, in %s, from %s" % (os.path.basename(path), folder, time.strftime("%b %d, %Y", time.localtime(os.path.getmtime(path))))


def title(path):
    """A file name for the notes: the recording's own, without what a file name can't hold."""
    return re.sub(r"[/:\\\x00-\x1f]+", " ", os.path.splitext(os.path.basename(path))[0]).strip()[:60] or "Recording"

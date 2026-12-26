#!/usr/bin/env python3
"""The commit rule, enforced: a user's memory and personal details never enter this repo. See AGENTS.md.

  python3 scripts/check_commit.py --staged     what is about to be committed   (.githooks/pre-commit)
  python3 scripts/check_commit.py --push       every commit about to be pushed (.githooks/pre-push)
  python3 scripts/check_commit.py --all        every file in the repo now      (every pull request)

On a Mac with Beluga it also looks for what Beluga remembers: your facts, and anything it once answered you. Those are compared here and
never printed in full or written down. Python's standard library only.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import beluga_share as share  # noqa: E402

XCODE = "/Applications/Xcode.app/Contents/Developer/usr/bin/git"
GIT = os.environ.get("BELUGA_GIT") or (XCODE if os.path.exists(XCODE) else shutil.which("git") or "git")
PRIVATE = [   # paths that hold someone's memory, whatever is in them
    (r"^memory/(?!README\.md$|\.gitignore$)", "memory/ is the user's own; only its README is committed"),
    (r"^\.beluga/|(^|/)(runs|teach|voice-profile|skydive-shots|camera|library)/", "this folder holds what Beluga saw or heard"),
    (r"\.(sqlite|sqlite3|db|jsonl)(-\w+)?$", "databases and logs hold conversations"),
    (r"(^|/)(skydive-results\.md|workflows\.json|brain\.json|mcp\.json|app\.log|\.env[^/]*)$", "this file holds one person's results or settings"),
    (r"\.(mov|mp4|m4a|mp3|aif|aiff|heic|mid)$", "recordings are personal"),
    (r"^(?!app/voice/).*\.wav$", "recordings are personal; only Beluga's own lines in app/voice/ are committed"),
    (r"^(?!app/|docs/images/).*\.(png|jpe?g|gif|webp|pdf)$", "screenshots are personal; drawings for the docs go in docs/images/"),
    (r"\.pyc$", "compiled files don't belong here"),
    (r"(?i)(^|/)(dashboard/|internal/)|launch-?strategy|(^|/)(requirements|skydive-parity)\.md$|^preview\.html$|^\.claude/", "planning files are internal; they live outside this repo"),
]
WHOLE = 60      # this many characters in a row from one of Beluga's answers is not a coincidence


def git(*args):
    return subprocess.run([GIT, "-c", "core.quotepath=off"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def remembered():
    """What Beluga on this Mac has told its user, to compare with. Nothing on any other computer."""
    states = [os.environ.get("BELUGA_STATE"), os.path.expanduser("~/Library/Application Support/Beluga"), os.path.join(os.path.dirname(HERE), "memory")]
    facts, answers = set(), []
    for path in {os.path.join(s, "memory.sqlite") for s in states if s}:
        if not os.path.exists(path):
            continue
        db = sqlite3.connect("file:%s?mode=ro" % path.replace("?", "%3f"), uri=True)
        for query, keep in (("SELECT value FROM facts WHERE deleted=0", facts.add), ("SELECT answer FROM turns", answers.append)):
            try:
                for (words,) in db.execute(query):
                    words = " ".join(str(words or "").split())
                    if len(words) >= (4 if keep == facts.add else WHOLE):
                        keep(words)
            except sqlite3.Error:
                pass                                        # an older memory without that table
        db.close()
    return facts, answers


def me():
    """This computer's account and Git address."""
    words = set()
    try:
        import pwd
        words.add(pwd.getpwuid(os.getuid()).pw_name)
    except (ImportError, KeyError):
        pass
    try:
        words.add(git("config", "user.email").decode().strip())
    except (OSError, subprocess.CalledProcessError):
        pass
    return {w for w in words if len(w) >= 4 and w not in ("root", "user", "admin", "runner") and "noreply" not in w}


def community(text):
    """The list of other people's repos: every entry has to say exactly what it points at."""
    try:
        entries = json.loads(text)["workflows"]
    except (ValueError, KeyError, TypeError):
        return ["it isn't valid JSON with a \"workflows\" list"]
    wrong, names = [], set()
    look = {"name": r"[a-z0-9]+(-[a-z0-9]+)*", "description": r".{10,1024}", "repo": r"https://github\.com/[\w.-]+/[\w.-]+", "file": r"(?!/)(?!.*\.\.)[\w./ -]+\.md",
            "commit": r"[0-9a-f]{40}", "author": r"[\w-]+", "license": r"[\w.+-]+"}
    for i, e in enumerate(entries, 1):
        wrong += ["entry %d: \"%s\" is missing or not in the right form" % (i, k) for k, form in look.items()
                  if not re.match("(?:%s)$" % form, str(e.get(k, "")) if isinstance(e, dict) else "")]
        if isinstance(e, dict):
            if e.get("name") in names:
                wrong.append("entry %d: the name is already taken" % i)
            names.add(e.get("name"))
    return wrong


def look(path, data, known, answers):
    """What is wrong with one file, in plain words."""
    wrong = [why for pattern, why in PRIVATE if re.search(pattern, path)]
    if wrong or b"\0" in data[:8000]:
        return wrong
    text = data.decode("utf-8", "replace")
    skill = re.match(r"workflows/(?!README\.md$)([^/]+\.md)$", path)
    if skill:
        wrong += share.problems(text, None if skill.group(1) == "TEMPLATE.md" else skill.group(1), known)
    else:
        wrong += ["line %d has %s: %s" % (n, kind, words) for n, kind, words in share.personal(text, known)]
    if path == "workflows/community.json":
        wrong += community(text)
    flat = " ".join(text.split())
    for answer in answers:
        piece = next((answer[i:i + WHOLE] for i in range(0, len(answer) - WHOLE + 1, 12) if answer[i:i + WHOLE] in flat), None)
        if piece:
            wrong.append("it repeats something Beluga told you: “%s…”" % piece[:24])
    return wrong


def staged():
    names = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
    return [(n, git("show", ":" + n)) for n in names if n]


def everything():
    """Files in the repo now, and new ones Git would add."""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    return [(n, open(n, "rb").read()) for n in names if n and os.path.isfile(n)]


def pushed(lines):
    """Every version of every file in the commits that would leave this computer: an old commit tells as much as a new one."""
    out, seen = [], set()
    for line in lines:
        part = line.split()
        if len(part) != 4 or not part[1].strip("0"):
            continue                                        # a branch being deleted
        since = [] if not part[3].strip("0") else ["^" + part[3]]
        for commit in git("rev-list", part[1], *(since or ["--not", "--remotes"])).decode().split():
            for row in git("diff-tree", "-r", "--root", "--no-commit-id", "--diff-filter=ACMR", "-z", "-m", commit).decode().split("\0:"):
                info, _, name = row.lstrip(":").partition("\0")
                name = name.rstrip("\0")
                blob = info.split()[3] if len(info.split()) > 3 else ""
                if name and (blob, name) not in seen:
                    seen.add((blob, name))
                    out.append((name, git("cat-file", "blob", blob), commit[:7]))
    return out


def main():
    mode = (sys.argv[1:] or ["--all"])[0]
    os.chdir(git("rev-parse", "--show-toplevel").decode().strip())
    files = {"--staged": staged, "--all": everything, "--push": lambda: pushed(sys.stdin.readlines())}[mode]()
    facts, answers = remembered()
    known = sorted(facts | me())
    bad = 0
    for entry in files:
        for why in look(entry[0], entry[1], known, answers)[:5]:
            bad += 1
            if bad <= 40:
                print("%s%s: %s" % (entry[0], " (commit %s)" % entry[2] if len(entry) > 2 else "", why))
    if bad:
        print("\nStopped: %d thing%s above %s personal or not ready to share. Nothing was changed. Take %s out and try again (the rule is in AGENTS.md)."
              % (bad, "" if bad == 1 else "s", "looks" if bad == 1 else "look", "it" if bad == 1 else "them"))
        if mode == "--push":
            print("If it's in an old commit, publish from a fresh copy without the old history.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""The commit rule (AGENTS.md): memory and personal details are refused, general how-to is let through. Uses a throwaway Git project, so
nothing here is committed for real. Runs anywhere.   python3 tests/commit_rule.py"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_share as share  # noqa: E402
import check_commit as rule  # noqa: E402

results = []
at = "@"            # addresses are put together here, so this file itself holds none


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


box, state = tempfile.mkdtemp(), tempfile.mkdtemp()
env = dict(os.environ, BELUGA_STATE=state, HOME=state, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Alex Example", GIT_AUTHOR_EMAIL="alex" + at + "example.com",
           GIT_COMMITTER_NAME="Alex Example", GIT_COMMITTER_EMAIL="alex" + at + "example.com")


def git(*args):
    return subprocess.run([rule.GIT, "-C", box] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)


def put(path, text):
    path = os.path.join(box, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())


def commit(path, text):
    """Try to commit one file: (did it go in, what was said)."""
    put(path, text)
    git("add", "-f", path)
    run = git("commit", "-m", "test")
    if run.returncode:
        git("reset", "-q", "HEAD", "--", path)
        os.remove(os.path.join(box, path))
        git("checkout", "-q", "--", ".")
    return run.returncode == 0, run.stdout.decode()


# a Mac with a Beluga that knows something
db = sqlite3.connect(os.path.join(state, "memory.sqlite"))
db.executescript("CREATE TABLE facts(value TEXT, deleted INTEGER DEFAULT 0); CREATE TABLE turns(answer TEXT);")
db.execute("INSERT INTO facts(value) VALUES('Examplina')")
ANSWER = "I put the sample lamp, the sample rug and the sample chair in your cart, and I stopped before paying for them."
db.execute("INSERT INTO turns VALUES(?)", (ANSWER,))
db.commit()
db.close()

git("init", "-q")
KEEP = {"scripts": ("check_commit.py", "beluga_share.py", "beluga_memory.py"), ".githooks": ("pre-commit", "pre-push"), "memory": ("README.md", ".gitignore"),
        "workflows": ("README.md", "TEMPLATE.md", "community.json")}
for folder, names in KEEP.items():
    os.makedirs(os.path.join(box, folder))
    for name in names:
        shutil.copy(os.path.join(ROOT, folder, name), os.path.join(box, folder, name))
shutil.copy(os.path.join(ROOT, ".gitignore"), box)
git("config", "core.hooksPath", ".githooks")
git("add", "-A")
first = git("commit", "-m", "start")
check("the project itself passes", first.returncode == 0, first.stdout.decode())
names = git("ls-files").stdout.decode().split()
check("the memory folder is there for everyone who downloads it", "memory/README.md" in names and "memory/.gitignore" in names, names)
for path in ("memory/memory.sqlite", "memory/skills/mine.md", "memory/voice/profile.md", "memory/runs/run-1.jsonl"):
    put(path, "mine")
status = git("status", "--porcelain").stdout.decode()
check("and Git ignores whatever Beluga puts in it", status.strip() == "", status)
for path in ("memory/skills/mine.md", "memory/notes.txt"):
    check("forcing %s in is refused" % path, not commit(path, "mine")[0])
for path in ("docs/talks.sqlite", "runs/run-2.jsonl", "docs/skydive-results.md", "docs/screen.png", "hum.m4a", "docs/voice.wav"):
    check("%s is refused wherever it is" % path, not commit(path, b"\0x")[0])
for path in ("docs/dashboard/index.html", "docs/requirements.md", "My-Launch-Strategy.md", "preview.html", ".claude/launch.json"):
    check("%s is internal, so it is refused" % path, not commit(path, "plan")[0])
for what, words in (("an email address", "write to sam" + at + "gmail.com"), ("a phone number", "call (646) 555-" + "2368"), ("a card number", "4242 4242 4242 " + "4242"),
                    ("a key", "sk-" + "a1" * 12), ("someone's folder", "/Users/" + "samuel/notes"), ("a street address", "350 " + "Fifth Avenue"),
                    ("a link to someone's own file", "https://docs.google.com/document" + "/d/1abcDEF/edit"), ("a remembered fact", "ask " + "Examplina" + " first")):
    went, said = commit("docs/a.md", "Step 1: %s.\n" % words)
    check("%s is refused" % what, not went and "Stopped" in said, said)
went, said = commit("docs/a.md", "It said: " + ANSWER[:80])
check("so is something Beluga once answered", not went and "Beluga told you" in said and ANSWER[:40] not in said, said)
went, said = commit("docs/how.md", "Open Gmail and search category:promotions older_than:1y. Write to alex" + at + "example.com, 555-0100. 1280x800, 2026-12-19, "
                    "version 10.6.1, 1340 469 1440.\n")
check("how to do something goes in", went, said)

with open(os.path.join(ROOT, "workflows", "TEMPLATE.md")) as f:
    template = f.read()
check("the template is itself right", share.problems(template) == [], share.problems(template))
went, said = commit("workflows/find-a-moment-in-a-video.md", template)
check("a shared workflow goes in", went, said)
check("under another file name it doesn't", not commit("workflows/other.md", template)[0])
went, said = commit("workflows/x.md", template.replace("name: find-a-moment-in-a-video", "name: x").replace("## Never", "## Notes"))
check("a missing section is named", not went and "## Never" in said, said)
went, said = commit("workflows/x.md", template.replace("name: find-a-moment-in-a-video", "name: x").replace("the red bicycle", "sam" + at + "gmail.com"))
check("a workflow with someone's email in it is refused", not went and "an email address" in said, said)
good = {"name": "a-b", "description": "Does one small thing.", "repo": "https://github.com/alex/x", "file": "SKILL.md", "commit": "a" * 40, "author": "alex", "license": "MIT"}
listed = lambda *entries: rule.community(json.dumps({"workflows": list(entries)}))
check("a posted repo goes on the list", listed(good) == [], listed(good))
for k, v in (("commit", "main"), ("repo", "http://example.com/x"), ("file", "../x.md"), ("license", "")):
    check("but not with %s \"%s\"" % (k, v), listed(dict(good, **{k: v})))
check("nor twice under one name", listed(good, good))

# an old commit tells as much as a new one
far = tempfile.mkdtemp()
subprocess.run([rule.GIT, "init", "-q", "--bare", far], env=env)
git("remote", "add", "far", far)
put("docs/old.md", "write to sam" + at + "gmail.com\n")
git("add", "-A")
git("commit", "-q", "--no-verify", "-m", "slip")
git("rm", "-q", "docs/old.md")
git("commit", "-q", "-m", "take it out again")
pushed = git("push", "far", "HEAD:refs/heads/main")
check("an old commit with personal details can't be pushed", pushed.returncode != 0 and "an email address" in pushed.stdout.decode(), pushed.stdout.decode())
git("reset", "-q", "--soft", "HEAD~2")
pushed = git("push", "far", "HEAD:refs/heads/main")
check("without it, the push goes through", pushed.returncode == 0, pushed.stdout.decode())
for folder in (box, state, far):
    shutil.rmtree(folder, ignore_errors=True)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

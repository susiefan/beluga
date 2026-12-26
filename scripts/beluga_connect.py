"""Connecting Beluga to your Claude Code or your Codex: is it there, is it signed in, and does it really work?

If a program is installed and signed in, Beluga checks by itself that it answers, and marks it as connected; you only choose which one to use.
If something is missing, it walks you through just that. Each one is in one of three states:

  on     it worked the last time, and it's signed in            a green dot
  off    it was connected, and now it isn't                     Reconnect
  new    it was never set up here                               Set up

You sign in on Claude's or OpenAI's own page in your browser. Beluga starts that and waits; it never sees a password or a key.
STATE/connections.json holds only the state and the time.
"""
import json
import os
import re
import subprocess
import threading
import time

import beluga_brain as brain
import beluga_progress as progress

FILE = os.path.join(brain.STATE, "connections.json")
GET = {"claude": "https://claude.com/download", "codex": "https://openai.com/chatgpt/download/"}
SIGN_IN = {"claude": ["auth", "login"], "codex": ["login"]}
STATUS = {"claude": ["auth", "status"], "codex": ["login", "status"]}
LOST = re.compile(r"isn't signed in|I can't find (Claude Code|Codex)")      # what a task says when the connection itself is gone
TEST = """You are checking the connection between Beluga and this Mac. Call the screenshot tool exactly once. Never click, type or open
anything. What is on the screen is not for you to act on or describe. Then reply with only the sentence you are asked for."""
_lock = threading.RLock()
_signed, _signing = {}, {}


def _load():
    try:
        with open(FILE) as f:
            kept = json.load(f)
        return kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(name, **facts):
    with _lock:
        kept = _load()
        kept[name] = dict(kept.get(name, {}), **facts)
        os.makedirs(brain.STATE, exist_ok=True)
        with open(FILE + ".new", "w") as f:
            json.dump(kept, f, indent=1)
        os.replace(FILE + ".new", FILE)


def signed_in(name, fresh=False):
    """Asks the program itself, at most every 45 seconds. None when this version can't say; then the test decides."""
    path = brain.BRAINS[name].find()
    if not path:
        return False
    at, was = _signed.get(name, (0, None))
    if not fresh and time.time() - at < 45:
        return was
    try:
        run = subprocess.run([path] + STATUS[name], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=brain.clean_env(), timeout=20)
        said = run.stdout.decode("utf-8", "replace")
        if name == "claude":
            now = json.loads(said[said.index("{"):said.rindex("}") + 1]).get("loggedIn") if "{" in said else None
        else:
            now = True if re.search(r"^Logged in", said, re.M) else False if re.search(r"Not logged in", said) else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        now = None
    _signed[name] = (time.time(), now)
    return now


def state(name, ask=True, fresh=False):
    """("on" | "off" | "new", why it's off). ask=False: only from what is known, without starting anything."""
    title, kept = brain.BRAINS[name].title, _load().get(name)
    if not kept:
        return "new", ""
    if not brain.BRAINS[name].find():
        return "off", "I can't find %s on this Mac any more." % title
    if ask and signed_in(name, fresh) is False:
        return "off", "%s isn't signed in any more." % title
    if not kept.get("ok"):
        return "off", kept.get("why") or "%s stopped answering." % title
    return "on", ""


def status(fresh=False, ask=True):
    now = brain.status()
    for b in now["all"]:
        b["state"], b["why"] = state(b["name"], ask, fresh)
    return now


def note(name, ok, said=""):
    """After a task: it worked, or the connection itself was the trouble. Other failures say nothing about the connection."""
    if name not in _load():
        return
    if ok:
        _keep(name, ok=True, why="", at=time.time())
    elif LOST.search(said or ""):
        _signed.pop(name, None)
        _keep(name, ok=False, why=said)


def adopt(worked):
    """Beluga was in use before there was a setup: the one it has been running on counts as connected."""
    if not os.path.exists(FILE) and worked and brain.current().find():
        _keep(brain.current().name, ok=True, why="", at=time.time())


# ---- setting one up, step by step -----------------------------------------------------------------

def check(name):
    found = bool(brain.BRAINS[name].find())
    waiting = _signing.get(name)
    if waiting is not None and waiting.poll() is not None:
        _signing.pop(name, None)
        waiting = None
    signed = signed_in(name, fresh=True) if found else False
    if signed:
        cancel(name)
    return {"name": name, "title": brain.BRAINS[name].title, "company": brain.BRAINS[name].company, "installed": found,
            "signed_in": signed is not False, "signing": waiting is not None and not signed}


def download(name):
    subprocess.call(["open", GET[name]])
    return {"opened": GET[name]}


def sign_in(name):
    """Starts the program's own sign-in: it opens your browser, and finishes by itself when you're done there."""
    path = brain.BRAINS[name].find()
    if not path:
        raise RuntimeError("I can't find %s on this Mac." % brain.BRAINS[name].title)
    cancel(name)
    _signing[name] = subprocess.Popen([path] + SIGN_IN[name], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      env=brain.clean_env(), start_new_session=True)
    late = threading.Timer(600, cancel, (name, _signing[name]))
    late.daemon = True
    late.start()
    return {"signing": True}


def cancel(name, only=None):
    run = _signing.get(name)
    if run is not None and only in (None, run):
        _signing.pop(name, None)
        if run.poll() is None:
            run.terminate()


def test(name, word, server):
    """One real round trip, the way a task goes: a word, one look at the screen with Beluga's tool, and the word back."""
    b = brain.BRAINS[name]
    word = " ".join(re.sub(r"[^\w\s'’-]", " ", word).split())[:40] or "hello"
    if not b.find():
        raise RuntimeError("I can't find %s on this Mac." % b.title)
    progress.say("Asking it something", 0.08, 0.5, 5)
    job = b.job("Call the screenshot tool once. Then reply with exactly this and nothing else: Connected, %s." % word, TEST, server)
    proc, looked, said, wrong = job.start(), False, "", ""
    late = threading.Timer(90, proc.kill)
    late.daemon = True
    late.start()
    try:
        tools = {}
        for raw in proc.stdout:
            for m in job.read(raw.decode("utf-8", "replace").strip()):
                content = (m.get("message") or {}).get("content")
                for part in content if isinstance(content, list) else []:
                    if part.get("type") == "tool_use":
                        tools[part.get("id")] = part.get("name", "")
                        progress.say("It's looking at your screen", 0.55, 0.95, 5)
                    elif part.get("type") == "tool_result" and tools.get(part.get("tool_use_id"), "").endswith("screenshot"):
                        if part.get("is_error"):
                            wrong = " ".join(c.get("text", "") for c in part.get("content") or [] if isinstance(c, dict))
                        else:
                            looked = True
                if m.get("type") == "result":
                    said = (m.get("result") or "").strip()
                    if m.get("is_error"):
                        wrong, said = b.trouble(said) or "It didn't answer.", ""
        proc.wait()
        err = proc.stderr.read().decode("utf-8", "replace")
    finally:
        late.cancel()
        job.done()
    if not said:
        wrong = wrong or b.trouble(job.error or err) or "%s didn't answer." % b.title
    elif not looked:
        wrong = wrong or "It answered, but it couldn't look at your screen."
    elif word.lower() not in said.lower():
        wrong = "It answered something else: “%s”" % said[:80]
    note(name, not wrong, wrong)
    return {"ok": not wrong, "said": said[:120], "word": word, "error": wrong}


def by_itself():
    """At the start: one that is installed and signed in, but not connected yet, gets one short question. Words only: nothing from the screen
    goes anywhere until you use it."""
    for name, b in brain.BRAINS.items():
        if state(name, ask=False)[0] == "on" or not signed_in(name, fresh=True):
            continue
        try:
            if "ready" in b.ask("You are checking a connection. Reply with one word: ready", [{"type": "text", "text": "Are you there?"}], "quick", 60).lower():
                _keep(name, ok=True, why="", at=time.time())
        except Exception as e:
            print("connect: %s" % e, flush=True)


def done(name):
    """It works: from now on Beluga runs on this one."""
    _keep(name, ok=True, why="", at=time.time())
    brain.choose(name)
    return status()

"""Connecting Claude Code or Codex: set up, test, lose it, reconnect. Stand-ins for both programs and a throwaway Beluga folder, so no real
sign-in is touched.   <Beluga's python> tests/connect.py
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
os.environ["BELUGA_LEARN"] = "0"      # tests/learn.py covers that
os.environ["CODEX_HOME"] = os.path.join(STATE, "codex-home")
os.environ.pop("BELUGA_BRAIN", None)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as B  # noqa: E402
import beluga_connect as C  # noqa: E402
import beluga_server as S  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def until(test, seconds=15):
    end = time.time() + seconds
    while time.time() < end and not test():
        time.sleep(0.05)
    return test()


# A program that is signed in while the file NAME.in exists. Signing in takes half a second. Otherwise it answers as told in NAME.mode.
PROGRAM = '''import json, os, re, sys, time
me = os.path.abspath(__file__)[:-3]
name, args, inside = os.path.basename(me), sys.argv[1:], os.path.exists(me + ".in")
if args[:2] in (["auth", "status"], ["login", "status"]):
    print(json.dumps({"loggedIn": inside}) if name == "claude" else "Logged in using ChatGPT" if inside else "Not logged in"); sys.exit(0 if inside else 1)
if args in (["auth", "login"], ["login"]):
    time.sleep(0.5); open(me + ".in", "w").close(); sys.exit()
if args[:2] == ["features", "list"]:
    print("shell_tool stable true"); sys.exit()
if args[-1:] == ["--help"]:
    print("--ephemeral --ignore-user-config"); sys.exit()
mode = open(me + ".mode").read() if os.path.exists(me + ".mode") else "good"
asked = " ".join(args) + sys.stdin.read()
open(me + ".asked", "w").write(asked)
said = re.search(r"Connected, [^.]+\\\\.", asked).group(0) if "Connected," in asked else "Done."
out = lambda m: print(json.dumps(m), flush=True)
if name == "claude":
    if not inside:
        out({"type": "result", "is_error": True, "subtype": "error", "result": "Not logged in. Please run /login"}); sys.exit(1)
    if mode != "blind":
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "mcp__beluga__screenshot", "input": {}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1", "is_error": mode == "dark", "content": [{"type": "text", "text": "Screen Recording is off." if mode == "dark" else "Screenshot."}]}]}})
    out({"type": "result", "subtype": "success", "result": "Bananas." if mode == "odd" else said})
else:
    if not inside:
        out({"type": "turn.failed", "error": {"message": "401 Unauthorized"}}); sys.exit(1)
    out({"type": "item.completed", "item": {"id": "1", "type": "mcp_tool_call", "server": "beluga", "tool": "screenshot", "arguments": {}, "status": "completed", "result": {"content": [{"type": "text", "text": "Screenshot."}]}}})
    out({"type": "item.completed", "item": {"id": "2", "type": "agent_message", "text": said}})
    out({"type": "turn.completed"})
'''
flag = lambda name, kind: os.path.join(STATE, name + "." + kind)
for name in ("claude", "codex"):
    path = os.path.join(STATE, name)
    with open(path + ".py", "w") as f:
        f.write(PROGRAM.replace("\\\\\\\\", "\\\\").replace("\\\\.", "\\."))
    with open(path, "w") as f:
        f.write('#!/bin/sh\nexec "%s" "$0.py" "$@"\n' % sys.executable)
    os.chmod(path, 0o755)
    os.environ["BELUGA_%s_BIN" % name.upper()] = path
state = lambda name: next(b["state"] for b in C.status(fresh=True)["all"] if b["name"] == name)
server = {"command": "true", "args": [], "env": {}}


def mode(name, how):
    with open(flag(name, "mode"), "w") as f:
        f.write(how)


for name in ("claude", "codex"):
    title = B.BRAINS[name].title
    check("%s was never set up" % title, state(name) == "new")
    check("  it's here, but not signed in", (C.check(name)["installed"], C.check(name)["signed_in"]) == (True, False), C.check(name))
    C.sign_in(name)
    check("  while you sign in, Beluga waits", C.check(name)["signing"])
    check("  and notices when you're done", until(lambda: C.check(name)["signed_in"]) and not C.check(name)["signing"])
    check("  signing in alone isn't connected yet", state(name) == "new")
    r = C.test(name, "Pineapple!", server)
    check("  the test says your word back, after a look at the screen", r["ok"] and r["said"] == "Connected, Pineapple." and r["word"] == "Pineapple", r)
    check("  it's connected only once you say so", state(name) == "new")
    now = C.done(name)
    check("  then it has a green dot, and Beluga runs on it", state(name) == "on" and now["use"] == name, now)

# ---- the test notices what is wrong
mode("claude", "odd")
r = C.test("claude", "apple", server)
check("another word than yours is a failed test", not r["ok"] and "something else" in r["error"], r)
mode("claude", "dark")
check("so is an answer without seeing the screen", "Screen Recording is off" in C.test("claude", "apple", server)["error"])
mode("claude", "blind")
check("or without using Beluga's tools at all", "couldn't look" in C.test("claude", "apple", server)["error"])
check("but a failed test doesn't cut a working connection", state("claude") == "on")
mode("claude", "good")

# ---- losing it, and coming back
os.remove(flag("codex", "in"))
check("signed out somewhere else: it shows as disconnected", state("codex") == "off")
run = S.Run("hello", None)
run.start()
until(lambda: run.finished)
check("a task says what to do", "isn't signed in" in run.events[-1]["text"], run.events[-1])
kept = json.load(open(C.FILE))["codex"]
check("and the loss is remembered", kept["ok"] is False and "isn't signed in" in kept["why"], kept)
check("signed in again, it still has to be tested", (open(flag("codex", "in"), "w").close() or state("codex")) == "off")
check("after the test it's back", C.test("codex", "again", server)["ok"] and state("codex") == "on")
run = S.Run("hello", None)
run.start()
until(lambda: run.finished)
check("a usual failure doesn't disconnect anything", (C.note("codex", False, "You've hit your usage limit."), state("codex"))[1] == "on")
gone = os.environ["BELUGA_CODEX_BIN"]
os.remove(gone)
here, B.Codex.find = B.Codex.__dict__["find"], staticmethod(lambda: None)
check("uninstalled: disconnected, with the reason", C.state("codex") == ("off", "I can't find Codex on this Mac any more."), C.state("codex"))
B.Codex.find = here

# ---- someone who used Beluga before there was a setup
os.remove(C.FILE)
C.adopt(False)
check("a new user starts with neither connected", state("claude") == "new" and not os.path.exists(C.FILE))
B.choose("claude")
C.adopt(True)
check("someone who already used it stays connected", state("claude") == "on")
asked = flag("codex", "asked")
os.path.exists(asked) and os.remove(asked)
real, B.Codex.ask = B.Codex.ask, lambda self, system, content, size="main", seconds=180: open(asked, "w").write(str(content)) and "Ready."
B.Codex.find = staticmethod(lambda: os.environ["BELUGA_CLAUDE_BIN"])
C.STATUS["codex"], keep_status = ["login", "status"], C.STATUS["codex"]
signed, C.signed_in = C.signed_in, lambda name, fresh=False: True
C.by_itself()
check("installed and signed in: it connects by itself, without you", C.state("codex", ask=False)[0] == "on")
check("with a few words only, nothing from your screen", "image" not in open(asked).read() and "screenshot" not in open(asked).read())
check("and doesn't change which one is in use", B.current().name == "claude")
C.signed_in, B.Codex.ask, B.Codex.find = signed, real, here
text = open(C.FILE).read()
check("no password, key or email is ever written down", set(json.loads(text)["claude"]) <= {"ok", "why", "at"}, text)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

"""The same task on either backend leaves the same thing behind. Uses stand-ins for Claude Code and Codex that print what the
real ones print, and a throwaway Beluga folder.   <Beluga's python> tests/brain.py

  <Beluga's python> tests/brain.py real     also asks the real Claude Code and the real Codex one question each, with a picture
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = dict(os.environ)
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
os.environ["BELUGA_LEARN"] = "0"      # tests/learn.py covers that
os.environ["CODEX_HOME"] = os.path.join(STATE, "codex-home")
os.environ.pop("BELUGA_BRAIN", None)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as B  # noqa: E402
import beluga_server as S  # noqa: E402
import beluga_talks as T  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def until(test, seconds=30):
    end = time.time() + seconds
    while time.time() < end and not test():
        time.sleep(0.05)
    return test()


def stand_in(name, start=""):
    """A program that notes how it was called, then prints NAME.jsonl. WAIT starts a helper in a group of its own and hangs."""
    path = os.path.join(STATE, name)
    with open(path, "w") as f:
        f.write('#!/bin/sh\nexec "%s" "$0.py" "$@"\n' % sys.executable)
    with open(path + ".py", "w") as f:
        f.write('''import json, os, subprocess, sys, time
me = os.path.abspath(__file__)[:-3]
args = sys.argv[1:]
%s
told = [a.split("=", 1)[1].strip('"') for a in args if a.startswith("model_instructions_file=")]
json.dump({"args": args, "fed": sys.stdin.read(), "system": open(told[0]).read() if told else "", "env": sorted(os.environ)}, open(me + ".asked", "w"))
for line in open(me + ".jsonl"):
    if line.startswith("WAIT"):
        helper = subprocess.Popen(["sleep", "60"], start_new_session=True)
        open(me + ".helper", "w").write(str(helper.pid))
        time.sleep(60)
    print(line, end="", flush=True)
''' % start)
    os.chmod(path, 0o755)
    return path


os.environ["BELUGA_CLAUDE_BIN"] = stand_in("claude")
os.environ["BELUGA_CODEX_BIN"] = stand_in("codex", '''if args[:2] == ["features", "list"]:
    print("shell_tool  stable  true\\nplugins  stable  true\\napps  stable  true"); sys.exit()
if args[-1] == "--help":
    print("--ephemeral --ignore-user-config --no-subagents"); sys.exit()''')
asked = lambda name: json.load(open(os.path.join(STATE, name + ".asked")))
SHOT = base64.b64encode(b"\xff\xd8\xff not really a picture").decode()


def run(name, script, text="Write it worked in Notes", talk=None):
    with open(os.path.join(STATE, name + ".jsonl"), "w") as f:
        f.write("\n".join(m if isinstance(m, str) else json.dumps(m) for m in script) + "\n")
    r = S.Run(text, talk)
    S.Run.current = r
    r.start()
    return r


# what the real Claude Code prints
use = lambda n, tool, **a: {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u%d" % n, "name": "mcp__beluga__" + tool, "input": a}]}}
got = lambda n, told, shot=False, wrong=False: {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u%d" % n, "is_error": wrong, "content":
    [{"type": "text", "text": told}] + [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": SHOT}}] * shot}]}}
CLAUDE = [{"type": "system", "subtype": "init", "tools": []}, use(1, "open_app", name="Notes"), got(1, "Opened Notes.", True),
          use(2, "click", x=1, y=2), got(2, "That button is covered.", wrong=True), use(3, "type_text", text="it worked"), got(3, "Typed 9 characters into Notes."),
          {"type": "assistant", "message": {"content": [{"type": "text", "text": "I wrote it in a new note."}]}},
          {"type": "result", "subtype": "success", "result": "I wrote it in a new note."}]


# what the real Codex prints for the same task (codex-cli 0.179)
def call(n, tool, args, told, shot=False, wrong=False):
    item = {"id": "item_%d" % n, "type": "mcp_tool_call", "server": "beluga", "tool": tool, "arguments": args, "result": None, "error": None, "status": "in_progress"}
    content = [{"type": "text", "text": told}] + [{"type": "image", "data": SHOT, "mimeType": "image/jpeg"}] * shot
    return [{"type": "item.started", "item": item},
            {"type": "item.completed", "item": dict(item, result={"content": content, "structured_content": None}, status="failed" if wrong else "completed")}]


def said(n, text):
    return {"type": "item.completed", "item": {"id": "item_%d" % n, "type": "agent_message", "text": text, "phase": "final_answer"}}


CODEX = ([{"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"}, {"type": "item.started", "item": {"id": "item_0", "type": "tool_call", "tool": "exec"}}]
         + call(1, "open_app", {"name": "Notes"}, "Opened Notes.", True) + call(2, "click", {"x": 1, "y": 2}, "That button is covered.", wrong=True)
         + call(3, "type_text", {"text": "it worked"}, "Typed 9 characters into Notes.")
         + [said(4, "I wrote it in a new note."), {"type": "turn.completed", "usage": {"input_tokens": 1}}])

# ---- choosing -------------------------------------------------------------------------------------
check("without a choice, the first one installed is used", B.current().name == "claude" and B.chosen() is None)
B.choose("codex")
check("the choice is kept", B.current().name == "codex" and json.load(open(B.CHOICE)) == {"use": "codex"})
os.environ["BELUGA_BRAIN"] = "claude"
check("one run can use the other", B.current().name == "claude")
del os.environ["BELUGA_BRAIN"]


def refuses(fn, *a):
    try:
        fn(*a)
    except Exception as e:
        return str(e)


check("an unknown one is refused", refuses(B.choose, "gemini") and B.current().name == "codex")
here, B.Codex.find = B.Codex.__dict__["find"], staticmethod(lambda: None)
check("one that isn't installed can't be chosen", "can't find Codex" in (refuses(B.choose, "codex") or ""))
lost = S.Run("hello", None)
lost.start()
check("and after you chose, Beluga never goes to the other one by itself", "can't find Codex" in lost.events[-1]["text"] and not os.path.exists(os.path.join(STATE, "claude.asked")), lost.events)
B.Codex.find = here

# ---- the same task on both ------------------------------------------------------------------------
kept = {}
for name, script in (("claude", CLAUDE), ("codex", CODEX)):
    B.choose(name)
    os.environ["CLAUDE_CODE_PARENT"] = os.environ["CODEX_SANDBOX"] = os.environ["OPENAI_API_KEY"] = "from a parent app"
    r = run(name, script)
    until(lambda: r.finished)
    until(lambda: not [f for f in os.listdir(os.path.join(STATE, "runs")) if f.startswith("run-")])
    kept[name] = (r, T.get(r.session)["turns"][0])
(a, x), (b, y) = kept["claude"], kept["codex"]
plain = lambda r: [{k: v for k, v in e.items() if k not in ("t", "seconds", "cost", "turns", "session", "servers", "brain", "model")} for e in r.events]
check("the panel gets the same events from both", plain(a) == plain(b), (plain(a), plain(b)))
check("memory keeps the same record from both", all(x[k] == y[k] for k in ("request", "answer", "outcome", "steps", "log")) and len(y["log"]) == 3, (x, y))
check("History says who it was sent to", (x["sent"]["to"], y["sent"]["to"]) == ("Claude Code", "Codex") and x["sent"]["screenshots"] == y["sent"]["screenshots"])
check("a screenshot reaches Beluga's memory the same way", b.steps == 3 and a.steps == 3)
how = asked("codex")
check("Codex keeps nothing and loads none of your other tools", all(o in how["args"] for o in ("--ephemeral", "--ignore-user-config", "--ignore-rules")), how["args"])
check("its own shell, plugins and helpers are off", all(f in how["args"] for f in ("shell_tool", "plugins", "apps", "--no-subagents")) and "read-only" in how["args"])
check("a switch this Codex doesn't know is left out", "computer_use" not in how["args"])
check("it has Beluga's tools, and only those", [p for p in how["args"] if p.startswith("mcp_servers.")] and all(p.startswith("mcp_servers.beluga.") for p in how["args"] if p.startswith("mcp_servers.")))
check("both get Beluga's own instructions", "You are Beluga" in how["system"] and "You are Beluga" in asked("claude")["args"][-1])
check("your words are not in the list of running programs", how["fed"] == "Write it worked in Notes" and "it worked" not in " ".join(how["args"]))
check("the instructions, which hold memory, are gone afterwards", not os.path.exists([p.split('"')[1] for p in how["args"] if p.startswith("model_instructions")][0]))
check("nothing leaks in from a parent app", not [k for n in ("claude", "codex") for k in asked(n)["env"] if k in ("CLAUDE_CODE_PARENT", "CODEX_SANDBOX", "OPENAI_API_KEY")])

# ---- going on with it on the other one --------------------------------------------------------------
more = run("codex", [said(1, "I made it bold."), {"type": "turn.completed"}], "Now make it bold", a.session)
until(lambda: more.finished)
check("a conversation begun on Claude goes on with Codex", "I wrote it in a new note." in asked("codex")["fed"] and asked("codex")["fed"].endswith("Now make it bold"))

# ---- when it goes wrong -------------------------------------------------------------------------------
bad = run("codex", [{"type": "error", "message": "x"}, {"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}])
until(lambda: bad.finished)
check("a usage limit is said plainly", bad.events[-1]["ok"] is False and bad.events[-1]["text"] == "You've hit your usage limit.", bad.events[-1])
out = run("codex", [{"type": "error", "message": "401 Unauthorized"}])
until(lambda: out.finished)
check("not being signed in says what to do", "signed in" in out.events[-1]["text"] and "Runs on" in out.events[-1]["text"], out.events[-1])
hang = run("codex", call(1, "open_app", {"name": "Notes"}, "Opened Notes.") + ["WAIT"])
helper = os.path.join(STATE, "codex.helper")
until(lambda: os.path.exists(helper) and open(helper).read())
hang.stop()
pid = open(helper).read()
check("Stop also ends what Codex started", until(lambda: "sleep" not in subprocess.run(["ps", "-o", "command=", "-p", pid], stdout=subprocess.PIPE).stdout.decode(), 5))
check("and the steps so far are kept", T.get(hang.session)["turns"][0]["outcome"] == "stopped" and T.get(hang.session)["turns"][0]["log"][0]["did"] == "Opened Notes.")

# ---- one question, with a picture ---------------------------------------------------------------------
with open(os.path.join(STATE, "codex.jsonl"), "w") as f:
    f.write(json.dumps(said(1, "42")) + "\n" + json.dumps({"type": "turn.completed"}) + "\n")
answer = B.ask("Be short.", [{"type": "text", "text": "What is on"}, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": SHOT}}, {"type": "text", "text": "this?"}], "quick")
how = asked("codex")
picture = how["args"][how["args"].index("-i") + 1]
check("a question with a picture works too", answer == "42" and how["fed"] == "What is on\n[picture 1]\nthis?" and not os.path.exists(picture), (answer, how["fed"]))
check("and it has no tools at all", not [p for p in how["args"] if p.startswith("mcp_servers.")])

if "real" in sys.argv:
    import AppKit
    for k in ("BELUGA_CLAUDE_BIN", "BELUGA_CODEX_BIN", "CODEX_HOME", "CLAUDE_CODE_PARENT", "CODEX_SANDBOX", "OPENAI_API_KEY"):
        os.environ.pop(k, None)
        if k in REAL:
            os.environ[k] = REAL[k]
    image = AppKit.NSImage.alloc().initWithSize_((600, 200))
    image.lockFocus()
    AppKit.NSColor.whiteColor().set()
    AppKit.NSRectFill(((0, 0), (600, 200)))
    AppKit.NSString.stringWithString_("PURPLE OTTER 42").drawAtPoint_withAttributes_((40, 70), {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_(50)})
    rep = AppKit.NSBitmapImageRep.alloc().initWithFocusedViewRect_(((0, 0), (600, 200)))
    image.unlockFocus()
    shot = base64.b64encode(bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypeJPEG, {}))).decode()
    for name in B.BRAINS:
        B.choose(name)
        for size in ("main", "quick"):
            began = time.time()
            said_ = B.ask("Reply with only the words in the picture.", [{"type": "text", "text": "Which words?"},
                          {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": shot}}], size)
            check("%s reads a picture (%s, %s, %.0f s)" % (name, size, B.current().model(size), time.time() - began), "OTTER 42" in said_.upper(), said_)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

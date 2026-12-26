"""Workflows: start again, edit, go back, keep a finished task. Uses a throwaway Beluga folder, never the real one.

  <Beluga's python> tests/workflows.py          rules only, no model
  <Beluga's python> tests/workflows.py real     also asks the chosen backend to write one down and change it
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402
import beluga_memory as M  # noqa: E402
import beluga_talks as T  # noqa: E402
import beluga_teach as teach  # noqa: E402
import beluga_workflows as W  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def refuses(fn, *a):
    try:
        fn(*a)
    except Exception:
        return True
    return False


def run_log(number, request, blocks):
    did = W.safe_steps([{"type": "assistant", "message": {"content": [b]}} for b in blocks])
    T.keep("talk-%d" % number, "20261219-010101-%d" % number, request, "Done.", "done", [], did, 5)


tool = lambda kind, **a: {"type": "tool_use", "name": "mcp__beluga__" + kind, "input": a}
say = lambda t: {"type": "text", "text": t}

names = [w["name"] for w in W.listing()]
check("the ones that come with Beluga are there from the start", "Make a Spotify playlist" in names and "Order groceries" in names, names)
M.save_procedure("修音-in-logic-pro", "# Procedure: 修音 in Logic Pro\nSteps:\n1. Open Flex Pitch.\n2. Fix notes more than 25 cents off.\n\nRecorded demo: /tmp/x")
taught = next(w for w in W.listing() if w["kind"] == "taught")
check("a taught task is listed by its name, above the built-in ones", W.listing()[0]["name"] == "修音 in Logic Pro", W.listing()[0])
check("the recording's place is not shown among the steps", "Recorded demo" not in taught["steps"] and "Flex Pitch" in taught["steps"])
check("starting a taught task uses its steps", "Flex Pitch" in M.context_block(taught["start"], W.procedure(taught["id"])))

edited = W.keep(taught["id"], taught["steps"].replace("25 cents", "40 cents"))
check("an edit is a new version", edited["version"] == 2 and edited["back"], edited)
check("Beluga follows the edited steps when asked in words too", "40 cents" in (M.procedure_for("general", "帮我修音") or ""))
check("the recording stays attached", "Recorded demo: /tmp/x" in open(os.path.join(M.TAUGHT, taught["id"] + ".md")).read())
check("saving without a change makes no new version", W.keep(taught["id"], edited["steps"])["version"] == 2)
check("going back brings the old steps", "25 cents" in W.back(taught["id"])["steps"])
check("and then there is nothing further back", not W.get(taught["id"])["back"] and refuses(W.back, taught["id"]))

ready = next(w for w in W.listing() if w["id"] == "ready-playlist")
original = open(os.path.join(M.SKILLS, "playlist.md")).read()
check("its steps read as whole lines, with nothing lost", "Never edit, rename or delete another playlist" in ready["steps"]
      and ready["steps"].split() == original.partition("\n")[2].split(), ready["steps"][:300])
mine = W.keep("ready-playlist", ready["steps"] + "\n- Always pick exactly 15 songs.")
check("editing one that comes with Beluga makes your own copy", mine["edited"] and open(os.path.join(M.SKILLS, "playlist.md")).read() == original)
check("and Beluga follows your copy", "exactly 15 songs" in M.context_block("make a spotify playlist of jazz"))
check("it isn't listed among the tasks you taught", "ready" not in M.procedures())
check("going back returns Beluga's original", "exactly 15 songs" not in W.back("ready-playlist")["steps"] and "exactly 15 songs" not in M.context_block("make a spotify playlist of jazz"))

check("one click on the Gmail cleanup can't delete anything: it asks first", "ask me once before you delete" in W.get("ready-email")["start"])
W.started("ready-grocery")
check("the last one used comes first", W.listing()[0]["id"] == "ready-grocery", W.listing()[0])
check("an empty edit is refused", refuses(W.keep, taught["id"], "  "))
check("only known workflows can be opened", all(refuses(W.get, x) for x in ("../memory", "ready-general", "", "/etc/hosts")))

secret = "Dear Dana, my door code is 4471"
run_log(7, "Open the film in QuickTime and find the man in sunglasses",
        [tool("open_app", name="QuickTime Player"), say("I'm scrubbing through the film now."), tool("click", x=1, y=2), tool("type_text", text=secret),
         tool("type_text", text="https://example.com/private?id=9"), tool("press_key", keys="space"), say("He is at 0:45.")])
request, did = W.record("7")
kept = "\n".join(did)
check("what I typed is not handed on", "Dana" not in kept and "4471" not in kept and "id=9" not in kept and "typed some text" in kept, kept)
check("the final answer about this time is left out", "0:45" not in kept)
check("a task that isn't there is refused", refuses(W.record, "999") and refuses(W.record, "../../memory"))
run_log(8, "what time is it", [say("It's 1 AM.")])
check("a question with no steps can't be saved", refuses(W.record, "8"))

seen = []


def fake(system, content, size="main", seconds=180):
    seen.append(content)
    if system is W.SAVE:
        return ("NAME: Find a moment in a video\nSTART: Find a moment in one of my videos.\nASK: Which video, and what should I find?\n"
                "PROCEDURE\n# Procedure: Find a moment in a video\nSteps:\n1. Open the video in QuickTime Player.\n2. Scrub to the moment.")
    return "# Procedure: Find a moment in a video\nSteps:\n1. Open the video in QuickTime Player.\n2. Step through it a second at a time."


real, brain.ask = brain.ask, fake
saved = W.save_run("7")
check("a finished task is saved with a name, a start and a question", (saved["kind"], saved["name"], saved["ask"]) ==
      ("saved", "Find a moment in a video", "Which video, and what should I find?"), saved)
check("without pictures, nothing is kept beside it", saved["pictures"] == 0 and "workflow_picture" not in W.procedure(saved["id"]))
before, brain.ask = brain.ask, lambda *a, **k: fake(*a, **k).replace("Find a moment in a video", "Find a face in a film")
pictured = W.save_run("7", [("step %d" % i, b"JPEG%d" % i) for i in range(20)])
brain.ask = before
check("a saved workflow keeps at most 8 reference pictures", pictured["pictures"] == 8 and W.picture(pictured["id"], 1) == ("step 0", b"JPEG0")
      and W.picture(pictured["id"], 8) == ("step 19", b"JPEG19"), pictured)
check("Beluga is told what each one shows, started by name or in words", "1. after: step 0" in W.procedure(pictured["id"])
      and "workflow_picture" in (M.procedure_for("general", "find a face in a film") or ""))
check("only its own pictures can be opened", refuses(W.picture, pictured["id"], 9) and refuses(W.picture, "../../x", 1))
check("my typed text never reached the writer", secret not in seen[0])
changed = W.change(saved["id"], "step through one second at a time", saved["steps"])
check("telling Beluga what to change makes a new version", changed["version"] == 2 and "a second at a time" in changed["steps"], changed)
check("and keeps its name and question", (changed["name"], changed["ask"]) == (saved["name"], saved["ask"]))
brain.ask = lambda *a, **k: "Sorry, what do you mean?"
check("an answer that isn't a workflow changes nothing", refuses(W.change, saved["id"], "x", "") and W.get(saved["id"])["version"] == 2)
brain.ask = real

steps = W.procedure(saved["id"])
check("a started workflow wins over the usual procedure", "QuickTime" in M.context_block("order milk on instacart", steps))
check("a follow-up about something else gets its own procedure", "Scrub" not in M.context_block("order milk on instacart", steps, True)
      and "nstacart" in M.context_block("order milk on instacart", steps, True))
check("a follow-up on the same thing keeps the workflow", "QuickTime" in M.context_block("a bit later please", steps, True))

# ---- the home screen follows what you do, however you ask
check("a request in your own words counts as its workflow", W.followed("帮我删除 Gmail 里的 promotional emails") == "ready-email" and W.followed("write it worked in notepad") == "ready-notes")
check("so does a follow-up to one", W.followed("剩两百个吧", ["Delete promotional emails in Gmail"]) == "ready-email")
check("a taught one counts as that one", W.followed("find a moment in a video") == saved["id"], W.followed("find a moment in a video"))
check("and other requests count as none", W.followed("what time is it") == "")
W.started("ready-email")
check("the last one used comes first", W.listing()[0]["id"] == "ready-email")
import time as _time  # noqa: E402
for n, (ask_, how, steps_) in enumerate((("Open Notes and write hello", "done", 3), ("open notes and write hello.", "done", 3), ("Stopped one", "stopped", 4), ("what time is it", "done", 0), ("Play 2048", "done", 6), ("Read the snowy day book", "done", 1))):
    T.keep("h%d" % n, "h-%d" % n, ask_, "ok", how, [], steps=steps_, at=_time.time() + n)
check("the home screen gets what you did last, each thing once, with the workflow it followed", W.recent()[:4] ==
      [{"flow": "", "ask": "Read the snowy day book"}, {"flow": "", "ask": "Play 2048"}, {"flow": "", "ask": "Stopped one"}, {"flow": "ready-notes", "ask": "open notes and write hello"}], W.recent()[:4])
gmail = open(os.path.join(M.SKILLS, "email.md")).read()
check("Gmail: the Promotions tab, 50 at a time, then gone for good, after asking once", all(w in gmail for w in ("Promotions tab", "batches of 50", "Delete forever", "Ask once", "Never click \"Empty Trash now\"")))

if "real" in sys.argv:
    run_log(9, "Open the film 'Beach day.mov' in QuickTime Player, scrub to find the man in sunglasses, then find a better shot and stop there",
            [tool("open_app", name="Finder"), tool("press_key", keys="cmd+shift+g"), tool("type_text", text="~/Movies/Beluga"), tool("press_key", keys="return"),
             tool("open_app", name="QuickTime Player"), say("The film is open; I'm scrubbing through it."), tool("click", x=5, y=5), tool("screenshot"),
             tool("click", x=9, y=5), say("I found him, small, and I'm looking for a larger shot."), tool("click", x=12, y=5), tool("screenshot"), say("Done.")])
    w = W.save_run("9")
    print(json.dumps(w, ensure_ascii=False, indent=1))
    check("it writes a usable workflow", w["ask"] and "QuickTime" in w["steps"] and "Steps" in w["steps"])
    check("without this time's film", "Beach day" not in w["steps"] + w["start"], w["steps"])
    c = W.change(w["id"], "Always tell me the time of each shot you find.", w["steps"])
    check("it works a change in", "time" in c["steps"].lower() and c["version"] == 2, c["steps"])
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

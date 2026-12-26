"""Learning from corrections and problems: kept for good, found again, and added to the skill when it helps everyone. Uses a throwaway Beluga
folder.

  <Beluga's python> tests/learn.py          rules only, with a stand-in for the model
  <Beluga's python> tests/learn.py real     the chosen backend decides what is a lesson (BELUGA_BRAIN=claude|codex)
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402
import beluga_learn as L  # noqa: E402
import beluga_memory as M  # noqa: E402
import beluga_talks as T  # noqa: E402
import beluga_workflows as W  # noqa: E402

results, number = [], [0]


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def talk(name, *turns):
    """A conversation: (request, answer, how it ended, [(did, went wrong)])."""
    for request, answer, outcome, log in turns:
        number[0] += 1
        T.keep(name, "run-%d" % number[0], request, answer, outcome, [dict({"did": d}, **({"wrong": w} if w else {})) for d, w in log], steps=len(log), at=time.time() + number[0])
    return name


TITLE = ("Write in Notes the numbers from 1 to 1000", "Stopped before finishing.", "stopped", [("Opened Notes.", ""), ("Pressed cmd+n in Notes.", ""), ("Typed “1, 2, 3, 4, 5” in Notes", "")]), \
        ("When you are typing, you shouldn't type in the title, you should type in its body.", "I moved the numbers into the body and gave the note a title.", "done",
         [("Typed the title “Numbers” in Notes", ""), ("Pressed return in Notes.", ""), ("Typed “1, 2, 3, 4, 5” in Notes", "")])
calls, real = [], brain.ask


def stand_in(*lessons):
    calls.clear()

    def ask(system, content, size="main", seconds=180):
        calls.append(content)
        return json.dumps({"lessons": list(lessons)})
    brain.ask = ask


ONE = {"kind": "correction", "when": "writing in a new note", "wrong": "the content was typed in the title line", "instead": "type a short title, press Return, then write in the body",
       "general": True, "rule": "Finish the title line first, then write the content in the body."}
told = []
stand_in(ONE)
learned = L.look(talk("a", *TITLE), tell=told.append)
check("a correction is learned", len(learned) == 1 and len(L.every()) == 1, learned)
check("the model sees what was asked, done and said, and the skill", all(w in calls[0] for w in ("shouldn't type in the title", "Pressed cmd+n", "write in Apple Notes")))
mine = W.get("ready-notes")
check("it's added to the skill for notes, as a new version of your own copy", mine["edited"] and ONE["rule"] in mine["steps"] and L.HEADING in mine["steps"], mine["steps"][-200:])
check("the one that comes with Beluga is untouched", ONE["rule"] not in open(os.path.join(M.SKILLS, "notes.md")).read())
check("the next note gets it", ONE["rule"] in M.context_block("Write a note: buy paint"))
check("and you're told, with the skill's name", told and told[0]["text"] == ONE["rule"] and told[0]["skill"] == "Write a note", told)
check("a task with nothing to learn asks no model", (stand_in(ONE), L.look(talk("b", ("Open Calculator", "It's open.", "done", [("Opened Calculator.", "")]))), calls)[1:] == ([], []))

TASTE = dict(ONE, when="adding to the grocery cart", wrong="bought a large pack", instead="buy the small pack, as this person prefers", general=False, rule="")
stand_in(TASTE)
L.look(talk("c", ("Add milk to my Instacart cart", "Added a gallon.", "done", [("Clicked Add in Google Chrome.", "")]), ("No, I always want the small one", "Changed it.", "done", [("Clicked – in Google Chrome.", "")])))
check("a personal taste is remembered, but not put in the skill", len(L.every()) == 2 and not W.get("ready-grocery")["edited"])
check("and comes up the next time it fits", "small pack" in M.context_block("Order milk on Instacart") and "small pack" not in M.context_block("Let me hum a melody for Logic"))
MAIL = "sam" + "@" + "gmail.com"
stand_in(dict(ONE, when="writing an email", instead="send it to " + MAIL, rule="Send a copy to " + MAIL + "."))
L.look(talk("d", ("Write an email in Gmail", "Draft saved.", "done", [("Typed a draft.", "")]), ("You should always copy my assistant", "Added.", "done", [("Typed an address.", "")])))
check("a rule with a personal detail never enters a skill", not W.get("ready-email")["edited"] and any(MAIL in r["instead"] for r in L.every()))
issue = dict(ONE, kind="issue", when="typing long text in Notes", wrong="the text came out scrambled", instead="type it in parts of 300 characters", general=False, rule="")
stand_in(issue)
L.look(talk("e", ("Write a long note about the trip in Notes", "Written.", "done", [("Typing a long text", "The text came out scrambled in Notes"), ("Typed the first part in Notes", "")])))
check("a problem it solved is kept too", any(r["kind"] == "issue" for r in L.every()) and "parts of 300" in M.context_block("Write a long note about my week"))

# ---- for good, and back
db = L.connect()
db.execute("UPDATE lessons SET at=at-86400*400")
db.commit()
M.add_episode("write a note", "Done.", True, "run-x")                 # clears out old task summaries
check("more than a year later it's still there", "small pack" in M.context_block("Order milk on Instacart"))
check("\"what did I correct?\" finds it", "small pack" in M.recall("what did I tell you about milk on instacart"))
first = next(r for r in L.every() if r["rule"] == ONE["rule"])
check("Undo takes it out of memory and the skill", L.undo(first["id"]) and ONE["rule"] not in W.get("ready-notes")["steps"] and L.HEADING not in W.get("ready-notes")["steps"] and not any(r["id"] == first["id"] for r in L.every()))
M.forget("small pack")
check("\"forget that\" works on these too", not any("small pack" in r["instead"] for r in L.every()))

# ---- people go on talking: a correction many requests back still counts, and once
small = lambda n: ("And show me page %d" % n, "Here it is.", "done", [("Scrolled in Google Chrome.", "")])
far = dict(ONE, when="shopping again", instead="look at the past orders first", general=False, rule="")
stand_in(far)
talk("long", ("Fill my Instacart cart", "Stopped before finishing.", "stopped", [("Searched.", "")]), ("No, you should look at my past orders, not search", "Okay.", "done", [("Opened orders.", "")]), *map(small, range(7)))
got = L.look("long")
check("a correction seven requests back is still learned", len(got) == 1 and "past orders, not search" in calls[0], [got, calls[:1]])
check("the same requests aren't looked at twice", (calls.clear(), L.look("long"), calls)[1:] == ([], []), calls)
talk("long", small(9))
check("nor again when a plain request follows", (L.look("long"), calls) == ([], []), calls)


def away(*a, **k):
    raise RuntimeError("no connection")


brain.ask = away
talk("cut", ("Make a list in Notes", "Done.", "done", [("Typed it.", "")]), ("You should always use bullets", "Done.", "done", [("Typed it.", "")]))
try:
    L.look("cut")
except RuntimeError:
    pass
stand_in(dict(far, when="making lists", instead="use bullets"))
L.catch_up()
check("closed or offline before it could learn: it catches up later", any(r["instead"] == "use bullets" for r in L.every()))
check("and not twice", (calls.clear(), L.catch_up(), calls)[2] == [], len(calls))

# ---- a follow-up knows what it is about
check("\"not in the title\" in the middle of a note still follows the skill for notes", "write in Apple Notes" in M.context_block("you shouldn't type in the title", None, True, ["Write the numbers in Notes"]))
check("and words to write, with no hint at all, do too", "When they interrupt" in M.context_block("春眠不觉晓，处处闻啼鸟", None, True, ["只要到一百", "在备忘录里写数字"]))
brain.ask = real

if "real" in sys.argv:
    for r in L.every():
        L.undo(r["id"])
    got = L.look(talk("r1", *TITLE))
    print("   ", [(r["kind"], r["situation"], r["instead"], r["rule"], r["skill"]) for r in L.every()], flush=True)
    check("the skill already says \"title, then body\", so nothing is added twice", not got, got)
    bare = "Trigger: the user wants something written in Notes.\n\n1. Open Notes and press Command+N for a new note.\n2. Write their words exactly.\n3. Read the note back."
    W.keep("ready-notes", bare)
    got = L.look(talk("r2", *TITLE))
    print("   ", got, flush=True)
    check("with a skill that doesn't, it learns that and adds it", got and got[0]["skill"] == "ready-notes" and "title" in W.get("ready-notes")["steps"].split(L.HEADING)[-1].lower(), got)
    got = L.look(talk("r3", ("Write in Notes: the meeting is on Monday", "Stopped before finishing.", "stopped", [("Opened Notes.", ""), ("Typed “the meeting is on Monday” in Notes", "")]),
                      ("No, not Monday, write Tuesday instead", "Changed to Tuesday.", "done", [("Typed “Tuesday” in Notes", "")])))
    check("a change for this one time is not a lesson", not got, got)
    W.keep("ready-notes", bare)
    got = L.look(talk("r4", ("在备忘录里写数字，一直写到1000", "Stopped before finishing.", "stopped", [("Opened Notes.", ""), ("Typed “1, 2, 3” in Notes", "")]),
                      ("好了不写了，春眠不觉晓，处处闻啼鸟", "好的，我停下了。夜来风雨声，花落知多少。", "done", [("Looked at the screen", "")]),
                      ("我是让你把这句写在那条备忘录里", "写好了。", "done", [("Pressed cmd+down in Notes.", ""), ("Typed “春眠不觉晓，处处闻啼鸟” in Notes", "")])))
    print("   ", got, flush=True)
    check("it learns to write such words in the same note", got and any(w in got[0]["text"] for w in ("note", "备忘录", "笔记")), got)
if "real" in sys.argv:
    W.keep("ready-music", "Trigger: the user wants to hum a melody into Logic Pro.\n\n1. Make a beat they like in a new Logic project.\n2. Call start_hum_capture.\n3. Open the notes in Logic.")
    got = L.look(talk("r5", ("I'm going to hum a melody. Give me a beat at 100 BPM, then write it in Logic Pro", "Your beat is looping at 100 BPM.", "done", [("Opened Logic Pro.", ""), ("Added a Drummer track", "")]),
                      ("No, I don't want an actual beat when I say 100 BPM, turn on the metronome, the drum, remove it", "I removed the drums and the metronome is on.", "done",
                       [("Deleted the Drummer track", ""), ("Clicked the metronome button in Logic Pro", "")])))
    print("   ", got, flush=True)
    check("it learns what \"100 BPM\" means", any("metronome" in g["text"].lower() for g in got), got)

# ---- a better skill in a newer Beluga reaches you, with what was learned kept
import shutil as _sh  # noqa: E402
M.SKILLS, keep_ = os.path.join(os.environ["BELUGA_STATE"], "shipped"), M.SKILLS
_sh.copytree(keep_, M.SKILLS)
for f in (W._own_path("ready-grocery"), W._own_path("ready-game")):
    os.path.exists(f) and os.remove(f)
L.add_to_skill("ready-grocery", "Read the cart back twice.")
W.keep("ready-game", W.get("ready-game")["steps"] + "\n7. My own step.")
for name in ("grocery", "game"):
    p = os.path.join(M.SKILLS, name + ".md")
    text = open(p).read() + "\n9. A new step from the new Beluga.\n"
    open(p, "w").write(text)
L.rebase()
now = W.get("ready-grocery")["steps"]
check("a newer skill arrives, and the learned line stays", "A new step from the new Beluga" in now and "Read the cart back twice." in now, now[-200:])
check("a copy you edited yourself is left alone", "A new step" not in W.get("ready-game")["steps"] and "My own step" in W.get("ready-game")["steps"])
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

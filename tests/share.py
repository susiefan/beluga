"""Share a workflow: personal details come out, the person is told, and made-up examples go in. Uses a throwaway Beluga folder and a
made-up person.

  <Beluga's python> tests/share.py          rules only, no model
  <Beluga's python> tests/share.py real     also asks the chosen backend for a real clean copy (BELUGA_BRAIN=claude|codex)
"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402
import beluga_memory as M  # noqa: E402
import beluga_share as share  # noqa: E402
import beluga_workflows as W  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


def refuses(fn, *a):
    try:
        fn(*a)
    except Exception as e:
        return str(e) or "refused"


MAIL = "priya.raman" + "@" + "gmail.com"
STREET = "418 " + "Juniper Lane"
MINE = """# Procedure: Send the weekly invoice (version 3)

Trigger: when I ask to send Priya's invoice.
Goal: Priya Raman gets this week's invoice on Friday.

Steps:
1. Open Numbers and open "Raman Interiors invoices" in ~/Documents/Clients/Priya.
2. Duplicate the last sheet, change the date, and put in 12 hours at $85.
3. Export it as a PDF to the Desktop.
4. In Gmail, write to %s, subject "Invoice from Dana Whitfield, %s", and attach the PDF.

How to decide:
- If there are more than 20 hours, ask me first, because Priya pays those monthly.

Check: the PDF's total matches the sheet.
Careful: leave it as a draft. Never send it.""" % (MAIL, STREET)
PRIVATE = ("Priya", "Raman", MAIL, "Whitfield", "Dana", "Juniper", "418", "$85", "Interiors")
M.remember("general", "main client", "name", "Priya Raman")
M.save_procedure("weekly-invoice", MINE)
with open(os.path.join(ROOT, "workflows", "TEMPLATE.md")) as f:
    template = f.read()
CLEAN = template.replace("find-a-moment-in-a-video", "send-a-weekly-invoice")

# ---- the rules, with a stand-in for the model ---------------------------------------------------------
asked = []


def answers(*said):
    said = list(said)

    def ask(system, content, size="main", seconds=180):
        asked.append(content)
        return said.pop(0) if len(said) > 1 else said[0]
    return ask


real, brain.ask = brain.ask, answers("REMOVED\n- a client's name; now \"your client\"\n- the address %s\nFILE\n%s" % (MAIL, CLEAN))
copy = share.prepare(MINE)
check("it says plainly what will happen, before anything is made", all(w in share.NOTICE for w in (
    "remove your personal details", "make one up", "nothing is sent anywhere", "you read the copy first")))
check("the copy is in the shared format", share.problems(copy["text"]) == [] and copy["name"] == "send-a-weekly-invoice")
check("it lists what came out, without giving it away", copy["removed"] == ["a client's name; now \"your client\""], copy["removed"])
asked.clear()
brain.ask = answers("REMOVED\n- names\nFILE\n" + CLEAN.replace("the red bicycle", MAIL), "REMOVED\n- names\nFILE\n" + CLEAN)
check("a copy that still has a detail is made again", MAIL not in share.prepare(MINE)["text"] and len(asked) == 2 and "an email address" in asked[1])
brain.ask = answers("REMOVED\n- names\nFILE\n" + CLEAN.replace("the red bicycle", "Priya Raman"))
check("a copy that keeps a remembered name is never offered", "something Beluga remembers about you" in (refuses(share.prepare, MINE) or ""))
brain.ask = real
check("your own workflow stays as it was", "Priya Raman" in W.procedure("weekly-invoice") and W.get("weekly-invoice")["version"] == 1)
home, share.folder = share.folder, lambda: (os.path.join(STATE, "out"), False)
saved = share.save(copy["text"])
check("the copy is saved under its name", os.path.basename(saved["path"]) == "send-a-weekly-invoice.md")
check("an edit that puts a detail back is refused", "an email address" in (refuses(share.save, copy["text"].replace("the red bicycle", MAIL)) or ""))
share.folder = home

# ---- using what others shared -----------------------------------------------------------------------------
W.SHARED = os.path.join(STATE, "workflows")
os.makedirs(W.SHARED)
for name in ("README.md", "TEMPLATE.md", "find-a-moment-in-a-video.md"):
    with open(os.path.join(W.SHARED, name), "w") as f:
        f.write(template)
theirs = [w for w in W.listing() if w["kind"] == "shared"]
check("a shared workflow is in the list, the template isn't", [(w["id"], w["name"], w["ask"]) for w in theirs] ==
      [("shared-find-a-moment-in-a-video", "Find a moment in a video", "Which video, and what should I find?")], theirs)
check("Beluga is told it's someone else's", "shared by someone else" in W.procedure(theirs[0]["id"]) and "stop and ask" in W.procedure(theirs[0]["id"]))
check("it runs only when started by name", "Drag the playhead" not in (M.context_block("find a moment in a video") or ""))
edited = W.keep(theirs[0]["id"], theirs[0]["steps"] + "\n5. Say the time.")
check("editing it makes your own copy", edited["edited"] and edited["kind"] == "shared" and
      open(os.path.join(W.SHARED, "find-a-moment-in-a-video.md")).read() == template, edited)
check("which can go back to the original", not W.back(theirs[0]["id"])["edited"])

# ---- one language at a time ----------------------------------------------------------------------------------
M.save_procedure("修音-in-logic-pro", "# Procedure: 修音 in Logic Pro\n\nTrigger: 修音\n\nSteps:\n1. Open Flex Pitch in Logic Pro.\n2. 把偏的音拖到中间。")
brain.ask = answers('{"en": {"name": "Tune 修音", "ask": "", "start": "Tune it."}, "zh": {"name": "修音", "ask": "", "start": "帮我修音。"}}')
check("a mixed name is not used", refuses(W.label, "修音-in-logic-pro") and not W.get("修音-in-logic-pro")["labels"])
brain.ask = real

if "real" in sys.argv:
    W.label("修音-in-logic-pro")
    names = W.get("修音-in-logic-pro")["labels"]
    print("   ", names["en"], names["zh"], flush=True)
    check("its English name has no Chinese, its Chinese one does", not re.search("[\u3400-\u9fff]", "".join(names["en"].values())) and
          re.search("[\u3400-\u9fff]", names["zh"]["name"]))
    M.forget("main client")           # now only the model and the general rules stand between the name and the copy
    copy = share.prepare(MINE)
    print(copy["text"], "\nTAKEN OUT\n- " + "\n- ".join(copy["removed"]), flush=True)
    left = [w for w in PRIVATE if w.lower() in (copy["text"] + " ".join(copy["removed"])).lower()]
    check("every personal detail is gone", not left, left)
    check("how to do it is still there", all(w in copy["text"] for w in ("Numbers", "PDF", "Gmail", "draft")), copy["text"])
    check("with a made-up example", "## Example" in copy["text"] and re.search("example|sample|alex", copy["text"].split("## Example")[1], re.I))
    check("and it says what it took out", len(copy["removed"]) >= 2, copy["removed"])
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

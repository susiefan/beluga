"""What memory has to do, one block for each rule. Uses a throwaway memory, never the real one.

  <Beluga's python> tests/memory.py
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_memory as M  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail)


def restart(code):
    """Beluga closed and opened again: a new process with the same memory."""
    return subprocess.check_output([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import beluga_memory as M; %s"
                                    % (os.path.join(ROOT, "scripts"), code)]).decode()


milk = "order oat milk on instacart"
# Save unsweetened oat milk, close the app and order again
said = M.remember("grocery", "household", "oat milk preference", "unsweetened")
M.add_episode("order oat milk on instacart with a $1 tip", "Ordered 2 cartons, tip $1.", True, "run-1")
again = restart("print(M.context_block(%r))" % milk)
check("recalls the preference after a restart", "household oat milk preference unsweetened" in again, again)
check("shows its source and date", "you asked me to remember it" in again and "saved " in again, again)
check("a $1 tip is only history, not a saved fact", "$1" not in "".join(f["value"] for f in M.facts_for("grocery")))
# Say "sweetened today"
M.add_episode("order oat milk, sweetened today", "Added sweetened oat milk.", True, "run-2")
check("a change for today leaves the preference alone", [f["value"] for f in M.facts_for("grocery")] == ["unsweetened"])
check("current words win over memory", "the user's current words win" in M.context_block(milk))
# Say "same as Friday"
check("finds a matching past task", "Ordered 2 cartons" in M.context_block("same oat milk order as friday on instacart"))
check("at most three past tasks reach the model", M.context_block(milk).count("You asked:") <= 3)
check("says so when there is no record", "you have no record" in M.context_block("same email cleanup as last time in gmail"))
# Switch to another household or start a Logic session
check("no groceries in a music request", "milk" not in M.context_block("let me hum a melody for logic").lower())
mine, M.PROFILE = M.PROFILE, "another household"
check("no groceries for another household", "unsweetened" not in M.context_block(milk) and "cartons" not in M.context_block(milk))
M.PROFILE = mine
# Teach a different checkout sequence
facts = [tuple(f) for f in M.facts_for("grocery")]
body = "# Procedure: weekly checkout (version 1)\n\nTrigger: the weekly checkout.\n\nSteps\n1. %s\n"
one, two = M.save_procedure("weekly-checkout", body % "Open the cart"), M.save_procedure("weekly-checkout", body % "Pick a slot first")
check("teaching again makes version 2", (one, two) == (1, 2) and "Pick a slot first" in M.procedure_for("general", "do the weekly checkout"))
check("the new version can be reviewed", "(version 2)" in M.procedures("show", "weekly checkout") and "Open the cart" in M.procedures("show", "weekly checkout", 1))
back = M.procedures("roll_back", "weekly checkout")
check("and rolled back", "Now using version 1" in back and "Open the cart" in restart("print(M.procedure_for('general', 'do the weekly checkout'))"), back)
check("the newer version is kept", "Pick a slot first" in M.procedures("roll_back", "weekly checkout", 2))
M.procedures("roll_back", "weekly checkout")
check("a third lesson doesn't overwrite version 2", M.save_procedure("weekly-checkout", body % "Use pickup") == 3 and len(M._history("weekly-checkout")) == 3)
check("a store's name is enough to make it a grocery order", M.scope_of("buy these things at Walmart") == "grocery" and M.scope_of("make a note: call Costco, take notes") == "notes", [M.scope_of("buy these things at Walmart"), M.scope_of("make a note: call Costco, take notes")])
check("no preference changed", facts == [tuple(f) for f in M.facts_for("grocery")])
# Undo (retrieval step 6)
check("saving offers undo", "undo" in said)
M.remember("grocery", "household", "oat milk preference", "sweetened")
check("undo brings the earlier value back", "unsweetened again" in M.undo() and [f["value"] for f in M.facts_for("grocery")] == ["unsweetened"])
# Forget the preference, restart and export the skill
M.add_episode("what milk do we buy", "You prefer unsweetened oat milk.", True, "run-3")
M.remember("grocery", "household", "oat milk preference", "barista blend")
M.forget("oat milk")
M.add_episode("forget that we like unsweetened oat milk", "Forgot it.", True, "run-4")
after = restart("print(M.context_block(%r)); print(M.recall(%r))" % (milk, milk))
check("nothing recalls it after a restart", "unsweetened" not in after and "barista" not in after, after)
raw = open(M.DB, "rb").read().lower()
check("the value is gone from every table", not [1 for t in ("facts", "episodes", "forgotten") for r in M.connect().execute("SELECT * FROM " + t)
                                                  if "unsweetened" in str(tuple(r)).lower() or "barista" in str(tuple(r)).lower()])
# Deleting past tasks is separate, and asks first
count = M.forget_past("instacart oat milk")
check("deleting past tasks asks first", "Nothing is deleted yet" in count and "Deleted" not in count, count)
check("and then deletes only those", "Deleted" in M.forget_past("instacart oat milk", True) and M.connect().execute("SELECT count(*) FROM episodes").fetchone()[0] > 0)
# The tools Claude calls
ask = lambda i, n, a: json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}})
out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "beluga_tools.py")], input="\n".join([
    ask(1, "remember", {"scope": "general", "subject": "user", "property": "coffee", "value": "oat latte"}), ask(2, "undo_remember", {}),
    ask(3, "taught_tasks", {"action": "list"}), ask(4, "forget", {"what": "everything", "kind": "past tasks"})]) + "\n",
    stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=dict(os.environ), timeout=60).stdout
check("the tools work end to end", all(w in out for w in ("They can say undo", "Undone", "weekly checkout: version 3", "Nothing is deleted yet")), out)
# ---- forgetting goes by whole words
M.remember("general", "drinks", "favorite", "tea")
M.remember("general", "dinner", "favorite", "steak")
M.remember("general", "早餐", "喜欢", "豆浆")
M.forget("tea")
left = [r["value"] for r in M.facts_for("general")]
check("forgetting tea leaves the steak", "tea" not in left and "steak" in left, left)
check("a name is found as a word, in the plural, and in Chinese", M.mentions("two teas, please", "tea") and not M.mentions("my team instead", "tea") and M.mentions("我喜欢豆浆", "豆浆") and
      M.mentions("use Logic Pro", "logic pro") and not M.mentions("room 1234", "23"))
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

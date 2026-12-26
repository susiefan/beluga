"""Rock, paper, scissors: the rules and the score, with no screen.   <Beluga's python> tests/game.py"""
import os
import sys
import tempfile
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import beluga_game as G  # noqa: E402
import beluga_memory as M  # noqa: E402
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail)


g, picks, wins = G.Game(STATE), [], {"you": 0, "me": 0}
truth = {("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")}
right = True
for i in range(300):
    mine, n = g.pick(fresh=i == 0)
    again, _ = g.pick()
    right &= mine == again
    picks.append(mine)
    theirs = ("rock", "paper", "scissors")[i % 3]
    shown, told = g.score(theirs)
    wins["you"] += (theirs, mine) in truth
    wins["me"] += (mine, theirs) in truth
    right &= "them %d, Beluga %d" % (wins["you"], wins["me"]) in told and n == i + 1
check("300 rounds scored right, and looking twice never changes Beluga's hand", right)
check("all three hands come up fairly", min(picks.count(h) for h in G.HANDS) > 65, {h: picks.count(h) for h in G.HANDS})
before, n = g.pick()
told = g.score("unclear")[1]
check("a hand it can't see doesn't count", "doesn't count" in told and g.pick()[1] == n, told)
g.score("rock")
try:
    g.score("rock")
    check("a round can't be scored twice", False)
except RuntimeError:
    check("a round can't be scored twice", True)
check("a new game starts at zero", g.pick(fresh=True)[1] == 1 and g._load()["you"] == 0)
check("it knows the game in both languages", all(M.scope_of(t) == "game" for t in ("play rock paper scissors with me", "我们来玩石头剪刀布吧", "猜拳")))
check("and follows its steps", "game_round" in (M.procedure_for("game", "play rock paper scissors") or ""))
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

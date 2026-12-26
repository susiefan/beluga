"""Rock, paper, scissors. The computer picks Beluga's hand before it looks and keeps the score, so nobody can cheat, Beluga
included. Only the model's reading of the user's hand decides a round."""
import json
import os
import random
import time

HANDS = {"rock": "✊", "paper": "✋", "scissors": "✌️"}
BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


class Game:
    def __init__(self, state):
        self.path = os.path.join(state, "tmp", "game.json")

    def _load(self):
        try:
            with open(self.path) as f:
                g = json.load(f)
            return g if time.time() - g["at"] < 600 else {}      # a new game after 10 minutes
        except (OSError, ValueError, KeyError):
            return {}

    def _save(self, g):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(dict(g, at=time.time()), f)

    def pick(self, fresh=False):
        """Beluga's hand for the next round. Asking again before scoring gives the same hand."""
        g = {} if fresh else self._load()
        g = {"you": g.get("you", 0), "me": g.get("me", 0), "round": g.get("round", 0), "hand": g.get("hand")}
        if not g["hand"]:
            g["hand"], g["round"] = random.SystemRandom().choice(sorted(HANDS)), g["round"] + 1
        self._save(g)
        return g["hand"], g["round"]

    def score(self, hand):
        """(what to show on screen, what to tell the model)"""
        g, hand = self._load(), str(hand or "").strip().lower()
        mine = g.get("hand")
        if not mine:
            raise RuntimeError("Play a round first with game_round.")
        g["hand"] = None
        if hand not in HANDS:
            g["round"] -= 1
            self._save(g)
            return "I couldn't see your hand. Again!", "That round doesn't count. Score so far: them %d, Beluga %d." % (g["you"], g["me"])
        won = "tie" if hand == mine else "you" if BEATS[hand] == mine else "me"
        if won != "tie":
            g[won] += 1
        self._save(g)
        line = {"tie": "It's a tie!", "you": "You win this one!", "me": "Beluga wins this one!"}[won]
        return ("You %s   Beluga %s\n%s   %d – %d" % (HANDS[hand], HANDS[mine], line, g["you"], g["me"]),
                "Round %d: they showed %s, Beluga had %s. %s Score: them %d, Beluga %d." % (g["round"], hand, mine, line, g["you"], g["me"]))

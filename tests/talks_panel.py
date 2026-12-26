"""Continue this task, in the real panel: History, the conversation, and going on from it in a new place.
Uses Claude for two short tasks that open nothing.   <Beluga's python> tests/talks_panel.py [shots]
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import menu as M
import notes as N
import skydive as K
from flows_panel import shot

CLAUDE = os.path.expanduser("~/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", os.path.expanduser("~/Library/Application Support/Beluga/claude-cwd")))
RUNS = os.path.expanduser("~/Library/Application Support/Beluga/runs")
get = lambda path: json.loads(urllib.request.urlopen(K.BASE + path, timeout=30).read())


def saved():
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(CLAUDE) for f in fs)


def ask(text, fresh=False):
    last = K.latest()["run"]
    K.post("/api/ask", {"text": text, "fresh": fresh})
    return N.until(lambda: (lambda i: i["run"] != last and (i["ok"] is not None or i.get("stopped")) and i)(K.latest()), 120, 0.5) or {}


def main():
    press, button, words, until = M.press, M.button, M.words, N.until
    before = saved()
    first = ask("Look at my screen once, then just say: the code word is marigold seven.", True)
    N.check("a first task is done", "marigold" in first.get("answer", "").lower(), first)
    talk = get("/api/talks?limit=1")["items"][0]
    other = ask("Without using any tool, just say hello.", True)      # something else in between: a new conversation
    N.check("a new conversation doesn't know it", other.get("sent", {}).get("earlier") == 0, other)
    M.open_panel()
    press(until(lambda: M.button("past requests"), 5) or None)
    N.check("History has Continue this task beside each conversation", until(lambda: button("^Continue this task$"), 6), words()[:300])
    order = [M.name(e) for e in M.every(M.panel()) if M.attr(e, "AXRole") == "AXButton"]
    save = next((i for i, n in enumerate(order) if n == "Save as workflow"), None)
    N.check("before Save as workflow", save and order[save - 1] == "Continue this task", order[:14])
    shot("history")
    rows = [e for e in M.every(M.panel()) if M.attr(e, "AXRole") == "AXButton" and M.name(e) == "Continue this task"]
    press(rows[1])                                                      # the second one: the code word
    N.check("it brings up what was said and done", until(lambda: "marigold" in words() and "Tell me what to do next" in words(), 6), words()[:400])
    N.check("with a one-click way to go on", button("^Pick up where you left off$"))
    shot("continue")
    again = ask("What was the code word? Don't use any tool.")
    N.check("Beluga goes on from there", "marigold" in again.get("answer", "").lower() and again["sent"]["earlier"] == 1, again)
    full = get("/api/talk?id=" + urllib.parse.quote(talk["id"]))
    N.check("in the same conversation", [t["run"] for t in full["turns"]] == [first["run"], again["run"]], [t["request"] for t in full["turns"]])
    M.open_panel()
    until(lambda: "arigold" in words(), 5)
    shot("after")
    press(until(lambda: M.button("past requests"), 5) or None)
    until(lambda: button("^Continue this task$"), 6)
    press([e for e in M.every(M.panel()) if M.attr(e, "AXRole") == "AXButton" and M.name(e) == "Continue this task"][3])
    until(lambda: button("^Pick up where you left off$"), 5)
    press(button("^Back$"))
    until(lambda: not button("^Pick up where you left off$"), 5)
    press(button("^Back$"))
    time.sleep(1)
    still = ask("And what was the number after the code word? Don't use any tool.")
    N.check("looking at another conversation and going back changes nothing", get("/api/talk?id=" + urllib.parse.quote(talk["id"]))["turns"][-1]["run"] == still["run"]
            and ("seven" in still["answer"].lower() or "7" in still["answer"]), still)
    until(lambda: any(e.get("saw") for e in get("/api/talk?id=" + urllib.parse.quote(talk["id"]))["turns"][0]["log"]), 40, 1)
    log = get("/api/talk?id=" + urllib.parse.quote(talk["id"]))["turns"][0]["log"]
    N.check("its screenshot became words", any(len(e.get("saw", "")) > 20 for e in log), log)
    N.check("Claude Code kept nothing", saved() == before, [p for p in saved() if p not in before])
    N.check("and no raw log or picture is left", os.path.exists(os.path.join(os.path.dirname(RUNS), "test-mode")) or
            until(lambda: not any(os.path.exists(os.path.join(RUNS, "run-%s.jsonl" % r["run"])) for r in (first, other, again, still)), 20, 1))
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    return not all(N.results)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "20")))
    sys.exit(main())

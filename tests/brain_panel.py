"""In the real app: pick the backend in the Beluga menu and do the same task on each, turn the mic off while a task runs, stop a task
without touching the mic, one language at a time, and the Share screens. Puts your choice of backend back as it was.

  <Beluga's python> tests/brain_panel.py            everything (two short tasks in Calculator, one note)
  <Beluga's python> tests/brain_panel.py share ID   only Share, for one workflow; keeps the copy in ~/Beluga/Shared workflows
"""
import json
import os
import re
import sys
import time
import urllib.request

import menu as M
import notes as N
import skydive as K

CHOICE = os.path.expanduser("~/Library/Application Support/Beluga/brain.json")
LINKS = os.path.expanduser("~/Library/Application Support/Beluga/connections.json")
state = lambda name: next(b["state"] for b in K.post("/api/brain", {"fresh": True})["all"] if b["name"] == name)
CHINESE = "[\u3400-\u9fff]"
press, button, words, until = M.press, M.button, M.words, N.until
get = lambda path: json.loads(urllib.request.urlopen(K.BASE + path, timeout=20).read())


def running():
    item = K.latest()
    return item if item["ok"] is None and not item.get("stopped") else None


def ended(last, seconds=150):
    return until(lambda: (lambda i: i["id"] != last and (i["ok"] is not None or i.get("stopped")) and i)(K.latest()), seconds, 0.5) or {}


def labels():
    w = M.panel()
    return [M.name(e) for e in M.every(w) if M.attr(e, "AXRole") == "AXButton"] if w is not None else []


def choose(menu, item):
    """Open the menu behind Beluga's name, then one of its submenus, and choose an item there."""
    M.header(menu)
    found = until(lambda: next((e for e in M.every(M.APP, 8) if M.attr(e, "AXRole") == "AXMenuItem" and (M.name(e) == item or M.name(e).startswith(item + " ·"))), None), 3)
    press(found or None)
    until(lambda: not [e for e in M.every(M.APP, 3) if M.attr(e, "AXRole") == "AXMenu"], 2)


def sharing(flow):
    M.open_panel()
    press(button("^Workflows$"))
    item = next(w for w in K.post("/api/workflows/list", {})["items"] if w["id"] == flow)
    shown = ((item["labels"] or {}).get("en") or {}).get("name") or item["name"]
    press(until(lambda: button("^Edit " + re.escape(shown) + "$"), 6) or None)
    press(until(lambda: button("^Share$"), 5) or None)
    N.check("Share first says that personal details come out and examples are made up", until(lambda: "remove your personal details" in words() and "make one up" in words(), 5), words()[:300])
    press(button("^Make the copy$"))
    N.check("then shows the copy to read", until(lambda: button("^Save the copy$"), 200, 1), words()[:300])
    N.check("and what was taken out", "Taken out:" in words(), words()[:300])
    press(button("^Save the copy$"))
    N.check("and saves it only when told to", until(lambda: "Saved a copy you can share" in words(), 8), words()[:300])
    press(button("^Done$"))


def main():
    M.open_panel()
    names = until(lambda: [n for n in labels() if n] if button("^Workflows$") else None, 10) or []
    N.check("the English home screen has no Chinese in it", names and not [n for n in names if re.search(CHINESE, n)], names)
    press(button("^Workflows$"))
    until(lambda: button("^Edit Order groceries$"), 6)
    listed = labels()
    N.check("nor does the list of workflows", len(listed) > 8 and not [n for n in listed if re.search(CHINESE, n)], listed)
    press(button("^Back$"))

    found = K.tidy.snapshot()
    took = {}
    if os.path.exists(LINKS):                         # as on a Mac where Codex was never set up
        kept = json.load(open(LINKS))
        kept.pop("codex", None)
        json.dump(kept, open(LINKS, "w"))
    K.post("/api/brain", {"fresh": True})
    M.open_panel()
    choose("Runs on", "Codex")
    N.check("picking Codex for the first time connects it, with no questions", until(lambda: "Connected to Codex" in words(), 60, 0.5), words()[:300])
    N.check("and Beluga runs on it", get("/api/health")["brain"]["use"] == "codex" and state("codex") == "on")
    N.check("the panel itself has no switch", not button("^(Claude Code|Codex): "), labels())
    press(button("^Done$"))
    for title, name in (("Codex", "codex"), ("Claude Code", "claude")):
        if get("/api/health")["brain"]["use"] != name:
            choose("Runs on", title)
        N.check("the switch is on %s" % title, until(lambda: get("/api/health")["brain"]["use"] == name, 5), get("/api/health")["brain"])
        last = K.latest()["id"]
        K.post("/api/ask", {"text": "Open Calculator, work out 7 times 8 with its buttons, and tell me the result.", "fresh": True})
        item = ended(last)
        took[title] = (item.get("steps"), item.get("seconds"))
        print("  ", title, item.get("steps"), "steps", item.get("seconds"), "s:", item.get("answer", "")[:160], flush=True)
        N.check("%s works it out in Calculator" % title, item.get("ok") and "56" in item["answer"], str(item)[:300])
        N.check("History says it was sent to %s" % title, (item.get("sent") or {}).get("to") == title, item.get("sent"))

    # the mic is not the task
    press(button("^Done$"))
    until(lambda: button("^Workflows$"), 5)
    last = K.latest()["id"]
    press(button("^Start voice session$"))
    N.check("the mic is on", until(lambda: button("^Turn the mic off$"), 5), labels())
    K.post("/api/ask", {"text": "Open Calculator, clear it, work out 12 times 12 with its buttons, and tell me the result.", "fresh": True})
    until(lambda: running() and button("^Stop this task$"), 20, 0.1)
    press(button("^Turn the mic off$"))
    N.check("turning the mic off turns only the mic off", until(lambda: button("^Start voice session$"), 4) and running(), (labels(), K.latest()["ok"]))
    item = ended(last)
    N.check("the task goes on and finishes", item.get("ok") and "144" in item["answer"], str(item)[:300])

    press(until(lambda: button("^Done$"), 5) or None)
    last = K.latest()["id"]
    press(button("^Start voice session$"))
    until(lambda: button("^Turn the mic off$"), 5)
    K.post("/api/ask", {"text": "Open Calculator, clear it, work out 321 times 123 with its buttons, then 45 times 54, and tell me both results.", "fresh": True})
    until(lambda: running() and running().get("steps") and button("^Stop this task$"), 20, 0.1)      # one stopped before it did anything isn't kept
    until(lambda: re.search("Opening|Looking|Click", words()), 15, 0.1)
    press(button("^Stop this task$"))
    N.check("Stop ends the task", until(lambda: K.latest()["id"] != last and K.latest().get("stopped"), 6), str(K.latest())[:200])
    N.check("and leaves the mic on", button("^Turn the mic off$"), labels())
    press(button("^Turn the mic off$"))
    N.check("until you turn it off", until(lambda: button("^Start voice session$"), 4), labels())
    press(button("^Done$"))
    K.tidy.close_new(found)
    print("   steps and seconds:", took, flush=True)


if __name__ == "__main__":
    K.wait_until_free(int(os.environ.get("BELUGA_TEST_IDLE", "20")))
    before = open(CHOICE).read() if os.path.exists(CHOICE) else None
    links = open(LINKS).read() if os.path.exists(LINKS) else None
    try:
        sharing(sys.argv[2]) if sys.argv[1:2] == ["share"] else main()
    finally:
        if before is not None:
            with open(CHOICE, "w") as f:
                f.write(before)
        elif os.path.exists(CHOICE):
            os.remove(CHOICE)
        if links is not None:
            with open(LINKS, "w") as f:
                f.write(links)
    print("%d of %d passed" % (sum(N.results), len(N.results)))
    sys.exit(not all(N.results))

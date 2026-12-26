"""Episodic memory, in full: each conversation with just enough to go on with it later. It lives in Beluga's own
memory.sqlite, beside the facts and the short summaries, and nowhere else.

  talks   one row per conversation
  turns   one row per request in it: your words, the answer, how it ended, and a short log of what Beluga did

The log says what Beluga did, what it typed, what went wrong, and which words were new on the screen. Pictures are read into
words on this Mac after the task and then dropped. Loading a conversation again makes it working memory.
"""
import json
import os
import re
import subprocess
import sys
import time

import beluga_memory as memory

LOG_LIMIT = 6000        # characters kept of one task's log
PICTURES = 12           # pictures read per task: the last one, each change of app, and an even spread
SAW, SAW_LAST = 250, 900
CONTEXT = 24000         # characters of an earlier conversation the model gets when you go on with it
LOOKS = {"screenshot", "look_closer", "wait_for_page", "hover"}
HIDDEN = re.compile(r"^(Screenshot \d+x\d+\.|\[Image: )")


def connect():
    db = memory.connect()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS talks (id TEXT PRIMARY KEY, profile TEXT, title TEXT, started_at REAL, last_at REAL);
    CREATE TABLE IF NOT EXISTS turns (
      id INTEGER PRIMARY KEY, profile TEXT, talk TEXT, run TEXT UNIQUE, at REAL, request TEXT, answer TEXT, outcome TEXT,
      seconds REAL, steps INTEGER, sent TEXT, did TEXT, log TEXT);
    CREATE INDEX IF NOT EXISTS turns_of ON turns(talk, at);
    """)
    return db


# ---- from what happened to a short log --------------------------------------------------------

def blocks(msg, kind):
    content = (msg.get("message") or {}).get("content") if msg.get("type") == kind else None
    return content if isinstance(content, list) else []


def words_of(result):
    """(what the tool said, the app in front) of one tool result, without its picture."""
    content = result.get("content")
    texts = [content] if isinstance(content, str) else [c.get("text", "") for c in content or [] if c.get("type") == "text"]
    app = next((m.group(1) for t in texts for m in [re.search(r"Front app: (.+?)\.(?:\s|$)", t)] if m), "")
    return " ".join(t.strip() for t in texts if t.strip() and not HIDDEN.match(t.strip())), app


def cut(text, n):
    text = str(text).strip()
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def in_words(tool, args, told, label):
    """One step as a person would say it. What was typed is kept, because going on often depends on it."""
    if tool == "type_text":
        where = re.search(r" into (.+?)\.", told)
        return "Typed “%s”%s" % (cut(args.get("text", ""), 1500), " in %s" % where.group(1) if where else "")
    if tool in LOOKS and not told:
        return "Looked at the screen"
    if tool == "read_text":
        return "Read: " + cut(told, 600) if told else "Read the window"
    return cut(told or label, 300)


def condense(messages, label=lambda tool, args: tool.replace("_", " "), answer=""):
    """[{"did"|"said"|"wrong": words, "use": the tool call's id, "app": the app in front}] in the order it happened."""
    log, calls = [], {}
    for msg in messages:
        for b in blocks(msg, "assistant"):
            if b.get("type") == "text" and b.get("text", "").strip():
                log.append({"said": cut(b["text"], 500)})
            elif b.get("type") == "tool_use":
                name = b.get("name", "").replace("mcp__beluga__", "")
                log.append({"did": label(name, b.get("input") or {}), "use": b.get("id")})
                calls[b.get("id")] = (log[-1], name, b.get("input") or {})
        for b in blocks(msg, "user"):
            if b.get("type") != "tool_result" or b.get("tool_use_id") not in calls:
                continue
            entry, name, args = calls[b["tool_use_id"]]
            told, app = words_of(b)
            if b.get("is_error"):
                entry["wrong"] = cut(told, 300)
            else:
                entry["did"] = in_words(name, args, told, entry["did"])
            entry["app"] = app
    if log and log[-1].get("said") == cut(answer, 500):
        log.pop()                                           # the answer is kept on its own; a stopped task keeps its last words
    return log


def worth_reading(log, have):
    """Which pictures to read: the last one, the first one of each app, and an even spread of the rest."""
    uses = [e for e in log if e.get("use") in have]
    if len(uses) <= PICTURES:
        return [e["use"] for e in uses]
    keep, app = {len(uses) - 1}, None
    for i, e in enumerate(uses):
        if e.get("app") and e["app"] != app and len(keep) < PICTURES // 2:
            keep.add(i)
        app = e.get("app") or app
    for i in range(PICTURES):
        if len(keep) < PICTURES:
            keep.add(i * (len(uses) - 1) // (PICTURES - 1))
    return [uses[i]["use"] for i in sorted(keep)]


def read_pictures(pictures):
    """[JPEG bytes] -> [list of lines], read on this Mac by scripts/beluga_eyes.py."""
    if not pictures:
        return []
    feed = b"".join(b"%d\n" % len(p) + p for p in pictures)
    # nice: you may already be saying the next thing, and hearing you comes first
    run = subprocess.run(["/usr/bin/nice", "-n", "15", sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "beluga_eyes.py")],
                         input=feed, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30 + 10 * len(pictures))
    out = [json.loads(line) for line in run.stdout.decode("utf-8", "replace").splitlines()]
    if len(out) != len(pictures):
        raise RuntimeError("Reading the pictures failed: " + run.stderr.decode("utf-8", "replace")[-200:])
    return out


def add_seen(log, seen):
    """Put the words from the pictures beside their steps: only what is new since the picture before, and more of the last."""
    known, entries = set(), [e for e in log if e.get("use") in seen]
    for e in entries:
        lines = seen[e["use"]]
        last = e is entries[-1]
        fresh = lines if last else [l for l in lines if l.lower() not in known]
        known.update(l.lower() for l in lines)
        if fresh:
            e["saw"] = cut(" | ".join(fresh), SAW_LAST if last else SAW)
    return log


def fit(log, limit=LOG_LIMIT):
    """Keep it short: first let go of what was on screen early on, then of the steps in the middle."""
    log = [dict(e) for e in log]
    size = lambda: sum(len(str(v)) for e in log for k, v in e.items() if k in ("did", "said", "wrong", "saw"))
    for e in log[:-3]:
        if size() <= limit:
            break
        e.pop("saw", None)
    skipped = 0
    while size() > limit and len(log) > 8:
        log.pop(4)
        skipped += 1
    if skipped:
        log.insert(4, {"left_out": skipped})
    return [{k: v for k, v in e.items() if k in ("did", "said", "wrong", "saw", "left_out") and v} for e in log]


# ---- keeping it ---------------------------------------------------------------------------------

def keep(talk, run, request, answer, outcome, log, did=(), steps=0, seconds=0, sent=None, at=None, forgot=False):
    """Save one request and what came of it. The same run saved again replaces the earlier one."""
    at = at or time.time()
    if forgot:                                              # writing it down would undo the forgetting
        request, answer, log, did = "(You asked me to forget something.)", "Done.", [], []
    db = connect()
    title = cut(" ".join(request.split()), 120)
    db.execute("INSERT OR IGNORE INTO talks(id, profile, title, started_at, last_at) VALUES(?,?,?,?,?)", (talk, memory.PROFILE, title, at, at))
    db.execute("UPDATE talks SET last_at=max(last_at, ?) WHERE id=?", (at, talk))
    db.execute("INSERT OR REPLACE INTO turns(id, profile, talk, run, at, request, answer, outcome, seconds, steps, sent, did, log) "
               "VALUES((SELECT id FROM turns WHERE run=?),?,?,?,?,?,?,?,?,?,?,?,?)",
               (run, memory.PROFILE, talk, run, at, request, answer or "", outcome, seconds, steps, json.dumps(sent or {}),
                json.dumps(list(did)[:200], ensure_ascii=False), json.dumps(fit(log), ensure_ascii=False)))
    db.commit()


def add_words(run, log):
    """The pictures have been read: complete that task's log, unless it was forgotten or blanked meanwhile."""
    db = connect()
    row = db.execute("SELECT log FROM turns WHERE run=?", (run,)).fetchone()
    before = fit([{k: v for k, v in e.items() if k != "saw"} for e in log])
    if row and row["log"] == json.dumps(before, ensure_ascii=False):
        db.execute("UPDATE turns SET log=? WHERE run=?", (json.dumps(fit(log), ensure_ascii=False), run))
        db.commit()


# ---- finding it again ------------------------------------------------------------------------------

def _turn(r):
    return {"run": r["run"], "talk": r["talk"], "at": r["at"], "request": r["request"], "answer": r["answer"], "outcome": r["outcome"],
            "ok": r["outcome"] == "done", "seconds": r["seconds"], "steps": r["steps"], "sent": json.loads(r["sent"] or "{}"),
            "log": json.loads(r["log"] or "[]")}


def known(talk):
    return bool(talk and connect().execute("SELECT 1 FROM talks WHERE id=?", (str(talk),)).fetchone())


def has(run):
    return bool(connect().execute("SELECT 1 FROM turns WHERE run=?", (run,)).fetchone())


def get(talk):
    db = connect()
    t = db.execute("SELECT * FROM talks WHERE id=?", (str(talk),)).fetchone()
    if not t:
        return None
    turns = [_turn(r) for r in db.execute("SELECT * FROM turns WHERE talk=? ORDER BY at, id", (t["id"],)).fetchall()]
    return {"id": t["id"], "title": t["title"], "at": t["last_at"], "turns": turns}


def listing(limit=30, skip=0):
    """Conversations, the latest first. 'run' is the task in it worth keeping as a workflow."""
    db, out = connect(), []
    for t in db.execute("SELECT * FROM talks WHERE profile=? ORDER BY last_at DESC LIMIT ? OFFSET ?", (memory.PROFILE, limit, skip)).fetchall():
        turns = db.execute("SELECT run, request, answer, outcome, steps, seconds, sent FROM turns WHERE talk=? ORDER BY at, id", (t["id"],)).fetchall()
        if not turns:
            continue
        sent, to = {}, []
        for r in turns:
            for k, v in json.loads(r["sent"] or "{}").items():
                if k != "to":
                    sent[k] = sent.get(k, 0) + (v or 0)
                elif v not in to:
                    to.append(v)                            # a conversation can go on with the other backend
        if to:
            sent["to"] = ", ".join(to)
        worth = [r["run"] for r in turns if r["outcome"] == "done" and r["steps"] >= 3]
        out.append({"id": t["id"], "title": t["title"], "at": t["last_at"], "tasks": len(turns), "answer": turns[-1]["answer"],
                    "ok": turns[-1]["outcome"] == "done", "steps": sum(r["steps"] or 0 for r in turns),
                    "seconds": sum(r["seconds"] or 0 for r in turns), "sent": sent, "run": worth[-1] if worth else ""})
    return out


def tasks(limit=50):
    """Single requests, the latest first."""
    return [_turn(r) for r in connect().execute("SELECT * FROM turns WHERE profile=? ORDER BY at DESC, id DESC LIMIT ?", (memory.PROFILE, limit)).fetchall()]


def steps_of(run):
    """(request, what was done without typed text) of one task, for a workflow. run: its full name or its number."""
    run = str(run)
    if re.match(r"^\d{8}-\d{6}-\d+$", run):
        row = connect().execute("SELECT request, did FROM turns WHERE run=?", (run,)).fetchone()
    elif run.isdigit():
        row = connect().execute("SELECT request, did FROM turns WHERE run LIKE ? ORDER BY at DESC LIMIT 1", ("%-" + run,)).fetchone()
    else:
        row = None
    return (row["request"], json.loads(row["did"])) if row else None


def lines(turn, short=False):
    out = ["User: " + turn["request"]]
    for e in [] if short else turn["log"]:
        if e.get("left_out"):
            out.append("  (%d steps left out)" % e["left_out"])
        if e.get("said"):
            out.append("  You said: " + e["said"])
        if e.get("did"):
            out.append("  - " + e["did"])
        if e.get("wrong"):
            out.append("    Didn't work: " + e["wrong"])
        if e.get("saw"):
            out.append("    On screen: " + e["saw"])
    out.append("You (%s): %s" % (turn["outcome"], turn["answer"]))
    return "\n".join(out)


def context(talk, limit=CONTEXT):
    """The conversation as words for the model: the latest tasks in full, earlier ones as request and answer."""
    t = get(talk)
    if not t or not t["turns"]:
        return ""
    out, left = [], limit
    for i, turn in enumerate(reversed(t["turns"])):
        stamp = "[%s] " % memory._day(turn["at"])
        text = lines(turn)
        if (i and len(text) > left) or i >= 4:
            text = lines(turn, short=True)
        if i and len(text) > left:
            out.append("(%d earlier requests left out)" % (len(t["turns"]) - i))
            break
        out.append(stamp + cut(text, max(left, 2000)))
        left -= len(text)
    return "\n\n".join(reversed(out))


def find(query):
    """The conversation that fits these words best, for "go on with the Christmas playlist"."""
    want, best = memory._tokens(query) - memory.COMMON, None
    for t in connect().execute("SELECT talk, group_concat(request || ' ' || answer, ' ') AS words, max(at) AS at FROM turns "
                               "WHERE profile=? GROUP BY talk", (memory.PROFILE,)).fetchall():
        score = len(want & memory._tokens(t["words"]))
        if score and score * 2 >= len(want) and (best is None or (score, t["at"]) > best[:2]):
            best = (score, t["at"], t["talk"])
    return best[2] if best else None


# ---- forgetting ---------------------------------------------------------------------------------------

def blank(db, value):
    """Take one forgotten value out of every conversation."""
    def out_of(thing):
        if isinstance(thing, str):
            return re.sub(memory.naming(value), "[forgotten]", thing, flags=re.I)
        if isinstance(thing, dict):
            return {k: out_of(v) for k, v in thing.items()}
        return [out_of(v) for v in thing] if isinstance(thing, list) else thing

    def inside(kept):                                    # stored as JSON: read it first, or a line break before the word hides it
        try:
            return json.dumps(out_of(json.loads(kept)), ensure_ascii=False) if kept else ""
        except ValueError:
            return out_of(kept)

    for r in db.execute("SELECT id, request, answer, did, log FROM turns").fetchall():
        clean = [out_of(r["request"] or ""), out_of(r["answer"] or ""), inside(r["did"]), inside(r["log"])]
        if clean != [r[k] or "" for k in ("request", "answer", "did", "log")]:
            db.execute("UPDATE turns SET request=?, answer=?, did=?, log=? WHERE id=?", clean + [r["id"]])
    for t in db.execute("SELECT id, title FROM talks").fetchall():
        db.execute("UPDATE talks SET title=? WHERE id=?", (re.sub(memory.naming(value), "[forgotten]", t["title"], flags=re.I), t["id"]))


def matching(db, fits):
    return [r["id"] for r in db.execute("SELECT id, request, answer FROM turns WHERE profile=?", (memory.PROFILE,)).fetchall()
            if fits('You asked: "%s". Result: %s' % (r["request"], r["answer"]))]


def drop(db, ids):
    db.executemany("DELETE FROM turns WHERE id=?", [(i,) for i in ids])
    db.execute("DELETE FROM talks WHERE id NOT IN (SELECT talk FROM turns)")
    for t in db.execute("SELECT id FROM talks").fetchall():        # a deleted request doesn't live on as the title
        first = db.execute("SELECT request FROM turns WHERE talk=? ORDER BY at, id LIMIT 1", (t["id"],)).fetchone()
        db.execute("UPDATE talks SET title=? WHERE id=?", (cut(" ".join(first["request"].split()), 120), t["id"]))

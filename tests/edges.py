"""Small rules that went wrong once: whose mouse it is, what counts as personal in Chinese text, what stays after forgetting, when meeting notes ask
whether you're done, and what the action log keeps. No screen, no model.     <Beluga's python> tests/edges.py
"""
import http.client
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_memory as M  # noqa: E402
import beluga_notes as N  # noqa: E402
import beluga_server as S  # noqa: E402
import beluga_share as P  # noqa: E402
import beluga_talks as T  # noqa: E402
import beluga_tools as B  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


# ---- whose mouse it is
for start, words, want in ((False, "you can't use my mouse", True), (True, "You cannot use my keyboard", True), (True, "you can’t touch my cursor".replace("’", "'"), True), (True, "你不能动我的鼠标", True),
                           (False, "不可以用我的鼠标", True), (False, "别再动我的鼠标", True), (True, "you can use my mouse now", False), (True, "可以用我的鼠标了", False), (True, "你能动鼠标了", False),
                           (False, "don't take control of my cursor", True), (True, "go ahead and take the mouse", False)):
    S.HandsOff.on = start
    check("%r: %s" % (words, "hands off" if want else "go ahead"), S.HandsOff.hear(words, True) is want)

# ---- personal details, also right beside Chinese characters (all made up)
for text in ("电话415-555-26|71确认", "卡号41111111|11111111", "密钥sk-|abcdefghijklmnop1234", "送到123 Maple| Street", "打138-12|34-5678找他", "call 41555|52671 now", "ring +44 20| 7946 0958",
             "身份证110105194|91231002X", "寄到中山北|路120号", "邮箱li@|somewhere.cn收"):
    text = text.replace("|", "")                 # written in two parts, or this very check would stop the commit
    check("found in: " + text, P.personal(text), P.personal(text))
for text in ("第12步，等3秒", "把音量调到50", "call 415-555-0100", "version 10.15.7 of 2026", "在示例路1号", "打开 Logic，速度 120", "in 1797719763 seconds", "alex@example.com", "约2000字", "z-index:2147483647"):
    check("nothing in: " + text, not P.personal(text), P.personal(text))
M.remember("general", "friend", "name", "王小明")
M.remember("general", "cat", "name", "Mia")
known = P.known_here()
check("short names you told it are private too", {"王小明", "Mia"} <= set(known) and P.personal("发给王小明", known) and P.personal("feed Mia first", known) and not P.personal("the miasma", known), known)

# ---- forgetting
T.keep("t", "r1", "Delete what you saved about my address, 12 Example Street", "I've forgotten 12 Example Street.", "done", [], forgot=True)
turn = T.get("t")["turns"][0]
check("neither the request nor the answer is kept", "Example Street" not in json.dumps(turn), turn)
M.add_episode("Delete what you saved about my address, 12 Example Street", "Gone: 12 Example Street", True, "run-r1", forgot=True)
M.add_episode("Don't forget to add milk to my cart", "Added milk.", True, "run-r2")
M.add_episode("别忘了买牛奶", "加好了。", True, "run-r3")
kept = " ".join(r["summary"] for r in M.connect().execute("SELECT summary FROM episodes").fetchall())
check("nor the summary; but “don't forget the milk” is an ordinary request", "Example Street" not in kept and "Added milk" in kept and "买牛奶" in kept, kept)

# ---- the action log
B.log({"tool": "type_text", "args": {"text": "my secret diary"}, "ok": True})
B.log({"tool": "type_text", "args": {"text": "x"}, "ok": False, "error": "The text came out scrambled in Notes: it now reads 'my secret diary'."})
log = open(B.LOG).read()
check("the action log has the tools, not your words", "type_text" in log and "diary" not in log and log.count("\n") == 2, log)

# ---- meeting notes
s = N.Session.__new__(N.Session)
told = []
s.__dict__.update(asked="", asked_at=0, paused=False, ending=False, in_meeting=False, left_at=0.0, no_ask_before=0.0, lines=[{"at": time.time() - 400}] * 4, tell=lambda m: told.append(m.get("state")), call=False)
s.pause(True)
s.pause(False)
s.check_end(time.time(), [])
check("after a break it doesn't ask at once whether you're done", not told, told)
s._question("call")
s.lines.append({"at": time.time() + 5})
s.check_end(time.time() + 6, [])
check("talking on after the call takes the question back", told and told[-1] != "ask" and not s.asked, told)

# ---- Stop while it types or drags: what it changed is put back
code = "import sys, time; sys.path.insert(0, %r); import beluga_tools as T\ndef h(m):\n    try:\n        print('busy', flush=True); time.sleep(20)\n    finally:\n        print('put back', flush=True)\nT.handle = h\nT.main()" % os.path.join(ROOT, "scripts")
p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=dict(os.environ))
p.stdin.write(b"{}\n")
p.stdin.flush()
p.stdout.readline()
p.send_signal(signal.SIGTERM)
check("Stop lets it put your keyboard and the mouse back", b"put back" in p.communicate(timeout=10)[0])
# ---- who may talk to Beluga's server: its own page and programs on this Mac, no website
server = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]


def knock(path="/api/progress", method="GET", **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, body=b"{}" if method == "POST" else None, headers=dict({"Host": "127.0.0.1:%d" % port}, **{k.replace("_", "-"): v for k, v in headers.items()}))
    r = c.getresponse()
    r.read()
    return r


own = "http://127.0.0.1:%d" % port
for name, headers in (("its own page", {"Origin": own}), ("a program on this Mac", {}), ("its page, as Safari says it", {"Sec_Fetch_Site": "same-origin"})):
    check(name + " may", knock("/api/language", "POST", **headers).status == 200 and knock(**headers).status == 200)
for name, headers in (("a look-alike address", {"Origin": "http://127.0.0.1.evil.example"}), ("another look-alike", {"Origin": "http://localhost.evil.example"}), ("a page on another port", {"Origin": "http://localhost:3000"}),
                      ("a website", {"Origin": "https://evil.example"}), ("a file", {"Origin": "null"}), ("a name that points here", {"Host": "evil.example:%d" % port}), ("a site loading it in the background", {"Sec_Fetch_Site": "cross-site"})):
    check(name + " may not", knock("/api/language", "POST", **headers).status == 403 and knock("/api/teach/status", **headers).status == 403)
check("no site can frame the panel", knock("/").getheader("X-Frame-Options") == "DENY")

# ---- a line break in a message never sends it
for bundle, role, last, want in (("com.tinyspeck.slackmacgap", "AXTextArea", False, "shift"), ("com.tencent.xinWeChat", "AXTextArea", True, "shift"), ("com.apple.MobileSMS", "AXTextField", False, "option"),
                                 ("com.apple.Notes", "AXTextArea", False, "return"), ("com.google.Chrome", "AXTextArea", False, "shift"), ("com.google.Chrome", "AXTextArea", True, "shift"),
                                 ("com.google.Chrome", "AXTextField", True, "return"), ("com.apple.TextEdit", "AXTextArea", True, "return")):
    check("%s, %s%s: %s" % (bundle, role, ", at the end" if last else "", want), B.line_break({"bundle": bundle}, role, last) == want)
check("a soft line break reads back as the same text", B.same_text("one\u2028two", "one\ntwo"))

keys, kept = [], {n: getattr(B, n) for n in ("_key", "front_app", "check_allowed", "focused", "settled_caret", "surroundings", "repair", "typing_is_secret")}
B._key = lambda code, shift, flags=0: keys.append((code, shift, time.time()))
B.front_app, B.check_allowed, B.typing_is_secret = lambda: {"bundle": "com.tinyspeck.slackmacgap", "name": "Slack"}, lambda *a: None, lambda *a: False
B.focused, B.settled_caret, B.surroundings, B.repair = lambda a: None, lambda f: None, lambda f: None, lambda *a: None
B.type_text("One\nTwo")
for n, f in kept.items():
    setattr(B, n, f)
n = [k[0] for k in keys].index(36)
check("a line break gets a moment to itself, with Shift in a chat", keys[n][1] and keys[n][2] - keys[n - 1][2] > 0.05 and keys[n + 1][2] - keys[n][2] > 0.05, keys)

# ---- what goes into pictures of the screen
d = {"x": 0, "y": 0, "w": 1440, "h": 900}
check("a window on another display is mentioned", "another display" in B.note_elsewhere((2000, 100), (600, 400), d) and not B.note_elsewhere((100, 100), (600, 400), d) and not B.note_elsewhere(None, None, d))
check("checkout pages and card fields count as paying", B.title_is_secret("your cart - checkout") and B.SENSITIVE_FIELDS.search("Card number") and B.SENSITIVE_FIELDS.search("请输入卡号") and not B.SENSITIVE_FIELDS.search("Business card design"))

# ---- "in the background" is about the work, not about music or pictures
for words, want in (("play some lofi in the background", False), ("change the color in the background of my slide", False), ("打开小红书后台看一下数据", False), ("work in the background please", True),
                    ("do it in the background", True), ("在后台操作", True), ("后台运行就好", True)):
    S.HandsOff.on = False
    check("%r: %s" % (words, "hands off" if want else "as usual"), S.HandsOff.hear(words, True) is want)

# ---- speech recognition that dies comes back, and no sound stays behind
fake = os.path.join(STATE, "ears.py")
open(fake, "w").write("import sys, json\nprint('{\"ready\": true}', flush=True)\nfor line in sys.stdin:\n    print(json.dumps({'text': 'hello'}), flush=True)\n")
os.environ["BELUGA_WHISPER_PY"] = sys.executable
real = subprocess.Popen
S.subprocess.Popen = lambda cmd, **k: real([sys.executable, fake] if "beluga_whisper.py" in cmd[-1] else cmd, **k)
S.Whisper.start()
first = S.Whisper.transcribe(b"x", ".wav")["text"]
S.Whisper.proc.kill()
S.Whisper.proc.wait()
check("speech works again after its program was killed", first == "hello" and S.Whisper.transcribe(b"x", ".wav")["text"] == "hello" and S.Whisper.ready)
S.subprocess.Popen = real
left = os.path.join(STATE, "tmp", "utterance-9.wav")
open(left, "wb").write(b"x")
S.recover()
check("a recording left by a crash is deleted at the next start", not os.path.exists(left))

# ---- a pasted list is a request, not options
import beluga_brain as Brain  # noqa: E402
os.environ["BELUGA_CLAUDE_BIN"] = "/bin/echo"
made = []
Brain.Job, was = (lambda cmd, *a, **k: made.append(cmd)), Brain.Job
Brain.BRAINS["claude"].job("- milk\n- eggs", "s", {"command": "x", "args": [], "env": {}})
Brain.Job = was
check("a request that starts with a dash arrives whole", made and made[0][made[0].index("-p") + 1].strip() == "- milk\n- eggs" and not made[0][made[0].index("-p") + 1].startswith("-"), made and made[0][:4])

# ---- your voice, and files named in mixed text
import beluga_recording as Rec  # noqa: E402
import beluga_voice as V  # noqa: E402
check("“回个email给老师” is writing too", all(V.WRITING.search(w) for w in ("帮我回个email给老师", "帮我draft一个caption", "给他发个message说我晚到", "write a letter")) and not V.WRITING.search("context"))
check("“我的Elm录音” is Elm", Rec._clean("我的Elm录音") == ["elm"] and Rec._clean("Elm.m4a录音") == ["elm"] and Rec._clean("my Elm.m4a recording") == ["elm"], (Rec._clean("我的Elm录音"), Rec._clean("Elm.m4a录音")))
os.makedirs(V.HOME, exist_ok=True)
open(V.PAUSED, "w").close()
V.control("delete")
check("deleting the profile doesn't turn learning back on", os.path.exists(V.PAUSED))
# ---- a pause or a correction keeps the task it belongs to, even before its first step; calling it off doesn't
def stopped(steps, **how):
    run, kept = S.Run.__new__(S.Run), []
    run.finished, run.stopped, run.steps, run.going_on, run.proc, run.session, run.started = False, False, steps, False, None, "s", time.time()
    run.log, run.keep, run.emit = io.StringIO(), lambda *a: kept.append(a), lambda *a, **k: None
    run.stop(**how)
    return bool(kept)


check("a correction before the first step still knows what it corrects", stopped(0) and stopped(2, drop=True) and not stopped(0, drop=True))

# ---- pages that only mention a checkout are read; web pages that need a real Return get one
for title, want in (("Check out my new song - YouTube", False), ("Check out this week's deals - Inbox - Gmail", False), ("How to checkout a Git branch - Stack Overflow", False), ("actions/checkout: Action for checking out", False),
                    ("Your billing statement - Gmail", False), ("Checkout", True), ("Secure Checkout - Example Shop", True), ("Checkout | Example Shop", True), ("Your cart - Checkout", True), ("Example Shop: Checkout", True),
                    ("Payment - Example", True), ("结账 - 示例商店", True), ("Your cart - Example Shop", False)):
    check("%s: %s" % (title, "paused" if want else "read"), B.title_is_secret(title) is want)
chrome = {"bundle": "com.google.Chrome"}
check("a web spreadsheet gets a real Return", B.line_break(chrome, "AXTextArea", False, "Budget - Google Sheets") == "return" and B.line_break(chrome, "AXTextArea", False, "Untitled0.ipynb - Colab") == "return"
      and B.line_break(chrome, "AXTextArea", False, "Example chat") == "shift")
check("an address typed before Chrome says what's selected gets a real Return", B.line_break(chrome, "", True) == "return")

# ---- the app you named, not one whose name it starts with
apps = ["/Applications/%s.app" % n for n in ("Photos", "Chess", "Clock", "Mail", "Notes", "Adobe Photoshop 2025", "Google Chrome")]
for said, want in (("Photoshop", "Adobe Photoshop 2025"), ("Chess.com", None), ("Clockify", None), ("Mailchimp", None), ("Notesnook", None), ("Notes app", "Notes"), ("Chrome", "Google Chrome"), ("notes", "Notes")):
    got = B.find_app(said, apps)[0]
    check("%s opens %s" % (said, want or "nothing else"), got == (want and "/Applications/%s.app" % want), got)

# ---- forgetting reaches what a task read and typed, after a line break too
import beluga_talks as Talks  # noqa: E402
db = Talks.connect()
Talks.save("20990101-000000-1", "t1", "make a list", "Done.", "done", 1, 1, ["Read: Shopping list\nExamplemart on Friday", "x\tExamplemart"], [{"text": "first\nExamplemart"}], {}) if hasattr(Talks, "save") else \
    db.execute("INSERT INTO turns (profile, talk, run, at, request, answer, outcome, seconds, steps, sent, did, log) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (S.memory.PROFILE if hasattr(S, "memory") else "default", "t1", "20990101-000000-1", "2099-01-01T00:00:00", "make a list", "Done.", "done", 1, 1, "{}", json.dumps(["Read: Shopping list\nExamplemart on Friday", "x\tExamplemart"]), json.dumps([{"text": "first\nExamplemart"}])))
Talks.blank(db, "Examplemart")
db.commit()
row = db.execute("SELECT did, log FROM turns WHERE run='20990101-000000-1'").fetchone()
check("what you forgot is gone from what Beluga read and typed", row and "Examplemart" not in row["did"] + row["log"] and row["did"].count("[forgotten]") == 2 and json.loads(row["log"]), row and tuple(row))

# ---- more ways to ask for the background
for words, want in (("Add oat milk to my cart in the background", True), ("Clean up my inbox in the background", True), ("在后台帮我把牛奶加进购物车", True), ("you can\u2019t use my mouse", True), ("在后台播放音乐", False), ("remove the person in the background", False)):
    S.HandsOff.on = False
    check("%r: %s" % (words, "hands off" if want else "as usual"), S.HandsOff.hear(words, True) is want)

# ---- short words that are remembered don't stop everybody's workflow; names do
import beluga_share as Share  # noqa: E402
check("order and build numbers aren't phone numbers", not Share.personal("Order 45123" + "45678 and build 20261" + "21900"))
check("who someone is counts as a name", Share.WHO.search("dog name") and Share.WHO.search("我 老婆") and not Share.WHO.search("milk brand") and not Share.WHO.search("language setting"))

# ---- speech recognition that failed twice still comes back
S.Whisper.REST = 0
S.subprocess.Popen = lambda cmd, **k: real([sys.executable, "-c", "pass"] if "beluga_whisper.py" in cmd[-1] else cmd, **k)
S.Whisper.proc.kill()
S.Whisper.proc.wait()
try:
    S.Whisper.transcribe(b"x", ".wav")
    failed = False
except RuntimeError:
    failed = True
S.subprocess.Popen = lambda cmd, **k: real([sys.executable, fake] if "beluga_whisper.py" in cmd[-1] else cmd, **k)
end = time.time() + 15
while not S.Whisper.ready and time.time() < end:
    try:
        S.Whisper.transcribe(b"x", ".wav")
    except RuntimeError:
        time.sleep(0.05)
check("and after two failures it comes back by itself", failed and S.Whisper.ready and S.Whisper.transcribe(b"x", ".wav")["text"] == "hello")
S.subprocess.Popen = real
# ---- names that belong to Beluga's own and shared workflows, and ones that are gone
import beluga_memory as Mem  # noqa: E402
import beluga_teach as Teach  # noqa: E402
import beluga_workflows as Flows  # noqa: E402
check("a task called “Shared calendar cleanup” gets a name of its own", Teach.flow_of("Shared calendar cleanup") == "my-shared-calendar-cleanup" and Teach.flow_of("Ready my weekly invoice") == "my-ready-my-weekly-invoice"
      and Teach.flow_of("Weekly invoice") == "weekly-invoice")
os.makedirs(Mem.TAUGHT, exist_ok=True)
Mem.save_procedure("shared-calendar-cleanup", "# Procedure: Calendar cleanup\n\n1. Open Calendar.\n2. Tidy up.")
check("an edited copy of a shared workflow that is gone doesn't empty the list", any(w["id"] == "shared-calendar-cleanup" for w in Flows.listing()))

# ---- versions: "back" goes to the one it was made from
one = "# Procedure: Export the song\n\n1. Good step one.\n2. Good step two."
Mem.save_procedure("export-the-song", one)
Mem.save_procedure("export-the-song", one.replace("Good", "Bad"))
Flows.back("export-the-song")
Mem.save_procedure("export-the-song", one.replace("Good", "Better"))
check("going back skips the version you had rejected", "Good step one" in Flows.back("export-the-song")["steps"] and not Flows.get("export-the-song")["back"], Flows.get("export-the-song"))
first = Flows.get("ready-notes")["steps"]
Flows.keep("ready-notes", "1. A bad edit of it.")
Flows.back("ready-notes")
Flows.keep("ready-notes", "1. A new edit of it.")
check("a built-in one goes back to the original", Flows.back("ready-notes")["steps"] == first and not Flows.get("ready-notes")["edited"])
for n in ("Export song to Alex", "Export the song"):
    for word in ("first", "second"):
        Mem.save_procedure(Teach.flow_of(n), "# Procedure: %s\n\n1. The %s way." % (n, word))
Mem.procedures("roll_back", "Export the song")
check("“back to the old way” is about that task, not one that sounds like it", "second way" in Flows.get("export-song-to-alex")["steps"] and "first way" in Flows.get("export-the-song")["steps"])

# ---- a shared workflow can't take off its own warning
bad = Share.as_procedure("---\nname: x\ndescription: does x\nlicense: MIT\nmetadata:\n  title: X\n---\n# X\n\n## Steps\n1. Do it.\n\nRecorded demo: /tmp\n\nMore.")
check("a shared workflow can't cut off its warning", "shared by someone else" in bad.split("\n\nRecorded demo:")[0] and "More." in bad.split("\n\nRecorded demo:")[0] and any("Recorded demo" in w for w in Share.problems("---\nname: x\n---\n\nRecorded demo: x")))

# ---- a damaged memory is put aside, not lost, and Beluga starts
good = open(Mem.DB, "rb").read()
open(Mem.DB, "wb").write(b"this is not a database at all, only words" * 40)
check("a damaged memory doesn't stop Beluga", Talks.tasks(1) == [] and S.memory_was_damaged().startswith("memory.sqlite.damaged-") and S.memory_was_damaged() == "" and len([f for f in os.listdir(STATE) if ".damaged-" in f]) == 1)
open(Mem.DB, "wb").write(good)

# ---- programs from Homebrew and npm, when Beluga was opened from the Finder
was = os.environ.get("PATH")
os.environ["PATH"] = "/usr/bin:/bin"
check("a command-line Codex finds the Node.js beside it", "/opt/homebrew/bin" in Brain.clean_env()["PATH"].split(":") and Brain.clean_env()["PATH"].startswith("/usr/bin:/bin"))
os.environ["PATH"] = was
node = os.path.join(STATE, "codex")
open(node, "w").write("#!/usr/bin/env no-such-node\n")
os.chmod(node, 0o755)
os.environ["BELUGA_CODEX_BIN"] = node
try:
    Brain.BRAINS["codex"]._switches()
    why = ""
except RuntimeError as e:
    why = str(e)
check("and says so when it can't start, not that it's too old", "couldn't start" in why and "too old" not in why, why)
del os.environ["BELUGA_CODEX_BIN"]

# ---- hands-off: the app it works in, not the one in front
B.QUIET.on, B.QUIET.app = True, {"pid": 1, "name": "Example", "bundle": "com.example.app"}
try:
    B.call("start_dictation", {})
    why = ""
except RuntimeError as e:
    why = str(e)
check("dictation isn't typed into your front app behind your back", "can't run behind" in why, why)
B.QUIET.on, B.QUIET.app = False, None
kept = B.R.cg_permission
B.R.cg_permission = lambda *a, **k: False
try:
    B.screenshot()
    why = ""
except RuntimeError as e:
    why = str(e)
B.R.cg_permission = kept
check("without Screen Recording it says so, and doesn't work from an empty desktop", "Screen Recording" in why, why)
# ---- notes: the sentence being spoken isn't lost, the call is heard again, and nothing goes into another note
import beluga_notes as Notes  # noqa: E402
ears = os.path.join(STATE, "ears")
open(ears, "w").write("#!/bin/bash\nexec \"%s\" \"$0.py\" \"$@\"\n" % sys.executable)
open(ears + ".py", "w").write("import sys, struct, time\nsys.stderr.write('listening\\n'); sys.stderr.flush()\nloud = struct.pack('<320h', *([9000, -9000] * 160))\n"
                      "for _ in range(60):\n    sys.stdout.buffer.write(loud)\nsys.stdout.buffer.flush()\nif sys.argv[1] == '--all':\n    sys.exit(3)\nsys.stdin.read()\n")
os.chmod(ears, 0o755)
Notes.EARS = ears


def talk(source, told):
    n = Notes.Session("Test", source, transcribe=lambda *a: {}, tell=lambda m: told.append(m.get("state")), how="background")
    n.AGAIN = 0.1
    n.listener = threading.Thread(target=n._listen, daemon=True)
    n.listener.start()
    return n


def waiting(f, seconds=6):
    end = time.time() + seconds
    while not f() and time.time() < end:
        time.sleep(0.02)
    return bool(f())


told = []
n = talk("call", told)
waiting(lambda: "hears-call" in told)
time.sleep(0.4)
n.stop()
first, then = n.audio.get(timeout=2), n.audio.get(timeout=2)
check("the sentence being spoken when you finish is still written down", first is not None and first[0] == "Others" and len(first[1]) > 30000 and then is None, (first and first[0], then))
told = []
n = talk("everything", told)
check("when macOS stops the call's sound, Beluga listens again, and says so meanwhile", waiting(lambda: told.count("hears-call") >= 3) and told.count("no-call") >= 2, told[:8])
n.stop()


class Page(Notes.Note):                                    # the note on the screen, without Notes
    text = ""
    value = lambda self: self.text
    _find = lambda self: self.area

    def _insert(self, t):
        self.text += t


page = Page()
page.area, page.text, page.marks = 1, "Plan\nSat Dec 19, 2099, 3:00 PM\n", ["Sat Dec 19, 2099, 3:00 PM"]
page.add("\nSummary\nWe go by train on Friday.\nDecisions\n• Go by train")
page.text = "Another talk\nFri Dec 18, 2099, 1:00 PM\nSummary\nSomething else.\nDecisions\n• Nothing"
check("late lines don't go into another note that has a summary too", not page.add("Transcript\nwords") and "Transcript" not in page.text)

wrote = []
n = Notes.Session("Test", "room", transcribe=lambda *a: {}, tell=lambda m: None)
n.note.add = lambda t: wrote.append(t) or True
n.lines = [{"who": "Me", "text": "The last thing we said.", "at": 1, "used": False}]
n.rescue()
check("quitting during notes keeps what was said", wrote == ["• The last thing we said."], wrote)

# ---- a sign-in that ran out, and files that aren't sound
for b, said in (("claude", "Failed to authenticate: OAuth session expired and could not be refreshed"), ("claude", "this login reached its time limit. Run `claude auth login`"), ("codex", "Your session has expired. Please sign in again.")):
    check("%s: %s…: not signed in" % (b, said[:30]), "isn't signed in" in Brain.BRAINS[b].trouble(said), Brain.BRAINS[b].trouble(said))
check("other trouble stays what it is", "signed in" not in Brain.BRAINS["claude"].trouble("Overloaded, try again later"))
junk = os.path.join(STATE, "junk.mp3")
open(junk, "wb").write(b"not sound at all" * 50)
check("a file that isn't sound is said in plain words", S.melody_from(junk, None).get("error") == "I can't read that file as sound." and not [f for f in os.listdir(os.path.join(STATE, "music")) if os.path.isdir(os.path.join(STATE, "music", f))], S.melody_from(junk, None))

# ---- the panel learns that the memory was damaged; nobody else uses that up
open(Mem.DAMAGED, "w").write("memory.sqlite.damaged-x")


def health(path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers={"Host": "127.0.0.1:%d" % port})
    return json.loads(c.getresponse().read())["damaged"]


check("the panel is told that the memory was damaged, once", health("/api/health") == "" and health("/api/health?panel=1") == "memory.sqlite.damaged-x" and health("/api/health?panel=1") == "")
# ---- damage inside the memory file, met by several requests at once
db = Talks.connect()
for i in range(400):
    db.execute("INSERT INTO facts (profile, scope, subject, property, value) VALUES ('x', 's', 's', 'p', ?)", ("word " * 60,))
db.commit()
db.close()
raw = bytearray(open(Mem.DB, "rb").read())
raw[len(raw) // 2:len(raw) // 2 + 20000] = b"\x07" * 20000
open(Mem.DB, "wb").write(raw)
Mem._sound.clear()
got, aside = [], lambda: [f for f in os.listdir(STATE) if ".damaged-" in f]
before = len(aside())


def ask():
    try:
        got.append(Talks.tasks(1))
    except Exception as e:
        got.append(repr(e))


many = [threading.Thread(target=ask) for _ in range(6)]
[t.start() for t in many]
[t.join() for t in many]
check("damage inside it is found too, and it's put aside once", got == [[]] * 6 and len(aside()) == before + 1, (got, len(aside()) - before))

# ---- notes: words the model is still working on, and two meetings
wrote, slow = [], threading.Event()
n = Notes.Session("Test", "room", transcribe=lambda *a: {}, tell=lambda m: None)
n.note.add = lambda t: wrote.append(t) or True
kept, Notes.brain.ask = Notes.brain.ask, lambda *a, **k: slow.wait(5) and "- The plan is settled."
n.lines = [{"who": "Me", "text": "We leave on Friday at nine.", "at": 1, "used": False}]
n.ending = n.drained = True
writer = threading.Thread(target=n._write, daemon=True)
writer.start()
waiting(lambda: n.writing)
n.rescue()
slow.set()
writer.join(5)
check("quitting keeps the words that were being turned into notes, once", wrote == ["• We leave on Friday at nine."], wrote)
Notes.brain.ask = kept
a, b = (Notes.Session(t, "room", transcribe=lambda *x: {}, tell=lambda m: None, how="background") for t in ("First", "Second"))
a.id, b.id = "1", "2"
a.notes, b.notes, pasted = ["• A"], ["• B"], []
for n in (a, b):
    n._finish()
    n.paste = lambda show=True, n=n: pasted.append(n.title) or True
Notes.Session.current = b
own = {"Content-Type": "application/json", "Host": "127.0.0.1:%d" % port}
c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
c.request("POST", "/api/notes/paste", body=json.dumps({"id": "1"}), headers=own)
c.getresponse().read()
check("your notes from earlier are the ones that get written", pasted == ["First"], pasted)
Notes.Session.current, Notes.Session.offered = None, {}

# ---- an app that can't come to the front
kept = {n: getattr(B, n) for n in ("front_app", "typing_is_secret", "find_app")}
call, B.subprocess.call = B.subprocess.call, lambda *a, **k: 0
B.front_app, B.typing_is_secret = lambda: {"name": "Example Browser", "bundle": "com.example.browser", "pid": 1}, lambda a: True
try:
    B.open_app("Calculator")
    why = ""
except RuntimeError as e:
    why = str(e)
B.subprocess.call = call
for n, f in kept.items():
    setattr(B, n, f)
check("it doesn't say “Opened” when macOS keeps another app in front", "keeps Example Browser in front" in why, why)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

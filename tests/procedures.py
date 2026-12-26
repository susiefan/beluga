"""Does each request get the right procedure? No model, no screen.   <Beluga's python> tests/procedures.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_memory as M  # noqa: E402

os.makedirs(M.TAUGHT)
for name in ("make a new note", "multiply two numbers in Calculator", "send the weekly report", "交水电费", "在 Logic 里修音"):
    open(os.path.join(M.TAUGHT, name.replace(" ", "-") + ".md"), "w").write(
        "# Procedure: %s (version 1)\n\nTrigger: Requests to %s, or anything like it that the user wants to make or start.\n" % (name, name))
CASES = [("make a new note that says buy milk", "make a new note"), ("Make some notes for me", "make a new note"),
         ("multiply the numbers 7 and 8 in calculator", "multiply two numbers"), ("please send the weekly report", "send the weekly report"),
         ("帮我交水电费", "交水电费"), ("帮我在 logic 里修音", "修音"), ("帮我修音", "修音"), ("open the calculator", None),
         ("在备忘录里写明天开会", "write in Apple Notes"), ("write it worked in notepad", "write in Apple Notes"),
         ("On Spotify, find Mandarin stories and put them in a new playlist", "make a Spotify playlist"),
         ("Put together a Spotify Christmas playlist based on the music I listen to", "make a Spotify playlist"),
         ("add milk and a new sponge to my Instacart cart", "Instacart"), ("clean up the promotions in my gmail", "Gmail"),
         ("let me hum a melody for logic", "Logic Pro"), ("turn my harbor recording into a midi file", "Logic Pro"),
         ("把这个录音变成 midi", "Logic Pro"), ("make a new shortcut for the MacStories feed", None),
         ("open the calendar and make a new event", None), ("what's two plus three", None)]
bad = 0
for text, want in CASES:
    got = M.procedure_for(M.scope_of(text), text)
    title = next((line for line in (got or "").splitlines() if line.startswith("#")), None)
    ok = (title is None) if want is None else bool(title) and want.lower() in (title + (got or "")[:300]).lower()
    bad += not ok
    print("PASS" if ok else "FAIL", text, "->", title)
print("%d of %d right" % (len(CASES) - bad, len(CASES)))
sys.exit(bool(bad))

"""Does Beluga learn how someone talks, and write like them? Uses the chosen backend and throwaway data.   <Beluga's python> tests/voice.py"""
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402
import beluga_voice as V  # noqa: E402

results = []
PERSON = """ok so quick one, can we push the review to thursday, i'm totally swamped lol
honestly i love this version, the colors are so dreamy
ok so here's the thing, the intro is way too long, let's just cut it
这个 idea 太可爱了，我们就 go with it 吧
no rush at all, whenever you get a sec
honestly the second one is better, it just feels more me
ok so i talked to the designer and she's super down to help
我觉得这个 font 有点太严肃了，能不能换个软一点的
lol yeah let's do it, worst case we change it back
can you make it shorter, like two lines max, nobody reads long stuff
honestly not sure about the blue, it's giving hospital
ok so the plan is we film tuesday and edit wednesday, super chill
这周真的太忙了，不过 video 一定会发的哈哈
thank you so much, you're the best, talk soon
let's keep it super simple, one idea per slide
i'm so excited about this one, honestly it's my favorite so far
ok so small change, can the button say try it instead of submit
没事没事，慢慢来，不着急
super cute, ship it
honestly let's not overthink it, done is better than perfect lol""".split("\n")


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, detail if not ok else "", flush=True)


def claude(prompt, system, size="main"):
    return brain.ask(system, prompt, size)


counts = [V.add(t, "typed" if i % 2 else "said") for i, t in enumerate(PERSON)]
V.add("ok so send it to amy@example.com or call 646-555-0123 and check https://x.co/abc please", "said")
check("counts up to its first update", counts[-1] >= V.EVERY - 2, counts)
check("ignores words that aren't the user's", V.add("We decided to use Stripe for all the payments next year", "others") == 0)
check("skips small commands", V.add("next page", "said") == 0)
raw = open(V.SAMPLES).read()
check("blanks out addresses, numbers and links", not any(w in raw for w in ("amy@", "555", "x.co")) and "[email]" in raw)
check("nothing is added to prompts before there is a profile", V.block("write an email to my team") == "")
V.learn()
profile = open(V.PROFILE).read()
print(profile, flush=True)
check("notices real habits", sum(w in profile.lower() for w in ("ok so", "honestly", "super", "lol")) >= 3)
check("doesn't guess a gender", not __import__("re").search(r"\b(she|he|her|his|him|hers)\b", profile, __import__("re").I))
check("notices the mix of Chinese and English", "中" in profile or "chinese" in profile.lower() and "english" in profile.lower() and "font" in profile)
open(V.PROFILE, "w").write(profile.split(V.NOTES)[0] + V.NOTES + "\nNever use exclamation marks.\n")
V.learn()
check("keeps the user's own notes word for word", V.own_notes() == "Never use exclamation marks.", V.own_notes())
ask = "Write a short email to my team: the launch moves from Jan 8 to Jan 15 because the design review is late. Only the email body."
plain, mine = claude(ask, "You are an assistant."), claude(ask, "You are an assistant." + V.block(ask))
print("--- without\n%s\n--- with\n%s" % (plain, mine), flush=True)
votes = 0
for seed in range(3):
    pair = [("with", mine), ("without", plain)]
    random.Random(seed).shuffle(pair)
    pick = claude("Samples of one person's words:\n%s\n\nText 1:\n%s\n\nText 2:\n%s\n\nWhich text did this person more likely write? Answer 1 or 2 only."
                  % ("\n".join(PERSON), pair[0][1], pair[1][1]), "You compare writing styles.", "quick")
    votes += pair[0 if "1" in pick[:3] else 1][0] == "with"
check("a blind reader thinks they wrote it", votes >= 2, votes)
check("follows their own rule", "!" not in mine)
check("stays in the reader's language", not any("\u3400" <= c <= "\u9fff" for c in mine), mine)
added = claude("The request: %s\n\nThe email:\n%s\n\nDoes the email claim any fact, promise or instruction about the work that the request doesn't "
               "contain or directly imply? Greetings, thanks, and offering to answer questions are fine. Answer YES or NO, then name it." % (ask, mine), "You check for invented facts.")
check("invents nothing", added.upper().startswith("NO"), added)
check("facts stay right", "15" in mine and "design" in mine.lower())
exact = claude("Write exactly this in a note and reply with only the note text: The Meeting Is At 3 PM.", "You are an assistant." + V.block("write this in a note"))
check("exact words stay exact", "The Meeting Is At 3 PM" in exact, exact)
check("not used when nothing is being written", V.block("open the calendar") == "")
V.control("pause")
check("pausing stops learning and use", V.add("ok so this is another thing I said today honestly", "said") == 0 and V.block(ask) == "")
V.control("resume"), V.control("delete")
check("deleting removes the profile and the samples", not os.path.exists(V.HOME))
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

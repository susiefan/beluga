"""成语接龙: the rules, and (real) a game on the chosen backend whose answers the other backend checks. No screen, no microphone.

  <Beluga's python> tests/idiom.py          rules only
  <Beluga's python> tests/idiom.py real     BELUGA_BRAIN=claude|codex plays; the other one is the judge
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402
import beluga_idiom as I  # noqa: E402
import beluga_workflows as W  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)


check("the same character fits", I.alike("先", "先"))
check("so does the same sound (同音)", I.alike("人", "仁") and I.alike("事", "是") and not I.alike("人", "山"))
check("and sounds people say alike (谐音), for the player", I.alike("知", "资", near=True) and I.alike("林", "灵", near=True) and not I.alike("知", "资"))
check("the same character comes before the same sound", I.fits(["仙风道骨", "先发制人", "先入为主", "马到成功"], "先", ["先入为主"]) == ["先发制人", "仙风道骨"])
check("four characters only", I.fits(["先睹为快", "先下手为强"], "先", []) == ["先睹为快"])
real, said = brain.ask, []


def stand_in(*answers):
    answers = list(answers)
    said.clear()

    def ask(system, content, size="main", seconds=180):
        said.append((system, content))
        return answers.pop(0)
    brain.ask = ask


stand_in('{"user": "一马当先", "next": ["马到成功", "先发制人"]}')
r = I.turn("一马当仙", [])
check("it answers with one that connects, and says what comes next", (r["user"], r["reply"], r["need"]) == ("一马当先", "先发制人", {"char": "人", "pinyin": "rén"}), r)
check("the rules in Workflows are the rules it plays by", "首字" in said[0][0] and "同音字" in said[0][0])
stand_in('{"user": "山明水秀", "next": []}')
r = I.turn("山明水秀", ["一马当先", "先发制人"])
check("one that doesn't connect is sent back, with the character to use", not r["ok"] and "“人”" in r["message"], r)
stand_in('{"user": "一马当先", "next": []}')
check("so is one that was said before", "说过了" in I.turn("一马当先", ["一马当先", "先发制人", "人一己百", "百里挑一"])["message"])
stand_in('{"user": "", "next": []}')
check("and something that isn't a 成语", "不是成语" in I.turn("今天天气不错", [])["message"])
stand_in('{"user": "人山人海", "next": ["开门见山"]}', '["海阔天空", "海枯石烂"]')
check("when its first answers don't connect, it looks again", I.turn("人山人海", [])["reply"] == "海阔天空")
stand_in('{"user": "人山人海", "next": []}', "[]")
r = I.turn("人山人海", [])
check("when it has none, you win", r["over"] and "你赢了" in r["message"])
check("it can also begin", len(I.begin()["reply"]) == 4 and all(len(o) == 4 for o in I.OPENERS))
w = W.get("ready-idiom")
check("it comes with Beluga, for the Chinese screen", w["name"] == "成语接龙" and w["only"] == "zh" and "只用成语词典" in w["steps"], w)
brain.ask = real

if "real" in sys.argv:
    chain, took = [], []
    heard = ["一马当仙", None, None, None, None, None]          # the first as speech recognition might write it; then a fitting one each time
    for words in heard:
        if words is None:
            can = I.more(chain[-1][-1], chain)
            if not can:
                break
            words = can[0]
        began = time.time()
        r = I.turn(words, chain)
        took.append(time.time() - began)
        print("   %s -> %s (%.1f s)" % (words, r.get("reply") or r.get("message"), took[-1]), flush=True)
        if not r["ok"] or r.get("over"):
            break
        chain += [r["user"], r["reply"]]
    check("a misheard word is understood", chain[:1] == ["一马当先"], chain[:1])
    check("the chain holds: %s" % " ".join(chain), len(chain) >= 8 and all(I.alike(a[-1], b[0], near=True) for a, b in zip(chain, chain[1:])) and len(set(chain)) == len(chain))
    r = I.turn("今天我们去哪儿吃饭", chain)
    check("ordinary talk isn't taken for a 成语", not r["ok"], r)
    mine = chain[1::2]
    judge = brain.BRAINS["codex" if brain.current().name == "claude" else "claude"]
    verdict = judge.ask("你是严格的成语词典。", [{"type": "text", "text": "下面哪些不是成语？词典里有的、包括同一个成语的其他写法（例如末路穷途和穷途末路）都算成语。只回复 JSON 数组，都是成语就回复 []。\n" + "、".join(mine)}], "main", 90)
    wrong = json.loads(verdict[verdict.index("["):verdict.rindex("]") + 1])
    check("the other backend finds every answer in the dictionary", not wrong, wrong)
    print("   seconds a turn: %.1f on average" % (sum(took) / len(took)))
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

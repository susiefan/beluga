"""成语接龙: you say a 成语, Beluga answers with one that starts where yours ended, and so on.

The model knows the 成语; the rules are checked here, on the Mac: four characters, not said before, and the first character is the same
as the last one before it, or sounds like it. skills/idiom.md holds the rules in words, so they can be changed in Workflows.
"""
import json
import random
import re

import beluga_brain as brain

OPENERS = ["一马当先", "天长地久", "花好月圆", "五湖四海", "万事如意", "风和日丽", "心想事成", "海阔天空", "开门见山", "百花齐放"]
ASK = """你在和人玩成语接龙。规则：
%s

对方的话来自语音识别，可能有同音的错字，也可能多了几个字。请只回复这个 JSON：
{"user": "", "next": []}
user：对方最可能说的那个成语，改正错字，只写四个字。必须是成语词典里查得到的；如果对方说的不是成语，写空字符串。不要为了能接上而换成另一个成语。
next：8 个可以接在 user 后面的成语，从常见的写起。每个都是四个字，成语词典里查得到，第一个字就是 user 的最后一个字；
实在没有才用同音字开头。不要用已经说过的。拿不准是不是成语的，不要写。"""
MORE = """你很熟悉成语词典。只回复一个 JSON 数组，里面是成语，每个四个字，都必须在成语词典里查得到，从常见的写起。拿不准的不要写。"""
NEAR = (("zh", "z"), ("ch", "c"), ("sh", "s"), ("ang", "an"), ("eng", "en"), ("ing", "in"))


def sound(char):
    """(with its tone, without): 先 -> ("xiān", "xian")."""
    from Foundation import NSString
    said = NSString.stringWithString_(char).stringByApplyingTransform_reverse_("Han-Latin", False)
    return str(said), str(said.stringByApplyingTransform_reverse_("Latin-ASCII", False)).replace(" ", "").lower()


def alike(a, b, near=False):
    """The same character, or the same sound. near: also the pairs many people say alike, such as zh and z."""
    if a == b:
        return True
    a, b = sound(a)[1], sound(b)[1]
    for long, short in NEAR if near else ():
        a, b = [(short + x[len(long):] if x.startswith(long) else x) if long[-1] == "h" else (x[:-len(long)] + short if x.endswith(long) else x) for x in (a, b)]
    return a == b


def four(word):
    return re.sub(r"[^\u3400-\u9fff]", "", str(word or ""))


def fits(words, tail, used):
    """Those that may follow: the same character first, then the same sound."""
    good = []
    for w in map(four, words):
        if len(w) == 4 and w not in used and w not in good and alike(tail, w[0]):
            good.append(w)
    return sorted(good, key=lambda w: w[0] != tail)


def need(last):
    return {"char": last[-1], "pinyin": sound(last[-1])[0]}


def more(tail, used):
    said = brain.ask(MORE, "给我 12 个第一个字是“%s”的成语；不够的话，加上第一个字读音是 %s 的。不要这些：%s" % (tail, sound(tail)[0], "、".join(used[-30:]) or "无"), "main", 60)
    try:
        return fits(json.loads(said[said.index("["):said.rindex("]") + 1]), tail, used)
    except ValueError:
        return []


def rules():
    import beluga_workflows as flows
    return flows.procedure(flows.OWN + "idiom").split("\n", 1)[-1].strip()


def turn(said, chain):
    """What you said, and the game so far -> what Beluga answers. {"ok", "user", "reply", "need", "message", "over"}"""
    import beluga_progress as progress
    chain = [four(c) for c in chain if len(four(c)) == 4][-200:]
    progress.say("Thinking of an idiom", 0.1, 0.9, 4)
    tail = chain[-1][-1] if chain else ""
    answer = brain.ask(ASK % rules(), "%s已经说过的：%s\n对方说：%s" % (
        "上一个成语是“%s”，对方应该用“%s”（%s）或同音字开头。\n" % (chain[-1], tail, sound(tail)[0]) if chain else "", "、".join(chain[-40:]) or "还没有", str(said)[:80]), "main", 60)
    try:
        got = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
    except ValueError:
        got = {}
    user = four(got.get("user"))
    if len(user) != 4:
        return {"ok": False, "message": "“%s”好像不是成语，再想一个？" % str(said).strip(" 。，.!！")[:12]}
    if user in chain:
        return {"ok": False, "user": user, "message": "“%s”刚才说过了，换一个吧。" % user}
    if chain and not alike(tail, user[0], near=True):
        return {"ok": False, "user": user, "message": "“%s”要用“%s”（%s）开头，同音也可以。" % (user, tail, sound(tail)[0])}
    used = chain + [user]
    can = fits(got.get("next") or [], user[-1], used) or more(user[-1], used)
    if not can:
        return {"ok": True, "user": user, "reply": "", "over": True, "message": "“%s”我接不上了，你赢了！" % user}
    return {"ok": True, "user": user, "reply": can[0], "need": need(can[0])}


def begin():
    first = random.choice(OPENERS)
    return {"ok": True, "user": "", "reply": first, "need": need(first)}


def hint(chain):
    chain = [four(c) for c in chain if len(four(c)) == 4]
    if not chain:
        return {"ok": False, "message": "随便说一个成语就行，比如“一心一意”。"}
    can = more(chain[-1][-1], chain)
    return {"ok": False, "message": "提示：%s__" % can[0][:2] if can else "这个字我也想不出来，算你赢！", "over": not can}

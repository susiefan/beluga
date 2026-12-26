"""A whole lesson with a made-up recording of 修音 in Logic: learn, ask, answer, correct, roll back. Uses the chosen backend, but no
screen and only throwaway data.   <Beluga's python> tests/teaching.py
"""
import datetime
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ["BELUGA_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_memory as M  # noqa: E402
import beluga_teach as teach  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, detail if not ok else "", flush=True)


began = time.time() - 60
demo = os.path.join(STATE, "teach", "lesson")
os.makedirs(demo)
json.dump({"task": "修音", "started_at": datetime.datetime.fromtimestamp(began).astimezone().isoformat()}, open(os.path.join(demo, "demo.json"), "w"))
logic = {"name": "Logic Pro", "bundle": "com.apple.logic10"}
steps = [(2, "click", {"role": "AXLayoutItem", "label": "Vocal 1 region"}, {}), (6, "hotkey", {}, {"key": "cmd+f"}),
         (9, "click", {"role": "AXPopUpButton", "label": "Flex Mode"}, {}), (11, "click", {"role": "AXMenuItem", "label": "Flex Pitch"}, {}),
         (15, "double_click", {"role": "AXLayoutItem", "label": "Vocal 1 region"}, {}), (22, "click", {"role": "AXLayoutArea"}, {}),
         (26, "drag", {"role": "AXLayoutArea"}, {}), (36, "click", {"role": "AXLayoutArea"}, {}), (40, "drag", {"role": "AXLayoutArea"}, {}),
         (50, "key", {}, {"key": "space"})]
with open(os.path.join(demo, "steps.jsonl"), "w") as f:
    for i, (t, action, el, more) in enumerate(steps):
        f.write(json.dumps(dict({"i": i + 1, "t": t, "action": action, "app": logic, "element": el, "point_norm": [500, 600]}, **more)) + "\n")
said = [(1, "先选中人声这一轨"), (8, "打开 Flex Pitch，这样每个音都能看到"), (20, "这个音偏低了，听起来不准"), (28, "拖到中间就好，但是不要全部拉满，不然听起来像机器人"),
        (34, "这个是滑音，我故意的，不要动它"), (48, "最后从头听一遍")]
said = [{"at": began + t, "text": x} for t, x in said]

text, _ = teach.lesson_text(demo, "在 Logic 里修音", "音准了，但还像我自己的声音", said)
check("words and steps are in the order they happened", text.index("先选中人声") < text.index("Step 1.") < text.index("打开 Flex Pitch，这样") < text.index("Step 3."), text)
body, questions = teach.learn(demo, "在 Logic 里修音", "音准了，但还像我自己的声音", said)
print(body, "\nQUESTIONS", questions, flush=True)
check("has every part of a procedure", all(w in body for w in ("Trigger:", "Goal:", "Steps:", "How to decide:", "Check:")))
check("kept the teacher's reasons", "滑音" in body and ("机器人" in body or "拉满" in body), body)
check("written in the teacher's language", sum("\u3400" <= c <= "\u9fff" for c in body) > 60)
check("asks one to three questions", 1 <= len(questions) <= 3, questions)
check("asks about what wasn't shown, such as how far off is too far", any(w in "".join(questions) for w in ("多少", "多大", "怎么判断", "如何判断", "哪些", "程度", "标准", "什么", "怎样判断", "多接近")), questions)
v = M.save_procedure("在-logic-里修音", body)
r = teach.answer("在 Logic 里修音", [{"q": questions[0] if questions else "偏多少算不准？", "a": "超过 25 音分才修，修到偏差 10 音分以内就停"}])
check("answers become rules, in the same version", "25" in r["text"] and "10" in r["text"] and r["version"] == v, r)
r = teach.revise("在 Logic 里修音", "不对，颤音也不要动，只修长音")
check("a correction makes version 2", r["version"] == 2 and "颤音" in r["text"] and "25" in r["text"], r)
check("a new request finds it", "颤音" in (M.procedure_for(M.scope_of("帮我在 logic 里修音"), "帮我在 logic 里修音") or ""))
check("and it can be rolled back", "version 1" in M.procedures("roll_back", "在 Logic 里修音") and "颤音" not in open(os.path.join(M.TAUGHT, "在-logic-里修音.md")).read())
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(not all(results))

"""While Beluga works with Always listening on: does it tell an instruction about the task from other talk? Asks the chosen backend; no
microphone, no screen.   <Beluga's python> tests/heard.py      BELUGA_BRAIN=claude|codex picks the backend"""
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
os.environ.setdefault("BELUGA_STATE", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_heard as heard  # noqa: E402

COUNT = "在备忘录里写数字，一直数到1000"
CART, NOTE, LIST = "Add oat milk and bananas to my Instacart cart", "Write a note about the team lunch on Friday", "做一个圣诞节歌单"
CASES = [  # task, words, is it for the task
    (CART, "Actually, make that two cartons.", True), (CART, "Get the unsweetened one instead.", True), (CART, "Also add some eggs.", True),
    (CART, "Skip the bananas.", True), (CART, "不要香蕉了，换成苹果。", True), (NOTE, "Put the restaurant address in it too.", True),
    (NOTE, "No, it's on Thursday, not Friday.", True), (LIST, "再加两首英文歌。", True), (LIST, "别放太吵的歌。", True),
    (COUNT, "Just write pineapple.", True), (COUNT, "Actually, stop counting and just write pineapple.", True), (COUNT, "数到两百就行。", True), (COUNT, "别写数字了，改写你好。", True),
    (COUNT, "别吃了，过来穿鞋。", False), (COUNT, "I counted to a hundred with my daughter today.", False), (COUNT, "写作业了没有？", False),
    (CART, "Honey, can you put the baby to bed?", False), (CART, "I had bananas for breakfast this morning.", False), (CART, "Did you make the dentist appointment?", False),
    (CART, "Coming up next, how to make the perfect banana bread at home.", False), (CART, "Don't forget to call your mom tonight.", False),
    (NOTE, "Are you coming to lunch on Friday?", False), (NOTE, "We should try that new Thai place.", False), (NOTE, "Use the blue towel, the other one is wet.", False),
    (LIST, "圣诞节你们打算去哪儿玩？", False), (LIST, "妈妈，我不要吃饭。", False), (LIST, "先把鞋子换了再出去。", False)]
with open(os.path.join(ROOT, "app", "beluga.js")) as f:
    js = f.read()
rule = js[js.index("  const DOING = "):js.index("  async function aboutTask(")]
STOPS = ["Stop.", "stop stop stop", "Okay, stop.", "Please stop.", "Stop counting.", "Stop typing now.", "停", "停下来。", "别数了。", "不要再写了！", "好了，停。", "别做了", "先停一下"]
GOES_ON = ["Stop by the store on your way home.", "别吃了。", "不要哭了", "停车场在哪儿？", "The bus stop is over there.", "不用谢", "别", "Don't stop."]
ready = subprocess.run([JSC, "-e", "%s; print(JSON.stringify([%s.map(function (w) { return STOP.test(w); }), %s.map(function (w) { return STOP.test(w); })]));"
                        % (js[js.index("  const DOING = "):js.index("  const ENOUGH = ")], json.dumps(STOPS), json.dumps(GOES_ON))], stdout=subprocess.PIPE).stdout.decode()
stops, others = json.loads(ready)
bad = [w for w, s in zip(STOPS, stops) if not s] + [w for w, s in zip(GOES_ON, others) if s]
print("PASS" if not bad else "FAIL", "%d ways to say stop work at once, on the Mac; %d that only sound like it don't" % (len(STOPS), len(GOES_ON)), bad or "")
out = subprocess.run([JSC, "-e", "var request, playing = false; %s; print(JSON.stringify(%s.map(function (c) { request = c[0]; return mayBeAboutTask(c[1]); })));"
                      % (rule, json.dumps(CASES))], stdout=subprocess.PIPE).stdout.decode()
quick = json.loads(out)


def judge(i):
    task, words, _ = CASES[i]
    if not quick[i]:
        return False, 0
    began = time.time()
    return heard.relevant(task, "Clicking", words), time.time() - began


with concurrent.futures.ThreadPoolExecutor(3) as pool:
    said = list(pool.map(judge, range(len(CASES))))
good = 0
for (task, words, want), here, (got, took) in zip(CASES, quick, said):
    good += got == want
    print("PASS" if got == want else "FAIL", "interrupts" if got else "goes on   ", "(%.1f s)" % took if here else "(dropped on the Mac)", words, flush=True)
print("%d of %d right, %d never left the Mac" % (good, len(CASES), quick.count(False)))
sys.exit(good != len(CASES) or bool(bad))

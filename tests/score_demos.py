"""Scores Beluga's eyes against recorded demos (requirement B2). Nothing on the Mac is clicked.

  <Beluga's python> tests/score_demos.py [demo folder ...]     default: every demo taught to Beluga

For each recorded click, the model sees only the screenshot from just before it and the name of the control, and
answers with a point. The step passes when that point is inside the control the person really clicked.
"""
import base64
import concurrent.futures
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_brain as brain  # noqa: E402

W = 1280  # the same width Beluga's own screenshots use


def ask(demo, step):
    el = step["element"]
    what = el.get("label") or el.get("identifier") or el.get("role_description") or el.get("role")
    with tempfile.TemporaryDirectory() as tmp:
        shot = os.path.join(tmp, "shot.jpg")
        subprocess.run(["sips", "--resampleWidth", str(W), os.path.join(demo, step["before"]), "--out", shot],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        size = subprocess.run(["sips", "-g", "pixelHeight", shot], stdout=subprocess.PIPE).stdout.decode()
        h = int(re.search(r"pixelHeight: (\d+)", size).group(1))
        image = base64.b64encode(open(shot, "rb").read()).decode()
        prompt = ("This is a %dx%d screenshot of a Mac. Where would you click to press the control named %r (%s) in %s? "
                  "Answer with only JSON: {\"x\": number, \"y\": number} in pixels of this screenshot."
                  % (W, h, what, el.get("role_description") or el.get("role"), step["app"]["name"]))
        answer = brain.ask("You find controls in screenshots of a Mac.", [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}}, {"type": "text", "text": prompt}])
    m = re.search(r"\{[^}]*\}", answer)
    if not m:
        return what, None, False
    p = json.loads(m.group(0))
    x, y = p["x"] * 1000.0 / W, p["y"] * 1000.0 / h
    fx, fy, fw, fh = el["frame_norm"]
    return what, (round(x), round(y)), fx <= x <= fx + fw and fy <= y <= fy + fh


def main():
    demos = sys.argv[1:] or sorted(glob.glob(os.path.join(STATE, "teach", "*")))
    jobs = []
    for demo in demos:
        steps = [json.loads(l) for l in open(os.path.join(demo, "steps.jsonl")) if l.strip()]
        clicks = [s for s in steps if "click" in s["action"] and (s.get("element") or {}).get("frame_norm")]
        print("%s: %d steps, %d clicks on known controls" % (os.path.basename(demo), len(steps), len(clicks)))
        jobs += [(demo, s) for s in clicks]
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda j: ask(*j), jobs))
    for (demo, s), (what, point, ok) in zip(jobs, results):
        print("%s  step %d  %s  point %s  recorded %s" % ("PASS" if ok else "MISS", s["i"], what, point, s["point_norm"]))
    if results:
        print("SCORE %d of %d" % (sum(r[2] for r in results), len(results)))


main()

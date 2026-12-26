"""What a longer request is doing right now, for the panel's progress bar.

The panel gives each request a number (X-Job). The code that does the work calls say() at each real step; the panel asks for it at
/api/progress. Between steps the bar moves by how long that step usually takes, and never past where the next one begins.
"""
import math
import threading
import time

_here = threading.local()
_jobs, _lock = {}, threading.Lock()


def begin(job):
    _here.job = str(job or "")[:60]
    with _lock:
        for old in [j for j, v in _jobs.items() if time.time() - v["at"] > 600]:
            _jobs.pop(old)


def say(text, part, until=None, seconds=8.0):
    """text: this step, in a few words. part and until: where the bar is now and may get to during it (0 to 1)."""
    job = getattr(_here, "job", "")
    if job:
        with _lock:
            _jobs[job] = {"text": text, "part": part, "until": until if until is not None else part, "seconds": seconds, "at": time.time()}


def get(job):
    with _lock:
        now = _jobs.get(str(job or ""))
    if not now:
        return {}
    gone = 1 - math.exp(-1.6 * (time.time() - now["at"]) / now["seconds"])
    return {"text": now["text"], "part": round(now["part"] + (now["until"] - now["part"]) * gone, 3)}

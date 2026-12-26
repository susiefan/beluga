"""Beluga's speech-to-text worker: Whisper (faster-whisper, "small", int8) running on this Mac.

Understands Chinese, English and both mixed in one sentence, and detects the
language itself. Reads one JSON request per line on stdin ({"path": "..."}) and
writes one JSON answer per line ({"text", "language", "seconds"}). Runs with
Beluga's own Python 3.11 environment; nothing leaves the Mac.
"""
import json
import os
import re
import subprocess
import sys
import time
import wave

os.environ.setdefault("HF_HUB_OFFLINE", "1")
import faster_whisper.transcribe as FT  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402
from Foundation import NSString  # noqa: E402

# Captions and the wake word use the quick "base" model (about 0.3 s); requests, dictation and notes use the more
# accurate "small" model (about 1.2 s). Measured Dec 18 on the 2017 Intel Mac.
FAST = os.environ.get("BELUGA_WHISPER_FAST", "base")
ACCURATE = os.environ.get("BELUGA_WHISPER_MODEL", "small")
# Names and words Beluga hears often, in both languages, so they come out spelled right.
VOCAB = "Beluga, Notes, notepad, 备忘录, it worked, 写, 打开, 成功了, Logic Pro, Gmail, Instacart."
# For conversations: no app names, just a hint that Chinese (simplified) and English may mix.
TALK = ("会议记录，中英文都有。Let's talk about the schedule, 然后决定下一步。 Zoom, Slack, Google, Figma, Notion, GitHub, "
        "Stripe, Claude, ChatGPT.")

# One thread per real core: 4 beat 8 on this Mac (1.3 s a clip instead of 1.6, measured Dec 18).
CORES = int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], stdout=subprocess.PIPE).stdout or 4)
THREADS = int(os.environ.get("BELUGA_WHISPER_THREADS") or CORES)


# Before humming: one or two short words, which are the hardest to hear right ("slow" came out as "so").
HUM = "Ready. Start. Slow tempo. Medium tempo. Fast tempo. Slower. Faster. You pick. Hum again. Open in Logic. 70 BPM. 准备好了。"
IDIOM = "成语接龙：一马当先，先发制人，人山人海，海阔天空，空前绝后。"


def simplified(text):
    """Whisper sometimes writes traditional characters; Beluga always shows simplified ones."""
    return str(NSString.stringWithString_(text).stringByApplyingTransform_reverse_("Hant-Hans", False) or text)


models = {name: WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=THREADS)
          for name in {FAST, ACCURATE}}
print(json.dumps({"ready": True, "models": sorted(models)}), flush=True)

# Whisper normally reads a 30-second window however short the speech is. A window as long as the speech plus some
# silence gives the same words 3 to 5 times faster.
window = {"least": 3000, "extra": 0}
_pad = FT.pad_or_trim


def _short(array, length=3000, *, axis=-1):
    need = array.shape[axis] + window["extra"]
    return _pad(array, min(3000, max(window["least"], -(-need // 100) * 100)), axis=axis)


FT.pad_or_trim = _short
QUICK = {"partial", "wake"}
TOO_SLOW, SPELL = 4, 90                     # when a careful reading of a request took longer than this, the quick model reads them for a while
busy_until = 0
tries = 0                                   # how often the last sound was read: more than once is slow, so the server's log says it


def echoed(text, hint):
    """Did Whisper repeat its own hint instead of the speech? Three hint words in a row give it away."""
    words = [w.strip() for w in (hint or "").rstrip(".").split(",")]
    return any(", ".join(words[i:i + 3]) in text for i in range(len(words) - 2))


def seconds_of(path):
    try:
        with wave.open(path) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, OSError):
        return 0


def most_words(path):
    """The most pieces of words that fit in this sound. Nobody says 14 a second, but Whisper does when it gets stuck on half a sentence, and then
    everything you say next waits for it."""
    return min(300, 24 + int(14 * seconds_of(path))) if seconds_of(path) else 300


# The captions of a sentence find out its language; its careful reading needn't again, which takes a third of the time. Only when the captions were
# sure, from nearly all of it: people switch in the middle of a sentence.
found = {"said": "", "language": "", "at": 0}


def known(req, seconds):
    if not req.get("said") or found["said"] != req["said"]:
        return ""
    if req.get("mode") == "partial":
        return found["language"] if seconds - found["at"] < 1 else ""
    # the careful reading also holds the half second of quiet that started it
    return found["language"] if req.get("mode") == "command" and seconds - 0.5 <= found["at"] * 1.3 else ""


def keep_language(req, seconds, info, text):
    sure = (info.language_probability or 0) >= 0.9 and len(text.split()) + len(re.findall("[\u3400-\u9fff]", text)) >= 3
    found.update({"said": req["said"], "language": info.language, "at": seconds} if sure else {"said": "", "language": "", "at": 0})


def read(path, mode, whole=False, hint=True, language=""):
    global tries
    tries += 1
    quick = mode in QUICK
    window.update({"least": 3000, "extra": 0} if whole else {"least": 600, "extra": 200} if quick else {"least": 1000, "extra": 300})
    model = models[FAST if quick or (mode == "command" and time.time() < busy_until) else ACCURATE]
    # "wake": no hint at all, so silence or chatter is never heard as "Beluga" just because Beluga is expected
    options = dict(beam_size=1, initial_prompt={"notes": TALK, "wake": None, "idiom": IDIOM, "hum": HUM}.get(mode, VOCAB) if hint else None, temperature=0.0,
                   condition_on_previous_text=False, vad_filter=True, max_new_tokens=most_words(path))
    if mode == "partial":                  # read again and again while someone talks: only the words, as fast as possible
        options.update(vad_filter=False, without_timestamps=True, max_new_tokens=min(80, options["max_new_tokens"]))
        if language:
            options["language"] = language
    if mode == "command" and language:      # the captions already know it: finding it out again takes a third of the time
        options["language"] = language
    if mode == "idiom":                     # 成语接龙 is played in Chinese: four characters are too short to guess a language from
        options["language"] = "zh"
    segments, info = model.transcribe(path, **options)
    if info.language not in ("en", "zh"):  # a single word like "Beluga" can look like any language
        odds = dict(info.all_language_probs or [])
        segments, info = model.transcribe(path, language="zh" if odds.get("zh", 0) > odds.get("en", 0) else "en", **options)
    segments = list(segments)
    if not whole and any(s.compression_ratio > 2.4 for s in segments):  # it got stuck repeating itself: read it the long way
        if mode == "partial":
            return [], info                                             # for a caption, the next reading is soon enough
        if hint and mode == "command":                                  # most often it's the hint it repeats, and without it the short way is enough
            return read(path, mode, hint=False, language=language)
        return read(path, mode, whole=True, hint=hint)
    said = "".join(s.text for s in segments)
    if hint and mode != "notes" and (echoed(said, VOCAB) or mode == "hum" and len(set(re.findall("slow|medium|fast|ready|pick", said.lower()))) > 2):
        return read(path, mode, whole=whole, hint=False, language=language)
    return segments, info


for line in sys.stdin:
    try:
        req = json.loads(line)
        path = req["path"]
        started, tries = time.time(), 0
        seconds = seconds_of(path)
        language = known(req, seconds)
        segments, info = read(path, req.get("mode"), language=language)
        # A hot or busy Mac needs 5 to 25 seconds for what takes 1. An answer now, with a word wrong here and there, is better than that.
        if req.get("mode") == "command" and time.time() - started > TOO_SLOW:
            busy_until = time.time() + SPELL
        # In a long sound some stretches are only a pause to think. They are left out by themselves: they must never take the words around them along.
        if len(segments) > 1:
            segments = [s for s in segments if s.no_speech_prob <= 0.6 or s.avg_logprob > -0.7] or segments
        text = simplified("".join(s.text for s in segments).strip())
        if req.get("said") and req.get("mode") == "partial" and not language:
            keep_language(req, seconds, info, text)
        # How sure Whisper is that this was speech, and how clearly it heard it (to drop TV and noise).
        no_speech = min([s.no_speech_prob for s in segments] or [1.0])
        logprob = (sum(s.avg_logprob for s in segments) / len(segments)) if segments else -9.0
        print(json.dumps({"text": text, "language": info.language, "no_speech": round(no_speech, 3),
                          "logprob": round(logprob, 3), "seconds": round(time.time() - started, 2), "tries": tries, "told": bool(language)},
                         ensure_ascii=False), flush=True)
    except Exception as e:  # keep serving after a bad file
        print(json.dumps({"error": str(e)}), flush=True)

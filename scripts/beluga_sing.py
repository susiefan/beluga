"""Reads a hummed or sung melody with GAME, a model made for singing (openvpi/GAME 1.0.3, small). It runs on this Mac.

Chosen on Dec 20, 2026 against hum2midi and Basic Pitch, on real takes and on made-up hums with known notes: it finds more of the notes, and puts their
starts within about 10 ms, where hum2midi was off by up to 80. The code of GAME is MIT. Its model is CC BY-NC-SA 4.0 (not for commercial use), so it
isn't in this repo: setup_python.sh downloads it. Without it, Beluga reads melodies with hum2midi alone.
"""
import os

import numpy as np

MODEL = os.environ.get("BELUGA_SING_MODEL") or os.path.expanduser("~/Library/Application Support/Beluga/models/game-1.0.3-small")
PARTS = ("encoder", "segmenter", "estimator", "bd2dur", "dur2bd")
RATE, STEPS = 44100, 8


def here():
    return all(os.path.exists(os.path.join(MODEL, p + ".onnx")) for p in PARTS)


def read(x, sr):
    """A mono sound -> [(start, end, pitch)], in seconds and in semitones with their cents (60.2 is a little above middle C)."""
    import onnxruntime as ort
    ort.set_seed(int(os.environ.get("BELUGA_SING_SEED", 1)))         # GAME rolls dice: the same take must give the same notes every time
    how = ort.SessionOptions()
    how.intra_op_num_threads = 2
    part = {p: ort.InferenceSession(os.path.join(MODEL, p + ".onnx"), how, providers=["CPUExecutionProvider"]) for p in PARTS}
    x = np.asarray(x, dtype=np.float64)
    if sr != RATE:
        n = int(len(x) * RATE / sr)
        x = np.interp(np.arange(n) * sr / float(RATE), np.arange(len(x)), x)
    sound = (x / max(1e-6, np.abs(x).max()) * 0.9).astype(np.float32)[None]
    number = lambda v, kind: np.array(v, dtype=kind)
    length = number([sound.shape[1] / RATE], np.float32)
    seg, est, mask = part["encoder"].run(None, {"waveform": sound, "duration": length})
    none = cuts = part["dur2bd"].run(None, {"durations": length[None], "maskT": mask})[0]
    for k in range(STEPS):
        cuts = part["segmenter"].run(None, {"x_seg": seg, "language": number([0], np.int64), "known_boundaries": none, "prev_boundaries": cuts,
                                            "t": number([k / STEPS], np.float32), "maskT": mask, "threshold": number(0.2, np.float32), "radius": number(2, np.int64)})[0]
    long, real = part["bd2dur"].run(None, {"boundaries": cuts, "maskT": mask})
    sung, pitch = part["estimator"].run(None, {"x_est": est, "boundaries": cuts, "maskT": mask, "maskN": real, "threshold": number(0.2, np.float32)})
    at = np.concatenate([[0.0], np.cumsum(long[0], dtype=np.float64)])
    return [(float(at[i]), float(at[i + 1]), float(pitch[0][i])) for i in range(long.shape[1]) if real[0][i] and sung[0][i]]


def hummed(x, sr):
    """Only the range a voice hums in, without the rumble of the room below it or Beluga's clicks above it."""
    parts = np.fft.rfft(np.asarray(x, dtype=np.float64))
    at = np.fft.rfftfreq(len(x), 1.0 / sr)
    parts[(at < 90) | (at > 1200)] = 0
    return np.fft.irfft(parts, len(x))


def edges(x, sr, start, end):
    """Where a note's own sound begins and ends. Over a short silence GAME lets one note run on to the next, or starts the next one too soon."""
    step = max(1, int(sr * 0.01))
    part = np.asarray(x[int(start * sr):int(end * sr)], dtype=np.float64)
    if len(part) < 8 * step:
        return start, end
    loud = np.sqrt(np.mean(part[:len(part) // step * step].reshape(-1, step) ** 2, axis=1))
    on = loud > 0.1 * np.percentile(loud, 90)                              # 20 dB below the note itself is silence
    first = 0
    for k in range(min(15, len(on) // 2)):                                 # the silence before it, perhaps after the last bit of the note before
        if not on[k] and not on[k + 1]:
            first = k + 2 + int(np.argmax(on[k + 2:]))
            break
    last = np.nonzero(on[:-4])[0]                                          # the very end may hold the next note
    stop = start + (last[-1] + 1) * 0.01 if len(last) else end
    begin = start + first * 0.01 if first <= 20 else start
    return begin, max(begin + 0.05, stop) if end - stop > 0.09 else end


def notes(x, sr):
    """The melody as notes of the piano: [{"start", "end", "pitch", "midi", "loud"}]. Someone who hums a little flat or sharp all the way through
    still gets the notes they meant."""
    voice = hummed(x, sr)
    found = [edges(voice, sr, s, e) + (p,) for s, e, p in read(x, sr) if e - s >= 0.04]
    if not found:
        return []
    weight = np.array([e - s for s, e, _ in found])
    turn = np.angle(np.sum(weight * np.exp(2j * np.pi * np.array([p for *_, p in found])))) / (2 * np.pi)      # how far off the piano, -0.5 to 0.5
    out = []
    for s, e, p in found:
        part = x[int(s * sr):int(e * sr)]
        out.append({"start": s, "end": e, "pitch": p, "midi": int(round(p - turn)), "loud": 20 * float(np.log10(np.sqrt(np.mean(np.square(part))) + 1e-9)) if len(part) else -180.0})
    return out


MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)       # Krumhansl and Kessler: how well each note fits a key
MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")


def key(found):
    """The key the notes fit best, as "Eb:major"."""
    have = np.zeros(12)
    for n in found:
        have[n["midi"] % 12] += n["end"] - n["start"]
    fit = [(float(np.corrcoef(np.roll(of, k), have)[0, 1]), "%s:%s" % (NAMES[k], mode)) for mode, of in (("major", MAJOR), ("minor", MINOR)) for k in range(12)] if have.std() else []
    return max(fit)[1] if fit else "C:major"

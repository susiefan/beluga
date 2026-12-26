"""Beluga's hum-to-Logic helper. A take hummed to Beluga's click is read by GAME (beluga_sing.py), a recording without a click by hum2midi.

  analyze <take> <outdir> [<bpm> <beats> <bar>]   turn a hummed take into notes. With a tempo, the take was sung to Beluga's click, with
                                          bar 1 at <bar> seconds: the notes stay exactly where they were sung
  write <analysis.json> <bpm> <out.mid>   write the melody as a MIDI file at that tempo

hum2midi writes the melody on an eighth-note grid, in a key, and checks itself against explicit rules. When its
tempo agrees with the take's own pulse, Beluga reports it as measured. Otherwise Beluga suggests 112 BPM as a creative
starting point (the plan's example). The original take is never changed.

Runs on Beluga's own Python (mido, numpy and pedalboard).
"""
import json
import os
import shutil
import sys

import mido

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beluga_sing  # noqa: E402
from hum2midi import pipeline  # noqa: E402

CLOCK = 120.0  # hum2midi writes note times on a 120 BPM clock: one beat is half a second
SUGGESTED = 112
PPQ = 480


def fold(bpm):
    while bpm < 80:
        bpm *= 2
    while bpm > 160:
        bpm /= 2
    return bpm


def heard(take):
    """(seconds, loudness) of a take, to say plainly what was wrong with it."""
    import numpy as np
    from hum2midi import audio
    x, sr = audio.load_audio(take)
    return len(x) / float(sr), float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def unclick(x, sr, bpm, beats, bar):
    """(the take without Beluga's own click, how many seconds later than expected the click was heard, or None).

    Every click sounds the same and comes at a known moment, so the average over the take is the click as the microphone hears it, room included;
    that is taken out. Only around the click's own pitch: the voice below it isn't touched."""
    import numpy as np
    spb, n = 60.0 / bpm, len(x)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    high = np.fft.irfft(np.fft.rfft(x) * (1 / (1 + (1250 / np.maximum(f, 1)) ** 16)), n)
    before, long = int(0.04 * sr), int((0.04 + min(0.25, spb * 0.8)) * sr)
    out = np.array(x, dtype=np.float64)
    for accent in (True, False):
        at = [int((bar + k * spb) * sr) - before for k in range(-8, int((n / sr - bar) / spb) + 1) if (k % beats == 0) == accent]
        at = [a for a in at if a >= 0 and a + long <= n]
        if len(at) < 2:
            continue
        cuts = np.array([high[a:a + long] for a in at])
        weight = 1 / (np.mean(cuts ** 2, axis=1) + 1e-12)            # the quiet moments say most about the click
        click = (cuts * weight[:, None]).sum(0) / weight.sum()
        click *= np.minimum(1, np.minimum(np.arange(long), np.arange(long)[::-1]) / (0.005 * sr))
        for a in at:
            out[a:a + long] -= click
    # when the click really arrived: its tone, 1,600 or 2,000 Hz, rises out of the room at the same moment after every click
    tone = np.fft.irfft(np.fft.rfft(x) * (((f > 1500) & (f < 1700)) | ((f > 1900) & (f < 2100))), n)
    step = max(1, int(0.002 * sr))
    level = np.sqrt(np.convolve(tone ** 2, np.ones(3 * step) / (3 * step), "same"))
    usual = None
    for accent in (True, False):                                     # small speakers may play only one of the two tones well
        at = [int((bar + k * spb) * sr) for k in range(-8, int((n / sr - bar) / spb) + 1) if (k % beats == 0) == accent]
        rows = np.array([level[a - before:a + int(0.2 * sr)] for a in at if a - before >= 0 and a + int(0.2 * sr) <= n])
        if len(rows) >= 2:
            each = np.median(rows / (rows.max(axis=1, keepdims=True) + 1e-12), axis=0)
            if usual is None or each.max() / np.median(each) > usual.max() / np.median(usual):
                usual = each
    if usual is None or usual.max() < 4 * np.median(usual):          # with headphones there is no click to hear
        return out, None
    peak = int(np.argmax(usual))
    rise = peak - int(np.argmax(usual[:peak + 1][::-1] < usual[peak] * 0.4))
    return out, (rise - before) / float(sr)


def strays(notes, x, sr):
    """Which of hum2midi's notes aren't humming: {number: why}. Only plain cases, and nothing is ever added or moved.

    squeak: the tone itself is missing, only something above it sounds; a hum is always strongest at or near its own pitch
    high:   short, and far above everything else that was hummed
    quiet:  short, and far softer than the hum: the room, after a breath
    talk:   a few very short notes by themselves, with silence around them"""
    import numpy as np
    long = lambda n: n["end"] - n["start"]
    out = {}
    if not notes:
        return out
    real = [n for n in notes if long(n) >= 0.2] or notes
    soft = float(np.median([n["loud"] for n in real])) - 9
    for i, n in enumerate(notes):
        part = x[int(n["start"] * sr):int(n["end"] * sr)]
        size = 1 << 15
        power = np.abs(np.fft.rfft(part * np.hanning(len(part)), size))
        tone = 440.0 * 2 ** ((n["pitch"] - 69) / 12)
        near = power[int(tone * 0.96 * size / sr):int(tone * 1.04 * size / sr) + 2].max() if len(part) else 0.0
        if long(n) < 0.35 and near < 0.1 * power[int(tone * 1.4 * size / sr):].max():
            out[i] = "squeak"
        elif long(n) < 0.2 and n["loud"] < soft:
            out[i] = "quiet"
    kept = sorted((n for i, n in enumerate(notes) if i not in out), key=lambda n: n["midi"])
    if kept:
        share = np.cumsum([long(n) for n in kept]) / sum(map(long, kept))
        top = kept[min(len(kept) - 1, int(np.searchsorted(share, 0.95)))]["midi"] + 4      # a twentieth of the time may be higher; over 4 semitones is far
        out.update({i: "high" for i, n in enumerate(notes) if i not in out and long(n) < 0.35 and n["midi"] > top})
    group = []
    for i in range(len(notes) + 1):
        if group and (i == len(notes) or notes[i]["start"] - notes[group[-1]]["end"] > 0.8):
            if max(long(notes[k]) for k in group) < 0.2:
                out.update({k: out.get(k, "talk") for k in group})
            group = []
        if i < len(notes):
            group.append(i)
    return out


def as_sung(take, outdir, bpm, beats, bar):
    """A take hummed to Beluga's click, read by GAME (beluga_sing.py), a model made for singing. Every note stays where it was sung: nothing is moved to
    the beat, and no note is added. Talking, squeaks and the room are left out (strays). Without GAME on this Mac, hum2midi reads it: it writes down
    both where a note belongs on the beat and when it was really sung, and Beluga keeps the second."""
    import wave
    import numpy as np
    from hum2midi import audio, transcriber
    x, sr = audio.load_audio(take)
    y, late = unclick(x, sr, bpm, beats, bar)
    bar += late or 0.0                       # the sound's way out of the speakers and back in, measured on the click itself
    if beluga_sing.here():
        # what comes before bar 1 is the count-in: only a first note sung a little early belongs to the take
        found = [n for n in beluga_sing.notes(y, sr) if n["start"] > bar - beats * 60.0 / bpm]
        out = strays(found, y, sr)
        if len(found) - len(out) < 3:
            out = {}
        gone = ["%s at %.1f s" % (why, found[i]["start"]) for i, why in sorted(out.items())]
        print("left out: %s" % ", ".join(gone), file=sys.stderr)
        kept = [n for i, n in enumerate(found) if i not in out]
        return from_bar([(n["start"], n["end"], n["midi"]) for n in kept], bar, beats * 60.0 / bpm, 60.0 / bpm), beluga_sing.key(kept), "read by GAME", late, gone
    clean = os.path.join(outdir, "without-click.wav")
    with wave.open(clean, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(int(sr))
        w.writeframes((np.clip(y / max(1e-6, np.abs(y).max()) * 0.9, -1, 1) * 32767).astype("<i2").tobytes())
    result = pipeline.transcribe_recording(clean, "take", os.path.join(outdir, "hum2midi"), click={"bpm": bpm, "meter": [beats, 4], "barLine": bar})
    found = transcriber.analyse(os.path.join(outdir, "hum2midi", result["song"], "audio", os.path.basename(clean)))[0]        # the same notes, with their loudness
    os.remove(clean)
    case, spb = result["case"], 60.0 / bpm
    out = strays(found, y, sr)
    gone = [(found[i]["start"], found[i]["end"], why) for i, why in sorted(out.items())]
    if len(found) - len(out) < 3:
        gone = []
    print("left out: %s" % ", ".join("%s at %.1f s" % (why, a) for a, _, why in gone), file=sys.stderr)
    within = lambda a, b: any(min(b, d) - max(a, c) > 0.6 * (b - a) for c, d, _ in gone)
    sung = sorted((n["source"][0], n["source"][1], int(n["pitch"])) for n in case["events"] if not within(*n["source"]))
    return from_bar(sung, bar, beats * spb, spb), "%s:%s" % (case["key"]["tonic"], case["key"]["mode"]), result["summary"], late, ["%s at %.1f s" % (why, a) for a, _, why in gone]


def from_bar(sung, bar, long, spb):
    """[(start, end, note)] in the take -> notes counted from bar 1. long: a bar, spb: a beat, in seconds."""
    lead, notes = 0.0, []
    while sung and sung[0][0] < bar - lead - 0.25 * spb:                 # notes before bar 1 get bars of their own
        lead += long
    for i, (start, end, midi) in enumerate(sung):
        if i + 1 < len(sung):
            end = min(end, sung[i + 1][0])
        start, end = max(0.0, start - bar + lead), end - bar + lead
        if end - start >= 0.03:
            notes.append({"start": round(start, 4), "end": round(end, 4), "midi": midi})
    return notes


def analyze(take, outdir, bpm=None, beats=4, bar=0.0):
    os.makedirs(outdir, exist_ok=True)
    try:
        seconds, loud = heard(take)
    except Exception as e:
        print("can't read it: %r" % e, file=sys.stderr)
        raise RuntimeError("I can't read that file as sound.")
    if seconds < 2.5:
        raise RuntimeError("That take was only %.1f seconds long. Hum a few bars." % seconds)
    if seconds > 600:
        raise RuntimeError("That take was %d minutes long, and I can read up to ten." % round(seconds / 60))
    if loud < 0.0006:
        raise RuntimeError("I recorded %d seconds, but it was almost silent. Come closer to the Mac, or raise the input volume in Sound settings." % round(seconds))
    try:
        if bpm:
            bpm, beats = float(bpm), int(float(beats))
            notes, key, checks, late, left_out = as_sung(take, outdir, bpm, beats, float(bar))
            if len(notes) < 3:
                raise ValueError("%d notes" % len(notes))
            out = {"take": take, "key": key, "notes": notes, "meter": [beats, 4], "measured_bpm": round(bpm), "suggested_bpm": round(bpm),
                   "beat_seconds": 60.0 / bpm, "outdir": outdir, "bpm": round(bpm), "as_sung": True,
                   "checks": checks, "late": late, "left_out": left_out}
            with open(os.path.join(outdir, "analysis.json"), "w") as f:
                json.dump(out, f, indent=1)
            return out
        result = pipeline.transcribe_recording(take, "take", os.path.join(outdir, "hum2midi"))
    except (IndexError, ValueError, ZeroDivisionError) as e:
        print("hum2midi: %r" % e, file=sys.stderr)
        raise RuntimeError("I recorded %d seconds but found no melody in it. Try humming on “da”, a little louder." % round(seconds))
    case = result["case"]
    notes = [{"start": n["start"], "end": n["end"], "midi": int(n["pitch"])}
             for s in case["sentences"] for n in s["prediction"]]
    if len(notes) < 3:
        raise RuntimeError("I heard fewer than three notes. Try humming a little longer.")
    failed = {c["rule"] for c in result["checks"] if c["status"] == "fail"}
    steady = not any("pulse" in rule for rule in failed)
    measured = round(fold(60.0 / case["sourcePeriod"])) if steady else None
    suggested = measured or SUGGESTED
    alt = suggested + 8 if suggested + 8 <= 160 else suggested - 8
    key = case["key"]
    out = {"take": take, "key": "%s:%s" % (key["tonic"], key["mode"]), "notes": notes, "meter": case["meter"],
           "measured_bpm": measured, "suggested_bpm": suggested, "alt_bpm": alt, "beat_seconds": 60.0 / CLOCK,
           "checks": result["summary"], "outdir": outdir, "bpm": suggested}
    with open(os.path.join(outdir, "analysis.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


def write(analysis_path, bpm, out_mid):
    """The melody exactly as hum2midi placed it (bar 1 included), with the chosen tempo in the file."""
    a = json.load(open(analysis_path))
    beat = a["beat_seconds"]
    bar = a["meter"][0] * 4.0 / a["meter"][1]
    skip = int(a["notes"][0]["start"] / beat / bar) * bar  # whole empty bars before the first note
    events = [(n["start"] / beat - skip, n["end"] / beat - skip, n["midi"]) for n in a["notes"]]
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("track_name", name="Beluga melody", time=0))
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(float(bpm)), time=0))
    track.append(mido.MetaMessage("time_signature", numerator=a["meter"][0], denominator=a["meter"][1], time=0))
    track.append(mido.Message("program_change", program=0, time=0))  # piano
    msgs = []
    for s, e, p in events:
        msgs.append((int(round(s * PPQ)), mido.Message("note_on", note=p, velocity=90)))
        msgs.append((int(round(e * PPQ)) - 1, mido.Message("note_off", note=p, velocity=0)))
    msgs.sort(key=lambda m: (m[0], m[1].type == "note_on"))
    now = 0
    for t, m in msgs:
        track.append(m.copy(time=t - now))
        now = t
    track.append(mido.MetaMessage("end_of_track", time=PPQ))
    mid.save(out_mid)
    return {"midi": out_mid, "bpm": float(bpm), "notes": len(events)}


if __name__ == "__main__":
    cmd = sys.argv[1]
    try:
        if cmd == "analyze":
            try:
                print(json.dumps(analyze(*sys.argv[2:7])))
            finally:                                           # hum2midi's working copies of the take
                shutil.rmtree(os.path.join(sys.argv[3], "hum2midi"), ignore_errors=True)
        elif cmd == "write":
            print(json.dumps(write(sys.argv[2], sys.argv[3], sys.argv[4])))
        else:
            raise SystemExit("usage: analyze <take> <outdir> | write <analysis.json> <bpm> <out.mid>")
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)

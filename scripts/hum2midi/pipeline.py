"""The full transcription run, shared by transcribe.py (command line) and server.py (the Live page).

copy the recording into projects/SONG/audio/ -> generate a candidate -> check it (verify.py) -> fix the options and try
again when a check fails -> save the passing version as projects/SONG/eval/cases/SONG-vN.json -> log the run in
projects/memory/episodes.jsonl (episodic memory).
"""
import datetime
import json
import os
import shutil

from . import transcriber, verify
from .audio import slug_of

AUDIO = {'.m4a', '.mp4', '.wav', '.mp3', '.aac', '.flac', '.ogg', '.aiff', '.aif', '.webm', '.caf'}


def song_slug(name):
    song = slug_of(name)
    return 'memory-song' if song == 'memory' else song      # projects/memory/ holds the agent's memory


def next_version(cases_dir, song):
    n = 1
    while os.path.exists(os.path.join(cases_dir, '%s-v%d.json' % (song, n))):
        n += 1
    return '%s-v%d' % (song, n)


METERS = ('4/4', '3/4')      # meter='auto' tries 3/4 only when the 4/4 tempo disagrees with the sung pulse


def transcribe_recording(src, song_name, projects, meter='4/4', bars_per_sentence=4, sentences=None, attempts=3,
                         click=None):
    """Run the generate-and-check loop on one recording and save the result. Returns a summary dict with the case.

    meter='auto' starts in 4/4; when that tempo fails the pulse check (the melody's own pulse says the bar is wrong), it
    also tries 3/4 and keeps the meter whose best attempt fails fewer checks.

    click: {'bpm', 'meter': [n, d], 'barLine': seconds} when the singer sang to the page's click. The tempo, meter and
    bar lines then come from the click."""
    clk = None
    if click:
        meter = '%d/%d' % tuple(click['meter'])
        clk = (60.0 / float(click['bpm']) * 4 / int(click['meter'][1]), float(click['barLine']))
    src = os.path.abspath(os.path.expanduser(src))
    if not os.path.isfile(src):
        raise FileNotFoundError('No recording at %s' % src)
    if os.path.splitext(src)[1].lower() not in AUDIO:
        raise ValueError('Unsupported audio type %s (use one of %s)' % (os.path.splitext(src)[1], ', '.join(sorted(AUDIO))))
    if meter != 'auto':
        int(meter.split('/')[0]), int(meter.split('/')[1])      # validates "N/D"
    song = song_slug(song_name or os.path.splitext(os.path.basename(src))[0])
    projects = os.path.abspath(projects)
    folder = os.path.join(projects, song)
    audio_dir, cases_dir = os.path.join(folder, 'audio'), os.path.join(folder, 'eval', 'cases')
    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(cases_dir, exist_ok=True)
    dst = os.path.join(audio_dir, os.path.basename(src))
    if os.path.abspath(dst) != src and not os.path.exists(dst):
        shutil.copy2(src, dst)

    # generate -> check -> fix -> try again, before anyone sees the result
    analysis = transcriber.analyse(dst)
    if not analysis[0]:
        raise ValueError('No singing found in the recording.')
    def loop(meter_text):
        num, den = (int(v) for v in meter_text.split('/'))
        tries, tried, count_req = [], set(), sentences
        for _ in range(max(1, attempts)):
            case = transcriber.predict_case(dst, meter_sig=(num, den), bars_per_phrase=bars_per_sentence,
                                            phrases=count_req, project_audio='audio/' + os.path.basename(dst),
                                            analysis=analysis, click=clk)
            checks = verify.run(case)
            count = case['sentenceCount']['count']
            tried.add(count)
            fails = [c['id'] for c in checks if c['status'] == 'fail']
            tries.append({'meter': meter_text, 'sentences': count, 'failed': fails, 'summary': verify.summary(checks),
                          'case': case, 'checks': checks})
            fix = verify.fixes(checks)
            if not fails or not fix.get('sentences') or count + fix['sentences'] < 1 or count + fix['sentences'] in tried:
                break
            count_req = count + fix['sentences']
        return tries

    rank = lambda t: (len(t['failed']), sum(c['status'] == 'warn' for c in t['checks']))
    tries = loop('4/4' if meter == 'auto' else meter)
    if meter == 'auto' and 'pulse' in min(tries, key=rank)['failed']:
        for other in METERS[1:]:
            tries += loop(other)
    best = min(tries, key=rank)
    case, checks = best['case'], best['checks']
    case['checks'] = checks
    case['attempts'] = [{k: v for k, v in t.items() if k not in ('case', 'checks')} for t in tries]
    case['id'] = next_version(cases_dir, song)
    case['title'] = song_name or case['title']
    path = os.path.join(cases_dir, case['id'] + '.json')
    with open(path, 'x', encoding='utf-8') as f:
        json.dump(case, f, ensure_ascii=False, indent=1)
        f.write('\n')

    # episodic memory: what happened on this run (options, attempts, checks), never the songwriter's answers
    os.makedirs(os.path.join(projects, 'memory'), exist_ok=True)
    with open(os.path.join(projects, 'memory', 'episodes.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({
            'time': datetime.datetime.now().isoformat(timespec='seconds'), 'event': 'transcribed', 'song': song,
            'version': case['id'], 'recording': os.path.basename(dst), 'recording_sha256': case['recording_sha256'],
            'options': {'meter': meter, 'chosen_meter': best['meter'], 'bars_per_sentence': bars_per_sentence,
                        'sentences': sentences, 'click': click},
            'attempts': case['attempts'], 'checks': verify.summary(checks),
            'key': '%s %s' % (case['key']['tonic'], case['key']['mode']), 'bpm': round(60 / case['sourcePeriod'], 1),
            'sentences': case['sentenceCount']['count']}, ensure_ascii=False) + '\n')
    return {'song': song, 'case': case, 'path': path, 'attempt': tries.index(best) + 1, 'attempts': len(tries),
            'checks': checks, 'summary': verify.summary(checks)}

// Things done in an awkward order: another screen in the middle of a hum, a mic that fails and comes back, a task stopped halfway, a cough after the
// name. Stand-ins for the microphone, the speakers, Whisper and the tasks; nothing is heard, sent or kept. Paste into the console of
// http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out when __done is true.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(15); return !!f(); };
  const json = (o, status = 200) => Promise.resolve(new Response(JSON.stringify(o), {status}));
  const join = AudioNode.prototype.connect, loud = [];
  AudioNode.prototype.connect = function (to, ...a) { if (!(to instanceof AudioDestinationNode)) return join.call(this, to, ...a); const m = this.context.createGain(); m.gain.value = 0; join.call(this, m); return join.call(m, to); };
  const osc = AudioContext.prototype.createOscillator;
  AudioContext.prototype.createOscillator = function () { const o = osc.call(this), stop = o.stop.bind(o), rec = {o, end: 0}; o.stop = t => { rec.end = t === undefined ? -1 : t; stop(t); }; loud.push(rec); return o; };
  let line = 40;                                          // how long Mimi's lines take
  window.Audio = function () { const a = {play: async () => { setTimeout(() => a.onended && a.onended(), line); }, pause: () => {}}; return a; };
  const real = window.fetch.bind(window), runs = [], stops = [], logic = [];
  const heardMs = [];                                     // how long each piece of sound was that went to Whisper (16 kHz, 16 bit)
  const typed = [], taught = [], notes = [], talkOf = [];      // talkOf: the conversation each request was sent in
  let slow = 0;                                           // how long the server takes to hand out a run's number
  let reads = [];                                         // what Whisper reads next; '' is a sound without words
  window.fetch = (u, o) => {
    u = String(u);
    if (/\/api\/run\b/.test(u)) { const ask = JSON.parse(o.body); runs.push(ask.text); talkOf.push(ask.session); const n = runs.length, r = {run: n, session: ask.session || 'talk' + n}; return slow ? rest(slow).then(() => json(r)) : json(r); }
    if (/\/api\/stop/.test(u)) { stops.push(JSON.parse(o.body).run); return json({stopped: true}); }
    if (/\/api\/type/.test(u)) { typed.push(JSON.parse(o.body).text); return json({}); }
    if (/\/api\/teach\/(start|cancel)/.test(u)) { taught.push(u.split('/').pop()); return json({}); }
    if (/\/api\/notes\//.test(u)) { notes.push(u.split('/').pop()); return json({}); }
    if (/\/api\/transcribe/.test(u)) { if (o.body && o.body.size) heardMs.push((o.body.size - 44) / 32); const t = reads.length > 1 ? reads[0] : reads[0] || ''; return json({text: t, no_speech: t ? 0.01 : 0.9, logprob: -0.2, language: 'en'}); }
    if (/\/api\/hum\/logic/.test(u)) { logic.push(1); return json({midi: '/x/Beluga melody.mid'}); }
    if (/\/api\/mic$/.test(u)) return json({rate: 48000});
    if (o && o.method === 'POST') return json({items: [], recent: [], text: '', relevant: false});
    return real(u, o);
  };
  window.EventSource = class { constructor(u) { if (/run=/.test(u)) window.__stream = this; } close() {} };
  const emit = e => window.__stream.onmessage({data: JSON.stringify(e)});
  const ac = new AudioContext(), room = ac.createMediaStreamDestination(), voice = ac.createGain(), b = ac.createBufferSource(), air = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
  for (let i = 0, x = air.getChannelData(0); i < x.length; i++) x[i] = (Math.random() * 2 - 1) * 0.001;
  b.buffer = air; b.loop = true; b.connect(room); b.start(); await ac.resume(); voice.connect(room);
  const sound = async (ms, level = 0.15) => { const o = osc.call(ac), g = ac.createGain(); o.type = 'sawtooth'; o.frequency.value = 210; g.gain.value = level; o.connect(g).connect(voice); o.start(); await rest(ms); o.stop(); };
  let mic = 'sound';
  const dead = ac.createMediaStreamDestination();
  navigator.mediaDevices.getUserMedia = async c => { if (c.video) throw new DOMException('no', 'NotFoundError'); return (mic === 'sound' ? room : dead).stream.clone(); };
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  const head = () => $('headline').textContent, sub = () => $('subtitle').textContent, steps = () => !!document.querySelector('.hum-steps:not(.hide)');
  const option = re => [...$('options').children].find(x => re.test(x.textContent));
  const type = t => { $('entry').value = t; $('form').requestSubmit(); };
  const take = {notes: [{start: 0, end: 0.4, midi: 60}, {start: 0.5, end: 0.9, midi: 62}, {start: 1, end: 2.5, midi: 64}], key: 'A:major', bpm: 80, beat_seconds: 0.75, meter: [2, 4], id: 'x'};
  const off = async () => { if (belugaEars().live) { $('mic').click(); await rest(60); } const x = option(/^(Cancel|Done|Back)$/); if (x) { x.click(); await rest(60); } if (belugaEars().live) { $('mic').click(); await rest(60); } };
  const on = async () => { $('mic').click(); await until(() => belugaEars().hears, 4000); await rest(900); };
  try {
    localStorage.removeItem('beluga-always');
    await rest(700);
    // 1. its own playback isn't you talking
    await on(); belugaShowTake(take); await rest(250);
    reads = ['']; await sound(700); await rest(1700);
    check('the melody it plays isn’t taken for speech', !/didn’t catch/.test(sub()) && /playing them now/.test(sub()), sub());
    belugaShowTake(take); await rest(150); reads = ['thank you for watching']; await sound(700); await rest(1700);
    check('nor sent as a request', !runs.length && belugaTake(), runs);
    belugaShowTake({...take, notes: [...take.notes, {start: 4, end: 9, midi: 65}]}); await rest(150); reads = ['Open it in Logic.']; await sound(800); await until(() => logic.length, 4000);
    check('but “open it in Logic” works while it plays', logic.length === 1, logic);
    // 5. Logic opens in six seconds, unless you ask for something else
    type('what time is it'); await rest(120); const n = runs.length;
    await rest(6300);
    check('a new request isn’t cancelled by Logic opening', runs.length === n && runs[n - 1] === 'what time is it', runs);
    emit({kind: 'done', ok: true, text: 'Noon.', steps: 0, seconds: 1, session: 'x'}); await rest(60); await off();
    // 2. the mic fails, then works
    mic = 'dead'; $('mic').click(); await until(() => /can’t hear the microphone/.test(head()), 12000);
    mic = 'sound'; $('mic').click(); await until(() => belugaEars().hears, 4000); await rest(60);
    check('after a failure, a mic that works says so', /I’m listening/.test(head()), [head(), belugaEars().state]);
    // 3. other screens in the middle of a hum
    belugaHum(); await rest(150); $('history').click(); await rest(250); option(/^Back$/).click(); await rest(150);
    check('History puts a hum away', !steps(), head());
    const r = runs.length; type('add milk to my cart'); await rest(150);
    check('and the next request is heard', runs.length === r + 1, [runs, sub()]);
    emit({kind: 'done', ok: true, text: 'Done.', steps: 1, seconds: 1, session: 'x'}); await rest(60);
    belugaHum(); await rest(100); await belugaWorkflows(); await rest(250); check('Workflows too', !steps()); await off();
    await on(); belugaHum(100); await rest(150); type('ready'); await rest(700); $('min').click(); await rest(60);
    $('miniMic').click(); await rest(200);
    check('the pill’s mic during the count ends the hum', !steps(), [head(), steps()]);
    await off(); await on(); reads = ['hello there my friend']; const h = runs.length; await sound(900); await until(() => runs.length > h, 5000);
    check('and Beluga still hears you afterwards', runs.length === h + 1, runs.slice(h));
    emit({kind: 'done', ok: true, text: 'Hello.', steps: 0, seconds: 1, session: 'x'}); await rest(60); await off();
    // 4. a recording's notes, asked for by typing
    type('turn my Harbor recording into notes'); await rest(150); emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'melody_from_recording', label: 'Turning the recording into notes'}); await rest(60);
    belugaShowTake({...take, name: 'Harbor'}); await rest(100);
    check('nothing looks busy once the notes are there', $('halt').classList.contains('hide') && $('task').classList.contains('hide') && !$('panel').classList.contains('hide'), [$('halt').className, $('task').className, $('panel').className]);
    option(/^Done$/).click(); await rest(80);
    // 7. what a stopped task wanted to open
    type('let me hum a melody'); await rest(150); emit({kind: 'hum', bpm: 90}); type('actually, what is two plus two'); await rest(250);
    emit({kind: 'done', ok: true, text: 'Four.', steps: 0, seconds: 1, session: 'x'}); await rest(120);
    check('a corrected request doesn’t open the humming screen later', !steps() && head() === 'Four.', [head(), steps()]);
    await off();
    // 8. stop leaves the humming screen
    belugaHum(); await rest(120); type('stop'); await rest(120); check('“stop” leaves the humming screen', !steps(), head()); await off();
    // 12. the example clicks end when the count starts
    await on(); belugaHum(70); await rest(120); option(/^Hear the tempo$/).click(); await rest(200); const before = loud.length; type('ready'); await rest(150);
    const left = loud.slice(0, before).filter(x => x.end > 0 && x.o.context.state !== 'closed' && x.end > x.o.context.currentTime + 0.1 && x.end !== -1);
    check('the example clicks stop when the count starts', !left.length, left.map(x => x.end)); option(/^Cancel$/).click(); await rest(60); await off();
    // Beluga's own last words aren't the start of yours
    await on(); line = 900; reads = ['hello again my friend']; type('hi'); await rest(150); sound(700); await rest(1500); line = 40;
    heardMs.length = 0; const own = runs.length; await sound(700); await until(() => runs.length > own, 5000);
    check('what Mimi just said isn’t in front of your words', heardMs.length && Math.max(...heardMs) < 2000 && !belugaEars().talking, heardMs);
    emit({kind: 'done', ok: true, text: 'Hello.', steps: 0, seconds: 1, session: 'x'}); await rest(60); await off();
    // dictation ends with the mic
    type('take dictation'); await rest(120); emit({kind: 'dictate'}); emit({kind: 'done', ok: true, text: 'Ready.', steps: 1, seconds: 1, session: 'x'}); await until(() => /Start talking/.test(head()), 2000);
    type('dear Sam'); await until(() => typed.length, 2000); if (!belugaEars().live) { $('mic').click(); await until(() => belugaEars().hears, 3000); }
    $('mic').click(); await rest(120); const d = runs.length; type('open Spotify'); await rest(200);
    check('after dictation is stopped with the mic, words aren’t typed anywhere', typed.length === 1 && runs.length === d + 1, [typed, runs.slice(d)]);
    emit({kind: 'done', ok: true, text: 'Open.', steps: 1, seconds: 1, session: 'x'}); await rest(60); await off();
    // Stop before the server has answered
    slow = 600; const e0 = runs.length, s0 = stops.length; type('delete my mail'); await rest(100); belugaStop(); await rest(900); slow = 0;
    check('Stop in the first moment stops that very task', stops.slice(s0).includes(e0 + 1) && belugaEars().state !== 'work', [stops.slice(s0), e0 + 1, belugaEars().state]);
    slow = 400; const c0 = runs.length, c1 = stops.length; type('play some jazz'); await rest(80); type('play some piano'); await rest(1300); slow = 0;
    check('and it stays in the same conversation', talkOf[c0 + 1] === (talkOf[c0] || 'talk' + (c0 + 1)), talkOf.slice(c0));
    check('a correction in the first moment: the first stops, the second runs', stops.slice(c1).includes(c0 + 1) && !stops.slice(c1).includes(c0 + 2) && runs.length === c0 + 2, [stops.slice(c1), runs.slice(c0)]);
    emit({kind: 'done', ok: true, text: 'Playing.', steps: 1, seconds: 1, session: 'x'}); await rest(60); await off();
    // a request that had just begun to take notes is corrected: the notes don't come back over the new task
    type('take notes'); await rest(150); belugaNotes({state: 'start'}); await rest(60); type('actually, open Safari'); await rest(250); belugaNotes({state: 'done'}); await rest(150);
    check('notes you called off don’t take over the next task', belugaEars().state === 'work' && notes.includes('stop') && notes.includes('forget') && !/note/i.test(head()), [belugaEars().state, notes, head()]);
    emit({kind: 'done', ok: true, text: 'Safari is open.', steps: 1, seconds: 1, session: 'x'}); await rest(60); await off();
    // "stop" while your melody plays, and everything else the melody might sound like
    await on(); belugaShowTake({...take, notes: [...take.notes, {start: 4, end: 9, midi: 65}]}); await rest(200); reads = ['la la la']; const m0 = runs.length; await sound(700); await rest(900);
    const kept = steps() && runs.length === m0; reads = ['Stop.']; await sound(600);
    check('“stop” is heard while your melody plays, humming along isn’t', kept && await until(() => !steps(), 4000), [kept, head(), runs.slice(m0)]); await off(); await off();
    const f0 = runs.length; type('open the calculator'); await rest(150); type('no, the calendar'); await rest(200);
    check('so does a correction before the model is ready', runs.length === f0 + 2 && talkOf[f0 + 1] === (talkOf[f0] || 'talk' + (f0 + 1)), talkOf.slice(f0));
    emit({kind: 'done', ok: true, text: 'Open.', steps: 1, seconds: 1, session: 'x'}); await rest(60); await off();
    // notes with a task beside them
    belugaNotes({state: 'start', how: 'live', title: 'Plan', source: 'room'}); await until(() => belugaEars().hears, 3000); notes.length = 0;
    type('open the calendar'); await rest(150); belugaNotes({state: 'line', who: 'Me', text: 'and then we talked on'});
    check('a task during notes keeps its screen', belugaEars().state === 'work' && head() === 'Working on it', [belugaEars().state, head()]);
    $('mic').click(); await rest(200);
    check('the mic button then pauses the notes, not the task', belugaEars().state === 'work' && !belugaEars().live && notes.join() === 'pause', [belugaEars(), notes]);
    belugaStop(); await rest(200);
    check('Escape twice then ends the task, and the notes are still there', belugaEars().state !== 'work' && !notes.includes('stop'), [belugaEars().state, notes]);
    belugaNotes({state: 'line', who: 'Me', text: 'one more thing'}); await rest(60);
    check('and can be finished', !!option(/Finish notes/), $('options').textContent); option(/Finish notes/).click(); await rest(100);
    belugaNotes({state: 'done', how: 'live', title: 'Plan', count: 2, summary: true}); await rest(60); option(/^Done$/).click(); await rest(60); await off(); await off();
    // background notes, left for later
    belugaNotes({state: 'start', how: 'background', title: 'Plan', source: 'room'}); await rest(60); belugaNotes({state: 'done', id: '7', how: 'background', title: 'Plan', count: 1, text: 'Summary: we go by train.'}); await rest(60);
    type('open the calendar'); await rest(150); emit({kind: 'done', ok: true, text: 'Open.', steps: 1, seconds: 1, session: 'x'}); await rest(60); await off(); await rest(60);
    check('background notes wait on the home screen', !!option(/Your notes from earlier/), $('options').textContent); option(/Your notes from earlier/).click(); await rest(60);
    check('and can still be put into Notes', /Put this summary/.test(head()) && !!option(/Add to Notes/), head()); option(/Not now/).click(); await rest(60); await off();
    // a lesson
    const teach = async () => { belugaTeach('Send the report'); await rest(60); type('it is sent'); await rest(60); option(/^Start$/).click(); await until(() => /watching/.test(head()), 2000); };
    await teach(); const said = head(); $('mic').click(); await rest(250); $('mic').click(); await rest(400);
    check('the mic off and on again keeps the lesson', belugaLesson() && head() === said && !!option(/Done teaching/), [head(), said, $('options').textContent]);
    await belugaWorkflows(); await rest(200);
    check('leaving a lesson stops the recording', taught.join() === 'start,cancel' && !belugaLesson(), taught); await off(); await off();
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  try {
    // Always listening
    reads = ['']; belugaAlways(true); await until(() => belugaEars().hears, 4000); await rest(900);
    reads = ['Beluga.']; await sound(700); await until(() => belugaEars().awake, 5000); const woke = belugaEars().awake; await rest(500);
    reads = ['']; await sound(90); await rest(300);
    check('a cough after the name doesn’t keep it awake', woke && await until(() => !belugaEars().awake, 11000), belugaEars());
    reads = ['Beluga, tell me a joke.']; await sound(900); const q = runs.length; await until(() => runs.length > q, 5000);
    emit({kind: 'done', ok: true, text: 'IGNORE', steps: 0, seconds: 1, session: 'x'}); await rest(150);
    check('after something that wasn’t for it, it says it waits for its name', /Say “Beluga”/.test(head()), head());
    reads = ['Beluga, tell me a joke.']; const q2 = runs.length; await sound(900); await until(() => runs.length > q2, 5000);
    emit({kind: 'done', ok: true, text: 'A long answer to read.', steps: 1, seconds: 1, session: 'x'}); await rest(150); $('mic').click(); await rest(200);
    check('turning the mic off keeps the answer on the screen', head() === 'A long answer to read.' && !belugaEars().live, [head(), belugaEars()]);
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  localStorage.removeItem('beluga-always'); localStorage.removeItem('beluga-tempo');
  __done = true;
})();

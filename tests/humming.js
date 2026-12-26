// Humming in the panel, with a synthetic singer in place of the microphone: the four steps and what is said at each, a take sung to the click, the
// notes hum2midi finds in it, and greetings. Stops before Logic. Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out when
// __done is true. Beluga keeps the test take in its music folder, like any other. Nothing is heard.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(15); return !!f(); };
  const option = t => [...$('options').children].find(b => b.textContent === t);
  const type = t => { $('entry').value = t; $('form').requestSubmit(); };
  const join = AudioNode.prototype.connect;                  // silent: what would go to the speakers goes nowhere
  AudioNode.prototype.connect = function (to, ...a) {
    if (!(to instanceof AudioDestinationNode)) return join.call(this, to, ...a);
    const mute = this.context.createGain(); mute.gain.value = 0; join.call(this, mute); return join.call(mute, to);
  };
  try {
    const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), room = ac.createBufferSource(), hiss = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate), air = hiss.getChannelData(0);
    await ac.resume();
    for (let i = 0; i < air.length; i++) air[i] = (Math.random() * 2 - 1) * 0.0008;
    room.buffer = hiss; room.loop = true; room.connect(mic); room.start();
    navigator.mediaDevices.getUserMedia = async () => mic.stream.clone();
    window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
    const sing = (midi, at, len) => {
      const o = ac.createOscillator(), o2 = ac.createOscillator(), g = ac.createGain(), g2 = ac.createGain(), f = 440 * Math.pow(2, (midi - 69) / 12);
      o.frequency.value = f; o2.frequency.value = 2 * f; g2.gain.value = 0.3;
      g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(0.09, at + 0.03); g.gain.setValueAtTime(0.09, at + len - 0.1); g.gain.linearRampToValueAtTime(0, at + len - 0.05);
      o.connect(g); o2.connect(g2).connect(g); g.connect(mic); [o, o2].forEach(x => { x.start(at); x.stop(at + len); });
    };
    const head = () => $('headline').textContent, sub = () => $('subtitle').textContent, now = () => (document.querySelector('.hum-steps:not(.hide) .now span') || {}).textContent || '';
    // ---- what it understands
    const H = belugaHumHeard, cases = [['100 BPM, start on C', 100, 60], ['Start on B flat at 90 beats per minute.', 90, 58], ['Give me a tempo of 120 and start with an F sharp', 120, 66], ['80', 80, null], ['G.', 0, 67], ['See.', 0, 60], ['a C', 0, 60],
      ['slow, starting on A', 50, 57], ['100 BPM，从 C 开始', 100, 60], ['从降B开始，九十', 90, 58], ['快一点', 110, null], ['I want a fast one', 110, null], ['what is the weather', 0, null], ['start on C4', 0, 60], ['E', 0, 64], ['Eb', 0, 63], ['Seventy.', 70, null], ['seventy two', 72, null], ['a hundred and twenty please', 120, null], ['七十', 70, null], ['一百二', 120, null], ['一百零五', 105, null], ['九十五拍', 95, null], ['with a slow tempo', 50, null], ['70 on a piano', 70, null], ['start a new one', 0, null], ['one or two', 0, null], ['can you tap the tempo', 0, null], ['Ready.', 0, null], ['a big cat', 0, null], ['Be ready to go', 0, null],
      ['Slow.', 50, null], ['Medium.', 80, null], ['Fast.', 110, null], ['So...', 50, null], ['中速', 80, null], ['慢', 50, null], ['Slower.', 50, null], ['That’s too fast', 50, null], ['太慢了', 110, null], ['So what is next', 0, null]];
    const wrong = cases.filter(([w, b, n]) => H(w).bpm !== b || H(w).note !== n).map(([w]) => [w, H(w)]);
    check('it understands a tempo and a first note, said in many ways', !wrong.length, wrong);
    check('"you pick", "ready" and "tap the tempo" too', ['You pick.', 'I don’t care', '随便', '你定吧', 'whatever works'].every(w => H(w).pick) && ['Ready.', 'OK, I’m ready', 'start', '开始', '准备好了', 'Go ahead', 'I’m ready to hum', '开始哼', '开始录音', '可以开始了', '快点开始'].every(w => H(w).go) && ['Tap the tempo.', 'can you play the beat', 'let me hear the click', '打一下拍子'].every(w => H(w).play) &&
      !['I already went to the store', 'la la la', 'go to the store', '还没开始'].some(w => H(w).go), ['You pick.', 'Ready.', 'Tap the tempo.', 'go to the store'].map(w => H(w)));
    // ---- the steps
    belugaHum();
    await until(() => option('You pick'), 3000);
    check('it asks for the tempo, step 1 of 4', /What tempo/.test(head()) && /Pick a tempo/.test(now()) && document.querySelectorAll('.hum-steps li').length === 4, [head(), now()]);
    type('la la la'); await rest(150);
    check('anything else gets a hint, not silence', /I need a tempo first/.test(sub()), sub());
    type('can you hear me?'); await rest(150);
    check('"can you hear me?" is answered, and the step stays', /^Yes, I can hear you!/.test(sub()) && /Pick a tempo/.test(now()), sub());
    let tones = 0;
    const osc = AudioContext.prototype.createOscillator;
    AudioContext.prototype.createOscillator = function () { const o = osc.call(this); if (this !== ac) setTimeout(() => { if (o.type === 'triangle') tones++; }, 0); return o; };
    type('you pick'); await rest(150);
    check('“you pick” is slow, in 2/4', /^(70|\d+) BPM in 2\/4, starting on C\./.test(sub()), sub());
    type('change the tempo'); await rest(150);
    check('it can be changed by voice, and the screen says how', /What tempo/.test(head()) && /Say slow, medium, fast/.test(sub()), [head(), sub()]);
    type('Fast.'); await rest(150);
    const quick = sub(); type('too fast'); await rest(150);
    check('“fast” picks it, “too fast” slows it down', /^110 BPM/.test(quick) && /^102 BPM/.test(sub()), [quick, sub()]);
    type('medium'); await rest(150);
    check('“medium” picks it', /^80 BPM/.test(sub()), sub());
    type('100'); await rest(150);
    check('then it says what to do: say ready', /Say “ready”/.test(head()) && /100 BPM in 2\/4/.test(sub()) && /not recording yet/.test(sub()) && /Say “ready”/.test(now()), [head(), sub(), now()]);
    check('one button plays the tempo', !!option('Hear the tempo') && !option('Tap the tempo') && !option('Hear the click'), [...$('options').children].map(b => b.textContent));
    type('tap the tempo'); await rest(150);
    check('"tap the tempo" plays it', /This is 100 BPM/.test(sub()), sub());
    type('hmm hmm'); await rest(150);
    check('humming too early gets told so', /not recording yet/.test(sub()), sub());
    const tune = [57, 59, 61, 62, 64, 64, 61, 57], spb = 0.6, counted = [];
    type('ready'); await rest(60);
    check('it gets ready and says which note it plays', /Get ready/.test(head()) && /Here’s your C/.test(sub()), [head(), sub()]);
    await until(() => { const h = head(); if (/^[1-4]$/.test(h) && counted[counted.length - 1] !== h) { counted.push(h); if (h === '1') __out.push((/Don’t hum yet/.test(sub()) ? 'PASS ' : 'FAIL ') + 'while it counts it says not to hum yet'); } return h === 'Hum now!'; }, 12000);
    check('then four counted clicks, then “Hum now!”', counted.join('') === '1234' && /Hum along/.test(now()), [counted, now()]);
    const t0 = ac.currentTime + 0.02, late = [0.04, -0.01, 0.06, 0.02, 0, 0.05, 0.03, 0.06], long = [1, 0.5, 0.9, 0.6, 1, 0.8, 0.5, 1];
    tune.forEach((m, i) => sing(m, t0 + i * spb + late[i], spb * long[i]));
    check('you can finish by hand', !!option('I’m done'));
    check('one starting note was played, a C', tones === 1, tones);
    check('the big button is the square, for “I’m done”', $('mic').innerHTML.includes('#square') && /Click when you’re done/.test($('micSays').textContent), $('micSays').textContent);
    const sung = performance.now();
    await until(() => /Writing down/.test(head()), 15000);
    const gone = (performance.now() - sung) / 1000;
    check('or it stops by itself a few seconds after you do', gone > tune.length * spb + 1 && gone < tune.length * spb + 5.5, gone);
    await until(() => option('Open in Logic') || option('Hum again'), 60000);
    const got = belugaTake();
    check('it hears every note', head() === 'I heard 8 notes' && /at 100 BPM/.test(sub()) && /Check the notes/.test(now()), [head(), sub(), now()]);
    check('the right ones', got && got.notes.map(n => n.midi).join() === tune.join(), got && got.notes);
    const off = got ? got.notes.map((n, i) => n.start - got.notes[0].start - i * spb - late[i] + late[0]) : [9], lengths = got ? got.notes.map(n => n.end - n.start) : [];
    check('each where it was sung, not moved to the beat', Math.max(...off.map(Math.abs)) < 0.045, off);
    check('and as long as it was sung', lengths.every((d, i) => Math.abs(d - (spb * long[i] - 0.08)) < 0.1) && Math.max(...lengths) - Math.min(...lengths) > 0.15, lengths);
    check('it offers Logic, playing it again, or another take', option('Open in Logic') && option('Play it again') && option('Hum again'));
    type('can you hear me'); await rest(150);
    check('"can you hear me?" is answered here too, and the notes stay', /^Yes, I can hear you!/.test(sub()) && belugaTake() === got && option('Open in Logic'), [sub(), head()]);
    // ---- something else, said while the notes are on screen: it's sent, and they come back if it wasn't for Beluga
    const asked = [], real = window.fetch, ES = window.EventSource;
    let stream = null;
    window.fetch = (u, o) => (String(u).startsWith('/api/run') ? (asked.push(JSON.parse(o.body).text), Promise.resolve(new Response(JSON.stringify({run: 1}), {status: 200}))) : real(u, o));
    window.EventSource = function () { stream = this; this.close = () => {}; };
    type('what is on my calendar'); await until(() => stream && stream.onmessage, 3000);
    check('another request isn’t swallowed', asked.join() === 'what is on my calendar' && !belugaTake(), asked);
    stream.onmessage({data: JSON.stringify({kind: 'done', ok: true, text: 'IGNORE', steps: 0, seconds: 1, session: 'x'})}); await rest(150);
    check('and the notes come back if it wasn’t meant for Beluga', belugaTake() === got && !!option('Open in Logic'), head());
    window.fetch = real; window.EventSource = ES;
    option('Hum again').click(); await rest(200);
    check('another take keeps the tempo', /100 BPM in 2\/4/.test(sub()), sub());
    type('start on B flat in 4/4'); await rest(150);
    check('a note and another meter can be said', /100 BPM in 4\/4, starting on B♭/.test(sub()) && option('Hear the B♭'), sub());
    type('2/4'); await rest(100);
    option('Cancel').click(); await rest(150);
    check('the steps go away with it', !now());
    // ---- greetings anywhere
    type('Can you hear me?'); await rest(150);
    check('“Can you hear me?” gets “Yes, I can hear you!”', head() === 'Yes, I can hear you!' && asked.length === 1, head());
    type('你好'); await rest(150);
    check('a hello gets one back', /Hi! I’m here\./.test(head()), head());
    belugaShowTake({...got, name: 'Harbor', bpm: 100}); await rest(100);
    check('a recording shows its name and where the file is, without the humming steps', /From Harbor, saved in Music/.test(sub()) && !now() && !option('Hum again'), [sub(), now()]);
    option('Done').click();
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

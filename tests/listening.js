// The mic and the task are two things: the mic stays on until it's clicked off, turning it off leaves the task alone, and while Beluga works
// only an instruction about the task interrupts it. Recorded speech stands in for the microphone, and a made-up task for a real one.
// Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app), with the clips heard-chat, heard-change, heard-lunch,
// heard-stop, heard-scissors, heard-enough and heard-ask in Beluga's library folder _test. Read the result from __out once __done is true. /api/relevant is answered here too, as the
// chosen backend answers it in tests/heard.py, so nothing is sent anywhere.
localStorage.removeItem('beluga-always');
window.__out = []; window.__done = false; window.__runs = []; window.__stops = 0; window.__asked = []; window.__reads = 0;
const realFetch = window.fetch.bind(window), json = o => Promise.resolve(new Response(JSON.stringify(o), {status: 200}));
window.fetch = (u, o) => {
  u = String(u);
  if (u.startsWith('/api/run')) { __runs.push(JSON.parse(o.body).text); return json({run: __runs.length}); }
  if (u.startsWith('/api/stop')) { __stops++; window.__tidy = JSON.parse(o.body).tidy; return json({stopped: true}); }
  if (u.startsWith('/api/workflows/share')) return new Promise(r => setTimeout(() => r(new Response(JSON.stringify({error: 'test'}), {status: 409})), 5200));
  if (u.startsWith('/api/progress')) return json({text: 'Taking out personal details', part: 0.4});
  if (u.startsWith('/api/relevant')) { const t = JSON.parse(o.body).text; __asked.push(t); return json({relevant: /two|instead/i.test(t)}); }
  if (u.startsWith('/api/transcribe?')) window.__reads = (window.__reads || 0) + 1;
  return realFetch(u, o);
};
window.EventSource = class { constructor(u) { this.u = u; window.__stream = this; } close() { this.closed = true; } };
const emit = e => __stream.onmessage({data: JSON.stringify(e)});
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  try {
    const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), out = ac.createGain(), clips = {}, $ = id => document.getElementById(id);
    await ac.resume();
    out.connect(mic);
    let opened = 0;
    navigator.mediaDevices.getUserMedia = async () => { opened++; return mic.stream.clone(); };
    for (const n of ['heard-chat', 'heard-change', 'heard-lunch', 'heard-stop', 'heard-scissors', 'heard-enough', 'heard-ask']) clips[n] = await ac.decodeAudioData(await (await realFetch('library/_test/' + n + '.wav')).arrayBuffer());
    const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await new Promise(r => setTimeout(r, 40)); return !!f(); };
    const rest = ms => new Promise(r => setTimeout(r, ms));
    const say = async (name, loud = 1) => { const s = ac.createBufferSource(), g = ac.createGain(); g.gain.value = loud; s.buffer = clips[name]; s.connect(g).connect(out); s.start(); await rest(clips[name].duration * 1000); };
    const room = ac.createBufferSource(), hiss = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate), air = hiss.getChannelData(0);     // a quiet room is never digital silence
    for (let i = 0; i < air.length; i++) air[i] = (Math.random() * 2 - 1) * 0.0006;
    room.buffer = hiss; room.loop = true; room.connect(out); room.start();
    const work = async () => {                     // a task is running, with its first step done
      const n = __runs.length;
      $('entry').value = 'Add oat milk and bananas to my cart';
      $('form').requestSubmit();
      await until(() => __runs.length > n && window.__stream && __stream.u.endsWith('run=' + __runs.length), 4000);
      emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Chrome'});
      await until(() => belugaEars().state === 'work', 1000);
    };
    const finish = () => emit({kind: 'done', ok: true, text: 'Both are in your cart.', steps: 4, seconds: 9, session: 'x'});

    // a Mac whose input volume is low: the same words at a thirtieth of the loudness
    $('mic').click();
    await until(() => belugaEars().hears, 4000);
    await rest(900);
    const seenWhile = async (name, loud) => {            // what is on screen while the sentence is still being said
      const seen = [], from = performance.now(), look = setInterval(() => { const c = belugaEars().caption || ''; if (c && c !== (seen[seen.length - 1] || [])[1]) seen.push([Math.round(performance.now() - from), c]); }, 40);
      await say(name, loud);
      clearInterval(look);
      return seen;
    };
    for (const loud of [0.1, 0.033]) {
      const n = __runs.length, seen = await seenWhile('heard-ask', loud);
      check('its words appear while you are still talking, at ' + loud, seen.length >= 1, seen);
      __out.push('     ' + JSON.stringify(seen) + ' of ' + Math.round(clips['heard-ask'].duration * 1000) + ' ms');
      await until(() => __runs.length > n, 9000);
      check('a voice at ' + loud + ' of the loudness is heard, first word included', __runs.length === n + 1 && /^open notes/i.test(__runs[n]), __runs.slice(n));
      await until(() => window.__stream && __stream.u.endsWith('run=' + __runs.length), 2000);
      emit({kind: 'done', ok: true, text: 'Done.', steps: 1, seconds: 2, session: 'x'});
      await rest(2500);
    }
    check('while it\'s on, the button is a stop square, on pink', $('mic').innerHTML.includes('#square') && $('mic').classList.contains('live') && !document.getElementById('micoff'));
    const was = opened;
    out.disconnect(mic);
    check('a microphone that falls silent is opened again', await until(() => opened > was, 8000), opened - was);
    out.connect(mic);
    await rest(1500);
    const n = __runs.length;
    await say('heard-ask', 0.1);
    await until(() => __runs.length > n, 9000);
    check('and it hears you again', __runs.length === n + 1, __runs.slice(n));
    $('mic').click();
    await rest(400);
    if (belugaEars().state !== 'idle') { $('halt').click(); await rest(400); }

    for (const always of [false, true]) {
      const mode = always ? 'Always listening' : 'Tap to talk';
      if (always) window.belugaAlways(true); else $('mic').click();
      await until(() => belugaEars().hears, 4000);
      await rest(600);
      await work();
      check(mode + ': the mic stays on when a task starts', belugaEars().live);
      let runs = __runs.length;
      await say('heard-lunch');
      await rest(4500);
      check(mode + ': people chatting don\'t interrupt it', __runs.length === runs && belugaEars().state === 'work', [__runs, __asked]);
      let pill = '';
      const look = setInterval(() => { if (/“/.test($('miniText').textContent)) pill = $('miniText').textContent; }, 40);
      await say('heard-change');
      await until(() => __runs.length > runs, 9000);
      clearInterval(look);
      if (!always) check(mode + ': the pill shows what you say meanwhile', /[a-z]/i.test(pill), pill);
      check(mode + ': an instruction about the task does', __runs.length === runs + 1 && /two/i.test(__runs[runs]), [__runs.slice(runs), __asked]);
      await until(() => __stream.u.endsWith('run=' + __runs.length), 2000);
      emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'click', label: 'Clicking'});
      finish();
      await rest(300);
      check(mode + ': the mic is still on after the result', belugaEars().live && belugaEars().state === 'done', belugaEars());
      await work();
      runs = __runs.length;
      const stops = __stops;
      const asked = performance.now();
      await say('heard-stop');
      await until(() => __stops > stops, 9000);
      __out.push('     stopped ' + Math.round(performance.now() - asked) + ' ms after the word began');
      check(mode + ': saying stop stops it', __stops > stops && __runs.length === runs, [__stops, __runs.slice(runs)]);
      await rest(300);
    }
    window.belugaAlways(false);
    await rest(300);
    $('mic').click();
    await until(() => belugaEars().hears, 4000);
    await work();
    const pink = el => { const c = getComputedStyle(el).backgroundImage.match(/rgb\((\d+), (\d+), (\d+)\)/); return !!c && +c[1] > 220 && +c[2] < 190 && +c[3] < 215; };
    check('while the mic is on, its button is pink on the pill and in the panel', pink($('miniMic')) && pink($('mic')) && !$('compact').classList.contains('hide'), [getComputedStyle($('miniMic')).backgroundImage, $('compact').className]);
    let stops = __stops;
    $('mic').click();
    await rest(300);
    check('and blue once it is off', !pink($('miniMic')) && !pink($('mic')), getComputedStyle($('miniMic')).backgroundImage);
    check('turning the mic off leaves the task running', !belugaEars().live && belugaEars().state === 'work' && __stops === stops, [belugaEars(), __stops - stops]);
    $('miniMic').click();
    await until(() => belugaEars().hears, 4000);
    check('the pill can turn it on again meanwhile', belugaEars().live && belugaEars().state === 'work');
    $('miniStop').click();
    await rest(400);
    check('the Stop button ends the task and leaves the mic on', __stops === stops + 1 && belugaEars().live && belugaEars().state === 'done', [belugaEars(), __stops - stops]);
    $('mic').click();
    await rest(300);
    check('the mic turns off when you say so', !belugaEars().live);
    // a game: your hand and voice, and "let's stop" ends it
    await work();
    emit({kind: 'step', n: 2, tool: 'game_round', label: 'Rock, paper, scissors…'});
    $('mic').click();
    await until(() => belugaEars().hears, 4000);
    await rest(400);
    stops = __stops;
    await say('heard-scissors');
    await rest(4500);
    check('in the game, calling out a hand changes nothing', belugaEars().state === 'work' && __stops === stops, [__stops - stops, __runs]);
    await say('heard-enough');
    await until(() => __stops > stops, 9000);
    await rest(300);
    check('"okay, let\'s stop" ends it and says the camera is off', __stops === stops + 1 && __tidy && /camera off/.test($('headline').textContent), [__stops - stops, $('headline').textContent]);
    check('and the mic is still on', belugaEars().live);
    $('mic').click();
    await rest(300);
    check('using your mouse means nothing to a task', typeof window.belugaUserTookOver === 'undefined');
    await work();
    check('the pill says the step it\'s on, with a bar', /Opening Chrome/.test($('miniText').textContent) && parseInt(document.querySelector('.mini-bar i').style.width) > 5, $('miniText').textContent);
    $('miniStop').click();
    await rest(400);
    belugaWorkflows();
    const back = () => document.querySelector('.go-back'), shown = () => !back().classList.contains('hide');
    await until(() => document.querySelector('.flow'), 4000);
    check('Workflows has a Back button', shown());
    [...document.querySelectorAll('.flow button')].find(b => b.textContent === 'Edit').click();
    await rest(200);
    check('so does editing one', shown() && document.querySelector('.flows textarea'));
    back().click();
    await until(() => document.querySelector('.flow'), 4000);
    const taught = [...document.querySelectorAll('.flow')].find(f => /You taught|You saved/.test(f.textContent)), opt = t => [...$('options').children].find(b => b.textContent === t);
    if (taught) {
      taught.querySelector('button').click();
      await rest(200);
      opt('Share').click();
      await rest(200);
      check('Share says first what it takes out', /remove your personal details/.test($('panel').innerText) && shown());
      opt('Make the copy').click();
      const box = $('loading'), seen = () => !box.classList.contains('hide');
      await rest(250);
      const early = seen();
      await rest(600);
      check('a wait over half a second shows it\'s loading', !early && seen() && !box.classList.contains('long'), [early, seen()]);
      await rest(3000);
      check('over 3 seconds, a bar with the step in words', box.classList.contains('long') && /Taking out personal details/.test(box.innerText) && parseInt(box.querySelector('.load-bar i').style.width) === 40, box.outerHTML);
      await until(() => !seen(), 4000);
      check('and it goes away when it\'s done', !seen());
      back() && shown() ? back().click() : opt('Back').click();
      await rest(200);
      back().click();
      await until(() => document.querySelector('.flow'), 4000);
    }
    check('Back leads to the list', document.querySelector('.flow') && shown());
    back().click();
    await rest(300);
    check('and then home, where there is none', !shown() && $('headline').textContent === 'What can I do for you?', $('headline').textContent);
    check('nothing on the home screen mixes two languages', !/[\u3400-\u9fff]/.test(document.getElementById('panel').innerText), document.getElementById('panel').innerText);
    // a Mac that works hard: its fan is always louder than the old limit for silence
    const fan = ac.createBufferSource(), blow = ac.createGain();
    blow.gain.value = 32; fan.buffer = hiss; fan.loop = true; fan.connect(blow).connect(out); fan.start();
    if (!belugaEars().live) $('mic').click();
    await until(() => belugaEars().hears, 4000);
    await rest(1500);
    const readBefore = __reads;
    await rest(5000);
    check('a fan alone is never read as words', __reads === readBefore, [readBefore, __reads]);
    const inNoise = __runs.length, spoken = performance.now();
    await say('heard-ask', 1.6);
    check('beside a loud fan a sentence still ends when you stop talking', await until(() => __runs.length > inNoise, 7000), [Math.round(performance.now() - spoken), belugaEars()]);
    fan.stop();
    finish();
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

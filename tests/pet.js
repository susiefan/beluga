// The minimized view: a little beluga, and what each of its looks says. Stand-ins for the tasks; nothing is heard, sent or kept. Paste into the console of
// http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out when __done is true. belugaPetLook(name) leaves one look on screen.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms)), box = e => e.getBoundingClientRect();
  const json = o => Promise.resolve(new Response(JSON.stringify(o))), real = window.fetch.bind(window);
  window.fetch = (u, o) => { u = String(u); return /\/api\/run\b/.test(u) ? json({run: 1, session: 'x'}) : o && o.method === 'POST' ? json({items: [], recent: [], text: ''}) : real(u, o); };
  window.Audio = function () { return {play: async () => {}, pause() {}}; };
  window.EventSource = class { constructor(u) { if (/run=/.test(u)) window.__stream = this; } close() {} };
  const ac = new AudioContext(), room = ac.createMediaStreamDestination(), air = ac.createBuffer(1, ac.sampleRate, ac.sampleRate), breath = ac.createBufferSource();
  for (let i = 0, x = air.getChannelData(0); i < x.length; i++) x[i] = (Math.random() * 2 - 1) * 0.001;      // a quiet room is never silent
  breath.buffer = air; breath.loop = true; breath.connect(room);
  let opens = 0;                                         // how long the microphone takes to open
  navigator.mediaDevices.getUserMedia = async () => { await rest(opens); return room.stream.clone(); };
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  const emit = e => window.__stream.onmessage({data: JSON.stringify(e)});
  const small = () => { if ($('compact').classList.contains('hide')) $('min').click(); };
  const seen = q => { const e = document.querySelector('#compact ' + q); return !!e && box(e).width > 0 && getComputedStyle(e).display !== 'none'; };
  const eyes = () => ['awake', 'asleep', 'happy'].filter(k => getComputedStyle(document.querySelector('#compact .' + k)).display !== 'none').join();
  const ask = async () => { $('entry').value = 'Open the calendar and find my next meeting'; $('form').requestSubmit(); await rest(200); emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Calendar'}); await rest(100); small(); await rest(400); };
  try {
    await ac.resume(); breath.start(); await rest(700); small(); await rest(400);
    const whale = box(document.querySelector('#compact .pet')), all = box($('compact'));
    check('at rest it is a whale and nothing else', seen('.pet') && seen('.whale.tail') && seen('.eye') && !seen('.pet-says') && getComputedStyle($('compact')).backgroundColor === 'rgba(0, 0, 0, 0)' && getComputedStyle($('compact')).boxShadow === 'none', [whale, getComputedStyle($('compact')).background]);
    check('it is small enough to live on the desktop', all.width <= 130 && all.height <= 124, [all.width, all.height]);
    const used = [...document.querySelectorAll('#compact .pet [fill^="url"], #compact .pet [filter]')].flatMap(e => [e.getAttribute('fill'), e.getAttribute('filter')]).filter(Boolean).join(' ').match(/(?<=url\()#[\w-]+/g);
    check('it brings its own colors, because the panel’s are hidden with it', used.length > 6 && used.every(id => document.querySelector('#compact ' + id)), used);
    const sways = () => getComputedStyle(document.querySelector('#compact .whale-wrap')).animationPlayState === 'running';
    $('compact').classList.remove('pet-stirs');
    check('between its little moves it keeps still, so it costs next to nothing', !sways(), $('compact').className);
    $('compact').classList.add('pet-stirs'); check('and then it moves again', sways(), $('compact').className); $('compact').classList.remove('pet-stirs');
    check('its eyes are open', eyes() === 'awake', eyes());
    check('the mic button is at its belly, not over its face', box($('miniMic')).top > box(document.querySelector('#compact .awake')).bottom + 8 && box($('miniMic')).bottom <= all.bottom + 1, [box($('miniMic')), box(document.querySelector('#compact .awake'))]);
    opens = 600; $('miniMic').click(); await rest(250);
    check('it doesn’t say it listens before it does', /Starting the mic/.test($('miniText').textContent) && !seen('#miniWave') && !$('compact').classList.contains('pet-hears'), [$('miniText').textContent, $('compact').className]);
    for (let i = 0; i < 80 && !$('compact').classList.contains('pet-hears'); i++) await rest(50); await rest(400);
    check('while it listens it glows pink, and the bubble shows your voice', $('compact').classList.contains('pet-hears') && getComputedStyle(document.querySelector('#compact .pet-glow')).opacity > 0.4 && seen('.pet-says') && seen('#miniWave') && $('miniText').textContent === 'Listening', [$('compact').className, $('miniText').textContent]);
    $('miniMic').click(); await rest(400);
    check('then it is quiet again, still small', !$('compact').classList.contains('pet-hears') && !seen('.pet-says') && !$('compact').classList.contains('hide'), $('compact').className);
    const right = box(document.querySelector('#compact .pet')).right - box($('compact')).right;
    await ask();
    check('while it works it swims and says which step it’s on', getComputedStyle(document.querySelector('#compact .whale-wrap')).animationName === 'petSwim' && /Opening Calendar/.test($('miniText').textContent) && seen('.mini-bar'), $('miniText').textContent);
    const stop = box($('miniStop')), mic = box($('miniMic'));
    check('Stop and the mic are side by side', seen('#miniStop') && stop.right <= mic.left && Math.abs(stop.top - mic.top) < 1, [stop, mic]);
    check('the bubble grows to the left: the whale stays where it was', Math.abs(box(document.querySelector('#compact .pet')).right - box($('compact')).right - right) < 1);
    check('the words aren’t cut off at the bubble’s edge', box($('miniText')).right <= box(document.querySelector('#compact .pet-says')).right, [box($('miniText')), box(document.querySelector('#compact .pet-says'))]);
    $('interrupt').click(); await rest(300); small(); await rest(300);
    check('paused, it closes its eyes', belugaEars().state === 'pause' && eyes() === 'asleep' && /Paused/.test($('miniText').textContent), [belugaEars().state, eyes(), $('miniText').textContent]);
    $('miniStop').click(); await rest(300); small();
    await ask(); emit({kind: 'done', ok: true, text: 'It’s at three.', steps: 2, seconds: 3, session: 'x'}); await rest(300); small(); await rest(200);
    check('when it’s done it looks happy', eyes() === 'happy' && /Finished/.test($('miniText').textContent), [eyes(), $('miniText').textContent]);
    belugaAlways(true); for (let i = 0; i < 80 && !belugaEars().hears; i++) await rest(50); small(); await rest(300); $('compact').classList.remove('pet-stirs');
    check('while it waits for its name it is pink and keeps still too', belugaEars().always && $('compact').classList.contains('pet-hears') && !sways() && !seen('#miniWave') && /Beluga/.test($('miniText').textContent), [$('compact').className, $('miniText').textContent]);
    belugaAlways(false); await rest(300); small(); await rest(200);
    $('expand').click(); await rest(200);
    check('a click on it opens the panel', $('compact').classList.contains('hide') && !$('panel').classList.contains('hide'));
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  window.belugaPetLook = async name => {
    const c = $('compact'); small(); c.className = 'compact ' + {rest: 'pet-quiet', hears: 'pet-hears', work: 'pet-work pet-busy working-pill', paused: 'pet-paused pet-busy', done: 'pet-done'}[name];
    $('miniText').textContent = {rest: 'Beluga', hears: 'Listening', work: 'Opening Calendar…', paused: 'Paused', done: 'Finished'}[name];
    $('miniStop').classList.toggle('hide', !/work|paused/.test(name)); $('miniWave').classList.toggle('hide', name !== 'hears'); $('miniMic').classList.toggle('live', name === 'hears');
  };
  localStorage.removeItem('beluga-always');
  __done = true;
})();

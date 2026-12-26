// Beluga never talks over you, never cuts you off, and what you add is one request. The words come from a stand-in, so it hardly uses the Mac.
// Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Nothing is sent. Read __out when __done is true.
localStorage.removeItem('beluga-always');
window.__out = []; window.__done = false;
(async () => {
  const runs = [], spoken = [], stops = [], json = o => Promise.resolve(new Response(JSON.stringify(o), {status: 200})), real = window.fetch.bind(window);
  let words = [], reads = 300, streams = [], lineLasts = 200, lost = false, grows = 0, since = [];
  const rest = ms => new Promise(r => setTimeout(r, ms)), $ = id => document.getElementById(id);
  window.fetch = async (u, o) => {
    u = String(u);
    if (u.startsWith('/api/run')) { runs.push(JSON.parse(o.body).text); return json({run: runs.length, session: 's'}); }
    if (u.startsWith('/api/stop')) { stops.push(1); return json({stopped: true}); }
    if (u.startsWith('/api/relevant')) return json({relevant: true});
    if (u.startsWith('/api/transcribe?')) { const w = grows && !/partial/.test(u) ? since.splice(0).join(' ') : words[0] || ''; await rest(reads); if (grows && /partial/.test(u)) return json({text: Array.from({length: grows += 2}, (_, i) => 'w' + i).join(' '), language: 'en', no_speech: 0.01, logprob: -0.2}); if (lost && !/partial/.test(u)) return json({text: '', language: 'en', no_speech: 1, logprob: -9}); return json({text: w, language: 'en', no_speech: 0.01, logprob: -0.2}); }
    return real(u, o);
  };
  window.EventSource = class { constructor(u) { this.u = u; streams.push(this); } close() {} };
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  window.Audio = class { constructor(src) { this.src = src; } play() { spoken.push(this.src); setTimeout(() => this.onended && this.onended(), lineLasts); return Promise.resolve(); } pause() {} };
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(20); return !!f(); };
  const emit = e => streams[streams.length - 1].onmessage({data: JSON.stringify(e)});
  try {
    const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), g = ac.createGain(), room = ac.createGain(), n = ac.createBufferSource(), b = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate), d = b.getChannelData(0);
    await ac.resume();
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    n.buffer = b; n.loop = true; g.gain.value = 0; room.gain.value = 0.001; n.connect(g).connect(mic); n.connect(room).connect(mic); n.start();
    navigator.mediaDevices.getUserMedia = async () => mic.stream.clone();
    const talk = async (said, ms) => {                         // like syllables: loud and soft by turns
      words = [said];
      if (said) since.push(said);
      const end = performance.now() + ms;
      while (performance.now() < end) { g.gain.value = 0.15; await rest(140); g.gain.value = 0.015; await rest(60); }
      g.gain.value = 0;
    };
    const on = async () => { runs.length = spoken.length = stops.length = 0; if (belugaEars().live) { $('mic').click(); await rest(300); } $('mic').click(); await until(() => belugaEars().hears, 4000); await rest(700); };
    const over = () => emit({kind: 'done', ok: true, text: 'Done.', steps: 1, seconds: 2, session: 's'});

    await on(); await talk('Open my notes.', 1200);
    let t = performance.now(); await until(() => runs.length, 8000); t = performance.now() - t;
    check('a finished sentence goes off about 2.5 s later', runs.length === 1 && t > 2000 && t < 4000, [t, runs]);
    await rest(400); emit({kind: 'start'}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Notes'}); await rest(400); over(); await rest(1500);

    await on(); await talk('I want you to open my notes and', 1200); await rest(3300); check('after “and” it waits longer', !runs.length, runs);
    await talk('write down the list.', 1000); await until(() => runs.length, 9000); check('and then it goes off', runs.length === 1, runs);
    await rest(300); over(); await rest(1500);

    await on(); await talk('Open my notes.', 1200); await until(() => runs.length, 8000);
    const going = talk('Write milk in it.', 2600); await rest(900); const before = spoken.length;
    emit({kind: 'start'}); await rest(700);
    check('it says nothing while you go on talking', spoken.length === before, spoken);
    await going; await until(() => runs.length > 1, 8000);
    check('what you add right away joins the request', runs[1] === 'Open my notes. Write milk in it.' && stops.length === 1, [runs, stops]);
    emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Notes'});
    const more = talk('And show me the weather too.', 2400); await rest(900); const quiet = spoken.length; over(); await rest(500);
    check('nor when it finishes while you talk', spoken.length === quiet, spoken);
    await more; await until(() => runs.length > 2, 9000);
    check('and those words aren’t lost', /weather/.test(runs[2] || ''), runs);
    await rest(300); over(); await rest(1200);
    check('when you’re quiet, it does answer', spoken.length > quiet, spoken);
    // ---- a long list, longer than any limit there ever was
    await on();
    const items = ['Milk, two dozen eggs, and bread,', 'bananas, spinach, and tofu,', 'then rice, soy sauce, and chicken,', 'and paper towels.'];
    grows = 1; since.length = 0;
    for (const part of items) { await talk(part, 1000); for (let k = 0; k < 7; k++) { await talk('', 1000); await rest(k === 6 ? 650 : 250); } }
    const early = runs.length;
    await until(() => runs.length, 12000); grows = 0;
    check('it doesn’t start while you’re still listing', !early, runs);
    check('a long list arrives whole, in order, as one request', runs.length === 1 && items.every((p, i) => runs[0].includes(p) && (!i || runs[0].lastIndexOf(p) > runs[0].indexOf(items[i - 1]))), runs);
    await rest(300); over(); await rest(1500);
    await on(); lost = true; await talk('Milk, two dozen eggs, and bread.', 1600); await until(() => runs.length, 12000); lost = false;
    check('when the careful reading finds nothing, what was shown counts', runs[0] === 'Milk, two dozen eggs, and bread.', runs);
    await rest(300); over(); await rest(1500);
    // ---- its own voice, as the microphone hears it
    let leaked = '';
    const watch = setInterval(() => { if (/gallet/i.test(document.body.innerText)) leaked = leaked || document.body.innerText.match(/.{0,30}gallet.{0,20}/i)[0]; }, 20);
    const late = t => (window.__srs || []).forEach(r => { if (r.onresult) r.onresult({results: [[{transcript: t}]]}); });
    await on(); await talk('Open my notes.', 1200); await until(() => runs.length, 8000);
    lineLasts = 1500; await rest(4000); spoken.length = 0;
    emit({kind: 'step', n: 1, tool: 'read_text', label: 'Reading Notes'}); await until(() => spoken.length, 1000);
    check('while it works it says what it does', spoken.length === 1, spoken);
    const own = talk('Gallet checking it gallet.', 1400); await rest(700); late('gallet it'); await rest(300); over(); await own; late('gallet it now'); await rest(3500); late('gallet it now');
    check('its own voice is never written down', !leaked, leaked);
    check('nor taken for a request, even when the task ends meanwhile', runs.length === 1, runs);
    lineLasts = 200;
    await talk('Show me the weather.', 1200); await until(() => runs.length > 1, 8000);
    check('what you say next is heard by itself', runs[1] === 'Show me the weather.' && !leaked, [runs, leaked]);
    clearInterval(watch); await rest(300); over(); await rest(1500);
    $('mic').click();
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

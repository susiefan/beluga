// When does Beluga know you've finished? A spoken request, then what goes on in a real room: quiet, other people, typing, loud noise that never stops.
// Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app), with the clips of tests/clips.sh in Beluga's library folder _test.
// Nothing is sent. Read __out when __done is true; each line also says how many seconds after your last word the request went off.
localStorage.removeItem('beluga-always');
window.__out = []; window.__done = false; window.__runs = []; window.__reads = [];
(async () => {
  const real = window.fetch.bind(window), json = o => Promise.resolve(new Response(JSON.stringify(o), {status: 200}));
  window.fetch = (u, o) => {
    u = String(u);
    if (u.startsWith('/api/run')) { __runs.push({text: JSON.parse(o.body).text, at: performance.now()}); return json({run: __runs.length}); }
    if (u.startsWith('/api/stop')) return json({stopped: true});
    if (u.startsWith('/api/relevant')) return json({relevant: false});
    if (u.startsWith('/api/transcribe?')) {                      // how long each reading took, and how much of that was Whisper itself
      const from = performance.now(), one = {mode: u.match(/mode=(\w+)/)[1], from};
      __reads.push(one);
      return real(u, o).then(async res => { const j = await res.clone().json().catch(() => ({})); one.ms = Math.round(performance.now() - from); one.whisper = j.seconds + (j.told ? ' told' : '') + (j.tries > 1 ? ' read ' + j.tries + ' times' : ''); if (j.skipped) one.skipped = true; return res; });
    }
    return real(u, o);
  };
  window.EventSource = class { constructor() { window.__stream = this; } close() {} };
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + ' ' + JSON.stringify(more));
  const rest = ms => new Promise(r => setTimeout(r, ms)), $ = id => document.getElementById(id);
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(30); return !!f(); };
  try {
    const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), clips = {};
    await ac.resume();
    navigator.mediaDevices.getUserMedia = async () => mic.stream.clone();
    for (const n of ['heard-ask', 'heard-lunch', 'heard-chat']) clips[n] = await ac.decodeAudioData(await (await real('/library/_test/' + n + '.wav')).arrayBuffer());
    for (const n in clips) {                                     // without the silence a Mac voice leaves at the ends
      const d = clips[n].getChannelData(0); let a = 0, b = d.length - 1;
      while (Math.abs(d[a]) < 0.01) a++;
      while (Math.abs(d[b]) < 0.01) b--;
      const cut = ac.createBuffer(1, b - a, ac.sampleRate); cut.copyToChannel(d.slice(a, b), 0); clips[n] = cut;
    }
    const make = (seconds, f) => { const b = ac.createBuffer(1, ac.sampleRate * seconds, ac.sampleRate), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = f(i / ac.sampleRate); return b; };
    const noise = () => Math.random() * 2 - 1;
    const play = (buffer, loud, loop) => { const s = ac.createBufferSource(), g = ac.createGain(); g.gain.value = loud; s.buffer = buffer; s.loop = !!loop; s.connect(g).connect(mic); s.start(); return s; };
    play(make(2, noise), 0.002, true);                                                   // a room is never digital silence
    const rooms = {
      quiet: null,
      'someone else talking, softer than you': [clips['heard-lunch'], 0.14],
      'typing': [make(0.45, t => (t < 0.05 ? noise() : 0)), 0.25],
      'loud uneven noise': [make(2, t => noise() * (0.35 + 0.65 * Math.abs(Math.sin(t * 9)))), 0.05],
    };
    await rest(800);
    for (const [name, around] of Object.entries(rooms)) {
      for (let k = 0; k < 2; k++) {
        const n = __runs.length, s = around && play(around[0], around[1], true);
        $('mic').click();
        await until(() => belugaEars().hears, 4000);
        await rest(1500);
        play(clips['heard-ask'], 0.6);
        await rest(clips['heard-ask'].duration * 1000);
        const end = performance.now();
        await until(() => __runs.length > n, 24000);
        const r = __runs[n], reads = __reads.filter(x => x.from > end - 800).map(x => x.mode + ' at ' + ((x.from - end) / 1000).toFixed(1) + ' took ' + x.ms + ' ms' + (x.skipped ? ' skipped' : ', Whisper ' + x.whisper));
        check(name + ': your request goes off soon after you stop', r && /voice works/i.test(r.text) && r.at - end < 5500, [r ? ((r.at - end) / 1000).toFixed(1) + ' s' : 'never', r && r.text, belugaEars().lastTurn, reads]);
        if (s) s.stop();
        await rest(300);
        if (r) { await until(() => window.__stream, 1000); __stream.onmessage({data: JSON.stringify({kind: 'done', ok: true, text: 'Done.', steps: 1, seconds: 2, session: 'x'})}); }
        await rest(300);
        if (belugaEars().live) $('mic').click();
        await rest(700);
      }
    }
    // taking a breath isn't finishing
    const n = __runs.length;
    $('mic').click(); await until(() => belugaEars().hears, 4000); await rest(600);
    play(clips['heard-chat'], 0.6); await rest(clips['heard-chat'].duration * 1000 + 750);
    play(clips['heard-ask'], 0.6); await rest(clips['heard-ask'].duration * 1000);
    await until(() => __runs.length > n, 9000);
    check('a breath in the middle doesn’t cut you off', __runs.length === n + 1 && /film/i.test(__runs[n].text) && /voice works/i.test(__runs[n].text), [__runs.slice(n).map(r => r.text), belugaEars().lastTurn]);
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

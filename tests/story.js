// Story time and the pill: the panel and the book window side by side, with stand-ins for the microphone, the Mac app between them, and the sound.
// The pill's mic has to be pink whenever a microphone is open, the book's too, and its button has to work for the book.
// Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out when __done is true. Nothing plays and nothing is sent.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const rest = ms => new Promise(r => setTimeout(r, ms)), until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(25); return !!f(); };
  const json = o => Promise.resolve(new Response(JSON.stringify(o), {status: 200})), sent = [];
  let panel, reader, open = 0;
  const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), hiss = ac.createBufferSource(), air = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
  for (let i = 0, d = air.getChannelData(0); i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.0008;
  hiss.buffer = air; hiss.loop = true; hiss.connect(mic); hiss.start(); await ac.resume();
  const owners = {panel: 0, reader: 0};
  const bridge = who => ({beluga: {postMessage: async s => {               // what scripts/beluga_app.py does with these messages
    const m = JSON.parse(s);
    sent.push(who + ':' + m.type);
    if (m.type === 'reader') reader = await frame('read.html', 'read.js', '?lang=en&restart=1&book=' + m.book, 'reader');
    if (m.type === 'reader-mic-is') panel.belugaReaderMic && panel.belugaReaderMic(m.on);
    if (m.type === 'reader-mic') reader.belugaReaderMic && reader.belugaReaderMic(m.on);
    if (m.type === 'reader-close') { reader.belugaReaderStop(); panel.belugaReaderClosed(); }
  }}});
  async function frame(page, script, search, who) {
    const f = document.createElement('iframe');
    f.style.cssText = 'position:fixed;top:0;width:600px;height:700px;z-index:9;left:' + (who === 'panel' ? 0 : 600) + 'px';
    document.body.append(f);
    const w = f.contentWindow, html = await (await fetch('/' + page)).text(), js = (await (await fetch('/' + script)).text()).split('location.search').join(JSON.stringify(search));
    w.document.open(); w.document.write(html.replace(/<head>/i, '<head><base href="/">').replace(/<script[^>]*src=[^>]*><\/script>/g, '')); w.document.close();
    Object.defineProperty(w.navigator, 'mediaDevices', {configurable: true, value: {getUserMedia: async () => {
      const s = mic.stream.clone(); owners[who]++;
      s.getTracks().forEach(t => { const stop = t.stop.bind(t); let on = true; t.stop = () => { if (on) { on = false; owners[who]--; } stop(); }; });
      return s;
    }, enumerateDevices: async () => []}});
    Object.defineProperty(w, 'webkit', {configurable: true, value: {messageHandlers: bridge(who)}});
    w.webkitSpeechRecognition = w.SpeechRecognition = undefined;
    w.Audio = function () { const a = {paused: true, play: async () => { a.paused = false; setTimeout(() => a.onended && a.onended(), 250); }, pause: () => { a.paused = true; }}; return a; };
    w.streams = [];
    w.EventSource = function (u) { this.u = String(u); this.close = () => {}; w.streams.push(this); };
    const real = w.fetch.bind(w);
    w.fetch = (u, o) => /^\/api\/run/.test(u) ? json({run: 1}) : /^\/api\/(transcribe|stop|relevant|speak)/.test(u) ? json({text: ''}) : real(u, o);
    const s = w.document.createElement('script'); s.textContent = js; w.document.body.append(s);
    return w;
  }
  try {
    const was = localStorage.getItem('beluga-always');
    localStorage.removeItem('beluga-always');
    panel = await frame('index.html', 'beluga.js', '?app=1', 'panel');
    if (panel.belugaPermissions) panel.belugaPermissions(Object.fromEntries(['microphone', 'camera', 'speech', 'accessibility', 'screen'].map(k => [k, {ok: true}])));
    const $ = id => panel.document.getElementById(id), color = () => (panel.getComputedStyle($('miniMic')).backgroundImage.match(/rgb\((\d+), (\d+), (\d+)\)/) || [0, 0, 0, 0]).slice(1).map(Number);
    const pink = () => color()[0] > 220, emit = (to, e) => panel.streams.filter(s => s.u.includes(to)).pop().onmessage({data: JSON.stringify(e)});
    await rest(500);
    $('mic').click();
    check('the mic is on: pink', await until(() => owners.panel === 1 && pink(), 5000), [owners, color()]);
    $('entry').value = 'Read the farm book'; $('form').requestSubmit();
    await until(() => panel.streams.some(s => s.u.includes('run=1')), 4000);
    emit('/api/panel', {kind: 'book', book: 'evelyns-day-with-the-animals', restart: true});
    emit('run=1', {kind: 'done', ok: true, text: 'Story time.', steps: 1, seconds: 1, session: 'x'});
    await until(() => reader && reader.belugaReader && reader.belugaReader().page === 0, 6000);
    check('the book opens, Beluga is the small pill and its own mic is closed', !!reader && !$('compact').classList.contains('hide') && owners.panel === 0, [owners, sent.slice(-5)]);
    await until(() => reader.belugaReader().phase === 'listening' || reader.belugaReader().phase === 'turn', 15000);
    await until(() => owners.reader === 1, 2000);
    await rest(100);
    check('the book listens, and the pill is pink', owners.reader === 1 && pink(), [owners, color()]);
    check('only one of the two listens', owners.panel === 0 && owners.reader === 1, owners);
    $('miniMic').click(); await rest(250);
    check('a click on it turns the book’s mic off: blue', owners.reader === 0 && !pink(), [owners, color()]);
    check('the story stays open', !!reader.belugaReader().book && !sent.includes('reader:reader-close'), sent.slice(-4));
    reader.document.getElementById('next').click();
    await until(() => reader.belugaReader().page === 1 && /listening|turn/.test(reader.belugaReader().phase), 15000);
    await rest(300);
    check('it stays off on the next page', owners.reader === 0 && !pink(), [owners, reader.belugaReader()]);
    $('miniMic').click(); await until(() => owners.reader === 1, 2000); await rest(100);
    check('another click turns it on: pink', owners.reader === 1 && owners.panel === 0 && pink(), [owners, color()]);
    reader.document.dispatchEvent(new reader.KeyboardEvent('keydown', {key: 'Escape'})); await rest(300);
    check('closing the book closes its mic: blue', owners.reader === 0 && owners.panel === 0 && !pink(), [owners, color()]);
    $('miniMic').click(); await until(() => owners.panel === 1, 4000); await rest(200);
    check('and the pill’s mic is Beluga’s again', owners.panel === 1 && pink(), [owners, color()]);
    if (was !== null) localStorage.setItem('beluga-always', was);
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  document.querySelectorAll('iframe').forEach(f => f.remove());
  __done = true;
})();

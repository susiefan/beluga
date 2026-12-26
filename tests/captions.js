// Your words show while you talk, in every sentence, also after a hum. The Mac's own quick captions are a stand-in, which has to be on the page before
// Beluga loads: window.__srs = []; window.SpeechRecognition = window.webkitSpeechRecognition = class { constructor() { __srs.push(this); } start() { this.going = true; }
// abort() { this.going = false; } stop() {} }. Nothing is sent or heard. Read __out when __done is true.
localStorage.removeItem('beluga-always');
window.__out = []; window.__done = false;
(async () => {
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms)), real = window.fetch.bind(window), json = o => Promise.resolve(new Response(JSON.stringify(o)));
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(20); return !!f(); };
  window.fetch = async (u, o) => {                            // a slow Mac: careful reading takes 4 s, so only the quick captions can be in time
    u = String(u);
    if (u.startsWith('/api/run')) return json({run: 1, session: 's'});
    if (u.startsWith('/api/transcribe?')) { await rest(4000); return json({text: '', language: 'zh', no_speech: 0.9, logprob: -2}); }
    return real(u, o);
  };
  let stream = null;
  window.EventSource = class { constructor() { stream = this; } close() {} };
  const over = async () => { await until(() => stream && stream.onmessage, 15000); if (stream && stream.onmessage) stream.onmessage({data: JSON.stringify({kind: 'done', ok: true, text: 'Done.', steps: 0, seconds: 1, session: 's'})}); stream = null; await rest(1500); };
  window.Audio = class { play() { setTimeout(() => this.onended && this.onended(), 200); return Promise.resolve(); } pause() {} };
  try {
    const ac = new AudioContext(), mic = ac.createMediaStreamDestination(), g = ac.createGain(), room = ac.createGain(), n = ac.createBufferSource(), b = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate), d = b.getChannelData(0);
    await ac.resume();
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    n.buffer = b; n.loop = true; g.gain.value = 0; room.gain.value = 0.001; n.connect(g).connect(mic); n.connect(room).connect(mic); n.start();
    navigator.mediaDevices.getUserMedia = async () => mic.stream.clone();
    const page = new Map(), shown = () => { const c = $('caption'); return c.classList.contains('hide') ? '' : c.textContent.trim(); };
    const talk = async words => {                             // one result that goes on growing, as Safari writes it; how late each word shows
      const late = [], list = words.split(' ');
      for (let i = 0; i < list.length; i++) {
        g.gain.value = 0.15; await rest(180); g.gain.value = 0.015; await rest(60);
        const sr = __srs.filter(r => r.onresult && r.going).pop(), from = performance.now();
        if (!sr) { late.push('nobody listens'); continue; }
        page.set(sr, ((page.get(sr) || '') + ' ' + list[i]).trim());
        sr.onresult({results: [[{transcript: page.get(sr)}]]});
        if (i > 1) late.push(await until(() => shown() === list.slice(0, i + 1).join(' '), 300) ? Math.round(performance.now() - from) : shown() || 'nothing');
      }
      g.gain.value = 0;
      return late;
    }, good = late => late.every(x => typeof x === 'number');
    $('mic').click(); await until(() => belugaEars().hears, 4000); await rest(600);
    const one = await talk('open my notes and read them'); check('the first sentence shows word by word', good(one), one);
    await over();
    const two = await talk('now show me the weather today'); check('so does the next one, without the first', good(two), two);
    await over();
    belugaHum(100); await rest(1200); [...$('options').children].find(x => x.textContent === 'Start').click(); await rest(2500);
    [...$('options').children].find(x => x.textContent === 'Cancel').click(); await rest(2000);
    const three = await talk('order some milk and some eggs'); check('and after humming', good(three), three);
    $('mic').click();
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

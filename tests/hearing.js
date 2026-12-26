// Checks live captions and the wake word in Beluga's panel, with recorded speech in place of the microphone.
// Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app), with the spoken test clips in
// Beluga's library folder _test (en, zh, mix, chat, tv, wake, name, follow, zhwake). Nothing is sent to Claude.
// Read the result from __out once __done is true.
localStorage.removeItem('beluga-always');
window.__sent = []; window.__out = {}; window.__done = false;
const realFetch = window.fetch.bind(window);
window.fetch = (u, o) => {
  if (String(u).startsWith('/api/run')) {
    __sent.push({t: performance.now(), text: JSON.parse(o.body).text});
    return Promise.resolve(new Response(JSON.stringify({error: 'test'}), {status: 500}));
  }
  return realFetch(u, o);
};
(async () => {
  try {
    const ac = new AudioContext();
    await ac.resume();
    const mic = ac.createMediaStreamDestination(), clips = {};
    navigator.mediaDevices.getUserMedia = async () => mic.stream.clone();
    for (const n of ['en', 'zh', 'mix', 'chat', 'tv', 'wake', 'name', 'follow', 'zhwake'])
      clips[n] = await ac.decodeAudioData(await (await realFetch('library/_test/' + n + '.wav')).arrayBuffer());
    const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await new Promise(r => setTimeout(r, 30)); return !!f(); };
    const say = async (name, settle) => {
      const log = [], n = __sent.length, s = ac.createBufferSource(), t0 = performance.now();
      s.buffer = clips[name];
      s.connect(mic);
      s.start();
      const end = t0 + clips[name].duration * 1000;
      let last = '';
      while (performance.now() < end || (performance.now() < end + settle && __sent.length === n)) {
        const e = belugaEars();
        if (e.caption && e.caption !== last) { last = e.caption; log.push(((performance.now() - t0) / 1000).toFixed(1) + 's ' + e.caption); }
        await new Promise(r => setTimeout(r, 30));
      }
      const sent = __sent.slice(n);
      return {speech: clips[name].duration.toFixed(1) + 's', log, sent: sent.map(x => x.text), afterSpeech: sent.length ? ((sent[0].t - end) / 1000).toFixed(1) + 's' : null,
              headline: document.getElementById('headline').textContent, awake: belugaEars().awake};
    };
    const back = async () => { await until(() => !belugaEars().caption, 2000); if (belugaEars().state !== 'idle') document.getElementById('mic').click(); await until(() => belugaEars().state === 'idle', 2000); };
    document.getElementById('mic').click();
    await until(() => belugaEars().live, 3000);
    await new Promise(r => setTimeout(r, 500));            // the microphone needs a moment to open
    for (const n of ['en', 'zh', 'mix']) { __out[n] = await say(n, 6000); await until(() => !belugaEars().caption, 2000); }
    belugaAlways(true);
    await until(() => belugaEars().state === 'idle' && belugaEars().live, 3000);
    for (const n of ['chat', 'tv']) __out[n] = await say(n, 3500);
    for (const n of ['wake', 'zhwake']) { __out[n] = await say(n, 6000); await back(); }
    __out.name = await say('name', 2500);
    __out.follow = await say('follow', 6000);
    await back();
    belugaAlways(false);
    __out.off = belugaEars();
  } catch (e) { __out.error = String(e.stack || e); }
  __done = true;
})();

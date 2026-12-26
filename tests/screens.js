// Every screen, in English and in 中文: no words in the other language, nothing cut off, always a way on. Nothing is sent, kept or heard: the server's
// answers are made up here, except for lists that are only read. Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app).
// Read __out when __done is true.
window.__out = []; window.__done = false; window.__seen = [];
(async () => {
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(20); return !!f(); };
  const json = (o, status = 200) => Promise.resolve(new Response(JSON.stringify(o), {status}));
  const join = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (to, ...a) { if (!(to instanceof AudioDestinationNode)) return join.call(this, to, ...a); const m = this.context.createGain(); m.gain.value = 0; join.call(this, m); return join.call(m, to); };
  window.Audio = function () { const a = {play: async () => { setTimeout(() => a.onended && a.onended(), 60); }, pause: () => {}}; return a; };
  const real = window.fetch.bind(window), mine = {
    list: {items: [{id: 'ready-notes', name: 'Write in Apple Notes', kind: 'ready', steps: '1. Open Notes.\n2. Write it.', ask: '', start: 'x', version: 1, back: false, edited: false, used: 1, last: 1}, {id: 'own-a', name: 'Send the weekly report', kind: 'taught', steps: '1. Open Mail.', ask: '', start: 'x', version: 2, back: true, edited: true, used: 0, last: 0}], recent: [], naming: 0},
    history: {items: [{at: '2026-01-02T10:00:00', ok: true, request: 'Add oat milk', answer: 'It is in your cart.', talk: 't', steps: 3}], talks: [{id: 't', title: 'Add oat milk', at: 1, tasks: 1, outcome: 'done'}]},
  };
  window.fetch = (u, o) => {
    u = String(u);
    if (o && o.method === 'POST') {
      if (/\/api\/run/.test(u)) return json({run: 1});
      if (/workflows\/list/.test(u)) return json(mine.list);
      if (/\/api\/hum\b/.test(u)) return json({error: 'That take was only 1.8 seconds long. Hum a few bars.'}, 422);
      return json({items: [], found: [], text: '', error: ''});
    }
    if (/\/api\/mic$/.test(u)) return json({rate: 48000});
    return real(u, o);
  };
  window.EventSource = class { constructor(u) { window.__stream = this; } close() {} };
  const emit = e => window.__stream.onmessage({data: JSON.stringify(e)});
  const ac = new AudioContext(), d = ac.createMediaStreamDestination(), b = ac.createBufferSource(), air = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
  for (let i = 0, x = air.getChannelData(0); i < x.length; i++) x[i] = (Math.random() * 2 - 1) * 0.001;
  b.buffer = air; b.loop = true; b.connect(d); b.start(); await ac.resume();
  let slow = 0;
  navigator.mediaDevices.getUserMedia = async () => { if (slow) await rest(slow); return d.stream.clone(); };
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  // Names, and what a person said or wrote, stay in their own language.
  const FINE = /Beluga|Logic( Pro)?|Claude( Code)?|Codex|Spotify|Gmail|Apple|Notes|Instacart|YouTube|QuickTime|Chrome|Mac(OS)?|BPM|MIDI|Mimi|hum2midi|Zoom|Target|Finder|Harbor|Mail|System Settings|[A-G][♯♭]?\b|⌘B/g;
  const said = ['Add oat milk', 'It is in your cart.', 'Opening Chrome', 'Write in Apple Notes', 'Send the weekly report', 'Open Notes.', 'Write it.', 'Open Mail.'];
  const shown = el => { const s = getComputedStyle(el), r = el.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
  function look(name, zh) {
    const box = $('compact').classList.contains('hide') ? $('panel') : $('compact'), wrong = [], cut = [];
    for (const el of box.querySelectorAll('*')) {
      if (!shown(el) || el.closest('svg')) continue;
      const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).filter(Boolean).join(' ');
      const all = [own, el.getAttribute('title') || '', el.getAttribute('aria-label') || '', el.placeholder || ''];
      for (let t of all) {
        if (!t || el.closest('#historyList')) continue;              // your own words stay in the language you used
        for (const w of said) t = t.split(w).join('');
        t = t.replace(FINE, '').replace(/[“"][^”"]*[”"]/g, '');
        if (zh ? /[A-Za-z]{3,}/.test(t) : /[\u3400-\u9fff]/.test(t.replace(/白鲸|中文|成语接龙|修音/g, ''))) wrong.push(t.trim().slice(0, 90));
      }
      if (own && el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflow !== 'visible' && getComputedStyle(el).textOverflow !== 'ellipsis' && el.clientWidth) cut.push(own.slice(0, 60));
      const r = el.getBoundingClientRect(), p = box.getBoundingClientRect();
      if (own && (r.right > p.right + 2 || r.left < p.left - 2)) cut.push('outside: ' + own.slice(0, 60));
    }
    const ways = [...box.querySelectorAll('button')].filter(shown).length;
    __seen.push((zh ? '中 ' : 'en ') + name + ': ' + $('headline').textContent + ' | ' + $('subtitle').textContent + ' | ' + [...$('options').children].filter(shown).map(x => x.textContent).join(' · ') + ' | ' + $('micSays').textContent);
    __out.push((wrong.length || cut.length || !ways ? 'FAIL ' : 'PASS ') + (zh ? '中文 ' : 'English ') + name + (wrong.length ? ' other language: ' + JSON.stringify([...new Set(wrong)]) : '') + (cut.length ? ' cut: ' + JSON.stringify(cut) : '') + (ways ? '' : ' no way on'));
  }
  const option = re => [...$('options').children].find(x => re.test(x.textContent));
  const type = t => { $('entry').value = t; $('form').requestSubmit(); };
  const home = async () => { if (belugaEars().live) $('mic').click(); await rest(40); const x = option(/^(Cancel|Done|取消|完成|Back|返回)$/); if (x) x.click(); await rest(60); if (belugaEars().live) $('mic').click(); await rest(60); };
  const was = localStorage.getItem('beluga-language');
  try {
    localStorage.removeItem('beluga-always');
    for (const zh of [false, true]) {
      belugaLanguage(zh ? 'zh' : 'en', true); await rest(300);
      const see = n => look(n, zh);
      see('home');
      slow = 700; $('mic').click(); await rest(250); see('the mic is starting'); slow = 0;
      await until(() => belugaEars().hears, 4000); await rest(80); see('listening');
      type(zh ? '你听得到我吗？' : 'can you hear me?'); await rest(120); see('can you hear me');
      type(zh ? '你好' : 'hi'); await rest(120); see('hi');
      belugaHum(); await rest(200); see('hum: tempo');
      type(zh ? '啦啦啦' : 'la la la'); await rest(80); see('hum: not understood');
      type('80'); await rest(120); see('hum: ready');
      option(/^(Hear the tempo|听听速度)$/).click(); await rest(80); see('hum: the tempo plays');
      type('start on B flat'); await rest(80); see('hum: with a note');
      type(zh ? '开始' : 'ready'); await rest(500); see('hum: counting');
      await until(() => /Hum now|开始哼/.test($('headline').textContent), 9000); await rest(60); see('hum: recording');
      $('mic').click(); await rest(250); see('hum: no melody');
      const take = {notes: [{start: 0, end: 0.4, midi: 60}, {start: 0.5, end: 0.9, midi: 62}, {start: 1, end: 1.5, midi: 64}], key: 'A:major', bpm: 80, beat_seconds: 0.75, meter: [2, 4], id: 'x'};
      belugaShowTake(take); await rest(80); see('hum: the notes');
      belugaShowTake({...take, name: 'Harbor'}); await rest(80); see('a recording’s notes');
      option(/^(Done|完成)$/).click(); await rest(80);
      type('Add oat milk'); await until(() => window.__stream, 2000); await rest(150); see('a request was sent');
      emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Chrome'}); await rest(120); see('the pill, working');
      $('expand').click(); await rest(150); see('working');
      const pause = $('interrupt') && shown($('interrupt')) ? $('interrupt') : [...document.querySelectorAll('.task-row button')].find(x => shown(x) && x.id !== 'halt');
      if (pause) { pause.click(); await rest(150); see('paused'); type(zh ? '继续' : 'resume'); await rest(200); emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Chrome'}); }
      emit({kind: 'done', ok: true, text: 'It is in your cart.', steps: 6, seconds: 9, session: 'x'}); await rest(150); see('done');
      type('Add oat milk'); await rest(200); emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Chrome'});
      emit({kind: 'done', ok: false, text: 'Something went wrong.', steps: 1, seconds: 2, session: 'x'}); await rest(150); see('failed');
      type('Add oat milk'); await rest(200); emit({kind: 'start', hands_off: false}); emit({kind: 'step', n: 1, tool: 'open_app', label: 'Opening Chrome'}); await rest(60);
      $('expand').click(); await rest(80); $('halt').click(); await rest(400); see('stopped');
      await home(); see('home again');
      await belugaWorkflows(); await rest(400); see('workflows');
      const row = [...document.querySelectorAll('.panel button')].find(x => shown(x) && /Send the weekly report/.test(x.textContent)); if (row) { row.click(); await rest(250); see('one workflow'); }
      await home(); await home();
      belugaTeach(); await until(() => belugaEars().hears, 3000); await rest(150); see('teach: name');
      type(zh ? '你听得到我吗？' : 'can you hear me?'); await rest(100); see('teach: can you hear me');
      __out.push((belugaLesson() && belugaLesson().stage === 'name' ? 'PASS ' : 'FAIL ') + '“can you hear me” isn’t taken as the lesson’s name');
      $('mic').click(); await rest(150); see('teach: the mic is off');
      __out.push((belugaLesson() && option(/^(Cancel|取消)$/) && !belugaEars().live ? 'PASS ' : 'FAIL ') + 'turning the mic off keeps the lesson on the screen');
      type(zh ? '发周报' : 'Send my weekly report'); await rest(120); see('teach: goal');
      type(zh ? '发出去就好' : 'It is sent'); await rest(120); see('teach: ready');
      type(zh ? '我还没开始呢' : 'I am still opening it'); await rest(120); see('teach: not yet');
      __out.push((belugaLesson() && belugaLesson().stage === 'ready' ? 'PASS ' : 'FAIL ') + '“not started yet” doesn’t start it');
      option(/^(Cancel|取消)$/).click(); await rest(150);
      __out.push((!belugaLesson() ? 'PASS ' : 'FAIL ') + 'Cancel ends the lesson');
      await home();
      $('history').click(); await rest(500); see('history'); $('history').click(); await rest(150);
      belugaAlways(true); await until(() => belugaEars().hears, 4000); await rest(150); see('waiting for the name');
      belugaAlways(false); await rest(200);
      belugaType(); await rest(120); see('typing'); $('entry').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await rest(80);
      __out.push((option(/Workflows|工作流/) ? 'PASS ' : 'FAIL ') + 'Escape closes the bar and leaves the home buttons');
      await home(); see('home at the end');
    }
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  if (was === null) localStorage.removeItem('beluga-language'); else localStorage.setItem('beluga-language', was);
  localStorage.removeItem('beluga-tempo');
  __done = true;
})();

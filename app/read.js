// Story time: shows each page of a picture book while Mimi reads it, asks that page's question, waits for the
// child, gives one short reply, and lets the parent turn the page. The order, words and timing come with the book.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  const zh = query.get('lang') === 'zh';
  const T = zh ? {
    prev: '← 上一页', next: '下一页 →', pause: '等一下', resume: '继续', again: '再讲一遍', answered: '说完了', auto: '自动翻页',
    page: (n, of) => '第 ' + n + ' 页，共 ' + of + ' 页', reading: 'Mimi 在读', asking: 'Mimi 想问你', listening: '慢慢说，Mimi 在听',
    replying: 'Mimi 说', turn: '准备好了就翻页', micOn: '麦克风开着', micIdle: '麦克风休息中', micOff: '麦克风没开，可以点按钮',
    noPhoto: '这一页没有照片。请翻开手里的书，一起看这一页。', done: '读完啦，谢谢你陪我看书！', restart: '从头再读', close: '关闭',
    missing: '我没有找到这本书。', paused: '停一下。准备好了再继续。', noSound: '这一段没有录音。'
  } : {
    prev: '← Back', next: 'Next page →', pause: 'Pause', resume: 'Continue', again: 'Read it again', answered: 'We answered',
    auto: 'Turn pages for me', page: (n, of) => 'Page ' + n + ' of ' + of, reading: 'Mimi is reading', asking: 'Mimi asks',
    listening: 'Take your time, Mimi is listening', replying: 'Mimi says', turn: 'Turn the page when you’re ready',
    micOn: 'Mic on', micIdle: 'Mic resting', micOff: 'Mic is off; use the buttons',
    noPhoto: 'There’s no photo of this page. Open your book here and look together.', done: 'The end. Thank you for reading with me!',
    restart: 'Read it again from the start', close: 'Close', missing: 'I couldn’t find that book.',
    paused: 'Paused. Continue when you’re ready.', noSound: 'This part has no recording.'
  };
  // How long to wait between the parts of a page
  const TRACK_GAP = 800, PAGE_GAP = 1500, AUTO_WAIT = 5000, MAX_LISTEN = 60000, SPEECH_END = 200, REPLY_DELAY = 1000;

  let book = null, page = 0, phase = 'intro', paused = false, turn = 0;   // turn: anything older than this is ignored
  let sound = null, timer = null, timerLeft = null;
  const native = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.beluga;
  const tell = msg => { if (native) native.postMessage(JSON.stringify(msg)); };
  const place = () => 'beluga-book-' + book.id;
  window.belugaReader = () => ({book: book && book.id, page, phase, paused, mic: !!stream, playing: !!sound && !sound.paused});

  // ---- sound and waiting (both can pause) ---------------------------------
  function later(ms, fn) {
    clearTimeout(timer && timer.id);
    const t = {left: ms, at: Date.now(), fn: () => { timer = null; fn(); }};
    t.id = setTimeout(t.fn, ms);
    timer = t;
  }
  function quiet() {                       // stop everything that belongs to the moment we are leaving
    turn += 1;
    if (timer) clearTimeout(timer.id);
    timer = null;
    if (sound) { sound.pause(); sound.onended = null; URL.revokeObjectURL(sound.src); sound = null; }
    stopListening();
  }
  async function play(path, then) {
    const mine = turn;
    if (!path) { $('label').textContent = T.noSound; return later(TRACK_GAP, then); }
    let blob;
    try {
      const res = await fetch('library/' + path);
      if (!res.ok) throw new Error(String(res.status));
      blob = await res.blob();
    } catch (_) {
      if (mine === turn) { $('label').textContent = T.noSound; later(TRACK_GAP, then); }
      return;
    }
    if (mine !== turn) return;
    sound = new Audio(URL.createObjectURL(blob));
    sound.onended = () => { if (mine === turn) { URL.revokeObjectURL(sound.src); sound = null; then(); } };
    if (!paused) sound.play().catch(() => { if (mine === turn) setPaused(true); });   // a browser may want one click first
  }
  function setPaused(on) {
    if (paused === on || phase === 'done') return;
    paused = on;
    $('pause').textContent = on ? T.resume : T.pause;
    if (on) {
      if (sound) sound.pause();
      if (timer) { clearTimeout(timer.id); timer.left = Math.max(0, timer.left - (Date.now() - timer.at)); }
      $('label').textContent = T.paused;
    } else {
      if (sound) sound.play().catch(() => {});
      if (timer) { timer.at = Date.now(); timer.id = setTimeout(timer.fn, timer.left); }
      label();
      if (phase === 'listening' && !timer) later(AUTO_WAIT, reply);      // the child finished while it was paused
    }
  }

  // ---- one page: story → question → the child → one reply → turn the page ---
  function label() {
    $('label').textContent = {intro: T.reading, story: T.reading, question: T.asking, listening: T.listening,
                              reply: T.replying, turn: T.turn}[phase] || '';
  }
  function show(next, words) {
    phase = next;
    $('words').className = next === 'listening' ? 'question' : next;
    if (words !== undefined) $('line').textContent = words;
    $('answered').disabled = next !== 'listening';
    label();
    tell({type: 'log', text: 'reader ' + book.id + ' page ' + page + ' ' + next});
  }
  function open(n, intro) {
    quiet();
    paused = false;
    $('pause').textContent = T.pause;
    page = Math.max(0, Math.min(book.pages.length - 1, n));
    const p = book.pages[page];
    try { localStorage.setItem(place(), page); } catch (_) {}
    $('count').textContent = T.page(page + 1, book.pages.length) + ' · ' + p.label;
    $('prev').disabled = page === 0;
    $('next').textContent = T.next;
    ['pause', 'again', 'answered'].forEach(id => $(id).classList.remove('hide'));
    $('photo').classList.toggle('hide', !p.image);
    $('nophoto').classList.toggle('hide', !!p.image);
    if (p.image) { $('photo').src = 'library/' + p.image; $('photo').alt = p.label; } else $('nophoto').textContent = T.noPhoto;
    const after = book.pages[page + 1];
    if (after && after.image) new Image().src = 'library/' + after.image;
    if (intro && book.intro) {
      show('intro', book.title);
      play(book.intro, () => later(PAGE_GAP, story));
    } else story();
  }
  function story() {
    const p = book.pages[page];
    show('story', p.story);
    play(p.audio.story, () => later(TRACK_GAP, question));
  }
  function question() {
    const p = book.pages[page];
    show('question', p.question);
    play(p.audio.question, () => {
      show('listening');
      listen();
      later($('auto').checked ? AUTO_WAIT : MAX_LISTEN, reply);       // a quiet child took part too
    });
  }
  function reply() {
    if (phase !== 'listening') return;
    const p = book.pages[page];
    quiet();
    show('reply', p.reply);
    play(p.audio.reply, () => {
      show('turn');
      listen();                                                      // only for "next page" and the like
      if ($('auto').checked) later(PAGE_GAP, forward);
    });
  }
  function forward() { page < book.pages.length - 1 ? open(page + 1) : finish(); }
  function finish() {
    quiet();
    try { localStorage.removeItem(place()); } catch (_) {}
    phase = 'done';
    $('words').className = 'reply';
    $('label').textContent = '';
    $('line').textContent = T.done;
    $('next').textContent = T.close;
    $('prev').disabled = false;
    $('pause').classList.add('hide');
    $('answered').classList.add('hide');
    closeMic();
    play('mimi/finished.m4a', () => {});
  }
  function close() { quiet(); closeMic(); tell({type: 'reader-close'}); if (!native) window.close(); }

  // ---- listening: only after a question or while waiting for the page turn ----
  let stream = null, ears = null, ctx = null, muted = false;      // muted: turned off on Beluga's pill; the buttons still work
  function micText(key) { tell({type: 'log', text: 'reader ' + key}); $('micText').textContent = T[key]; $('mic').classList.toggle('on', key === 'micOn'); }
  async function openMic() {
    if (muted) { micText('micOff'); return false; }
    if (stream) return true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}});
      if (muted || phase === 'done') { stream.getTracks().forEach(t => t.stop()); stream = null; return false; }
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      tell({type: 'reader-mic-is', on: true});
      return true;
    } catch (_) { stream = null; micText('micOff'); return false; }
  }
  function closeMic() {
    stopListening();
    if (stream) stream.getTracks().forEach(t => t.stop());
    if (ctx) ctx.close().catch(() => {});
    if (stream) tell({type: 'reader-mic-is', on: false});
    stream = ctx = null;
    micText(phase === 'done' ? 'micIdle' : 'micOff');
  }
  function stopListening() {
    if (!ears) return;
    const e = ears;
    ears = null;
    clearInterval(e.frame);
    e.source.disconnect();
    if (e.rec && e.rec.state !== 'inactive') { e.rec.onstop = null; e.rec.stop(); }   // unsent sound is dropped
    if (stream) micText('micIdle');
  }
  async function listen() {
    const mine = turn;
    if (!await openMic() || mine !== turn) return;
    stopListening();
    micText('micOn');
    const source = ctx.createMediaStreamSource(stream), meter = ctx.createAnalyser(), data = new Float32Array(1024);
    meter.fftSize = 1024;
    source.connect(meter);
    const e = ears = {source, frame: 0, rec: null, floor: 0.004, heard: 0, last: 0, frames: 0, from: Date.now()};
    const start = () => {
      const chunks = [];
      e.rec = new MediaRecorder(stream);
      e.rec.ondataavailable = x => { if (x.data.size) chunks.push(x.data); };
      e.rec.onstop = () => understand(new Blob(chunks, {type: e.rec.mimeType}), mine);
      e.rec.start();
    };
    start();
    e.frame = setInterval(() => {
      if (ears !== e) return;
      meter.getFloatTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += v * v;
      const rms = Math.sqrt(sum / data.length), now = Date.now(), loud = rms > Math.max(0.012, e.floor * 3);
      if (loud) {
        e.frames += 1;
        if (e.frames >= 4) { if (!e.heard) { e.heard = now; if (timer && phase === 'listening' && !paused) { clearTimeout(timer.id); timer = null; } } e.last = now; }
      } else {
        e.frames = Math.max(0, e.frames - 1);
        if (!e.heard) e.floor = e.floor * 0.96 + rms * 0.04;
      }
      if (e.heard && (now - e.last >= SPEECH_END + REPLY_DELAY || now - e.from > MAX_LISTEN)) {   // they finished: Mimi answers
        e.heard = 0;
        e.frames = 0;
        e.from = now;
        const rec = e.rec;
        if (phase === 'turn' || paused) start(); else e.rec = null;
        rec.stop();
        if (phase === 'listening' && !paused) reply();
      }
    }, 40);
  }
  const SAY = [                             // in Chinese and English
    ['back', /上一[页頁]|上[页頁]|往前翻|翻回去|previous page|go back/i],
    ['next', /下一[页頁]|下[页頁]|翻[页頁]|往后翻|再翻一页|next page|turn the page/i],
    ['again', /再讲一遍|再读一次|read (it|that) again/i],
    ['pause', /^[^\p{L}\p{N}]*(等一下|等等|停一下|先停一下)[^\p{L}\p{N}]*$|暂停|^[^\p{L}\p{N}]*(wait|hold on|wait a (minute|second|moment))[^\p{L}\p{N}]*$|\bpause\b/iu],
    ['resume', /继续|接着讲|\b(continue|keep going|go on)\b/i],
    ['close', /不读了|不听了|stop reading|no more reading/i]
  ];
  const NOT = /别|不要|先不|还不|不想|don['’]?t|do not|not yet/i;
  function command(words) {
    const hit = SAY.find(([what, re]) => re.test(words) && !(/^(next|back|again)$/.test(what) && NOT.test(words)));
    return hit && (!paused || /^(resume|close|next|back|again)$/.test(hit[0])) ? hit[0] : null;
  }
  async function understand(blob, mine) {   // Whisper on this Mac; the recording is deleted right after
    const at = page;
    if (blob.size < 2000) return;
    const res = await fetch('/api/transcribe?mode=command', {method: 'POST', headers: {'Content-Type': blob.type}, body: blob})
      .then(r => r.json()).catch(() => null);
    const todo = res && res.text && command(res.text);
    if (todo && at === page && phase !== 'done' && turn - mine <= 1) act(todo);
  }
  function act(what) {
    if (!book) return;
    if (what === 'next') phase === 'done' ? close() : forward();
    else if (what === 'back') open(phase === 'done' ? page : page - 1);
    else if (what === 'again') phase === 'done' ? open(0) : open(page);
    else if (what === 'pause') setPaused(true);
    else if (what === 'resume') setPaused(false);
    else if (what === 'answered') { if (paused) setPaused(false); reply(); }
    else if (what === 'close') close();
  }
  window.belugaReaderSay = words => { const c = command(words); if (c) act(c); return c; };
  window.belugaReaderMic = on => {           // the mic button on Beluga's pill
    muted = !on;
    if (!on) { closeMic(); if (phase === 'listening' && !timer) later(AUTO_WAIT, reply); }      // cut off while they spoke: Mimi goes on
    else if (phase === 'listening' || phase === 'turn') listen();
    else openMic().then(ok => { if (ok && !ears) micText('micIdle'); });
  };
  window.belugaReaderStop = () => { quiet(); closeMic(); };

  // ---- start --------------------------------------------------------------
  ['prev', 'again', 'answered'].forEach(id => { $(id).textContent = T[id]; });
  $('pause').textContent = T.pause;
  $('next').textContent = T.next;
  $('autoText').textContent = T.auto;
  $('prev').onclick = () => act('back');
  $('next').onclick = () => act('next');
  $('again').onclick = () => act('again');
  $('answered').onclick = () => act('answered');
  $('pause').onclick = () => setPaused(!paused);
  $('auto').onchange = () => {
    if (paused || !$('auto').checked) return;
    if (phase === 'turn') later(PAGE_GAP, forward);
    if (phase === 'listening' && timer) later(AUTO_WAIT, reply);
  };
  document.addEventListener('keydown', e => {
    const key = {ArrowRight: 'next', ArrowLeft: 'back', Escape: 'close'}[e.key];
    if (key) { e.preventDefault(); act(key); }
    if (e.key === ' ' && e.target.tagName !== 'BUTTON' && e.target.tagName !== 'INPUT') { e.preventDefault(); setPaused(!paused); }
  });
  fetch('library/books.json').then(r => r.json()).then(books => {
    book = books.find(b => b.id === query.get('book'));
    if (!book) { $('line').textContent = T.missing; return; }
    document.title = book.title;
    $('title').textContent = zh ? book.title : book.titleEn;
    let saved = 0;
    try { saved = Number(localStorage.getItem(place())) || 0; } catch (_) {}
    if (query.get('restart') === '1') saved = 0;
    micText('micIdle');
    open(saved, saved === 0);
  }).catch(() => { $('line').textContent = T.missing; });
})();

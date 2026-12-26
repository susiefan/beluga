// Beluga's panel: what index.html shows, made to work.
// It keeps the mockup's states and visuals and replaces its simulated timers with
//   - speech after one mic click, until you turn the mic off (or always listening),
//   - typed requests as a fallback,
//   - real runs through the local Beluga server (Claude Code or Codex, with Beluga's tools),
//   - live steps, pause (stop new actions), follow-ups in the same session, and
//     Stop, which ends the task at once and ignores late replies. The mic button only turns the mic on and off.
(() => {
  // In the app, only when macOS can recognize speech without sending it to Apple (beluga_permissions.captions_stay_here).
  const SR = /[?&]app=1/.test(location.search) && !/[?&]captions=1/.test(location.search) ? undefined : window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null;
  let session = null;      // the conversation in Beluga's memory; follow-ups continue it until Stop
  let runId = null;        // the run whose events we show; anything else is ignored
  let stream = null;
  let request = '';
  let step = 'Starting';
  let steps = 0;

  document.querySelector('.guide')?.classList.add('hide'); // state buttons were for the static mockup

  const short = (s, n = 46) => (s.length > n ? s.slice(0, n - 1) + '…' : s);
  // workflows: the ones to offer on the home screen, and the one this conversation started with
  let flowList = [], workflow = '', flowGo = false, homeOptions = () => [TEACH];
  const flowBox = document.createElement('div');
  // Waiting: after half a second something moves; after 3 seconds there is a bar, with what is being done in words.
  const QUIET = /\/api\/(run|stop|type|relevant|transcribe\/drop|voice\/heard|photo\/forget|teach\/say|notes\/(pause|stop|forget|going-on))$/;
  let jobs = 0, waits = [];
  function loading(first) {                    // first: words for the bar until the server says what it's doing
    const w = {id: Date.now().toString(36) + '-' + ++jobs, level: 0, text: first || 'Loading…', part: 0.06, from: performance.now()};
    waits.push(w);
    const soon = setTimeout(() => { w.level = 1; showLoading(); }, 500);
    const later = setTimeout(() => {
      w.level = 2;
      const look = async () => {
        const p = await fetch('/api/progress?job=' + w.id).then(r => r.json()).catch(() => ({}));
        if (!waits.includes(w)) return;
        if (p.text) { w.text = p.text; w.part = p.part; }
        else w.part = 0.9 * (1 - Math.exp(-(performance.now() - w.from) / 12000));
        showLoading();
        w.timer = setTimeout(look, 400);
      };
      look();
    }, 3000);
    return {id: w.id, stop() { clearTimeout(soon); clearTimeout(later); clearTimeout(w.timer); waits = waits.filter(x => x !== w); showLoading(); }};
  }
  function showLoading() {
    const box = $('loading'), w = waits.filter(x => x.level).sort((a, b) => b.level - a.level)[0];
    if (!box) return;
    box.classList.toggle('hide', !w);
    box.classList.toggle('long', !!w && w.level === 2);
    if (!w) return;
    const words = lang === 'zh' ? LOADING_ZH[w.text] || w.text : w.text;
    box.querySelector('.load-text').textContent = w.level === 2 ? words : '';
    box.querySelector('.load-bar i').style.width = Math.round(w.part * 100) + '%';
    box.setAttribute('aria-label', words);
  }
  const LOADING_ZH = {'Loading…': '正在打开…', 'Reading your workflow': '正在读你的工作流', 'Taking out personal details': '正在去掉个人信息', 'Checking that nothing personal is left': '正在检查有没有漏掉的个人信息',
    'Taking out what was left': '正在去掉剩下的', 'Reading what I did': '正在回看刚才做的事', 'Writing down the steps': '正在写下步骤', 'Giving it a name': '正在起名字', 'Working in your change': '正在按你说的改',
    'Finishing the recording': '正在结束录制', 'Reading your steps': '正在看你的步骤', 'Writing down what you taught me': '正在写下你教我的', 'Working in your answers': '正在加上你的回答', 'Finding the notes': '正在找音符',
    'Writing the summary': '正在写总结', 'Opening it in Logic': '正在用 Logic 打开', 'Thinking of an idiom': '正在想成语', 'Asking it something': '正在问它一句', "It's looking at your screen": '它正在看你的屏幕'};
  const api = (path, body) => {
    const l = QUIET.test(path) ? null : loading();
    return fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json', ...(l ? {'X-Job': l.id} : {})}, body: JSON.stringify(body || {})})
      .then(r => r.json().then(j => ({status: r.status, ...j}))).finally(() => l && l.stop());
  };

  // ---- floating-app mode (inside Beluga.app) -------------------------------
  const APP = new URLSearchParams(location.search).has('app');
  const native = APP && window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.beluga;
  const tell = msg => { if (native) native.postMessage(JSON.stringify(msg)); };
  let dictating = false, dictateTimer = null;

  if (APP) {
    const css = document.createElement('style');
    css.textContent = `html,body{background:transparent!important;overflow:hidden}
      .scene{background:none!important;height:auto!important;min-height:0!important;display:block!important;
             padding:28px 28px 44px!important;width:max-content;overflow:visible!important}
      .sky,.glow,.grain,.guide,.desktop-label{display:none!important}
      .panel{width:396px!important;animation:none!important;
             background:linear-gradient(140deg,#fdfeff,#f4f8ff 53%,#f7f5ff)!important}`;   /* solid: the page behind must not show through the words */
    document.head.append(css);
    // The window is exactly as big as what is showing: the panel or the mini pill, plus room for its shadow.
    const report = () => {
      const el = $('compact').classList.contains('hide') ? $('panel') : $('compact');
      const r = el.getBoundingClientRect();
      tell({type: 'size', w: Math.ceil(r.width) + 56, h: Math.ceil(r.height) + 72});
    };
    new ResizeObserver(report).observe($('panel'));
    new ResizeObserver(report).observe($('compact'));
    new MutationObserver(report).observe($('compact'), {attributes: true, attributeFilter: ['class']});
    window.belugaShown = report;
    // Dragging the header moves the window itself (capture phase, so the mockup's in-page drag never runs).
    let last = null;
    document.addEventListener('pointerdown', e => {
      if (!e.target.closest('#drag, #expand') || e.target.closest('button:not(#expand)')) return;
      last = {x: e.screenX, y: e.screenY, moved: false};
      if (e.target.closest('#drag')) e.stopImmediatePropagation();
    }, true);
    document.addEventListener('pointermove', e => {
      if (!last || !e.buttons) return;
      const dx = e.screenX - last.x, dy = e.screenY - last.y;
      if (!dx && !dy) return;
      tell({type: 'move', dx, dy});
      last = {x: e.screenX, y: e.screenY, moved: true};
      e.stopImmediatePropagation();
    }, true);
    document.addEventListener('pointerup', e => {
      window.belugaDragged = !!(last && last.moved);   // a drag, not a click: the name's menu stays shut
      if (last && last.moved) { e.stopImmediatePropagation(); e.preventDefault(); }
      last = null;
    }, true);
    // Clicking in the text field makes the panel take keyboard input without switching apps.
    $('entry').addEventListener('pointerdown', () => tell({type: 'focus'}));
    tell({type: 'log', text: 'speech recognition in page: ' + !!SR});
  }

  // macOS Dictation into the text field, used inside the app when the page has no speech recognition.
  function dictationStart() {
    live = true;
    dictating = true;
    $('entry').value = '';
    typeBar(true);
    $('entry').focus();
    tell({type: 'dictate'});
    meterStart();
    update();
  }
  $('entry').addEventListener('input', () => {
    if (!dictating) return;
    clearTimeout(dictateTimer);
    const s = $('entry').value.trim();
    if (s && state !== 'work') $('subtitle').textContent = '“' + s + '”';
    dictateTimer = setTimeout(() => {           // a pause ends the request
      const words = $('entry').value.trim();
      if (!words) return;
      $('entry').value = '';
      entryChanged();
      heard(words);
    }, 1800);
  });

  // ---- microphone ---------------------------------------------------------
  let useWhisper = false;      // true once Beluga's own Whisper (Chinese, English, mixed) is ready
  let whisperSoon = false, earsTimer = 0;      // it's still loading, right after Beluga opens
  function stopWaiting() { clearInterval(earsTimer); earsTimer = 0; }
  function micStart() {
    live = true;
    voice = loudest = 0;
    floor = 0.01;
    if (useWhisper) {             // record what you say and let Whisper transcribe it on this Mac
      meterStart().then(() => { if (live && meter) startPreview(); });      // your words show live while you talk, once the mic is there
      update();
      return;
    }
    if (native && whisperSoon && (always || !(SR && /^en/.test(navigator.language || '')))) {      // nothing else may listen meanwhile: it starts by itself, in half a minute at most
      live = false;
      if (earsTimer) return;
      if (!busyScreen()) text('One moment', 'I’m getting ready to listen.');
      earsTimer = setInterval(() => {
        if (!useWhisper && whisperSoon) return;
        stopWaiting();
        if (live) return;
        const free = !busyScreen() && (state === 'idle' || state === 'listen');       // never over a task, an answer or a lesson
        if (always && useWhisper) return free ? waiting() : micStart();
        if (!useWhisper) return !free ? update() : text('I can’t listen right now', 'Speech recognition didn’t start. Quit Beluga and open it again.');
        if (free) text('I’m listening…', 'Go ahead. I’ll start when you finish.');
        micStart();
      }, 300);
      update();
      return;
    }
    if (!SR && native) return dictationStart();
    if (!SR) {
      live = false;
      text('Voice isn’t available here', 'Just start typing, or open Beluga in Chrome or Safari.');
      update();
      return;
    }
    rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = navigator.language || 'en-US';
    rec.onresult = e => {
      let interim = '', final = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) final += r[0].transcript; else interim += r[0].transcript;
      }
      if (interim.trim() && state !== 'work') $('subtitle').textContent = '“' + interim.trim() + '”';
      if (final.trim()) heard(final.trim());
    };
    rec.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        micStop();
        text('The microphone is blocked', 'Allow it for this page, or just start typing.');
      }
    };
    rec.onend = () => { if (live && rec) try { rec.start(); } catch (_) {} }; // stay on until Stop
    try { rec.start(); } catch (_) {}
    meterStart();
    update();
  }

  function micStop() {
    if (live && meter) tell({type: 'log', text: 'mic: off; loudest ' + loudest.toFixed(3) + ', quietest ' + floor.toFixed(3) + ', needs ' + enough().toFixed(3)});
    live = false;
    stopWaiting();
    dropSegment();               // unsent audio is discarded
    stopPreview();
    meterStop();
    dictating = false;
    clearTimeout(dictateTimer);
    if (rec) { rec.onend = null; try { rec.abort(); } catch (_) {} rec = null; }
    update();
  }

  // ---- what the user says or types ----------------------------------------
  let photoReady = false;  // a photo was taken; the next request may look at it
  function startOver() {   // a new conversation: working memory is released, like Stop
    session = null;
    sessionTasks = 0;
    photoReady = false;
    api('/api/photo/forget').catch(() => {});
    live ? listen() : idle();
  }

  // "Hi", "Beluga?" and "Can you hear me?" are answered here at once, without the model: 'hi', 'hear' or ''.
  const EDGE = '[\\s,.!?~，。！？、]*';
  const HELLO = new RegExp('^' + EDGE + '(?:hi+|hey+|hello+|hiya|yo|(?:hi|hello|hey) there|good (?:morning|afternoon|evening)|(?:are )?you there|(?:is )?any(?:one|body) there|你好[呀啊]?|您好|嗨+|哈喽|哈啰|早上好|早安?|下午好|晚上好|你?在吗|你?在不在)' + EDGE + '$', 'i');
  const HEAR_ME = new RegExp('^' + EDGE + '(?:(?:hi|hey|hello|ok|okay|你好|喂|嗨)' + EDGE + ')*(?:(?:can|could|do|did) you (?:still )?hear (?:me|us)(?: (?:now|ok|okay|well|clearly|at all|talking))?|你?(?:能不能|能|可以|可不可以)?听得?(?:到|见|清楚?)(?:我|我们)?(?:说话|讲话|的声音|在说什么)?(?:吗|么|嘛|了吗)?|听不听得(?:到|见)我?(?:说话)?)' + EDGE + '$', 'i');
  function greeting(words) {
    const name = wakeWord(words), rest = name ? name.rest : words;
    return HEAR_ME.test(rest) ? 'hear' : (name && !rest) || HELLO.test(rest) ? 'hi' : '';
  }
  function greet(kind, named) {
    const answer = kind === 'hear' ? 'Yes, I can hear you!' : 'Hi! I’m here.';
    if (state === 'work' || state === 'pause') {               // a short sign in the pill; the task goes on
      sayInPill(tr(answer), true);
      if (named) say(kind);
      return;
    }
    if (hum) { if (/^(ask|ready)$/.test(hum.stage)) { $('subtitle').textContent = tr(answer) + ' ' + tr(hum.stage === 'ready' ? 'Say “ready” when you want to hum.' : 'Say slow, medium, fast, or a number like 70.'); say(kind); } return; }
    if (lesson && lesson.stage !== 'trying') { $('subtitle').textContent = tr(answer) + ' ' + tr('Go on.'); return say(kind); }
    if (tempoChoice) { $('subtitle').textContent = tr(answer) + ' ' + tr('Say “open it in Logic”, “play it again”, or ask for something else.'); return say(kind); }
    state = live ? 'listen' : 'idle';
    $('task').classList.add('hide');
    mini = false;
    text(live || kind === 'hi' ? answer : 'I got your message!', live ? 'What can I do for you?' : 'Your mic is off. Click it and say something, and I’ll hear you too.');
    options(homeOptions());
    update();
    if (always) stayAwake(8000);
    say(kind);
  }
  // Every button on the screen can be said instead of clicked: its name, alone or with "click", in either language. It's the same as a click, so
  // whatever asks you first still asks. Words with more in them are a request, as always.
  const oneOff = (a, b) => {                                // the same but for one letter: "starts", "cancle" isn't
    if (a.length < 5 || b.length < 5 || Math.abs(a.length - b.length) > 1) return false;
    let i = 0, j = 0;
    while (i < a.length && a[i] === b[i]) i++;
    while (j < Math.min(a.length, b.length) - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
    return Math.max(a.length, b.length) - i - j <= 1;
  };
  const tight = t => t.replace(/ /g, '').replace(/^(.{4,})\1$/u, '$1');      // "work flows. Work flows." is Workflows, said once
  const ALSO = {min: 'minimize|hide beluga|最小化|缩小', interrupt: 'pause|pause it|pause the task|interrupt|暂停', halt: 'stop the task|停止任务', expand: 'open beluga|show beluga|expand|打开白鲸|展开'};
  const named = t => (t || '').toLowerCase().replace(/[’']/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const asOrder = t => named(t).replace(/^(?:(?:ok|okay|yes|please|just|can you|could you|beluga) |(?:好的?|请|帮我) ?)+(?=.)/, '')
    .replace(/^(?:(?:click|press|tap|hit|push|choose|select|open|go to)(?: on)? (?:the )?|点一?下?|按一?下?|选择?|打开) ?(?=.)/, '').replace(/(.)(?: (?:button|please|now)| ?(?:按钮|吧|一下))+$/, '$1').trim();
  let english = null;
  function namesOf(b) {
    const label = b.textContent.trim(), about = (b.querySelector('b') || {}).textContent || '', all = [label, label.split(' · ')[0], about, b.getAttribute('aria-label') || '', (b.title || '').split(' · ')[0]];
    english = english || Object.fromEntries(Object.entries(ZH).map(([en, zh]) => [zh, en]));
    all.slice().forEach(n => { const other = ZH[n] || english[n]; if (typeof other === 'string') all.push(other, other.split(' · ')[0]); });
    const back = b.classList.contains('go-back') ? 'go back|back|返回|后退' : b === histBtn ? 'history|past requests|show history|历史|历史记录' : ALSO[b.id] || '';
    return [...new Set(all.concat(back.split('|')).map(t => tight(named(t))).filter(Boolean))];
  }
  function buttonSaid(words) {                              // the button you named, or how many have that name
    if (dictation || noting || (lesson && lesson.stage === 'record')) return null;      // there, what you say is written down
    const ways = [named(words), asOrder(words)].filter(w => w && w.length < 60).map(tight);
    if (!ways.length) return null;
    const seen = [...document.querySelectorAll('.panel button,.compact button')].filter(b => !b.disabled && b.id !== 'mic' && b.id !== 'send' && b !== miniMic && b.getClientRects().length);
    for (const same of [(n, w) => n === w, (n, w) => !/[^a-z]/.test(n + w) && oneOff(n, w)]) for (const w of ways) {
      const all = seen.filter(b => namesOf(b).some(n => same(n, w))), main = all.filter(b => b.closest('#options'));
      if (main.length === 1 || all.length === 1) return {press: main.length === 1 ? main[0] : all[0]};
      if (all.length) return {several: all};
    }
    return null;
  }
  function pressByName(words) {
    const it = buttonSaid(words);
    if (!it) return false;
    voiceLang = langOf(words);
    clearCaption();
    if (it.several) {
      const one = it.several[0].getAttribute('aria-label') || it.several[0].textContent;
      $('subtitle').textContent = lang === 'zh' ? '有好几个。说清楚是哪一个，比如“' + one + '”。' : 'There are a few of those. Say which one, like “' + one + '”.';
    } else it.press.click();
    return true;
  }
  function heard(words) {
    if (pressByName(words)) return;
    voiceLang = langOf(words);                // what Beluga says out loud follows the language you just used; the screen keeps yours
    if (idiom) return idiomWords(words);
    if (/成语接龙/.test(words) && state !== 'work') return idiomStart();
    if (offer && /^[^\p{L}\p{N}]*(yes|yeah|yep|sure|ok|okay|please do|add it|好的?|是的?|可以|放进去|加进去)[^\p{L}\p{N}]*$/iu.test(words)) return pasteSummary();
    if (offer && /^[^\p{L}\p{N}]*(no|nope|not now|no thanks?|不用了?|不要)[^\p{L}\p{N}]*$/iu.test(words)) return closeOffer();
    if (lesson && lesson.stage !== 'trying' && greeting(words) === 'hear') return greet('hear', true);
    if (lesson && lesson.stage !== 'trying' && lesson.stage !== 'thinking') return lessonWords(words);
    if (lesson && lesson.tried && state !== 'work') return lessonVerdict(words);
    if (/(let me teach you|teach you (how|to)|我教你|教你怎么)/i.test(words)) return window.belugaTeach(((words.match(/(?:teach you (?:how )?to|教你怎么|教你) *(.{3,60}?)[.。!]?$/i) || [])[1] || ''));
    if (dictation) return typeIntoApp(words);
    if (greeting(words)) return greet(greeting(words), true);
    if (hum) return humWords(words);
    if (tempoChoice) return tempoWords(words);
    if (state !== 'work' && state !== 'pause' && !lesson && toLogic(words)) return chooseTempo(lastTake.bpm, lastTake);
    if (cameraOn() && /^(ok|okay|好了|好|拍吧|可以了)[.!。]?$/i.test(words)) return takePhoto();
    if (/(let me show you|show you something|看一下这个|给你看|看看这个)/i.test(words)) return openCamera();
    if (state === 'work' && playing && (STOP.test(words) || ENOUGH.test(words))) return stopTask('Okay, we’re done playing. I turned the camera off.');
    if (STOP.test(words)) return state === 'work' || state === 'pause' ? stopTask() : stopSession();
    if (/^(pause|wait|暂停)[.!。]?$/i.test(words) && state === 'work') return pauseTask();
    if (/^(resume|continue|go on|keep going|继续)[.!。]?$/i.test(words) && state === 'pause') return send(langOf(words) === 'zh' ? '从上次停下的地方继续。' : 'Continue where you left off.');
    send(words);
  }

  let handsOff = false, lastRun = null, playing = false;
  let asking = 0, posting = null;                        // which request is the latest, and the one being handed over
  async function send(words) {
    if (links && linkOf(links.use).state === 'new') { wanted = words; return linkStart(links.use); }      // the very first request: connect first, then do it
    if (offer && offer.text) laterOffer = offer;        // your notes stay reachable from the home screen
    offer = null;                                       // an old offer isn't what your next "yes" is about
    hideDetails();
    if (earsTimer && !always) stopWaiting();            // you typed it instead
    $('entry').blur();
    tell({type: 'submitted'}); // in the app: release the keyboard and give focus back to the app you were using
    if (state === 'work' && runId) await cancelRun(); // a correction mid-task: stop new actions, then apply it
    const mine = ++asking;
    if (posting) await posting;                         // the request before is only just starting: it stops itself first
    if (mine !== asking) return;
    awake = false;                                      // the next request needs the name again
    stopPreview();
    setTimeout(clearCaption, 900);                      // long enough to see what was heard; the task shows it too
    if (!session) sessionTasks = 0;
    if (!session && !flowGo) workflow = '';             // a new conversation
    flowGo = false;
    pillWords = '';
    request = words;
    steps = 0;
    step = 'Starting';
    state = 'work';
    pct = 6;
    text('Working on it', 'Thinking…');
    options([]);
    renderTask();
    update();
    const me = handing = {tidy: false};
    posting = (async () => {
      const r = await api('/api/run', {text: words, session, photo: photoReady, workflow}).catch(() => ({status: 0}));
      if (mine !== asking && r.run) await api('/api/stop', {run: r.run, tidy: me.tidy}).catch(() => {});      // Stop was pressed before its number was known
      if (handing === me) handing = null;
      if (r.session && !me.tidy) session = r.session;            // a correction belongs to the same conversation
      return r;
    })();
    const res = await posting;
    posting = null;
    if (mine !== asking) return;
    photoReady = false;
    if (res.status !== 200) {
      return failed(res.status === 409 ? 'I’m still finishing the last request.' :
        res.status === 0 ? 'The Beluga server isn’t running.' : (res.error || 'Something went wrong.'));
    }
    runId = res.run;
    voiceLang = langOf(words);
    listenTo(runId);
  }

  if (native) {               // messages from Beluga's own server: a request to start, or a spot to circle
    new EventSource('/api/panel').onmessage = m => {
      const msg = JSON.parse(m.data);
      if (msg.kind === 'ask') { if (msg.fresh) session = null; heard(msg.text); }
      if (msg.kind === 'notes') onNotes(msg);
      if (msg.kind === 'learned') showLearned(msg);
      if (msg.kind === 'flows') flowsFresh();
      if (msg.kind === 'take') pendingTake = msg.take;  // a recording's notes, shown once Beluga has finished answering
      if (msg.kind === 'book') pendingBook = msg;       // opens once Beluga has finished answering
      if (msg.kind === 'card') tell({type: 'card', text: msg.text, seconds: msg.seconds});
      if (msg.kind === 'aside') tell({type: 'aside'});   // Beluga needs to click something under its own pill
      if (msg.kind === 'point') tell({type: 'overlay', x: msg.x, y: msg.y, label: msg.label});
    };
  }

  // What Beluga just learned from a correction or a problem, with a way to take it back.
  let learnedTimer = null, learnedNew = [];
  function showLearned(m) {
    learnedNew = learnedNew.filter(l => l.id !== m.id).concat(m);
    const box = $('learned'), undo = document.createElement('button'), words = document.createElement('div'), b = document.createElement('b');
    b.textContent = tr(m.skill ? 'Learned, and added to “' + m.skill + '”' : 'Learned for next time');
    words.append(b, document.createElement('br'), m.text);
    undo.type = 'button';
    undo.textContent = tr('Undo');
    undo.onclick = async () => { await api('/api/learn', {what: 'undo', id: m.id}).catch(() => {}); learnedOver(); };
    const all = document.createElement('button');
    all.type = 'button';
    all.textContent = tr('See all');
    all.onclick = () => window.belugaLearned();
    if (learnedNew.length > 1) b.textContent = lang === 'zh' ? '学会了 ' + learnedNew.length + ' 件事' : 'Learned ' + learnedNew.length + ' things for next time';
    box.replaceChildren(words, ...(learnedNew.length > 1 ? [all] : [undo, all]));
    box.classList.remove('hide');
    clearInterval(learnedTimer);
    let seen = 0;                                       // it stays until the open panel has shown it for 45 seconds, however long it was small
    learnedTimer = setInterval(() => { if (!mini && !document.hidden && ++seen >= 45) learnedOver(); }, 1000);
  }
  function learnedOver() {
    clearInterval(learnedTimer);
    learnedNew = [];
    $('learned').classList.add('hide');
  }
  let sessionTasks = 0;       // long conversations get slower and use more of your plan: say so every 15 tasks
  function longSession() {
    sessionTasks += 1;                                  // send() starts again from 0 in a new conversation
    return sessionTasks % 15 === 0 ? 'That’s ' + sessionTasks + ' tasks in one conversation. Start over keeps me quick.' : '';
  }

  function listenTo(id) {
    if (stream) stream.close();
    stream = new EventSource('/api/stream?run=' + id);
    stream.onmessage = m => { if (id === runId) onEvent(JSON.parse(m.data)); };
    stream.onerror = () => { if (id !== runId) stream.close(); };
  }

  function onEvent(ev) {
    if (ev.session) session = ev.session;
    if (ev.kind === 'start' || ev.kind === 'hands_off') {     // "don't take my cursor": you may move the mouse freely
      handsOff = !!(ev.kind === 'start' ? ev.hands_off : ev.on);
      if (ev.kind === 'hands_off') tell({type: 'working', on: true, handsOff});
      if (handsOff && state === 'work') text('Working in the background', 'Your mouse and keyboard stay yours.');
    }
    if (ev.kind === 'dictate') pendingDictation = true;
    if (ev.kind === 'hum') pendingHum = {bpm: ev.bpm, note: ev.note};
    if (ev.kind === 'step') {
      playing = /^game_/.test(ev.tool) || (playing && ev.tool === 'live_camera');
      if (ev.n === 1) {                                // a real task has started (not background speech)
        say('ack');                                    // "Got it, I'm on it."
        mini = true;                                   // get out of the way while working
        tell({type: 'working', on: true, handsOff});             // Escape twice stops it; your mouse stays yours and changes nothing
        update();
      } else narrate(ev.tool);
      steps = ev.n;
      step = ev.label;
      pct = Math.min(92, 6 + steps * 7);
      renderTask();
    } else if (ev.kind === 'think' && state === 'work') {
      $('subtitle').textContent = tr('Thinking: ' + short(ev.text, 90));
    } else if (ev.kind === 'say' && state === 'work') {
      $('subtitle').textContent = short(ev.text, 90);
    } else if (ev.kind === 'blocked' && state === 'work') {
      $('subtitle').textContent = short(ev.text, 90);
    } else if (ev.kind === 'done') {
      stream.close();
      lastRun = runId;
      runId = null;
      if (ev.stopped) return;
      if (!(ev.ok && (pendingDictation || pendingHum || pendingTake || pendingBook || pendingNotes || ev.text.trim() === 'IGNORE'))) say(!ev.ok ? 'failed' : /[?？]\s*$/.test(ev.text) ? 'question' : 'done');
      mini = false;                                    // open again to show the result
      tell({type: 'working', on: false});
      if (ev.ok && ev.text.trim() === 'IGNORE') return ignored();
      takeAside = null;
      if (!ev.ok) dropPending();
      if (ev.ok && pendingDictation) return enterDictation(ev);
      if (ev.ok && pendingHum) return enterHum(pendingHum.bpm, pendingHum.note || null);
      if (ev.ok && pendingTake) { const take = pendingTake; pendingTake = null; return showTake(take); }
      pendingTake = null;
      if (ev.ok && pendingBook) return openBook();
      if (pendingNotes) return enterNotes();
      ev.ok ? finished(ev) : failed(ev.text, ev);
    }
  }

  let handing = null, notesDropped = false;                 // handing: the request that is just being handed over, and whether you called it off
  function dropPending() { pendingHum = pendingTake = pendingBook = null; pendingDictation = false; }
  async function cancelRun(tidy) {
    asking += 1;
    if (handing) handing.tidy = !!tidy;
    dropPending();
    if (pendingNotes) { pendingNotes = null; notesDropped = true; api('/api/notes/stop', {}).catch(() => {}); }      // 7. it had already begun to listen
    const id = runId;
    runId = null; // from now on, replies from that run are ignored
    if (stream) stream.close();
    if (id) await api('/api/stop', {run: id, tidy: !!tidy}).catch(() => {});
  }

  // ---- states (same names and look as the mockup) --------------------------
  renderTask = function () {
    $('task').classList.remove('hide');
    $('appIcon').innerHTML = icon('logo');
    $('appIcon').style.background = 'linear-gradient(140deg,#8db9fb,#9983e8)';
    $('taskTitle').textContent = short(request);
    $('taskSub').textContent = tr(step).replace(/…$/, '') + (state === 'work' ? '…' : '');
    $('track').classList.remove('hide');
    $('progress').style.width = pct + '%';
    $('interrupt').classList.remove('hide');
    $('interrupt').innerHTML = icon('pause');
    $('interrupt').onclick = pauseTask;
    showMini();
  };

  function ignored() {          // it wasn't meant for Beluga: go back to listening without a word
    if (takeAside) { state = 'listen'; return showTake(takeAside, true); }
    if (always) return waiting();
    state = 'listen';
    $('task').classList.add('hide');
    text('I’m listening…', 'Go ahead. I’ll start when you finish.');
    options([]);
    update();
  }

  // One clear line on top; anything longer goes in a small scrolling box under it.
  function headAndRest(answer) {
    const t = answer.replace(/\*\*|__|`/g, '').replace(/^\s*[-*]\s+/gm, '• ').replace(/^#+\s*/gm, '').trim();
    if (t.length <= 150 && !t.includes('\n')) return [t, ''];
    const first = (t.match(/^[^\n]*?[.!?。！？](?=\s|$|[\u3400-\u9fff])/) || [t.split('\n')[0]])[0].trim();
    const rest = t.slice(first.length).trim();
    const question = (rest.match(/[^.!?。！？\n]*[?？]$/) || [''])[0].trim();      // a question at the end must be seen
    return [question && first.length + question.length < 170 ? first + ' ' + question : first, rest];
  }

  function finished(ev) {
    state = 'done';
    pct = 100;
    renderTask();
    $('track').classList.add('hide');
    $('interrupt').classList.add('hide');
    const asking = /[?？]\s*$/.test(ev.text);
    if (always && asking) stayAwake(15000);              // answering Beluga's question needs no name
    $('appIcon').innerHTML = icon(asking ? 'logo' : 'check');
    $('appIcon').style.background = asking ? 'linear-gradient(140deg,#8db9fb,#9983e8)' : 'linear-gradient(140deg,#72d5bd,#65b9cc)';
    const [line, details] = headAndRest(ev.text);
    sumBox.textContent = details;
    sumBox.classList.toggle('hide', !details);
    text(line, asking ? (live ? 'Just answer — I’m still listening.' : 'Click the mic to answer.') :
      longSession() || (always ? 'Say “Beluga” if you need anything else.' : live ? 'Anything else? I’m still listening.' : 'Ask a follow-up or click Done.'));
    $('taskSub').textContent = ev.steps + (ev.steps === 1 ? ' step · ' : ' steps · ') + Math.round(ev.seconds) + ' s';
    const stuck = /\b(couldn['’]t|can['’]t|cannot|wasn['’]t able|unable|don['’]t know how)\b|没能|无法|不会|做不到/i.test(line);   // a chance to learn it
    options(asking ? [] : [['Done', () => (live ? listen() : idle())], ...(stuck ? [['Teach me how', () => window.belugaTeach(short(request, 60))]] : []), ...(ev.steps >= 3 && !lesson ? [['Continue this task', () => continueTalk(session)]] : []), ...(ev.steps >= 5 && !workflow && !lesson && !stuck ? [['Save as workflow', () => flowFrom(lastRun)]] : []), ['Start over', startOver]]);
    if (lesson && lesson.stage === 'trying') lessonTried(ev);
    update();
  }

  function failed(message, ev) {
    if (lesson && lesson.stage === 'trying') lesson = null;
    state = 'done';
    renderTask();
    $('track').classList.add('hide');
    $('interrupt').classList.add('hide');
    text('I couldn’t finish that.', message);
    $('taskSub').textContent = ev ? ev.steps + ' steps · stopped' : 'Not started';
    const lost = /isn't signed in|I can't find (Claude Code|Codex)/.test(message);
    if (lost) linksLoad();
    options([...(lost && links ? [['Reconnect', () => { wanted = request; linkStart(links.use); }]] : []), ['Try again', () => send(request)], ...(ev && ev.steps && !lesson ? [['Continue this task', () => continueTalk(session)]] : []), ['Teach me how', () => window.belugaTeach(short(request, 60))], ['Done', () => (live ? listen() : idle())]]);
    update();
  }

  window.belugaStop = () => stopSession();          // Escape twice
  pauseTask = async function () {
    tell({type: 'working', on: false});
    await cancelRun();
    state = 'pause';
    text('Okay, I’ve paused.', live ? 'Tell me what to change, or say “resume”.' : 'Type what to change, or “resume”.');
    $('taskSub').textContent = 'Paused after ' + steps + ' steps';
    $('track').classList.add('hide');
    $('interrupt').classList.add('hide');
    options([]);                                        // say or type what to change, or "resume"; the square button ends it
    update();
  };

  listen = function () {
    if (always && !awake) return waiting();
    stopTimer();
    clearCaption();
    hideDetails();
    state = 'listen';
    mini = false;
    $('task').classList.add('hide');
    text('I’m listening…', 'Go ahead. I’ll start when you finish.');
    options([]);
    if (!live) micStart(); else update();
  };

  const baseIdle = idle;
  idle = function () {
    if (hum || tempoChoice) dropScreen();
    clearCaption();
    hideDetails();
    if (always && !resting) return waiting();
    baseIdle();
    if (!live && meter) meterStop();                     // home with the mic off means it's really off
    if (!resting) options(homeOptions());
  };
  document.querySelector('svg[width="0"]').insertAdjacentHTML('beforeend', '<symbol id="teach" viewBox="0 0 24 24"><path d="M3 9l9-4 9 4-9 4zM7 11v4.5c2.8 2.2 7.2 2.2 10 0V11M21 9v5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></symbol>');
  const TEACH = ['Teach Beluga a task', () => window.belugaTeach(), 'teach'];   // always in sight when nothing is going on

  stopSession = async function () {
    if (noting && (state === 'work' || state === 'pause')) return stopTask();      // a request made during the notes: the notes go on
    if (noting) return finishNotes();                   // Stop ends the notes properly, summary included
    if (lesson && lesson.stage === 'trying') lesson = null;
    dictation = false;                                  // what you say next isn't for typing
    dictated = '';
    if (always) {                                       // Stop ends the task; pressed while waiting, it turns always on off
      if (state === 'idle') return window.belugaAlways(false);
      if (state === 'work' || state === 'pause') say('stopped');
      tell({type: 'working', on: false});
      dropSegment();
      await cancelRun(true);
      session = null;
      mini = false;
      return waiting();
    }
    micStop(); // the mic closes first, before anything else
    tell({type: 'working', on: false});
    const working = state === 'work' || state === 'pause';
    await cancelRun(true);
    session = null;
    photoReady = false;
    api('/api/photo/forget').catch(() => {});
    if (working) {
      say('stopped');
      state = 'done';
      $('track').classList.add('hide');
      $('interrupt').classList.add('hide');
      text('Session stopped', 'The microphone is off.');
      $('taskSub').textContent = 'Stopped after ' + steps + ' steps';
      options([['Dismiss', idle]]);
      update();
    } else if (state === 'done') {
      update();
    } else {
      const wasMini = mini;
      idle();
      mini = wasMini;
      update();
    }
  };

  // The mic button is only about listening: a task that is running goes on without it.
  function dropScreen() {                                  // another screen takes over: the hum or its notes are put away
    if (lesson && lesson.stage === 'record') { clearInterval(teachTimer); lesson = null; api('/api/teach/cancel').catch(() => {}); }
    if (hum) humStop(hum);
    hum = null;
    hushHum();
    if (tempoChoice) leaveTake();
    takeAside = null;
    humSteps();
  }
  const busyScreen = () => !!(hum || tempoChoice || idiom || (lesson && lesson.stage !== 'trying'));      // you're in the middle of something on the panel
  function micOff() {
    if (busyScreen()) {
      if (always) { always = false; try { localStorage.setItem('beluga-always', '0'); } catch (_) {} tell({type: 'always', on: false}); showMode(); }
      return micStop();
    }
    if (noting && (state === 'work' || state === 'pause')) { if (!noting.paused) pauseNotes(); return; }      // the mic goes off; the task and the notes so far stay
    if (noting || state === 'idle' || state === 'listen') return stopSession();
    if (always) window.belugaAlways(false);
    micStop();
    if (state === 'work') $('subtitle').textContent = tr('The mic is off. I’m still working on it.');
    if (state === 'done') $('subtitle').textContent = tr('Ask a follow-up or click Done.');
  }
  async function stopTask(said, talking) {
    if (lesson && lesson.stage === 'trying') lesson = null;
                         // ends the task and closes the camera if it's showing; the mic stays as it is
    if (state !== 'work' && state !== 'pause') return;
    tell({type: 'working', on: false});
    if (!talking) dropSegment();                        // you may still be saying what to do instead
    await cancelRun(true);
    say('stopped', talking);
    state = 'done';
    mini = false;
    $('track').classList.add('hide');
    $('interrupt').classList.add('hide');
    text(said ? said : 'Okay, I stopped.', live && !always ? 'What next? I’m still listening.' : always ? 'Say “Beluga” if you need anything else.' : 'Ask a follow-up or click Done.');
    $('taskSub').textContent = 'Stopped after ' + steps + ' steps';
    options([['Done', () => (live ? listen() : idle())], ...(steps && session && !lesson ? [['Continue this task', () => continueTalk(session)]] : [])]);
    update();
  }
  $('mic').onclick = () => {
    if (hum && hum.stage === 'sing') return finishTake();      // the square means "I'm done" while you hum
    if (hum && hum.stage === 'count') return cancelHum();
    if (earsTimer) { stopWaiting(); return busyScreen() || state === 'work' ? update() : idle(); }      // a second click while it gets ready: you changed your mind
    return live ? micOff() : state === 'idle' && !busyScreen() ? listen() : micStart();      // a lesson or a game stays where it was
  };
  // Typing: the bar comes when you start to type, or from the Beluga menu, and goes when you're done with it.
  function typeBar(on) {
    if ($('form').classList.contains('solo') === !on) return;
    $('form').classList.toggle('solo', !on);
    if (on) $('entry').focus(); else { $('entry').value = ''; $('entry').blur(); entryChanged(); }
  }
  window.addEventListener('keydown', e => {                    // before anything else on the page hears of it: Escape only closes the bar
    if (e.key === 'Escape' && !$('form').classList.contains('solo')) { e.preventDefault(); e.stopImmediatePropagation(); typeBar(false); }
  }, true);
  window.belugaType = () => { mini = false; update(); tell({type: 'focus'}); typeBar(true); };
  document.addEventListener('keydown', e => {
    const at = e.target;
    if (e.key.length !== 1 || e.key === ' ' || e.metaKey || e.ctrlKey || e.altKey || mini || /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName) || at.isContentEditable) return;
    typeBar(true);                                             // the letter itself lands in the bar
  });
  $('entry').addEventListener('blur', () => setTimeout(() => { if (!$('entry').value.trim() && document.activeElement !== $('entry') && !dictating) typeBar(false); }, 150));
  $('miniStop').onclick = $('halt').onclick = () => stopTask();
  $('form').onsubmit = e => {
    e.preventDefault();
    const s = $('entry').value.trim();
    if (!s) return;
    $('entry').value = '';
    entryChanged();
    typeBar(false);
    learnVoice(s, lesson ? 'taught' : 'typed');
    heard(s);
  };

  // ---- permissions (first launch, and whenever one is missing) -------------
  const PERMS = [
    ['microphone', 'Microphone', 'to hear you after you click the mic'],
    ['camera', 'Camera', 'to see what you hold up, like your phone'],
    ['speech', 'Speech Recognition', 'to turn what you say into a request'],
    ['accessibility', 'Accessibility', 'to click, type and use ⌘B'],
    ['screen', 'Screen Recording', 'to see where to click'],
  ];
  let armed = false;
  async function arm() {                       // always on was left on: start waiting as soon as Whisper is ready
    if (localStorage.getItem('beluga-always') !== '1') return;
    for (let i = 0; i < 120; i++) {
      const h = await fetch('/api/health').then(r => r.json()).catch(() => null);
      if (useWhisper) break;                                // not before this page knows it too
      await new Promise(r => setTimeout(r, 1000));
    }
    if (!always && state === 'idle') window.belugaAlways(true);
  }
  let perms = null, onboarding = false, settingsVisited = false;

  window.belugaPermissions = p => {
    perms = p;
    const missing = PERMS.filter(([k]) => !p[k].ok);
    if (p.first && !first) first = firstLeftAt(p);
    if (first) return first === 'allow' || firstBox.classList.contains('hide') ? firstShow() : undefined;
    if (!armed && p.microphone.ok) { armed = true; arm(); }
    if (!missing.length) {
      if (settingsOpen) return showPermissions([]);
      if (onboarding || p.first) {
        onboarding = false;
        tell({type: 'onboarded'});
        idle();
        text('You’re all set', 'Click the mic and tell me what to do.');
      }
      return;
    }
    if (state === 'work' || permsDismissed) return; // never over a task, and not again after "Not now"
    onboarding = true;
    showPermissions(missing);
  };

  let permsDismissed = false;
  function allowAll() {
    settingsVisited = true;
    tell({type: 'permission-all'});   // macOS dialogs one after another, then System Settings for the rest
  }
  let settingsOpen = false;
  window.belugaSettings = () => {     // Settings… in the Beluga menu
    onboarding = true;
    settingsOpen = true;
    mini = false;                     // also when Beluga is minimized
    if (perms) showPermissions(PERMS.filter(([k]) => !perms[k].ok));
    tell({type: 'permissions'});
  };

  function showPermissions(missing) {
    if (!missing.length) {
      text('All permissions are on', 'Beluga can hear you, see the screen and use your apps.');
      options([['Edit apps Beluga can’t use', () => tell({type: 'edit-blocked'})], ['Done', () => { onboarding = false; settingsOpen = false; live ? listen() : idle(); }]]);
      return update();
    }
    stopTimer();
    state = 'idle';
    mini = false;
    $('task').classList.add('hide');
    const next = missing[0];
    text(missing.length === PERMS.length ? 'Before we start' : missing.length === 1 ? 'One more step' : 'A few more steps',
      tr('Beluga needs ' + next[1] + ' ' + next[2] + '.') +
      (['accessibility', 'screen'].includes(next[0]) ? (lang === 'zh' ? '' : ' ') + tr('Turn Beluga on in System Settings, then click Restart Beluga.') : ''));
    const rows = PERMS.map(([k, label]) => perms[k].ok
      ? [label + ' allowed', () => {}, 'check']
      : ['Allow ' + label, () => {
          if (['accessibility', 'screen'].includes(k)) settingsVisited = true;
          tell({type: 'permission', name: k});
        }]);
    if (missing.length > 1) rows.unshift(['Allow all', allowAll]);
    if (settingsVisited) rows.push(['Restart Beluga', () => tell({type: 'restart'})]);
    rows.push(['Not now', () => { onboarding = false; settingsOpen = false; permsDismissed = true; if (first) return firstNext(); live ? listen() : idle(); }]);
    options(rows);
    update();
  }

  // ---- the waveform follows the real microphone level ----------------------
  let opening = false, meter = null, micLevel = 0, resting_ = () => false;
  // The microphone as it is, at its own speed. Two things were measured on a real Mac: opened at the speakers' rate (44,100) while the mic runs at
  // 48,000, macOS hands the page pure silence; and with echo cancellation, a voice comes out at a quarter of its loudness, sometimes less. So each
  // way of opening it is tried until sound really arrives, and the one that worked is tried first the next time.
  const RAW = {echoCancellation: false, noiseSuppression: false, autoGainControl: false};
  const MICS = [{...RAW, sampleRate: 48000}, {...RAW, sampleRate: 44100}, RAW, {echoCancellation: true, noiseSuppression: true, autoGainControl: true}];
  let micWay = 0;
  try { micWay = Math.min(MICS.length - 1, parseInt(localStorage.getItem('beluga-mic'), 10) || 0); } catch (_) {}
  async function micOrder() {                               // the microphone's own speed, from macOS; other apps such as Logic can change it
    const r = await Promise.race([fetch('/api/mic').then(x => x.json()).catch(() => ({})), new Promise(ok => setTimeout(() => ok({}), 250))]);
    const first = r.rate === 48000 ? 0 : r.rate === 44100 ? 1 : micWay;
    return {rate: r.rate || 0, ways: [first, ...MICS.keys()].filter((w, k, all) => all.indexOf(w) === k)};
  }
  function wire(stream) {                                    // the stream's path into Beluga; nothing is heard from it yet
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    const source = ctx.createMediaStreamSource(stream);
    source.connect(analyser);
    const tap = ctx.createScriptProcessor(2048, 1, 1), mute = ctx.createGain();   // runs even while Beluga is hidden
    mute.gain.value = 0;
    const rumble = ctx.createBiquadFilter();           // fans, traffic and desk bumps sit below a voice
    rumble.type = 'highpass';
    rumble.frequency.value = 160;
    source.connect(rumble);
    rumble.connect(tap);
    tap.connect(mute);
    mute.connect(ctx.destination);
    if (ctx.state !== 'running') ctx.resume().catch(() => {});
    const m = {stream, ctx, analyser, source, mute, rate: ctx.sampleRate, at: 0, buf: new Float32Array(analyser.fftSize), freq: new Uint8Array(analyser.frequencyBinCount)};
    m.real = new Promise(ok => {                             // a room is never perfectly silent: the first sample that isn't zero is the microphone
      tap.onaudioprocess = e => {
        const x = e.inputBuffer.getChannelData(0);
        if (!m.at && x.some(v => v !== 0)) { m.at = performance.now(); ok(true); }
        if (m.at) hearSound(x, ctx.sampleRate);
      };
      setTimeout(() => ok(false), 1200);
    });
    return m;
  }
  const unwire = m => { m.stream.getTracks().forEach(t => t.stop()); m.ctx.close().catch(() => {}); };
  async function meterStart() {
    if (meter || opening || !navigator.mediaDevices) return;
    opening = true;
    const from = performance.now(), tried = [];
    let blocked = false;
    micSign();
    try {
      const {rate, ways} = await micOrder();
      for (const way of [...ways, ways[0]]) {
        if (!live) return;                                   // Stop was pressed meanwhile
        let stream = null;
        try { stream = await navigator.mediaDevices.getUserMedia({audio: MICS[way]}); } catch (e) { tried.push(way + ' ' + e.name); if (e.name === 'NotAllowedError') { blocked = true; break; } continue; }
        const m = wire(stream), ok = live && await m.real;
        if (!live) return unwire(m);
        if (!ok) { tried.push(way + ' silent'); unwire(m); continue; }
        meter = m;
        micWay = way;
        try { localStorage.setItem('beluga-mic', String(way)); } catch (_) {}
        stream.getAudioTracks().forEach(t => { t.onended = () => { if (meter && meter.stream === stream) soundAt = heardAt = meter.at = -1e6; }; });   // taken away: open it again
        tell({type: 'log', text: 'mic: hears after ' + Math.round(performance.now() - from) + ' ms, way ' + way + ', microphone at ' + (rate || '?') + (tried.length ? ', after ' + tried.join(', ') : '')});
        readLevel();
        return;
      }
      tell({type: 'log', text: 'mic: nothing arrives after ' + Math.round(performance.now() - from) + ' ms: ' + tried.join(', ')});
      live = false;                                          // never a button that says it listens when it doesn't
      if (state === 'listen' && !busyScreen()) state = 'idle';
      stopPreview();
      text(blocked ? 'The microphone is blocked' : 'I can’t hear the microphone.', blocked ? 'Allow Microphone for Beluga, then click the mic again.' : 'Another app may be using it. Click the mic to try again.');
    } finally {
      opening = false;
      micSign();
      update();
    }
  }
  // Until real sound arrives the button turns, and the words say so: what you say before that would be lost.
  const starting = () => live && useWhisper && !meter;
  const STARTING = 'One moment, the mic is starting…';
  let before = null;
  function micSign() {
    const on = starting();
    if (on && !before && state !== 'work' && !hum) {
      before = [$('headline').textContent, $('subtitle').textContent];
      $('headline').textContent = tr(STARTING);
      $('subtitle').textContent = tr('Wait until the button turns pink.');
    } else if (!on && before) {
      if ($('headline').textContent === tr(STARTING)) [$('headline').textContent, $('subtitle').textContent] = before;
      before = null;
    }
  }
  function readLevel() {
    if (!meter) return;
    meter.analyser.getFloatTimeDomainData(meter.buf);   // the microphone signal itself
    meter.analyser.getByteFrequencyData(meter.freq);    // its loudness by pitch, for the pill
    let sum = 0;
    for (let i = 0; i < meter.buf.length; i++) sum += meter.buf[i] * meter.buf[i];
    const target = Math.min(1, Math.sqrt(sum / meter.buf.length) * 7);
    micLevel = micLevel * 0.65 + target * 0.35; // smooth, so it rises and falls like a voice
    drawMiniBars();
    if (resting_() && !mini) setTimeout(readLevel, 250); else requestAnimationFrame(readLevel);
  }
  function meterStop() {
    if (meter) {
      meter.stream.getTracks().forEach(t => t.stop()); // the mic light goes off at once
      meter.ctx.close().catch(() => {});
      meter = null;
    }
    micLevel = 0;
    drawMiniBars();
  }

  // ---- hearing: cut speech into requests at pauses; Whisper on this Mac turns it into words ---
  // While you talk, the words so far are read again and again, so the caption fills in and corrects itself.
  // While Beluga works and the mic is on, people may be talking about anything. Their words interrupt the task only when they are an
  // instruction about it. First a quick look here; only words that might be one go to the model, with the task, for a yes or no.
  // "Stop" in the ways people say it, about what Beluga does: never "stop by the store", nor 别吃了 to a child.
  const DOING = '(?:counting|typing|writing|clicking|working|playing|scrolling|adding|moving|doing (?:it|that|this))';
  const STOP_EN = new RegExp('^[^\\p{L}\\p{N}]*(?:(?:ok|okay|please|beluga|hey|no|just)[^\\p{L}\\p{N}]+)*stop(?:[^\\p{L}\\p{N}]+(?:it|that|now|please|stop|' + DOING + '))*[^\\p{L}\\p{N}]*$', 'iu');
  const STOP_ZH = /^[\s,，。!！]*(?:好了?|行了?|够了|白鲸|先|快|请)?[\s,，]*(?:停(?:止|下来?|一下)?|(?:别|不要|不用)再?(?:数|写|打|做|弄|搞|点|输入|打字|继续)(?:下去)?)(?:了|吧|啊)*[\s,，。!！]*(?:停[吧了]?)?[\s,，。!！]*$/;
  const STOP = {test: words => STOP_EN.test(words) || STOP_ZH.test(words)};
  const ENOUGH = /\b(let'?s (stop|finish|end|quit)|stop (playing|the game)|that'?s enough|no more|(i'?m|we'?re) done|enough for (now|today))\b|不玩了|不来了|结束吧|到这(里|儿)?吧|(停|算)了?吧/i;
  const HANDS = /^([^\p{L}\p{N}]|rock|paper|scissors?|shoot|one|two|three|go|yes|yay|no|oh|wow|ha|haha|again|石头|剪刀|布|出|一|二|三|耶|哈)+$/iu;   // what people say while playing
  const ORDER = /\b(wait|actually|hold on|cancel|instead|change|make|use|add|remove|delete|put|pick|try|don'?t|do not|skip|also|not that|the other|go back|again|undo|only|rather|should be|wrong|stop|enough|finish|done|just|write|type|count)\b|^no\b|写|数|停|等一下|等等|不对|不是|错了|改|换|加|删|不要|别|用|先|再|还要|只要|重新|跳过|取消/i;
  const SMALL = /^(the|a|an|and|or|of|to|in|on|at|for|with|my|me|it|is|that|this|please|can|you|i|then)$/;
  function mayBeAboutTask(words) {
    if (playing && HANDS.test(words)) return false;
    const of = t => new Set((t.toLowerCase().match(/[a-z0-9']+|[\u3400-\u9fff]{2}/g) || []).filter(w => !SMALL.test(w)));
    const task = of(request);
    return STOP.test(words) || ENOUGH.test(words) || ORDER.test(words) || [...of(words)].some(w => task.has(w));
  }
  // A plain order that starts like a correction. It counts unless the model says no, so a slow or missing answer never leaves you unheard.
  const CORRECTS = /^[^\p{L}\p{N}]*(actually|wait|hold on|no|stop|instead|just|only|等一下|等等|不对|不是|停|别|不要).*(stop|make|write|type|add|use|put|change|remove|delete|instead|don'?t|skip|停|写|数|打|改|换|加|删|用|做)/iu;
  async function aboutTask(words) {
    const id = runId, from = performance.now();
    const slow = new Promise(r => setTimeout(() => r({slow: true}), CORRECTS.test(words) ? 3500 : 12000));
    const r = await Promise.race([api('/api/relevant', {text: words, run: id}).catch(() => ({slow: true})), slow]);
    const yes = r.slow ? CORRECTS.test(words) : !!r.relevant;
    tell({type: 'log', text: 'heard during a task: ' + words.length + ' letters, ' + (yes ? 'about the task' : 'not about it') + (r.slow ? ' (no answer in time)' : '') + ', ' + ((performance.now() - from) / 1000).toFixed(1) + ' s'});
    return yes && state === 'work' && runId === id;
  }
  const PAUSE = 2500, LONGER = 4500, SHORT = 1100, BLIP = 200, NO_NEW_WORDS = 2500;
  // There is no limit to how long you can talk. A long request is read in pieces, cut where you take a breath, and sent as one.
  const PIECE = 15000, LISTING = /[,，、][^,，、]+[,，、]|\b(grocer(y|ies)|shopping|to buy|items?|list)\b|买|清单|购物/i;
  // Reading speech is the hardest work this Mac does here. Nonstop, it gets hot within 15 seconds and runs at half speed, and then everything waits:
  // the answer, the clicks, the next sentence. So captions rest between readings, longer when the quick preview shows your words already or a task is
  // running, and a short stop for breath doesn't start the careful reading (it can't be called off, and what you say next would wait behind it).
  const HEAD_START = 900, REST = u => (previewRec && preview && state !== 'work' ? Math.max(2500, u.took * 3) : state === 'work' ? Math.max(1200, u.took * 2) : Math.max(300, u.took));
  // A pause for thought isn't the end. After "and…" or "so…" you get longer; where you say one phrase at a time (dictation, notes, a lesson, humming, a game) it's short.
  const UNFINISHED = /(?:[,，、:：;；…–-]|\.\.\.|(?:^|[^\p{L}])(?:and|or|but|so|then|because|if|when|that|which|with|for|to|of|in|on|at|from|the|a|an|my|your|i|you|we|is|are|can|want|need|um+|uh+|like|also|okay so|and then)[.…]*|(?:然后|还有|和|跟|或者|但是|因为|所以|如果|就是|那个|这个|嗯|呃|要|把|在|的话)[。.…]*)\s*$/iu;
  const pauseFor = u => (noting || dictation || idiom || lesson || hum || tempoChoice ? SHORT : (t => UNFINISHED.test(t) || LISTING.test(t) || LISTING.test(held))(u.final && u.final.res ? clear(u.final.res) : u.sure || preview) ? LONGER : PAUSE);
  const youTalk = () => !!held || !!(live && utt && performance.now() - utt.from > 250 && utt.peak > enough() && (!utt.quiet || performance.now() - utt.quiet < PAUSE));
  const TALK = () => (state === 'work' ? 150 : 350);      // anything shorter is a click or a cough
  let mimiSpeaking = false, utt = null, lead = [], level = 0, soundRate = 48000;
  function hearSound(samples, rate) {
    soundRate = rate;
    const x = new Float32Array(samples);
    let sum = 0;
    for (const v of x) sum += v * v;
    level = level * 0.3 + Math.min(1, Math.sqrt(sum / x.length) * 7) * 0.7;
    if (utt) utt.sound.push(x);
    else if (mimiSpeaking && state !== 'work') lead = [];           // Beluga's own last words aren't the start of yours
    else { lead.push(x); if (lead.length > 18) lead.shift(); }     // about 0.8 s of lead-in, so a soft first word isn't cut off
    floor = level < floor ? floor * 0.7 + level * 0.3 : Math.min(0.1, floor * 1.004 + 0.00001);      // how quiet it gets here, followed slowly upwards
    heardAt = performance.now();
    if (sum > 0) soundAt = heardAt;
    loudest = Math.max(loudest, level);
    segmentTick();
  }
  // How loud a voice has to be to count. A Mac with a low input volume makes every voice soft, so this follows the room: clearly above its
  // quietest, and once you've spoken, not far below your own voice, so that a TV across the room stays out.
  let floor = 0.01, voice = 0, voiceAt = 0, heardAt = 0, soundAt = 0, loudest = 0;
  function enough() {
    const mine = voice * Math.pow(0.5, Math.max(0, performance.now() - voiceAt - 120000) / 60000);      // forgotten slowly after two minutes
    return Math.min(Math.max(noting ? 0.07 : 0.16, floor * 2), Math.max(0.022, floor * 2.2 + 0.008, noting || asleep() ? 0 : mine * 0.2));
  }
  // The microphone can fall silent without a word: another app takes it, or macOS interrupts it. Then it's opened again.
  let reopened = 0;
  setInterval(() => {
    if (!live || !meter || humming || dictating) { if (!opening) reopened = 0; return; }
    const now = performance.now(), dead = now - Math.max(heardAt, meter.at) > 2000, mute = now - Math.max(soundAt, meter.at) > 4000;
    if (meter.ctx.state !== 'running') meter.ctx.resume().catch(() => {});
    if (useWhisper && !previewRec) startPreview();          // humming or notes stopped the live captions: they come back by themselves
    if (!dead && !mute) { if (now - meter.at > 8000) reopened = 0; return; }
    if (reopened >= 3) {
      if (state === 'listen') text('I can’t hear the microphone.', 'Another app may be using it. Click the mic to try again.');
      return;
    }
    reopened += 1;
    tell({type: 'log', text: 'mic: ' + (dead ? 'no sound arriving' : 'only silence') + ', opening it again (' + reopened + ')'});
    const p = previewRec;
    if (!dead) micWay = (micWay + 1) % MICS.length;
    stopPreview();
    meterStop();
    meterStart().then(() => { if (p && live) startPreview(); });
  }, 1000);
  function segmentTick() {
    if (!useWhisper || !live || !meter || (mimiSpeaking && state !== 'work') || humming) return;   // you can say "stop" over Beluga's own voice
    const now = performance.now();
    if (!utt) {
      if (level > enough()) startSegment(now);
      return;
    }
    utt.peak = Math.max(utt.peak, level);
    if (mimiSpeaking) utt.mimi = true;
    // Beside a loud fan it never gets quiet. After a few seconds the softest moment of this very stretch of sound tells how loud the room is.
    utt.least = Math.min(utt.least, level);
    const steady = now - utt.from > 2500 && level < utt.least * 1.6;
    // Other people, a TV or typing go on after you stop. What is far softer than you were in this very sentence isn't you.
    utt.levels.push(level);
    const you = noting ? 0 : [...utt.levels].sort((a, b) => a - b)[Math.floor(utt.levels.length * 0.85)];
    if (now - utt.from > 1200 && utt.peak < utt.least * 2.2) {      // flat sound is the room, never a voice: remembered, and not read, because Whisper makes up words from noise
      floor = Math.max(floor, Math.min(0.1, utt.least));
      if (utt.final) utt.final.drop();
      dropSegment();
      if (awake) stayAwake(8000);
      return;
    }
    const soft = steady || level < Math.max(Math.min(0.14, you * 0.15),
      Math.min(Math.max(noting ? 0.035 : 0.06, floor * 1.6), Math.max(0.014, floor * 1.9 + 0.006, utt.peak * 0.12)));
    if (soft) { utt.loud = 0; utt.quiet = utt.quiet || now; } else utt.loud = utt.loud || now;
    if (utt.quiet && (soft || now - utt.loud < BLIP)) {            // a key, a cup or a cough in your pause doesn't start it over
      if (now - utt.quiet > HEAD_START && !utt.final && !noting && utt.quiet - utt.from >= TALK()) utt.final = headStart(utt);   // a head start on the answer
      if (soft && now - utt.quiet > pauseFor(utt)) return endSegment(now, 'a pause');         // a pause ends the request
    } else { if (utt.quiet && now - utt.quiet > 500) utt.back = now; utt.quiet = 0; if (utt.final) { utt.kept = utt.final; utt.final.drop(); utt.final = null; } }   // they went on talking, or it's only noise
    // It never gets quiet, but the captions bring no new words: you're done. (A caption holds 80 pieces of words, so a long one can't tell.)
    if (!noting && utt.most && utt.most < 40 && utt.same >= 2 && utt.sameAt - utt.grewAt > NO_NEW_WORDS && !utt.quiet && utt.sameAt - utt.back > 600) {
      if (utt.kept && utt.kept.res && utt.kept.from >= utt.grewAt) utt.final = utt.kept;       // already read, with every word in it
      return endSegment(now, 'no new words');
    }
    const long = now - utt.from, still = utt.quiet ? now - utt.quiet : 0;
    if (long > (noting ? 20000 : 45000) || (!noting && long > PIECE && still > (long > 28000 ? 150 : 500))) return endSegment(now, 'a breath');      // the request goes on in the next piece
    if (!noting && !idiom && !utt.busy && !utt.final) {
      if (asleep()) { if ((utt.checked || 0) < 3 && now - utt.from > 800 && now - utt.readAt > 500) { utt.checked = (utt.checked || 0) + 1; hearSoFar(utt); } }      // its name comes first, so later words needn't be read
      else if ((utt.quiet || now) - utt.from > 350 && now - utt.readAt > REST(utt)) hearSoFar(utt);   // again and again while you talk
    }
  }
  function startSegment(now) {
    utt = {sound: lead, from: now, quiet: 0, final: null, busy: false, readAt: 0, checked: 0, sure: '', seen: '', awake: false, peak: 0, least: 9, over: false, mimi: mimiSpeaking,
           levels: [], loud: 0, most: 0, said: '', same: 0, sameAt: now, grewAt: now, back: now, took: 0, kept: null, id: ++turnNo};      // back: when you went on after a breath
    lead = [];
    clearTimeout(sleepTimer);
    preview = '';
    previewFrom = previewWords;
  }
  function dropSegment() { if (utt) utt.over = true; utt = null; lead = []; clearCaption(); }
  function wav(sound) {                        // 16 kHz mono, what Whisper wants
    const total = sound.reduce((n, x) => n + x.length, 0), all = new Float32Array(total), step = soundRate / 16000;
    let at = 0;
    for (const x of sound) { all.set(x, at); at += x.length; }
    let top = 0;
    for (const v of all) top = Math.max(top, Math.abs(v));
    const gain = top > 0.0005 && top < 0.5 ? Math.min(25, 0.5 / top) : 1;       // a soft voice is made as loud as a clear one before it's read
    const n = Math.floor(total / step), out = new DataView(new ArrayBuffer(44 + n * 2));
    const put = (o, t) => [...t].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
    put(0, 'RIFF'); out.setUint32(4, 36 + n * 2, true); put(8, 'WAVEfmt '); out.setUint32(16, 16, true);
    out.setUint16(20, 1, true); out.setUint16(22, 1, true); out.setUint32(24, 16000, true); out.setUint32(28, 32000, true);
    out.setUint16(32, 2, true); out.setUint16(34, 16, true); put(36, 'data'); out.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {              // average the samples in between, which also filters out hiss
      const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step));
      let v = 0;
      for (let k = a; k < b; k++) v += all[k];
      out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, gain * v / (b - a))) * 32767, true);
    }
    return new Blob([out], {type: 'audio/wav'});
  }
  let turnNo = Date.now(), lastTurn = '';
  function transcribe(sound, mode, said) {      // said: which sentence this is a piece of, so that its language is found out once
    const turn = ++turnNo, answer = fetch('/api/transcribe?mode=' + mode + (said ? '&said=' + said : ''), {method: 'POST', headers: {'Content-Type': 'audio/wav', 'X-Turn': String(turn)}, body: wav(sound)}).then(x => x.json());
    answer.drop = () => { answer.catch(() => {}); api('/api/transcribe/drop', {turn}).catch(() => {}); };
    return answer;
  }
  // Waiting for the name: a short sound is always read twice, because accents make the quick reader miss it ("Blue cat", "Dalurga").
  const perhaps = (res, seconds) => {
    if (!res || res.error || res.no_speech > 0.85) return false;
    const words = (res.text || '').trim();
    return !/^\W*blog/i.test(words) && (maybeName(words) || (seconds < 2.2 && tokens(words).length <= 5));
  };
  function clear(res) {                        // the words, or nothing when it wasn't clearly speech
    if (!res || res.error) return '';
    const much = tokens(res.text).length >= 6;                 // a whole sentence or a list is kept even when some of it was unclear: a few made-up words come from noise, not many
    return res.no_speech > (much ? 0.85 : 0.6) || res.logprob < (much ? -1.6 : -1.1) ? '' : (res.text || '').trim();
  }
  const hearWords = u => transcribe(u.sound.slice(), asleep() && !u.awake ? 'wake' : dictation ? 'dictation' : idiom ? 'idiom' : hum || tempoChoice ? 'hum' : 'command', u.id);
  function count(u, words, from) {             // from: when the sound that was read ended
    const said = tokens(words).map(plain).filter(Boolean), text = said.join(' ');
    if (said.length > u.most || !(u.said + ' ').startsWith(text + ' ')) { u.most = Math.max(u.most, said.length); u.said = text; u.grewAt = Math.max(u.grewAt, from); u.same = 0; }
    else { u.same += 1; u.sameAt = Math.max(u.sameAt, from); }
  }
  function headStart(u) {
    const from = performance.now(), reads = hearWords(u), sleeping = asleep() && !u.awake;
    reads.from = from;
    reads.then(res => { if (res && !res.error && !res.skipped && !sleeping) { count(u, clear(res), from); reads.res = res; } }).catch(() => {});
    return reads;
  }
  async function hearSoFar(u) {
    u.busy = true;
    const then = preview, sleeping = asleep() && !u.awake, from = performance.now();
    const res = await transcribe(u.sound.slice(), sleeping ? 'wake' : 'partial', u.id).catch(() => null);
    u.busy = false;
    u.readAt = performance.now();
    u.took = Math.min(1500, u.readAt - from);               // a busy Mac gets a rest between readings
    if (u.over || (utt && utt !== u)) return;            // the final words are there, or a new sentence has begun
    let words = sleeping && res && !res.error && res.no_speech < 0.85 ? (res.text || '').trim() : clear(res);
    if (!sleeping && res && !res.error && !res.skipped) count(u, words, from);
    if (!words) return;
    if (sleeping) {
      let called = wakeWord(words);
      if (!called && maybeName(words.slice(0, 18))) {     // an accent the quick reader misses: the careful one decides
        words = clear(await transcribe(u.sound.slice(), 'command').catch(() => null));
        if (u.over || (utt && utt !== u) || u.awake) return;
        called = wakeWord(words);
      }
      if (!called) return;
      u.awake = true;
      wakeUp();
      words = called.rest;
    } else if (u.awake) words = (wakeWord(words) || {rest: words}).rest;
    if (words && !u.mimi) setPreviewLang(langOf(words));
    if (state === 'work' && STOP.test(words) && !u.stopped) {     // "stop" counts at once, before the sentence is over
      u.stopped = true;
      stopTask('', true);
      return;
    }
    u.sure = words;
    u.seen = then;
    paint(u);
  }
  // Your words wait here until you're really done: reading them takes seconds, and if you go on talking meanwhile, it's all one request.
  let held = '', heldAt = 0, spokenAt = 0, reading = 0, heldTimer = 0, waitUntil = 0, lastRead = Promise.resolve();
  function hold(words) {
    held = held ? held + (CJK.test(held.slice(-1)) ? '' : ' ') + words : words;
    heldAt = performance.now();
    caption(held, true);
    clearInterval(heldTimer);
    heldTimer = setInterval(() => {
      const talking = utt && performance.now() - utt.from > 250 && (utt.sure || performance.now() - heldAt < 8000);      // a TV that goes on doesn't hold it for ever
      if (talking || reading || (live && performance.now() < waitUntil)) return;
      clearInterval(heldTimer);
      const all = held;
      held = '';
      if (all) { heard(all); spokenAt = state === 'work' ? performance.now() : 0; }
    }, 60);
  }
  async function endSegment(now, why) {
    reading += 1;
    const before = lastRead;
    if (why === 'a breath') waitUntil = now + LONGER;         // not the end: you get the time to go on
    const mine = readSegment(now, why, before);
    lastRead = mine.catch(() => {});
    try { return await mine; } finally { reading -= 1; }
  }
  async function readSegment(now, why, before) {
    const u = utt, shown = (u.sure && tokens(u.sure).length >= tokens(preview).length ? u.sure : preview), talked = (u.quiet || now) - u.from;
    utt = null;
    if (talked < TALK()) { clearCaption(); if (awake) stayAwake(8000); return; }   // just a click or a cough; but a quick "stop" counts
    if (noting) {                              // a conversation: Beluga writes notes, nothing here is a request
      return fetch('/api/notes/audio', {method: 'POST', headers: {'Content-Type': 'audio/wav', 'X-Began-Ms-Ago': String(Math.round(now - u.from))}, body: wav(u.sound)}).catch(() => {});
    }
    try {
      let res = await Promise.resolve(u.final || hearWords(u)).catch(() => null), words = clear(res);
      await before;                              // pieces of one request stay in order
      if (!words && !hum && !tempoChoice && !u.mimi && !asleep() && (preview || tokens(shown).length >= 3)) words = shown;      // what it showed you is never lost, even when the careful reading finds nothing
      if (hum && res && !res.error) {            // answers here are one short word: less certain than a sentence, but humming that began too early must not count as "ready"
        if (res.no_speech > 0.3) words = '';
        else if (!words && humAnswer(res.text || '')) words = res.text.trim();
      }
      if (!words && res && !res.error && res.no_speech < (hum ? 0.3 : 0.85) && (buttonSaid(res.text || '') || {}).press) words = res.text.trim();      // the name of a button that's right there
      u.over = true;
      lastTurn = asleep() && !u.awake ? '' : ('turn: ' + (talked / 1000).toFixed(1) + ' s of talking, ended by ' + why + ', words ' + (words ? 'there ' : 'missing ') +
        ((performance.now() - (why === 'a pause' ? u.quiet : u.grewAt)) / 1000).toFixed(1) + ' s after the last one');
      if (lastTurn) tell({type: 'log', text: lastTurn + (clear(res) ? '' : ' (read: ' + (!res ? 'no answer' : res.error ? 'an error' : tokens(res.text).length + ' words, no speech ' + res.no_speech + ', sure ' + res.logprob) + ', captions: ' + tokens(shown).length + ' words)')});       // numbers, never what was said
      if (!live && (!words || always || noting || dictation || idiom || lesson || hum || tempoChoice)) return clearCaption();      // otherwise you'd finished, and then turned the mic off
      if (tempoChoice && u.from < playUntil + 500 && !takeCommand(words) && !STOP.test(words) && !wakeWord(words)) return clearCaption();       // that was the melody playing, not you
      let called = (always || state === 'work') && wakeWord(words);
      if (asleep() && !u.awake) {
        const hint = words && state === 'work' && mayBeAboutTask(words), seconds = talked / 1000;
        if (!hint && !perhaps(res, seconds)) {                         // not for Beluga: forgotten here
          tell({type: 'log', text: 'name: ' + seconds.toFixed(1) + ' s of sound, loudest ' + u.peak.toFixed(2) + ', not it'});
          return clearCaption();
        }
        const read = await transcribe(u.sound, 'command').catch(() => null), sure = clear(read);
        called = wakeWord(sure) || called;
        tell({type: 'log', text: 'name: ' + seconds.toFixed(1) + ' s of sound, loudest ' + u.peak.toFixed(2) + ', ' + (called ? 'called' : 'not called')});
        if (called) wakeUp();
        else {
          if (!hint || !sure || state !== 'work' || !(STOP.test(sure) || (playing && ENOUGH.test(sure)) || await aboutTask(sure))) return clearCaption();
          words = sure;                        // an instruction about the task
        }
      }
      if (called) words = called.rest;
      if (u.stopped && (!words || STOP.test(words))) return clearCaption();       // that was all you said, and it's done
      if (u.mimi && !called && !STOP.test(words)) return clearCaption();      // Beluga's own line is in this: only "stop" or its name counts
      if (words && !held && !dictation && !idiom && !lesson && greeting(words)) { clearCaption(); return greet(greeting(words), !!called || state !== 'work'); }
      if (called && !words && !dictation && !idiom) { clearCaption(); return greet('hi', true); }
      if ((called || u.awake) && !words) { clearCaption(); return yes(); }
      if (words && !held && (!always || called || u.awake || state !== 'work') && pressByName(words)) return;      // a button's name needs no second thought
      if (state === 'work' && words && !always && !called && !dictation && !playing && !steps && spokenAt && u.from - spokenAt < 12000 && !STOP.test(words)) {
        const all = request + (CJK.test(request.slice(-1)) ? '' : ' ') + words;      // you went on right after it began: it's one request, with nothing done yet
        await cancelRun(true);
        caption(all, true);
        learnVoice(words, 'said');
        send(all);
        spokenAt = performance.now();
        return;
      }
      if (state === 'work' && words && !always && !dictation && !called && !STOP.test(words) && !(playing && ENOUGH.test(words)) && !(mayBeAboutTask(words) && await aboutTask(words))) words = '';
      if (words) setPreviewLang(langOf(words));
      if (!words) {
        clearCaption();
        if (hum) humLost();
        else if (held || why === 'a breath') caption(held, true);
        else if (state !== 'work' && !asleep()) $('subtitle').textContent = tr(u.peak < 0.06 ? 'I can hardly hear you. Come closer, or raise the input volume in Sound settings.' : 'I didn’t catch that. Say it again?');
        if (awake) stayAwake(8000);
        return;
      }
      if (previewRec && !previewSeen && /[a-z]/i.test(words) && ++unseen >= 2) {       // two English sentences, and it caught neither
        tell({type: 'log', text: 'captions: the quick preview hears nothing, so it is off'});
        previewOff = true;
        stopPreview();
      }
      if (state === 'work') sayInPill(words);
      else caption(words, true);               // what Beluga heard, in full and corrected
      voice = voice ? voice * 0.5 + u.peak * 0.5 : u.peak;      // this is how loud you are
      voiceAt = performance.now();
      learnVoice(words, dictation ? 'dictated' : lesson ? 'taught' : 'said');
      if (dictation) return typeIntoApp(words);
      if (STOP.test(words)) held = '';
      else if (state !== 'work' && state !== 'pause' && !idiom && !lesson && !hum && !tempoChoice && !offer && !cameraOn()) return hold(words);
      heard(words);
    } catch (_) {
      clearCaption();
      if (state !== 'work') $('subtitle').textContent = tr('I couldn’t hear that. Try again, or just start typing.');
    }
  }

  // ---- captions: your current sentence, one word at a time --------------------
  // Light words are a first guess; they turn solid, or change, once Whisper has read them.
  const capStyle = document.createElement('style');
  capStyle.textContent = `#caption{margin:10px auto 0;max-width:340px;min-height:26px;font-size:17px;line-height:1.5;font-weight:550;color:#29395e;overflow-wrap:anywhere}
    #caption span{white-space:pre-wrap;animation:capIn .22s ease both}
    #caption span.guess{color:#8b97b3}
    #caption span.fixed{animation:capFix .9s ease both}
    @keyframes capIn{from{opacity:0;transform:translateY(3px)}}
    @keyframes capFix{0%,40%{background:#d9e4ff;border-radius:5px}}
    @media (prefers-reduced-motion:reduce){#caption span{animation:none}}
    .modes{position:relative;z-index:3;display:flex;width:max-content;margin:2px auto 0;padding:3px;gap:2px;border-radius:12px;background:#e6ecf8}
    .modes button{border:0;background:none;font:inherit;font-size:12.5px;font-weight:550;color:#5f6d8c;padding:6px 13px;border-radius:9px;cursor:pointer;transform:none;filter:none}
    .modes button[aria-checked=true]{background:#fff;color:#2f55c4;box-shadow:0 1px 4px #4461a030}
    .mode-row{position:relative;z-index:3}
    .go-back{position:absolute;left:12px;top:50%;transform:translateY(-50%);display:flex;align-items:center;gap:2px;border:0;background:none;font:inherit;font-size:13px;font-weight:550;color:#4a67b5;padding:7px 8px 7px 4px;border-radius:9px;cursor:pointer}
    .go-back svg{width:16px;height:16px}.go-back:hover{background:#e6ecf8}.go-back.hide{display:none}
    .go-back:focus-visible,.modes button:focus-visible{outline:2px solid #a9bff0;outline-offset:1px}`;
  document.head.append(capStyle);
  const capBox = document.createElement('div');
  capBox.id = 'caption';
  capBox.className = 'hide';
  $('subtitle').after(capBox);
  const CJK = /[\u3400-\u9fff]/;
  const tokens = t => (t || '').match(/[\u3400-\u9fff]|[^\s\u3400-\u9fff]+/g) || [];
  const plain = t => t.toLowerCase().replace(/[^a-z0-9\u3400-\u9fff']/g, '');
  let capShown = [], capStart = -1;
  function caption(words, sure, guess) {
    const all = tokens(words).map(t => [t, sure]).concat(tokens(guess).map(t => [t, false]));
    if (!all.length) return;
    let from = 0;                              // only the sentence being said now
    all.slice(0, -1).forEach(([t], i) => { if (/[.!?。！？]["”’]?$/.test(t)) from = i + 1; });
    const now = all.slice(from);
    if (from !== capStart) { capBox.replaceChildren(); capShown = []; capStart = from; }
    let fresh = 0;
    now.forEach(([t, ok], i) => {
      const next = now[i + 1], space = next && !(CJK.test(t) && CJK.test(next[0])) && !/^[,.!?，。！？、]/.test(next[0]) && !/[，。！？、]$/.test(t) ? ' ' : '';
      let el = capBox.children[i];
      if (!el) {
        el = document.createElement('span');
        el.style.animationDelay = fresh++ * 65 + 'ms';             // word by word, even when several arrive together
        capBox.append(el);
      } else if (plain(capShown[i]) !== plain(t)) {
        el.className = '';
        el.style.animationDelay = '0ms';
        void el.offsetWidth;                   // restart the highlight
        el.classList.add('fixed');
      }
      el.textContent = t + space;
      el.classList.toggle('guess', !ok);
    });
    while (capBox.children.length > now.length) capBox.lastChild.remove();
    capShown = now.map(x => x[0]);
    capBox.classList.remove('hide');
    $('subtitle').classList.add('hide');
  }
  function hideDetails() { flowBox.classList.add('hide'); if (!offer) sumBox.classList.add('hide'); }
  function clearCaption() {
    capBox.classList.add('hide');
    capBox.replaceChildren();
    capShown = [];
    capStart = -1;
    $('subtitle').classList.remove('hide');
  }
  let pillWords = '', pillTimer = null;
  function sayInPill(words, mine) {            // while it works, what you're saying shows in the pill for a moment, instead of the step
    if (!words) return;
    pillWords = mine ? words : '“' + words.slice(-26).replace(/^\S*\s/, m => (words.length > 26 ? '' : m)) + '”';
    clearTimeout(pillTimer);
    pillTimer = setTimeout(() => { pillWords = ''; showMini(); }, 2500);
    showMini();
  }
  function paint(u) {                          // the words Whisper has read, plus what the quick preview heard since
    if (u.over || u.mimi || (utt && utt !== u) || noting || idiom || (tempoChoice && performance.now() < playUntil) || (asleep() && !u.awake)) return;
    const since = tokens(preview).slice(tokens(u.seen).length).join(' ');
    if (state === 'work') return sayInPill(u.sure ? (u.sure + ' ' + since).trim() : preview);
    caption(u.sure, true, u.sure ? since : preview);
  }

  // ---- always on: Beluga waits for its name -----------------------------------
  // The sound stays on this Mac. Anything that doesn't start with "Beluga" is dropped: not shown, not kept, not sent.
  let always = false, awake = false, sleepTimer = null, resting = false;
  // 白鲸 is heard as 白金 or 拜金: those count only before a pause, so 白金戒指 (a platinum ring) doesn't.
  // Spellings Whisper gives the name in different accents ("B-LUGER", "Baluga"), but not "blogger".
  const NAME = '(?:[bmpvf](?:[ -]|[aeiou]+[ -]?)l+(?:u|oo|o|ou|ur)[gkc]+(?:a|er|ar|uh|ah)(?![a-z])|[白百拜败][金晶京精琼景镜井静净](?=[\\s,，.。!！?？:：、]|$)|白鲸|白鯨|贝鲁加|貝魯加|贝卢加|贝鲁嘎)';
  const GAP = '[\\s"“”\',，.。!！?？:：、-]*';
  const CALLED = new RegExp('^' + GAP + '(?:(?:hey|hi|hello|ok|okay|嘿|黑|hei|嗨|你好|您好|哈喽|喂)' + GAP + ')?' + NAME + '(?![a-z])' + GAP + '(.*)$', 'i');
  const CALLED_LAST = new RegExp('^(.+)[,，]\\s*' + NAME + '[.!?。！？]*$', 'i');
  // The quick model only has to notice that it might be the name; the accurate one, which knows the name, decides.
  const MAYBE = /[bpvmdf]\W?[a-z]{0,3}\W?l+\W?[a-z]{0,4}\W?[gkc]|lu+r?g|luke|lu+ca|ble lu|[白百拜败][鲸鯨金晶京精琼景镜井静净勤琴]|[贝背被北][鲁卢路露]/i;
  const maybeName = words => MAYBE.test(words.slice(0, 22)) || MAYBE.test(words.slice(-12));
  function wakeWord(words) {
    const first = words.match(CALLED);
    if (first) return /^(whales?|sturgeon|caviar)\b/i.test(first[1]) ? null : {rest: first[1].trim()};
    const last = words.match(CALLED_LAST);
    return last ? {rest: last[1].trim()} : null;
  }
  const asleep = () => always && !awake && !idiom && !dictation && !(tempoChoice && performance.now() < takeFresh) && !hum && !(lesson && lesson.stage !== 'trying' && lesson.stage !== 'flow-edit') && !cameraOn() && state !== 'pause';
  function chime() {                           // two soft notes: Beluga heard its name
    if (!meter) return;
    const c = meter.ctx;
    [660, 880].forEach((f, i) => {
      const o = c.createOscillator(), g = c.createGain(), t = c.currentTime + i * 0.09;
      o.frequency.value = f;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.05, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
      o.connect(g).connect(c.destination);
      o.start(t);
      o.stop(t + 0.24);
    });
  }
  function wakeUp() {
    if (!awake) chime();
    awake = true;
    clearTimeout(sleepTimer);
    startPreview();
    if (state === 'work' || busyScreen()) update();
    else {
      state = 'listen';
      mini = false;
      $('task').classList.add('hide');
      text('I’m listening…', 'Go ahead. I’ll start when you finish.');
      options([]);
      update();
    }
  }
  function yes() { if (state !== 'work' && !busyScreen()) text('Yes?', 'I’m listening.'); stayAwake(8000); }
  function stayAwake(ms) {
    awake = true;
    startPreview();
    clearTimeout(sleepTimer);
    sleepTimer = setTimeout(() => { if (always && !utt && state !== 'work') { awake = false; if (state === 'listen' && !busyScreen()) waiting(); else { stopPreview(); update(); } } }, ms);
  }
  function waiting() {
    if (resting) return;
    stopTimer();
    awake = false;
    state = 'idle';
    $('task').classList.add('hide');
    clearCaption();
    stopPreview();
    text('Say “Beluga” when you need me.', 'Nothing you say before that is kept or sent.');
    options(homeOptions());
    if (!live) micStart(); else update();
  }
  window.belugaAlways = on => {
    always = on === undefined ? !always : !!on;
    try { localStorage.setItem('beluga-always', always ? '1' : '0'); } catch (_) {}
    tell({type: 'always', on: always});
    showMode();
    awake = false;
    if (state === 'work' && always && !live) return micStart();
    if (state === 'work' || noting || dictation) return update();
    if (busyScreen()) { if (always && !live) micStart(); return update(); }
    if (always) waiting(); else { micStop(); if (state !== 'done') idle(); }
  };
  window.belugaReaderClosed = () => { resting = false; story = null; update(); if (always) waiting(); };
  window.belugaEars = () => ({always, awake, state, live, hears: live && !!meter, caption: capShown.join(' '), guess: capBox.querySelectorAll('.guess').length,
                              headline: $('headline').textContent, talking: !!utt, lastTurn});
  // Two named choices at the top, so it's plain how Beluga is listening now and what the other way is.
  const modes = document.createElement('div');
  modes.className = 'modes';
  modes.setAttribute('role', 'radiogroup');
  modes.setAttribute('aria-label', 'How Beluga listens');
  const modeButton = (on, label, tip) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('role', 'radio');
    b.title = tip;
    b.dataset.label = label;
    b.onclick = () => { if (always !== on) window.belugaAlways(on); };
    modes.append(b);
    return [on, b];
  };
  const modeButtons = [modeButton(false, 'Tap to talk', 'The mic is off until you click it, and stays on until you click it again'),
    modeButton(true, 'Always listening', 'The mic stays on, and I start when you say “Beluga”. While I work, words that sound like they’re about the task are checked with your model; all other talk is dropped on this Mac')];
  function showMode() {
    modeButtons.forEach(([on, b]) => {
      b.textContent = lang === 'zh' ? {'Tap to talk': '点一下再说', 'Always listening': '一直听着'}[b.dataset.label] : b.dataset.label;
      b.setAttribute('aria-checked', String(on === always));
    });
  }
  const loadStyle = document.createElement('style');
  loadStyle.textContent = `#learned{display:flex;align-items:center;gap:10px;margin:0 15px 12px;padding:10px 12px;border-radius:14px;background:#e9f6ef;color:#2c5a45;font-size:12.5px;line-height:1.45;text-align:left}
    #learned div{flex:1;min-width:0}#learned b{font-weight:600}#learned button{border:1px solid #b9dccb;background:#fff;color:#2c6a4f;border-radius:9px;font:inherit;font-size:12px;padding:6px 11px;cursor:pointer}
    #loading{margin:0 auto 14px;width:210px;display:flex;flex-direction:column;align-items:center;gap:8px}
    .load-text{font-size:12.5px;color:#5f6d8c;display:none}.long .load-text{display:block}
    .load-dots{display:flex;gap:6px}.load-dots i{width:8px;height:8px;border-radius:50%;background:linear-gradient(140deg,#78c6fb,#9e88f5);animation:loadDot 1s ease-in-out infinite}
    .load-dots i:nth-child(2){animation-delay:.15s}.load-dots i:nth-child(3){animation-delay:.3s}.long .load-dots{display:none}
    .load-bar{display:none;width:100%;height:5px;border-radius:5px;background:#dfe7f6;overflow:hidden}.long .load-bar{display:block}
    .load-bar i,.mini-bar i,#progress{display:block;height:100%;border-radius:5px;transition:width .4s ease;background:linear-gradient(90deg,#78c6fb,#8f8df6,#78c6fb) 0 0/200% 100%;animation:loadFlow 1.4s linear infinite}
    @keyframes loadDot{0%,60%,100%{transform:none;opacity:.45}30%{transform:translateY(-5px);opacity:1}}
    @keyframes loadFlow{to{background-position:-200% 0}}
    .mini-work{display:flex;flex-direction:column;gap:5px;min-width:0}.working-pill .mini-work{width:150px}
    .working-pill #miniText{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:left}
    .mini-bar{display:none;height:3px;border-radius:3px;background:#dbe5f6;overflow:hidden}.working-pill .mini-bar{display:block}
    @media (prefers-reduced-motion:reduce){.load-dots i,.load-bar i,.mini-bar i,#progress{animation:none}}`;
  document.head.append(loadStyle);
  const loadBox = document.createElement('div');
  loadBox.id = 'loading';
  loadBox.className = 'hide';
  loadBox.setAttribute('role', 'status');
  loadBox.innerHTML = '<div class="load-dots"><i></i><i></i><i></i></div><div class="load-text"></div><div class="load-bar"><i></i></div>';
  $('task').before(loadBox);
  const learnedBox = document.createElement('div');
  learnedBox.id = 'learned';
  learnedBox.className = 'hide';
  learnedBox.setAttribute('role', 'status');
  $('form').before(learnedBox);
  const miniWork = document.createElement('span'), miniBar = document.createElement('span');
  miniWork.className = 'mini-work';
  miniBar.className = 'mini-bar';
  miniBar.innerHTML = '<i></i>';
  $('miniText').before(miniWork);
  miniWork.append($('miniText'), miniBar);
  function showMini() {                        // the pill says which step it's on, with a bar that moves at each one
    const on = state === 'work';
    $('compact').classList.toggle('working-pill', on);
    if (!on) return;
    $('miniText').textContent = pillWords || tr(step).replace(/…$/, '') + '…';
    miniBar.firstChild.style.width = pct + '%';
  }
  const modeRow = document.createElement('div');
  modeRow.className = 'mode-row';
  const backBtn = document.createElement('button');
  backBtn.type = 'button';
  backBtn.className = 'go-back hide';
  modeRow.append(backBtn, modes);
  document.querySelector('.hero').before(modeRow);
  let goBack = null, idiom = null;               // idiom: the 成语接龙 game being played
  function backTo(fn) {                        // where Back leads from this screen; every new screen starts without it
    goBack = fn;
    backBtn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M14.5 5.5 8 12l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    backBtn.append(lang === 'zh' ? '返回' : 'Back');
    backBtn.classList.toggle('hide', !fn);
  }
  backBtn.onclick = () => goBack && goBack();

  // Mimi's voice: one short line when the status changes, in the language you used.
  let lang = 'en', voiceLang = 'en';           // the screen's language, chosen in the Beluga menu; and the one you last spoke
  try { lang = localStorage.getItem('beluga-language') === 'zh' ? 'zh' : 'en'; } catch (_) {}
  const langOf = t => {                                // a Chinese title inside an English request is still English
    const chinese = (t.match(/[\u3400-\u9fff]/g) || []).length, words = (t.match(/[A-Za-z]+/g) || []).length;
    return chinese && chinese >= words ? 'zh' : 'en';
  };
  let mimiAudio = null;
  let ownSound = 0;                                        // whichever of its own sounds is the latest decides when it listens again
  // What Beluga says itself is never captioned, never counted as your words, and never runs into your next sentence.
  function speakingUp() {
    mimiSpeaking = true;
    stopPreview();                                     // the quick captions would write its words down, and show them late
    const mine = ++ownSound;
    return () => { if (mine === ownSound) quietAgain(); };
  }
  function quietAgain() {
    if (!mimiSpeaking) return;
    mimiSpeaking = false;
    if (utt && utt.mimi) endSegment(performance.now(), 'Beluga’s own line');      // what you say from here on is a new sentence
    lead = [];
    if (live && meter && useWhisper && !humming && !(hum && hum.stage === 'count')) startPreview();
  }
  function hushMimi() { if (mimiAudio) mimiAudio.pause(); mimiAudio = null; ownSound++; quietAgain(); }
  function say(kind, talking) {
    if (talking || youTalk()) return;                  // never over your words: they'd be lost too
    const audio = mimiAudio = new Audio('voice/' + kind + '-' + voiceLang + '.wav');
    const quiet = speakingUp();
    dropSegment();                                     // don't record Beluga's own voice
    let over = false;
    const done = () => { if (!over) { over = true; setTimeout(quiet, 300 + 1000 * ((meter && meter.ctx.outputLatency) || 0)); } };      // wireless speakers finish later
    setTimeout(done, 5000);                            // the longest line is under 4 seconds: whatever happens, it listens again
    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  }

  // ---- live preview: your words while you talk (Whisper gives the final text) --
  // Only English runs on this Mac, so for Chinese the captions come from Whisper alone.
  let previewRec = null, preview = '', previewLang = 'en-US', previewWords = 0, previewFrom = 0, previewSeen = false, previewOff = false, unseen = 0;
  function startPreview() {
    if (!SR || !meter || previewOff || previewRec || mimiSpeaking || noting || asleep() || previewLang !== 'en-US') return;
    const r = new SR();
    r.continuous = true;
    r.interimResults = true;
    r.lang = previewLang;
    previewWords = previewFrom = 0;
    r.onresult = e => {
      if (!previewSeen) { previewSeen = true; tell({type: 'log', text: 'captions: the quick preview works'}); }
      let t = '';                                        // counted in words: it may go on writing in the same result, sentence after sentence
      for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript + ' ';
      const all = tokens(t);
      if (all.length < previewFrom / 2) previewFrom = 0;        // it began a new page
      previewWords = all.length;
      preview = all.slice(previewFrom).join(' ');
      if (utt && !mimiSpeaking) paint(utt);
    };
    r.onerror = e => {                                  // the preview is only a preview; Whisper still works
      if (e.error === 'no-speech' || e.error === 'aborted' || previewSeen) return;
      tell({type: 'log', text: 'captions: no quick preview (' + e.error + ')'});
      previewOff = true;
      stopPreview();
    };
    r.onend = () => { if (previewRec === r && live) try { previewWords = previewFrom = 0; r.start(); } catch (_) {} };
    previewRec = r;
    try { r.start(); } catch (_) {}
  }
  function stopPreview() {
    const r = previewRec;
    previewRec = null;
    if (r) { r.onend = null; r.onresult = null; try { r.abort(); } catch (_) {} }
  }
  function setPreviewLang(code) {
    const next = code === 'zh' ? 'zh-CN' : 'en-US';
    if (next === previewLang) return;
    previewLang = next;
    stopPreview();
    startPreview();
  }

  // ---- brief spoken steps while working --------------------------------------
  const STEP_LINE = {screenshot: 'look', ui_elements: 'look', open_app: 'open', type_text: 'type', read_text: 'check'};
  let lastLine = '', lastLineAt = 0;
  function narrate(tool) {
    const kind = STEP_LINE[tool];
    const now = Date.now();
    if (!kind || mimiSpeaking || kind === lastLine || now - lastLineAt < 3500) return;
    lastLine = kind;
    lastLineAt = now;
    say('step-' + kind);
  }

  // ---- dictation: type what you say into the app until you're done -----------
  let dictation = false, pendingDictation = false, dictated = '';
  function enterDictation(ev) {
    pendingDictation = false;
    dictation = true;
    dictated = '';
    state = 'listen';
    mini = false;
    tell({type: 'release'});                            // keep the keyboard with the note
    text('I’m ready. Start talking.', 'I’ll type what you say. Say “I’m done” or “好了” when you finish.');
    $('task').classList.add('hide');
    options([['Done', () => endDictation()]]);
    if (!live) micStart();
    update();
    say('dictate-ready');
  }
  async function typeIntoApp(words) {
    if (/^[\s,.!，。！]*(?:(?:ok|okay|好|那)[\s,.!，。！]+)?(i['’]?m (?:done|finished)|i am (?:done|finished)|stop(?: (?:dictation|dictating|typing|it|now))?|done|finished|that['’]?s (?:all|it)|好了|结束(?:听写)?|完了|写完了|停(?:止听写|下)?)[\s,.!，。！]*$/i.test(words)) return endDictation();
    const piece = (dictated && !/^[\u3400-\u9fff]/.test(words) ? ' ' : '') + words;
    tell({type: 'release'});
    const res = await api('/api/type', {text: piece}).catch(() => ({status: 0}));
    if (res.status !== 200) {
      text('I couldn’t type there.', res.error || 'Click into the note, then keep talking.');
      return update();
    }
    dictated += piece;
    $('subtitle').textContent = '…' + dictated.slice(-110);
  }
  function endDictation() {
    if (!dictation) return;
    dictation = false;
    say('dictate-done');
    text('Got it all down.', dictated ? '“' + dictated.slice(-90) + '”' : 'Nothing was typed.');
    options([['Done', () => (live ? listen() : idle())], ['Start over', startOver]]);
    update();
  }

  // ---- live notes of a conversation ------------------------------------------
  // The server hears the call app, transcribes, and writes the note; the panel sends the microphone and shows progress.
  let pendingNotes = null, noting = null;
  function onNotes(m) {
    if (m.state === 'start') { notesDropped = false; pendingNotes = m; if (state !== 'work') enterNotes(); return; }
    if (notesDropped) {                                  // you changed your mind before they began: they don't take over the panel
      if (m.state === 'done') { notesDropped = false; api('/api/notes/forget', {}).catch(() => {}); }
      return;
    }
    if (m.state === 'done' && noting && (state === 'work' || state === 'pause')) {      // a task is running: first its answer, then the notes
      const then = () => state === 'work' || state === 'pause' ? setTimeout(then, 500) : setTimeout(() => state === 'work' ? then() : notesDone(m), 5000);
      return then();
    }
    if (m.state === 'done') return notesDone(m);
    if (!noting) return;
    const working = () => state === 'work' || state === 'pause', busy = working();
    if (m.state === 'going-on') { noting.asking = false; noting.ask = ''; }
    if (m.state === 'ask' && busy) {                    // the question waits for the task's answer
      noting.ask = m.why;
      const n = noting, then = () => noting !== n || n.ending || !n.ask ? 0 : working() ? setTimeout(then, 500) : setTimeout(() => {
        if (noting !== n || n.ending || !n.ask) return;
        if (working()) return then();
        notesAsk(n.ask); n.ask = '';
      }, 5000);
      return then();
    }
    if (m.state === 'line') caption(m.text, true);
    if (m.state === 'line') noting.heard = (m.who === 'Others' ? 'Others: ' : '') + m.text;
    if (m.state === 'note') { noting.count = m.count; noting.last = m.text; }
    if (m.state === 'hears-call') { noting.call = true; noting.deaf = false; }
    if (m.state === 'no-call') { noting.call = false; noting.deaf = !noting.room; }
    if (m.state === 'held') { noting.held = true; if (!busy) mini = false; update(); }
    if (m.state === 'writing') noting.held = false;
    if (m.state === 'ending') { if (!busy) return notesEnding(); noting.ending = true; return; }
    if (busy) return;                                   // the task's screen stays
    if (m.state === 'ask') return notesAsk(m.why);
    showNotes();
  }
  window.belugaNotes = onNotes;                         // for tests: in the app, the server sends these
  function notesAsk(why) {                              // the call closed, or nobody has spoken for a while
    noting.asking = true;
    mini = false;
    clearCaption();
    say('question');
    text('Are you done?', why === 'call' ? 'Your call ended. I can finish the notes and write a summary.' : 'It’s been quiet for a while. I can finish the notes and write a summary.');
    options([['Yes, finish', finishNotes], ['Keep listening', () => api('/api/notes/going-on', {}).catch(() => {})]]);
    update();
  }
  function enterNotes() {
    noting = {how: pendingNotes.how, title: pendingNotes.title, room: pendingNotes.source === 'room', count: 0, last: '', heard: '', call: false, paused: false, held: false};
    pendingNotes = null;
    state = 'listen';
    tell({type: 'release'});
    $('task').classList.add('hide');
    if (!live) micStart();
    stopPreview();                                      // the preview is for requests, not for other people's words
    mini = false;
    showNotes();
    update();
    say('dictate-ready');
  }
  function showNotes() {
    const n = noting;
    if (!n || n.ending || n.asking) return;
    text(n.held ? 'Open “' + short(n.title, 40) + '” in Notes' : n.paused ? 'Notes are paused.' : n.count ? n.last.replace(/^• /, '') : 'I’m taking notes.',
      n.held ? 'Another note is showing. I’m keeping the new lines until you open mine.' :
          [n.call ? 'I can hear the call and the room.' : n.deaf ? 'I can’t hear the call right now, only the room.' : '', n.how === 'background' ? 'I’ll offer you a summary at the end.' : '', 'Let everyone know you’re taking notes.'].filter(Boolean).map(t => tr(t)).join(' '));
    options([[n.paused ? 'Continue' : 'Pause', pauseNotes], ['Finish notes', finishNotes]]);
  }
  const lastWords = () => utt ? endSegment(performance.now()) : null;      // the sentence being spoken is written down too
  async function pauseNotes() {
    if (!noting.paused) await lastWords();
    if (!noting) return;
    noting.paused = !noting.paused;
    await api('/api/notes/pause', {on: noting.paused}).catch(() => {});
    if (noting.paused) micStop(); else { micStart(); stopPreview(); }
    if (state !== 'work' && state !== 'pause') showNotes();
  }
  async function finishNotes() {
    const last = lastWords();
    notesEnding();
    await last;
    api('/api/notes/stop', {}).catch(() => {});
  }
  function notesEnding() {
    if (!noting || noting.ending) return;
    noting.ending = true;
    noting.wait = loading('Writing the summary');
    micStop();
    clearCaption();
    mini = false;
    text('Finishing your notes…', 'Writing the last lines and a summary.');
    options([]);
    update();
  }
  function notesDone(m) {
    if (noting && noting.wait) noting.wait.stop();
    noting = null;
    micStop();
    mini = false;
    state = 'done';
    say('dictate-done');
    if (always && !live) setTimeout(() => { if (always && !live) micStart(); }, 1500);      // it listens for its name again, and for your "yes"
    if (m.how === 'background') return offerSummary(m);
    text(m.held ? 'Open “' + short(m.title, 40) + '” in Notes, then click Write them.' : 'Your notes are in “' + short(m.title, 40) + '”.',
      m.count + (m.count === 1 ? ' note' : ' notes') + (m.summary ? ' and a summary.' : '.'));
    const close = () => { api('/api/notes/forget', {}).catch(() => {}); idle(); };
    options(m.held ? [['Write them', async () => { const r = await api('/api/notes/catch-up', {}); if (r.written) notesDone(Object.assign(m, {held: false})); }], ['Done', close]]
      : [['Add the full transcript', async () => { const r = await api('/api/notes/transcript', {}); text(r.added ? 'The transcript is in the note.' : 'Open the note, then try again.', ''); if (r.added) options([['Done', close]]); }], ['Done', close]]);
    update();
  }

  // Background notes: show the summary, and put it in Notes only if you want it there.
  const sumBox = document.createElement('div'), sumStyle = document.createElement('style');
  sumStyle.textContent = `.summary{margin:0 20px 14px;max-height:230px;overflow-y:auto;padding:12px 15px;border-radius:14px;background:#ffffffb8;
    font-size:13.5px;line-height:1.55;color:#33415f;white-space:pre-wrap;text-align:left}`;
  document.head.append(sumStyle);
  sumBox.className = 'summary hide';
  $('options').before(sumBox);
  let offer = null, laterOffer = null;
  function closeOffer() { const id = offer && offer.id; offer = laterOffer = null; sumBox.classList.add('hide'); api('/api/notes/forget', {id}).catch(() => {}); idle(); }
  async function pasteSummary() {
    const r = await api('/api/notes/paste', {id: offer && offer.id}).catch(() => ({}));
    if (!r.written) return text('I couldn’t write the note.', r.error || 'Try again.');
    offer = laterOffer = null;
    sumBox.classList.add('hide');
    text('It’s in Notes.', 'The summary and all your notes.');
    options([['Done', closeOffer]]);
    update();
  }
  function offerSummary(m) {
    offer = m;
    laterOffer = null;
    state = 'done';
    if (!m.text) { text('I didn’t hear anything to note.', ''); options([['Done', closeOffer]]); return update(); }
    sumBox.textContent = m.text;
    sumBox.classList.remove('hide');
    text('Put this summary in Notes?', m.count + (m.count === 1 ? ' note' : ' notes') + ' from “' + short(m.title, 40) + '”.');
    options([['Add to Notes', pasteSummary], ['Copy', async () => { await navigator.clipboard.writeText(m.text).catch(() => {}); $('subtitle').textContent = tr('Copied.'); }], ['Not now', closeOffer]]);
    if (always) stayAwake(20000);                       // you can just say yes
    update();
  }

  // ---- hum to Logic: record a take, suggest a tempo, preview, open in Logic ----
  // Story time has its own window and its own mic. Beluga's closes first, so it doesn't hear Mimi reading. The pill shows and controls the book's.
  let pendingBook = null, story = null;                     // story: {mic: is the book's microphone open}
  window.belugaReaderMic = on => { if (story) { story.mic = !!on; update(); } };
  function openBook() {
    const b = pendingBook;
    pendingBook = null;
    micStop();
    resting = true;
    story = {mic: false};
    tell({type: 'reader', book: b.book, restart: b.restart, lang: voiceLang});
    idle();
    mini = true;
    update();
  }

  let pendingHum = null, pendingTake = null, humming = false;
  let tempoChoice = null, lastPreview = 0, audioOut = null;
  // First the tempo, then one bar of clicks, then you sing to the click. hum2midi gets the take with that tempo and where bar 1 is.
  // hum.stage: 'ask' (the tempo) → 'ready' → 'count' → 'sing' → 'read'. The four steps stay on screen, the current one in bold.
  let hum = null, humBpm = 70, humBeats = 2;                 // slow, in 2/4, unless you say something else
  try { humBpm = parseInt(localStorage.getItem('beluga-tempo'), 10) || 70; } catch (_) {}
  const countIn = beats => beats * Math.ceil(3 / beats);     // whole bars, and never fewer than three clicks
  const humStyle = document.createElement('style');
  humStyle.textContent = `.hum-steps{margin:0 34px 14px;padding:0;list-style:none;display:grid;gap:7px;text-align:left}.hum-steps li{display:flex;gap:10px;align-items:center;font-size:13.5px;line-height:1.3;color:#7c88a6}
    .hum-steps i{font-style:normal;font-size:11.5px;font-weight:600;width:20px;height:20px;border-radius:50%;display:grid;place-items:center;flex-shrink:0;background:#e3eaf7;color:#647397}
    .hum-steps .now{color:#22345f;font-weight:600}.hum-steps .now i{background:#5b86ee;color:#fff}.hum-steps .ok i{background:#2fb171;color:#fff}
    .options button.main{background:linear-gradient(140deg,#5f9df6,#7f86f2);color:#fff;border-color:transparent;font-weight:600}`;
  document.head.append(humStyle);
  const humList = document.createElement('ol');
  humList.className = 'hum-steps hide';
  $('headline').closest('.copy').after(humList);
  const HUM_STEP = {ask: 0, ready: 1, count: 1, sing: 2, read: 3, take: 3};
  function humSteps() {
    const stage = hum ? hum.stage : tempoChoice && !tempoChoice.name ? 'take' : '';
    humList.classList.toggle('hide', !stage);
    $('entry').placeholder = example();
    micSays();
    if (!stage) return;
    const at = HUM_STEP[stage], words = ['Pick a tempo', 'Say “ready”, then listen to a note and ' + countIn(humBeats) + ' clicks', 'Hum along, and stop when you’re done', 'Check the notes and open them in Logic'];
    humList.replaceChildren(...words.map((w, i) => {
      const li = document.createElement('li'), n = document.createElement('i'), t = document.createElement('span');
      li.className = i === at ? 'now' : i < at ? 'ok' : '';
      n.textContent = i < at ? '✓' : String(i + 1);
      t.textContent = tr(w);
      li.append(n, t);
      return li;
    }));
  }
  const mainButton = () => { const b = $('options').firstElementChild; if (b) b.classList.add('main'); };

  // ---- what you say on these screens: a tempo, a first note, or both ("100 BPM, start on B flat")
  const SEMI = {c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11}, NOTE = ['C', 'C♯', 'D', 'E♭', 'E', 'F', 'F♯', 'G', 'A♭', 'A', 'B♭', 'B'];
  const noteName = midi => NOTE[midi % 12];
  const SOUNDS_LIKE = {see: 'c', sea: 'c', si: 'c', dee: 'd', gee: 'g', ji: 'g', bee: 'b', be: 'b', eff: 'f', ay: 'a', eh: 'a'};
  function humNote(words) {
    const t = ' ' + words.replace(/\b\d{2,3}\b( ?(bpm|beats( per minute)?))?/gi, ' , ').replace(/\bb\.?p\.?m\b\.?|beats per minute/gi, ' , ').replace(/\b(middle|中央) ?/gi, '') + ' ';
    const tail = '(?:[ -]?(#|♯|♭|b(?![a-z])|sharp|flat))? ?([2-5])?(?![a-z0-9’\'])';
    let m = t.match(new RegExp('(?:\\b(?:start(?:ing)?(?: note)?(?: (?:on|with|at|from|is))?|on|from|note(?: is)?|key of|with)(?![a-z])|从|用|音是?) ?(?:an? (?=[a-g](?![a-z])))?([升降])? ?([a-g])' + tail, 'i'));
    if (m && m[2] === 'a' && !m[1] && !m[3] && !m[4] && !/^\s*([,.!?，。！？]|$)/.test(t.slice(m.index + m[0].length))) m = null;       // "with a slow tempo" isn't the note A
    m = m || t.match(new RegExp('()?([B-G])' + tail)) || t.match(/([升降]) ?([a-gA-G])()()(?![a-z])/) || t.match(/()?\b([aA])[ -]?(#|♯|♭|sharp|flat) ?([2-5])?(?![a-z])/) || t.match(/[ ,，]()?(A)()? ?([2-5])?(?= ?[,，.。!]| *$)/) || t.match(/^[\s,]*()?([a-gA-G])(?:[ -]?(#|♯|♭|sharp|flat))? ?([2-5])?[\s,.!。]*$/);
    if (!m) { const w = SOUNDS_LIKE[t.toLowerCase().replace(/[^a-z]/g, '')]; if (!w) return null; m = [0, '', w]; }
    const up = /[升#♯]|sharp/i.test((m[1] || '') + (m[3] || '')), down = /[降♭]|flat|^b$/i.test((m[1] || '') + (m[3] || ''));
    const pitch = (SEMI[m[2].toLowerCase()] + (up ? 1 : down ? -1 : 0) + 12) % 12;
    return m[4] ? 12 * (+m[4] + 1) + pitch : pitch < 9 ? 60 + pitch : 48 + pitch;           // near middle C, where most people can sing it
  }
  const TENS = {twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90}, ONES = {one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10}, DIGIT = '零一二三四五六七八九';
  function spoken(words) {                                    // "seventy two", "a hundred and twenty", "七十", "一百二"
    const z = words.replace(/两/g, '二').match(/([一二])百(?:零?([一二三四五六七八九])(十)?([一二三四五六七八九])?)?|([一二三四五六七八九])十([一二三四五六七八九])?/);
    if (z) return z[1] ? DIGIT.indexOf(z[1]) * 100 + (z[2] ? (z[3] || !/百零/.test(z[0]) ? 10 : 1) * DIGIT.indexOf(z[2]) : 0) + (z[4] ? DIGIT.indexOf(z[4]) : 0) : DIGIT.indexOf(z[5]) * 10 + (z[6] ? DIGIT.indexOf(z[6]) : 0);
    const e = words.toLowerCase().match(/\b(?:(a|one|two) hundred(?: and)?)?[ -]*(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)?[ -]*(one|two|three|four|five|six|seven|eight|nine|ten)?\b/g) || [];
    for (const part of e) {
      const m = part.match(/^(?:(a|one|two) hundred(?: and)?)?[ -]*(\w+ty)?[ -]*(\w+)?$/);
      const n = m && (m[1] || m[2]) ? (m[1] ? (m[1] === 'two' ? 200 : 100) : 0) + (TENS[m[2]] || 0) + (ONES[m[3]] || 0) : 0;
      if (n >= 40) return n;
    }
    return 0;
  }
  const FASTER = /\b(faster|quicker|speed (it )?up|too slow)\b|快一?点|太慢/i, SLOWER = /\b(slower|slow (it )?down|too (fast|quick))\b|慢一?点|太快/i;
  const MISHEARD = {so: 'slow', slo: 'slow', snow: 'slow', median: 'medium', vast: 'fast', already: 'ready', reddy: 'ready', freddy: 'ready'};      // the whole answer, on these screens only
  const humMeant = said => { const words = said.replace(/’/g, '\''); const one = words.toLowerCase().replace(/[^a-z]/g, ''); return (!(one === 'so' && hum && hum.stage === 'ready') && MISHEARD[one]) || words; };
  const humAnswer = said => { const h = humHeard(humMeant(said)); return !!(h.bpm || h.pick || h.go); };
  function humBpmIn(words) {
    if (/\btoo (fast|quick)\b|太快/i.test(words)) return 50;
    if (/\btoo slow\b|太慢/i.test(words)) return 110;
    const n = [...(words.match(/\d{2,3}/g) || []).map(Number), spoken(words)].find(x => x >= 40 && x <= 240);
    return n || (/\b(slow|slower|ballad)\b|慢一?点?的?|慢速/i.test(words) ? 50 : /\b(medium|moderate|normal|mid.?tempo)\b|中速|中等/i.test(words) ? 80 : /\b(fast|faster|upbeat|quick)\b|快一?点?的?|快速/i.test(words) ? 110 : 0);
  }
  const YOU_PICK = /\b(you (pick|choose|decide)|your (pick|choice|call)|whatever|surprise me|any(thing| one| tempo| note)?( is)?( fine)?|up to you|don'?t (care|know|mind)|doesn'?t matter|not sure)\b|随便|你定|你选|你来|都行|都可以|不知道|无所谓/i;
  const HUM_GO = /^[\s,.!，。！]*((ok|okay|yes|yeah|i'?m|we'?re|let'?s|let me|好|我|快点|那|那就|可以)[\s,.!，。！]*)*(start|ready|go( ahead)?|record|begin|all set|开始(吧|哼|唱|录音?|了)?|准备好了?|好了|录吧?)([\s,.!，。！]*(to (hum|sing|start|go)|now|recording|humming|singing|please|beluga|吧|了))*[\s,.!，。！]*$/i;
  const HUM_PLAY = /\b(tap|play|hear|give me|count|listen)\b.*\b(tempo|click|beat|metronome|note|it|speed|that)\b|\bmetronome\b|节拍器|(打|听|放|来).*(拍|速度|节奏|音)/i;
  window.belugaHumHeard = said => humHeard(humMeant(said));
  const humHeard = words => ({bpm: humBpmIn(words), note: humNote(words), pick: YOU_PICK.test(words), go: HUM_GO.test(words), play: HUM_PLAY.test(words)});

  function enterHum(bpm, note) {
    pendingHum = null;
    hum = {stage: 'ask', bpm: bpm >= 40 && bpm <= 240 ? Math.round(bpm) : 0, note: (typeof note === 'string' ? humNote(note) : note) || 60};       // middle C to start from, unless you name another note
    state = 'listen';
    mini = false;
    $('task').classList.add('hide');
    if (!live) micStart();
    humScreen(true);
    update();
  }
  function humScreen(aloud) {
    const h = hum;
    if (h.bpm) { humBpm = h.bpm; try { localStorage.setItem('beluga-tempo', String(humBpm)); } catch (_) {} }
    h.stage = h.bpm ? 'ready' : 'ask';
    const pick = bpm => () => { h.bpm = bpm; humScreen(true); };
    if (!h.bpm) {
      text('What tempo do you want?', 'Say slow, medium, fast, or a number like 70.');
      options([['You pick', () => humPick()], ['Slow · 50', pick(50)], ['Medium · 80', pick(80)], ['Fast · 110', pick(110)], ['Cancel', cancelHum]]);
      if (aloud) say('hum-tempo');
    } else {
      text('Say “ready” when you want to hum', h.bpm + ' BPM in ' + humBeats + '/4' + (h.note ? ', starting on ' + noteName(h.note) : '') + '. I’m not recording yet.');
      options([['Start', humRecord], ['Hear the tempo', humListen], ...(h.note ? [['Hear the ' + noteName(h.note), () => humTone(0.05)]] : []), [humBeats === 2 ? '4/4 instead' : '2/4 instead', () => { humBeats = humBeats === 2 ? 4 : 2; humScreen(); }], ['Change the tempo', () => { h.bpm = 0; humScreen(); }], ['Cancel', cancelHum]]);
    }
    mainButton();
    humSteps();
  }
  function humPick() {
    if (!hum.bpm) hum.bpm = humBpm;
    humScreen(true);
  }
  const nudge = (words, bpm) => (FASTER.test(words) ? Math.min(240, bpm + 8) : SLOWER.test(words) ? Math.max(40, bpm - 8) : 0);
  function humWords(said) {
    const words = humMeant(said);
    if (!/^(ask|ready)$/.test(hum.stage)) return;
    if (STOP.test(words)) return cancelHum();
    const h = hum, bpm = humBpmIn(words), note = humNote(words);
    if (/\b(cancel|never ?mind|forget it)\b|算了|取消|不哼了/i.test(words)) return cancelHum();
    if (HUM_GO.test(words)) { if (h.stage === 'ask') humPick(); return humRecord(); }
    if (h.stage === 'ready' && !/\d/.test(words) && nudge(words, h.bpm)) { h.bpm = nudge(words, h.bpm); return humScreen(); }
    if (!bpm && /\b(change|different|another|new|switch)\b.{0,12}\b(tempo|speed)\b|换.{0,4}(速度|拍子)/i.test(words)) { h.bpm = 0; return humScreen(); }
    const meter_ = /\b(three|3)[ \/-]?(four|4)\b|waltz|三拍/i.test(words) ? 3 : /\b(four|4)[ \/-]?(four|4)\b|四拍/i.test(words) ? 4 : /\b(two|2)[ \/-]?(four|4)\b|两拍|二拍/i.test(words) ? 2 : 0;
    if (meter_) humBeats = meter_;
    else if (!bpm && note === null) {
      if (HUM_GO.test(words)) { if (h.stage === 'ask') humPick(); return humRecord(); }
      if (YOU_PICK.test(words)) return humPick();
      if (HUM_PLAY.test(words)) { if (h.stage === 'ask') { humPick(); } return humListen(); }
      return humLost();
    }
    if (bpm) h.bpm = bpm;
    if (note !== null) h.note = note;
    if (YOU_PICK.test(words)) return humPick();
    humScreen(true);
    if (h.stage === 'ready' && HUM_GO.test(words.replace(/^.*[,，.。] */, ''))) humRecord();
  }
  function humLost() {                                      // a sound or words that aren't an answer, perhaps humming that started too early
    $('subtitle').textContent = tr(hum.stage === 'ready' ? 'I’m not recording yet. Say “ready” or click Start, then hum after the clicks.' : 'I need a tempo first. Say slow, medium, fast, or a number like 70.');
  }
  function humQuietly(seconds) {                            // Beluga's own tone and clicks aren't words for it to read
    dropSegment();
    clearTimeout(humQuietly.t);
    humQuietly.t = setTimeout(speakingUp(), seconds * 1000);
  }
  let humSounds = [];
  function hushHum() {                                       // the example clicks and note end now
    humSounds.forEach(o => { try { o.stop(); } catch (_) {} });
    humSounds = [];
    if (humQuietly.t) { clearTimeout(humQuietly.t); humQuietly.t = 0; ownSound++; quietAgain(); }
  }
  function humTone(after) {                                 // the note to start from: before the clicks, and when you click it
    if (!meter || !hum || !hum.note) return 0;
    const c = meter.ctx, o = c.createOscillator(), g = c.createGain(), t = c.currentTime + after;
    o.type = 'triangle';
    o.frequency.value = 440 * Math.pow(2, (hum.note - 69) / 12);
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.2, t + 0.03);
    g.gain.setValueAtTime(0.2, t + 0.8);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.2);
    o.connect(g).connect(c.destination);
    o.start(t);
    o.stop(t + 1.25);
    humSounds.push(o);
    humQuietly(after + 1.35);
    return after + 1.3;
  }
  function humListen() {                                    // "tap the tempo": a few clicks
    if (!meter) return;
    const from = 0.1, spb = 60 / hum.bpm, clicks = humBeats === 3 ? 6 : 4;
    hushHum();
    for (let k = 0; k < clicks; k++) humSounds.push(tick(meter.ctx, meter.ctx.currentTime + from + k * spb, k % humBeats === 0));
    humQuietly(from + clicks * spb);
    $('subtitle').textContent = tr('This is ' + hum.bpm + ' BPM. Say “ready” when you want to hum.');
  }
  // The click: a short soft "do", higher on beat 1, always exactly the same, so it can be taken out of the recording again.
  function tick(ctx, when, accent) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = accent ? 2000 : 1600;
    g.gain.setValueAtTime(0.0001, when);
    g.gain.linearRampToValueAtTime(accent ? 0.06 : 0.04, when + 0.002);
    g.gain.exponentialRampToValueAtTime(0.0001, when + 0.05);
    o.connect(g).connect(ctx.destination);
    o.start(when);
    o.stop(when + 0.06);
    return o;
  }
  async function humRecord() {
    if (!hum || hum.stage !== 'ready') return;
    const h = hum;
    h.stage = 'count';
    h.beats = humBeats;
    hushMimi();
    hushHum();
    h.count = countIn(h.beats);
    text('Get ready…', 'Here’s your ' + noteName(h.note) + '. ' + h.count + ' clicks come next.');
    options([['Cancel', cancelHum]]);
    humSteps();
    if (!live) micStart();
    for (let i = 0; i < 60 && !meter; i++) await new Promise(r => setTimeout(r, 100));
    if (hum !== h) return;
    if (!meter) { hum = null; return text('I can’t hear the microphone.', 'Check that Microphone is allowed for Beluga.'); }
    dropSegment();
    stopPreview();
    humming = true;
    const ctx = meter.ctx, rate = ctx.sampleRate, size = 4096, spb = 60 / h.bpm;
    h.chunks = [];
    h.rate = rate;
    h.began = Infinity;                                    // the clock time of the first recorded sample
    h.tap = ctx.createScriptProcessor(size, 1, 1);
    h.source = meter.source;
    h.tap.onaudioprocess = e => {
      h.chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      h.began = Math.min(h.began, ctx.currentTime - h.chunks.length * size / rate);      // blocks can arrive late, never early
    };
    h.source.connect(h.tap);
    h.tap.connect(meter.mute);
    h.first = ctx.currentTime + 0.35 + humTone(0.2);         // the first click of the count-in, once the note has ended
    h.levels = [];
    h.loud = 0;
    h.quietFrom = 0;
    let k = 0, shown = '';
    h.timer = setInterval(() => {
      const now = ctx.currentTime;
      while (h.first + k * spb < now + 0.3) { tick(ctx, h.first + k * spb, k % h.beats === 0); k += 1; }
      const beat = Math.floor((now - h.first) / spb), bar = beat < h.count ? 0 : 1, say_ = beat < 0 ? '' : String(beat + 1);
      const words = bar < 1 ? say_ || 'Get ready…' : 'Hum now!';
      if (words !== shown) {
        shown = words;
        $('headline').textContent = tr(words);
        if (beat < 0) { /* the note is playing, and the screen says so */ }
        else if (bar < 1) $('subtitle').textContent = tr('Listen to the clicks. Don’t hum yet.');
        else {
          h.stage = 'sing';
          $('subtitle').textContent = tr('I’m recording. When you stop humming, I stop too.');
          options([['I’m done', finishTake], ['Cancel', cancelHum]]);
          mainButton();
          humSteps();
          update();
        }
      }
      // It ends by itself after two and a half quiet seconds. The middle level of the last second ignores the clicks.
      h.levels = h.levels.concat(level).slice(-20);
      const mid = h.levels.slice().sort((a, b) => a - b)[h.levels.length >> 1];
      if (bar < 1) return;
      h.loud = Math.max(h.loud, mid);
      if (h.loud > Math.max(0.03, floor * 2) && mid < h.loud * 0.25) { if (!h.quietFrom) h.quietFrom = now; else if (now - h.quietFrom > 2.5) finishTake(); }
      else h.quietFrom = 0;
      if (now - h.first > 180) finishTake();
    }, 50);
    update();
  }
  function humStop(h) {
    clearInterval(h.timer);
    humming = false;
    if (h.tap) { try { h.source.disconnect(h.tap); h.tap.disconnect(); } catch (_) {} h.tap = null; }
  }
  function cancelHum() {
    hushHum();
    if (hum) humStop(hum);
    hum = null;
    humSteps();
    live ? listen() : idle();
  }
  function humWav(chunks, rate) {                            // the take as it was, 16 bit, at the microphone's own rate
    const n = chunks.reduce((a, c) => a + c.length, 0), out = new DataView(new ArrayBuffer(44 + n * 2)), put = (o, t) => [...t].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
    put(0, 'RIFF'); out.setUint32(4, 36 + n * 2, true); put(8, 'WAVEfmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); put(36, 'data'); out.setUint32(40, n * 2, true);
    let o = 44;
    for (const c of chunks) for (const v of c) { out.setInt16(o, Math.max(-1, Math.min(1, v)) * 32767, true); o += 2; }
    return new Blob([out], {type: 'audio/wav'});
  }
  async function finishTake() {
    const h = hum;
    if (!h || h.stage !== 'sing' || !h.chunks) return;
    humStop(h);
    h.stage = 'read';
    const ctx = meter && meter.ctx, late = ctx ? (ctx.baseLatency || 0) + (ctx.outputLatency || 0) : 0;
    const bar = Math.max(0, h.first + h.count * 60 / h.bpm - h.began + late);       // where bar 1 starts in the recording
    const seconds = h.chunks.reduce((a, c) => a + c.length, 0) / h.rate;
    tell({type: 'log', text: 'hum: ' + seconds.toFixed(1) + ' s at ' + h.bpm + ' BPM, bar 1 at ' + bar.toFixed(2) + ' s, loudest ' + h.loud.toFixed(3)});
    text('Got it! Writing down the notes…', 'This takes a few seconds. You don’t need to do anything.');
    options([]);
    humSteps();
    update();
    const wait = loading('Finding the notes');
    const res = await fetch('/api/hum?bpm=' + h.bpm + '&beats=' + h.beats + '&bar=' + bar.toFixed(4), {method: 'POST', headers: {'Content-Type': 'audio/wav'}, body: humWav(h.chunks, h.rate)})
      .then(x => x.json()).catch(() => ({error: 'I couldn’t read that take.'})).finally(wait.stop);
    if (hum !== h) return;
    hum = null;
    if (res.error) {
      text('I couldn’t find a melody. Let’s try again.', res.error);
      options([['Hum again', () => enterHum(h.bpm, h.note)], ['Done', () => (live ? listen() : idle())]]);
      mainButton();
      humSteps();
      return update();
    }
    res.note = h.note;
    showTake(res);
  }
  let playUntil = 0, takeFresh = 0;                          // the melody is heard until then; and for how long the screen needs no name
  // "Open it in Logic" means the melody you just hummed, in a project of its own, never one of your other projects. It also counts after you've left
  // its screen. Once it's there, only words about the melody mean it again, and "my project" never does.
  let lastTake = null;
  function toLogic(words) {
    const t = words.replace(/’/g, '\''), n = (t.match(/[a-z0-9']+|[\u3400-\u9fff]/gi) || []).length;
    if (!/\blogic\b/i.test(t) || /\b(project|session|song|existing|don'?t|not|quit|close)\b|项目|工程|别|不要|关/i.test(t) || !/\b(open|put|send|export|import|bring|move|drop|turn|get|load|add|take|show|see|play|make|use)\b|打开|放|导|发|送|弄|转/i.test(t) || n > 24) return false;
    const about = /\b(it|this|that|them|notes?|melody|tune|humm?(ed|ing)?|sang|sung|midi)\b|旋律|哼|唱|它|这|刚才/i.test(t);
    return !!tempoChoice || !!(lastTake && performance.now() - lastTake.heardAt < 1800000 && (about || (!lastTake.inLogic && n <= 6)));
  }
  let takeAside = null;                                      // a result you were looking at when something else was said
  function leaveTake() { tempoChoice = null; playUntil = 0; if (audioOut) { audioOut.close(); audioOut = null; } }
  const takeCommand = words => toLogic(words) || [TAKE_DONE, TAKE_HUM, TAKE_PLAY, TAKE_OPEN].some(re => re.test(words.replace(/’/g, '\'')));
  function showTake(res, quiet) {                            // play it back, then Logic
    takeAside = null;
    tempoChoice = lastTake = res;
    if (!quiet) res.heardAt = performance.now();
    state = live ? 'listen' : 'done';
    mini = false;
    $('task').classList.add('hide');
    const key = (res.key || 'your key').replace(':', ' '), where = 'In ' + (lang === 'zh' ? key.replace(' major', ' 大调').replace(' minor', ' 小调') : key) + ', at ' + res.bpm + ' BPM. ';
    text('I heard ' + res.notes.length + ' notes', where + (res.name ? 'From ' + short(res.name, 30) + ', saved in Music, in the folder Beluga.' : quiet ? 'Does it sound right?' : 'I’m playing them now. Does it sound right?'));
    options([['Open in Logic', () => chooseTempo(res.bpm)], ['Play it again', () => playPreview(res.bpm)], ...(res.name ? [] : [['Hum again', () => { leaveTake(); enterHum(res.bpm, res.note); }]]),
      ['Done', () => { leaveTake(); live ? listen() : idle(); }]]);
    mainButton();
    humSteps();
    update();
    if (!quiet) playPreview(res.bpm);
  }
  function playPreview(bpm) {
    // Piano-like notes plus a soft click on each beat, at the chosen tempo (not saved anywhere).
    const res = tempoChoice;
    if (!res) return;
    lastPreview = bpm;
    try {
      if (audioOut) audioOut.close();
      audioOut = new (window.AudioContext || window.webkitAudioContext)();
      const ctx = audioOut, first = res.notes[0].start, scale = (60 / bpm) / res.beat_seconds, t0 = ctx.currentTime + 0.1;
      let end = 0;
      res.notes.forEach(n => {
        const s = t0 + (n.start - first) * scale, d = Math.max(0.12, (n.end - n.start) * scale);
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = 'triangle';
        o.frequency.value = 440 * Math.pow(2, (n.midi - 69) / 12);
        g.gain.setValueAtTime(0, s);
        g.gain.linearRampToValueAtTime(0.18, s + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, s + d + 0.25);
        o.connect(g); g.connect(ctx.destination); o.start(s); o.stop(s + d + 0.3);
        end = Math.max(end, s + d);
      });
      playUntil = performance.now() + (end - ctx.currentTime) * 1000;
      takeFresh = playUntil + 30000;
      setTimeout(() => { if (tempoChoice === res) update(); }, takeFresh - performance.now() + 50);
      const beats = (res.meter || [4])[0];                 // the click stays on the beat; the notes are where you sang them
      for (let k = Math.ceil(first / res.beat_seconds - 0.01); ; k++) {
        const at = t0 + Math.max(0, k * res.beat_seconds - first) * scale;
        if (at >= end) break;
        tick(ctx, at, k % beats === 0);
      }
    } catch (_) {}
  }
  const only = re => new RegExp('^[\\s,.!?，。！？]*(?:(?:ok|okay|yes|yeah|please|can you|could you|let me|i want to|beluga|好|请|帮我)[\\s,.!?，。！？]*)*(?:' + re + ')(?:[\\s,.!?，。！？]*(?:please|now|again|one more time|for me|beluga|吧|一下|一遍))*[\\s,.!?，。！？]*$', 'i');
  const TAKE_OPEN = only('ok|okay|yes|yeah|yep|sure|good|great|perfect|(?:that|it) sounds (?:good|right|great)|looks good|open(?: it| that| them)?(?: up)?(?: in| with)?(?: logic)?(?: pro)?|logic(?: pro)?|好的?|可以|对|是的?|没错|(?:在 ?logic ?(?:pro)? ?里?)?打开(?:它|logic)?');
  const TAKE_PLAY = only('(?:play|hear|listen to|replay)(?: (?:it|that|this|them|the (?:melody|notes)))?(?: back)?|again|再?(?:听|放|播放?)');
  const TAKE_HUM = /^.{0,24}\b(hum|sing|record|redo|try)\b.{0,12}\bagain\b|重新?(哼|录|唱)|再(哼|录|唱)/i;
  const TAKE_DONE = only("cancel|never ?mind|done|i'?m done|no|no thanks|close(?: it)?|算了|不用了?|关掉|完成");
  function tempoWords(said) {                                 // after a take: open it, hear it, or do it again
    const res = tempoChoice, words = said.replace(/’/g, '\'');
    if (TAKE_DONE.test(words)) { leaveTake(); return live ? listen() : idle(); }
    if (toLogic(words)) return chooseTempo(res.bpm);
    if (TAKE_HUM.test(words)) { leaveTake(); return enterHum((!/\d/.test(words) && nudge(words, res.bpm)) || humBpmIn(words) || res.bpm, res.note); }      // "hum it again, slower"
    if (TAKE_PLAY.test(words)) return playPreview(res.bpm);
    if (TAKE_OPEN.test(words)) return chooseTempo(res.bpm);
    leaveTake();                                             // anything else is a new request; the result comes back if it wasn't for Beluga
    humSteps();
    heard(words);
    takeAside = res;
  }
  async function chooseTempo(bpm, take) {
    const res = take || tempoChoice;
    leaveTake();
    takeAside = null;
    humSteps();
    text('Opening it in Logic at ' + bpm + ' BPM…', res.name ? 'Your recording stays as it is.' : 'Your original take is kept as you hummed it.');
    options([]);
    update();
    const r = await api('/api/hum/logic', {id: res.id, bpm}).catch(() => ({status: 0}));
    if (r.status !== 200) return failed(r.error || 'I couldn’t make the MIDI file.');
    if (r.opened === false) {
      text('Your notes are saved', 'I couldn’t open Logic Pro. The MIDI file is “' + r.midi.split('/').pop() + '”, in Beluga’s folder in Music.');
      options([['Done', () => (live ? listen() : idle())]]);
      state = 'done';
      return update();
    }
    res.inLogic = true;
    const name = r.midi.split('/').pop(), here = $('headline').textContent;
    setTimeout(() => $('headline').textContent === here && state !== 'work' && !hum && send('Logic Pro is opening the MIDI file "' + name + '" at ' + bpm + ' BPM. When the project is open, ' +
      'check that the tempo in the control bar shows ' + bpm + ' and press Space to play it from the start. Change nothing else. These are the notes of the melody they just gave you, in a new project of their own. ' +
      'If Logic shows another project, that isn\'t it: leave that one exactly as it is, and open ' + r.midi + ' with File > Open.'), 6000);
  }

  // While listening, the lines plot the live microphone samples (flat in silence, your voice's
  // real shape when you speak). Off-mic they keep the mockup's calm animation.
  function drawSignal() {
    const buf = meter.buf, n = buf.length;
    lines.forEach((p, i) => {
      const a = i < 17 ? i / 16 : (i - 17) / 9;
      const offset = (i * 13) % (n - 401);            // each line shows a slightly later stretch of the signal
      const gain = 230 * (0.55 + 0.45 * a);
      let d = '';
      for (let x = 0; x <= 400; x += 8) {
        const env = Math.pow(Math.sin((x / 400) * Math.PI), .75);
        const v = Math.max(-58, Math.min(58, buf[offset + x] * gain));
        d += (x === 0 ? 'M' : 'L') + x + ' ' + (76 + env * v).toFixed(2);
      }
      p.setAttribute('d', d);
    });
  }
  // Drawing costs the same CPU that Whisper needs, so it runs at a calm rate. When nothing happens the whale and the waves go on,
  // the waves slower and with fewer points; hidden or minimized, nothing is drawn.
  let touched = performance.now();
  ['pointermove', 'pointerdown', 'keydown'].forEach(k => document.addEventListener(k, () => { touched = performance.now(); rest(); }, true));
  resting_ = () => mini || document.hidden || (state === 'idle' && !humming && performance.now() - touched > 6000);
  function rest() { document.documentElement.classList.toggle('still', resting_()); }
  const stillStyle = document.createElement('style');
  stillStyle.textContent = `.still .panel *:not(.whale-wrap):not(.tail):not(.eye):not(.bubble),.still .panel{animation-play-state:paused!important}
    ${native ? '.panel,.compact,.demo-controls{backdrop-filter:none!important;-webkit-backdrop-filter:none!important}' : ''}
    .bubble{will-change:transform,opacity}`;
  document.head.append(stillStyle);
  const stateNow = update;
  update = function () { touched = performance.now(); stateNow(); rest(); };
  waveLoop = function (t) {
    const calm = resting_();
    if (calm) rest();
    if (mini || document.hidden) { if (!reduced) setTimeout(() => requestAnimationFrame(waveLoop), 400); return; }
    if (live && meter && state !== 'idle') {
      if (t - lastTime > 48) { lastTime = t; drawSignal(); }
      if (!reduced) requestAnimationFrame(waveLoop);
      return;
    }
    if (t - lastTime > (calm ? 95 : 66) || !lastTime) {
      lastTime = t;
      const time = reduced ? 0 : t * .001;
      const level = live ? 0.05 : state === 'work' ? 1.17 : .75;  // mic on but no signal yet: flat
      const wobble = live ? 0 : 1;
      lines.forEach((p, i) => {
        let d = '';
        const a = i < 17 ? i / 16 : (i - 17) / 9;
        for (let x = 0; x <= 400; x += calm ? 16 : 8) {
          const u = x / 400, env = Math.pow(Math.sin(u * Math.PI), .75);
          const amp = level * (19 + 12 * Math.sin(a * 3.14) + 4 * Math.sin(time * 1.7 + a));
          const y = 76 + env * (Math.sin(x * .032 + time * (live ? 2.6 : .8) + a * 2.8 + (i >= 17 ? 2 : 0)) * amp * .8 +
            (Math.sin(x * .059 - time * .9 + a * 4) * 6 + Math.sin(x * .017 + time + a * 2) * 5) * wobble);
          d += (x === 0 ? 'M' : 'L') + x + ' ' + y.toFixed(2);
        }
        p.setAttribute('d', d);
      });
    }
    if (calm && !reduced) setTimeout(() => requestAnimationFrame(waveLoop), 80);
    else if (!reduced) requestAnimationFrame(waveLoop);
  };

  // The minimized pill's bars follow the same level while the mic is on.
  const bars = [...$('miniWave').querySelectorAll('i')];
  const barBase = bars.map(b => parseFloat(b.style.height) || 12);
  const BANDS = [[85, 255], [255, 500], [500, 1000], [1000, 2000], [2000, 4000]]; // Hz, where a voice lives
  function bandLevel(lo, hi) {
    const binHz = meter.rate / 2 / meter.freq.length;
    let sum = 0, count = 0;
    for (let k = Math.floor(lo / binHz); k <= Math.ceil(hi / binHz) && k < meter.freq.length; k++) {
      sum += meter.freq[k];
      count++;
    }
    return count ? sum / count / 255 : 0;
  }
  function drawMiniBars() {
    bars.forEach((b, i) => {
      if (live && meter) {
        b.style.animation = 'none';
        b.style.height = Math.round(3 + Math.min(1, bandLevel(...BANDS[i]) * 1.6) * 21) + 'px';
      } else {
        b.style.animation = '';
        b.style.height = barBase[i] + 'px';
      }
    });
  }

  if (native) tell({type: 'permissions'});

  // While permissions are missing, the mic and typed requests show the checklist instead.
  // The mic needs only Microphone. If it's missing, say so and offer to allow it; nothing else blocks.
  const guarded = fn => (...a) => {
    if (perms && !perms.microphone.ok && !live) {
      text('Beluga can’t hear you yet', 'Allow Microphone, then click the mic again.');
      options([['Allow Microphone', () => tell({type: 'permission', name: 'microphone'})], ['Allow all', allowAll]]);
      return update();
    }
    return fn(...a);
  };
  $('mic').onclick = guarded($('mic').onclick);

  // ---- history: past requests and what Beluga did ---------------------------
  const histStyle = document.createElement('style');
  histStyle.textContent = `.history{margin:0 16px 15px;max-height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:8px}
    .hist-item{border:1px solid #e1e8f5;background:#ffffff93;border-radius:14px;padding:11px 13px;text-align:left}
    .hist-top{display:flex;align-items:center;gap:6px;font-size:11px;color:#8491ad}
    .hist-ok{width:15px;height:15px;border-radius:50%;display:grid;place-items:center;color:#fff;flex-shrink:0}
    .hist-ok svg{width:10px;height:10px}
    .hist-req{font-size:13px;font-weight:600;letter-spacing:-.2px;margin-top:5px;color:#25345b}
    .hist-ans{font-size:12px;color:#7d8aa6;margin-top:3px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
    .hist-empty{font-size:12px;color:#8491ad;text-align:center;padding:8px}
    .hist-sent{font-size:11px;color:#9aa5bd;margin-top:5px}
    .hist-do{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.hist-do button,.hist-more{font-size:12px;color:#3f5a91;padding:6px 10px;border-radius:9px;border:1px solid #dce6f5;background:#fff}
    .hist-do button.go{background:#4a6fe0;border-color:#4a6fe0;color:#fff}.hist-do button:hover,.hist-more:hover{filter:brightness(.96)}
    .hist-more{align-self:center;flex-shrink:0}
    .talk{flex-shrink:0}.talk-you{align-self:flex-end;max-width:88%;background:#4a6fe0;color:#fff;border-radius:14px 14px 4px 14px;padding:8px 12px;font-size:13px;line-height:1.45;margin-left:auto;width:fit-content}
    .talk-day{font-size:11px;color:#6f7c98;text-align:right;margin:3px 2px 7px}
    .talk-did{border-left:2px solid #d5dff0;margin:0 0 8px 4px;padding:0 0 0 11px;font-size:12px;line-height:1.5;color:#55627f}
    .talk-did div{margin-bottom:4px;overflow-wrap:anywhere}.talk-did .wrong{color:#a8455f}.talk-did details{color:#6f7c98}.talk-did summary{cursor:pointer;color:#4f6796}
    .talk-ans{background:#ffffffc4;border:1px solid #e1e8f5;border-radius:14px 14px 14px 4px;padding:9px 12px;font-size:13px;line-height:1.5;color:#25345b;white-space:pre-wrap;overflow-wrap:anywhere;margin-bottom:12px}
    .history.open{max-height:340px;user-select:text;-webkit-user-select:text}`;
  document.head.append(histStyle);
  const histBtn = document.createElement('button');
  histBtn.className = 'icon';
  histBtn.id = 'history';
  histBtn.title = 'History';
  histBtn.setAttribute('aria-label', 'Show past requests');
  histBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';
  document.querySelector('.controls').prepend(histBtn);
  const histBox = document.createElement('div');
  histBox.className = 'history hide';
  histBox.id = 'historyList';
  $('task').after(histBox);

  const when = iso => {
    if (!iso) return '';
    const d = new Date(iso), today = new Date();
    const place = lang === 'zh' ? 'zh-CN' : 'en-US', time = d.toLocaleTimeString(place, {hour: 'numeric', minute: '2-digit'});
    return d.toDateString() === today.toDateString() ? (lang === 'zh' ? '今天 ' : 'Today ') + time : d.toLocaleDateString(place, {month: 'short', day: 'numeric'}) + ' ' + time;
  };
  const esc = t => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

  // "What was sent?": everything that left the Mac for this request, by kind.
  function sentLine(sent) {
    if (!sent) return '';
    const zh = lang === 'zh', parts = [zh ? '你的话' : 'your words'];
    const add = (n, en1, enN, zhw) => n && parts.push(zh ? n + ' ' + zhw : n + ' ' + (n === 1 ? en1 : enN));
    add(sent.screenshots, 'screenshot', 'screenshots', '张屏幕截图');
    add(sent.photos, 'camera photo', 'camera photos', '张相机照片');
    add(sent.app_text, 'text read from an app', 'texts read from apps', '次读取的应用文字');
    add(sent.facts, 'saved fact', 'saved facts', '条记住的信息');
    add(sent.past_tasks, 'past-task summary', 'past-task summaries', '条过去任务摘要');
    add(sent.earlier, 'earlier task in this conversation', 'earlier tasks in this conversation', '个本次对话里之前的任务');
    const to = sent.to || 'Claude Code';
    return (zh ? '发送给 ' + to + '：' : 'Sent to ' + to + ': ') + parts.join(' · ');
  }

  let talkBefore = null;                                 // the conversation you were in, if you only came to look
  function closeHistory(back) {
    if (back && talkBefore) ({session, sessionTasks, workflow} = talkBefore);
    talkBefore = null;
    histBox.classList.add('hide');
    histBox.classList.remove('open');
    histBtn.classList.remove('selected');
  }
  function historyScreen(title, sub, buttons) {
    dropScreen();
    stopTimer();
    mini = false;
    state = 'idle';
    hideDetails();
    flowBox.classList.add('hide');
    $('task').classList.add('hide');
    text(title, sub);
    options(buttons);
    histBtn.classList.add('selected');
    histBox.classList.remove('hide');
    histBox.innerHTML = `<div class="hist-empty">${tr('Loading…')}</div>`;
    update();
  }
  const histItem = it => `
      <div class="hist-item">
        <div class="hist-top"><span class="hist-ok" style="background:${it.ok ? '#6cc9b8' : '#e7a0b5'}">${icon(it.ok ? 'check' : 'square')}</span>
          ${esc(when(it.at))}${it.tasks > 1 ? ' · ' + (lang === 'zh' ? it.tasks + ' 个任务' : it.tasks + ' tasks') : ''}${it.steps ? ' · ' + (lang === 'zh' ? it.steps + ' 步' : it.steps + (it.steps === 1 ? ' step' : ' steps')) : ''}${it.seconds ? ' · ' + Math.round(it.seconds) + (lang === 'zh' ? ' 秒' : ' s') : ''}</div>
        <div class="hist-req">${esc(it.title)}</div>
        <div class="hist-ans">${esc(tr(it.answer))}</div>
        <div class="hist-sent">${esc(sentLine(it.sent))}</div>
        <div class="hist-do"><button type="button" class="go" data-talk="${esc(it.id)}">${tr('Continue this task')}</button>${
          it.run ? `<button type="button" data-run="${esc(it.run)}">${tr('Save as workflow')}</button>` : ''}</div>
      </div>`;
  async function openHistory() {
    if (state === 'work') return; // keep the running task in view
    closeHistory(true);
    historyScreen('History', 'Your past conversations, newest first.', [['Back', () => { closeHistory(true); live ? listen() : idle(); }]]);
    const PAGE = 30;
    let shown = 0;
    const more = async () => {
      let items = [];
      try { items = (await fetch(`/api/talks?limit=${PAGE}&skip=${shown}`).then(r => r.json())).items || []; } catch (_) {}
      if (!shown) histBox.innerHTML = items.length ? '' : `<div class="hist-empty">${tr('Nothing yet. Your requests will show up here.')}</div>`;
      histBox.querySelector('.hist-more')?.remove();
      histBox.insertAdjacentHTML('beforeend', items.map(histItem).join('') + (items.length === PAGE ? `<button type="button" class="hist-more">${tr('Show earlier ones')}</button>` : ''));
      shown += items.length;
      histBox.querySelectorAll('[data-run]').forEach(b => { b.onclick = () => flowFrom(b.dataset.run); });
      histBox.querySelectorAll('[data-talk]').forEach(b => { b.onclick = () => continueTalk(b.dataset.talk); });
      const button = histBox.querySelector('.hist-more');
      if (button) button.onclick = more;
      update();
    };
    await more();
  }

  // "Continue this task": the conversation as it was, what Beluga did, and the next thing you say goes on from there.
  const logLine = e => (e.left_out ? `<div>… ${lang === 'zh' ? '省略了 ' + e.left_out + ' 步' : e.left_out + ' steps left out'}</div>` : '')
    + (e.said ? `<div>${esc(e.said)}</div>` : '') + (e.did ? `<div>• ${esc(e.did)}</div>` : '') + (e.wrong ? `<div class="wrong">${tr('Didn’t work')}: ${esc(e.wrong)}</div>` : '')
    + (e.saw ? `<details><summary>${tr('On screen')}</summary>${esc(e.saw)}</details>` : '');
  async function continueTalk(id) {
    if (state === 'work') return;
    const was = {session, sessionTasks, workflow};
    historyScreen('Continue this task', 'Here’s what we did. Tell me what to do next.', [['Pick up where you left off', () => send(lang === 'zh' ? '从上次停下的地方继续。' : 'Continue where you left off.')], ['Back', openHistory]]);
    histBox.classList.add('open');
    const talk = await fetch('/api/talk?id=' + encodeURIComponent(id)).then(r => r.json()).catch(() => ({}));
    if (histBox.classList.contains('hide')) return;
    if (!talk.turns) return void (histBox.innerHTML = `<div class="hist-empty">${esc(tr(talk.error || 'I can’t find that conversation any more.'))}</div>`);
    talkBefore = talkBefore || was;
    session = talk.id;
    sessionTasks = talk.turns.length;
    workflow = talk.id === was.session ? was.workflow : '';
    histBox.innerHTML = talk.turns.map(t => `<div class="talk"><div class="talk-you">${esc(t.request)}</div><div class="talk-day">${esc(when(t.at))}</div>${
      t.log.length ? `<div class="talk-did">${t.log.map(logLine).join('')}</div>` : ''}<div class="talk-ans">${esc(t.answer)}</div></div>`).join('');
    histBox.scrollTop = histBox.scrollHeight;             // the latest part, where you go on from
    update();
    tell({type: 'focus'});
    $('entry').focus();
  }
  window.belugaContinue = () => ({session, tasks: sessionTasks, shown: histBox.classList.contains('open') ? histBox.querySelectorAll('.talk').length : 0});
  histBtn.onclick = () => (histBox.classList.contains('hide') ? openHistory() : (closeHistory(true), live ? listen() : idle()));
  const sendBase = send;
  send = (...a) => { closeHistory(); return sendBase(...a); };

  // ---- camera: hold your phone up and Beluga reads it ------------------------
  const camStyle = document.createElement('style');
  camStyle.textContent = `.camera{margin:0 16px 12px;border-radius:17px;overflow:hidden;background:#1d2433;position:relative;aspect-ratio:4/3}
    .camera video{width:100%;height:100%;object-fit:cover;transform:scaleX(-1);display:block}
    .camera .cam-hint{position:absolute;left:0;right:0;bottom:8px;text-align:center;font-size:12px;color:#fff;text-shadow:0 1px 4px #0008}`;
  document.head.append(camStyle);
  const camBox = document.createElement('div');
  camBox.className = 'camera hide';
  camBox.innerHTML = '<video autoplay playsinline muted></video><div class="cam-hint"></div>';
  const camHint = () => { camBox.querySelector('.cam-hint').textContent = tr('Hold your phone up to the camera'); };
  $('task').before(camBox);
  const camVideo = camBox.querySelector('video');
  const camBtn = document.createElement('button');
  camBtn.className = 'icon';
  camBtn.id = 'cameraBtn';
  camBtn.title = 'Show Beluga something';
  camBtn.setAttribute('aria-label', 'Show Beluga something with the camera');
  camBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>';
  document.querySelector('.controls').prepend(camBtn);
  let camStream = null;
  const cameraOn = () => !!camStream;
  async function openCamera() {
    if (state === 'work' || camStream) return;
    dropScreen();
    stopTimer();
    mini = false;
    state = 'idle';
    $('task').classList.add('hide');
    try {
      const want = [{width: {ideal: 1280}, height: {ideal: 960}}, true];        // what it can do best, then whatever it can do
      for (const video of want) {
        try { camStream = await navigator.mediaDevices.getUserMedia({video}); break; } catch (e) {
          tell({type: 'log', text: 'camera: ' + e.name + ', ' + e.message});
          if (video === true || e.name === 'NotAllowedError') throw e;
        }
      }
    } catch (e) {
      const no = e.name === 'NotAllowedError';
      text('I can’t use the camera', no ? 'Allow Camera for Beluga in System Settings › Privacy & Security.' : 'Another app may be using it. Close that app, then try again.');
      return update();
    }
    camVideo.srcObject = camStream;
    camHint();
    camBox.classList.remove('hide');
    camBtn.classList.add('selected');
    text('Show me', live ? 'Hold it steady, then say “OK” or click Use this.' : 'Hold it steady, then click Use this.');
    options([['Use this', takePhoto], ['Cancel', closeCamera]]);
    update();
  }
  function closeCamera() {
    if (camStream) camStream.getTracks().forEach(t => t.stop()); // the camera light goes off at once
    camStream = null;
    camVideo.srcObject = null;
    camBox.classList.add('hide');
    camBtn.classList.remove('selected');
    if (state !== 'work') { live ? listen() : idle(); }
  }
  async function takePhoto() {
    if (!camStream) return;
    const c = document.createElement('canvas');
    c.width = camVideo.videoWidth || 1280;
    c.height = camVideo.videoHeight || 960;
    c.getContext('2d').drawImage(camVideo, 0, 0, c.width, c.height);
    const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
    closeCamera();
    const ok = await fetch('/api/photo', {method: 'POST', headers: {'Content-Type': 'image/jpeg'}, body: blob}).then(r => r.ok).catch(() => false);
    if (!ok) return text('I couldn’t save that photo', 'Try showing it again.');
    photoReady = true;
    text('Got it. What should I do with it?', live ? 'Just tell me.' : 'Type what you want me to do.');
    options([]);
    update();
  }
  camBtn.onclick = () => (camStream ? closeCamera() : openCamera());

  // ---- Chinese wording: the panel follows the language you last used ----------
  // Fixed phrases translate exactly; phrases with numbers or names use patterns.
  const ZH = {
    'Is it right now?': '现在对了吗？', 'I learned a new way': '我学会了新的做法', 'See the recording': '看录下的步骤', 'Go back to the old way': '用回以前的做法', 'Teach something new': '教新的', 'Teach again': '重新教',
    'What you’ve taught me': '你教过我的', 'Back to the old way.': '用回以前的做法了。', 'The new one is kept, in case you want it.': '新的做法也留着，随时可以换回来。', 'Tell me what’s wrong or missing.': '告诉我哪里不对，或者少了什么。',
    'What should I do differently?': '我应该怎么改？', 'Tell me, and I’ll learn it as a new version.': '告诉我，我会记成新的版本。', 'Okay, changing that.': '好的，正在改。', 'Next time, just ask me to do it.': '下次直接叫我做就行。', 'Share': '分享', 'Share this workflow?': '要分享这个工作流吗？', 'Make the copy': '做一份副本', 'Taking out your personal details…': '正在去掉你的个人信息…', 'This takes about half a minute.': '大约需要半分钟。',
    'Read it before you share it': '分享前请先看一遍', 'Taken out:': '已去掉：', 'Save the copy': '保存副本', 'Saved a copy you can share': '可以分享的副本已保存', 'I couldn’t make a clean copy.': '没能做出干净的副本。',
    'It’s in the workflows folder, ready to commit.': '在 workflows 文件夹里，可以提交了。', 'To contribute it, add this file to the workflows folder of the Beluga repo.': '想贡献的话，把这个文件放进 Beluga 仓库的 workflows 文件夹。',
    'Shared by someone else': '别人分享的', 'Shared by someone else, edited by you': '别人分享的，你改过', 'The mic is off. I’m still working on it.': '麦克风关了，我还在继续做。', 'Okay, I stopped.': '好的，停下了。', 'What next? I’m still listening.': '接下来做什么？我还在听。',
    'I can’t record right now.': '现在没法录。', 'I didn’t see any steps.': '我没看到任何步骤。', 'What made you choose that? Your reasons are what I can’t see.': '为什么这样选？你的理由是我看不到的。', 'Say it, or just start typing.': '说出来，或者直接打字。',
    'Edit': '编辑', 'Delete': '删除', 'Keep it': '留着', 'This can’t be undone.': '删了就找不回来了。',
    'Teach Beluga a task': '教 Beluga 做一件事', 'What should I learn?': '要教我什么？', 'Name it, like “修音 in Logic Pro” or “send my weekly report”.': '给它起个名字，比如“在 Logic 里修音”。',
    'How will I know it’s done right?': '怎样才算做好了？', 'One sentence is enough. Example: “In tune, but it still sounds like me.”': '一句话就行，比如“音准了，但还像我自己的声音”。',
    'Show me once, and talk me through it.': '做一遍给我看，边做边讲。', 'Get the app ready first. I’ll save your clicks, keys and screenshots on this Mac, and your reasons matter most.': '先把软件准备好。点击、按键和截图只存在这台 Mac 上，最重要的是你为什么这样做。',
    'Do it your normal way. Tell me why as you go.': '照平时的做法来，边做边告诉我为什么。', 'Thinking it through…': '我想一想…', 'Writing down what you did and why.': '正在记下你做了什么、为什么。',
    'Here’s what I learned': '我学到了这些', 'Is this how you do it?': '是这样做的吗？', 'Let me try it': '让我试试', 'Change something': '改一下', 'Looks right': '没错', 'Skip': '跳过', 'Start': '开始', 'Done teaching': '教完了',
    'What should I change?': '要改什么？', 'That’s right': '对了', 'Not quite': '不太对', 'Teach me how': '教我怎么做', 'What I’ve learned': '我学过的', 'Got it.': '明白了。', 'Adding your answers.': '正在加上你的回答。',
    'Say “Beluga” when you need me.': '需要我时，说“白鲸”或“Beluga”。', 'Nothing you say before that is kept or sent.': '在那之前说的话不会保存，也不会发送。',
    'Working in the background': '在后台处理', 'Your mouse and keyboard stay yours.': '鼠标和键盘还是你的。', 'Are you done?': '开完了吗？', 'Yes, finish': '好了，结束', 'Keep listening': '继续听', 'Put this summary in Notes?': '要把总结放进备忘录吗？', 'Add to Notes': '放进备忘录', 'Copy': '复制', 'Not now': '先不用', 'It’s in Notes.': '已经放进备忘录了。',
    'Yes?': '我在。', 'I’m listening.': '请说。', 'Say “Beluga” if you need anything else.': '还需要什么，就说“白鲸”。',
    'I’m taking notes.': '我在记笔记。', 'Let everyone know you’re taking notes.': '请告诉大家你在做记录。',
    'I can hear the call and the room. Let everyone know you’re taking notes.': '我能听到通话和房间里的声音。请告诉大家你在做记录。',
    'Notes are paused.': '笔记暂停了。', 'Finish notes': '结束记录', 'Finishing your notes…': '正在整理笔记…',
    'Writing the last lines and a summary.': '正在写最后几条和总结。', 'Add the full transcript': '加上完整文字记录',
    'Write them': '写进去', 'The transcript is in the note.': '完整文字记录已经写进笔记。',
    'What can I do for you?': '我能帮你做什么？', 'Click the mic to start talking.': '点一下麦克风就可以开始说。',
    'I’m listening…': '我在听…', 'Go ahead. I’ll start when you finish.': '请说，你说完我就开始。',
    'Working on it': '正在处理', 'You can interrupt me anytime.': '随时可以打断我。', 'You can pause or stop anytime.': '随时可以暂停或停止。',
    'I couldn’t finish that.': '这个没做成。', 'Okay, I’ve paused.': '好的，先暂停了。', 'Tell me what to change, or say “resume”.': '告诉我要改什么，或者说“继续”。', 'Type what to change, or “resume”.': '输入要改的内容，或者输入“继续”。', 'Tell me what to change, or resume.': '告诉我要改什么，或者继续。',
    'Session stopped': '已停止', 'The microphone is off.': '麦克风已关闭。', 'History': '历史记录', 'Your past conversations, newest first.': '你之前的对话，最新的在前。',
    'Continue this task': '继续这个任务', 'Here’s what we did. Tell me what to do next.': '这是之前做过的。告诉我接下来做什么。', 'Pick up where you left off': '从上次停下的地方继续',
    'Show earlier ones': '更早的对话', 'Loading…': '正在打开…', 'Didn’t work': '没成功', 'On screen': '屏幕上的文字', 'Nothing yet. Your requests will show up here.': '还没有记录，你的请求会出现在这里。',
    'I can’t find that conversation any more.': '找不到这段对话了。', 'Saved, with a few pictures to look back at.': '已保存，还留了几张图片供以后参考。',
    'Show me': '给我看看', 'Got it. What should I do with it?': '看到了。要我怎么处理？', 'Just tell me.': '直接告诉我就行。',
    'Type what you want me to do.': '输入你想让我做的事。', 'I’m ready. Start talking.': '准备好了，开始说吧。',
    'Got it all down.': '都记下来啦。', 'Go ahead and hum.': '开始哼吧。', 'I’ll stop when you pause, or click Finish take.': '你停下来我就结束，也可以点“完成录音”。',
    'Listening back to your melody…': '正在听你的旋律…', 'Finding the notes and a tempo.': '正在找音符和速度。',
    'Your original take is kept as you hummed it.': '你哼的原始录音会保留。', 'You’re all set': '都设置好了',
    'Click the mic and tell me what to do.': '点麦克风，告诉我要做什么。', 'Ask a follow-up or click Done.': '可以继续问，或者点“完成”。',
    'Anything else? I’m still listening.': '还有别的吗？我还在听。', 'Just answer — I’m still listening.': '直接回答就好，我还在听。',
    'Click the mic to answer.': '点麦克风回答。', 'The microphone is blocked': '麦克风被禁用了', 'Before we start': '开始之前',
    'One more step': '还差一步', 'A few more steps': '还差几步', 'Got it, one moment…': '收到，稍等…',
    'Thinking…': '思考中…',
    'Okay, we’re done playing. I turned the camera off.': '好，不玩了，相机关上了。',
    'Show Beluga something': '给 Beluga 看点东西', 'Starting': '开始', 'Stopped before finishing.': '没做完就停了。', 'Beluga closed before this was finished.': '没做完 Beluga 就关了。', 'Not started': '没有开始',
    'Looking at the screen': '看屏幕', 'Clicking': '点击', 'Double-clicking': '双击', 'Rock, paper, scissors…': '石头剪刀布…', 'Turning the camera on': '打开相机', 'Turning the camera off': '关掉相机', 'Keeping score': '记分',
    'Pointing at it': '指过去', 'Dragging': '拖动', 'Looking closer': '放大看看', 'Reading the window': '读取窗口', 'Checking the result': '检查结果', 'Getting ready to listen to your melody': '准备听你的旋律',
    'Getting ready for you to talk': '准备听你说', 'Looking at what you showed me': '看你给我看的东西', 'Saving that': '记下来', 'Forgetting that': '忘掉它', 'Checking my memory': '翻一翻记忆', 'Undoing that': '撤销',
    'Looking at what you taught me': '看看你教过我的', 'Listening to the notes': '听每个音', 'Listening to what’s playing': '听正在放的声音', 'Recording the screen': '录屏', 'Taking a screenshot': '截屏',
    'Waiting for the page': '等页面打开', 'Leaving your mouse alone': '不动你的鼠标', 'Opening a note': '打开备忘录', 'Finding the book': '找书', 'Showing you where': '指给你看',
    'I can hardly hear you. Come closer, or raise the input volume in Sound settings.': '我几乎听不见。靠近一点，或者在声音设置里调高输入音量。', 'I didn’t catch that. Say it again?': '没听清，再说一次？', 'Another app may be using it. Click the mic to try again.': '可能有别的应用在用它。点一下麦克风再试。',
    'Set up': '去连接', 'Reconnect': '重新连接', 'Let me finish this first, then switch.': '先让我做完这个，再切换。', 'Test it again': '再测一次', 'Signed in': '已登录', 'It answers': '能正常回答',
    'It comes with the ChatGPT app. Install it, open it once, then come back here.': '它在 ChatGPT 应用里。装好后打开一次，再回到这里。', 'It comes with the Claude app. Install it, open it once, then come back here.': '它在 Claude 应用里。装好后打开一次，再回到这里。',
    'Download': '下载', 'Check again': '再检查一次', 'Sign in': '登录', 'Finish signing in, in your browser': '在浏览器里完成登录', 'Waiting for you to sign in': '等你登录', 'Finish in your browser. I’ll notice when you’re done.': '在浏览器里完成，好了我会知道。', 'Open it again': '再打开一次',
    'The sign-in didn’t finish. Try it again?': '登录没有完成，再试一次？', 'This takes about ten seconds.': '大约需要十秒。',  'I run on it now. Switch any time under “Runs on” in the Beluga menu.': '现在用它运行。随时可以在 Beluga 菜单的“运行于”里切换。',
    'Learned for next time': '记住了，下次就这样做', 'Undo': '撤销', 'Write a note': '写备忘录', 'What should the note say?': '要写什么？',
    'Tell me what to change': '告诉我要改什么', 'Ask for something else': '还可以让我做别的',
    'What tempo do you want?': '想要什么速度？', 'Say slow, medium, fast, or a number like 70.': '说“慢”“中速”“快”，或者一个数字，比如 70。', 'You pick': '你定', 'Slow · 50': '慢 · 50', 'Medium · 80': '中速 · 80', 'Fast · 110': '快 · 110', '4/4 instead': '改成 4/4', '2/4 instead': '改成 2/4', 'Change the tempo': '换速度',
    'Say “ready” when you want to hum': '准备好了就说“开始”', 'Start': '开始',
    'Hear the tempo': '听听速度', 'I’m not recording yet. Say “ready” or click Start, then hum after the clicks.': '还没开始录。说“开始”或点“开始”，听完拍子再哼。',
    'I need a tempo first. Say slow, medium, fast, or a number like 70.': '先选个速度。说“慢”“中速”“快”，或者一个数字，比如 70。', 'Listen to the clicks. Don’t hum yet.': '先听拍子，还不用哼。', 'I’m recording. When you stop humming, I stop too.': '正在录。你停下来，我就停。', 'I’m done': '哼完了',
    'Got it! Writing down the notes…': '收到！正在写成音符…', 'This takes a few seconds. You don’t need to do anything.': '要几秒钟，你什么都不用做。', 'I couldn’t find a melody. Let’s try again.': '没听出旋律，再来一次吧。', 'Pick a tempo': '选速度', 'Hum along, and stop when you’re done': '跟着拍子哼，哼完就停', 'Check the notes and open them in Logic': '听听对不对，再到 Logic 里打开',
    'Yes, I can hear you!': '听得到！', 'Hi! I’m here.': '嗨，我在呢！', 'I got your message!': '收到你的消息了！', 'Your mic is off. Click it and say something, and I’ll hear you too.': '麦克风关着。点一下再说话，我就能听到你了。', 'Say “ready” when you want to hum.': '准备好了就说“开始”。',
    'Say “open it in Logic”, “play it again”, or ask for something else.': '可以说“在 Logic 里打开”、“再听一遍”，或者说别的事。', 'Type “ready” to start': '输入“开始”就开始录', 'One moment…': '稍等…',
    'Get ready…': '准备…', 'Hum now!': '开始哼！', 'Hum again': '再哼一次', 'Play it again': '再听一遍', 'Open in Logic': '在 Logic 里打开',
    'Turning the recording into notes': '把录音变成音符', 'Your recording stays as it is.': '你的录音不会改动。',
    'One moment, the mic is starting…': '稍等，麦克风正在打开…', 'Wait until the button turns pink.': '等按钮变成粉色再说。', 'Starting the mic…': '正在打开麦克风…', 'Allow Microphone for Beluga, then click the mic again.': '请允许 Beluga 使用麦克风，然后再点一下。',
    'Something went wrong.': '出了点问题。', 'The Beluga server isn’t running.': 'Beluga 的服务没在运行。', 'I couldn’t read that take.': '这一段没读出来。', 'I heard fewer than three notes. Try humming a little longer.': '听到的音不到三个，再哼长一点吧。',
    "Claude Code isn’t signed in. In the Beluga menu, choose Runs on, then Claude Code.": '还没登录 Claude Code。在 Beluga 菜单里选“运行于”，再选 Claude Code。', "Codex isn’t signed in. In the Beluga menu, choose Runs on, then Codex.": '还没登录 Codex。在 Beluga 菜单里选“运行于”，再选 Codex。',
    'Another app may be using it. Close that app, then try again.': '可能有别的软件在用它。关掉那个软件再试一次。',
    'Your notes are saved': '音符已保存',
    'Nothing changed': '没有变化',
    'There is no earlier version to go back to.': '没有更早的版本可以回去。',
    'My memory was damaged': '我的记忆文件损坏了',
    'One thing is missing': '还差一样东西',
    'The speech model isn’t on this Mac yet. Quit Beluga and open it again, and it gets what’s missing.': '这台 Mac 上还没有语音模型。退出 Beluga 再打开，它会下载缺少的东西。',
    'One moment': '请稍等',
    'I’m getting ready to listen.': '我马上就能听了。',
    'Which one should I run on?': '我用哪一个运行？', 'I use your own plan. Claude Code comes with the Claude app, Codex with the ChatGPT app.': '我用你自己的套餐。Claude Code 在 Claude 软件里，Codex 在 ChatGPT 软件里。',
    'Looking for Claude and Codex.': '正在找 Claude 和 Codex。', 'Later': '以后再说', 'I can’t reach my own server': '连不上我自己的服务', 'Quit Beluga and open it again.': '退出 Beluga 再打开。',
    'How should I listen?': '我怎么听你说话？', 'After a click': '点一下再听', 'Always': '一直等着',
    'After a click, I hear you until you click again. Always means I wait for “Beluga”; until you say it, nothing is kept or sent. You can change this at any time.': '点一下后我会一直听，直到你再点一下。“一直等着”是等你叫“白鲸”；在那之前，什么都不保存，也不发送。随时可以改。',
    'You’re all set!': '都准备好了！', 'Let’s go': '开始吧',
    'Try me: click the mic and say “Open Notes and write hello”. Minimize me, and I swim on your desktop.': '试试看：点一下麦克风，说“打开备忘录，写你好”。把我最小化，我就在桌面上游。',
    'Try me: say “Beluga, open Notes and write hello”. Minimize me, and I swim on your desktop.': '试试看：说“白鲸，打开备忘录，写你好”。把我最小化，我就在桌面上游。',
    'Stop task': '停止任务', 'Go on.': '请继续。', 'I’m not watching yet. Say “start” when you’re ready.': '我还没开始看。准备好了就说“开始”。', 'Listening. Click to stop.': '在听。点一下就停。', 'Click to talk': '点一下说话', 'Recording. Click when you’re done.': '正在录。哼完点一下。', 'Listen first. Click to cancel.': '先听拍子。点一下取消。', 'Waiting for “Beluga”. Click to turn the mic off.': '等你叫“白鲸”。点一下关麦克风。',
    'Turn the mic on for the book': '打开故事的麦克风',
    'Mic on': '麦克风开着', 'Working…': '正在做…', 'Finished': '做好了', 'Paused': '已暂停', 'Listening': '在听', 'Review': '看一下', 
    'Turn the mic off': '关掉麦克风', 'Start voice session': '打开麦克风', 'Start talking': '开始说话', 'Stop this task': '停止这个任务', 'Interrupt task': '暂停这个任务', 'Minimize · Option + Space': '最小化', 'Minimize': '最小化',
    'Open Beluga': '打开 Beluga', 'Type a request': '输入请求', 'Send': '发送', 'Send request': '发送请求', 'Beluga menu': 'Beluga 菜单', 'How Beluga listens': 'Beluga 怎么听', 'Show past requests': '看以前的请求',
    'Show Beluga something with the camera': '用相机给 Beluga 看', 'The mic is off until you click it, and stays on until you click it again': '点一下麦克风才会开，再点一下才会关',
    'The mic stays on, and I start when you say “Beluga”. While I work, words that sound like they’re about the task are checked with your model; all other talk is dropped on this Mac': '麦克风一直开着，你叫“白鲸”我就开始。我做事的时候，像是在说这个任务的话会交给模型判断，其他的话在这台 Mac 上就丢掉',
    'A task you taught me': '你教我的任务', 'Rock, paper, scissors': '石头剪刀布', 'Say “Beluga” when you need me.': '需要我的时候，叫一声“白鲸”。',
    // buttons
    "I’ll make a copy to share and remove your personal details from it: names, addresses, emails, phone and account numbers, amounts, links and anything you typed. Where an example helps, I’ll make one up. Your own workflow stays as it is, and nothing is sent anywhere: you read the copy first, then save it.": '我会另做一份用来分享的副本，并去掉里面的个人信息：姓名、地址、邮箱、电话、账号、金额、链接，以及你输入过的内容。需要例子的地方，我会编一个。你自己的工作流不会变，也不会发送到任何地方：你先看过副本，再决定保存。',
    'See all': '查看全部', 'From your corrections and from problems I solved. Undo anything that’s wrong.': '来自你的纠正，和我解决过的问题。不对的可以撤销。', 'Nothing yet. Correct me while I work, and I’ll remember it for next time.': '还没有。我做事时你可以随时纠正我，我会记住。',
    'Workflows': '工作流', 'Start one again, or change how I do it.': '再做一次，或者改一下做法。', 'Start': '开始', 'Edit': '修改', 'Save': '保存',
    'You taught this': '你教的', 'You saved this': '你保存的', 'Comes with Beluga': 'Beluga 自带', 'Comes with Beluga, edited by you': 'Beluga 自带，你改过',
    'Make a Spotify playlist': '做一个 Spotify 歌单', 'Order groceries': '买菜', 'Clean up Gmail promotions': '清理 Gmail 推广邮件', 'Hum into Logic Pro': '哼一段到 Logic Pro',
    'What should be in the playlist?': '歌单里要放什么？', 'What should I order?': '要买什么？', 'Say it, or just start typing.': '说出来，或者直接打字。',
    'Change the steps here, or tell me what to change.': '可以直接改步骤，也可以告诉我要改什么。', 'Go back one version': '回到上一版', 'Use the original': '用回原来的',
    'Saved. I’ll do it this way from now on.': '保存好了，以后就这样做。', 'Nothing to save: the steps are the same.': '步骤没有变，不用保存。', 'Okay, changing that.': '好的，正在改。',
    'Back to the earlier steps. The newer ones are kept.': '已经回到之前的步骤，新的那版也留着。', 'Changed and saved. Is it right now?': '改好并保存了，这样对吗？',
    'Save as workflow': '存成工作流', 'Saving it as a workflow…': '正在存成工作流…', 'Writing down the steps, without this time’s details.': '正在写下步骤，不含这次的具体内容。', 'Saved': '已保存',
    'Done': '完成', 'Start over': '重新开始', 'Try again': '再试一次', 'Back': '返回', 'Dismiss': '关闭', 'Resume': '继续',
    'Cancel task': '取消任务', 'Use this': '就用这张', 'Cancel': '取消', 'Finish take': '完成录音', 'Restart Beluga': '重启 Beluga',
    // what was still English
    'Pause': '暂停',
    'Continue': '继续',
    'Another note is showing. I’m keeping the new lines until you open mine.': '现在打开的是别的备忘录。新的内容我先留着，等你打开我的那篇。',
    'I can hear the call and the room.': '我能听到通话和房间里的声音。',
    'I can’t hear the call right now, only the room.': '我现在听不到通话，只听得到房间里的声音。',
    'I’ll offer you a summary at the end.': '结束时我会给你一份总结。',
    'Your call ended. I can finish the notes and write a summary.': '通话结束了。我可以整理笔记并写一份总结。',
    'It’s been quiet for a while. I can finish the notes and write a summary.': '安静了一会儿。我可以整理笔记并写一份总结。',
    'Open the note, then try again.': '打开那篇备忘录，再试一次。',
    'I couldn’t write the note.': '没能写进备忘录。',
    'Try again.': '再试一次。',
    'The summary and all your notes.': '总结和所有笔记都在里面。',
    'I didn’t hear anything to note.': '没听到需要记的内容。',
    'Copied.': '已复制。',
    'Your notes from earlier': '刚才的笔记',
    'I can’t hear the microphone.': '听不到麦克风的声音。',
    'Check that Microphone is allowed for Beluga.': '请检查是否允许 Beluga 使用麦克风。',
    'Beluga can’t hear you yet': 'Beluga 还听不到你',
    'Allow Microphone, then click the mic again.': '请允许使用麦克风，然后再点一下。',
    'I couldn’t hear that. Try again, or just start typing.': '没听到。再说一次，或者直接打字。',
    'Voice isn’t available here': '这里不能用语音',
    'Just start typing, or open Beluga in Chrome or Safari.': '直接打字，或者用 Chrome 或 Safari 打开 Beluga。',
    'I’ll type what you say. Say “I’m done” or “好了” when you finish.': '你说什么我就打什么。说完了就说“好了”。',
    'I couldn’t type there.': '那里没法打字。',
    'Click into the note, then keep talking.': '点一下备忘录里面，再接着说。',
    'Nothing was typed.': '什么都没写。',
    'I can’t listen right now': '我现在听不了',
    'Speech recognition didn’t start. Quit Beluga and open it again.': '语音识别没有启动。退出 Beluga 再打开。',
    'All permissions are on': '权限都开好了',
    'Beluga can hear you, see the screen and use your apps.': 'Beluga 能听到你、看到屏幕，也能用你的应用。',
    'Edit apps Beluga can’t use': '修改 Beluga 不能用的应用',
    'Allow all': '全部允许',
    'Turn Beluga on in System Settings, then click Restart Beluga.': '请在系统设置里打开 Beluga，再点“重启 Beluga”。',
    'Beluga needs Microphone to hear you after you click the mic.': 'Beluga 需要“麦克风”，这样你点麦克风后它能听到你。',
    'Beluga needs Camera to see what you hold up, like your phone.': 'Beluga 需要“相机”，这样能看到你拿给它看的东西，比如手机。',
    'Beluga needs Speech Recognition to turn what you say into a request.': 'Beluga 需要“语音识别”，这样能把你说的话变成请求。',
    'Beluga needs Accessibility to click, type and use ⌘B.': 'Beluga 需要“辅助功能”，这样能点击、打字和使用 ⌘B。',
    'Beluga needs Screen Recording to see where to click.': 'Beluga 需要“屏幕录制”，这样能看到该点哪里。',
    'I’m still finishing the last request.': '上一个请求还没做完。',
    'I can’t use the camera': '没法使用相机',
    'Allow Camera for Beluga in System Settings › Privacy & Security.': '请在“系统设置 › 隐私与安全性”里允许 Beluga 使用相机。',
    'Hold it steady, then say “OK” or click Use this.': '拿稳，然后说“好了”或点“就用这张”。',
    'Hold it steady, then click Use this.': '拿稳，然后点“就用这张”。',
    'Hold your phone up to the camera': '把手机举到镜头前',
    'I couldn’t save that photo': '没能保存这张照片',
    'Try showing it again.': '再拿给我看一次。',
    'I couldn’t make the MIDI file.': '没能做出 MIDI 文件。',
    'Say “go back to the old way to …” to undo a lesson.': '想撤销，就说“用回以前的做法”。',
    'Check that Accessibility is allowed for Beluga.': '请检查是否允许 Beluga 使用辅助功能。',
    'Nothing was saved. Try again and do the task while I watch.': '什么都没保存。再来一次，我看着你做。',
    'I couldn’t work that in.': '没能改进去。',
    'Try saying it another way.': '换个说法试试。',
    'I couldn’t save that.': '没能保存。',
    'I couldn’t save that one.': '这个没能保存。',
    'I couldn’t go back.': '没能回到上一版。',
    'The copy to share': '要分享的副本',

    'That didn’t work.': '没有成功。',
    'The Beluga server isn’t running': 'Beluga 的服务没在运行',
    'Start it with: python3 scripts/beluga_server.py': '用这个命令启动：python3 scripts/beluga_server.py',
    'Speech recognition is still starting.': '语音识别还在启动。',
    'Speech recognition stopped. Try again in a moment.': '语音识别停了，稍后再试。',
    'It answered, but it couldn’t look at your screen.': '它回答了，但看不到你的屏幕。',
    'It didn’t answer.': '它没有回答。',
    'This Codex is too old for Beluga. Update Codex, then try again.': '这个 Codex 版本太旧。更新后再试。',
    'Notes didn’t open.': '备忘录没有打开。',
    'I couldn’t make a new note.': '没能新建备忘录。',
    'The new note didn’t appear.': '新备忘录没有出现。',
    'I couldn’t write in the new note.': '没能写进新备忘录。',
    'I couldn’t work that in. Try saying it another way.': '没能改进去，换个说法试试。',
    'There is no earlier version.': '没有更早的版本。',
    'That task had no steps to keep.': '这个任务没有可以保存的步骤。',
    'I couldn’t write that one down. Try again.': '没能记下来，再试一次。',
    'The melody reader isn’t installed, so I can’t read melodies yet.': '还没装旋律识别，暂时读不了旋律。',
    'I can’t read that file as sound.': '这个文件读不出声音。',
  };
  const NAMES = {Microphone: '麦克风', Camera: '相机', 'Speech Recognition': '语音识别', Accessibility: '辅助功能', 'Screen Recording': '屏幕录制'};
  const ZH_PATTERNS = [
    [/^Opening it in Logic at (\d+) BPM…$/, '正在用 Logic 打开，$1 BPM…'], [/^Allow (Microphone|Camera|Speech Recognition|Accessibility|Screen Recording)$/, (_, n) => '允许' + NAMES[n]],
    [/^(Microphone|Camera|Speech Recognition|Accessibility|Screen Recording) allowed$/, (_, n) => NAMES[n] + '已允许'], [/^(Microphone|Camera|Speech Recognition|Accessibility|Screen Recording)$/, n => NAMES[n]],
    [/^Open “(.+)” in Notes$/, '请在备忘录里打开“$1”'], [/^Open “(.+)” in Notes, then click Write them\.$/, '请在备忘录里打开“$1”，再点“写进去”。'], [/^Your notes are in “(.+)”\.$/, '笔记在“$1”里。'],
    [/^(\d+) notes?\.$/, '$1 条笔记。'], [/^(\d+) notes? and a summary\.$/, '$1 条笔记和一份总结。'], [/^(\d+) notes? from “(.+)”\.$/, '来自“$2”的 $1 条笔记。'],
    [/^Use (.+) instead$/, '改用 $1'], [/^Step (\d+) of (\d+)$/, '第 $1 步，共 $2 步'], [/^Thinking: ([\s\S]+)$/, '在想：$1'], [/^That’s (\d+) tasks in one conversation\. Start over keeps me quick\.$/, '这段对话已经做了 $1 件事。重新开始会快一些。'], [/^Step (\d+): (.*)$/, '第 $1 步：$2'],
    [/^I couldn’t open Logic Pro\. The MIDI file is “(.+)”, in Beluga’s folder in Music\.$/, '没能打开 Logic Pro。MIDI 文件是“$1”，在“音乐”里的 Beluga 文件夹。'], [/^I started a new one\. The old file is kept in Beluga’s folder as (.+)\.$/, '我新建了一个。旧文件还在 Beluga 的文件夹里，名字是 $1。'],
    [/^I can’t find (.+) on this Mac\.$/, '在这台 Mac 上找不到 $1。'], [/^(.+) stopped without an answer\.$/, '$1 没有回答就停了。'], [/^(.+) didn’t answer\.$/, '$1 没有回答。'], [/^Stopped after (\d+) seconds\.$/, '$1 秒后停止了。'],
    [/^Typing “(.*)”$/, '输入“$1”'], [/^Pressing (.+)$/, '按 $1'], [/^Scrolling (.*)$/, '滚动页面'], [/^Opening (.+)$/, '打开 $1'], [/^Steps of (.+)$/, '$1 的步骤'], [/^Today (.+)$/, '今天 $1'], [/^Yesterday (.+)$/, '昨天 $1'],
    [/^(\d+) steps? · stopped$/, '$1 步 · 停了'], [/^Paused after (\d+) steps?$/, '做了 $1 步后暂停'],
    [/^Learned, and added to “(.+)”$/, '学会了，加进“$1”'], [/^That take was only ([\d.]+) seconds long\. Hum a few bars\.$/, '这段只有 $1 秒，多哼几小节吧。'], [/^That take was (\d+) minutes long, and I can read up to ten\.$/, '这段有 $1 分钟，我最多能读十分钟。'],
    [/^I recorded (\d+) seconds, but it was almost silent\..*$/, '录了 $1 秒，但几乎没有声音。离 Mac 近一点，或者在声音设置里调高输入音量。'], [/^I recorded (\d+) seconds but found no melody in it\..*$/, '录了 $1 秒，但没听出旋律。试试用“哒”哼，声音大一点。'],
    [/^I heard (\d+) notes$/, '我听到了 $1 个音'], [/^In (.+), at (\d+) BPM\. I’m playing them now\. Does it sound right\?$/, '$1，$2 BPM。正在放给你听，对吗？'], [/^In (.+), at (\d+) BPM\. Does it sound right\?$/, '$1，$2 BPM。对吗？'], [/^In (.+), at (\d+) BPM\. From (.+), saved in Music, in the folder Beluga\.$/, '$1，$2 BPM。来自 $3，已存到“音乐”里的 Beluga 文件夹。'],
    [/^(\d+) BPM in (\d\/4), starting on (.+)\. I’m not recording yet\.$/, '$1 BPM，$2 拍，从 $3 开始。还没开始录。'], [/^(\d+) BPM in (\d\/4)\. I’m not recording yet\.$/, '$1 BPM，$2 拍。还没开始录。'], [/^Hear the (.{1,2})$/, '听听 $1'],
    [/^This is (\d+) BPM\. Say “ready” when you want to hum\.$/, '这是 $1 BPM。准备好了就说“开始”。'], [/^Here’s your (.{1,2})\. (\d) clicks come next\.$/, '这是起音 $1，接着是 $2 下拍子。'], [/^Say “ready”, then listen to a note and (\d) clicks$/, '说“开始”，先听起音和 $1 下拍子'],
     [/^Now on (.+)$/, '现在用 $1'], [/^Your requests and screenshots go to (.+), with your own plan\.$/, '你的请求和屏幕截图会发给 $1，用你自己的套餐。'],
    [/^(.+) is connected$/, '$1 已连接'], [/^(.+): connected$/, '$1：已连接'], [/^(.+): disconnected$/, '$1：已断开'], [/^(.+): not set up$/, '$1：还没设置'], [/^Connected to (.+)$/, '已连接 $1'], [/^Reconnect (.+)$/, '重新连接 $1'], [/^Connect (.+)$/, '连接 $1'],
    [/^Beluga runs on your own (.+)\. Your requests and screenshots go to (.+)\.$/, 'Beluga 用你自己的 $1 运行，你的请求和屏幕截图会发给 $2。'], [/^Looking for (.+)$/, '正在找 $1'], [/^(.+) is on this Mac$/, '这台 Mac 上有 $1'], [/^(.+) isn’t on this Mac yet$/, '这台 Mac 上还没有 $1'],
    [/^First, get (.+)$/, '先装好 $1'], [/^Sign in to (.+)$/, '登录 $1'], [/^Sign in with (.+)$/, '用 $1 登录'], [/^Your browser opens (.+)’s own page\. Beluga never sees your password\.$/, '浏览器会打开 $1 自己的页面，Beluga 看不到你的密码。'],
    [/^Checking (.+)…$/, '正在检查 $1…'], [/^(.+) didn’t answer$/, '$1 没有回答'],
    [/^Question (\d+) of (\d+)\. Say it, or just start typing\.$/, '第 $1 个问题，共 $2 个。说出来，或者直接打字。'], [/^I’m watching: (.+)$/, '我在看：$1'], [/^Learned “(.+)”\.$/, '学会了“$1”。'],
    [/^I’d start at (\d+) BPM for a midtempo pop feel\.$/, '建议从 $1 BPM 开始，适合中速流行。'],
    [/^You hummed at about (\d+) BPM\.$/, '你哼的速度大约是 $1 BPM。'],
    [/^Use (\d+)$/, '用 $1'], [/^(\d+) steps? · (\d+) s$/, '$1 步 · $2 秒'], [/^Stopped after (\d+) steps?$/, '做了 $1 步后停止'],
    [/^Allow (.+)$/, '允许$1'], [/^(.+) allowed$/, '$1 已允许'],
  ];
  const tr = t => {
    if (lang !== 'zh' || typeof t !== 'string') return t;
    t = t.replace(/'/g, '’');                           // the server's own messages have straight ones
    if (ZH[t]) return ZH[t];
    for (const [re, out] of ZH_PATTERNS) if (re.test(t)) return t.replace(re, out);
    return t;
  };
  const baseText = text;
  text = (h, sub) => baseText(tr(h), tr(sub));
  const baseOptions = options;
  options = items => baseOptions(items.map(([label, fn, ic]) => [tr(label), fn, ic]));

  // ---- teaching mode: a short lesson, like showing a new colleague --------------
  // name → goal → show it once and explain → answer what was unclear → read what it learned → let it try → correct it
  let lesson = null, teachTimer = null;
  const DONE_TEACHING = /^[^\p{L}\p{N}]*((i'?m |we'?re )?(done|finished)( teaching)?|that'?s (it|all)|教完了|好了|完成了|就这样)[^\p{L}\p{N}]*$/iu;
  window.belugaTeach = (name = '') => {
    if (state === 'work' || noting || dictation) return;
    dropScreen();
    lesson = {stage: 'name', name: '', goal: '', ownMic: !live};
    stopTimer();
    state = 'idle';
    mini = false;
    hideDetails();
    $('task').classList.add('hide');
    if (name) return lessonWords(name);
    ask('What should I learn?', 'Name it, like “修音 in Logic Pro” or “send my weekly report”.', [['What I’ve learned', learnedList], ['Cancel', teachCancel]]);
    if (!live) micStart();
    $('entry').focus();
  };
  function ask(title, sub, buttons) { clearCaption(); text(title, sub); options(buttons || []); update(); }
  async function learnedList() {
    const r = await api('/api/teach/list');
    sumBox.textContent = (r.text || '').replace(/^- /gm, '• ');
    sumBox.classList.remove('hide');
    ask('What you’ve taught me', 'Say “go back to the old way to …” to undo a lesson.', [['Teach something new', () => window.belugaTeach()], ['Done', teachCancel]]);
  }
  function lessonWords(words) {               // what you say or type, by where the lesson is
    const l = lesson;
    if (/^flow/.test(l.stage)) return flowWords(words);
    if (l.stage === 'name') {
      l.name = words.replace(/[.。]$/, '');
      l.stage = 'goal';
      return ask('How will I know it’s done right?', 'One sentence is enough. Example: “In tune, but it still sounds like me.”', [['Skip', () => lessonReady('')], ['Cancel', teachCancel]]);
    }
    if (l.stage === 'goal') return lessonReady(words);
    if (l.stage === 'ready') return /^[^\p{L}\p{N}]*(start|go|ready|yes|ok(ay)?|开始|好|好的)[^\p{L}\p{N}]*$/iu.test(words) ? lessonRecord() : void ($('subtitle').textContent = tr('I’m not watching yet. Say “start” when you’re ready.'));
    if (l.stage === 'record') {
      if (DONE_TEACHING.test(words)) return lessonStop();
      l.lastSaid = performance.now();
      return api('/api/teach/say', {text: words}).catch(() => {});
    }
    if (l.stage === 'question') {
      l.answers.push({q: l.questions[l.at], a: /^[^\p{L}\p{N}]*(skip|跳过|不知道|i don'?t know)[^\p{L}\p{N}]*$/iu.test(words) ? '' : words});
      return lessonQuestion(l.at + 1);
    }
    if (l.stage === 'review') {
      if (/^[^\p{L}\p{N}]*(try( it)?|go ahead|试试|试一下)[^\p{L}\p{N}]*$/iu.test(words)) return lessonTry();
      if (/^[^\p{L}\p{N}]*(looks right|that'?s right|yes|good|correct|对|没错|可以)[^\p{L}\p{N}]*$/iu.test(words)) return lessonDone();
      return lessonFix(words);
    }
    if (l.stage === 'fix') return lessonFix(words);
  }
  function lessonReady(goal) {
    lesson.goal = goal;
    lesson.stage = 'ready';
    ask('Show me once, and talk me through it.', 'Get the app ready first. I’ll save your clicks, keys and screenshots on this Mac, and your reasons matter most.',
      [['Start', lessonRecord], ['Cancel', teachCancel]]);
  }
  async function lessonRecord() {
    const l = lesson;
    const r = await api('/api/teach/start', {name: l.name, goal: l.goal});
    if (lesson !== l) { if (r.status === 200) api('/api/teach/cancel').catch(() => {}); return; }       // cancelled meanwhile
    if (r.status !== 200) return ask('I can’t record right now.', r.error || 'Check that Accessibility is allowed for Beluga.', [['Done', teachCancel]]);
    l.stage = 'record';
    l.lastSaid = performance.now();
    if (!live) micStart();
    ask('I’m watching: ' + short(l.name, 40), 'Do it your normal way. Tell me why as you go.', [['Done teaching', lessonStop], ['Cancel', teachCancel]]);
    clearInterval(teachTimer);
    teachTimer = setInterval(async () => {
      const st = await fetch('/api/teach/status').then(x => x.json()).catch(() => null);
      if (!lesson || lesson.stage !== 'record' || !st || !st.recording) return;
      const quiet = st.steps >= 3 && performance.now() - l.lastSaid > 25000;
      $('subtitle').textContent = tr(!st.steps ? 'Do it your normal way. Tell me why as you go.' :
        quiet ? 'What made you choose that? Your reasons are what I can’t see.' : 'Step ' + st.steps + ': ' + short(st.last, 70));
    }, 1000);
  }
  async function lessonStop() {
    const l = lesson;
    clearInterval(teachTimer);
    l.stage = 'thinking';
    ask('Thinking it through…', 'Writing down what you did and why.', []);
    const r = await api('/api/teach/stop');
    if (lesson !== l) return;
    if (r.status !== 200 || !r.steps) return ask('I didn’t see any steps.', r.error || 'Nothing was saved. Try again and do the task while I watch.', [['Teach again', () => window.belugaTeach(l.name)], ['Done', teachCancel]]);
    Object.assign(l, {id: (r.procedure || '').split('/').pop().replace(/\.md$/, ''), text: r.text, version: r.version, questions: r.questions || [], answers: []});
    lessonQuestion(0);
  }
  async function lessonQuestion(i) {
    const l = lesson;
    if (i < l.questions.length) {
      l.stage = 'question';
      l.at = i;
      return ask(l.questions[i], 'Question ' + (i + 1) + ' of ' + l.questions.length + '. Say it, or just start typing.', [['Skip', () => lessonWords('skip')]]);
    }
    if (l.answers.some(x => x.a)) {
      l.stage = 'thinking';
      ask('Got it.', 'Adding your answers.', []);
      const r = await api('/api/teach/answer', {name: l.name, answers: l.answers});
      if (lesson !== l) return;
      if (r.status === 200) l.text = r.text;
    }
    lessonReview(l.version > 1 ? 'I learned a new way' : 'Here’s what I learned');
  }
  function lessonReview(title) {
    const l = lesson;
    l.stage = 'review';
    sumBox.textContent = l.text.replace(/^#+\s*(Procedure:)?\s*/gm, '').replace(/\*\*/g, '').replace(/^- /gm, '• ');
    sumBox.classList.remove('hide');
    ask(title, 'Is this how you do it?', [['Let me try it', lessonTry], ['Change something', () => { l.stage = 'fix'; ask('What should I change?', 'Tell me what’s wrong or missing.', [['Back', () => lessonReview(title)]]); }],
      ['Looks right', lessonDone], ['See the recording', () => api('/api/teach/review')]].concat(l.version > 1 ? [['Go back to the old way', lessonUndo]] : []));
  }
  async function lessonFix(words) {
    const l = lesson;
    l.stage = 'thinking';
    ask('Okay, changing that.', '“' + short(words, 90) + '”', []);
    const r = await api('/api/teach/fix', {name: l.name, text: words});
    if (lesson !== l) return;
    if (r.status !== 200) { l.stage = 'fix'; return ask('I couldn’t work that in.', r.error || 'Try saying it another way.', [['Back', () => lessonReview('Here’s what I learned')]]); }
    Object.assign(l, {text: r.text, version: r.version});
    lessonReview('Is it right now?');
  }
  function lessonTry() {
    const l = lesson;
    hideDetails();
    l.stage = 'trying';
    l.tried = false;
    send('Do the task I just taught you: ' + l.name + '. Follow the taught procedure. If it needs material I haven’t named, ask me which.');
  }
  function lessonTried(ev) {                  // Beluga has tried: your verdict is the last part of the lesson
    if (/[?？]\s*$/.test(ev.text)) return;       // it asks for something first: your answer goes on with the try
    lesson.tried = true;
    options([['That’s right', lessonDone], ['Not quite', () => { lesson.stage = 'fix'; ask('What should I do differently?', 'Tell me, and I’ll learn it as a new version.', [['Back', () => lessonReview('Here’s what I learned')]]); }],
      ['Try again', lessonTry]]);
  }
  function lessonVerdict(words) {             // said instead of clicked; anything else is a new request, and the lesson is over
    if (/^[^\p{L}\p{N}]*(that['’]?s right|yes|good|correct|perfect|looks good|对了?|没错|可以|很好)[^\p{L}\p{N}]*$/iu.test(words)) return lessonDone();
    if (/^[^\p{L}\p{N}]*(not quite|no|wrong|不对|不太对)[^\p{L}\p{N}]*$/iu.test(words)) return [...$('options').children].find(b => b.textContent === tr('Not quite')).click();
    lesson = null;
    heard(words);
  }
  function lessonDone() {
    const name = lesson.name, id = lesson.id;
    endLesson();
    const shareIt = async () => {
      const w = (await flowsLoad()).find(x => id ? x.id === id : x.name === name);
      if (!w) return window.belugaWorkflows();
      flowEdit(w);
      flowShare();
    };
    ask('Learned “' + short(name, 40) + '”.', 'Next time, just ask me to do it.', [['Share', shareIt], ['Done', () => (live ? listen() : idle())]]);
  }
  async function lessonUndo() {
    const r = await api('/api/teach/roll-back', {name: lesson.name}).catch(() => ({}));
    endLesson();
    const went = /^Now using/.test(r.text || '');
    ask(went ? 'Back to the old way.' : 'Nothing changed', went ? 'The new one is kept, in case you want it.' : 'There is no earlier version to go back to.', [['Done', () => (live ? listen() : idle())]]);
  }
  function endLesson() {
    clearInterval(teachTimer);
    hideDetails();
    const own = lesson && lesson.ownMic;
    lesson = null;
    if (own && !always) micStop();
  }
  async function teachCancel() {
    const recording = lesson && lesson.stage === 'record';
    endLesson();
    if (recording) await api('/api/teach/cancel');
    live ? listen() : idle();
  }
  window.belugaLesson = () => lesson && {stage: lesson.stage, name: lesson.name, questions: lesson.questions, version: lesson.version};

  const SHARE_NOTICE = "I’ll make a copy to share and remove your personal details from it: names, addresses, emails, phone and account numbers, amounts, links and anything you typed. Where an example helps, I’ll make one up. Your own workflow stays as it is, and nothing is sent anywhere: you read the copy first, then save it.";
  // ---- workflows: start one again, or change its steps ---------------------------------
  const flowStyle = document.createElement('style');
  flowStyle.textContent = `.flows{margin:0 16px 14px;max-height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:7px}
    .flow{display:flex;align-items:center;gap:8px;border:1px solid #e1e8f5;background:#ffffffc4;border-radius:14px;padding:9px 9px 9px 13px;text-align:left}
    .flow div{flex:1;min-width:0}.flow b{display:block;font-size:13px;font-weight:600;letter-spacing:-.2px;color:#25345b;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .flow span{font-size:11px;color:#6f7c98}
    .flow.learnt{align-items:flex-start}.flow.learnt b{white-space:normal;line-height:1.4;font-weight:550}.flow.learnt span{display:block;margin-top:3px;line-height:1.35}
    .idiom{align-self:flex-start;background:#eef3fd;color:#2f4a86;border-radius:13px 13px 13px 4px;padding:7px 13px;font-size:15px;letter-spacing:2px}
    .idiom.yours{align-self:flex-end;background:#4a6fe0;color:#fff;border-radius:13px 13px 4px 13px}
    .flow button{font-size:12px;padding:7px 11px;border-radius:10px;border:1px solid #dce6f5;background:#fff;color:#3f5a91;flex-shrink:0}
    .flow button.go{background:#4a6fe0;border-color:#4a6fe0;color:#fff}.flow button:hover{filter:brightness(.96)}
    .flows textarea{width:100%;box-sizing:border-box;height:236px;resize:none;border:1px solid #d5dff0;border-radius:14px;background:#fffffff2;padding:11px 13px;
      font:13px/1.5 -apple-system,sans-serif;color:#25345b;outline:none;user-select:text;-webkit-user-select:text}
    .flows textarea:focus{border-color:#7b98ee}.hist-save{font-size:11px;color:#3f5a91;margin-top:7px;padding:5px 9px;border-radius:9px;border:1px solid #dce6f5;background:#fff}`;
  document.head.append(flowStyle);
  document.querySelector('svg[width="0"]').insertAdjacentHTML('beforeend',
    '<symbol id="play" viewBox="0 0 24 24"><path d="M7 4.5v15l12-7.5z" fill="currentColor"/></symbol>' +
    '<symbol id="flows" viewBox="0 0 24 24"><path d="M9 6h11M9 12h11M9 18h11M4 6h.1M4 12h.1M4 18h.1" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></symbol>');
  flowBox.className = 'flows hide';
  $('options').before(flowBox);
  const flowKind = w => w.kind === 'shared' ? (w.edited ? 'Shared by someone else, edited by you' : 'Shared by someone else') : w.kind === 'taught' ? 'You taught this' : w.kind === 'saved' ? 'You saved this' : w.edited ? 'Comes with Beluga, edited by you' : 'Comes with Beluga';
  // A workflow's words in the panel's language only, never a mix of two.
  const inLang = (w, what) => ((w.labels || {})[lang === 'zh' ? 'zh' : 'en'] || {})[what];
  const flowName = w => inLang(w, 'name') || (w.kind !== 'ready' && lang !== 'zh' && /[\u3400-\u9fff]/.test(w.name) ? 'A task you taught me' : tr(w.name));
  const flowsHere = () => flowList.filter(w => !w.only || w.only === lang);      // 成语接龙 is for the Chinese screen
  const homeFlows = () => {                       // the last things you did, then your workflows; on the Chinese screen 成语接龙 is always there
    const all = flowsHere(), shown = [];
    recentAsks.forEach(r => {                     // under the workflow's name, or in your own words when they're in the screen's language
      const w = all.find(f => f.id === r.flow);
      if (w) shown.push(w);
      else if (!r.flow && langOf(r.ask) === lang && (lang === 'zh' || !/[\u3400-\u9fff]/.test(r.ask))) shown.push({ask: r.ask});
    });
    all.forEach(w => { if (!shown.includes(w)) shown.push(w); });
    const at = shown.findIndex(w => w.only);
    if (at > 2) shown.splice(2, 0, shown.splice(at, 1)[0]);
    return shown.slice(0, 3);
  };
  const again = words => { session = null; send(words); };      // the same request, as a new one
  const home = () => [...homeFlows().map(w => (w.id ? [short(flowName(w), 30), () => flowStart(w), 'play'] : [short(w.ask.charAt(0).toUpperCase() + w.ask.slice(1), 34), () => again(w.ask), 'play'])), ['Workflows', window.belugaWorkflows, 'flows'], TEACH];
  homeOptions = () => (laterOffer ? [['Your notes from earlier', () => offerSummary(laterOffer)]] : []).concat(home());
  const homeShown = () => [...$('options').children].some(b => b.textContent === tr('Workflows'));
  let recentAsks = [];                             // what you did lately, the latest first: {flow, ask}
  async function flowsFresh() {                    // after every task: what you did last comes first
    await flowsLoad();
    if (state === 'idle' && !lesson && !onboarding && flowBox.classList.contains('hide') && homeShown()) { options(homeOptions()); update(); }
  }
  async function flowsLoad() {
    const r = await api('/api/workflows/list').catch(() => ({}));
    if (r.items) flowList = r.items;
    if (r.recent) recentAsks = r.recent;
    if (r.naming) setTimeout(async () => { await flowsLoad(); if (state === 'idle' && !lesson && !onboarding && flowBox.classList.contains('hide') && homeShown()) { options(homeOptions()); update(); } }, 5000);
    return flowList;
  }
  function flowScreen(title, sub, buttons, back) {      // a clean screen: nothing else open behind it
    dropScreen();
    stopTimer();
    closeHistory(true);
    hideDetails();
    state = 'idle';
    mini = false;
    $('task').classList.add('hide');
    ask(title, sub, buttons);
    backTo(back || null);
  }
  function flowClose() {
    if (first) { flowBox.classList.add('hide'); return firstShow(); }
    if (lesson && /^flow/.test(lesson.stage)) lesson = null;
    flowBox.classList.add('hide');
    live ? listen() : idle();
  }
  window.belugaWorkflows = async () => {
    dropScreen();
    if (state === 'work' || noting || dictation) return;
    lesson = null;
    flowScreen('Workflows', 'Start one again, or change how I do it.', [['What I’ve learned', window.belugaLearned], TEACH], flowClose);
    const items = await flowsLoad();
    flowBox.replaceChildren(...items.filter(w => !w.only || w.only === lang).map(w => {
      const row = document.createElement('div');
      row.className = 'flow';
      const about = document.createElement('div'), name = document.createElement('b'), kind = document.createElement('span');
      name.textContent = name.title = flowName(w);
      kind.textContent = tr(flowKind(w)) + (w.version > 1 ? ' · ' + (lang === 'zh' ? '第 ' + w.version + ' 版' : 'version ' + w.version) : '');
      about.append(name, kind);
      const button = (label, fn, cls) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = cls;
        b.textContent = tr(label);
        b.setAttribute('aria-label', tr(label) + ' ' + flowName(w));
        b.onclick = fn;
        return b;
      };
      row.append(about, button('Edit', () => flowEdit(w), ''), button('Start', () => flowStart(w), 'go'));
      return row;
    }));
    flowBox.classList.remove('hide');
    update();
  };
  // Everything it learned by itself, from being corrected or from a problem it solved. The general ones are also in that workflow's steps.
  window.belugaLearned = async () => {
    if (state === 'work' || noting || dictation) return;
    lesson = null;
    learnedOver();
    const items = (await api('/api/learn', {}).catch(() => ({}))).items || [], flows = await flowsLoad();
    flowScreen('What I’ve learned', items.length ? 'From your corrections and from problems I solved. Undo anything that’s wrong.' : 'Nothing yet. Correct me while I work, and I’ll remember it for next time.', [], window.belugaWorkflows);
    flowBox.replaceChildren(...items.map(l => {
      const row = document.createElement('div'), about = document.createElement('div'), what = document.createElement('b'), when = document.createElement('span'), undo = document.createElement('button');
      const w = flows.find(f => 'in:' + f.id === l.skill), day = new Date(l.at * 1000).toLocaleDateString(lang === 'zh' ? 'zh-CN' : 'en-US', {month: 'short', day: 'numeric'});
      row.className = 'flow learnt';
      what.textContent = l.instead;
      when.textContent = [day, l.situation, w && (lang === 'zh' ? '已加入“' + flowName(w) + '”' : 'added to “' + flowName(w) + '”')].filter(Boolean).join(' · ');
      about.append(what, when);
      undo.type = 'button';
      undo.textContent = tr('Undo');
      undo.setAttribute('aria-label', tr('Undo') + ' ' + l.instead);
      undo.onclick = async () => { undo.disabled = true; const r = await api('/api/learn', {what: 'undo', id: l.id}).catch(() => ({})); if (r.undone) row.remove(); else undo.disabled = false; };
      row.append(about, undo);
      return row;
    }));
    flowBox.classList.toggle('hide', !items.length);
    update();
  };
  function flowStart(w) {
    if (w.id === 'ready-idiom') return idiomStart();
    if (!w.ask) return flowRun(w, '');
    flowScreen(inLang(w, 'ask') || tr(w.ask), 'Say it, or just start typing.', [], window.belugaWorkflows);
    lesson = {stage: 'flow-ask', flow: w, name: w.name, ownMic: false};
    tell({type: 'focus'});
    $('entry').focus();
  }
  function flowRun(w, words) {
    lesson = null;
    session = null;                                 // a fresh start, with this workflow's steps
    workflow = w.id;
    flowGo = true;
    playing = w.id === 'ready-game';
    send(((inLang(w, 'start') || w.start) + ' ' + words).trim());
    if (playing && !live && !(perms && !perms.microphone.ok)) micStart();   // a game is played out loud: the mic is on until you turn it off
    setTimeout(flowsLoad, 1500);                    // it's now the most recent one
  }
  function flowEdit(w, title) {
    flowScreen(title || flowName(w), 'Change the steps here, or tell me what to change.', [['Save', flowSave], ...(w.kind === 'taught' || w.kind === 'saved' ? [['Share', flowShare]] : []), ['Start', async () => { if (await flowKeep()) flowStart(lesson.flow); }],
      ...(w.back ? [[w.edited && w.version === 1 ? 'Use the original' : 'Go back one version', flowBack]] : [])], window.belugaWorkflows);
    lesson = {stage: 'flow-edit', flow: w, name: w.name, ownMic: false};
    flowBox.replaceChildren(flowBoxFor(w.steps, 'Steps of ' + flowName(w)));
    flowBox.classList.remove('hide');
    update();
  }
  function flowBoxFor(words, label) {
    const box = document.createElement('textarea');
    box.value = words;
    box.spellcheck = false;
    box.setAttribute('aria-label', label);
    box.addEventListener('pointerdown', () => tell({type: 'focus', on: 'steps'}));
    box.addEventListener('keydown', e => { if (e.key !== 'Escape') e.stopPropagation(); });
    return box;
  }
  const flowText = () => flowBox.querySelector('textarea').value;
  async function flowKeep() {
    const l = lesson, r = await api('/api/workflows/keep', {id: l.flow.id, steps: flowText()}).catch(() => ({}));
    if (lesson !== l) return false;
    if (r.status !== 200) { $('subtitle').textContent = tr(r.error || 'I couldn’t save that.'); return false; }
    l.flow = r;
    return true;
  }
  async function flowSave() {
    const before = lesson.flow.version, was = lesson.flow.edited;
    if (!await flowKeep()) return;
    const w = lesson.flow, changed = w.version !== before || w.edited !== was;
    flowEdit(w);
    $('subtitle').textContent = tr(changed ? 'Saved. I’ll do it this way from now on.' : 'Nothing to save: the steps are the same.');
  }
  async function flowBack() {
    const r = await api('/api/workflows/back', {id: lesson.flow.id}).catch(() => ({}));
    if (r.status !== 200) { $('subtitle').textContent = tr(r.error || 'I couldn’t go back.'); return; }
    flowEdit(r);
    $('subtitle').textContent = tr('Back to the earlier steps. The newer ones are kept.');
  }
  async function flowWords(words) {                 // what you say or type while a workflow is open
    const l = lesson;
    if (l.stage === 'flow-ask') return flowRun(l.flow, words);
    if (l.stage === 'flow-wait' || l.stage === 'flow-share' || l.stage === 'flow-shared') return;
    const typed = flowText();
    l.stage = 'flow-wait';
    $('subtitle').textContent = tr('Okay, changing that.') + ' “' + short(words, 70) + '”';
    const r = await api('/api/workflows/change', {id: l.flow.id, text: words, steps: typed}).catch(() => ({}));
    if (lesson !== l) return;
    l.stage = 'flow-edit';
    if (r.status !== 200) { $('subtitle').textContent = r.error || 'I couldn’t work that in. Try saying it another way.'; return; }
    flowEdit(r);
    $('subtitle').textContent = tr('Changed and saved. Is it right now?');
  }
  async function flowFrom(run) {                    // keep a finished task
    flowScreen('Saving it as a workflow…', 'Writing down the steps, without this time’s details.', []);
    const mark = lesson = {stage: 'flow-wait', flow: {}, name: '', ownMic: false};
    const r = await api('/api/workflows/save', {run}).catch(() => ({}));
    if (lesson !== mark) return;
    lesson = null;
    if (r.status !== 200) return ask('I couldn’t save that one.', r.error || 'Try again.', [['Done', flowClose]]);
    flowsLoad();
    flowEdit(r, tr('Saved') + ': ' + flowName(r));
    if (r.pictures) $('subtitle').textContent = tr('Saved, with a few pictures to look back at.');
  }
  // Share: say what will be taken out, make a clean copy, let the user read it, then save it. Nothing is sent anywhere.
  function flowShare() {
    const w = lesson.flow;
    flowScreen('Share this workflow?', '', [['Make the copy', () => flowShareCopy(w)]], () => flowEdit(w));
    sumBox.textContent = tr(SHARE_NOTICE);
    sumBox.classList.remove('hide');
    lesson = {stage: 'flow-share', flow: w, name: w.name, ownMic: false};
    update();
  }
  async function flowShareCopy(w) {
    flowScreen('Taking out your personal details…', 'This takes about half a minute.', []);
    const mark = lesson = {stage: 'flow-wait', flow: w, name: w.name, ownMic: false};
    const r = await api('/api/workflows/share', {id: w.id}).catch(() => ({}));
    if (lesson !== mark) return;
    if (r.status !== 200) return ask('I couldn’t make a clean copy.', r.error || 'Try again.', [['Back', () => flowEdit(w)]]);
    flowScreen('Read it before you share it', '', [['Save the copy', () => flowShareSave(w)]], () => flowEdit(w));
    lesson = {stage: 'flow-shared', flow: w, name: w.name, ownMic: false};
    sumBox.textContent = tr('Taken out:') + '\n' + r.removed.map(x => '• ' + x).join('\n');
    sumBox.classList.toggle('hide', !r.removed.length);
    const box = flowBoxFor(r.text, 'The copy to share');
    flowBox.replaceChildren(box);
    flowBox.classList.remove('hide');
    update();
  }
  async function flowShareSave(w) {
    const r = await api('/api/workflows/share-save', {text: flowText()}).catch(() => ({}));
    if (r.status !== 200) { $('subtitle').textContent = tr(r.error || 'I couldn’t save that.'); return; }
    flowScreen('Saved a copy you can share', r.in_project ? 'It’s in the workflows folder, ready to commit.' : 'To contribute it, add this file to the workflows folder of the Beluga repo.', [['Done', flowClose]]);
    lesson = null;
  }
  // ---- 成语接龙: you say one, Beluga says the next out loud. Played in Chinese, whatever the screen's language ------
  function idiomStart() {
    dropScreen();
    if (state === 'work' || noting || dictation) return;
    lesson = null;
    flowScreen('成语接龙', '你先说一个成语，我来接。', [['你先来', () => idiomGo('first')], ['不玩了', idiomEnd]], flowClose);
    idiom = {chain: [], busy: false};
    voiceLang = 'zh';
    api('/api/idiom', {what: 'start'}).catch(() => {});
    if (!live && !(perms && !perms.microphone.ok)) micStart();
    else update();
  }
  function idiomWords(words) {
    if (idiom.busy) return;
    if (STOP.test(words) || ENOUGH.test(words) || /认输|结束|不玩/.test(words)) return idiomEnd();
    if (/提示|帮帮我|想不出/.test(words)) return idiomGo('hint');
    if (/^[^\p{L}\p{N}]*(你先|换你)/u.test(words) && !idiom.chain.length) return idiomGo('first');
    idiomGo('turn', words);
  }
  async function idiomGo(what, words) {
    const g = idiom;
    if (!g || g.busy) return;
    g.busy = true;
    clearCaption();
    if (words) $('subtitle').textContent = '“' + short(words, 16) + '”… 让我想想。';
    const r = await api('/api/idiom', {what, said: words || '', chain: g.chain}).catch(() => ({}));
    if (idiom !== g) return;
    g.busy = false;
    if (r.status !== 200) { $('subtitle').textContent = '没连上，再说一次？'; return; }
    if (r.ok) {
      if (r.user) g.chain.push(r.user);
      if (r.reply) { g.chain.push(r.reply); $('headline').textContent = r.reply; }
      g.mine = g.chain.length - (r.reply ? 1 : 0);
      flowBox.replaceChildren(...g.chain.slice(-8).map((w, i, shown) => {
        const row = document.createElement('div'), n = g.chain.length - shown.length + i, me = (g.chain.length - 1 - n) % 2 === (r.reply ? 0 : 1);
        row.className = 'idiom' + (me ? '' : ' yours');
        row.textContent = w;
        return row;
      }));
      flowBox.classList.remove('hide');
      flowBox.scrollTop = flowBox.scrollHeight;
    }
    const say_ = r.message || r.reply;
    $('subtitle').textContent = r.message || '轮到你：用“' + r.need.char + '”（' + r.need.pinyin + '）开头，同音也可以。';
    if (r.over) return idiomEnd(r.message);
    options([...(g.chain.length ? [['提示', () => idiomGo('hint')]] : [['你先来', () => idiomGo('first')]]), ['不玩了', idiomEnd]]);
    update();
    if (say_ && what !== 'hint') idiomSay(say_);
  }
  function idiomSay(words) {                        // the Mac's own Chinese voice; the mic ignores it meanwhile
    const u = new SpeechSynthesisUtterance(words.replace(/（[^）]*）/g, '')), voices = speechSynthesis.getVoices().filter(v => /^zh[-_](CN|Hans)/i.test(v.lang));
    if (voices.length) u.voice = voices[0];
    u.lang = 'zh-CN';
    u.rate = 0.95;
    const over = speakingUp();
    u.onend = u.onerror = over;
    setTimeout(over, 6000);
    dropSegment();
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  }
  function idiomEnd(won) {
    const n = idiom ? idiom.chain.length : 0, rows = [...flowBox.children];
    flowScreen(typeof won === 'string' ? won : n ? '一共接了 ' + n + ' 个成语！' : '好，下次再玩。', n ? '想再来一局吗？' : '', [['再来一局', idiomStart], ['完成', flowClose]], flowClose);
    if (n) { flowBox.replaceChildren(...rows); flowBox.classList.remove('hide'); }
  }
  // ---- what Beluga runs on: your Claude Code or your Codex, with how each is connected ---------------
  // ---- the first run: the language (if the setup window hasn't asked), what macOS has to allow, what Beluga runs on, how it listens, and something to try.
  // Allowing the screen needs a restart, so the step is remembered. Permissions come before the sign-in, because its check looks at the screen once.
  const FIRST = ['language', 'allow', 'brain', 'listen', 'try'], firstBox = document.createElement('div'), firstStyle = document.createElement('style');
  let first = '';
  firstStyle.textContent = `.first{display:flex;justify-content:center;gap:6px;margin:0 0 10px}.first i{width:22px;height:4px;border-radius:4px;background:#dde6f5}.first i.on{background:linear-gradient(90deg,#78c6fb,#8f8df6)}`;
  document.head.append(firstStyle);
  firstBox.id = 'first';
  firstBox.className = 'first hide';
  firstBox.setAttribute('role', 'img');
  $('headline').before(firstBox);
  function firstLeftAt(p) {
    let at = '';
    try { at = localStorage.getItem('beluga-first') || ''; } catch (_) {}
    return FIRST.includes(at) ? at : p.language ? 'allow' : 'language';
  }
  function firstGo(to) {
    first = to;
    try { to ? localStorage.setItem('beluga-first', to) : localStorage.removeItem('beluga-first'); } catch (_) {}
    if (to) return firstShow();
    firstBox.classList.add('hide');
    onboarding = false;
    tell({type: 'onboarded'});
    always ? waiting() : idle();
    mini = false;
    update();
  }
  const firstNext = () => firstGo(FIRST[FIRST.indexOf(first) + 1] || '');
  async function firstShow() {
    const here = first, say = (title, sub, rows) => { text(title, sub); options(rows); update(); };
    onboarding = true;                                   // nothing else puts its own buttons here meanwhile
    mini = false;
    state = live ? 'listen' : 'idle';
    $('task').classList.add('hide');
    const n = FIRST.indexOf(first);
    firstBox.replaceChildren(...FIRST.map((_, i) => { const dot = document.createElement('i'); if (i <= n) dot.className = 'on'; return dot; }));
    firstBox.setAttribute('aria-label', tr('Step ' + (n + 1) + ' of ' + FIRST.length));
    firstBox.classList.remove('hide');
    if (first === 'language') {
      const pick = to => async () => { await api('/api/language', {use: to}).catch(() => {}); window.belugaLanguage(to, true); firstNext(); };
      return say('Hi, I’m Beluga · 你好，我是白鲸', 'Which language should I show? 我用哪种语言显示？', [['English', pick('en')], ['中文', pick('zh')]]);
    }
    if (first === 'allow') {
      const missing = perms ? PERMS.filter(([k]) => !perms[k].ok) : [];
      return missing.length && !permsDismissed ? showPermissions(missing) : firstNext();
    }
    if (first === 'brain') {
      if (!links) { say('One moment', 'Looking for Claude and Codex.', []); await linksLoad(true); }
      if (first !== here) return;
      if (!links) return say('I can’t reach my own server', 'Quit Beluga and open it again.', [['Try again', firstShow], ['Later', firstNext]]);
      const on = linkOf(links.use);
      if (on.state === 'on') return say(on.title + ' is connected', 'Your requests and screenshots go to ' + on.company + ', with your own plan.',
        [['Continue', firstNext], ...links.all.filter(b => b.name !== on.name).map(b => ['Use ' + b.title + ' instead', b.state === 'on' ? async () => { const r = await api('/api/brain', {use: b.name}).catch(() => ({})); if (r.all) links = r; firstShow(); } : () => linkStart(b.name)])]);
      return say('Which one should I run on?', 'I use your own plan. Claude Code comes with the Claude app, Codex with the ChatGPT app.', [...links.all.map(b => [b.title, () => linkStart(b.name)]), ['Later', firstNext]]);
    }
    if (first === 'listen') {
      const pick = on => () => { window.belugaAlways(on); firstNext(); };
      return say('How should I listen?', 'After a click, I hear you until you click again. Always means I wait for “Beluga”; until you say it, nothing is kept or sent. You can change this at any time.', [['After a click', pick(false)], ['Always', pick(true)]]);
    }
    say('You’re all set!', 'Try me: ' + (always ? 'say “Beluga, open Notes and write hello”.' : 'click the mic and say “Open Notes and write hello”.') + ' Minimize me, and I swim on your desktop.', [['Let’s go', () => firstGo('')]]);
  }
  window.belugaFirst = () => first;

  let links = null, wanted = '', linkTurn = 0;            // wanted: a request that waits until the connection is there
  const linkOf = name => links.all.find(b => b.name === name) || {state: 'on'};
  const linkStyle = document.createElement('style');
  linkStyle.textContent = `.steps-on{display:flex;align-items:center;gap:10px;font-size:13.5px;color:#33456f;padding:7px 4px;text-align:left}.steps-on i{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;flex-shrink:0;background:#e3eaf7;color:#7a8bb0}
    .steps-on i svg{width:12px;height:12px}.steps-on.ok i{background:#2fb171;color:#fff}.steps-on.bad i{background:#d0566f;color:#fff}.steps-on.now i{animation:micOn 1.6s ease-out infinite}.steps-on span{flex:1}`;
  document.head.append(linkStyle);
  async function linksLoad(fresh) {
    const r = await fetch('/api/brain', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({fresh: !!fresh})}).then(x => x.json()).catch(() => null);
    if (r && r.all) links = r;
  }
  setInterval(() => { if (!document.hidden && !mini && state !== 'work') linksLoad(); }, 60000);
  window.belugaRunOn = async name => {                   // picked under "Runs on" in the Beluga menu
    if (noting || dictation || lesson) return;
    await linksLoad();
    if (!links) return;
    mini = false;
    const b = linkOf(name);
    if (state === 'work') { $('subtitle').textContent = tr('Let me finish this first, then switch.'); return; }
    wanted = '';
    if (b.state !== 'on') return linkStart(name);
    if (name === links.use) {
      flowScreen(b.title + ' is connected', 'Your requests and screenshots go to ' + b.company + ', with your own plan.', [['Test it again', () => linkStart(name)], ['Done', flowClose]], flowClose);
      return linksLoad(true);
    }
    const r = await api('/api/brain', {use: name}).catch(() => ({}));
    if (!r.all) return;
    links = r;
    flowScreen('Now on ' + b.title, 'Your requests and screenshots go to ' + b.company + ', with your own plan.', [['Done', flowClose]], flowClose);
  };
  // Setting one up: is it here, are you signed in, and does it answer. You're only asked for what only you can do.
  function linkRows(rows) {
    flowBox.replaceChildren(...rows.map(([how, words]) => {
      const row = document.createElement('div');
      row.className = 'steps-on ' + how;
      row.innerHTML = '<i>' + (how === 'ok' ? '<svg><use href="#check"/></svg>' : how === 'bad' ? '!' : '') + '</i>';
      const t = document.createElement('span');
      t.textContent = tr(words);
      row.append(t);
      return row;
    }));
    flowBox.classList.remove('hide');
    update();
  }
  const linkLeave = name => () => { linkTurn += 1; wanted = ''; api('/api/connect', {name, what: 'cancel'}).catch(() => {}); flowClose(); };
  async function linkStart(name) {
    const turn = ++linkTurn, b = linkOf(name), again = b.state === 'off', out = linkLeave(name);
    mini = false;
    flowScreen((again ? 'Reconnect ' : 'Connect ') + b.title, 'Beluga runs on your own ' + b.title + '. Your requests and screenshots go to ' + b.company + '.', [], out);
    linkRows([['now', 'Looking for ' + b.title], ['', 'Signed in'], ['', 'It answers']]);
    const r = await api('/api/connect', {name, what: 'check'}).catch(() => ({}));
    if (turn !== linkTurn) return;
    if (!r.installed) {
      flowScreen('First, get ' + b.title, name === 'codex' ? 'It comes with the ChatGPT app. Install it, open it once, then come back here.' : 'It comes with the Claude app. Install it, open it once, then come back here.',
        [['Download', () => api('/api/connect', {name, what: 'download'})], ['Check again', () => linkStart(name)]], out);
      return linkRows([['bad', b.title + ' isn’t on this Mac yet'], ['', 'Signed in'], ['', 'It answers']]);
    }
    if (!r.signed_in) return linkSignIn(name, turn);
    linkTest(name);
  }
  function linkSignIn(name, turn) {
    const b = linkOf(name), out = linkLeave(name), rows = how => linkRows([['ok', b.title + ' is on this Mac'], [how, how === 'now' ? 'Finish signing in, in your browser' : 'Sign in with ' + b.company], ['', 'It answers']]);
    flowScreen('Sign in to ' + b.title, 'Your browser opens ' + b.company + '’s own page. Beluga never sees your password.', [['Sign in', async () => {
      const r = await api('/api/connect', {name, what: 'signin'}).catch(() => ({}));
      if (turn !== linkTurn) return;
      if (r.status !== 200) { $('subtitle').textContent = r.error || 'That didn’t work.'; return; }
      flowScreen('Waiting for you to sign in', 'Finish in your browser. I’ll notice when you’re done.', [['Open it again', () => linkSignIn(name, turn)]], out);
      rows('now');
      for (let i = 0; i < 400 && turn === linkTurn; i++) {
        await new Promise(x => setTimeout(x, 1500));
        const c = await fetch('/api/connect', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name, what: 'check'})}).then(x => x.json()).catch(() => ({}));
        if (turn !== linkTurn) return;
        if (c.signed_in) return linkTest(name);
        if (c.signing === false) break;
      }
      if (turn === linkTurn) { linkSignIn(name, turn); $('subtitle').textContent = tr('The sign-in didn’t finish. Try it again?'); }
    }]], out);
    rows('');
  }
  async function linkTest(name) {                         // one real round trip with Beluga's tools, then it's connected and in use
    const b = linkOf(name), out = linkLeave(name), turn = ++linkTurn;
    flowScreen('Checking ' + b.title + '…', 'This takes about ten seconds.', [], out);
    linkRows([['ok', b.title + ' is on this Mac'], ['ok', 'Signed in'], ['now', 'It answers']]);
    const r = await api('/api/connect', {name, what: 'test'}).catch(() => ({}));
    if (turn !== linkTurn) return;
    if (!r.ok) {
      const gone = /isn't signed in/.test(r.error || '');
      flowScreen(b.title + ' didn’t answer', r.error || 'Something went wrong.', [gone ? ['Sign in', () => linkSignIn(name, ++linkTurn)] : ['Try again', () => linkStart(name)]], out);
      linkRows([['ok', b.title + ' is on this Mac'], [gone ? 'bad' : 'ok', 'Signed in'], ['bad', 'It answers']]);
      return linksLoad();
    }
    linkDone(name);
  }
  async function linkDone(name) {
    const b = linkOf(name), r = await api('/api/connect', {name, what: 'done'}).catch(() => ({}));
    if (r.status !== 200) { $('subtitle').textContent = r.error || 'That didn’t work.'; return; }
    links = r;
    const waiting = wanted;
    wanted = '';
    if (waiting) { flowBox.classList.add('hide'); return send(waiting); }
    flowScreen('Connected to ' + b.title, 'I run on it now. Switch any time under “Runs on” in the Beluga menu.', [['Done', flowClose]], flowClose);
    linkRows([['ok', b.title + ' is on this Mac'], ['ok', 'Signed in'], ['ok', 'It answers']]);
  }
  window.belugaHum = enterHum;
  window.belugaTake = () => tempoChoice;
  window.belugaShowTake = showTake;
  window.belugaIdiom = () => idiom && {chain: [...idiom.chain], busy: idiom.busy};
  window.belugaFlow = () => ({list: flowList.map(w => w.name), stage: lesson && lesson.stage, workflow});
  flowsLoad().then(() => { if (state === 'idle' && !lesson && !onboarding && !$('options').classList.contains('hide')) { options(homeOptions()); update(); } });

  // Your own words, so Beluga can write the way you would. It's Beluga's own note: there is no screen for it.
  function learnVoice(words, source) { if (native) api('/api/voice/heard', {text: words, source}).catch(() => {}); }

  // ---- the Beluga menu: click the name or whale in the header ---------------
  const brand = document.querySelector('.brand');
  if (brand && native) {
    brand.style.cursor = 'pointer';
    brand.title = 'Beluga menu';
    brand.addEventListener('click', e => {             // dragging the name moves the window; a plain click opens the menu
      e.stopPropagation();
      if (window.belugaDragged) { window.belugaDragged = false; return; }
      tell({type: 'menu'});
    });
  }

  const updateNow = update;
  update = function () {
    updateNow();
    showMode();
    if (always && live) {
      $('status').lastChild.textContent = !asleep() || noting ? tr('Mic on') : lang === 'zh' ? '等你叫“白鲸”' : 'Waiting for “Beluga”';
      if (mini && state === 'idle') $('miniText').textContent = lang === 'zh' ? '说“白鲸”' : 'Say “Beluga”';
    }
  };

  // ---- minimized view: a little beluga that lives on the desktop ----------------
  // The same whale as in the panel, from the same drawing. What it's doing shows in how it looks: pink and glowing while a microphone hears, swimming
  // while it works, asleep while paused, happy when it's done or petted. It talks in a bubble, only when there's something to say.
  const petStyle = document.createElement('style');
  petStyle.textContent = `.compact{position:relative;display:block;padding:0 0 15px;border:none;border-radius:0;background:none;box-shadow:none;backdrop-filter:none;-webkit-backdrop-filter:none}
    .compact-main{padding:0;gap:3px;cursor:pointer}.compact-main>svg{display:none}
    .pet-says{position:relative;display:flex;align-items:center;gap:8px;max-width:190px;margin-bottom:22px;padding:8px 12px;border-radius:16px;background:#fbfdff;color:#3f5a86;border:1px solid #dfe8f7;box-shadow:0 5px 14px #36518a2b}
    .pet-says::after{content:'';position:absolute;right:-5px;bottom:11px;width:9px;height:9px;background:#fbfdff;border:solid #dfe8f7;border-width:1px 1px 0 0;transform:rotate(45deg)}
    .pet-quiet .pet-says{display:none}
    .pet{position:relative;width:118px;height:97px;flex-shrink:0}.pet .whale-wrap{width:118px;height:97px;will-change:auto}
    .pet-glow{position:absolute;inset:-4px -2px 4px;border-radius:50%;background:radial-gradient(closest-side,#f48fb39e,#f7a8c45c 55%,#f7a8c400);opacity:0;transition:opacity .3s}
    .pet-hears .pet-glow{opacity:1;animation:petGlow 1.9s ease-in-out infinite}
    .pet-blush{opacity:0;transition:opacity .3s}.pet-hears .pet-blush,.pet:hover .pet-blush{opacity:1}
    .pet .asleep,.pet .happy{display:none}
    .pet-paused .awake,.pet-done .awake,.pet:hover .awake{display:none}.pet-paused .asleep{display:inline}.pet-done .happy,.compact:not(.pet-paused) .pet:hover .happy{display:inline}
    .pet-paused .eye,.pet-done .eye,.pet:hover .eye{animation:none}
    .pet-paused .whale-wrap{animation-duration:8s}.pet-paused .tail{animation-play-state:paused}.pet-paused .pet-air{display:none}
    .pet-work .whale-wrap{animation:petSwim 1.5s ease-in-out infinite}.pet-work .tail{animation-duration:.75s}
    .pet-done .whale-wrap,.pet:hover .whale-wrap{animation:petHop .9s ease-in-out 2}.pet-done .tail,.pet:hover .tail{animation-duration:.6s}
    .pet-air i{position:absolute;left:38%;top:12px;width:8px;height:8px;border-radius:50%;border:1px solid #9cc4f3;background:linear-gradient(135deg,#ffffffe0,#aacdff80);opacity:0}
    .pet-work .pet-air i{animation:petAir 2.1s ease-out infinite}.pet-air i:nth-child(2){width:5px;height:5px;left:45%;animation-delay:.8s!important}.pet-air i:nth-child(3){width:6px;height:6px;left:33%;animation-delay:1.4s!important}
    .compact-mic,.compact-stop{transition:none;position:absolute;bottom:0;width:30px;height:30px;box-shadow:0 3px 9px #4f72b84d,0 0 0 2.5px #fff}
    .compact-mic{right:44px}.pet-busy .compact-mic{right:26px}.compact-stop{right:64px}
    .pet-rests:not(.pet-stirs) .pet:not(:hover) *{animation-play-state:paused}.pet-rests #miniWave{display:none!important}
    @keyframes petSwim{0%,100%{transform:translate(0,0) rotate(-4deg)}50%{transform:translate(-4px,-5px) rotate(5deg)}}
    @keyframes petHop{0%,100%{transform:none}35%{transform:translateY(-12px) rotate(-7deg)}65%{transform:translateY(-3px) rotate(6deg)}}
    @keyframes petGlow{50%{opacity:.5;transform:scale(1.06)}}
    @keyframes petAir{0%{opacity:0;transform:translateY(6px)}25%{opacity:1}100%{opacity:0;transform:translate(-7px,-24px)}}`;
  document.head.append(petStyle);
  const pet = document.createElement('span'), petSays = document.createElement('span');
  pet.className = 'pet';
  petSays.className = 'pet-says';
  const ownNames = html => html.replace(/(id="|url\(#)(\w+)/g, '$1pet-$2');      // a hidden drawing lends nothing, so the pet brings its own colors
  pet.innerHTML = '<span class="pet-glow"></span><span class="pet-air"><i></i><i></i><i></i></span>' + ownNames(document.querySelector('.hero .whale-wrap').outerHTML);
  const eye = pet.querySelector('.eye');
  eye.innerHTML = '<g class="pet-blush"><ellipse cx="56" cy="65.5" rx="15" ry="9.5" fill="url(#pet-cheek)"/><ellipse cx="56" cy="65.5" rx="11" ry="7" fill="url(#pet-cheek)"/></g><g class="awake">' + eye.innerHTML + '</g>' +
    '<path class="asleep" d="M41 55.5Q47 61 53 55.5" fill="none" stroke="#263d65" stroke-width="2.6" stroke-linecap="round"/><path class="happy" d="M41 59Q47 50.5 53 59" fill="none" stroke="#263d65" stroke-width="2.8" stroke-linecap="round"/>';
  petSays.append(miniWork, $('miniWave'));
  $('expand').append(petSays, pet);
  // It's on the desktop all day, and every move costs the processor (about a tenth of a core): at rest it stirs for one sway, then keeps still for a while.
  const SWAY = 4300, STILL = 13000;
  function stir() {
    const c = $('compact').classList;
    if (c.contains('hide') || !c.contains('pet-rests') || c.contains('pet-stirs')) return;
    c.add('pet-stirs');
    setTimeout(() => c.remove('pet-stirs'), SWAY);
  }
  setInterval(stir, SWAY + STILL);
  function showPet(hears) {
    const busy = state === 'work' || state === 'pause', c = $('compact').classList;
    c.toggle('pet-hears', hears);
    c.toggle('pet-work', state === 'work');
    c.toggle('pet-paused', state === 'pause');
    c.toggle('pet-done', state === 'done');
    c.toggle('pet-busy', busy);
    const was = c.contains('pet-rests'), free = !busy && state !== 'done' && state !== 'review';
    c.toggle('pet-quiet', !live && free);
    c.toggle('pet-rests', free && (!live || asleep()));       // also while it waits for its name, which can be all day
    if (!was) stir();
  }

  // Its mic button is there whether the mic is on or off.
  const pillStyle = document.createElement('style');
  pillStyle.textContent = `.compact-mic{border-radius:50%;display:grid;place-items:center;color:#fff;background:linear-gradient(140deg,#78c6fb 0%,#6b91f9 48%,#9e88f5 100%)}
    .compact-mic svg{width:15px;height:15px}.compact-mic.live{background:linear-gradient(145deg,#f1a5bc,#e881a5)!important;animation:micOn 1.8s ease-out infinite}
    .mic.turning,.compact-mic.turning{background:#dfe6f5!important;color:#7d8db3;animation:none}.mic.turning{box-shadow:none;position:relative}.mic.turning svg,.compact-mic.turning svg{opacity:.55}
    .mic.turning::after,.compact-mic.turning::after{content:'';position:absolute;inset:-3px;border-radius:50%;border:2.5px solid #6f93ee;border-color:#6f93ee #6f93ee transparent transparent;animation:micTurn .8s linear infinite}.mic.turning::after{inset:5px}
    @keyframes micTurn{to{transform:rotate(360deg)}}
    @keyframes micOn{0%{box-shadow:0 0 0 0 #e881a573}70%,100%{box-shadow:0 0 0 9px #e881a500}}
    .mic.live{background:linear-gradient(145deg,#f1a5bc,#e881a5)!important;animation:micOn 1.8s ease-out infinite}@media (prefers-reduced-motion:reduce){.mic.live,.compact-mic.live{animation:none}}
    .task-row #halt svg{width:13px;height:13px}`;
  document.head.append(pillStyle);
  const miniMic = document.createElement('button');
  miniMic.id = 'miniMic';
  miniMic.type = 'button';
  miniMic.className = 'compact-mic';
  miniMic.title = 'Start talking';
  miniMic.setAttribute('aria-label', 'Start voice session');
  miniMic.innerHTML = icon('microphone');
  $('compact').append(miniMic);
  const startMic = guarded(() => {
    if (earsTimer) { stopWaiting(); return busyScreen() || state === 'work' ? update() : idle(); }
    if ((state === 'idle' || state === 'done') && !busyScreen()) {
      state = 'listen';
      $('task').classList.add('hide');
      text('I’m listening…', 'Go ahead. I’ll start when you finish.');
      options([]);
    }
    micStart(); // stays minimized
  });
  miniMic.onclick = () => {
    if (story && !live) return tell({type: 'reader-mic', on: !story.mic});
    if (!live) return startMic();
    if (hum && hum.stage === 'sing') return finishTake();
    if (hum && hum.stage === 'count') return cancelHum();
    micOff();
    mini = true;                                         // turning the mic off doesn't open the panel
    update();
  };
  const plainText = text;
  text = function (...a) { idiom = null; backTo(null); plainText(...a); };
  const baseUpdate = update;
  update = function () {
    baseUpdate();
    showMini();
    miniMic.innerHTML = icon('microphone');
    const turning = starting(), open = !turning && (live || !!meter), heard = open || !!(story && story.mic);      // pink only while a microphone really hears, the book's too
    [miniMic, $('mic')].forEach(b => { b.classList.toggle('turning', turning); b.setAttribute('aria-busy', String(turning)); });
    miniMic.classList.toggle('live', heard);
    showPet(heard);
    if (turning && state !== 'work' && state !== 'pause') { $('miniText').textContent = tr('Starting the mic…'); $('miniWave').classList.add('hide'); }      // it doesn't say Listening before it does
    $('mic').classList.toggle('live', open);
    miniMic.title = tr(turning ? 'Starting the mic…' : heard ? 'Turn the mic off' : story ? 'Turn the mic on for the book' : 'Start talking');
    miniMic.setAttribute('aria-label', heard ? 'Turn the mic off' : story ? 'Turn the mic on for the book' : 'Start voice session');
  };
  update();

  // The text box shows something you could really ask, a new one every few seconds.
  const EXAMPLES = {
    en: ['Take notes for our conversation', 'Add oat milk to my cart', 'Which unread emails matter?', 'Make a piano playlist', 'Write a note: call the school', 'Move my 3 pm to Thursday'],
    zh: ['帮我们的聊天做笔记', '把燕麦奶加进购物车', '哪些未读邮件最要紧？', '做一个钢琴歌单', '写个备忘录：给学校打电话', '我们来玩成语接龙'],
  };
  let exampleNo = 0;
  function micSays() {                                           // one line under the big button: what a click does now
    const h = hum && hum.stage;
    $('micSays').textContent = starting() ? tr('Starting the mic…') : h === 'sing' ? tr('Recording. Click when you’re done.') : h === 'count' ? tr('Listen first. Click to cancel.') : h === 'read' ? ''
      : live ? (asleep() && state !== 'work' ? tr('Waiting for “Beluga”. Click to turn the mic off.') : tr('Listening. Click to stop.')) : state === 'idle' && !hum && !lesson ? example() : tr('Click to talk');
  }
  function example() {
    if (idiom) return '说一个成语，打字也行';
    if (state === 'work' || state === 'pause') return tr('Tell me what to change');     // nothing to distract you while it works
    if (hum) return tr(hum.stage === 'ask' ? '70 BPM' : hum.stage === 'ready' ? 'Type “ready” to start' : 'One moment…');
    if (state !== 'idle') return tr('Ask for something else');
    const l = lang === 'zh' ? 'zh' : 'en', yours = recentAsks.map(r => r.ask).filter(t => t.length <= 42 && langOf(t) === l && (l === 'zh' || !/[\u3400-\u9fff]/.test(t))).slice(0, 3), list = [...yours, ...EXAMPLES[l]], words = list[exampleNo % list.length];
    return l === 'zh' ? '试试“' + words + '”' : 'Try “' + words + '”';
  }
  setInterval(() => { if (state === 'idle' && !document.hidden && !mini && !$('entry').value && document.activeElement !== $('entry')) { exampleNo += 1; $('entry').placeholder = example(); micSays(); } }, 6000);
  // Every word on the screen in the chosen language: what is drawn once, and the names of buttons.
  const asWritten = new WeakMap();
  function inTongue(el, attr) {
    const m = asWritten.get(el) || {}, now = el.getAttribute(attr);
    if (now !== m[attr + '>']) m[attr] = now;       // someone wrote a new one, in English
    m[attr + '>'] = tr(m[attr]);
    if (m[attr + '>'] !== now) el.setAttribute(attr, m[attr + '>']);
    asWritten.set(el, m);
  }
  const updateHere = update;
  let wasMini = null;
  update = function () {
    updateHere();
    if (starting()) $('mic').innerHTML = icon('microphone');            // the square only once it listens
    micSays();
    $('halt').textContent = tr('Stop task');
    if (mini !== wasMini) { wasMini = mini; tell({type: 'mini', on: mini}); }
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    document.querySelectorAll('.panel [title],.compact [title]').forEach(e => inTongue(e, 'title'));
    document.querySelectorAll('.panel [aria-label],.compact [aria-label]').forEach(e => inTongue(e, 'aria-label'));
    $('entry').placeholder = example();
    $('miniText').textContent = tr($('miniText').textContent);
    if (state !== 'work') $('taskSub').textContent = tr($('taskSub').textContent);
    if (starting()) $('status').lastChild.textContent = tr('Starting the mic…');
    else if (!always && live) $('status').lastChild.textContent = tr('Mic on');
  };
  window.belugaLanguage = (to, quiet) => {
    const home = state === 'idle' && homeShown();
    lang = to === 'zh' ? 'zh' : 'en';
    try { localStorage.setItem('beluga-language', lang); } catch (_) {}
    if (home) { if (always) waiting(); else if (live) listen(); else idle(); }
    else if (!quiet && state === 'idle' && !idiom && !lesson && flowBox.querySelector('.flow') && !flowBox.classList.contains('hide')) window.belugaWorkflows();
    update();
  };
  update();

  let earsTried = 0;
  const checkWhisper = () => fetch('/api/health?panel=1').then(r => r.json()).then(h => {
    useWhisper = !!h.whisper;
    earsTried += 1;
    whisperSoon = !useWhisper && h.whisper_installed && !h.whisper_missing && earsTried < 40;      // the model takes about half a minute to load; after two it won't
    if (h.damaged) text('My memory was damaged', 'I started a new one. The old file is kept in Beluga’s folder as ' + h.damaged + '.');
    if (!useWhisper && h.whisper_missing) return text('One thing is missing', 'The speech model isn’t on this Mac yet. Quit Beluga and open it again, and it gets what’s missing.');
    if (!useWhisper && h.whisper_installed) setTimeout(checkWhisper, earsTried < 40 ? 3000 : 15000);
  }).catch(() => { setTimeout(checkWhisper, 3000); });
  checkWhisper();
  fetch('/api/health').then(r => r.json()).then(h => {
    if (h.language !== lang) window.belugaLanguage(h.language, true);
    linksLoad(true);
  }).catch(() => text('The Beluga server isn’t running', 'Start it with: python3 scripts/beluga_server.py'));
  if (state === 'idle' && $('options').classList.contains('hide')) { options(homeOptions()); update(); }   // there from the first moment
})();

// The first run in the panel, after the downloads: language, permissions, Claude or Codex, how it listens, something to try. Stand-ins for macOS's permissions
// and the sign-in; nothing is allowed, signed in or sent. Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out
// when __done is true.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms)), until = async (f, ms = 3000) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(20); return !!f(); };
  const json = o => Promise.resolve(new Response(JSON.stringify(o))), real = window.fetch.bind(window), asked = [];
  const b = (name, title, company) => ({name, title, company, installed: true, state: 'new', why: ''});
  let all = [b('claude', 'Claude Code', 'Anthropic'), b('codex', 'Codex', 'OpenAI')], use = 'claude', signedIn = false;
  window.fetch = (u, o) => {
    u = String(u); const body = o && typeof o.body === 'string' ? JSON.parse(o.body || '{}') : {};
    if (/\/api\/brain$/.test(u)) { if (body.use) use = body.use; return json({use, all}); }
    if (/\/api\/connect$/.test(u)) { asked.push(body.what); if (body.what === 'check') return json({installed: true, signed_in: signedIn}); if (body.what === 'signin') { signedIn = true; return json({}); }
      if (body.what === 'test') return json({ok: true}); if (body.what === 'done') { all.find(x => x.name === body.name).state = 'on'; use = body.name; return json({use, all}); } return json({}); }
    if (/\/api\/language$/.test(u)) { asked.push(body.use); return json({language: body.use}); }
    return o && o.method === 'POST' ? json({items: [], recent: []}) : real(u, o);
  };
  const ac = new AudioContext(), room = ac.createMediaStreamDestination(); navigator.mediaDevices.getUserMedia = async () => room.stream.clone();
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined; window.Audio = function () { return {play: async () => {}, pause() {}}; };
  const p = (ok, more) => ({...Object.fromEntries(['microphone', 'camera', 'speech', 'accessibility', 'screen'].map(k => [k, {ok: ok.includes(k), asked: true}])), first: true, ...more});
  const head = () => $('headline').textContent, opts = () => [...$('options').children].map(x => x.textContent), go = re => { const x = [...$('options').children].find(y => re.test(y.textContent)); if (!x) throw Error('no button ' + re + ' in ' + opts()); x.click(); };
  const dots = () => document.querySelectorAll('#first .on').length + '/' + document.querySelectorAll('#first i').length;
  const ALL = ['microphone', 'camera', 'speech', 'accessibility', 'screen'];
  try {
    localStorage.removeItem('beluga-first'); await rest(600);
    const forget = async () => { all.forEach(x => { x.state = 'new'; }); signedIn = false; await belugaRunOn('claude'); await until(() => /Sign in to/.test(head())); asked.length = 0; };      // the page may know the real connection from before
    await forget();
    belugaPermissions(p([], {language: false}));
    check('it starts with the language, in both', /Beluga.*白鲸/.test(head()) && opts().join() === 'English,中文' && dots() === '1/5', [head(), opts(), dots()]);
    go(/中文/); await until(() => belugaFirst() === 'allow');
    check('the choice is kept, and the next screen is in Chinese', asked.includes('zh') && /[\u3400-\u9fff]/.test(head()) && !opts().some(t => /[A-Za-z]{4}/.test(t.replace('Beluga', ''))), [asked, head(), opts()]);
    belugaLanguage('en', true); belugaPermissions(p(['microphone'], {language: true}));
    check('then what macOS has to allow, with what is done ticked off', opts().some(t => /Allow all/.test(t)) && opts().some(t => /Microphone allowed/.test(t)) && dots() === '2/5', [head(), opts(), dots()]);
    check('the step survives the restart that Screen Recording needs', localStorage.getItem('beluga-first') === 'allow');
    belugaPermissions(p(ALL, {language: true})); await until(() => /Which one/.test(head()));
    check('once everything is allowed it goes on by itself: Claude or Codex', /Which one should I run on/.test(head()) && opts().join() === 'Claude Code,Codex,Later' && dots() === '3/5', [head(), opts(), dots()]);
    go(/^Claude Code/); await until(() => /Sign in to/.test(head())); go(/^Sign in/); await until(() => /Connected to/.test(head()), 6000);
    check('signing in and the check lead back to the setup', /Connected to Claude Code/.test(head()) && asked.includes('signin') && asked.includes('test'), [head(), asked]);
    belugaPermissions(p(ALL, {language: true}));
    check('news about permissions doesn’t disturb it', /Connected to/.test(head()), head());
    go(/Done/); await until(() => /is connected/.test(head()));
    check('you can still take the other one', opts().some(t => /Use Codex instead/.test(t)), opts()); go(/Continue/);
    check('then how it listens', /How should I listen/.test(head()) && opts().join() === 'After a click,Always' && dots() === '4/5', [head(), opts(), dots()]);
    go(/After a click/);
    check('and something to try', /all set/.test(head()) && /click the mic/.test($('subtitle').textContent) && dots() === '5/5' && !belugaEars().always, [head(), $('subtitle').textContent, dots()]);
    go(/Let’s go/); await rest(200);
    check('after that the home screen, and the setup never comes back by itself', belugaFirst() === '' && $('first').classList.contains('hide') && /What can I do/.test(head()) && localStorage.getItem('beluga-first') === null && opts().some(t => /Workflows/.test(t)), [belugaFirst(), head(), opts()]);
    belugaPermissions({...p(ALL), first: false}); check('someone who is set up never sees it', belugaFirst() === '' && /What can I do/.test(head()), head());
    // the same, skipping everything that can be skipped
    await forget(); belugaPermissions(p([], {language: true}));
    check('when the setup window has asked the language, it starts with permissions', belugaFirst() === 'allow', belugaFirst());
    go(/Not now/); await until(() => belugaFirst() === 'brain'); await until(() => opts().some(t => /Later/.test(t))); go(/Later/); go(/Always/); await until(() => /all set/.test(head()));
    check('everything can be left for later', /say “Beluga/.test($('subtitle').textContent) && belugaEars().always, [head(), $('subtitle').textContent]); belugaAlways(false); if (belugaFirst()) { await rest(100); }
    localStorage.removeItem('beluga-first'); localStorage.removeItem('beluga-always');
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

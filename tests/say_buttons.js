// Every button can be said. Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Nothing is sent and nothing is heard.
// Read __out when __done is true.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms)), real = window.fetch.bind(window), runs = [], pressed = [];
  window.fetch = (u, o) => (String(u).startsWith('/api/run') ? (runs.push(JSON.parse(o.body).text), Promise.resolve(new Response('{"run":1,"session":"s"}'))) : real(u, o));
  window.EventSource = class { close() {} };
  window.Audio = class { play() { return Promise.resolve(); } pause() {} };
  const say = async t => { $('entry').value = t; $('form').requestSubmit(); await rest(120); };
  const show = (...names) => options(names.map(n => [n, () => pressed.push(n)]));
  const tries = async (names, said) => { pressed.length = 0; show(...names); await say(said); return pressed.join(); };
  try {
    for (const [names, said, want] of [[['Start', 'Cancel'], 'Start.', 'Start'], [['Start', 'Cancel'], 'cancel', 'Cancel'], [['Open in Logic', 'Hum again'], 'Open in Logic!', 'Open in Logic'],
      [['Start', 'Cancel'], 'Okay, click the start button please', 'Start'], [['I’m done', 'Cancel'], 'I\'m done.', 'I’m done'], [['Slow · 50', 'Fast · 110'], 'Fast', 'Fast · 110'], [['Start', 'Cancel'], '开始', 'Start'], [['Skip', 'Cancel'], '点一下取消', 'Cancel']])
      check('“' + said + '” presses ' + want, await tries(names, said) === want && !runs.length, [pressed, runs]);
    pressed.length = 0; show('Undo', 'Undo'); await say('undo');
    check('two with one name: it asks which', !pressed.length && !runs.length && /Say which one/.test($('subtitle').textContent), [pressed, $('subtitle').textContent]);
    const asked = [], before = window.fetch;                  // "open it in Logic" is the melody you hummed; Logic itself isn't opened here
    window.fetch = (u, o) => (String(u).startsWith('/api/hum/logic') ? (asked.push(JSON.parse(o.body).id), Promise.resolve(new Response('{"midi":"/x/made up.mid","opened":false}'))) : before(u, o));
    const take = () => ({id: 'made-up', bpm: 60, key: 'C:major', meter: [2, 4], beat_seconds: 1, notes: [{start: 0, end: 0.1, midi: 60}]});
    const wrong = [];
    for (const t of ['Open in Logic.', 'That sounds good, let\'s put it logic.', 'Open your Logic.', 'Yeah, just put it to Logic.', 'Turn what I just hummed into Logic', '在 Logic 里打开', '把它放到 Logic 里']) {
      asked.length = runs.length = 0; belugaShowTake(take()); await rest(60); await say(t);
      if (asked.join() !== 'made-up' || runs.length) wrong.push([t, asked.slice(), runs.slice()]);
    }
    check('however you say it, Logic gets the melody you hummed', !wrong.length, wrong);
    belugaShowTake(take()); await rest(60); await say('Done'); asked.length = runs.length = 0; await say('Open Logic');
    check('also after its screen is gone', asked.length === 1 && !runs.length, [asked, runs]);
    belugaShowTake(take()); await rest(60); asked.length = runs.length = 0; await say('Open my other project in Logic');
    check('but “my other project” is your project', !asked.length && runs.length === 1, [asked, runs]);
    window.fetch = before; runs.length = 0;
    belugaHum(); await rest(300); await say('Cancel');
    check('on a real screen too', !/tempo/i.test($('headline').textContent), $('headline').textContent);
    await say('Workflows'); await rest(900);
    const back = document.querySelector('.go-back');
    check('the Workflows button opens them', !back.classList.contains('hide'), $('headline').textContent);
    await say('go back'); await rest(300);
    check('and “go back” goes back', back.classList.contains('hide'), $('headline').textContent);
    await say('Minimize'); await rest(300);
    const small = !$('panel').getClientRects().length; await say('Open Beluga'); await rest(300);
    check('minimize and open', small && !!$('panel').getClientRects().length, small);
    runs.length = 0; pressed.length = 0; show('Start', 'Cancel'); await say('Start a timer for the pasta');
    check('more than its name is a request', !pressed.length && runs.length === 1, [pressed, runs]);
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

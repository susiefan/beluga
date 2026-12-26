// Turning the mic on: a spinner until sound really arrives, pink only then, and a plain message when nothing comes. Stand-in microphones, nothing is
// sent. Paste into the console of http://127.0.0.1:8770/?test=1 (a browser, not the app). Read __out when __done is true.
window.__out = []; window.__done = false;
(async () => {
  const check = (name, ok, more) => __out.push((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more)));
  const $ = id => document.getElementById(id), rest = ms => new Promise(r => setTimeout(r, ms));
  const until = async (f, ms) => { const e = performance.now() + ms; while (!f() && performance.now() < e) await rest(10); return !!f(); };
  const pink = el => { const c = getComputedStyle(el).backgroundImage.match(/rgb\((\d+), (\d+), (\d+)\)/); return !!c && +c[1] > 220 && +c[2] < 190; };
  const spins = el => el.classList.contains('turning') && getComputedStyle(el, '::after').animationName === 'micTurn' && el.getAttribute('aria-busy') === 'true';
  const real = window.fetch.bind(window);
  let rate = 44100;
  window.fetch = (u, o) => (String(u) === '/api/mic' ? Promise.resolve(new Response(JSON.stringify({rate}), {status: 200})) : real(u, o));
  window.webkitSpeechRecognition = window.SpeechRecognition = undefined;
  try {
    localStorage.removeItem('beluga-always');
    const ac = new AudioContext(), room = ac.createMediaStreamDestination(), dead = ac.createMediaStreamDestination(), hiss = ac.createBufferSource(), air = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
    await ac.resume();
    for (let i = 0, d = air.getChannelData(0); i < d.length; i++) d[i] = (Math.random() * 2 - 1) * 0.001;
    hiss.buffer = air; hiss.loop = true; hiss.connect(room); hiss.start();
    const asked = [];
    let give = [];                                                          // what each way of opening gives: 'sound', 'silence' or 'no'
    navigator.mediaDevices.getUserMedia = async c => {
      asked.push(c.audio.sampleRate || (c.audio.echoCancellation ? 'echo' : 'any'));
      await rest(150);
      const what = give.length > 1 ? give.shift() : give[0];
      if (what === 'no') throw new DOMException('no', 'NotAllowedError');
      return (what === 'sound' ? room : dead).stream.clone();
    };
    const seen = el => el.offsetParent !== null, key = k => document.body.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true}));
    check('one big button, and no text bar', !seen($('entry')) && seen($('mic')) && $('mic').offsetWidth >= 60, [$('mic').offsetWidth, seen($('entry'))]);
    key(' '); check('the space bar doesn’t open it', !seen($('entry')));
    key('h'); check('starting to type brings the bar', seen($('entry')) && document.activeElement === $('entry'));
    $('entry').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); check('Escape takes it away', !seen($('entry')));
    belugaType(); check('so does the menu bring it', seen($('entry'))); $('entry').blur(); $('entry').dispatchEvent(new Event('blur')); await rest(250); check('and it goes when you leave it empty', !seen($('entry')));
    await until(() => belugaEars, 2000); await rest(600);                    // Whisper's state has to be known
    give = ['silence', 'sound'];
    $('mic').click();
    await rest(60);
    check('right after the click it spins, and isn’t pink', spins($('mic')) && spins($('miniMic')) && !pink($('mic')) && !pink($('miniMic')), [$('mic').className, getComputedStyle($('mic')).backgroundImage]);
    check('and says the mic is starting', /mic is starting/.test($('headline').textContent) && /Starting the mic/.test($('status').textContent), [$('headline').textContent, $('status').textContent]);
    await rest(700);
    check('it still spins while only silence arrives', spins($('mic')) && !pink($('mic')));
    check('sound comes: pink, and “I’m listening…”', await until(() => pink($('mic')), 4000) && !spins($('mic')) && pink($('miniMic')) && /I’m listening/.test($('headline').textContent), [$('mic').className, $('headline').textContent]);
    check('it’s a square then, and says what a click does', $('mic').innerHTML.includes('#square') && /Click to stop/.test($('micSays').textContent), [$('mic').innerHTML, $('micSays').textContent]);
    check('the microphone’s own speed was tried first', asked[0] === 44100 && asked.length === 2, asked);
    $('mic').click(); await rest(100);
    check('off again: no spinner, not pink, a microphone', !spins($('mic')) && !pink($('mic')) && $('mic').innerHTML.includes('#microphone'), $('mic').className);
    asked.length = 0; rate = 48000; give = ['sound'];
    const from = performance.now();
    $('mic').click(); await until(() => pink($('mic')), 3000);
    check('with the right speed there’s one try, and it’s quick', asked.join() === '48000' && performance.now() - from < 700, [asked, performance.now() - from]);
    $('mic').click(); await rest(100);
    $('mic').click(); await rest(40); $('mic').click(); await rest(500);
    check('a second click while it starts turns it off', !spins($('mic')) && !pink($('mic')) && !belugaEars().live, belugaEars());
    give = ['silence'];
    $('mic').click();
    check('nothing ever arrives: it says so and the button is off', await until(() => /can’t hear the microphone/.test($('headline').textContent), 12000) && !spins($('mic')) && !pink($('mic')) && !belugaEars().live, [$('headline').textContent, $('mic').className]);
    give = ['no'];
    $('mic').click();
    check('not allowed: it says what to do', await until(() => /blocked/.test($('headline').textContent), 3000) && /Allow Microphone/.test($('subtitle').textContent), $('headline').textContent);
  } catch (e) { __out.push('FAIL ' + (e.stack || e)); }
  __done = true;
})();

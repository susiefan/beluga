// Short answers in both languages: a sentence that only contains "yes", "start" or "done" isn't one. Run with JavaScriptCore:
//   /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc tests/words.js
const src = read('app/beluga.js'), results = [];
const rule = part => { const l = src.split('\n').find(x => x.includes(part)); const m = l && l.match(/\/\^\(?\[\^(?:\\.|[^\/])*\/iu?/); if (!m) throw new Error('no rule for ' + part); return eval(m[0]); };
const check = (name, re, yes, no) => { const bad = [...yes.filter(w => !re.test(w)), ...no.filter(w => re.test(w))]; results.push(!bad.length); print((bad.length ? 'FAIL ' : 'PASS ') + name + (bad.length ? ' ' + JSON.stringify(bad) : '')); };
check('yes to an offer', rule('return pasteSummary();'), ['Yes.', 'ok', '好', '好的。', '可以', '是的！'], ['这个东西不太好', '我觉得不可以', '他是不是的', '那个时候可以', 'yes but later']);
check('no to an offer', rule('return closeOffer();'), ['No.', '不用了', '不要。'], ['你要不要', '我说过不要']);
check('done teaching', rule('const DONE_TEACHING'), ['I’m done'.replace('’', "'"), 'done teaching.', '好了。', '教完了', '就这样'], ['先点这个，选好了', '等它加载好了再点', '这一步完成了之后点下一步', 'when it is done click save']);
check('start the lesson', rule("l.stage === 'ready') return"), ['Start.', 'ok', '开始', '好的'], ['还没开始', '这个不好', '等我准备好']);
check('skip a question', rule('l.answers.push('), ['skip', '跳过', '不知道。'], ['他不知道为什么', '不要跳过']);
check('it looks right', rule('return lessonDone();'), ['Yes', '对', '没错。', '可以'], ['第二步不对', '这样不可以']);
check('try it', rule('return lessonTry();'), ['Try it', '试试'], ['我想自己先试试']);
check('what people say while playing', rule('const HANDS'), ['rock paper scissors', '石头剪刀布', '耶！'], ['换一个简单一点的游戏', 'change the music']);
check('a plain correction', rule('const CORRECTS'), ['Actually, just write pineapple', '等一下，改成两个'], ['我们等一下去改衣服', 'he actually made it']);
const reader = read('app/read.js'), from = reader.indexOf('  const SAY = ['), to = reader.indexOf('  async function understand(');
const saying = p => eval('(() => { let paused = ' + p + ';' + reader.slice(from, to) + 'return command; })()');
const table = (name, p, cases) => { const c = saying(p), bad = cases.filter(([w, want]) => c(w) !== want).map(([w]) => [w, c(w)]); results.push(!bad.length); print((bad.length ? 'FAIL ' : 'PASS ') + name + (bad.length ? ' ' + JSON.stringify(bad) : '')); };
table('turning pages by voice', false, [['下一页', 'next'], ['Next page please', 'next'], ['先别翻页', null], ['don’t turn the page yet', null], ['不要翻页', null], ['Is this the last page?', null], ['上一页', 'back'], ['再讲一遍', 'again'], ['等一下', 'pause'], ['Wait.', 'pause'], ['Wait, that is a doggy!', null], ['不读了', 'close']]);
table('a paused story goes on by voice', true, [['继续', 'resume'], ['keep going', 'resume'], ['等一下', null], ['不听了', 'close'], ['it is a doggy', null]]);
const stopEn = eval(src.slice(src.indexOf("const DOING"), src.indexOf("const STOP_ZH")).replace(/const /g, 'var ') + 'STOP_EN');
check('stop is the whole sentence', stopEn, ['Stop.', 'ok stop', 'stop it now', 'please stop typing'], ['把这首歌stop', 'stop是什么意思', 'stop the music at two', 'nonstop']);
const tr = eval('(() => { let lang = "zh";' + src.slice(src.indexOf('  const ZH = {'), src.indexOf('  const baseText = text;')) + 'return tr; })()');
const english = [...src.matchAll(/(?:text|ask|say)\('([^']{4,})'(?:, '([^']{4,})')?/g)].flatMap(m => [m[1], m[2]]).filter(t => t && / /.test(t) && /[a-z]{3}/.test(t) && !/[ “]$/.test(t) && !/[\u3400-\u9fff]/.test(t))        // not the first half of a line with a name in it;
const left = [...new Set(english)].filter(t => tr(t) === t);
results.push(!left.length); print((left.length ? 'FAIL ' : 'PASS ') + 'every line on the panel has a Chinese version (' + new Set(english).size + ')' + (left.length ? ' ' + JSON.stringify(left) : ''));
const zhCases = [['Opening it in Logic at 70 BPM…', '正在用 Logic 打开，70 BPM…'], ['Allow Microphone', '允许麦克风'], ['Microphone allowed', '麦克风已允许'], ['3 notes and a summary.', '3 条笔记和一份总结。'], ["Notes didn't open.", '备忘录没有打开。']];
const wrongZh = zhCases.filter(([t, want]) => tr(t) !== want).map(([t]) => [t, tr(t)]);
results.push(!wrongZh.length); print((wrongZh.length ? 'FAIL ' : 'PASS ') + 'names and numbers are translated too' + (wrongZh.length ? ' ' + JSON.stringify(wrongZh) : ''));
print(results.filter(Boolean).length + ' of ' + results.length + ' passed');

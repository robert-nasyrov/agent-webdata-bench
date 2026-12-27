// Exercise the two generated browser scripts in load order, without a network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const read = name => fs.readFileSync(path.join(__dirname, '..', 'site', name), 'utf8');
const metrica = read('metrica.js');
const measure = read('measure.js');
const tagId = 123456789;
const base = 'https://robert-nasyrov.github.io/agent-webdata-bench/';
const choiceKey = 'awb:metrics-choice-v1';
const kit = 'offline-extraction-kit';
const kitUrl = 'https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily?utm_source=bench&utm_content=private';

function visit({choice, privacy = {}, storageBlocked = false, site = base, debug = '',
                report = 'test-report', id = String(tagId)} = {}) {
  const loads = [], history = [], listeners = {}, controls = {};
  const records = new Map([[choiceKey, choice]]);
  const blocked = () => { throw new Error('Storage disabled'); };
  const localStorage = storageBlocked ? {getItem: blocked, setItem: blocked} : {
    getItem: key => records.get(key), setItem: (key, value) => records.set(key, value)
  };
  const sessionStorage = storageBlocked ? localStorage : {getItem: () => null, setItem() {}};
  for (const key of ['awb-privacy', 'awb-choice', 'awb-allow', 'awb-decline']) {
    controls[key] = {
      hidden: true, focus() {},
      addEventListener(name, fn) { this[name] = fn; }
    };
  }
  const location = new URL(site + 'test-report/?utm_source=devto&email=secret@hidden.org' + debug + '#private');
  const document = {
    referrer: 'https://dev.to/path?private=hidden', title: 'Example',
    currentScript: {dataset: {metrica: id, report}},
    getElementById: key => controls[key], querySelector: () => null,
    createElement: () => ({}), head: {appendChild: script => loads.push(script)},
    addEventListener: (name, fn) => { listeners[name] = fn; }
  };
  const window = {ym: (...args) => history.push(args)};
  const ctx = vm.createContext({window, document, navigator: privacy, URL, location,
                                localStorage, sessionStorage});
  vm.runInContext(metrica, ctx, {filename: 'metrica.js'});
  document.currentScript = {dataset: {report}};
  vm.runInContext(measure, ctx, {filename: 'measure.js'});
  document.currentScript = null;
  const click = (provider, href, product) => listeners.click({
    type: 'click', button: 0,
    target: {closest: () => Object.assign(new URL(href), {dataset: {provider, product}})}
  });
  const methods = () => history.map(call => call[1]);
  const goals = () => history.filter(call => call[1] === 'reachGoal');
  return {controls, loads, history, records, window, click, methods, goals};
}

test('first visit and decline do not load the tag, revocation stops events', () => {
  const {controls, loads, methods, records, click} = visit();
  assert.equal(controls['awb-choice'].hidden, false);
  click('firecrawl', 'https://firecrawl.link/test');
  controls['awb-decline'].click();
  assert.equal(records.get(choiceKey), 'decline');
  assert.equal(loads.length, 0);
  assert.deepEqual(methods(), []);
  controls['awb-privacy'].click();
  controls['awb-allow'].click();
  assert.equal(records.get(choiceKey), 'allow');
  assert.equal(loads.length, 1);
  assert.deepEqual(methods(), ['init', 'hit']);
  controls['awb-privacy'].click();
  controls['awb-decline'].click();
  click('firecrawl', 'https://firecrawl.link/test');
  assert.deepEqual(methods(), ['init', 'hit', 'destruct']);
  assert.equal(records.get(choiceKey), 'decline');
});

test('repeated consent on one page never duplicates the script, init or page view', () => {
  for (const choice of [undefined, 'allow']) {
    const {controls, loads, history, methods} = visit({choice});
    if (!choice) controls['awb-allow'].click();
    controls['awb-privacy'].click();
    controls['awb-allow'].click();
    controls['awb-allow'].click();
    assert.equal(loads.length, 1);
    assert.deepEqual(methods(), ['init', 'hit']);
    assert.ok(history.every(call => call[0] === tagId));
    assert.equal(history[0][2].defer, true);
  }
});

test('blocked storage requires a fresh choice and does not prevent in-page opt-out', () => {
  const {controls, methods, loads, click} = visit({storageBlocked: true, choice: 'allow'});
  assert.equal(loads.length, 0);
  assert.equal(controls['awb-choice'].hidden, false);
  controls['awb-allow'].click();
  assert.deepEqual(methods(), ['init', 'hit']);
  controls['awb-privacy'].click();
  controls['awb-decline'].click();
  click('jina', 'https://jina.ai/reader/');
  assert.deepEqual(methods(), ['init', 'hit', 'destruct']);
});

test('clean page and referral, disabled recording, download and confirmed signup only', () => {
  const {history, goals, click, window} = visit({choice: 'allow'});
  for (const key of ['webvisor', 'clickmap', 'trackLinks', 'ecommerce']) {
    assert.equal(history[0][2][key], false);
  }
  assert.equal(history[1][2], base + 'test-report/');
  assert.equal(history[1][3].referer, 'https://dev.to/');
  assert.equal(history[1][3].params.source, 'devto');
  click('', base + 'data/attempts.csv');
  window.awbSend({event: 'signup_unconfirmed', via: 'devto'});
  window.awbSend({event: 'signup_accepted', via: 'devto', email: 'secret@hidden.org'});
  assert.deepEqual(goals().map(call => call[2]), ['dataset_download', 'signup_accepted']);
  assert.equal(goals()[0][3].format, 'csv');
  assert.doesNotMatch(JSON.stringify(history), /secret|@hidden|private|utm_source|signup_unconfirmed/);
});

test('only partner destinations generate the extra affiliate goal', () => {
  const {history, goals, click} = visit({choice: 'allow'});
  click('firecrawl', 'https://firecrawl.link/test');
  click('jina', 'https://jina.ai/reader/');
  click('scraperapi', 'https://www.scraperapi.com/pricing?fp_ref=private');
  click('firecrawl', 'https://www.firecrawl.dev/pricing');
  assert.deepEqual(goals().map(([, , action, p]) => [action, p.service, p.link_type]), [
    ['provider_click', 'firecrawl', 'affiliate'],
    ['affiliate_click', 'firecrawl', 'affiliate'],
    ['provider_click', 'jina', 'direct'],
    ['provider_click', 'scraperapi', 'affiliate'],
    ['affiliate_click', 'scraperapi', 'affiliate'],
    ['provider_click', 'firecrawl', 'direct']
  ]);
  assert.doesNotMatch(JSON.stringify(history), /firecrawl\.link|scraperapi\.com|fp_ref|private/);
});

test('only consented Gumroad clicks send the fixed product goal and sanitized context', () => {
  const {controls, history, methods, click, window} = visit();
  click('', kitUrl, kit);
  assert.deepEqual(methods(), []);
  controls['awb-allow'].click();
  click('', kitUrl, kit);
  window.awbSend({event:'gumroad_click', product:'secret@hidden.org'});
  const params = {report:'test-report', source:'devto', traffic:'visitor', product:kit};
  assert.deepEqual(methods(), ['init', 'hit', 'params', 'reachGoal']);
  assert.deepEqual({...history[2][2]}, {action:'gumroad_click', ...params});
  assert.equal(history[3][2], 'gumroad_click');
  assert.deepEqual({...history[3][3]}, params);
  controls['awb-privacy'].click();
  controls['awb-decline'].click();
  click('', kitUrl, kit);
  assert.deepEqual(methods(), ['init', 'hit', 'params', 'reachGoal', 'destruct']);
  assert.doesNotMatch(JSON.stringify(history), /gumroad\.com|secret|private|utm_/);
});

test('diagnostic hits are separated from visitors and never generate conversions', () => {
  for (const debug of ['&_ym_debug=2', '&awb_check=1', '&_ym_status-check=test']) {
    const {history, click, goals} = visit({choice:'allow', debug});
    click('firecrawl','https://firecrawl.link/test');
    click('', kitUrl, kit);
    assert.equal(history[1][3].params.traffic,'installation_check');
    assert.equal(goals().length,0);
    assert.doesNotMatch(JSON.stringify(history),/secret|@hidden|private|utm_source|awb_check|_ym_debug/);
  }
});

test('privacy signals, decline, invalid tag and unrelated pages prevent loading', () => {
  for (const options of [
    {choice: 'decline'}, {privacy: {globalPrivacyControl: true}}, {privacy: {doNotTrack: '1'}},
    {id: ''}, {id: 'invalid'}, {id: '-1'}, {report: 'different-report'},
    {site: 'https://robert-nasyrov.github.io/another-project/'},
    {site: 'https://example.org/agent-webdata-bench/'}
  ]) {
    const {history, loads, click} = visit({choice: 'allow', ...options});
    click('firecrawl', 'https://firecrawl.link/test');
    click('', kitUrl, kit);
    assert.equal(history.length, 0);
    assert.equal(loads.length, 0);
  }
});

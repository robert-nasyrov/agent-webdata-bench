const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../site/measure.js'), 'utf8');

function visit(options = {}) {
  const listeners = {};
  const button = {}, status = {}, resets = [];
  const form = {action: 'https://formspree.io/f/example', style: {}, checkValidity: () => options.valid !== false,
    querySelector: () => button, addEventListener: (k, cb) => { listeners[k] = cb; },
    reset: () => resets.push(true)};
  const document = {referrer: options.referrer || '', currentScript:{dataset:{report: options.report}}, addEventListener: form.addEventListener,
    querySelector: () => options.noForm ? null : form, getElementById: () => status};
  const location = new URL('https://robert-nasyrov.github.io/agent-webdata-bench/' + (options.extra || ''));
  const window = {fetch: options.send || (() => {throw Error('unexpected POST')})};
  vm.runInNewContext(script, {window, URL, document, location, FormData: class {}, AbortController,
    fetch: window.fetch, setTimeout, clearTimeout, sessionStorage: new Map()});
  return {listeners, events: window.dataLayer, button, form, status, resets};
}
const click = (provider, href, button = 0, product) => ({
  type: button === 0 ? 'click' : 'auxclick', button,
  target: {closest: () => Object.assign(new URL(href), {dataset: {provider, product}})}
});
const submit = {preventDefault() {}};
test('report names and referral channels never include free-form user inputs', () => {
  const one = visit({report:'http-200-extraction-failures',extra:'http-200-extraction-failures/?email=user@example.com',
                     referrer:'https://dev.to/example/private?q=secret'});
  assert.equal(one.events[0].page,'http-200-extraction-failures');
  assert.equal(one.events[0].via,'devto');
  const two = visit({report:'test@example.org',extra:'email@example.com/?utm_source=unknown',
                     referrer:'https://news.ycombinator.com/item?id=1'});
  assert.equal(two.events[0].page,'home');
  assert.equal(two.events[0].via,'hn');
  assert.doesNotMatch(JSON.stringify([one.events,two.events]),/secret|example|@|[?=]/);
});
test('one page view, middle click and normal clicks, with no raw URL or email', () => {
  const {listeners:l, events} = visit({noForm:true, extra:'firecrawl-vs-jina/?utm_source=github&email=secret@example.org'});
  l.click(click('firecrawl', 'https://firecrawl.link/example'));
  l.auxclick(click('scraperapi', 'https://www.scraperapi.com/pricing?fp_ref=test', 1));
  l.auxclick(click('scraperapi', 'https://www.scraperapi.com/pricing?fp_ref=test', 2));
  l.click(click('jina', 'https://jina.ai/reader/'));
  l.click(click('', 'https://robert-nasyrov.github.io/agent-webdata-bench/data/attempts.csv'));
  assert.deepEqual(Array.from(events, e=>e.event), ['benchmark_view','provider_click','provider_click','provider_click','dataset_download']);
  assert.equal(events[0].via,'github');
  assert.equal(events[0].page,'firecrawl-vs-jina');
  assert.equal(events[1].offer,'affiliate');
  assert.equal(events[2].offer,'affiliate');
  assert.equal(events[3].offer,'direct');
  assert.doesNotMatch(JSON.stringify(events), /fp_ref|secret|example|@|https:/);
});
test('only ordinary and middle clicks on the marked Gumroad kit count as product clicks', () => {
  const product = 'offline-extraction-kit';
  const href = 'https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily?utm_source=bench&utm_content=private';
  const {listeners:l, events} = visit({noForm:true, extra:'firecrawl-vs-tavily/?utm_source=github'});
  l.click(click('', href, 0, product));
  l.auxclick(click('firecrawl', href, 1, product));
  l.auxclick(click('', href, 2, product));
  l.click({...click('', href, 0, product), defaultPrevented:true});
  l.click(click('', href));
  l.click(click('', href, 0, 'other-product'));
  for (const wrong of ['http://nasyrov1.gumroad.com', 'https://nasyrov1.gumroad.com.example.org',
                        'https://nasyrov1.gumroad.com:8443']) {
    l.click(click('', href.replace('https://nasyrov1.gumroad.com', wrong), 0, product));
  }
  l.click(click('', href.replace('tavily', 'tavily-other'), 0, product));
  const expected = {event:'gumroad_click', page:'firecrawl-vs-tavily', via:'github', product};
  assert.deepEqual(Array.from(events.slice(1), e => ({...e})), [expected, expected]);
});
test('successful submission is counted only once', async () => {
  let count = 0;
  const {listeners:l, events, form} = visit({send:async () => {count++;return {ok:true,json:async()=>({ok:true})}}});
  await Promise.all([l.submit(submit),l.submit(submit)]);
  assert.equal(count,1);
  assert.equal(events.at(-1).event,'signup_accepted');
  assert.equal(form.hidden,true);
});
test('invalid input, failed response and retry', async () => {
  const invalid = visit({valid:false});
  await invalid.listeners.submit(submit);
  assert.equal(invalid.events.length,1);
  let tries = 0;
  const {listeners:l, events, button} = visit({send:async () => ({ok:true,json:async()=>({ok:++tries===2})})});
  await l.submit(submit);
  assert.equal(events.at(-1).event, 'signup_unconfirmed');
  assert.equal(button.disabled,false);
  await l.submit(submit);
  assert.equal(events.at(-1).event, 'signup_accepted');
});

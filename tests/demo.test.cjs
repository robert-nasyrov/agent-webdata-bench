const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../site/demo.js'), 'utf8');

function visit(saved = {}) {
  const elements = {};
  for (const id of ['left', 'right', 'phrase', 'compare', 'clear', 'example',
                    'left-result', 'right-result', 'status']) {
    elements[id] = {
      value: saved[id] ?? '', textContent: '', dataset: {},
      addEventListener(type, handler) { this[type] = handler; },
      focus() { this.focused = true; },
      set innerHTML(_) { assert.fail('Do not interpret saved text as HTML'); }
    };
  }
  const document = {getElementById: id => id === 'demo' ? {} : elements[id.slice(5)]};
  vm.runInNewContext(script, {document}, {filename: 'demo.js'});
  const states = () => ['left-result', 'right-result'].map(id => elements[id].dataset.state);
  return {...elements, states};
}

test('the fictional example is clearly labelled on first load and after resetting', () => {
  const page = visit();
  function checkExample() {
    assert.equal(page.phrase.value, 'Retry after 30 seconds');
    assert.deepEqual(page.states(), ['pass', 'miss']);
    assert.equal(page['left-result'].textContent, 'Found');
    assert.equal(page['right-result'].textContent, 'Missing');
    assert.match(page.status.textContent, /Fictional example, excluded from the benchmark/);
  }
  checkExample();
  page.clear.click();
  assert.deepEqual([page.left.value, page.right.value, page.phrase.value], ['', '', '']);
  assert.deepEqual(page.states(), ['empty', 'empty']);
  assert.ok(page.left.focused);
  page.example.click();
  checkExample();
});

test('restored values are preserved and partial inputs cannot pass', () => {
  for (const field of ['left', 'right', 'phrase']) {
    const page = visit({[field]: 'restored'});
    assert.equal(page[field].value, 'restored');
    assert.deepEqual(page.states(), ['empty', 'empty']);
  }
  const page = visit({left: '   ', right: 'saved', phrase: 'saved'});
  assert.match(page.status.textContent, /both services/);
  page.phrase.value = '\t \n';
  page.compare.click();
  assert.match(page.status.textContent, /Enter a phrase/);
  assert.deepEqual(page.states(), ['empty', 'empty']);
});

test('matching ignores case and repeated whitespace but treats punctuation literally', () => {
  const page = visit({left: 'A+B   [V2]', right: 'Prefix a+b\n\t[v2] suffix', phrase: ' a+B [v2] '});
  assert.deepEqual(page.states(), ['pass', 'pass']);
  assert.match(page.status.textContent, /^Both texts/);
  page.left.value = 'aaab v';
  page.left.input();
  assert.deepEqual(page.states(), ['empty', 'empty']);
  page.phrase.keydown({key: 'Enter', isComposing: true});
  assert.deepEqual(page.states(), ['empty', 'empty']);
  page.phrase.keydown({key: 'Enter'});
  assert.deepEqual(page.states(), ['miss', 'pass']);
  assert.match(page.status.textContent, /Only the Tavily text/);
  page.right.value = 'different';
  page.right.input();
  assert.deepEqual(page.states(), ['empty', 'empty']);
  page.compare.click();
  assert.deepEqual(page.states(), ['miss', 'miss']);
  assert.match(page.status.textContent, /Neither text/);
});

test('edits clear both verdicts and output never echoes pasted text', () => {
  const secret = '<script>personal@example.org</script>';
  const page = visit({left: secret, right: 'other', phrase: 'example'});
  page.phrase.value = secret;
  page.phrase.input();
  assert.deepEqual(page.states(), ['empty', 'empty']);
  page.compare.click();
  assert.deepEqual(page.states(), ['pass', 'miss']);
  for (const id of ['status', 'left-result', 'right-result']) {
    assert.doesNotMatch(page[id].textContent, /script|personal|@/);
  }
});

test('limits are inclusive and oversized input cannot produce a misleading result', () => {
  const valid = {left: 'a'.repeat(100000), right: 'a'.repeat(100000), phrase: 'a'.repeat(200)};
  assert.deepEqual(visit(valid).states(), ['pass', 'pass']);
  for (const field of Object.keys(valid)) {
    const page = visit({...valid, [field]: valid[field] + 'a'});
    assert.deepEqual(page.states(), ['empty', 'empty']);
    assert.match(page.status.textContent, /100,000/);
  }
});

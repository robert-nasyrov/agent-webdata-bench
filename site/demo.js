(() => {
  'use strict';
  if (!document.getElementById('demo')) return;
  const get = id => document.getElementById('demo-' + id);
  const left = get('left'), right = get('right'), phrase = get('phrase');
  const status = get('status');
  const example = {
    left: 'Example SDK\nRate limits\nRetry after 30 seconds if the server returns HTTP 429.',
    right: 'Example SDK\nRate limits\nA busy server returns HTTP 429.',
    phrase: 'Retry after 30 seconds'
  };
  const normalize = value => value.trim().replace(/\s+/gu, ' ').toLowerCase();

  function result(side, state) {
    const output = get(side + '-result');
    output.dataset.state = state;
    output.textContent = {pass: 'Found', miss: 'Missing', empty: 'Unchecked'}[state];
  }
  function reset(message) {
    result('left', 'empty');
    result('right', 'empty');
    if (status.textContent !== message) status.textContent = message;
  }
  function compare() {
    if (left.value.length > 100000 || right.value.length > 100000 || phrase.value.length > 200) {
      return reset('Use up to 100,000 characters per text and 200 characters for the phrase.');
    }
    const a = normalize(left.value), b = normalize(right.value), needle = normalize(phrase.value);
    if (!needle) return reset('Enter a phrase to look for in both texts.');
    if (!a || !b) return reset('Paste saved text from both services to compare them.');
    const foundLeft = a.includes(needle), foundRight = b.includes(needle);
    result('left', foundLeft ? 'pass' : 'miss');
    result('right', foundRight ? 'pass' : 'miss');
    const isExample = left.value === example.left && right.value === example.right;
    const note = isExample ? 'Fictional example, excluded from the benchmark. ' : '';
    const summary = foundLeft && foundRight ? 'Both texts contain the phrase.'
      : foundLeft ? 'Only the Firecrawl text contains the phrase.'
      : foundRight ? 'Only the Tavily text contains the phrase.'
      : 'Neither text contains the phrase.';
    status.textContent = note + summary;
  }
  function loadExample() {
    left.value = example.left;
    right.value = example.right;
    phrase.value = example.phrase;
    compare();
  }

  get('example').addEventListener('click', loadExample);
  get('compare').addEventListener('click', compare);
  get('clear').addEventListener('click', () => {
    left.value = right.value = phrase.value = '';
    reset('Paste two saved texts and enter a phrase, or load the example.');
    left.focus();
  });
  const inputs = [left, right, phrase];
  for (const input of inputs) {
    input.addEventListener('input', () => reset('Compare again to check your changes.'));
  }
  phrase.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) compare();
  });
  if (inputs.some(input => input.value)) compare();
  else loadExample();
})();

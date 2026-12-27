(() => {
  'use strict';
  const base = '/agent-webdata-bench/';
  const path = location.pathname.replace(/index\.html$/, '');
  const segment = path.slice(base.length).replace(/\/$/, '');
  const declared = document.currentScript?.dataset?.report;
  const page = declared && /^[a-z0-9-]{1,64}$/.test(declared) ? declared :
    /^firecrawl-vs-(jina|exa|scraperapi|tavily)$/.test(segment) ? segment : 'home';
  const providers = new Set(['firecrawl', 'scraperapi', 'jina', 'exa', 'tavily']);
  const destinations = new Set(['firecrawl.link', 'www.scraperapi.com']);
  const source = () => {
    const tag = new URL(location.href).searchParams.get('utm_source') || '';
    const ref = document.referrer ? new URL(document.referrer).hostname : '';
    if (/^(github|reddit|devto|newsletter|hn|linkedin|bluesky|x|vendor|n8n)$/i.test(tag)) return tag.toLowerCase();
    if (!ref) return 'direct';
    if (ref === location.hostname) return 'internal';
    const match = /(?:^|\.)(github|reddit|google|bing|yahoo|duckduckgo|yandex|perplexity|chatgpt|claude|dev|linkedin|news\.ycombinator)\.[a-z.]+$/i.exec(ref);
    if (!match) return 'other';
    return ({'news.ycombinator':'hn', dev:'devto'})[match[1]] || match[1].toLowerCase();
  };
  let via = 'direct';
  try {
    via = source();
    if (via === 'internal' && localStorage.getItem('awb:metrics-choice-v1') === 'allow') {
      via = sessionStorage.getItem('awb:source') || via;
    }
    if (!/^(github|reddit|devto|newsletter|hn|linkedin|bluesky|x|vendor|n8n|direct|internal|google|bing|yahoo|duckduckgo|yandex|perplexity|chatgpt|claude|other)$/.test(via)) via = 'other';
  } catch { /* Storage may be blocked. */ }
  const report = (event, detail = {}) => {
    const data = {event, page, via, ...detail};
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push(data);
    try {
      if (typeof window.awbSend === 'function') window.awbSend(data);
    } catch { /* A failed analytics request must not interrupt a subscription. */ }
  };
  report('benchmark_view');
  function outbound(event) {
    if (event.defaultPrevented || (event.type === 'auxclick' && event.button !== 1)) return;
    const link = event.target.closest('a[href]');
    if (!link) return;
    const product = link.dataset.product;
    if (product === 'offline-extraction-kit') {
      if (link.origin === 'https://nasyrov1.gumroad.com' && link.pathname === '/l/firecrawl-vs-tavily') {
        report('gumroad_click', {product});
      }
      return;
    }
    const provider = link.dataset.provider;
    if (providers.has(provider)) {
      const offer = destinations.has(link.hostname) ? 'affiliate' : 'direct';
      report('provider_click', {provider, offer});
    } else if (link.hostname === location.hostname && /\/data\/(summary\.json|attempts\.csv)$/.test(link.pathname)) {
      report('dataset_download', {file: link.pathname.endsWith('.csv') ? 'csv' : 'json'});
    }
  }
  document.addEventListener('click', outbound);
  document.addEventListener('auxclick', outbound);
  const form = document.querySelector('form[action^="https://formspree.io/f/"]');
  if (!form || !window.fetch) return;
  const status = document.getElementById('signup-status');
  const button = form.querySelector('button[type=submit]');
  let pending = false;
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (pending || !form.checkValidity()) return;
    pending = true;
    button.disabled = true;
    status.textContent = 'Sending…';
    report('signup_attempt');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const res = await fetch(form.action, {
        method:'POST', headers:{Accept:'application/json'}, body:new FormData(form),
        signal:controller.signal, credentials:'omit', referrerPolicy:'origin'
      });
      const reply = await res.json();
      if (!res.ok || reply.ok !== true || reply.errors?.length) throw new Error('Not confirmed');
      status.textContent = 'Thanks! We received your request for updates.';
      report('signup_accepted');
      form.reset();
      form.hidden = true;
      form.style.display = 'none';
    } catch {
      status.textContent = 'We could not confirm your request. Please try again later.';
      report('signup_unconfirmed');
      pending = false;
      button.disabled = false;
    } finally {
      clearTimeout(timer);
    }
  });
})();

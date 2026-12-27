// Load only on this project and only after an explicit opt-in.
// The tag number is supplied by the project's verified Metrica installation.
(() => {
  'use strict';
  const tag = document.currentScript;
  const id = Number(tag?.dataset.metrica);
  const page = tag?.dataset.report;
  const directory = '/agent-webdata-bench/';
  const expected = directory + (page === 'home' ? '' : page + '/');
  if (location.origin !== 'https://robert-nasyrov.github.io' ||
      !Number.isSafeInteger(id) || id <= 0 || !/^[a-z0-9-]{1,64}$/.test(page || '') ||
      location.pathname.replace(/index\.html$/, '') !== expected) return;
  const url = location.origin + expected;
  const debug = new URL(location.href).searchParams;
  const diagnostic = debug.get('_ym_debug') === '2' || debug.has('_ym_status-check') ||
                     debug.get('awb_check') === '1';
  const key = 'awb:metrics-choice-v1';
  const privacy = document.getElementById('awb-privacy');
  const panel = document.getElementById('awb-choice');
  const yes = document.getElementById('awb-allow');
  const no = document.getElementById('awb-decline');
  if (!privacy || !panel || !yes || !no) return;
  let on = false;
  let previous = '';
  let loaded = false;
  let initial;
  let hitSent = false;
  let source;
  const context = () => ({report:page, source, traffic:diagnostic ? 'installation_check' : 'visitor'});
  try { previous = localStorage.getItem(key); } catch {}
  const excluded = navigator.globalPrivacyControl === true || navigator.doNotTrack === '1';
  const safeRef = () => {
    try {
      const ref = new URL(document.referrer);
      return ['https:', 'http:'].includes(ref.protocol) ? ref.origin + '/' : '';
    } catch { return ''; }
  };
  const goal = (action, params) => {
    window.ym(id, 'params', {action, ...params});
    window.ym(id, 'reachGoal', action, params);
  };
  function send(event) {
    if (event.event === 'benchmark_view') {
      initial = event;
      if (on && !hitSent) {
        source = diagnostic ? 'installation_check' : event.via;
        if (!diagnostic) {
          try { sessionStorage.setItem('awb:source',source); } catch {}
        }
        window.ym(id, 'hit', url, {referer:safeRef(), title:document.title, params:context()});
        hitSent = true;
      }
      return;
    }
    if (!on || diagnostic || !hitSent) return;
    const labels = context();
    if (event.event === 'provider_click') {
      const params = {...labels, service:event.provider, link_type:event.offer};
      goal('provider_click', params);
      if (event.offer === 'affiliate') window.ym(id, 'reachGoal', 'affiliate_click', params);
    } else if (event.event === 'gumroad_click' && event.product === 'offline-extraction-kit') {
      goal('gumroad_click', {...labels, product:'offline-extraction-kit'});
    } else if (event.event === 'signup_accepted') {
      goal('signup_accepted', labels);
    } else if (event.event === 'dataset_download') {
      goal('dataset_download', {...labels, format:event.file});
    }
  }
  window.awbSend = send;
  const start = () => {
    if (on || excluded) return;
    if (!loaded) {
      window.ym = window.ym || function () { (window.ym.a = window.ym.a || []).push(arguments); };
      window.ym.l = Date.now();
      const script = document.createElement('script');
      script.async = true;
      script.referrerPolicy = 'origin';
      script.src = 'https://mc.yandex.ru/metrika/tag.js?id=' + id;
      document.head.appendChild(script);
      loaded = true;
    }
    window.ym(id, 'init', {defer:true, url, referrer:safeRef(), webvisor:false, clickmap:false, trackLinks:false,
                            trackHash:false, ecommerce:false, sendTitle:false,
                            accurateTrackBounce:false, childIframe:false});
    on = true;
    if (initial) send(initial);
  };
  const stop = () => {
    try { sessionStorage.removeItem('awb:source'); } catch {}
    if (on) { on = false; window.ym(id,'destruct'); }
  };
  const choose = (choice) => {
    panel.hidden = true;
    try { localStorage.setItem(key,choice); } catch {}
    if (choice === 'allow') start();
    else stop();
  };
  if (excluded) return;
  privacy.hidden = false;
  privacy.addEventListener('click', () => {
    panel.hidden = !panel.hidden;
    if (!panel.hidden) no.focus();
  });
  yes.addEventListener('click', () => choose('allow'));
  no.addEventListener('click', () => choose('decline'));
  window.addEventListener?.('storage', e => {
    if (e.key === key && e.newValue !== 'allow') {
      stop();
      panel.hidden = e.newValue === 'decline';
    }
  });
  if (previous === 'allow') start();
  else if (previous !== 'decline') panel.hidden = false;
})();

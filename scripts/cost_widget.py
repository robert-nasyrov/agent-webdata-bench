"""Render the v1 cost comparison without a network request or third-party scripts."""

from __future__ import annotations

from decimal import Decimal


def render_cost_widget(summary: dict) -> str:
    """Estimate usage at the published v1 rates, including Firecrawl's billed misses."""
    names = {
        "jina": "Jina Reader",
        "firecrawl": "Firecrawl",
        "exa": "Exa Contents",
        "tavily": "Tavily Extract",
        "scraperapi": "ScraperAPI",
    }
    providers = summary["providers"]
    # The adjustment and explanatory notes below only apply to this frozen run.
    if (not summary.get("generated_at", "").startswith("2026-12-25")
            or set(providers) != set(names)
            or providers["firecrawl"]["successes"] != 91
            or providers["scraperapi"]["attempts"] != 35):
        return ""
    rates = {
        pid: Decimal(str(providers[pid]["effective_cost_per_1k_success_usd"]))
        for pid in names
    }
    rates["firecrawl"] = Decimal("1.41")
    maximum = max(rates.values())
    rows = []
    for pid, rate in sorted(rates.items(), key=lambda item: item[1]):
        rows.append(f"""
        <div class="cw-row" role="listitem" data-rate="{rate}">
          <div>{names[pid]}<small>${rate:.3f} per 1,000</small></div>
          <div class="cw-track" aria-hidden="true"><div style="width:{100 * rate / maximum:.2f}%"></div></div>
          <strong>${rate * 10:,.2f}</strong>
        </div>""")
    return """
    <section id="cost-calculator" aria-labelledby="cw-heading">
      <style>
        #cost-calculator .cw-inputs, #cost-calculator .cw-row {
          display:grid; align-items:center; gap:12px 20px;
          grid-template-columns: minmax(132px, 1fr) minmax(80px, 3fr) minmax(115px, 1fr);
        }
        #cost-calculator .cw-inputs { grid-template-columns: 152px minmax(0, 1fr); margin:8px 0 20px; }
        #cost-calculator input { width:100%; min-width:0; accent-color:var(--accent); margin:0; height:44px; }
        #cost-calculator input[type=number] {
          color:var(--text); background:var(--bg); border:1px solid var(--line);
          border-radius:8px; padding:0 10px; font:inherit; font-size:16px; color-scheme:dark;
        }
        #cost-calculator input:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
        #cost-calculator .cw-row { padding:10px 0; font-size:14px; border-top:1px solid var(--line); }
        #cost-calculator strong { text-align:right; font-size:16px; font-variant-numeric:tabular-nums; }
        #cost-calculator small { display:block; color:var(--muted); font-size:12px; }
        #cost-calculator .cw-track { height:8px; border-radius:4px; background:var(--line); }
        #cost-calculator .cw-track div { height:100%; background:var(--accent); border-radius:inherit; }
        #cost-calculator .cw-notes { margin:14px 0 0; color:var(--muted); font-size:13px; }
        #cost-calculator .cw-notes summary { cursor:pointer; color:var(--text); }
        #cost-calculator .cw-notes p { margin:8px 0; }
        #cw-error { color:var(--warn); font-size:14px; margin:0 0 12px; }
        @media (max-width:580px) {
          #cost-calculator .cw-inputs { grid-template-columns:1fr; gap:4px; }
          #cost-calculator .cw-row { grid-template-columns:1fr auto; gap:7px; }
          #cost-calculator .cw-track { grid-column:1 / -1; grid-row:2; }
        }
      </style>
      <h2 id="cw-heading">Monthly extraction cost calculator</h2>
      <div class="box">
        <label for="cw-pages">Successful pages per month</label>
        <small id="cw-help">Enter a whole number from 1 to 1,000,000 or move the slider.</small>
        <div class="cw-inputs">
          <input id="cw-pages" type="number" min="1" max="1000000" step="1"
                 value="10000" inputmode="numeric" required aria-describedby="cw-help cw-error">
          <input id="cw-slider" type="range" min="0" max="600" value="400"
                 aria-label="Successful pages per month, logarithmic scale" aria-valuetext="10,000 pages">
        </div>
        <p id="cw-error" role="alert" hidden>Choose a whole number from 1 to 1,000,000.</p>
        <div id="cw-results" aria-live="polite" aria-atomic="true">
          <h3 id="cw-caption">Estimated cost for 10,000 pages in USD</h3>
          <div role="list" aria-labelledby="cw-caption">""" + "".join(rows) + """
          </div>
        </div>
        <p class="cw-notes">These estimates use the December 25, 2026 test mix. Plan minimums,
          free credits, volume discounts and taxes can change your bill.</p>
        <details class="cw-notes">
          <summary>How the estimates work</summary>
          <p>Monthly cost equals the number of successful pages times the v1 rate per 1,000
             successes divided by 1,000. The rates already account for the benchmark’s billing
             assumptions. Exa and Tavily assume every attempt incurs a charge.</p>
          <p>Firecrawl used an estimated 101 credits for 91 successes, including ten paid responses
             missing required content. This raises the nominal $1.27 rate to about $1.41 per 1,000 successes.</p>
          <p>Jina Reader charges by token. Our estimate uses a median of 5,678 tokens per
             successful response. Longer pages can cost more. ScraperAPI covers a single round
             of 35 requests with rendering enabled because the trial credits ran out.</p>
        </details>
      </div>
      <script>
        (() => {
          const pages = document.getElementById('cw-pages');
          const slider = document.getElementById('cw-slider');
          const results = document.getElementById('cw-results');
          const caption = document.getElementById('cw-caption');
          const error = document.getElementById('cw-error');
          const money = new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'});
          function update(source) {
            const valid = pages.validity.valid;
            pages.setAttribute('aria-invalid', String(!valid));
            results.hidden = !valid;
            error.hidden = valid;
            if (!valid) return;
            const count = pages.valueAsNumber;
            const label = count.toLocaleString('en-US') + (count === 1 ? ' page' : ' pages');
            if (source !== slider) slider.value = Math.round(100 * Math.log10(count));
            slider.setAttribute('aria-valuetext', label);
            caption.textContent = 'Estimated cost for ' + label + ' in USD';
            results.querySelectorAll('[data-rate]').forEach(row => {
              const amount = count * Number(row.dataset.rate) / 1000;
              row.querySelector('strong').textContent = amount < 0.01 ? '<$0.01' : money.format(amount);
            });
          }
          pages.addEventListener('input', () => update(pages));
          slider.addEventListener('input', () => {
            pages.value = Math.round(10 ** (slider.valueAsNumber / 100));
            update(slider);
          });
          update();
        })();
      </script>
    </section>
    """

"""Decision guides for the five providers that completed round one of the v1 run."""
from __future__ import annotations

import csv
import json
from datetime import date
from html import escape
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

if __package__:
    from .comparisons import NAMES, _STYLE, _firecrawl_price, _link
    from .measurement_guides import _EXTRA, _index, _table
    from .storefront import render_checker
else:
    from comparisons import NAMES, _STYLE, _firecrawl_price, _link
    from measurement_guides import _EXTRA, _index, _table
    from storefront import render_checker


_GUIDES = (
    ("firecrawl-alternatives/", "Firecrawl alternatives on 35 identical URLs"),
    ("best-web-scraping-api-for-ai-agents/", "Which web scraping API is best for AI agents?"),
    ("cheapest-web-scraping-api/", "Which web scraping API costs least per successful page?"),
)
_TOOL = "https://github.com/robert-nasyrov/agent-webdata-bench/blob/main/docs/check-extraction.md"


def _alternatives(first, passes):
    base = passes["firecrawl"]
    peers = sorted((p for p in NAMES if p != "firecrawl"), key=lambda p: -len(passes[p]))
    best = peers[0]
    lead = (f"{NAMES[best]} kept {len(base & passes[best])} of Firecrawl’s {len(base)} first-round "
            f"successes and added {len(passes[best] - base)} pages. Compare the trade-offs of switching "
            "with keeping a second API in reserve.")
    table = _table("First-round outcomes relative to Firecrawl",
                   ("Alternative", "Kept", "Gained", "Lost", "Total"),
                   [(NAMES[p], len(base & passes[p]), len(passes[p] - base),
                     len(base - passes[p]), f"{len(passes[p])}/35") for p in peers])
    missed = sorted(first["firecrawl"].keys() - base)
    examples = _table("Pages Firecrawl missed in round one", ("Page", "Alternatives that passed"),
                      [(urlsplit(first["firecrawl"][u]["url"]).hostname.removeprefix("www."),
                        ", ".join(NAMES[p] for p in peers if u in passes[p]) or "None")
                       for u in missed])
    body = f"""
<h2>What changes if you switch?</h2>
<p>A switch keeps a page when both services find the required text. A gain means only the
alternative passed. A loss means only Firecrawl passed. Total counts the pages the
alternative passed on its own.</p>
{table}
<h2>Where could a second API help?</h2>
<p>Firecrawl missed {len(missed)} pages. Adding {NAMES[best]} as a fallback would have covered
{len(base | passes[best])} of the 35 URLs if it had returned the same results on a later call.
This estimate combines independent requests. We did not run a live fallback chain.</p>
{examples}
<p>On JSON Crack, <a href="../firecrawl-vs-jina/">Jina Reader</a> found the required text.
On Indeed, <a href="../firecrawl-vs-exa/">Exa Contents</a> did. None of the five passed
on Target. <a href="../http-200-extraction-failures/#explorer">Inspect each response</a>
before treating a missing phrase as missing content.</p>
<div class="note"><p><b>Try a migration on your own pages</b></p>
<p>Keep a list of pages the current API handles correctly, including hard cases. Specify
one field you need from each page and test that field on both outputs. Review any losses
before paying for a second call. Respect site access restrictions and stop on access denials.</p></div>
<p>For more detail see the <a href="../firecrawl-vs-scraperapi/">rendering comparison</a>,
<a href="../firecrawl-vs-tavily/">Tavily latency and coverage</a> and
<a href="../scraping-api-repeatability/">what changed across three rounds</a>.</p>"""
    method = ("Filter attempt to 1. For each provider collect the url_id values where success is True. "
              "Intersect that set with Firecrawl’s set to get kept pages. Count each set’s unique "
              "members for gains and losses. Count their union for a hypothetical fallback.")
    return lead, body, method


_CONTROLS = """
<div class="probe" id="limits" hidden>
<div class="choices">
<label>Extraction deadline
<select id="deadline"><option value="1000">1 second</option><option value="3000" selected>3 seconds</option>
<option value="5000">5 seconds</option><option value="10000">10 seconds</option></select></label>
<label>Maximum output
<select id="tokens"><option value="2048">2,048 tokens</option><option value="4096" selected>4,096 tokens</option>
<option value="8192">8,192 tokens</option><option value="16384">16,384 tokens</option></select></label>
</div>
</div>"""
_REPLAY = """
<script>
(() => {
  const samples = JSON.parse(document.getElementById('samples').textContent);
  const panel = document.getElementById('limits');
  const deadline = document.getElementById('deadline');
  const tokens = document.getElementById('tokens');
  const rows = document.querySelectorAll('#fits tbody tr');
  function render() {
    rows.forEach((row, i) => {
      const fast = samples[i].filter(([ms]) => ms <= Number(deadline.value));
      row.cells[2].textContent = fast.length;
      row.cells[3].textContent = fast.filter(([,n]) => n <= Number(tokens.value)).length;
    });
    document.getElementById('scenario').textContent =
      'Limits · ' + deadline.selectedOptions[0].text + ' and ' + tokens.selectedOptions[0].text;
  }
  panel.addEventListener('change', render);
  render();
  panel.hidden = false;
})();
</script>"""


def _agents(first, passes):
    # Numeric observations only. The two limits are applied to the same successful request.
    order = sorted(NAMES, key=lambda p: -len(passes[p]))
    samples = [[[float(r["elapsed_ms"]), int(r["returned_tokens"])]
                for u, r in first[p].items() if u in passes[p]] for p in order]
    counts = [(NAMES[p], len(group), sum(ms <= 3000 for ms, _ in group),
               sum(ms <= 3000 and n <= 4096 for ms, n in group))
              for p, group in zip(order, samples, strict=True)]
    winner, _, _, total = max(counts, key=lambda row: row[-1])
    lead = (f"{winner} returned the required text within 3 seconds and 4,096 tokens on {total} of "
            "35 pages. Compare five APIs with your own time and token limits.")
    table = _table("First-round pages meeting each successive condition",
                   ("Service", "Passed", "On time", "Also fit"), counts)
    example = first["exa"]["catalog-pypi-httpx"]
    body = f"""
<h2>How many pages could your agent use in one call?</h2>
<p>Each row starts with 35 requests. <b>Passed</b> counts responses containing the
required text. <b>On time</b> keeps only those within the deadline. <b>Also fit</b>
counts responses that met all three conditions, including the output limit.</p>
{_CONTROLS}
<div id="fits" aria-live="polite" aria-atomic="true">
<p id="scenario" class="muted">Limits · 3 seconds and 4,096 tokens</p>
{table}
</div>
<script type="application/json" id="samples">{json.dumps(samples, separators=(",", ":"), allow_nan=False)}</script>
{_REPLAY}
<p class="muted">This table uses saved observations. Changing a limit makes no API calls.
The rows stay sorted by the number of text checks passed.</p>
<h2>When should you change the limits?</h2>
<p>For a background job without a deadline or output cap, Firecrawl covered
{len(passes["firecrawl"])} of 35 pages. A chat assistant may have just a few seconds left
after retrieval planning. Reserve time for the model to answer and divide the remaining
context between sources. For example, 12,288 available input tokens allow three equal
shares of 4,096 tokens each.</p>
<p>On the HTTPX project page, Exa returned {int(example["returned_tokens"]):,} tokens
against {int(example["baseline_tokens"]):,} in our reference and passed. If you need
full installation instructions, check those steps too. A title alone can survive a cut.</p>
<p>Timing covers extraction only. Tavily used its default cache settings. Results can change
with cache state and network conditions. Read the
<a href="../scraping-api-latency/">matched latency analysis</a> and
<a href="../markdown-token-overhead/">token counts by API</a> before setting a production budget.</p>"""
    method = ("Keep attempt 1 and success True. Require elapsed_ms at or below the deadline in "
              "milliseconds. Then require returned_tokens at or below the selected maximum on that "
              "same row. Token counts use o200k_base before any chunking or model prompts.")
    return lead, body, method


def _cost(first, passes, stats):
    fc = first["firecrawl"]
    # The only non-200 in round one was an unbilled 403. Do not guess on a new sample.
    if sorted(r["http_status"] for r in fc.values() if r["http_status"] != "200") != ["403"]:
        raise ValueError("Recheck Firecrawl billing for this sample")
    billed = len(fc) - 1
    tokens = median(int(first["jina"][u]["returned_tokens"]) for u in passes["jina"])
    token_rate = stats["jina"]["cost_per_1m_tokens_usd"]
    nominal = {p: stats[p]["nominal_cost_per_1k_usd"] for p in NAMES}
    rates = {
        "jina": tokens * token_rate / 1000 * len(fc) / len(passes["jina"]),
        "firecrawl": nominal["firecrawl"] * billed / len(passes["firecrawl"]),
        "scraperapi": nominal["scraperapi"],
        **{p: nominal[p] * len(fc) / len(passes[p]) for p in ("tavily", "exa")},
    }
    order = sorted(rates, key=rates.get)
    lead = (f"{NAMES[order[0]]} had the lowest estimated cost at ${rates[order[0]]:.3f} per "
            "1,000 successful pages in the first round. See how page length and billing affect the estimate.")
    table = _table("First-round estimates in USD for 1,000 successful pages",
                   ("Service", "Passed", "USD per 1,000"),
                   [(NAMES[p], f"{len(passes[p])}/35", f"${rates[p]:.3f}") for p in order])
    threshold = rates["firecrawl"] * len(passes["jina"]) / len(fc) * 1000 / token_rate
    body = f"""
<h2>What does a page that passes the check cost?</h2>
<p>These estimates use the December 25, 2026 rate assumptions and the same first
35 URLs per API. The model scales the observed cost per pass to 1,000 pages.
Each service passed a different subset. A low price alone cannot guarantee coverage.</p>
{table}
<p class="muted">Check current rates, plan minimums, free credits, volume discounts and taxes
before budgeting. The estimates exclude downstream model tokens and any fallback API.</p>
<h2>When could longer pages change the order?</h2>
<p>For Jina Reader we used the median output of {tokens:,.0f} tokens on successful pages
as a proxy for every attempt at ${token_rate:g} per million tokens. Holding the pass rate
at {len(passes["jina"])}/35, the estimate reaches Firecrawl’s first-round cost at about
{threshold:,.0f} tokens per attempt. Check the <a href="../markdown-token-overhead/">output
sizes</a> on documents like yours. A few very long pages can make a median misleading.</p>
<h2>Which failed calls count?</h2>
<ul><li>Firecrawl used an estimated {billed} credits for {len(passes["firecrawl"])} successes.
That includes {billed - len(passes["firecrawl"])} HTTP 200 responses that missed required
text. The 403 response was excluded.</li>
<li>Exa and Tavily assume a charge for every attempt. For Exa, ${nominal["exa"]:.2f}
per 1,000 attempts multiplied by 35 and divided by {len(passes["exa"])} passes gives
${rates["exa"]:.3f} per 1,000 successful pages.</li>
<li>ScraperAPI uses the rendering rate for successful requests. Failed requests count
as free in this model. Domain-specific pricing could raise costs.</li></ul>
<div class="note"><p><b>Why does the monthly calculator show different prices?</b></p>
<p>The <a href="../#cw-heading">calculator</a> includes later rounds for four services.
Across those rounds and the first, Jina’s estimate is
${stats["jina"]["effective_cost_per_1k_success_usd"]:.3f} and Firecrawl’s adjusted estimate
is $1.41 per 1,000 successes. The raw summary preserves Firecrawl’s nominal rate.
<a href="../http-200-extraction-failures/">Check how a paid response can miss the text.</a></p></div>"""
    method = ("Filter attempt to 1 and count successes by provider. Divide the estimated charge "
              "for all 35 attempts by that count and multiply by 1,000. For the token threshold, "
              "divide Firecrawl’s cost per 1,000 passes by Jina’s estimate and multiply by the "
              "first-round median token count. Use unrounded values throughout.")
    return lead, body, method


def _render(guide, report, day, site_url):
    path, title = guide
    lead, body, method = report
    canonical = ""
    if site_url:
        url = _link(site_url.rstrip("/") + "/" + path)
        canonical = f'<link rel="canonical" href="{url}"><meta property="og:url" content="{url}">'
    more = "".join(f'<li><a href="../{slug}">{label}</a></li>'
                   for slug, label in _GUIDES if slug != path)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | Agent Web-Data Benchmark</title>
<meta name="description" content="{escape(lead)}">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(lead)}">
<meta property="og:type" content="article">
{canonical}
<style>{_STYLE}{_EXTRA}
.panel td,.panel th {{padding-inline:clamp(3px,1.5vw,14px)}}
</style>
</head>
<body>
<main>
<nav aria-label="Benchmark"><a href="../#guides">← All benchmark guides</a>
<time datetime="{day}">{day}</time></nav>
<article>
<h1>{title}</h1>
<p class="topic">{escape(lead)}</p>
{body}
<h2>Check the result on your workload</h2>
<p>We used round one because ScraperAPI exhausted its trial credits before completing
another round. Each service saw the same 35 URLs once. A pass required all reference phrases.
Formatting can affect the check, and a pass can miss omissions elsewhere.</p>
<p>Use the <a href="{_TOOL}">free Python extraction checker</a> on saved responses.
Choose the phrases that matter to your task and review a sample of failures by hand.</p>
{render_checker(path)}
<details><summary>Reproduce the figures from the public data</summary><p>{escape(method)}</p></details>
<div class="links"><a href="../data/attempts.csv" download>Download attempts (CSV)</a>
<a href="../data/summary.json">Summary (JSON)</a><a href="../#cw-heading">Estimate API costs</a></div>
<p class="muted">The benchmark’s main page includes affiliate links for Firecrawl and ScraperAPI.
We may earn a commission on purchases.</p>
</article>
<footer><h2>More selection guides</h2><ul>{more}</ul></footer>
</main>
</body>
</html>
"""


def build_choice_guides(out_dir: Path, targets: dict[str, str], site_url: str) -> list[tuple[str, str]]:
    """Use the validated release only. All matched comparisons use a single first attempt."""
    summary = json.loads((out_dir / "data/summary.json").read_text(encoding="utf-8"))
    if summary["run_id"] != "v1-2026-12-25-clean":
        return []
    day = date.fromisoformat(summary["generated_at"][:10]).isoformat()
    with (out_dir / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as data:
        rows = list(csv.DictReader(data))
    index, ids = _index(rows, summary)
    stats = summary["providers"]
    fc_price, _ = _firecrawl_price([r for r in rows if r["provider"] == "firecrawl"], stats["firecrawl"])
    if len(ids) != 35 or fc_price != "$1.41" or day != "2026-12-25":
        raise ValueError("Review the dated assumptions in the selection guides")
    first = {p: {u: index[p, u, 1] for u in ids} for p in NAMES}
    passes = {p: {u for u, r in first[p].items() if r["success"] == "True"} for p in NAMES}
    reports = (_alternatives(first, passes), _agents(first, passes), _cost(first, passes, stats))
    for guide, report in zip(_GUIDES, reports, strict=True):
        target = out_dir / guide[0]
        target.mkdir(exist_ok=True)
        (target / "index.html").write_text(_render(guide, report, day, site_url), encoding="utf-8")
    return list(_GUIDES)

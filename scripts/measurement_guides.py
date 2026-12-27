"""Evidence guides generated from the v1 public CSV without any provider requests."""
from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

if __package__:
    from .comparisons import NAMES, _STYLE, _link
    from .storefront import render_checker
else:
    from comparisons import NAMES, _STYLE, _link
    from storefront import render_checker


_GUIDES = (
    ("http-200-extraction-failures/", "Why HTTP 200 can hide web scraping failures"),
    ("scraping-api-repeatability/", "How repeatable are web scraping API results?"),
    ("scraping-api-latency/", "Web scraping API latency on identical pages"),
    ("markdown-token-overhead/", "URL-to-Markdown token overhead for AI agents"),
)
_EXTRA = """
.note {padding:18px 20px; border-left:3px solid var(--a); background:var(--panel);
       border-radius:0 10px 10px 0; margin:22px 0}
.note p:first-child {margin-top:0}
.note p:last-child {margin-bottom:0}
code {overflow-wrap:anywhere; color:var(--b)}
details {margin:18px 0}
summary {cursor:pointer; font-weight:600; color:var(--a)}
.panel th:first-child {width:32%}
thead th:last-child,thead th:nth-child(2) {color:var(--muted)}
td:nth-child(2) {color:var(--a); font-weight:600}
h1 {max-width:24ch}
.probe {padding:18px 0}
.probe select {font:inherit;background:var(--panel);padding:8px;border:1px solid var(--line);
               border-radius:6px;max-width:100%;color:var(--text)}
.probe label {display:grid;gap:6px;color:var(--muted);font-size:14px}
.probe .choices {display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:12px}
.probe .result {overflow-wrap:anywhere}
.probe td:nth-child(2) {color:inherit}
.probe td.good {color:var(--a)}
.probe td.bad {color:#f9c674}
@media(max-width:490px){.probe .choices {grid-template-columns:minmax(0,1fr)}}
li {padding:4px 0}
@media(max-width:420px){.panel td,.panel th{padding:9px 4px;font-size:12px}}
"""


def _table(label, headings, rows):
    cols = "".join(f'<th scope="col">{escape(c)}</th>' for c in headings)
    body = "".join(
        f'<tr><th scope="row">{escape(name)}</th>'
        + "".join(f'<td>{escape(str(value))}</td>' for value in vals) + "</tr>"
        for name, *vals in rows
    )
    return (f'<div class="panel"><table aria-label="{escape(label)}"><thead><tr>{cols}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def _index(rows, summary):
    """Use only complete v1 panels. Refuse duplicate or shifted round identifiers."""
    index = {(r["provider"], r["url_id"], int(r["attempt"])): r for r in rows}
    refs = {r["url_id"]: (r["url"], r["category"], r["baseline_tokens"]) for r in rows}
    expected = {(p, u, i) for p in NAMES for u in refs
                for i in ([1] if p == "scraperapi" else [1, 2, 3])}
    if (len(index) != len(rows) or set(index) != expected or len(refs) != summary["url_count"]
            or summary["min_recall"] != 1):
        raise ValueError("Missing, duplicate or unexpected measurement rounds")
    for row in rows:
        if refs[row["url_id"]] != (row["url"], row["category"], row["baseline_tokens"]):
            raise ValueError("Paired observations have different URLs, categories or baselines")
    for p in NAMES:
        group = [r for r in rows if r["provider"] == p]
        stats = summary["providers"][p]
        if len(group) != stats["attempts"] or sum(r["success"] == "True" for r in group) != stats["successes"]:
            raise ValueError("Measurement counts disagree with the release")
    return index, sorted(refs)


def _explorer(index, default):
    """Show every provider's attempt on one input without requesting that input again."""
    titles = {uid: urlsplit(r["url"]).hostname for (_, uid, _), r in index.items()}
    options = "".join(f'<option value="{escape(uid)}"{" selected" if uid == default else ""}>{escape(host)}</option>'
                      for uid, host in sorted(titles.items(), key=lambda x: x[1]))
    items = {}
    for uid in titles:
        rounds = []
        for n in (1, 2, 3):
            result = []
            for p in NAMES:
                r = index.get((p, uid, n))
                if not r:
                    result.append([NAMES[p], "No run", "—", "—"])
                    continue
                verdict = ("Pass" if r["success"] == "True" else "Challenge" if r["blocked"] == "True"
                           else "Error" if r["error"] or r["http_status"] != "200" else "Missing text")
                result.append([NAMES[p], r["http_status"] or "—", verdict,
                               f'{int(r["returned_tokens"]):,}' if r["returned_tokens"] else "—"])
            rounds.append(result)
        items[uid] = rounds
    data = json.dumps(items, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f"""
<section class="probe" id="explorer" hidden>
<h2>Inspect a request</h2>
<p>Choose one of the 35 sites to see the result for each API. All data comes from the downloadable CSV.</p>
<div class="choices"><label>Site<select id="probe-site">{options}</select></label>
<label>Round<select id="probe-round"><option>1</option><option>2</option><option>3</option></select></label></div>
<p class="muted result" id="probe-label" aria-live="polite"></p>
<div class="panel"><table aria-label="Selected API responses">
<thead><tr><th>API</th><th>HTTP</th><th>Result</th><th>Tokens</th></tr></thead>
<tbody id="probe-output"></tbody></table></div>
<p class="muted">A missing phrase can reflect a formatting difference. ScraperAPI has data for round one only.</p>
</section>
<script type="application/json" id="probe-data">{data}</script>""" + """
<script>
(() => {
  const get = id => document.getElementById(id);
  const values = JSON.parse(get('probe-data').textContent);
  const input = get('probe-site'), round = get('probe-round'), output = get('probe-output');
  function render() {
    const entries = values[input.value][Number(round.value)-1];
    const passed = entries.filter(r => r[2] === 'Pass').length;
    const tested = entries.filter(r => r[1] !== 'No run').length;
    get('probe-label').textContent = input.value + ' · ' + passed + ' of ' + tested + ' passed';
    output.replaceChildren();
    for (const entry of entries) {
      const row = output.insertRow();
      for (const value of entry) row.insertCell().textContent = value;
      row.cells[0].style.textAlign = 'left';
      row.cells[2].className = entry[2] === 'Pass' ? 'good' : entry[1] === 'No run' ? '' : 'bad';
    }
  }
  for (const control of [input, round]) control.addEventListener('change',render);
  render();
  get('explorer').hidden = false;
})();
</script>"""


def _http(rows, index):
    ok = [r for r in rows if r["http_status"] == "200"]
    misses = [r for r in ok if r["success"] == "False"]
    blocked = sum(r["blocked"] == "True" for r in misses)
    errors = sum(bool(r["error"]) and r["blocked"] == "False" for r in misses)
    quiet = [r for r in misses if r["blocked"] == "False" and not r["error"]
             and int(r["returned_tokens"]) > 0 and float(r["recall"]) < 1]
    if len(quiet) + errors + blocked != len(misses):
        raise ValueError("Unclassified extraction failures")
    headline = (f"{len(quiet)} of {len(ok)} HTTP 200 responses returned text with no recorded error or "
                "detected challenge, yet missed a required phrase.")
    counts = Counter(r["provider"] for r in quiet)
    totals = Counter(r["provider"] for r in ok)
    table = _table("Missing text among HTTP 200 responses", ("Service", "Silent misses", "HTTP 200", "Share"),
                   [(NAMES[p], counts[p], totals[p], f"{counts[p]/totals[p]:.1%}") for p in NAMES])
    example = "catalog-arxiv-transformer"
    sample = _table("Title and author checks on the arXiv abstract",
                    ("Service", "Phrases found", "Tokens"),
                    [(NAMES[p], f"{round(float(r['recall'])*2)}/2", f"{int(r['returned_tokens']):,}")
                     for p in NAMES for r in [index[p, example, 1]]])
    body = f"""
<p>A status-only check would have accepted {len(ok)} calls out of {len(rows)}. Of those responses,
{len(misses)} failed our content test. The benchmark logged {errors} errors such as empty results
and flagged {blocked} challenges. The remaining <b>{len(quiet)/len(ok):.1%} of all HTTP 200 responses</b>
are the silent misses in this table.</p>
{table}
<p class="muted">These misses span {len(set(r['url_id'] for r in quiet))} distinct URLs.
Repeated requests count separately. ScraperAPI ran one round and the other services ran three.
HTTP status refers to the API response. The origin server may have returned a different status.</p>
<h2>Would a research agent find the author?</h2>
<p>For <a href="https://arxiv.org/abs/1706.03762">this arXiv abstract</a> we looked for
“Attention Is All You Need” and “Ashish Vaswani” in the extracted body.
Every service returned HTTP 200 in round one.</p>
{sample}
<p>A long result can still omit a field your agent needs. A short result may contain the correct
abstract with the title only in metadata. Both can fail a body-only test. Formatting changes
can also break a phrase match, so inspect a sample of failures before switching providers.</p>
{_explorer(index, example)}
<h2>Check the fields your app consumes</h2>
<ol><li>Pick a small set of known pages. Record the exact title, author or other required fields
before running the test.</li><li>Keep errors, challenges and missing fields separate.
Normalize whitespace, case and Markdown formatting before checking text.</li>
<li>If your application reads metadata, score those fields explicitly. Flag missing evidence
before passing the text to a model.</li></ol>
<p><a href="../#demo">Check one phrase in two saved texts</a> in your browser.
For a different question, see <a href="../firecrawl-vs-tavily/#fallback">how often
Firecrawl or Tavily covered a gap left by the other API</a> in 105 matched checks.</p>"""
    return headline, body, ("Filter the CSV to HTTP 200 and success=False. Exclude blocked=True and rows "
                            "with an error. Keep positive returned_tokens and recall below 1. Divide that count "
                            "by the number of all HTTP 200 rows for the same service.")


def _repeats(index, ids):
    groups = {p: {u: tuple(index[p, u, n]["success"] == "True" for n in range(1, 4)) for u in ids}
              for p in NAMES if p != "scraperapi"}
    all_series = [seq for values in groups.values() for seq in values.values()]
    stable = sum(all(seq) for seq in all_series)
    never = sum(not any(seq) for seq in all_series)
    mixed = len(all_series) - stable - never
    headline = (f"Across three rounds, {mixed} of {len(all_series)} service and URL pairs changed "
                f"outcome. {stable} passed all three checks and {never} failed every time.")
    table = _table("Three-round extraction outcomes", ("Service", "3 passes", "1–2 passes", "0 passes"),
                   [(NAMES[p], sum(all(s) for s in group.values()),
                     sum(0 < sum(s) < 3 for s in group.values()), sum(not any(s) for s in group.values()))
                    for p, group in groups.items()])
    first_miss = [s for s in all_series if not s[0]]
    recovered = sum(any(s[1:]) for s in first_miss)
    changes = _table("Changed results in chronological order", ("Service", "Page", "Rounds 1 → 3"),
                     [(NAMES[p], index[p, u, 1]["url"].split("/")[2].removeprefix("www."),
                       " · ".join("Pass" if v else "Miss" for v in s))
                      for p, group in groups.items() for u, s in group.items() if 0 < sum(s) < 3])
    body = f"""
<p>Imagine running an extraction once and accepting any page that passes.
That would hide the <b>{mixed - recovered} first-round successes</b> that failed at least once later.
A three-round check makes these changes visible.</p>
{table}
<p class="muted">Each service ran the same {len(ids)} URLs in three successive rounds.
ScraperAPI had just one complete round, so we cannot estimate its repeatability.</p>
<h2>Every result that changed</h2>
{changes}
<p>Each round required a 2xx response, no detected challenge and all expected phrases.
A service can return different text on every call and still pass all three times.
Page edits, network errors and caching could all affect the sequence.</p>
<div class="note"><p><b>How often did another attempt help?</b></p>
<p>Of {len(first_miss)} first-round failures, {recovered} passed at least once later.
These were scheduled measurements with other requests in between. An immediate retry could behave differently.</p></div>
<h2>Design a retry test</h2>
<p>Start with a fixed set of pages and record which fields you require. Separate temporary network failures
from stable gaps in the text. For each additional attempt track the number of new usable pages,
elapsed time and billable calls. A repeated valid response that omits the same field is a reason to inspect
your extraction settings.</p>"""
    return headline, body, ("Group by provider and url_id. Require exactly one observation at each of "
                            "attempt 1, 2 and 3, then count success=True. A count of one or two signals a change.")


def _latency(index, common, ids):
    timings = {p: {u: float(index[p, u, 1]["elapsed_ms"]) for u in common} for p in NAMES}
    order = sorted(NAMES, key=lambda p: median(timings[p].values()))
    fastest = {u: min(order, key=lambda p: timings[p][u]) for u in common}
    wins = Counter(fastest.values())
    lead = order[0]
    headline = (f"On {len(common)} pages all five services extracted successfully in round one, "
                f"{NAMES[lead]} had the lowest median latency at {median(timings[lead].values())/1000:.2f} seconds.")
    table = _table("Recorded latency for matched successes", ("Service", "Median", "Slowest", "Fastest on"),
                   [(NAMES[p], f"{median(timings[p].values())/1000:.2f} s",
                     f"{max(timings[p].values())/1000:.2f} s", f"{wins[p]}/{len(common)}") for p in order])
    detail = _table("Fastest first-round extraction per page", ("Page", "Fastest service", "Seconds"),
                    [(index[p, u, 1]["url"].split("/")[2].removeprefix("www."),
                      NAMES[p], f"{timings[p][u]/1000:.2f}") for u, p in fastest.items()])
    first_passes = sum(index[lead, u, 1]["success"] == "True" for u in ids)
    body = f"""
<p>To compare speed on equal inputs, we kept only URLs where every service found all required phrases
without a detected challenge. That left {len(common)} of {len(ids)} pages and one measurement per service
on each. The timer covers the API call from the benchmark client.</p>
{table}
<p class="muted">“Fastest on” counts pages with the shortest measured time. All requests ran separately.
ScraperAPI used JavaScript rendering. Cache state, network distance and time of day can affect timing.</p>
<h2>Which API finished first on each page?</h2>
{detail}
<h2>Would the same choice work on your whole queue?</h2>
<p>{NAMES[lead]} finished first on {wins[lead]} of the {len(common)} shared pages.
Across all {len(ids)} first-round URLs it passed {first_passes} checks. A service that fails on
a difficult page contributes no time to this table, even if your agent then has to wait for another request.</p>
<div class="note"><p><b>Try a two-second deadline</b></p>
<p>On this shared set, {sum(t <= 2000 for t in timings[lead].values())} of {len(common)}
{NAMES[lead]} calls finished within two seconds. For your own evaluation, count all assigned pages
in the denominator and only usable results delivered before the deadline in the numerator.
Include time spent on retries.</p></div>"""
    return headline, body, ("Keep attempt 1, group by URL and retain groups with five successful services. "
                            "Compute each provider’s median elapsed_ms across those URLs and divide by 1,000.")


def _tokens(index, common):
    valid = [u for u in common if index["firecrawl", u, 1]["baseline_tokens"]]
    refs = {u: int(index["firecrawl", u, 1]["baseline_tokens"]) for u in valid}
    total = sum(refs.values())
    counts = {p: {u: int(index[p, u, 1]["returned_tokens"]) for u in valid} for p in NAMES}
    totals = {p: sum(values.values()) for p, values in counts.items()}
    headline = (f"On {len(valid)} identical pages with {total:,} reference tokens, five extraction APIs "
                f"returned between {min(totals.values()):,} and {max(totals.values()):,} tokens each.")
    table = _table("Output tokens on matching references",
                   ("Service", "Tokens", "Batch ratio", "Median ratio"),
                   [(NAMES[p], f"{totals[p]:,}", f"{totals[p]/total:.2f}×",
                     f"{median(counts[p][u]/refs[u] for u in valid):.2f}×")
                    for p in sorted(NAMES, key=totals.get)])
    uid = "docs-mdn-fetch"
    detail = _table("MDN Fetch API token counts", ("Service", "Tokens", "Ratio"),
                    [(NAMES[p], f"{counts[p][uid]:,}", f"{counts[p][uid]/refs[uid]:.2f}×")
                     for p in sorted(NAMES, key=lambda p: counts[p][uid])])
    pypi = "catalog-pypi-httpx"
    body = f"""
<p>We kept the {len(valid)} pages with reference text among {len(common)} URLs every service
extracted successfully in the first round. Each service gets exactly the same reference for each page.
The benchmark counts tokens using <code>o200k_base</code> before an agent adds prompts or chunks.</p>
{table}
<p>The batch ratio divides the sum of all returned tokens by {total:,}. The median ratio gives each
page equal weight. One long page can pull the batch ratio toward its own result.
The PostgreSQL SELECT reference alone accounts for {refs['docs-postgres-select']/total:.0%} of the batch.</p>
<h2>How much does a single MDN page cost in tokens?</h2>
<p>The Fetch API reference text contains {refs[uid]:,} tokens. All five outputs passed the phrase check.</p>
{detail}
<p>Navigation, links and additional examples can increase the count. A shorter response deserves a check
for omitted sections. On the HTTPX PyPI page, Exa returned {counts['exa'][pypi]:,} tokens against
a {refs[pypi]:,}-token reference and still passed. The phrase test cannot establish full coverage.</p>
<div class="note"><p><b>Budget for a context window</b></p>
<p>With a 64,000-token input allowance, {sum(n <= 64000 for n in totals.values())} of the five
batches fit before adding instructions and history. Measure the pieces your agent actually sends
after filtering, then reserve space for its answer. A different tokenizer will change the estimate.</p></div>"""
    return headline, body, ("Keep shared first-round successes with a nonempty baseline_tokens value. "
                            "For each service, divide returned_tokens by baseline_tokens on each URL "
                            "before taking the median. For the batch ratio sum both columns first.")


def _render(guide, report, day, base_url):
    path, title = guide
    lead, body, method = report
    canonical = ""
    if base_url:
        target = _link(base_url.rstrip("/") + "/" + path)
        canonical = f'<link rel="canonical" href="{target}"><meta property="og:url" content="{target}">'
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
<style>{_STYLE}{_EXTRA}</style>
</head>
<body>
<main>
<nav aria-label="Benchmark"><a href="../#guides">← All benchmark guides</a>
<time datetime="{day}">{day}</time></nav>
<article>
<h1>{title}</h1>
<p class="topic">{escape(lead)}</p>
{body}
{render_checker(path)}
<details><summary>Reproduce the figures from the public CSV</summary><p>{escape(method)}</p></details>
<div class="links"><a href="../data/attempts.csv" download>Download attempts (CSV)</a>
<a href="../data/summary.json">Summary (JSON)</a><a href="../#cw-heading">Estimate API costs</a></div>
</article>
<footer><h2>More measurement guides</h2><ul>{more}</ul></footer>
</main>
</body>
</html>
"""


def build_measurement_guides(site: Path, urls: dict[str, str], base_url: str) -> list[tuple[str, str]]:
    """Generate only for the release whose page examples and expected anchors were reviewed."""
    summary = json.loads((site / "data/summary.json").read_text(encoding="utf-8"))
    if summary["run_id"] != "v1-2026-12-25-clean":
        return []
    day = date.fromisoformat(summary["generated_at"][:10]).isoformat()
    with (site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    index, ids = _index(rows, summary)
    common = [u for u in ids if all(index[p, u, 1]["success"] == "True" for p in NAMES)]
    reports = (_http(rows, index), _repeats(index, ids), _latency(index, common, ids), _tokens(index, common))
    for guide, report in zip(_GUIDES, reports, strict=True):
        target = site / guide[0]
        target.mkdir(exist_ok=True)
        (target / "index.html").write_text(_render(guide, report, day, base_url), encoding="utf-8")
    return list(_GUIDES)

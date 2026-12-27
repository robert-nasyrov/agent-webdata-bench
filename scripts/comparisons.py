"""Generate head-to-head reports from the same public files as the leaderboard."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .storefront import render_checker
else:
    from storefront import render_checker


NAMES = {
    "firecrawl": "Firecrawl", "jina": "Jina Reader", "exa": "Exa Contents",
    "scraperapi": "ScraperAPI", "tavily": "Tavily Extract",
}
CATEGORIES = {
    "docs": "Documentation", "spa": "Client-rendered apps",
    "cloudflare": "Challenge pages", "ecommerce": "E-commerce",
    "forum_catalog": "Forums & catalogs",
}
TOPICS = {
    "jina": "Client-rendered pages and token costs",
    "exa": "Document coverage and output size",
    "scraperapi": "A single round with JavaScript rendering",
    "tavily": "Latency and extraction coverage",
}


def _link(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Comparison links must use HTTPS without credentials")
    return escape(url)


def _count(rows: list[dict]) -> str:
    return f'{sum(r["success"] == "True" for r in rows)}/{len(rows)}'


def _time(value: float | None) -> str:
    return f"{value / 1000:.2f} s" if value is not None else "—"


def _price(value: float | None) -> str:
    return f"${value:.3f}" if value is not None else "—"


def _firecrawl_price(rows: list[dict], stats: dict) -> tuple[str, str]:
    # v1's summary has nominal pricing only. Apply the support-confirmed
    # adjustment only to this exact sample, never carry it over to a rerun.
    statuses = Counter(row["http_status"] for row in rows if row["success"] != "True")
    if (stats["successes"] == 91 and stats["nominal_cost_per_1k_usd"] == 1.27
            and statuses == {"200": 10, "403": 3, "": 1}
            and all(row["ts"].startswith("2026-12-25") for row in rows)):
        return "$1.41", ("Firecrawl’s $1.27 nominal rate becomes about $1.41 per 1,000 successful "
                         "pages here. Ten HTTP 200 responses missed required phrases but still "
                         "cost a credit, bringing the estimate to 101 credits for 91 successes.")
    return _price(stats["effective_cost_per_1k_success_usd"]), (
        "Firecrawl can charge for HTTP 200 responses that miss required phrases. Check the "
        "billing assumptions in the summary before budgeting for retries.")


def _paired_rows(left: list[dict], right: list[dict]) -> list[tuple[dict, dict]]:
    def index(rows):
        keyed = {(r["url_id"], r["attempt"]): r for r in rows}
        if len(keyed) != len(rows):
            raise ValueError("Repeated URL and round in comparison data")
        return keyed

    a, b = index(left), index(right)
    common = a.keys() & b.keys()
    if not common or any(a[k]["category"] != b[k]["category"] or a[k]["url"] != b[k]["url"]
                         for k in common):
        raise ValueError("No consistent URL and round pairs for comparison")
    return [(a[k], b[k]) for k in sorted(common)]


def _analysis(peer: str, pairs: list[tuple[dict, dict]], stats: dict) -> str:
    """Keep the example and caveats tied to the observed sample."""
    def group(category):
        rows = [(a, b) for a, b in pairs if a["category"] == category]
        return (_count([a for a, _ in rows]), _count([b for _, b in rows]))

    if peer == "jina":
        fc, jina = group("spa")
        fc_cf, jina_cf = group("cloudflare")
        return (f"On client-rendered apps, Jina Reader passed {jina} checks and Firecrawl passed {fc}. "
                f"On sites that challenged direct requests, Jina passed {jina_cf} and Firecrawl passed {fc_cf}. "
                "If your agent mostly reads web apps, test those URLs separately. Jina charges by token, "
                "so page length also affects the price.")
    if peer == "exa":
        fc, exa = group("docs")
        short = [b for _, b in pairs if b["success"] == "True" and b["truncated"] == "True"]
        example = ""
        if short and all(b["url_id"] == "catalog-pypi-httpx" for b in short):
            example = (f" Exa returned fewer than half the reference tokens on {len(short)} successful "
                       "requests for the HTTPX page on PyPI.")
        return (f"Firecrawl passed {fc} documentation checks and Exa passed {exa}.{example} "
                "If your agent needs a full reference, check the exact sections it reads. "
                "A short response can preserve the required phrases while omitting other details.")
    if peer == "scraperapi":
        fc, sa = group("spa")
        return (f"With rendering enabled, ScraperAPI passed {sa} matched checks on client-rendered apps. "
                f"Firecrawl passed {fc}. ScraperAPI’s price estimate uses the rendering option. "
                "Check whether the pages you need actually require JavaScript before estimating your bill.")
    fc, tavily = group("ecommerce")
    medians = [_time(stats[k]["p50_ms_success"]) for k in (peer, "firecrawl")]
    return (f"Tavily’s median successful request took {medians[0]} against {medians[1]} for Firecrawl. "
            f"On store pages, Tavily passed {tavily} checks and Firecrawl passed {fc}. "
            "For an interactive agent, measure time to the first usable result including retries. "
            "Tavily used its default cache settings while Firecrawl requested a fresh fetch.")


_STYLE = """
:root { color-scheme:dark; --bg:#0c0f14; --panel:#141922; --text:#e8edf5; --line:#2b3444;
        --muted:#a5b2c7; --a:#4dd0a8; --b:#b0b6ff; }
* { box-sizing:border-box }
body { margin:0; background:var(--bg); color:var(--text);
       font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif }
main { max-width:960px; margin:auto; padding:28px 20px 52px }
nav,.links { display:flex; flex-wrap:wrap; gap:10px 22px; align-items:center; font-size:14px }
nav { justify-content:space-between; border-bottom:1px solid var(--line); padding-bottom:14px }
a { color:var(--a); text-underline-offset:4px }
a:hover { color:white }
:focus-visible { outline:3px solid #f4b740; outline-offset:4px }
h1,h2 { line-height:1.15; letter-spacing:-.025em; margin:30px 0 12px }
h1 { font-size:clamp(29px,5vw,44px) }
h2 { font-size:22px }
p { margin:12px 0; max-width:80ch }
.muted,time { color:var(--muted); font-size:14px }
.topic { margin:0 0 20px; font-size:18px; color:var(--muted) }
.panel { border:1px solid var(--line); border-radius:12px; background:var(--panel); overflow:hidden }
table { border-collapse:collapse; width:100%; font-size:15px; font-variant-numeric:tabular-nums; table-layout:fixed }
td,th { padding:11px 16px; text-align:right; vertical-align:middle; overflow-wrap:anywhere }
tr+tr,tbody { border-top:1px solid var(--line) }
th:first-child { text-align:left; width:40%; font-weight:400 }
thead { color:var(--muted) }
thead th:nth-child(2), .bars td:nth-child(2) { color:var(--a) }
thead th:last-child, .bars td:last-child { color:var(--b) }
strong { display:block; font-size:clamp(20px,3.1vw,31px); letter-spacing:-.025em }
.track { display:block; background:#323e50; height:5px; border-radius:3px; margin-top:5px }
.track i { display:block; height:100%; border-radius:3px; background:currentColor }
.btn { display:inline-block; padding:10px 16px; border:1px solid currentColor; border-radius:8px;
       font-weight:600; text-decoration:none }
.btn:last-child { color:var(--b) }
footer { margin-top:32px; padding-top:18px; border-top:1px solid var(--line) }
@media(max-width:560px) {
  main { padding:16px 12px 36px }
  table { font-size:13px }
  td,th { padding:9px 6px }
  th:first-child { width:36% }
  .links { gap:12px }
  .btn { padding:10px }
}
"""


def _bar(rows: list[dict]) -> str:
    pct = 100 * sum(r["success"] == "True" for r in rows) / len(rows)
    return (f'<td>{_count(rows)}<span class="track" aria-hidden="true">'
            f'<i style="width:{pct:.1f}%"></i></span></td>')


def _page(peer, summary, attempts, urls, base_url, pages):
    stats = summary["providers"]
    left, right = attempts["firecrawl"], attempts[peer]
    pairs = _paired_rows(left, right)
    if any(len(attempts[p]) != stats[p]["attempts"] or
           sum(r["success"] == "True" for r in attempts[p]) != stats[p]["successes"]
           for p in ("firecrawl", peer)):
        raise ValueError("Published summary and CSV disagree")
    shared = Counter((a["success"] == "True", b["success"] == "True") for a, b in pairs)
    categories = []
    for key, label in CATEGORIES.items():
        subset = [(a, b) for a, b in pairs if a["category"] == key]
        if subset:
            categories.append(f'<tr><th scope="row">{escape(label)}</th>'
                              f'{_bar([a for a, _ in subset])}{_bar([b for _, b in subset])}</tr>')

    name = NAMES[peer]
    path, title = pages[peer]
    day = date.fromisoformat(summary["generated_at"][:10]).isoformat()
    canonical = f'<link rel="canonical" href="{_link(base_url.rstrip("/") + "/" + path)}">' if base_url else ""
    headings = (f'<th scope="col">Firecrawl</th><th scope="col">{name}</th>')
    buttons = "".join(f'<a class="btn" data-provider="{p}" href="{_link(urls[p])}" '
                      f'target="_blank" rel="sponsored noopener">Visit {NAMES[p]} ↗</a>'
                      for p in ("firecrawl", peer))
    others = "".join(f'<a href="../{slug}">{label}</a>' for slug, label in pages.values() if slug != path)
    providers = [stats["firecrawl"], stats[peer]]
    rates = [f'{s["successes"] / s["attempts"]:.1%}' for s in providers]
    price, adjustment = _firecrawl_price(left, providers[0])
    prices = [price, _price(providers[1]["effective_cost_per_1k_success_usd"])]
    metrics = [
        ("Success rate", [f'<strong>{rate}</strong>{_count(rows)}'
                          for rate, rows in zip(rates, (left, right))]),
        ("Median latency", [_time(s["p50_ms_success"]) for s in providers]),
        ("95th percentile", [_time(s["p95_ms_success"]) for s in providers]),
        ("Median tokens vs. reference", [f'{v:.2f}×' if (v := s["median_token_overhead_success"]) is not None
                                         else "—" for s in providers]),
        ("Estimated cost per 1,000 successes", prices),
    ]
    rows = "".join(f'<tr><th scope="row">{label}</th><td>{a}</td><td>{b}</td></tr>'
                   for label, (a, b) in metrics)
    n_urls = len({a["url_id"] for a, _ in pairs})
    n_bases = len({r["url_id"] for r in left + right if r["baseline_tokens"]})
    caveat = ""
    if peer == "scraperapi" and summary["run_id"] == "v1-2026-12-25-clean":
        caveat = ("<p><b>Unequal samples.</b> ScraperAPI ran out of trial credits. Its results cover "
                  "one complete round. The table below includes all three Firecrawl rounds.</p>")
    matched = (_count([a for a, _ in pairs]), _count([b for _, b in pairs]))
    fallback = ""
    if peer == "tavily":
        fc_only, tavily_only = shared[True, False], shared[False, True]
        neither = shared[False, False]
        fallback = f"""
  <h2 id="fallback">When would a second API help?</h2>
  <p>Of the {tavily_only + neither} checks Firecrawl missed, Tavily passed
    <b>{tavily_only}</b>. Of the {fc_only + neither} checks Tavily missed, Firecrawl passed
    <b>{fc_only}</b>. Either order would have covered <b>{len(pairs) - neither} of {len(pairs)}</b>
    matched checks if the second API returned the same result on retry.</p>
  <p class="muted">This estimate pairs separate calls by URL and round. We did not run live retries.</p>
  <p><a href="../#demo">Try the free browser demo</a> to check one required phrase in two saved responses.</p>
  {render_checker(path)}"""
    desc = (f"{title} on {n_urls} shared URLs. Firecrawl passed {rates[0]} of its checks, "
            f"{name} passed {rates[1]}. Compare latency, cost and results by page type.")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | URL-to-Markdown API benchmark</title>
  <meta name="description" content="{escape(desc)}">
  {canonical}
  <style>{_STYLE}</style>
</head>
<body>
<main>
  <nav aria-label="Benchmark"><a href="../">← Agent Web-Data API Benchmark</a>
    <time datetime="{day}">{day}</time></nav>
  <h1>{title}</h1>
  <p class="topic">{TOPICS[peer]}</p>
  <p>{_analysis(peer, pairs, stats)}</p>
{caveat}
  <h2>All recorded attempts</h2>
  <div class="panel"><table aria-label="Overall extraction metrics">
    <thead><tr><th scope="col">Metric</th>{headings}</tr></thead>
    <tbody>{rows}</tbody>
  </table></div>
  <p class="muted">Latency uses successful calls only. Token ratios use successful responses on pages
    with a reference text ({n_bases} reference pages in the sample). Costs are estimates.</p>
  <p class="muted">{adjustment}</p>
  <h2>Same URLs, same rounds</h2>
  <p>Across {n_urls} URLs, Firecrawl passed <b>{matched[0]}</b> matched checks
    and {name} passed <b>{matched[1]}</b>. The bars show the share of successful calls in each category.</p>
  <div class="panel"><table class="bars" aria-label="Successes per matched attempt">
    <thead><tr><th scope="col">Page type</th>{headings}</tr></thead>
    <tbody>{"".join(categories)}</tbody>
  </table></div>
  <p>Both services passed {shared[True, True]} checks. Firecrawl alone passed {shared[True, False]},
    {name} alone passed {shared[False, True]}, and both missed {shared[False, False]}.
    The requests ran separately, so timing and page changes can affect the match.</p>
  <p class="muted">A success requires a 2xx response, no detected challenge and
    {float(summary["min_recall"]):.0%} of the preselected text anchors.
    Repeated calls to a single URL count as separate attempts.</p>
  <div class="links"><a href="../data/attempts.csv" download>Download attempts (CSV)</a>
    <a href="../data/summary.json">Summary (JSON)</a><a href="../llms.txt">Methodology</a></div>{fallback}
  <h2>Explore the APIs</h2>
  <p class="muted">We may earn a commission if you buy through these links.
    Both services use the same scoring rules.</p>
  <div class="links">{buttons}</div>
  <footer><div class="links">{others}</div></footer>
</main>
</body>
</html>
"""


def build_comparisons(site: Path, urls: dict[str, str], base_url: str) -> list[tuple[str, str]]:
    """Return relative paths and display labels for navigation and the sitemap."""
    summary = json.loads((site / "data/summary.json").read_text(encoding="utf-8"))
    providers = summary["providers"]
    if not providers.get("firecrawl", {}).get("attempts"):
        return []
    pages = {peer: (f"firecrawl-vs-{peer}/", f"Firecrawl vs {NAMES[peer]}")
             for peer in TOPICS if providers.get(peer, {}).get("attempts")}
    attempts = defaultdict(list)
    with (site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            attempts[row["provider"]].append(row)
    for peer, (path, _) in pages.items():
        page = _page(peer, summary, attempts, urls, base_url, pages)
        (site / path).mkdir(exist_ok=True)
        (site / path / "index.html").write_text(page, encoding="utf-8")
    return list(pages.values())

"""Matched, task-specific comparisons of the four non-Firecrawl API providers."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from html import escape
from pathlib import Path
from statistics import median

if __package__:
    from .comparisons import CATEGORIES, NAMES, _STYLE, _bar, _count, _link, _paired_rows, _time
else:
    from comparisons import CATEGORIES, NAMES, _STYLE, _bar, _count, _link, _paired_rows, _time


# Editorial observations are specific to the archived release, including its
# adapter settings. Do not carry them over to future measurements silently.
RELEASE = "v1-2026-12-25-clean"
GUIDES = {
    ("jina", "exa"): (
        "JavaScript apps and technical references", "spa",
        "Reading a web app or searching a paper?",
        "Jina found the required text on Excalidraw in all three rounds. Exa missed it in "
        "all three, yet passed every documentation check. The order also flipped on the "
        "arXiv abstract. Jina’s introductory metadata is excluded from the body we score.",
        "For a research assistant, save an author name and a phrase from the abstract as separate checks. "
        "For a UI assistant, check an action label that appears after the app has loaded. "
        "Calculate results for each workload before combining them.",
        ("csr-excalidraw", "catalog-arxiv-transformer", "docs-docker-overview"), 5,
    ),
    ("jina", "tavily"): (
        "Time to usable app text", "spa",
        "How much can a two-second deadline buy?",
        "On the first diagrams.net request, Tavily returned quickly with none of the required "
        "phrases. Jina found them after about five seconds. On Excalidraw both passed, and "
        "Tavily delivered the text in under one second. The time limit changes which results you could use.",
        "Start your timer when the agent sends a URL. Stop it only when the text contains the field "
        "the user needs. Count a fast empty response as a miss, then record any retry inside the same budget.",
        ("csr-diagramsnet", "csr-excalidraw", "docs-mdn-fetch"), 2,
    ),
    ("jina", "scraperapi"): (
        "Retail listings and large outputs", "ecommerce",
        "Can the same score hide different shopping results?",
        "Both passed four of seven store checks. Jina passed the Etsy jewelry page, while "
        "ScraperAPI returned HTTP 500 there. On eBay laptops, ScraperAPI passed with over "
        "59,000 tokens. Jina returned HTTP 200 with just 40 tokens and missed the required text.",
        "Check one category listing and one individual product for each store you support. "
        "Validate the item name, price and availability separately. The listing checks here establish "
        "page coverage only, so test the product fields before sending them into a shopping agent.",
        ("shop-etsy-jewelry", "shop-ebay-laptops", "shop-ikea-beds"), 10,
    ),
    ("exa", "tavily"): (
        "Developer docs and context length", "docs",
        "How much of the reference will fit?",
        "On the HTTPX project page both passed the first check. Exa returned 1,847 tokens and "
        "Tavily returned 12,684. On the Git rebase manual, Tavily returned over 21,000 tokens "
        "yet missed the selected text. Exa passed with a shorter response.",
        "Choose two sections of a manual that answer real support questions. Search for both before "
        "chunking and again in the chunks that reach the model. This separates a missing section at "
        "extraction time from a section lost during retrieval.",
        ("catalog-pypi-httpx", "docs-git-rebase", "docs-mdn-fetch"), 2,
    ),
    ("exa", "scraperapi"): (
        "Interactive editors and rendering", "spa",
        "Which editors need a second look?",
        "ScraperAPI recovered the required phrases on JSON Crack and diagrams.net. Exa missed some "
        "or all of them on both pages. On Mermaid Live, both passed, but the rendered ScraperAPI "
        "request took over 50 seconds. This run did not isolate the effect of rendering on its own.",
        "Start with a representative list of editors. Check for a toolbar label and an editor-specific "
        "phrase before marking each extraction complete. Try a second method on misses and measure "
        "the extra time separately. The two APIs were called independently here.",
        ("csr-jsoncrack", "csr-diagramsnet", "csr-mermaid-live"), 10,
    ),
    ("tavily", "scraperapi"): (
        "Forum feeds and research catalogs", "forum_catalog",
        "What survives a quick feed refresh?",
        "Tavily returned the selected Hacker News text in under one second. ScraperAPI needed over "
        "12 seconds. On the arXiv abstract, Tavily returned only half the required phrases and "
        "ScraperAPI found them all. Tavily also passed the Stack Overflow question that ScraperAPI missed.",
        "Separate a fast headline feed from background enrichment. For the feed, measure how many "
        "usable entries arrive before refresh. For saved references, check the author and title "
        "before adding an item to the research index.",
        ("catalog-hacker-news", "catalog-arxiv-transformer", "forum-stackoverflow-array"), 5,
    ),
}
SETTINGS = {
    "jina": "Jina Reader requested uncached content and we scored only the Markdown body.",
    "exa": "Exa Contents used <code>livecrawl=always</code>.",
    "tavily": "Tavily Extract used its default cache behavior.",
    "scraperapi": "ScraperAPI used JavaScript rendering and default cache behavior.",
}
EXTRA_CSS = """
.case {display:block;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.pass {color:var(--a)}
.miss {color:#ffc68a}
.prompt {border-left:3px solid var(--a);padding:2px 16px;margin-top:24px}
code {overflow-wrap:anywhere}
"""


def _case_cell(row: dict) -> str:
    passed = row["success"] == "True"
    status = 'HTTP ' + escape(row['http_status']) if row['http_status'] else 'No status'
    tokens = f'{int(row["returned_tokens"]):,} tokens' if row["returned_tokens"] else 'No token count'
    return (f'<td><b class="{"pass" if passed else "miss"}">{"Pass" if passed else "Miss"}</b>'
            f'<span class="case">{status} · {_time(float(row["elapsed_ms"]))}</span>'
            f'<span class="case">{tokens}</span></td>')


def _guide(key, pairs, summary, urls, pages, base_url):
    a, b = key
    name_a, name_b = NAMES[a], NAMES[b]
    slug, label = pages[key]
    topic, category, question, finding, action, examples, deadline = GUIDES[key]
    date_str = date.fromisoformat(summary["generated_at"][:10]).isoformat()
    matched = list(zip(*pairs))
    lengths = [len({r['attempt'] for r in side}) for side in matched]
    if lengths != [1 if "scraperapi" in key else 3] * 2:
        raise ValueError("Unexpected number of matched rounds")
    n = len(pairs)
    jointly = [(x, y) for x, y in pairs if x["success"] == y["success"] == "True"]
    shared = Counter((x["success"] == "True", y["success"] == "True") for x, y in pairs)
    lead = [[r for r in side if r["category"] == category] for side in matched]
    metric = lambda rows: sum(r["success"] == "True" and float(r["elapsed_ms"]) <= deadline * 1000
                              for r in rows)
    desc = (f"{label} on 35 URLs. {name_a} passed {_count(lead[0])} {CATEGORIES[category].lower()} "
            f"checks and {name_b} passed {_count(lead[1])}. Compare response times and token counts.")
    title = f"{label} | {topic}"
    metadata = ""
    if base_url:
        canonical = _link(base_url.rstrip("/") + "/" + slug)
        metadata = (f'<link rel="canonical" href="{canonical}">\n'
                    f'  <meta property="og:url" content="{canonical}">')
    if "scraperapi" in key:
        rounds = ("ScraperAPI exhausted its trial credits after one complete round. "
                  "Only round one is included for both services. Each URL was tested once per service.")
    else:
        rounds = ("Each service made three requests per URL. Repeated requests help reveal "
                  "variation on the same page and count separately in the totals.")
    headings = f'<th scope="col">{name_a}</th><th scope="col">{name_b}</th>'
    metrics = [
        ("Passed checks", [f'<strong>{sum(r["success"] == "True" for r in side)/n:.1%}</strong>'
                           f'{_count(side)}' for side in matched]),
        (f"Passed within {deadline} s", [f'{metric(side)}/{n}' for side in matched]),
        ("Median time when both passed", [
            _time(median(float(pair[i]["elapsed_ms"]) for pair in jointly)) if jointly else "—"
            for i in (0, 1)]),
    ]
    results = "".join(f'<tr><th scope="row">{name}</th><td>{x}</td><td>{y}</td></tr>'
                      for name, (x, y) in metrics)
    breakdown = []
    for cat in [category] + [c for c in CATEGORIES if c != category]:
        cells = "".join(_bar([r for r in side if r["category"] == cat]) for side in matched)
        breakdown.append(f'<tr><th scope="row">{escape(CATEGORIES[cat])}</th>{cells}</tr>')
    cases = []
    first = {x["url_id"]: (x, y) for x, y in pairs if x["attempt"] == "1"}
    for uid in examples:
        x, y = first[uid]
        host = escape(x["url"].split("/")[2])
        cases.append(f'<tr><th scope="row">{host}<span class="case">{escape(uid)}</span></th>'
                     f'{_case_cell(x)}{_case_cell(y)}</tr>')
    buttons = []
    for p in key:
        rel = "sponsored noopener" if p == "scraperapi" else "noopener"
        buttons.append(f'<a class="btn" data-provider="{p}" href="{_link(urls[p])}" '
                       f'rel="{rel}" target="_blank">Visit {NAMES[p]} ↗</a>')
    others = "".join(f'<a href="../{path}">{other}</a>' for k, (path, other) in pages.items()
                     if k != key and set(key).intersection(k))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <meta name="description" content="{escape(desc)}">
  <meta property="og:title" content="{escape(title)}">
  <meta property="og:description" content="{escape(desc)}">
  <meta property="og:type" content="article">
  {metadata}
  <style>{_STYLE}{EXTRA_CSS}</style>
</head>
<body><main>
  <nav aria-label="Benchmark"><a href="../#guides">← All benchmark guides</a>
    <time datetime="{date_str}">{date_str}</time></nav>
  <h1>{label}</h1>
  <p class="topic">{topic}</p>
  <p>On {escape(CATEGORIES[category].lower())}, {name_a} passed <b>{_count(lead[0])}</b> checks
    and {name_b} passed <b>{_count(lead[1])}</b>. The full comparison covers 35 URLs in five categories.</p>
  <div class="panel"><table aria-label="Matched results">
    <thead><tr><th scope="col">Metric</th>{headings}</tr></thead>
    <tbody>{results}</tbody></table></div>
  <p class="muted">{rounds} The {deadline}-second deadline is an example applied to recorded times.
    The medians use the same {len(jointly)} cases where both passed. Cache settings may affect timing.</p>
  <h2>{escape(question)}</h2>
  <p>{escape(finding)}</p>
  <div class="panel"><table aria-label="Examples from round one">
    <thead><tr><th scope="col">Round one</th>{headings}</tr></thead>
    <tbody>{"".join(cases)}</tbody></table></div>
  <p class="muted">Find each URL ID in the <a href="../data/attempts.csv" download>raw CSV</a>
    with attempt 1. Token counts use o200k_base and measure output length. A pass checks
    for selected phrases only. The complete page may include other useful text.</p>
  <div class="prompt"><b>Try this on your URLs</b><p>{escape(action)}</p></div>
  <h2>Which pages worked?</h2>
  <div class="panel"><table class="bars" aria-label="Successes per matched attempt">
    <thead><tr><th scope="col">Page type</th>{headings}</tr></thead>
    <tbody>{"".join(breakdown)}</tbody></table></div>
  <p>Both passed {len(jointly)} checks. {name_a} alone passed {shared[True,False]},
    {name_b} alone passed {shared[False,True]} and both missed {shared[False,False]}.</p>
  <p class="muted">We matched calls by URL and round. Each pass required HTTP 2xx, all
    preselected phrases and no detected challenge. {SETTINGS[a]} {SETTINGS[b]}
    Requests ran separately, so timing and page changes may affect comparisons.
    <a href="../llms.txt">Read the methodology</a>.</p>
  <h2>Plan your own test</h2>
  <div class="links"><a href="../#cw-heading">Estimate cost by volume</a>
    <a href="../data/summary.json">All API results (JSON)</a></div>
  <p class="muted">The benchmark may earn a commission from ScraperAPI and Firecrawl links.
    All APIs use the same scoring rules.</p>
  <div class="links">{"".join(buttons)}</div>
  <footer><h2>Related comparisons</h2><div class="links">{others}</div></footer>
</main></body></html>
"""


def build_pair_guides(site: Path, urls: dict[str, str], base_url: str) -> list[tuple[str, str]]:
    """Emit guides for v1 only. Re-review the worked examples before changing releases."""
    summary = json.loads((site / "data/summary.json").read_text(encoding="utf-8"))
    if summary.get("run_id") != RELEASE:
        return []
    if summary["min_recall"] != 1 or summary["url_count"] != 35:
        raise ValueError("Unexpected v1 benchmark criteria")
    attempts = defaultdict(list)
    with (site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            attempts[row["provider"]].append(row)
    for p in SETTINGS:
        rows, stats = attempts[p], summary["providers"][p]
        if (len(rows) != stats["attempts"] or
                sum(r["success"] == "True" for r in rows) != stats["successes"]):
            raise ValueError("Published summary and CSV disagree")
    pages = {(a, b): (f"{a}-vs-{b}/", f"{NAMES[a]} vs {NAMES[b]}") for a, b in GUIDES}
    for key, (slug, _) in pages.items():
        pairs = _paired_rows(*(attempts[p] for p in key))
        n_rounds = 1 if "scraperapi" in key else 3
        if (len(pairs) != 35 * n_rounds or len({x["url_id"] for x, _ in pairs}) != 35
                or Counter(x["category"] for x, _ in pairs) != Counter({c: 7*n_rounds for c in CATEGORIES})):
            raise ValueError("Incomplete matched v1 sample")
        html = _guide(key, pairs, summary, urls, pages, base_url)
        (site / slug).mkdir(exist_ok=True)
        (site / slug / "index.html").write_text(html, encoding="utf-8")
    return list(pages.values())

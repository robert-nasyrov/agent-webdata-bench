"""Generate five workload reports from the published, matched v1 trials."""

from __future__ import annotations

import csv
import json
from datetime import date
from html import escape
from pathlib import Path
from statistics import median

if __package__:
    from .comparisons import NAMES, _STYLE, _link
else:
    from comparisons import NAMES, _STYLE, _link


GUIDES = {
    "docs": ("documentation-extraction-apis/", "Documentation extraction APIs"),
    "spa": ("javascript-page-extraction-apis/", "JavaScript page extraction APIs"),
    "cloudflare": ("web-extraction-failure-modes/", "Web extraction failure modes"),
    "ecommerce": ("ecommerce-page-extraction-apis/", "E-commerce page extraction APIs"),
    "forum_catalog": ("forum-catalog-extraction-apis/", "Forum and catalog extraction APIs"),
}
TARGETS = {
    "docs": {
        "docs-python-asyncio": "Python asyncio", "docs-mdn-fetch": "MDN Fetch",
        "docs-postgres-select": "PostgreSQL SELECT", "docs-fastapi": "FastAPI",
        "docs-rust-install": "Rust installation", "docs-git-rebase": "Git rebase",
        "docs-docker-overview": "Docker overview",
    },
    "spa": {
        "csr-excalidraw": "Excalidraw", "csr-diagramsnet": "diagrams.net",
        "csr-telegram-web": "Telegram Web", "csr-swagger-petstore": "Swagger Petstore",
        "csr-mermaid-live": "Mermaid Live", "csr-jsoncrack": "JSON Crack",
        "csr-discord-login": "Discord login",
    },
    "cloudflare": {
        "cf-apartments-home": "Apartments.com", "cf-g2-home": "G2", "cf-glassdoor-home": "Glassdoor",
        "cf-indeed-home": "Indeed", "cf-realtor-home": "Realtor.com",
        "cf-tripadvisor-home": "Tripadvisor", "cf-trustpilot-openai": "Trustpilot",
    },
    "ecommerce": {
        "shop-bestbuy-home": "Best Buy", "shop-ebay-laptops": "eBay laptops",
        "shop-etsy-jewelry": "Etsy jewelry", "shop-ikea-beds": "IKEA beds",
        "shop-newegg-home": "Newegg", "shop-target-home": "Target", "shop-walmart-home": "Walmart",
    },
    "forum_catalog": {
        "catalog-arxiv-transformer": "arXiv abstract", "catalog-github-requests": "GitHub Requests",
        "catalog-hacker-news": "Hacker News", "catalog-lobsters": "Lobsters",
        "catalog-pypi-httpx": "PyPI HTTPX", "catalog-wikipedia-web-scraping": "Wikipedia",
        "forum-stackoverflow-array": "Stack Overflow",
    },
}
ROUNDS = {p: 1 if p == "scraperapi" else 3 for p in NAMES}
REGISTRY = ("https://github.com/robert-nasyrov/agent-webdata-bench/blob/"
            "372b2f098fc18e8898f9a4a7bdff70ad11cc368f/registry/urls_v1.yaml")


def _matched(rows):
    expected = {(group, uid, p, str(n))
                for group, targets in TARGETS.items() for uid in targets
                for p, count in ROUNDS.items() for n in range(1, count + 1)}
    by_key = {}
    addresses = {}
    for row in rows:
        uid = row["url_id"]
        key = (row["category"], uid, row["provider"], row["attempt"])
        if key not in expected or key in by_key:
            raise ValueError("Duplicate or unexpected trial in the workload data")
        if not row["url"] or addresses.setdefault(uid, row["url"]) != row["url"]:
            raise ValueError("Workload rounds must use the same URL")
        passed = (200 <= int(row["http_status"] or 0) < 300 and
                  row["blocked"] == "False" and float(row["recall"] or 0) == 1)
        if row["success"] != str(passed):
            raise ValueError("Workload result disagrees with the response criteria")
        by_key[key] = row
    if by_key.keys() != expected:
        raise ValueError("Missing trial in the workload data")
    return {group: {uid: {p: [by_key[group, uid, p, str(n)] for n in range(1, count + 1)]
                          for p, count in ROUNDS.items()} for uid in targets}
            for group, targets in TARGETS.items()}


def _wins(rows):
    return sum(r["success"] == "True" for r in rows)


def _case(group, data):
    def ratio(uid, provider):
        rows = data[uid][provider]
        return f"{_wins(rows)}/{len(rows)}"

    if group == "docs":
        return (
            "Do the installation guide and command reference survive extraction?",
            "A missing sentence can change a retrieval result",
            f"On the Git rebase reference we checked the sentence explaining what rebase does. "
            f"Tavily Extract passed {ratio('docs-git-rebase', 'tavily')} checks there and "
            f"{ratio('docs-docker-overview', 'tavily')} on the Docker introduction. "
            f"Jina Reader scored {ratio('docs-git-rebase', 'jina')} and "
            f"{ratio('docs-docker-overview', 'jina')} respectively. A successful status can still "
            "leave a retrieval system without the sentence it needs.",
            "For a documentation index, keep a small set of versioned questions with expected "
            "snippets. Include a flag name, a complete code block and the version it applies to. "
            "Run those checks after Markdown conversion and again after splitting the document into chunks.",
            "Our checks cover prose. Code indentation, parameter tables and version accuracy need "
            "separate tests. The Docker route has since changed, so this row describes the original URL.",
        )
    if group == "spa":
        return (
            "Can an API recover the text a user sees after JavaScript runs?",
            "An editor can load with almost no visible text",
            "The initial HTML of JSON Crack yielded just 72 visible text characters in our preflight. "
            f"The editor label appeared in {ratio('csr-jsoncrack', 'jina')} Jina Reader checks "
            f"and {ratio('csr-jsoncrack', 'firecrawl')} Firecrawl checks. On Excalidraw the same two "
            f"services scored {ratio('csr-excalidraw', 'jina')} and {ratio('csr-excalidraw', 'firecrawl')}. "
            "A single demo app would give an incomplete picture of support for rendered interfaces.",
            "For a client-rendered app, choose one phrase unique to the loaded screen and a second "
            "one tied to the component you need. Check them together. A title alone can survive in an "
            "empty app shell while the component is missing.",
            "The sample uses public, signed-out screens. A match confirms visible words only. "
            "It says nothing about clicking controls, authenticated content or executing a workflow.",
        )
    if group == "cloudflare":
        rows = [r for trials in data.values() for calls in trials.values() for r in calls]
        missed = sum(r["http_status"] == "200" and r["blocked"] == "False" and
                     r["success"] == "False" for r in rows)
        return (
            "What happens when a web data API returns HTTP 200 without the requested text?",
            "Count missing content separately from transport errors",
            f"Across {len(rows)} calls, {missed} returned HTTP 200 with no detected challenge "
            "and still missed at least one required phrase. On Apartments.com, Firecrawl passed "
            f"{ratio('cf-apartments-home', 'firecrawl')} checks for the selected headline. "
            "Saving only the response status would hide changes in what reached a downstream model.",
            "Track access refusals, transport failures and missing text separately. Stop on denied "
            "access. Prefer an authorized feed or a licensed data source for recurring use. When "
            "content checks fail, keep the last verified value with its timestamp or report it unavailable.",
            "These pages returned a refusal or rate limit in the direct preflight. A missing phrase "
            "can also reflect a regional variant, an edit or formatting. The counts cannot identify "
            "a specific protection system or establish permission to collect the data.",
        )
    if group == "ecommerce":
        return (
            "How reliably do shopping homepages and category pages yield useful text?",
            "A category description and a price need different checks",
            "The IKEA beds page had one descriptive phrase. Target had two navigation labels. "
            f"All providers together passed {_wins([r for calls in data['shop-ikea-beds'].values() for r in calls])}/13 "
            "IKEA checks and "
            f"{_wins([r for calls in data['shop-target-home'].values() for r in calls])}/13 Target checks. "
            "Each total includes three calls for four services and one for ScraperAPI. "
            "Differences in layout and how many phrases were required both affect the comparison.",
            "Before using an API for product monitoring, test a known SKU with a fixed locale and "
            "currency. Compare the current price, unit, variant and availability as a single record. "
            "Send an incomplete record for review before it can overwrite a valid price.",
            "These storefront checks do not validate prices or stock. The Target reference involved "
            "Jina during preflight, so it is a weaker independent check of that service.",
        )
    return (
        "Will a URL-to-Markdown API preserve author names, titles and discussion text?",
        "Paper metadata and package descriptions tell different stories",
        "For the arXiv abstract we required the paper title and the name of its first author in "
        f"the extracted body. Jina Reader passed {ratio('catalog-arxiv-transformer', 'jina')} checks "
        f"there and {ratio('catalog-pypi-httpx', 'jina')} on the HTTPX package description. "
        f"Exa Contents passed {ratio('catalog-arxiv-transformer', 'exa')} and "
        f"{ratio('catalog-pypi-httpx', 'exa')} respectively. "
        "Metadata available elsewhere in a response can disappear when an application stores only the body.",
        "For a citation pipeline, preserve structured author and title fields separately. Attach "
        "the canonical source and fetch time to each excerpt. For discussions, check whether replies "
        "remain associated with their authors before summarizing the thread.",
        "These seven pages mix different tasks. The Hacker News check uses recurring page text, "
        "so a pass gives no evidence of freshness. A pilot Firecrawl response informed the Stack "
        "Overflow check, which limits its independence.",
    )


_EXTRA = """
.scores th:first-child {width:31%}
.matrix th:first-child {width:23%}
.matrix th,.matrix td {padding:10px 7px}
thead th:nth-child(2),thead th:last-child {color:inherit}
.hits {display:inline-flex;gap:3px;margin-left:6px;vertical-align:middle}
.hits i {display:block;background:var(--a);height:10px;width:5px;border-radius:2px}
.hits .miss {background:#ffab83}
.signal {font-variant-numeric:tabular-nums;white-space:nowrap}
.result {border-left:3px solid var(--a);padding:3px 0 3px 16px;margin:20px 0}
.result b {color:var(--a)}
@media(max-width:740px){
 .matrix,.matrix tbody,.matrix tr,.matrix td,.matrix th {display:block;width:100%}
 .matrix thead {position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 .matrix th:first-child {width:100%;color:var(--a);font-weight:600;padding:10px 14px 5px}
 .matrix td {display:flex;justify-content:space-between;padding:3px 14px}
 .matrix td::before {content:attr(data-name);color:var(--muted)}
 .matrix td:last-child {padding-bottom:10px}
}
"""


def _signal(rows):
    passed = [r["success"] == "True" for r in rows]
    marks = ''.join('<i></i>' if ok else '<i class="miss"></i>' for ok in passed)
    results = ', '.join('pass' if ok else 'miss' for ok in passed)
    return (f'<span class="signal" title="{results}">{_wins(rows)}/{len(rows)}'
            f'<span class="hits" role="img" aria-label="{results}">{marks}</span></span>')


def _page(group, data, urls, base_url, day):
    path, title = GUIDES[group]
    question, headline, example, advice, limitation = _case(group, data)
    first = {p: [trials[p][0] for trials in data.values()] for p in NAMES}
    hits = {p: _wins(rows) for p, rows in first.items()}
    leaders = [NAMES[p] for p in NAMES if hits[p] == max(hits.values())]
    best = ', '.join(leaders[:-1]) + ' and ' + leaders[-1] if len(leaders) > 1 else leaders[0]
    shared = sum(all(trials[p][0]["success"] == "True" for p in NAMES) for trials in data.values())
    desc = f"{best} passed {max(hits.values())} of 7 first-round checks. {question}"
    canonical = f'<link rel="canonical" href="{_link(base_url.rstrip("/") + "/" + path)}">' if base_url else ''
    scores = []
    for p in sorted(NAMES, key=lambda p: -hits[p]):
        latencies = [float(r["elapsed_ms"]) for r in first[p] if r["success"] == "True"]
        latency = f"{median(latencies) / 1000:.2f} s" if latencies else "—"
        repeats = [r for trials in data.values() for r in trials[p][1:]]
        later = f"{_wins(repeats)}/{len(repeats)}" if repeats else "—"
        scores.append(f'<tr><th scope="row">{NAMES[p]}</th><td>{hits[p]}/7</td>'
                      f'<td>{latency}</td><td>{later}</td></tr>')
    headings = "".join(f'<th scope="col">{name}</th>' for name in NAMES.values())
    matrix = []
    for uid, label in TARGETS[group].items():
        cells = ''.join(f'<td data-name="{name}">{_signal(data[uid][p])}</td>' for p, name in NAMES.items())
        matrix.append(f'<tr data-target="{uid}"><th scope="row">{label}</th>{cells}</tr>')
    buttons = ''.join(
        f'<a class="btn" data-provider="{p}" href="{_link(urls[p])}" '
        f'rel="sponsored noopener" target="_blank">{name} ↗</a>' for p, name in NAMES.items())
    others = ''.join(f'<a href="../{slug}">{label}</a>' for slug, label in GUIDES.values() if slug != path)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | 5 APIs tested on 7 pages</title>
  <meta name="description" content="{escape(desc)}">
  {canonical}
  <style>{_STYLE}{_EXTRA}</style>
</head>
<body>
<main>
  <nav aria-label="Benchmark"><a href="../#guides">← Benchmark guides</a>
    <time datetime="{day}">{day}</time></nav>
  <h1>{title}</h1>
  <p class="topic">{question}</p>
  <p class="result"><b>{best}</b> passed <b>{max(hits.values())}/7</b> checks in the first round.
    All five services passed on {shared} of the seven pages in that round.</p>
  <h2>Same seven URLs, one call per service</h2>
  <div class="panel"><table class="scores" aria-label="Matched results and separate repeats">
    <thead><tr><th scope="col">API</th><th scope="col">Round 1</th>
    <th scope="col">Median time¹</th><th scope="col">Rounds 2–3</th></tr></thead>
    <tbody>{''.join(scores)}</tbody>
  </table></div>
  <p class="muted">¹ Median time uses successful first-round calls only. The final column counts
    follow-up calls to the same pages. ScraperAPI exhausted its trial credits after one complete round.
    Request timing and cache settings varied across services.</p>
  <h2>{headline}</h2>
  <p>{example}</p>
  <h2>Results for each page</h2>
  <p class="muted">Each fraction shows passes per attempt. The marks follow the order of calls.
    Green means pass and orange means miss. A miss includes errors and incomplete text.</p>
  <div class="panel"><table class="matrix" aria-label="All trials by page and service">
    <thead><tr><th scope="col">Page</th>{headings}</tr></thead>
    <tbody>{''.join(matrix)}</tbody>
  </table></div>
  <h2>What to test on your own URLs</h2>
  <p>{advice}</p>
  <p>{limitation}</p>
  <p class="muted">A pass requires HTTP 2xx, no detected challenge and all preselected phrases.
    These seven examples are a small sample. The phrase checks measure a subset of the text and
    cannot establish the completeness of a page. In the CSV, filter the category column by
    <code>{group}</code> and select attempt 1 to reproduce the matched round.</p>
  <div class="links"><a href="../data/attempts.csv" download>Download attempts (CSV)</a>
    <a href="{REGISTRY}">Source URLs and phrases</a><a href="../#cw-heading">Estimate API costs</a></div>
  <h2>Explore the five APIs</h2>
  <p class="muted">Purchases through the Firecrawl and ScraperAPI links may earn us a commission.
    The same scoring rules apply to every provider.</p>
  <div class="links">{buttons}</div>
  <footer><div class="links">{others}</div></footer>
</main>
</body>
</html>
"""


def build_workload_guides(site: Path, urls: dict[str, str], base_url: str) -> list[tuple[str, str]]:
    """Build the v1 workload pages, keeping their examples tied to the measured release."""
    summary = json.loads((site / "data/summary.json").read_text(encoding="utf-8"))
    if summary.get("run_id") != "v1-2026-12-25-clean":
        return []
    if summary["min_recall"] != 1 or summary["url_count"] != 35:
        raise ValueError("Workload guides require the original 35-page benchmark and full recall")
    with (site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as stream:
        groups = _matched(csv.DictReader(stream))
    day = date.fromisoformat(summary["generated_at"][:10]).isoformat()
    for group, (path, _) in GUIDES.items():
        report = _page(group, groups[group], urls, base_url, day)
        (site / path).mkdir(exist_ok=True)
        (site / path / "index.html").write_text(report, encoding="utf-8")
    return list(GUIDES.values())

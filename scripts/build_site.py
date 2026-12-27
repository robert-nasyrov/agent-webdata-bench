"""Generate static public benchmark site, raw CSV/JSON exports, llms.txt, and robots.txt."""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import shutil
from pathlib import Path
from typing import Any

import yaml
if __package__:
    from .comparisons import build_comparisons
    from .cost_widget import render_cost_widget
    from .pair_guides import build_pair_guides
    from .workload_guides import build_workload_guides
    from .measurement_guides import build_measurement_guides
    from .choice_guides import build_choice_guides
    from .storefront import render_checker
else:
    from comparisons import build_comparisons
    from cost_widget import render_cost_widget
    from pair_guides import build_pair_guides
    from workload_guides import build_workload_guides
    from measurement_guides import build_measurement_guides
    from choice_guides import build_choice_guides
    from storefront import render_checker

ROOT = Path(__file__).resolve().parents[1]
METRICA_TAG = 115854295


def estimate(pid, stats, summary):
    """Keep the raw release intact. Apply the documented billing correction only to v1."""
    if pid == "firecrawl" and summary.get("run_id") == "v1-2026-12-25-clean":
        return 1.41
    return stats.get("effective_cost_per_1k_success_usd")

CAT_LABELS = {
    "docs": "Docs",
    "spa": "SPA / CSR",
    "cloudflare": "Anti-bot / CF",
    "ecommerce": "E-commerce",
    "forum_catalog": "Forums & Catalogs",
}

CAT_ORDER = ("docs", "spa", "cloudflare", "ecommerce", "forum_catalog")

CACHE_NOTE = {
    "firecrawl": "maxAge: 0 (live)",
    "jina": "X-No-Cache: true",
    "exa": "maxAgeHours: 0 + round-robin",
    "tavily": "default (no bypass param)",
    "scraperapi": "render=true (live)",
    "oxylabs": "run_js=true (quota blocked)",
}

SECRET_RE = re.compile(r"(api_key=|fc-|tvly-|sk-)[A-Za-z0-9_\-]{8,}", re.I)


def _fmt_pct(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:.1f}%"


def _fmt_ms(v: float | None) -> str:
    return "—" if v is None else f"{v:,.0f} ms"


def _fmt_usd(v: float | None) -> str:
    return "—" if v is None else f"${v:.3f}"


def _fmt_ov(v: float | None) -> str:
    return "—" if v is None else f"{v:.2f}×"


def _heat_class(rate: float | None) -> str:
    if rate is None:
        return "heat-na"
    if rate >= 0.9:
        return "heat-high"
    if rate >= 0.7:
        return "heat-mid"
    if rate >= 0.45:
        return "heat-low"
    return "heat-bad"


def _sanitize_error(err: str | None) -> str:
    if not err:
        return ""
    return SECRET_RE.sub(r"\1***", str(err))[:240]


def export_public_data(run_dir: Path, out_data: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    out_data.mkdir(parents=True, exist_ok=True)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    raw_rows = [
        json.loads(line)
        for line in (run_dir / "attempts.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    public_summary = {
        k: summary.get(k)
        for k in (
            "run_id",
            "generated_at",
            "attempts_per_pair",
            "attempt_order",
            "url_count",
            "min_recall",
            "skipped",
            "providers",
        )
    }
    (out_data / "summary.json").write_text(
        json.dumps(public_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    cols = [
        "ts",
        "provider",
        "url_id",
        "category",
        "url",
        "attempt",
        "http_status",
        "success",
        "blocked",
        "recall",
        "elapsed_ms",
        "returned_tokens",
        "baseline_tokens",
        "token_overhead",
        "truncated",
        "error",
    ]
    with (out_data / "attempts.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in raw_rows:
            row = {c: r.get(c) for c in cols}
            row["error"] = _sanitize_error(row.get("error"))
            w.writerow(row)

    return public_summary, raw_rows


def build_findings(summary: dict[str, Any], baseline_count: int) -> list[str]:
    provs = summary.get("providers") or {}
    if not provs:
        return ["No completed provider runs yet."]
    items = list(provs.items())
    best_sr = max(items, key=lambda kv: kv[1].get("success_rate") or -1)
    with_cost = [(k, v) for k, v in items if v.get("effective_cost_per_1k_success_usd") is not None]
    best_cost = min(with_cost, key=lambda kv: kv[1]["effective_cost_per_1k_success_usd"]) if with_cost else None
    with_p50 = [(k, v) for k, v in items if v.get("p50_ms_success") is not None]
    fastest = min(with_p50, key=lambda kv: kv[1]["p50_ms_success"]) if with_p50 else None
    with_ov = [(k, v) for k, v in items if v.get("median_token_overhead_success") is not None]
    cleanest = min(with_ov, key=lambda kv: kv[1]["median_token_overhead_success"]) if with_ov else None

    findings = [
        f"Highest live success rate: <strong>{html.escape(best_sr[0])}</strong> at "
        f"<strong>{_fmt_pct(best_sr[1].get('success_rate'))}</strong> "
        f"({best_sr[1].get('successes')}/{best_sr[1].get('attempts')} attempts)."
    ]
    if best_cost:
        findings.append(
            f"Lowest effective cost per 1,000 successful pages: <strong>{html.escape(best_cost[0])}</strong> "
            f"at <strong>{_fmt_usd(best_cost[1]['effective_cost_per_1k_success_usd'])}</strong>."
        )
    if fastest:
        findings.append(
            f"Fastest median latency on successful responses: <strong>{html.escape(fastest[0])}</strong> "
            f"at <strong>{_fmt_ms(fastest[1]['p50_ms_success'])}</strong> "
            f"(p95: {_fmt_ms(fastest[1].get('p95_ms_success'))})."
        )
    if cleanest:
        findings.append(
            f"Cleanest Markdown vs. {baseline_count} clean baselines: <strong>{html.escape(cleanest[0])}</strong> "
            f"at <strong>{_fmt_ov(cleanest[1]['median_token_overhead_success'])}</strong> median token overhead."
        )
    trunc_notes = [
        f"{k} ({v['truncated_successes']})"
        for k, v in sorted(items)
        if (v.get("truncated_successes") or 0) > 0
    ]
    if trunc_notes:
        findings.append(
            "Truncated 'successful' extractions (token_overhead &lt; 0.50×): "
            f"<strong>{html.escape(', '.join(trunc_notes))}</strong>."
        )
    return findings


def render_llms_txt(
    summary: dict[str, Any],
    providers_meta: dict[str, dict],
    baseline_count: int,
    *,
    site_url: str = "",
    repo_url: str = "",
) -> str:
    lines = [
        "# Agent Web-Data API Benchmark (v1)",
        "",
        "> Independent, reproducible live benchmark measuring URL-to-Markdown APIs for AI agents: success rate, latency (success-only p50/p95), token overhead vs clean HTML baselines, and effective cost per 1,000 successful pages.",
        "",
        f"- Generated: {summary.get('generated_at', '')}",
        f"- URLs tested: {summary.get('url_count')} unique domains (5 categories)",
        f"- Attempts per provider x URL: {summary.get('attempts_per_pair')} ({summary.get('attempt_order', 'round_robin')})",
        f"- Clean baselines for token_overhead: {baseline_count} (tiktoken o200k_base)",
        f"- Raw data: {site_url.rstrip('/')}/data/summary.json, {site_url.rstrip('/')}/data/attempts.csv",
    ]
    if site_url:
        lines.append(f"- Site URL: {site_url}")
    if repo_url:
        lines.append(f"- Repository: {repo_url}")
        lines.append(f"- [Offline Python checker for text and JSON]({repo_url.rstrip('/')}/blob/main/docs/check-extraction.md)")
    lines.extend([
        "",
        "## Summary Table",
        "",
        "| Provider | Success Rate | p50 / p95 (ms, success only) | Token Overhead | Truncated | Effective $/1k success |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    provs = summary.get("providers") or {}
    for pid, st in sorted(provs.items(), key=lambda kv: -(kv[1].get("success_rate") or 0)):
        name = providers_meta.get(pid, {}).get("name", pid)
        lines.append(
            f"| {name} | {_fmt_pct(st.get('success_rate'))} ({st.get('successes')}/{st.get('attempts')}) "
            f"| {_fmt_ms(st.get('p50_ms_success'))} / {_fmt_ms(st.get('p95_ms_success'))} "
            f"| {_fmt_ov(st.get('median_token_overhead_success'))} "
            f"| {st.get('truncated_successes', 0)} "
            f"| {_fmt_usd(estimate(pid, st, summary))} |"
        )
    lines.extend([
        "",
        "## Methodology",
        "",
        "- Endpoint class: single URL scrape to Markdown only (no search endpoints).",
        "- Success rule: HTTP 2xx, no block-page markers without recall, and 100% of pre-registered evergreen body anchors present.",
        "- Latency & token medians are calculated strictly on successful attempts so fast 403/empty failures never inflate speed.",
        "- Cache bypass: Firecrawl `maxAge: 0`, Jina `X-No-Cache: true`, Exa `maxAgeHours: 0` with round-robin URL order.",
        "- Billing on failures: ScraperAPI does not bill failed requests; Firecrawl support confirmed (2026-12-25) that empty results and 401/403/429 are not billed while 404/500 and HTTP 200 soft-failures consume 1 credit (101 billed credits for 91 clean hits in v1 ≈ $1.410/1k effective; v2 runner will bill per HTTP status).",
        "- Partial / pending providers: ScraperAPI reflects round 1 (35/35 URLs) before free-trial credits exhausted in round 2. Oxylabs Web API (free account returned 429 QUOTA_EXCEEDED), Decodo and Bright Data are queued for v2.",
        "",
    ])
    return "\n".join(lines)


def render_html(
    summary: dict[str, Any],
    total_attempts: int,
    providers_meta: dict[str, dict],
    urls_meta: list[dict],
    baseline_count: int,
    *,
    site_url: str = "",
    repo_url: str = "",
    form_action: str = "",
    comparisons: list[tuple[str, str]] | None = None,
    studies: list[tuple[str, str]] | None = None,
    workloads: list[tuple[str, str]] | None = None,
    choices: list[tuple[str, str]] | None = None,
) -> str:
    provs = summary.get("providers") or {}
    sorted_provs = sorted(provs.items(), key=lambda kv: -(kv[1].get("success_rate") or 0))
    gen_date = (summary.get("generated_at") or "")[:10]
    url_count = summary.get("url_count", len(urls_meta))
    findings = build_findings(summary, baseline_count)
    def guide_group(name, links):
        if not links:
            return ""
        cards = "".join(f'<a class="guide" href="{html.escape(path)}">{html.escape(label)} <span aria-hidden="true">→</span></a>'
                        for path, label in links)
        return f'<h2>{name}</h2><nav aria-label="{name}">{cards}</nav>'

    comparisons_nav = ('<section id="guides" class="guides">' + guide_group("Choose a scraping API", choices)
                       + guide_group("How the APIs performed", studies)
                       + guide_group("Choose by page type", workloads)
                       + guide_group("Compare two APIs", comparisons) + '</section>')
    jumps = ('<nav class="jumps" aria-label="Jump to"><a href="#leaderboard">Results ↓</a>'
             '<a href="#demo">Try the free demo ↓</a>'
             '<a href="#offline-checker">Offline checker · $9 ↓</a>'
             '<a href="#cw-heading">Cost calculator ↓</a><a href="#guides">Reports and comparisons ↓</a>'
             '<a href="#method">Methodology ↓</a></nav>')

    base_url = site_url.rstrip("/") + "/" if site_url else ""
    json_ld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "Agent Web-Data API Benchmark v1",
        "description": (
            f"Live reproducible benchmark of AI web-data extraction APIs across {url_count} unique domains "
            f"({total_attempts} live attempts): success rate, latency, token overhead, and effective cost per 1,000 successful pages."
        ),
        "dateModified": gen_date,
        "measurementTechnique": "Round-robin live HTTP API requests, pre-registered anchor recall, tiktoken o200k_base token overhead against cleaned HTML baselines.",
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{base_url}data/summary.json"},
            {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{base_url}data/attempts.csv"},
        ],
    }
    if site_url:
        json_ld["url"] = site_url
    canonical_tag = f'  <link rel="canonical" href="{html.escape(site_url)}" />\n' if site_url else ""

    rows_html = []
    for pid, st in sorted_provs:
        pm = providers_meta.get(pid, {})
        name = html.escape(pm.get("name", pid))
        link = html.escape(pm.get("affiliate_url") or pm.get("pricing_url") or pm.get("docs_url") or "#")
        sr = st.get("success_rate")
        bill_fail = st.get("billing_on_failed_attempts")
        bill_label = "Some" if pid == "firecrawl" else ("No" if bill_fail is False else ("Yes" if bill_fail is True else "Unverified"))
        price = estimate(pid, st, summary)
        rel = "sponsored noopener" if pm.get("affiliate_url") else "noopener"
        cache_lbl = html.escape(CACHE_NOTE.get(pid, "unknown"))
        rows_html.append(
            f"""<tr data-sr="{sr if sr is not None else -1}"
                    data-p50="{st.get('p50_ms_success') or 999999}"
                    data-ov="{st.get('median_token_overhead_success') or 999}"
                    data-cost="{price or 999}">
              <td class="prov">
                <a href="{link}" data-provider="{html.escape(pid)}" target="_blank" rel="{rel}">{name} ↗</a>
                <span class="sub">{cache_lbl}</span>
              </td>
              <td><strong>{_fmt_pct(sr)}</strong> <span class="muted">({st.get('successes')}/{st.get('attempts')})</span></td>
              <td>{_fmt_ms(st.get('p50_ms_success'))} <span class="muted">/ {_fmt_ms(st.get('p95_ms_success'))}</span></td>
              <td>{_fmt_ov(st.get('median_token_overhead_success'))} <span class="muted">({st.get('truncated_successes', 0)} trunc)</span></td>
              <td><strong>{_fmt_usd(price)}</strong> <span class="muted">failed calls billed: {bill_label}</span></td>
            </tr>"""
        )

    matrix_rows = []
    for pid, st in sorted_provs:
        pm = providers_meta.get(pid, {})
        name = html.escape(pm.get("name", pid))
        bc = st.get("by_category") or {}
        cells = [f'<td class="prov-sm">{name}</td>']
        for cat in CAT_ORDER:
            cs = bc.get(cat) or {}
            rate = cs.get("success_rate")
            cls = _heat_class(rate)
            detail = f"{cs.get('successes', 0)}/{cs.get('attempts', 0)}" if cs else "—"
            cells.append(f'<td class="heat {cls}"><strong>{_fmt_pct(rate)}</strong><span>{detail}</span></td>')
        matrix_rows.append("<tr>" + "".join(cells) + "</tr>")

    cat_headers = "".join(f"<th>{html.escape(CAT_LABELS[c])}</th>" for c in CAT_ORDER)
    findings_html = "".join(f"<li>{item}</li>" for item in findings)

    domain_groups = []
    for cat in CAT_ORDER:
        items = [u for u in urls_meta if u.get("category") == cat]
        lis = "".join(
            f'<li><a href="{html.escape(u["url"])}" target="_blank" rel="noopener">{html.escape(u["id"])}</a></li>'
            for u in items
        )
        domain_groups.append(
            f'<div class="card"><h3>{html.escape(CAT_LABELS[cat])} ({len(items)})</h3><ul class="urls">{lis}</ul></div>'
        )

    repo_btn = (
        f'<a class="dl" href="{html.escape(repo_url.rstrip("/"))}/blob/main/docs/check-extraction.md">Check your own results with Python</a>'
        f'<a class="dl" href="{html.escape(repo_url)}" target="_blank" rel="noopener">View on GitHub</a>'
        if repo_url
        else ""
    )
    if form_action:
        newsletter_html = (
            f'<form action="{html.escape(form_action)}" method="POST" style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px;">'
            '<input type="email" name="email" aria-label="Email for benchmark updates" required placeholder="you@company.com" '
            'style="flex:1;min-width:220px;background:#0c0f14;color:#e8edf5;border:1px solid #252d3b;border-radius:8px;padding:8px 12px;font-size:14px;" />'
            '<button type="submit" class="btn active" style="padding:8px 16px;">Get benchmark updates</button>'
            '</form><p id="signup-status" role="status" aria-live="polite"></p>'
        )
    elif repo_url:
        releases_url = html.escape(repo_url.rstrip("/") + "/releases")
        newsletter_html = (
            f'<p style="margin:0;"><a class="dl" href="{releases_url}" target="_blank" rel="noopener">Watch releases on GitHub</a> '
            '<span class="muted" style="margin-left:8px;">Or plug a Formspree/Buttondown endpoint via <code>--form-action</code>.</span></p>'
        )
    else:
        newsletter_html = (
            '<p class="muted" style="margin:0;">Newsletter signup endpoint placeholder — connect Buttondown/Formspree via '
            '<code>--form-action</code> before posting publicly, or watch the GitHub repository releases.</p>'
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Web Scraping API Benchmark | URL to Markdown for AI Agents</title>
  <meta name="description" content="Compare Firecrawl, Jina Reader, Exa, Tavily and ScraperAPI on {url_count} domains. Explore {total_attempts} requests, latency, missing text, token counts and a cost calculator." />
  <meta property="og:title" content="Web scraping API benchmark for AI agents" />
  <meta property="og:description" content="{total_attempts} requests across {url_count} domains. Compare extracted text, speed, token usage and cost on the same pages." />
{canonical_tag}  <link rel="alternate" type="text/plain" href="llms.txt" title="LLM Summary" />
  <script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>
  <style>
    :root {{
      --bg: #0c0f14;
      --panel: #141922;
      --line: #252d3b;
      --text: #e8edf5;
      --muted: #93a0b5;
      --accent: #4dd0a8;
      --accent-soft: rgba(77, 208, 168, 0.14);
      --warn: #f4b740;
      --bad: #e36565;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      line-height: 1.55;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 36px 20px 64px; }}
    header {{ margin-bottom: 32px; }}
    .eyebrow {{
      display: inline-block;
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
      background: var(--accent-soft);
      padding: 4px 10px;
      border-radius: 999px;
      margin-bottom: 12px;
    }}
    h1 {{ font-size: clamp(28px, 4vw, 42px); margin: 0 0 12px; letter-spacing: -0.02em; }}
    h2 {{ font-size: 20px; margin: 36px 0 12px; }}
    h3 {{ font-size: 14px; margin: 0 0 8px; color: var(--accent); }}
    .lead {{ color: var(--muted); max-width: 780px; margin: 0; font-size: 16px; }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin: 24px 0 28px;
    }}
    .stat {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .stat b {{ display: block; font-size: 22px; }}
    .stat span {{ font-size: 12px; color: var(--muted); }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
    .btn {{
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 6px 12px;
      font-size: 13px;
      cursor: pointer;
    }}
    .btn.active, .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
    .table-wrap {{
      overflow-x: auto;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 12px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid var(--line); }}
    th {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
    tr:last-child td {{ border-bottom: 0; }}
    .prov a {{ color: var(--text); font-weight: 600; text-decoration: none; }}
    .prov a:hover {{ color: var(--accent); text-decoration: underline; }}
    .sub {{ display: block; font-size: 11px; color: var(--muted); }}
    .muted {{ color: var(--muted); font-size: 12px; }}
    .prov-sm {{ font-weight: 600; white-space: nowrap; }}
    .heat {{ text-align: center; min-width: 96px; }}
    .heat span {{ display: block; font-size: 11px; opacity: 0.85; }}
    .heat-high {{ background: rgba(77, 208, 168, 0.22); color: #b7f5e1; }}
    .heat-mid {{ background: rgba(77, 208, 168, 0.10); color: #d8f2ea; }}
    .heat-low {{ background: rgba(244, 183, 64, 0.18); color: #f8dfa3; }}
    .heat-bad {{ background: rgba(227, 101, 101, 0.20); color: #f7c0c0; }}
    .heat-na {{ color: var(--muted); }}
    .box {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 18px 20px;
      margin-top: 16px;
    }}
    .box ul {{ margin: 8px 0 0; padding-left: 18px; }}
    .box li {{ margin-bottom: 6px; }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 12px;
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 14px;
    }}
    .urls {{ list-style: none; padding: 0; margin: 0; font-size: 12px; }}
    .urls li {{ margin-bottom: 4px; }}
    .urls a {{ color: var(--muted); text-decoration: none; }}
    .urls a:hover {{ color: var(--accent); }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }}
    .dl {{
      display: inline-block;
      border: 1px solid var(--accent);
      color: var(--accent);
      text-decoration: none;
      padding: 7px 14px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
    }}
    .dl:hover {{ background: var(--accent-soft); }}
    .guides nav {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(min(225px,100%),1fr)); gap:12px }}
    .guide {{ display:flex; align-items:center; justify-content:space-between; gap:8px; padding:15px; color:var(--text); background:var(--panel); border:1px solid var(--line); border-radius:10px; font-size:14px; text-decoration:none; font-weight:600 }}
    .guide span, .guide:hover, .affiliate a {{ color:var(--accent) }}
    .guide:hover {{ border-color:var(--accent) }}
    .jumps {{ display:flex; flex-wrap:wrap; gap:8px 22px; margin-top:20px }}
    .jumps a {{ text-decoration:none; font-weight:600; font-size:14px; color:var(--accent) }}
    .jumps a:hover {{ text-decoration:underline }}
    [id] {{ scroll-margin-top:16px }}
    .affiliate {{ font-size:13px; color:var(--muted); margin:8px 0 16px }}
    @media (max-width:540px) {{ .wrap {{ padding:20px 14px 32px }} .stats {{ grid-template-columns:1fr 1fr }} .stat {{ padding:10px }} .stat span {{ overflow-wrap:anywhere }} }}
    footer {{ margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12px; }}
    code {{ background: #1e2633; padding: 2px 5px; border-radius: 4px; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <span class="eyebrow">Benchmark v1 · Tested {gen_date}</span>
      <h1>Agent Web-Data API Benchmark</h1>
      <p class="lead">
        Independent, reproducible comparison of URL-to-Markdown APIs for AI agents.
        We checked whether each response contained the expected text and measured how long it took.
        ScraperAPI completed one round before its trial ran out. The other four APIs completed three.
      </p>
      <div class="stats">
        <div class="stat"><b>{total_attempts}</b><span>Live API attempts</span></div>
        <div class="stat"><b>{url_count}</b><span>Unique domains (5 categories)</span></div>
        <div class="stat"><b>{len(sorted_provs)}</b><span>Active providers benchmarked</span></div>
        <div class="stat"><b>{baseline_count}</b><span>Clean baselines (<code>o200k_base</code>)</span></div>
      </div>
      {jumps}
    </header>

    <h2>Overall leaderboard</h2>
    <p class="affiliate">We may earn a commission through Firecrawl and ScraperAPI links. Every provider is scored by the same rules. <a href="#method">How we tested</a></p>
    <div class="controls" aria-label="Sort leaderboard">
      <button class="btn active" data-sort="sr" data-dir="desc">Sort: Success rate</button>
      <button class="btn" data-sort="cost" data-dir="asc">Sort: Effective $/1k</button>
      <button class="btn" data-sort="p50" data-dir="asc">Sort: Fastest p50</button>
      <button class="btn" data-sort="ov" data-dir="asc">Sort: Cleanest tokens</button>
    </div>
    <div class="table-wrap">
      <table id="leaderboard">
        <thead>
          <tr>
            <th>Provider</th>
            <th>Success Rate</th>
            <th>p50 / p95 (success)</th>
            <th>Token Overhead</th>
            <th>Effective $/1k</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows_html)}
        </tbody>
      </table>
    </div>

    {(ROOT / "scripts/demo.html").read_text(encoding="utf-8").strip()}
    {render_checker("")}
    {render_cost_widget(summary).strip()}
    {comparisons_nav}
    <h2>Success Rate by Category</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Provider</th>{cat_headers}</tr>
        </thead>
        <tbody>
          {"".join(matrix_rows)}
        </tbody>
      </table>
    </div>

    <h2>Key Findings (v1)</h2>
    <div class="box">
      <ul>{findings_html}</ul>
    </div>

    <h2 id="method">Open Methodology &amp; Caveats</h2>
    <div class="box">
      <ul>
        <li><strong>Single endpoint class:</strong> URL scrape to Markdown only (no search APIs).</li>
        <li><strong>Success rule:</strong> HTTP 2xx, no block-page challenge, and 100% of pre-registered evergreen body anchors matched after NFKC/inline-Markdown normalization.</li>
        <li><strong>Latency &amp; token medians:</strong> computed strictly across <code>success == true</code> attempts so fast 403/empty failures never skew speed.</li>
        <li><strong>Cache control:</strong> Firecrawl sends <code>maxAge: 0</code>, Jina sends <code>X-No-Cache: true</code>, Exa sends <code>maxAgeHours: 0</code> with round-robin URL iteration; Tavily Extract exposes no documented cache bypass parameter.</li>
        <li><strong>Token overhead:</strong> <code>returned_tokens / baseline_tokens</code> using <code>tiktoken o200k_base</code> against {baseline_count} cleaned direct-HTTP baselines; responses below <code>0.50×</code> are flagged as truncated.</li>
        <li><strong>Billing nuance (vendor-confirmed 2026-12-25):</strong> Firecrawl confirmed Hobby monthly <code>$1.27/1k</code> (<code>$1.07/1k</code> annual) and <code>maxAge: 0</code> live fetch; empty results and <code>401/403/429</code> are not billed, while <code>404/500</code> and HTTP <code>200</code> soft-failures consume 1 credit (in v1: 101 billed calls for 91 clean hits ≈ <code>$1.410/1k</code>; v2 will calculate exact per-status billing).</li>
        <li><strong>Pending / partial providers:</strong> ScraperAPI reflects 1 full round (35 unique domains) completed before its free-trial credits exhausted on attempt 43 (rounds 2–3 excluded from aggregates so exhausted-quota 403s do not distort success rate). Oxylabs Web API (free account returned <code>429 QUOTA_EXCEEDED</code>), Decodo, and Bright Data are queued for v2 once trial credits are active.</li>
        <li>Raw v1 exports retain the original Firecrawl estimate of $1.27. The table and calculator include billed responses that missed the required text.</li>
      </ul>
      <div class="actions">
        <a class="dl" href="data/summary.json">Download summary.json</a>
        <a class="dl" href="data/attempts.csv">Download attempts.csv</a>
        <a class="dl" href="llms.txt">Read llms.txt</a>
        {repo_btn}
      </div>
    </div>

    <h2 id="updates">Benchmark updates</h2>
    <div class="box">
      <p style="margin:0 0 8px;">Get an email when we publish new results. We use Formspree to collect your email for these updates.</p>
      {newsletter_html}
    </div>

    <h2>Test Suite ({url_count} Unique Domains)</h2>
    <div class="grid">
      {"".join(domain_groups)}
    </div>

    <footer>
      Agent Web-Data API Benchmark · Run ID <code>{html.escape(str(summary.get('run_id', '')))}</code> · Data released for reproducible inspection. Free-tier runs may differ from enterprise SLA tiers.
    </footer>
  </div>
  <script>
    const buttons = document.querySelectorAll('.btn[data-sort]');
    const tbody = document.querySelector('#leaderboard tbody');
    buttons.forEach(btn => {{
      btn.addEventListener('click', () => {{
        buttons.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const key = btn.dataset.sort;
        const dir = btn.dataset.dir === 'asc' ? 1 : -1;
        const rows = Array.from(tbody.querySelectorAll('tr'));
        rows.sort((a, b) => (parseFloat(a.dataset[key]) - parseFloat(b.dataset[key])) * dir);
        rows.forEach(r => tbody.appendChild(r));
      }});
    }});
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build static benchmark website")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", help="results run directory")
    source.add_argument("--from-public", action="store_true", help="Use the checked-in v1 exports")
    parser.add_argument("--urls", default="registry/urls_v1.yaml")
    parser.add_argument("--out", default="site")
    parser.add_argument("--site-url", default="https://robert-nasyrov.github.io/agent-webdata-bench/")
    parser.add_argument("--repo-url", default="https://github.com/robert-nasyrov/agent-webdata-bench")
    parser.add_argument("--form-action", default="https://formspree.io/f/mkjbkola")
    args = parser.parse_args(argv)

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    urls_path = Path(args.urls)
    if not urls_path.is_absolute():
        urls_path = ROOT / urls_path

    providers_doc = yaml.safe_load((ROOT / "registry" / "providers.yaml").read_text(encoding="utf-8"))
    providers_meta = {p["id"]: p for p in (providers_doc.get("providers") or [])}
    urls_meta = yaml.safe_load(urls_path.read_text(encoding="utf-8")).get("urls") or []
    manifest_path = ROOT / "baselines" / "manifest.json"
    baseline_count = 0
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        baseline_count = sum(1 for v in (manifest.get("urls") or {}).values() if v.get("status") == "ok")

    out_dir.mkdir(parents=True, exist_ok=True)
    if args.from_public:
        data = ROOT / "site/data"
        out_data = out_dir / "data"
        if data.resolve() != out_data.resolve():
            out_data.mkdir(parents=True, exist_ok=True)
            for file in ("summary.json", "attempts.csv"):
                shutil.copyfile(data / file, out_data / file)
        summary = json.loads((data / "summary.json").read_text(encoding="utf-8"))
        with (data / "attempts.csv").open(encoding="utf-8-sig", newline="") as stream:
            raw_rows = list(csv.DictReader(stream))
    else:
        summary, raw_rows = export_public_data(ROOT / args.run, out_dir / "data")
    targets = {pid: pm.get("affiliate_url") or pm.get("pricing_url") or pm.get("docs_url")
               for pid, pm in providers_meta.items()}
    comparisons = build_comparisons(out_dir, targets, args.site_url)
    comparisons.extend(build_pair_guides(out_dir, targets, args.site_url))
    studies = build_measurement_guides(out_dir, targets, args.site_url)
    workloads = build_workload_guides(out_dir, targets, args.site_url)
    choices = build_choice_guides(out_dir, targets, args.site_url)
    pages = choices + studies + workloads + comparisons
    if len(set(path for path, _ in pages)) != len(pages):
        raise ValueError("Duplicate report URL")

    (out_dir / "index.html").write_text(
        render_html(
            summary,
            len(raw_rows),
            providers_meta,
            urls_meta,
            baseline_count,
            site_url=args.site_url,
            repo_url=args.repo_url,
            form_action=args.form_action,
            comparisons=comparisons, studies=studies, workloads=workloads, choices=choices,
        ),
        encoding="utf-8",
    )
    (out_dir / "llms.txt").write_text(
        render_llms_txt(
            summary,
            providers_meta,
            baseline_count,
            site_url=args.site_url,
            repo_url=args.repo_url,
        ),
        encoding="utf-8",
    )
    (out_dir / "robots.txt").write_text(
        "\n".join([
            "User-agent: *",
            "Allow: /",
            "",
            "User-agent: GPTBot",
            "Allow: /",
            "",
            "User-agent: OAI-SearchBot",
            "Allow: /",
            "",
            "User-agent: PerplexityBot",
            "Allow: /",
            "",
            "User-agent: ClaudeBot",
            "Allow: /",
            "",
        ]),
        encoding="utf-8",
    )
    if args.site_url:
        base = args.site_url.rstrip("/") + "/"
        urls = [base] + [base + path for path, _ in pages]
        entries = "".join(f"  <url><loc>{html.escape(url)}</loc></url>\n" for url in urls)
        (out_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + entries + "</urlset>\n", encoding="utf-8")
        with (out_dir / "robots.txt").open("a", encoding="utf-8") as out:
            out.write(f"\nSitemap: {base}sitemap.xml\n")
        with (out_dir / "llms.txt").open("a", encoding="utf-8") as out:
            for heading, group in (("Choosing an API", choices), ("Extraction studies", studies),
                                   ("Page types", workloads), ("Matched comparisons", comparisons)):
                if group:
                    out.write(f"\n## {heading}\n\n" + "".join(f"- [{label}]({base}{path})\n" for path, label in group))
    consent = (ROOT / "scripts/consent.html").read_text(encoding="utf-8")
    for path in [""] + [slug for slug, _ in pages]:
        file = out_dir / path / "index.html"
        prefix = "../" if path else ""
        report = html.escape(path.rstrip("/") or "home")
        snippet = (f'<link rel="stylesheet" href="{prefix}consent.css">\n'
                   f'<script defer src="{prefix}metrica.js" data-metrica="{METRICA_TAG}" data-report="{report}"></script>\n'
                   f'<script defer src="{prefix}measure.js" data-report="{report}"></script>')
        markup = file.read_text(encoding="utf-8")
        if not path:
            snippet = ('<link rel="stylesheet" href="demo.css">\n'
                       '<script defer src="demo.js"></script>\n' + snippet)
        if 'id="offline-checker"' in markup:
            snippet = f'<link rel="stylesheet" href="{prefix}storefront.css">\n' + snippet
        if markup.count("</head>") != 1 or markup.count("</body>") != 1:
            raise ValueError(f"Incomplete HTML document in {file.name}")
        file.write_text(markup.replace("</head>", snippet + "\n</head>")
                       .replace("</body>", consent + "\n</body>"), encoding="utf-8")
    for asset in ("measure.js", "metrica.js", "consent.css", "storefront.css", "demo.css", "demo.js"):
        (out_dir / asset).write_bytes((ROOT / "scripts" / asset).read_bytes())
    print(f"site built -> {out_dir} ({len(raw_rows)} attempts, {baseline_count} baselines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

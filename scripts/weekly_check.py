"""Audit the published v1 files and optionally run a separate, keyless docs probe.

No secrets or .env files, provider credentials, paid fallbacks or automatic publishing.
Run from the repository with "python scripts/weekly_check.py --online --jina-limit 1".
Omit both options for a fully offline consistency check.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import median
import sys
import time
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
BASE = "https://robert-nasyrov.github.io/agent-webdata-bench/"
sys.path.insert(0, str(ROOT / "src"))
from awb.metrics import is_truncated, judge, token_count, token_overhead  # noqa: E402

# Deliberately independent of the data under review. Never infer a smaller expected
# sample from the available rows, or send an arbitrary registry URL to Reader.
ROUNDS = {"firecrawl": 3, "jina": 3, "exa": 3, "tavily": 3, "scraperapi": 1}
DOCS = {
    "docs-python-asyncio": "https://docs.python.org/3/library/asyncio.html",
    "docs-mdn-fetch": "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API",
    "docs-postgres-select": "https://www.postgresql.org/docs/current/sql-select.html",
    "docs-fastapi": "https://fastapi.tiangolo.com/",
    "docs-rust-install": "https://doc.rust-lang.org/book/ch01-01-installation.html",
    "docs-git-rebase": "https://git-scm.com/docs/git-rebase",
    "docs-docker-overview": "https://docs.docker.com/get-started/docker-overview/",
}
MAX_BYTES = 2 * 1024 * 1024


def release_checks(summary, rows, urls):
    errors = []
    expected = {
        (p, uid, str(attempt))
        for p, n in ROUNDS.items() for uid in urls for attempt in range(1, n + 1)
    }
    actual = {(r["provider"], r["url_id"], r["attempt"]) for r in rows}
    if len(urls) != 35 or summary["url_count"] != 35 or expected != actual or len(rows) != 455:
        errors.append("Missing, duplicate or unexpected v1 attempts")
    if summary["min_recall"] != 1 or set(summary["providers"]) != set(ROUNDS):
        errors.append("Provider list or recall threshold differs from v1")
    for r in rows:
        spec = urls.get(r["url_id"], {})
        if spec.get("category") != r["category"] or spec.get("url") != r["url"]:
            errors.append("URL or category differs from registry")
            break
        ok = (200 <= int(r["http_status"] or 0) < 300 and
              r["blocked"] == "False" and float(r["recall"] or 0) == 1)
        if r["success"] != str(ok):
            errors.append("Success flag differs from the HTTP, block and recall criteria")
            break
    for provider in ROUNDS:
        subset = [r for r in rows if r["provider"] == provider]
        if not subset or provider not in summary["providers"]:
            continue
        stats = summary["providers"][provider]
        successes = [float(r["elapsed_ms"]) for r in subset if r["success"] == "True"]
        if (len(subset) != stats["attempts"] or len(successes) != stats["successes"]
                or round(len(successes) / len(subset), 4) != stats["success_rate"]
                or not successes or abs(median(successes) - stats["p50_ms_success"]) > 0.11):
            errors.append(f"CSV and summary differ for {provider}")
    return errors


def check_links(site, providers):
    """Read local HTML and validate destinations without generating affiliate clicks."""
    errors, home_links = [], set()
    pages = {p.relative_to(site).as_posix(): BeautifulSoup(p.read_bytes(), "html.parser")
             for p in site.rglob("*.html")}
    for name, page in pages.items():
        for tag in page.select("a[href], link[href], script[src], img[src]"):
            href = tag.get("href", tag.get("src", ""))
            if name == "index.html" and tag.name == "a":
                home_links.add(href)
            target = urlsplit(urljoin(BASE + name, href))
            if target.scheme in {"mailto", "data"}:
                continue
            if target.scheme != "https":
                errors.append(f"Invalid or insecure link on {name}")
                continue
            if target.netloc != urlsplit(BASE).netloc:
                continue
            prefix = urlsplit(BASE).path
            path = unquote(target.path)
            if not path.startswith(prefix) or ".." in path.split("/"):
                errors.append(f"Link outside project on {name}")
                continue
            rel = path[len(prefix):]
            if rel.endswith("/") or not rel:
                rel += "index.html"
            if not (site / rel).is_file():
                errors.append(f"Broken project link on {name}")
            elif target.fragment and rel in pages and not pages[rel].find(id=unquote(target.fragment)):
                errors.append(f"Unknown anchor on {name}")
    for p in ROUNDS:
        url = providers[p].get("affiliate_url") or providers[p]["pricing_url"]
        if url not in home_links:
            errors.append(f"Home page destination for {p} differs from registry")
    return sorted(set(errors))


def fetch(client, url, reader=False):
    """Single bounded GET. Do not follow redirects or retry a denial."""
    # Anonymous Reader is sampled as served. Its cache may be warm, unlike v1.
    headers = {"Accept": "text/plain"} if reader else {}
    started = time.monotonic()
    try:
        with client.stream("GET", url, headers=headers, follow_redirects=False) as response:
            status = response.status_code
            if not 200 <= status < 300:
                return status, b""
            data = bytearray()
            for block in response.iter_bytes(chunk_size=65536):
                if len(data) + len(block) > MAX_BYTES or time.monotonic() - started > 18:
                    return "limit", b""
                data.extend(block)
            return status, bytes(data)
    except httpx.HTTPError as exc:
        return type(exc).__name__, b""


def published_files(client, site):
    # Query only our own deployed files, never a URL read from a link or API result.
    errors = []
    for file in sorted(site.rglob("*")):
        if not file.is_file() or file.suffix not in {".html", ".txt", ".css", ".js", ".xml", ".csv", ".json"}:
            continue
        rel = file.relative_to(site).as_posix()
        status, data = fetch(client, BASE + rel.removesuffix("index.html"))
        if status != 200 or not data or data.splitlines() != file.read_bytes().splitlines():
            errors.append(f"{rel} unavailable or differs from checkout (HTTP {status})")
    return errors


def check_docs(client, urls, rows, limit):
    if limit not in range(len(DOCS) + 1):
        raise ValueError("Jina limit must be between 0 and 7")
    results = []
    remaining = limit
    for uid, url in DOCS.items():
        spec = urls[uid]
        if (spec["url"] != url or spec["category"] != "docs" or not spec["anchors"]
                or spec["preflight"]["status"] != 200 or not spec["preflight"]["anchor_found"]):
            raise ValueError("Unexpected docs registry entry")
        # Preserve v1 URL and its status. Only the reviewed canonical Docker page
        # may substitute for this old /get-started/ route. Never follow arbitrary Location.
        original_status, data = fetch(client, url)
        status = original_status
        canonical = uid == "docs-docker-overview" and original_status in (301, 308)
        if canonical:
            url = "https://docs.docker.com/learn/content/what-is-a-container/"
            status, data = fetch(client, url)
        html = BeautifulSoup(data.decode("utf-8", errors="replace"), "html.parser")
        text = html.get_text(" ", strip=True)
        direct = judge(http_status=status if isinstance(status, int) else None,
                       text=text, anchors=spec["anchors"])
        ref = [r for r in rows if r["provider"] == "jina" and r["url_id"] == uid]
        item = {"id": uid, "url": url, "original_status": original_status,
                "direct_status": status, "direct_recall": direct["recall"],
                "direct_ok": direct["success"], "jina_v1_successes": sum(r["success"] == "True" for r in ref)}
        results.append(item)
        if not direct["success"] or remaining == 0:
            continue
        remaining -= 1
        t0 = time.monotonic()
        status, data = fetch(client, "https://r.jina.ai/" + url, reader=True)
        ms = round((time.monotonic() - t0) * 1000, 1)
        raw = data.decode("utf-8", errors="replace")
        _, sep, body = raw.partition("Markdown Content:")
        body = body.lstrip() if sep else raw
        decision = judge(http_status=status if isinstance(status, int) else None,
                         text=body, anchors=spec["anchors"])
        tokens = token_count(body) if body else 0
        overhead = None if canonical else token_overhead(tokens, int(ref[0]["baseline_tokens"]))
        item["jina"] = {"status": status, "success": decision["success"],
                        "recall": decision["recall"], "blocked": decision["blocked"],
                        "elapsed_ms": ms, "returned_tokens": tokens,
                        "token_overhead": overhead, "truncated": is_truncated(overhead)}
        if status in (401, 402, 403, 429) or not isinstance(status, int) or decision["blocked"]:
            remaining = 0
    return results


def render(report):
    docs = report["docs"]
    probes = [d["jina"] for d in docs if "jina" in d]
    success = sum(p["success"] for p in probes)
    lines = [
        "# Weekly benchmark check",
        "",
        f"Checked {report['checked_at']} · {report['mode']}.",
        f"Published measurement: {report.get('run_id', 'unavailable')} · "
        f"{report.get('age_days', '?')} days old · {report.get('rows', '?')} rows.",
        "",
        "The v1 table is unchanged. The anonymous Jina sample uses default caching. "
        "Requests and latencies are separate from the original live runs. "
        "Other providers require a verified free quota and have been skipped.",
        "",
    ]
    for label in ("errors", "warnings"):
        lines.extend(f"- **{label[:-1].capitalize()}** · {m}" for m in report[label])
    if not report["errors"]:
        lines.append("- Release integrity and internal links passed.")
    if docs:
        lines.extend([
            "",
            f"Direct pages with all anchors: {sum(d['direct_ok'] for d in docs)}/{len(docs)}. "
            f"Jina Reader: {success} successes in {len(probes)} calls "
            f"(cap {report['jina_limit']}). A dash means no request.",
            "",
            "| Documentation | Direct HTTP | Direct recall | Jina HTTP | Jina success | ms | Jina v1 |",
            "|---|---|---|---|---|---:|---:|",
        ])
        for d in docs:
            p = d.get("jina", {})
            if d.get("original_status") in (301, 308) and d["direct_status"] != d["original_status"]:
                lines.append(f"| {d['id']} (new URL) | {d['original_status']} → {d['direct_status']} | "
                             f"{d['direct_recall']} | {p.get('status', '—')} | {p.get('success', '—')} | "
                             f"{p.get('elapsed_ms', '—')} | N/A |")
                continue
            lines.append(f"| {d['id']} | {d['direct_status']} | {d['direct_recall']} | "
                         f"{p.get('status', '—')} | {p.get('success', '—')} | "
                         f"{p.get('elapsed_ms', '—')} | {d['jina_v1_successes']}/3 |")
    return "\n".join(lines) + "\n"


def check(report, now):
    summary = json.loads((SITE / "data/summary.json").read_text(encoding="utf-8"))
    with (SITE / "data/attempts.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    urls = {u["id"]: u for u in yaml.safe_load((ROOT / "registry/urls_v1.yaml").read_bytes())["urls"]}
    providers = {p["id"]: p for p in yaml.safe_load((ROOT / "registry/providers.yaml").read_bytes())["providers"]}
    report.update(run_id=summary["run_id"], rows=len(rows))
    generated = datetime.fromisoformat(summary["generated_at"])
    age = (now - generated).days
    report["age_days"] = age
    if age < 0:
        report["errors"].append("Release timestamp is in the future")
    if age > 30:
        report["warnings"].append("Review release age and confirm free quotas before a full rerun")
    for p in ROUNDS:
        last = datetime.fromisoformat(str(providers[p]["pricing_checked_at"])).date()
        if (now.date() - last).days > 30:
            report["warnings"].append(f"Recheck {p} pricing against the source")
    report["errors"].extend(release_checks(summary, rows, urls))
    report["errors"].extend(check_links(SITE, providers))
    if report["mode"] == "offline" or report["errors"]:
        return
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False, headers={
        "User-Agent": "Agent-WebData-Bench/1.0 (+https://github.com/robert-nasyrov/agent-webdata-bench)",
        "Accept-Encoding": "identity",
    }) as client:
        report["errors"].extend(published_files(client, SITE))
        if report["errors"]:
            return
        docs = check_docs(client, urls, rows, report["jina_limit"])
        report["docs"] = docs
        if not all(d["direct_ok"] for d in docs):
            report["warnings"].append("Some reference pages are inaccessible or have changed anchors")
        probes = [d["jina"] for d in docs if "jina" in d]
        if report["jina_limit"] and not any(p["success"] for p in probes):
            report["errors"].append("No successful anonymous Reader sample. Inspect HTTP status and anchor recall")
        elif len(probes) < report["jina_limit"] or not all(p["success"] for p in probes):
            report["warnings"].append("Incomplete Reader sample or extraction failures. Inspect the table")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--jina-limit", type=int, choices=range(8), default=0)
    parser.add_argument("--report-dir", type=Path, default=ROOT / "results/weekly")
    args = parser.parse_args()
    if args.jina_limit and not args.online:
        parser.error("Anonymous Jina requests require --online")
    now = datetime.now(timezone.utc)
    report = {"checked_at": now.isoformat(), "mode": "online" if args.online else "offline",
              "jina_limit": args.jina_limit, "errors": [], "warnings": [], "docs": []}
    try:
        check(report, now)
    except (ValueError, TypeError, KeyError, OSError, yaml.YAMLError, csv.Error) as exc:
        report["errors"].append(f"Check incomplete ({type(exc).__name__}). Inspect the release and registry")
    args.report_dir.mkdir(exist_ok=True, parents=True)
    content = render(report)
    (args.report_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.report_dir / "report.md").write_text(content, encoding="utf-8")
    print(content)
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())

"""Build clean reference text baselines for H1 pilot URLs.

Direct HTTP extraction is attempted only for pages marked as publicly fetchable
without anti-bot blocking. Blocked/CSR pages are left without a baseline and
recorded honestly in baselines/manifest.json rather than copying noisy raw
scraper output blindly.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from awb.metrics import block_hits, content_recall, token_count  # noqa: E402

DIRECT_HTTP_CATEGORIES = ("docs", "ecommerce", "forum_catalog")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_NOISE_SELECTORS = (
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    "noscript",
    "svg",
    "form",
    "iframe",
    "[role=navigation]",
    "[role=banner]",
    "[role=contentinfo]",
    ".mw-editsection",
    ".navbox",
    ".vertical-navbox",
    ".catlinks",
    ".printfooter",
    "#toc",
    ".sidebar",
    ".breadcrumb",
    ".breadcrumbs",
)

_CONTAINER_SELECTORS = (
    "#mw-content-text",
    "#readme",
    "article.markdown-body",
    "main",
    "article",
    "[role=main]",
    "body",
)

_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


def clean_html_to_text(html: str, anchors: list[str] | None = None) -> tuple[str, str]:
    """Return (cleaned_text, selected_container)."""
    soup = BeautifulSoup(html, "html.parser")
    for sel in _NOISE_SELECTORS:
        for el in soup.select(sel):
            el.decompose()

    anchors = anchors or []
    best_fallback: tuple[str, str] | None = None

    for sel in _CONTAINER_SELECTORS:
        node = soup.select_one(sel)
        if node is None:
            continue
        raw = node.get_text("\n", strip=True)
        lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in raw.splitlines()]
        lines = [line for line in lines if line]
        text = _MULTI_BLANK_RE.sub("\n\n", "\n".join(lines)).strip()
        if not text:
            continue
        if best_fallback is None:
            best_fallback = (text, sel)
        if not anchors or (content_recall(text, anchors) or 0.0) >= 1.0:
            return text, sel

    return best_fallback if best_fallback is not None else ("", "none")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build clean reference text baselines")
    parser.add_argument("--urls", default="registry/urls.yaml", help="path to URL registry YAML")
    args = parser.parse_args(argv)
    urls_path = Path(args.urls)
    if not urls_path.is_absolute():
        urls_path = ROOT / urls_path
    urls_doc = yaml.safe_load(urls_path.read_text(encoding="utf-8"))
    urls: list[dict[str, Any]] = urls_doc.get("urls") or []
    baselines_dir = ROOT / "baselines"
    baselines_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "urls_file": str(args.urls),
        "tokenizer": "o200k_base",
        "urls": {},
    }
    written = 0

    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=20.0) as client:
        for entry in urls:
            uid = entry["id"]
            url = entry["url"]
            category = entry.get("category")
            anchors = entry.get("anchors") or []

            if category not in DIRECT_HTTP_CATEGORIES:
                reason = (
                    "CSR page: requires JS render; not fetched via direct HTTP"
                    if category == "spa"
                    else "Anti-bot/Cloudflare category; skipped for direct HTTP baseline"
                )
                manifest["urls"][uid] = {
                    "category": category,
                    "url": url,
                    "status": "skipped",
                    "source": None,
                    "tokens": None,
                    "chars": None,
                    "anchor_recall": None,
                    "note": reason,
                }
                continue

            try:
                req_headers = None
                if "wikipedia.org" in url:
                    req_headers = {"User-Agent": "agent-webdata-bench/0.1 (baseline-builder; +https://github.com/agent-webdata-bench)"}
                resp = client.get(url, headers=req_headers)
            except Exception as exc:  # noqa: BLE001
                manifest["urls"][uid] = {
                    "category": category,
                    "url": url,
                    "status": "error",
                    "source": "direct_http",
                    "tokens": None,
                    "chars": None,
                    "anchor_recall": None,
                    "note": f"{type(exc).__name__}: {exc}",
                }
                continue

            if not (200 <= resp.status_code < 300):
                manifest["urls"][uid] = {
                    "category": category,
                    "url": url,
                    "status": "http_error",
                    "source": "direct_http",
                    "tokens": None,
                    "chars": None,
                    "anchor_recall": None,
                    "note": f"HTTP {resp.status_code}",
                }
                continue

            text, container = clean_html_to_text(resp.text, anchors=anchors)
            recall = content_recall(text, anchors)
            hits = block_hits(text)
            tok = token_count(text)

            if not text or (recall is not None and recall < 1.0):
                manifest["urls"][uid] = {
                    "category": category,
                    "url": url,
                    "status": "rejected_low_recall",
                    "source": "direct_http",
                    "tokens": tok,
                    "chars": len(text),
                    "anchor_recall": recall,
                    "note": f"container={container}; anchors not fully matched",
                }
                continue

            if hits and ((recall is not None and recall < 1.0) or tok < 800):
                manifest["urls"][uid] = {
                    "category": category,
                    "url": url,
                    "status": "rejected_block_hits",
                    "source": "direct_http",
                    "tokens": tok,
                    "chars": len(text),
                    "anchor_recall": recall,
                    "note": f"container={container}; block_hits={hits}",
                }
                continue

            out_file = baselines_dir / f"{uid}.txt"
            out_file.write_text(text, encoding="utf-8")
            written += 1
            note = "cleaned via BeautifulSoup noise stripping"
            if hits:
                note += f"; article mentions block phrase {hits} (recall=1.0, tokens={tok} >= 800)"
            manifest["urls"][uid] = {
                "category": category,
                "url": url,
                "status": "ok",
                "source": f"direct_http:{container}",
                "file": out_file.name,
                "tokens": tok,
                "chars": len(text),
                "anchor_recall": recall,
                "note": note,
            }
            print(f"[ok] {uid:32s} container={container:18s} tokens={tok:6d} chars={len(text):7d} recall={recall}")

    (baselines_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"baselines written: {written}/{len(urls)} -> {baselines_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

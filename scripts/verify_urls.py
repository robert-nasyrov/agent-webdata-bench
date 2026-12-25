"""Validate a URL registry YAML for uniqueness, anchor hygiene, and category balance."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]


def registered_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    # Handle common two-level public suffixes without extra dependencies.
    if parts[-2] in {"co", "com", "org", "net", "gov", "ac"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate URL benchmark dataset")
    parser.add_argument("--urls", default="registry/urls_v1.yaml")
    parser.add_argument("--expect-count", type=int, default=35)
    parser.add_argument("--min-words", type=int, default=2)
    args = parser.parse_args(argv)

    path = Path(args.urls)
    if not path.is_absolute():
        path = ROOT / path
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    urls = doc.get("urls") or []

    errors: list[str] = []
    warnings: list[str] = []
    domains: dict[str, str] = {}
    ids: set[str] = set()
    cats = Counter()

    if len(urls) != args.expect_count:
        errors.append(f"expected {args.expect_count} URLs, got {len(urls)}")

    for entry in urls:
        uid = entry.get("id", "")
        url = entry.get("url", "")
        cat = entry.get("category", "")
        anchors = entry.get("anchors") or []
        cats[cat] += 1

        if uid in ids:
            errors.append(f"duplicate id: {uid}")
        ids.add(uid)

        dom = registered_domain(url)
        if dom in domains:
            errors.append(f"duplicate domain {dom}: {domains[dom]} and {uid}")
        else:
            domains[dom] = uid

        if not anchors:
            errors.append(f"no anchors: {uid}")
        url_low = url.lower()
        for a in anchors:
            words = a.strip().split()
            if len(words) < args.min_words:
                warnings.append(f"short anchor (<{args.min_words} words) in {uid}: {a!r}")
            if a.strip().lower() in url_low:
                errors.append(f"anchor appears inside URL in {uid}: {a!r}")

    print(f"file: {args.urls}")
    print(f"total_urls: {len(urls)} | unique_domains: {len(domains)}")
    print(f"categories: {dict(sorted(cats.items()))}")
    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

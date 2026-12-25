"""CLI runner for the H1 web-data benchmark pilot."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .adapters import ADAPTERS, AdapterError
from .metrics import effective_cost_per_1k_success, is_truncated, judge, token_count, token_overhead

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * pct
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def _mean(values: list[float]) -> float | None:
    return (sum(values) / len(values)) if values else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="H1 web-data benchmark pilot runner")
    parser.add_argument("--providers", default="", help="comma-separated ids; empty = all pilot providers")
    parser.add_argument("--urls", default="registry/urls.yaml", help="path to URL registry YAML")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=150.0)
    parser.add_argument("--delay", type=float, default=1.0, help="sleep between calls, seconds")
    parser.add_argument("--out", default="results/pilot")
    parser.add_argument("--limit", type=int, default=0, help="first N URLs only (debug)")
    parser.add_argument("--min-recall", type=float, default=1.0)
    parser.add_argument(
        "--append",
        action="store_true",
        help="append to an existing attempts.jsonl and rebuild summary from all rows",
    )
    parser.add_argument("--dry-run", action="store_true", help="validate registry & env, no network calls")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _load_dotenv(ROOT / ".env")

    providers_doc = yaml.safe_load((ROOT / "registry" / "providers.yaml").read_text(encoding="utf-8"))
    urls_path = Path(args.urls)
    if not urls_path.is_absolute():
        urls_path = ROOT / urls_path
    urls_doc = yaml.safe_load(urls_path.read_text(encoding="utf-8"))

    providers: list[dict[str, Any]] = providers_doc.get("providers") or []
    urls: list[dict[str, Any]] = urls_doc.get("urls") or []

    wanted = [x.strip() for x in args.providers.split(",") if x.strip()]
    if wanted:
        selected = [p for p in providers if p["id"] in wanted]
        missing_ids = sorted(set(wanted) - {p["id"] for p in selected})
        if missing_ids:
            print(f"unknown provider ids: {missing_ids}", file=sys.stderr)
            return 2
    else:
        selected = [p for p in providers if p.get("pilot") and p["id"] in ADAPTERS]

    if args.limit:
        urls = urls[: args.limit]

    print(f"providers: {[p['id'] for p in selected]}")
    print(f"urls: {len(urls)}")

    if args.dry_run:
        for p in selected:
            if p["id"] not in ADAPTERS:
                print(f"  {p['id']}: NO ADAPTER")
                continue
            required = [] if p.get("key_optional") else p.get("env_keys", [])
            missing = [k for k in required if not os.environ.get(k)]
            print(f"  {p['id']}: adapter={ADAPTERS[p['id']].__name__} missing_env={missing or '-'}")
        print("dry run: no network calls made")
        return 0

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    attempts_file = out / "attempts.jsonl"
    if attempts_file.exists() and attempts_file.stat().st_size > 0 and not args.append:
        print(
            f"refusing to overwrite an existing run in {out}; use a new --out or pass --append",
            file=sys.stderr,
        )
        return 2
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    skipped: list[dict[str, str]] = []

    for p in selected:
        pid = p["id"]
        fn = ADAPTERS.get(pid)
        if fn is None:
            skipped.append({"provider": pid, "reason": "no adapter"})
            print(f"[skip] {pid}: no adapter")
            continue
        required = [] if p.get("key_optional") else p.get("env_keys", [])
        missing = [k for k in required if not os.environ.get(k)]
        if missing:
            skipped.append({"provider": pid, "reason": f"missing env: {', '.join(missing)}"})
            print(f"[skip] {pid}: missing env {missing}")
            continue
        print(f"[run] {pid} x {len(urls)} urls x {args.attempts} attempts (round-robin)")

        baseline_cache: dict[str, int | None] = {}
        for url in urls:
            uid = url["id"]
            baseline_path = ROOT / "baselines" / f"{uid}.txt"
            baseline_cache[uid] = (
                token_count(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else None
            )

        consecutive_quota = 0
        aborted = False
        for attempt in range(1, args.attempts + 1):
            if aborted:
                break
            for url in urls:
                uid = url["id"]
                anchors = url.get("anchors") or []
                baseline_tokens = baseline_cache.get(uid)

                started = time.perf_counter()
                try:
                    text, http_status, meta = fn(url["url"], timeout=args.timeout)
                    error = None
                except AdapterError as exc:
                    text, http_status, meta, error = "", getattr(exc, "http_status", None), {}, str(exc)
                except Exception as exc:  # noqa: BLE001
                    text, http_status, meta, error = "", None, {}, f"{type(exc).__name__}: {exc}"
                elapsed_ms = (time.perf_counter() - started) * 1000.0

                returned_tokens = token_count(text) if text else 0
                overhead = token_overhead(returned_tokens, baseline_tokens)
                rec: dict[str, Any] = {
                    "run_id": run_id,
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "provider": pid,
                    "url_id": uid,
                    "category": url.get("category"),
                    "url": url["url"],
                    "attempt": attempt,
                    "elapsed_ms": round(elapsed_ms, 1),
                    "error": error,
                    "text_chars": len(text),
                    "returned_tokens": returned_tokens,
                    "baseline_tokens": baseline_tokens,
                    "token_overhead": overhead,
                    "truncated": is_truncated(overhead),
                    "anchors": anchors,
                    "meta": meta,
                }
                rec.update(
                    judge(
                        http_status=http_status,
                        text=text,
                        anchors=anchors,
                        min_recall=args.min_recall,
                    )
                )

                if text:
                    safe_provider = pid.replace("/", "_")
                    raw_file = raw_dir / f"{safe_provider}__{uid}__a{attempt}.md"
                    raw_file.write_text(text, encoding="utf-8")

                with attempts_file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

                print(
                    f"  {pid:10s} {uid:32s} a{attempt} "
                    f"status={http_status} ok={rec['success']} recall={rec['recall']} "
                    f"{rec['elapsed_ms']}ms tokens={returned_tokens}",
                    flush=True,
                )

                err_low = (error or "").lower()
                is_quota_err = (
                    (http_status in (402, 429))
                    or ("quota" in err_low)
                    or ("credit limit" in err_low)
                    or ("exhausted the api credits" in err_low)
                )
                if is_quota_err:
                    consecutive_quota += 1
                else:
                    consecutive_quota = 0
                if consecutive_quota >= 3:
                    skipped.append({"provider": pid, "reason": "aborted_quota_or_rate_limit"})
                    print(f"[abort] {pid}: 3 consecutive quota/rate-limit errors", flush=True)
                    aborted = True
                    break

                if args.delay:
                    time.sleep(args.delay)

    all_rows: list[dict[str, Any]] = []
    if attempts_file.exists():
        for line in attempts_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                all_rows.append(json.loads(line))
    provider_by_id = {p["id"]: p for p in providers}

    unique_urls = {r["url_id"] for r in all_rows if r.get("url_id")}
    summary: dict[str, Any] = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "attempts_per_pair": args.attempts,
        "attempt_order": "round_robin",
        "urls_file": str(args.urls),
        "url_count": len(unique_urls) if unique_urls else len(urls),
        "min_recall": args.min_recall,
        "summary_scope": "all attempts in attempts.jsonl",
        "skipped": skipped,
        "providers": {},
    }
    for pid in sorted({r["provider"] for r in all_rows}):
        rows = [r for r in all_rows if r["provider"] == pid]
        succ = [r for r in rows if r.get("success")]
        elapsed = [r["elapsed_ms"] for r in succ]
        recalls = [r["recall"] for r in rows if r.get("recall") is not None]
        overheads = [r["token_overhead"] for r in succ if r.get("token_overhead") is not None]
        success_rate = round(len(succ) / len(rows), 4) if rows else None
        median_tokens = statistics.median([r["returned_tokens"] for r in succ]) if succ else None
        pcfg = provider_by_id.get(pid, {})
        nominal_cost = pcfg.get("nominal_cost_per_1k_usd")
        cost_per_1m_tokens = pcfg.get("cost_per_1m_tokens_usd")
        billed_failures = pcfg.get("billing_on_failed_attempts")
        by_category: dict[str, dict[str, Any]] = {}
        for cat in sorted({r.get("category") or "unknown" for r in rows}):
            crows = [r for r in rows if (r.get("category") or "unknown") == cat]
            csucc = sum(1 for r in crows if r.get("success"))
            by_category[cat] = {
                "attempts": len(crows),
                "successes": csucc,
                "success_rate": round(csucc / len(crows), 4) if crows else None,
            }
        summary["providers"][pid] = {
            "attempts": len(rows),
            "successes": len(succ),
            "success_rate": success_rate,
            "blocked_attempts": sum(1 for r in rows if r.get("blocked")),
            "error_attempts": sum(1 for r in rows if r.get("error")),
            "mean_recall": round(_mean(recalls), 4) if recalls else None,
            "p50_ms_success": round(_percentile(elapsed, 0.50), 1) if elapsed else None,
            "p95_ms_success": round(_percentile(elapsed, 0.95), 1) if elapsed else None,
            "median_returned_tokens_success": median_tokens,
            "median_token_overhead_success": round(statistics.median(overheads), 3) if overheads else None,
            "truncated_successes": sum(1 for r in succ if r.get("truncated") is True),
            "nominal_cost_per_1k_usd": nominal_cost,
            "cost_per_1m_tokens_usd": cost_per_1m_tokens,
            "billing_on_failed_attempts": billed_failures,
            "effective_cost_per_1k_success_usd": effective_cost_per_1k_success(
                nominal_cost,
                success_rate,
                cost_per_1m_tokens=cost_per_1m_tokens,
                median_tokens_success=median_tokens,
                billing_on_failed_attempts=billed_failures,
            ),
            "by_category": by_category,
        }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"summary -> {out / 'summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Check extracted text or audit a benchmark CSV locally, using Python 3.10+."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path


class InputError(ValueError):
    """Safe to display without revealing the input document."""


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def json_field(text: str, path: str) -> str:
    parts = path.split(".")
    if not all(parts):
        raise InputError("Use a dot-separated field path such as results.0.text")
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        raise InputError("Cannot parse JSON") from None
    for step, part in enumerate(parts, 1):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif (isinstance(value, list) and re.fullmatch(r"[0-9]{1,18}", part)
              and int(part) < len(value)):
            value = value[int(part)]
        else:
            raise InputError(f"Cannot resolve JSON field at step {step}")
    if not isinstance(value, str):
        raise InputError("Select a JSON field containing a string")
    return value


def is_structured(text: str) -> bool:
    """Avoid matching metadata if a JSON response is piped without --field."""
    if not text.lstrip().startswith(("{", "[")):
        return False
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        return False
    return True


def check(text: str, required: list[str]) -> dict:
    body = normalize(text)
    phrases = [normalize(p) for p in required]
    if not all(phrases):
        raise InputError("Each required phrase must contain text")
    missing = [i for i, phrase in enumerate(phrases, 1) if phrase not in body]
    return {"passed": not missing, "required": len(phrases), "missing": missing}


def audit(text: str, provider: str | None) -> dict:
    rows = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    headers = rows.fieldnames or []
    required = {"provider", "http_status", "success", "blocked", "error"}
    if not required.issubset(headers) or len(set(headers)) != len(headers):
        raise InputError("Expected unique CSV headers including provider, http_status, success, blocked, error")
    counts = {"challenges": 0, "errors": 0, "missing_phrase": 0}
    attempts = http_200 = 0
    for row in rows:
        if None in row or None in row.values() or not row["provider"].strip():
            raise InputError(f"Malformed CSV row at line {rows.line_num}")
        if provider is not None and row["provider"].strip().casefold() != provider.strip().casefold():
            continue
        attempts += 1
        status = row["http_status"].strip()
        if status and not re.fullmatch(r"[1-5][0-9]{2}", status):
            raise InputError(f"Invalid HTTP status at line {rows.line_num}")
        if status != "200":
            continue
        http_200 += 1
        success, blocked = (row[k].strip().lower() for k in ("success", "blocked"))
        error = row["error"].strip()
        if success not in ("true", "false") or blocked not in ("true", "false"):
            raise InputError(f"Expected true or false at line {rows.line_num}")
        if success == "true":
            if blocked == "true" or error:
                raise InputError(f"Contradictory success at line {rows.line_num}")
            continue
        reason = "challenges" if blocked == "true" else "errors" if error else "missing_phrase"
        counts[reason] += 1
    if not attempts:
        raise InputError("No attempts matched the selected input and provider")
    failed = sum(counts.values())
    return {"attempts": attempts, "http_200": http_200, "passed": http_200 - failed,
            "failed": failed, "breakdown": counts}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    probe = commands.add_parser("check", help="Look for every required phrase in one document")
    probe.add_argument("--require", action="append", required=True, metavar="PHRASE",
                       help="Required substring, repeat for additional phrases")
    probe.add_argument("--field", help="Select a JSON string such as data.markdown or results.0.text")
    summary = commands.add_parser("audit", help="Count recorded outcomes in an attempts CSV")
    summary.add_argument("--provider", help="Limit the audit to one provider ID")
    for sub in (probe, summary):
        sub.add_argument("file", help="UTF-8 input file, or - for standard input")
        sub.add_argument("--json", action="store_true", help="Emit a JSON object for CI")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        text = raw.decode("utf-8-sig")
        if args.command == "check":
            if args.field is not None:
                text = json_field(text, args.field)
            elif args.file.lower().endswith(".json") or is_structured(text):
                raise InputError("Select the extracted text with --field when checking JSON")
            result = check(text, args.require)
            n, missing = result["required"], result["missing"]
            message = f"{n - len(missing)}/{n} required phrases matched"
            if missing:
                message += " | Missing positions " + ", ".join(map(str, missing))
            code = int(bool(missing))
        else:
            result = audit(text, args.provider)
            counts = result["breakdown"]
            message = (f"{result['attempts']} attempts | {result['http_200']} HTTP 200 responses\n"
                       f"Within HTTP 200, {result['passed']} passed and {result['failed']} failed\n"
                       f"{counts['challenges']} challenges | {counts['errors']} recorded errors | "
                       f"{counts['missing_phrase']} missing required text")
            code = 0
    except (InputError, OSError, UnicodeDecodeError, csv.Error) as exc:
        reason = str(exc) if isinstance(exc, InputError) else (
            "Malformed CSV" if isinstance(exc, csv.Error) else "Cannot read UTF-8 input")
        if args.json:
            print(json.dumps({"error": reason}))
        else:
            print(reason, file=sys.stderr)
        return 2
    print(json.dumps(result) if args.json else message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

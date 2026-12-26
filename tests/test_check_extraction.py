"""Exercise the public CLI entry point without running external programs."""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from check_extraction import main  # noqa: E402

CSV = str(ROOT / "site/data/attempts.csv")
EXAMPLE = str(ROOT / "examples/extraction.json")
HEADERS = b"provider,http_status,success,blocked,error\n"


def invoke(*args, data=b""):
    out, err = io.StringIO(), io.StringIO()
    with io.TextIOWrapper(io.BytesIO(data)) as stdin, patch.object(sys, "stdin", stdin):
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class CheckExtraction(unittest.TestCase):
    def test_example_and_metadata_isolation(self):
        args = ("check", EXAMPLE, "--field", "data.markdown", "--require", "Example Domain")
        code, output, err = invoke(*args, "--require", "Learn more")
        self.assertEqual((code, output, err), (0, "2/2 required phrases matched\n", ""))
        code, output, err = invoke(*args, "--require", "A title available only in metadata", "--json")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(output), {"passed": False, "required": 2, "missing": [2]})

    def test_stdin_utf8_bom_newlines_case_and_compatibility(self):
        data = "\ufeffStraße\r\n  №\u00a0３".encode()
        code, output, err = invoke("check", "-", "--require", "STRASSE No 3", "--json", data=data)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(json.loads(output)["passed"])

    def test_array_index_and_private_output(self):
        doc = b'{"results":[{"text":"PRIVATE page"},{"text":"second secret"}]}'
        code, output, err = invoke("check", "-", "--field", "results.0.text", "--require",
                                   "second", "--require", "private", "--require", "secret", data=doc)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(output, "1/3 required phrases matched | Missing positions 1, 3\n")

    def test_empty_body_is_a_miss(self):
        self.assertEqual(invoke("check", "-", "--require", "Example")[0], 1)

    def test_invalid_json_or_field_returns_safe_diagnostics(self):
        for data, field in [
            (b'{"private":', "text"),
            (b'{"text":null}', "text"),
            (b'{"text":["private"]}', "text.-1"),
            (b'{"text":[]}', "text.0"),
            (b'{"body":"private"}', "text"),
            (b'{"text":"private"}', "text."),
        ]:
            with self.subTest(field=field):
                code, output, err = invoke("check", "-", "--field", field, "--require", "private",
                                           "--json", data=data)
                self.assertEqual((code, err), (2, ""))
                self.assertIn("error", json.loads(output))
                self.assertNotIn("private", output)

    def test_refuse_empty_phrase_binary_input_and_json_without_field(self):
        for phrase, data in [("  ", b"text"), ("phrase", b"\xff"), ("phrase", b'{"meta":"phrase"}')]:
            code, output, err = invoke("check", "-", "--require", phrase, data=data)
            self.assertEqual((code, output), (2, ""))
            self.assertTrue(err)
        self.assertEqual(invoke("check", EXAMPLE, "--require", "Example")[0], 2)

    def test_release_audit_and_service_filter(self):
        code, output, err = invoke("audit", CSV, "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(output), {
            "attempts": 455, "http_200": 446, "passed": 311, "failed": 135,
            "breakdown": {"challenges": 2, "errors": 43, "missing_phrase": 90},
        })
        code, output, err = invoke("audit", CSV, "--provider", "Firecrawl", "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(output)["attempts"], 105)
        self.assertEqual(json.loads(output)["passed"], 91)
        self.assertEqual(invoke("audit", CSV, "--provider", "unknown")[0], 2)

    def test_count_attempts_once_and_exclude_transport_failures(self):
        rows = (b'p,200,false,true,"blocked, retry"\np,200,false,false,timeout\n'
                b'p,,false,false,no status\np,500,false,false,down\np,200,false,false,\n')
        code, output, err = invoke("audit", "-", "--json", data=HEADERS + rows)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(output), {
            "attempts": 5, "http_200": 3, "passed": 0, "failed": 3,
            "breakdown": {"challenges": 1, "errors": 1, "missing_phrase": 1},
        })

    def test_invalid_audits_do_not_emit_partial_counts(self):
        for doc in (b"unrelated,columns\n", HEADERS, HEADERS + b"p,200,true\n",
                    HEADERS + b"p,200,true,true,error\n", HEADERS + b"p,OK,false,false,\n",
                    HEADERS + b"p,200,unknown,false,\n", HEADERS + b'p,200,false,false,"broken'):
            code, output, err = invoke("audit", "-", "--json", data=doc)
            self.assertEqual((code, err), (2, ""))
            self.assertEqual(list(json.loads(output)), ["error"])

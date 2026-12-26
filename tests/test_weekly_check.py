"""Offline tests. Network traffic goes only through MockTransport."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import weekly_check as weekly


class WeeklyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urls = {u["id"]: u for u in yaml.safe_load(
            (ROOT / "registry/urls_v1.yaml").read_bytes())["urls"]}
        cls.summary = json.loads((ROOT / "site/data/summary.json").read_bytes())
        with (ROOT / "site/data/attempts.csv").open(encoding="utf-8", newline="") as f:
            cls.rows = list(csv.DictReader(f))

    def test_release_and_incomplete_or_corrupt_export(self):
        check = lambda data: weekly.release_checks(self.summary, data, self.urls)
        self.assertEqual(check(self.rows), [])
        self.assertTrue(check(self.rows[:-1]))
        self.assertTrue(check([self.rows[1], *self.rows[1:]]))
        self.assertTrue(check([{**self.rows[0], "recall": "0.0"}, *self.rows[1:]]))

    def test_live_mismatch_and_redirect(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_bytes(b"hello\n")
            with httpx.Client(transport=httpx.MockTransport(
                    lambda req: httpx.Response(200, content=b"hello\r\n"))) as client:
                self.assertFalse(weekly.published_files(client, root))
                (root / "index.html").write_bytes(b"changed\n")
                self.assertTrue(weekly.published_files(client, root))
            def redirect(req):
                self.assertEqual(str(req.url), weekly.BASE)
                return httpx.Response(301, headers={"Location": "https://example.org/"})
            with httpx.Client(transport=httpx.MockTransport(redirect)) as client:
                self.assertTrue(weekly.published_files(client, root))

    def test_links_without_affiliate_clicks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = {p: {"pricing_url": f"https://example.org/{p}"} for p in weekly.ROUNDS}
            links = "".join(f'<a href="{d["pricing_url"]}">Link</a>' for d in registry.values())
            index = root / "index.html"
            index.write_text(links, encoding="utf-8")
            self.assertFalse(weekly.check_links(root, registry))
            index.write_text(links + '<a href="index.html#missing">Missing</a>', encoding="utf-8")
            self.assertTrue(weekly.check_links(root, registry))
            registry["jina"]["affiliate_url"] = "https://example.org/new"
            self.assertEqual(len(weekly.check_links(root, registry)), 2)

    def simulate(self, *, limit, status=200, skip_first=False, header_only=False):
        api_requests = []
        reverse = {v: k for k, v in weekly.DOCS.items()}

        def handle(req):
            self.assertNotIn("authorization", req.headers)
            if req.url.host == "r.jina.ai":
                target = str(req.url).removeprefix("https://r.jina.ai/")
                api_requests.append(target)
                self.assertEqual(req.headers["X-No-Cache"], "true")
                content = " ".join(self.urls[reverse[target]]["anchors"])
                text = (content + "\nMarkdown Content:\nunrelated" if header_only
                        else "Title: Hello\nMarkdown Content:\n" + content)
                return httpx.Response(status, text=text)
            target = str(req.url)
            if skip_first and target == next(iter(weekly.DOCS.values())):
                return httpx.Response(403)
            return httpx.Response(200, text=" ".join(self.urls[reverse[target]]["anchors"]))

        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            with patch.object(weekly, "token_count", return_value=30):
                data = weekly.check_docs(client, self.urls, self.rows, limit)
        return api_requests, data

    def test_bounded_anonymous_probe_and_skip_denied_page(self):
        calls, data = self.simulate(limit=1, skip_first=True)
        self.assertEqual(calls, [weekly.DOCS["docs-mdn-fetch"]])
        self.assertNotIn("jina", data[0])
        self.assertTrue(data[1]["jina"]["success"])
        self.assertFalse(data[0]["direct_ok"])
        self.assertEqual(self.simulate(limit=0)[0], [])
        with self.assertRaises(ValueError):
            self.simulate(limit=8)

    def test_rate_limit_stops_probe_and_header_cannot_pass(self):
        calls, data = self.simulate(limit=7, status=429)
        self.assertEqual(len(calls), 1)
        self.assertFalse(data[0]["jina"]["success"])
        _, data = self.simulate(limit=1, header_only=True)
        self.assertFalse(data[0]["jina"]["success"])

    def test_untrusted_target_rejected_before_request(self):
        uid = next(iter(weekly.DOCS))
        changed = {**self.urls, uid: {**self.urls[uid], "url": "https://example.org/"}}
        with self.assertRaises(ValueError):
            weekly.check_docs(None, changed, self.rows, 1)


if __name__ == "__main__":
    unittest.main()

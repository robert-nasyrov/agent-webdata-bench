"""Offline checks using only the public benchmark exports."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from comparisons import NAMES, build_comparisons  # noqa: E402


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name)
        data = self.site / "data"
        data.mkdir()
        for name in ("summary.json", "attempts.csv"):
            shutil.copyfile(ROOT / "site" / "data" / name, data / name)
        self.summary = json.loads((data / "summary.json").read_text(encoding="utf-8"))
        self.urls = {p: f"https://example.org/{p}?ref=A&x=1" for p in NAMES}

    def page(self, path):
        html = (self.site / path / "index.html").read_text(encoding="utf-8")
        return BeautifulSoup(html, "html.parser")

    def test_navigation_and_attribution(self):
        base = "https://example.org/subpath"
        pages = build_comparisons(self.site, self.urls, base)
        self.assertEqual(len(pages), 4)
        for path, label in pages:
            with self.subTest(path=path):
                soup = self.page(path)
                self.assertEqual(soup.h1.get_text(), label)
                self.assertEqual(soup.find("link", rel="canonical")["href"], f"{base}/{path}")
                self.assertIn(label, soup.find("meta", attrs={"name": "description"})["content"])
                self.assertEqual(soup.time["datetime"], self.summary["generated_at"][:10])
                self.assertEqual(len(soup.select("footer a")), len(pages) - 1)
                self.assertEqual(len(soup.select("a[data-provider]")), 2)
                for link in soup.select("a[data-provider]"):
                    self.assertEqual(link["href"], self.urls[link["data-provider"]])
                    self.assertIn("sponsored", link["rel"])
                    self.assertIn("noopener", link["rel"])
                self.assertIn("commission", soup.get_text())

    def test_sample_and_billing_corrections(self):
        if self.summary["run_id"] != "v1-2026-12-25-clean":
            self.skipTest("These counts describe the December 2026 release")
        build_comparisons(self.site, self.urls, "")
        scraper = self.page("firecrawl-vs-scraperapi")
        self.assertIn("91/105", scraper.get_text())
        self.assertIn("31/35", scraper.get_text())
        self.assertIn("26/35", scraper.get_text())
        self.assertIn("one complete round", scraper.get_text())
        self.assertIn("$1.41", scraper.get_text())
        self.assertIn("101 credits", scraper.get_text())
        self.assertIsNone(scraper.find("link", rel="canonical"))
        self.assertIn("20/21", self.page("firecrawl-vs-jina").get_text())
        self.assertIn("HTTPX", self.page("firecrawl-vs-exa").get_text())
        self.assertIn("0.71 s", self.page("firecrawl-vs-tavily").get_text())

    def test_inconsistent_public_export_rejected(self):
        self.summary["providers"]["firecrawl"]["successes"] += 1
        (self.site / "data/summary.json").write_text(json.dumps(self.summary), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "summary and CSV"):
            build_comparisons(self.site, self.urls, "")

    def test_unsafe_links_rejected(self):
        self.urls["firecrawl"] = "javascript:alert(1)"
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            build_comparisons(self.site, self.urls, "")


if __name__ == "__main__":
    unittest.main()

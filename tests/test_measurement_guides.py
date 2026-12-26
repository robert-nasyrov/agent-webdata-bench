"""Deterministic checks for the public v1 measurement guides."""
from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from measurement_guides import _index, build_measurement_guides  # noqa: E402


class MeasurementGuides(unittest.TestCase):
    base = "https://example.org/project"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        shutil.copytree(ROOT / "site/data", self.site / "data")
        self.pages = build_measurement_guides(self.site, {}, self.base)

    def page(self, path):
        return BeautifulSoup((self.site / path / "index.html").read_text(encoding="utf-8"), "html.parser")

    @staticmethod
    def table(soup, n=0):
        return [[c.get_text(strip=True) for c in tr.select("th,td")]
                for tr in soup.select("table")[n].select("tbody tr")]

    def test_navigation_and_release_metadata(self):
        self.assertEqual(len(self.pages), 4)
        descriptions = set()
        for path, label in self.pages:
            page = self.page(path)
            self.assertEqual(page.h1.get_text(), label)
            self.assertEqual(page.time["datetime"], "2026-12-25")
            self.assertEqual(page.select_one("link[rel=canonical]")["href"], self.base + "/" + path)
            descriptions.add(page.select_one("meta[name=description]")["content"])
            links = {a["href"] for a in page.select("a[href]")}
            self.assertTrue({"../data/attempts.csv", "../#guides", "../#cw-heading"} <= links)
            self.assertEqual({a["href"] for a in page.select("footer a")},
                             {"../" + p for p, _ in self.pages if p != path})
        self.assertEqual(len(descriptions), 4)

    def test_errors_and_challenges_remain_separate_from_silent_misses(self):
        page = self.page("http-200-extraction-failures")
        text = " ".join(page.get_text(" ", strip=True).split())
        for phrase in ("90 of 446", "20.2%", "43 errors", "2 challenges", "19 distinct URLs"):
            self.assertIn(phrase, text)
        self.assertIn(["Tavily Extract", "31", "105", "29.5%"], self.table(page))
        self.assertIn(["Jina Reader", "0/2", "725"], self.table(page, 1))

    def test_repeatability_uses_complete_series(self):
        page = self.page("scraping-api-repeatability")
        table = self.table(page)
        self.assertEqual(len(table), 4)
        self.assertIn(["Firecrawl", "29", "2", "4"], table)
        self.assertEqual([sum(int(row[i]) for row in table) for i in (1, 2, 3)], [91, 7, 42])
        self.assertEqual(len(self.table(page, 1)), 7)
        self.assertIn("Of 46 first-round failures, 4 passed", page.get_text())

    def test_latency_and_token_denominators_differ(self):
        latency = self.page("scraping-api-latency")
        tokens = self.page("markdown-token-overhead")
        self.assertEqual(len(self.table(latency, 1)), 10)
        self.assertEqual(self.table(latency)[0], ["Tavily Extract", "0.79 s", "4.63 s", "8/10"])
        self.assertIn("9 identical pages with 35,700 reference tokens", tokens.get_text())
        self.assertEqual(self.table(tokens)[0], ["Exa Contents", "32,369", "0.91×", "0.94×"])
        self.assertIn(["ScraperAPI", "4,485", "7.39×"], self.table(tokens, 1))

    def test_mismatched_data_is_rejected(self):
        data = self.site / "data"
        summary = json.loads((data / "summary.json").read_text(encoding="utf-8"))
        with (data / "attempts.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for bad in (rows[:-1], rows + rows[:1], [{**rows[0], "baseline_tokens": "100"}] + rows[1:]):
            with self.assertRaises(ValueError):
                _index(bad, summary)


if __name__ == "__main__":
    unittest.main()

"""Offline constraints for the workload pages and their published v1 claims."""

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from scripts.workload_guides import GUIDES, NAMES, _matched, build_workload_guides

ROOT = Path(__file__).resolve().parents[1]


class WorkloadGuideTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name)
        shutil.copytree(ROOT / "site" / "data", self.site / "data")
        summary = json.loads((self.site / "data/summary.json").read_text(encoding="utf-8"))
        if summary["run_id"] != "v1-2026-12-25-clean":
            self.skipTest("Workload examples are specific to v1")
        self.urls = {name: f"https://example.org/{name}?x=1&y=2" for name in NAMES}

    def read(self, group):
        path = self.site / GUIDES[group][0] / "index.html"
        return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")

    def test_unique_pages_link_back_to_evidence_and_costs(self):
        pages = build_workload_guides(self.site, self.urls, "https://example.org/reports/")
        self.assertEqual(len(pages), 5)
        descriptions = set()
        for group, (path, label) in GUIDES.items():
            with self.subTest(group=group):
                doc = self.read(group)
                self.assertEqual(doc.h1.get_text(), label)
                self.assertEqual(doc.select_one('link[rel="canonical"]')["href"],
                                 f"https://example.org/reports/{path}")
                self.assertEqual(len(doc.select(".matrix tbody tr")), 7)
                self.assertEqual(len(doc.select(".matrix .hits i")), 91)
                self.assertEqual(len(doc.select(".scores tbody tr")), 5)
                self.assertEqual(len(doc.select("footer a")), 4)
                descriptions.add(doc.select_one('meta[name="description"]')["content"])
                hrefs = {a["href"] for a in doc.select("a[href]")}
                self.assertTrue({"../#guides", "../#cw-heading", "../data/attempts.csv"} <= hrefs)
                self.assertIn("commission", doc.get_text())
                self.assertEqual({a["data-provider"]: a["href"] for a in doc.select("a[data-provider]")},
                                 self.urls)
        self.assertEqual(len(descriptions), 5)

    def test_repeats_and_first_round_have_separate_denominators(self):
        build_workload_guides(self.site, self.urls, "")
        doc = self.read("spa")
        self.assertIsNone(doc.select_one('link[rel="canonical"]'))
        scores = {tr.th.get_text(): [td.get_text() for td in tr.select("td")]
                  for tr in doc.select(".scores tbody tr")}
        self.assertEqual(scores["Jina Reader"][::2], ["7/7", "13/14"])
        self.assertEqual(scores["ScraperAPI"][::2], ["6/7", "—"])
        self.assertEqual(scores["Exa Contents"][::2], ["3/7", "6/14"])
        trial = doc.select_one('tr[data-target="csr-discord-login"] td[data-name="Jina Reader"]')
        self.assertEqual(trial.get_text(), "2/3")
        self.assertEqual(trial.select_one(".hits")["aria-label"], "pass, miss, pass")
        shop = self.read("ecommerce").get_text()
        self.assertIn("13/13 IKEA", shop)
        self.assertIn("0/13 Target", shop)

    def test_incomplete_or_duplicate_data_and_unsafe_links_fail_closed(self):
        with (self.site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        with self.assertRaisesRegex(ValueError, "Missing trial"):
            _matched(rows[:-1])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            _matched(rows + [rows[0]])
        wrong = dict(rows[0], url="https://example.net/other/")
        with self.assertRaisesRegex(ValueError, "same URL"):
            _matched([wrong] + rows[1:])
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            build_workload_guides(self.site, {**self.urls, "jina": "javascript:alert(1)"}, "")

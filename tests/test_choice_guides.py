"""Reference figures from the five matched first rounds, December 25, 2026."""
import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from scripts.choice_guides import build_choice_guides


ROOT = Path(__file__).resolve().parents[1]


class ChoiceGuides(unittest.TestCase):
    base = "https://example.org/bench/"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        shutil.copytree(ROOT / "site/data", self.site / "data")
        self.links = build_choice_guides(self.site, {}, self.base)

    def page(self, path):
        raw = (self.site / path / "index.html").read_text(encoding="utf-8")
        return BeautifulSoup(raw, "html.parser")

    @staticmethod
    def table(page, pos=0):
        rows = page.select("table")[pos].select("tbody tr")
        return {r.th.get_text(strip=True): [v.get_text(strip=True) for v in r.select("td")] for r in rows}

    def test_findable_and_connected(self):
        self.assertEqual(len(self.links), 3)
        for path, label in self.links:
            with self.subTest(path=path):
                doc = self.page(path)
                self.assertEqual(doc.h1.get_text(), label)
                self.assertEqual(doc.time["datetime"], "2026-12-25")
                self.assertEqual(doc.select_one('link[rel="canonical"]')["href"], self.base + path)
                self.assertEqual(doc.select_one('meta[property="og:url"]')["content"], self.base + path)
                hrefs = {el["href"] for el in doc.select("a[href]")}
                required = {"../data/attempts.csv", "../data/summary.json", "../#guides", "../#cw-heading",
                            "https://github.com/robert-nasyrov/agent-webdata-bench/blob/main/docs/check-extraction.md"}
                self.assertTrue(required <= hrefs)
                self.assertTrue(all("../" + other in hrefs for other, _ in self.links if other != path))

    def test_switching_and_fallback_use_paired_outcomes(self):
        doc = self.page("firecrawl-alternatives")
        matrix = self.table(doc)
        self.assertEqual(matrix["ScraperAPI"], ["24", "2", "7", "26/35"])
        self.assertEqual(matrix["Tavily Extract"], ["18", "0", "13", "18/35"])
        for kept, gained, lost, total in matrix.values():
            self.assertEqual(int(kept) + int(lost), 31)
            self.assertEqual(total, f"{int(kept) + int(gained)}/35")
        misses = self.table(doc, 1)
        self.assertEqual(len(misses), 4)
        self.assertEqual(misses["indeed.com"], ["Exa Contents"])
        self.assertEqual(misses["target.com"], ["None"])

    def test_default_limits_and_replay_inputs(self):
        doc = self.page("best-web-scraping-api-for-ai-agents")
        matrix = self.table(doc)
        self.assertEqual(matrix["Exa Contents"], ["23", "19", "15"])
        self.assertEqual(matrix["Firecrawl"], ["31", "16", "8"])
        self.assertEqual(matrix["ScraperAPI"], ["26", "1", "0"])
        self.assertEqual(doc.select_one("#deadline option[selected]")["value"], "3000")
        self.assertEqual(doc.select_one("#tokens option[selected]")["value"], "4096")
        samples = json.loads(doc.select_one("#samples").string)
        with (self.site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as data:
            passed = [r for r in csv.DictReader(data) if r["attempt"] == "1" and r["success"] == "True"]
        for service, sample in zip(matrix, samples, strict=True):
            provider = service.split()[0].lower()
            self.assertCountEqual(sample, [[float(r["elapsed_ms"]), int(r["returned_tokens"])]
                                           for r in passed if r["provider"] == provider])
            self.assertEqual(int(matrix[service][-1]), sum(ms <= 3000 and n <= 4096 for ms, n in sample))

    def test_cost_denominators_and_billing(self):
        doc = self.page("cheapest-web-scraping-api")
        self.assertEqual(self.table(doc), {
            "Jina Reader": ["22/35", "$0.449"],
            "Firecrawl": ["31/35", "$1.393"],
            "Exa Contents": ["23/35", "$1.522"],
            "Tavily Extract": ["18/35", "$3.111"],
            "ScraperAPI": ["26/35", "$4.900"],
        })
        text = " ".join(doc.get_text(" ", strip=True).split())
        for phrase in ("5,639 tokens", "17,511 tokens", "34 credits for 31 successes",
                       "3 HTTP 200 responses", "$0.438", "$1.41"):
            self.assertIn(phrase, text)

    def test_do_not_publish_for_unreviewed_runs(self):
        path = self.site / "data/summary.json"
        stats = json.loads(path.read_text(encoding="utf-8"))
        stats["providers"]["firecrawl"]["nominal_cost_per_1k_usd"] = 2
        path.write_text(json.dumps(stats), encoding="utf-8")
        with self.assertRaises(ValueError):
            build_choice_guides(self.site, {}, self.base)
        stats["run_id"] = "future"
        path.write_text(json.dumps(stats), encoding="utf-8")
        self.assertEqual(build_choice_guides(self.site, {}, self.base), [])


if __name__ == "__main__":
    unittest.main()

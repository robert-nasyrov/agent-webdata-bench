"""Exercise the six paired guides using the same public CSV as readers."""
import csv
import json
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from scripts.pair_guides import GUIDES, RELEASE, build_pair_guides


class PairGuideTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        public = Path(__file__).resolve().parents[1] / "site/data"
        data = self.site / "data"
        data.mkdir()
        for name in ("summary.json", "attempts.csv"):
            shutil.copyfile(public / name, data / name)
        self.file = data / "summary.json"
        self.summary = json.loads(self.file.read_text(encoding="utf-8"))
        if self.summary["run_id"] != RELEASE:
            self.skipTest("Only the archived December 2026 release has pair guides")
        self.urls = {p: f"https://example.org/{p}?a=1&b=2" for pair in GUIDES for p in pair}

    def read_page(self, slug):
        return BeautifulSoup((self.site / slug / "index.html").read_bytes(), "html.parser")

    def test_all_pairs_links_and_first_round_examples(self):
        base = "https://example.org/bench"
        pages = build_pair_guides(self.site, self.urls, base)
        self.assertEqual(len(pages), 6)
        slugs = dict(pages)
        descriptions = set()
        for slug, title in pages:
            with self.subTest(slug=slug):
                p, q = slug.rstrip("/").split("-vs-")
                soup = self.read_page(slug)
                self.assertEqual(soup.h1.get_text(), title)
                self.assertEqual(soup.find("link", rel="canonical")["href"], f"{base}/{slug}")
                descriptions.add(soup.find("meta", attrs={"name":"description"})["content"])
                for href in ("../data/attempts.csv", "../#guides", "../#cw-heading"):
                    self.assertTrue(soup.find("a", href=href))
                links = soup.select("a[data-provider]")
                self.assertEqual([l["data-provider"] for l in links], [p, q])
                for link in links:
                    provider = link["data-provider"]
                    self.assertEqual(link["href"], self.urls[provider])
                    self.assertEqual("sponsored" in link["rel"], provider == "scraperapi")
                self.assertIn("commission", soup.get_text())
                self.assertEqual(len(soup.select("footer a")), 4)
                for other in soup.select("footer a"):
                    self.assertIn(other["href"].removeprefix("../"), slugs)
                cases = soup.select('table[aria-label="Examples from round one"] tbody tr')
                self.assertEqual(len(cases), 3)
                with (self.site / "data/attempts.csv").open(encoding="utf-8-sig", newline="") as f:
                    sample = [r for r in csv.DictReader(f) if r["provider"] in (p, q)
                              and ("scraperapi" not in (p, q) or r["attempt"] == "1")]
                n = 35 if "scraperapi" in (p, q) else 105
                counts = Counter(r["provider"] for r in sample if r["success"] == "True")
                cells = soup.select('table[aria-label="Matched results"] tbody tr:first-child td')
                self.assertEqual(len(cells), 2)
                for provider, cell in zip((p, q), cells):
                    self.assertIn(f"{counts[provider]}/{n}", cell.get_text())
                for case in cases:
                    uid = case.select_one("th .case").get_text()
                    for provider, cell in zip((p, q), case.select("td")):
                        row, = (r for r in sample if r["url_id"] == uid and r["provider"] == provider
                                and r["attempt"] == "1")
                        self.assertIn("Pass" if row["success"] == "True" else "Miss", cell.get_text())
                        if row["returned_tokens"]:
                            self.assertIn(f'{int(row["returned_tokens"]):,} tokens', cell.get_text())
        self.assertEqual(len(descriptions), 6)

    def test_no_reuse_on_new_release(self):
        self.summary["run_id"] = "next"
        self.file.write_text(json.dumps(self.summary), encoding="utf-8")
        self.assertEqual(build_pair_guides(self.site, self.urls, ""), [])

    def test_mismatch_rejected(self):
        self.summary["providers"]["jina"]["successes"] += 1
        self.file.write_text(json.dumps(self.summary), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "summary and CSV"):
            build_pair_guides(self.site, self.urls, "")

    def test_unsafe_link_rejected(self):
        self.urls["jina"] = "javascript:alert(1)"
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            build_pair_guides(self.site, self.urls, "")


if __name__ == "__main__":
    unittest.main()

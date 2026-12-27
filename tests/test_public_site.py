"""Rebuild and inspect every public report without leaving the machine."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from bs4 import BeautifulSoup
from scripts.build_site import main, ROOT
from scripts.weekly_check import BASE, check_links
import yaml


class PublishedSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        output = tempfile.TemporaryDirectory()
        cls.addClassCleanup(output.cleanup)
        cls.site = Path(output.name)
        main(['--from-public', '--out', str(cls.site)])
        cls.pages = {p.relative_to(cls.site).as_posix().removesuffix("index.html"):
                     BeautifulSoup(p.read_bytes(), 'html.parser')
                     for p in cls.site.rglob('index.html')}

    def test_every_report_discoverable(self):
        self.assertEqual(len(self.pages), 23)
        tool = 'https://github.com/robert-nasyrov/agent-webdata-bench/blob/main/docs/check-extraction.md'
        self.assertTrue((ROOT / 'docs/check-extraction.md').is_file())
        for page in ('', 'firecrawl-alternatives/', 'best-web-scraping-api-for-ai-agents/', 'cheapest-web-scraping-api/'):
            self.assertTrue(self.pages[page].find('a', href=tool), page)
        root = ElementTree.parse(self.site / 'sitemap.xml')
        listed = [n.text for n in root.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        self.assertCountEqual(listed, [BASE+url for url in self.pages])
        self.assertCountEqual([a['href'] for a in self.pages[''].select('#guides a')],
                              [url for url in self.pages if url])
        meta = yaml.safe_load((ROOT / 'registry/providers.yaml').read_bytes())
        self.assertEqual(check_links(self.site, {p['id']:p for p in meta['providers']}), [])
        self.assertEqual(len({doc.title.text for doc in self.pages.values()}), len(self.pages))
        self.assertEqual(len({doc.select_one('meta[name="description"]')['content']
                              for doc in self.pages.values()}),len(self.pages))
        for path, doc in self.pages.items():
            with self.subTest(path=path):
                self.assertEqual(len(doc.select('h1')), 1)
                self.assertEqual([t['href'] for t in doc.select('link[rel="canonical"]')], [BASE + path])
                self.assertEqual([t['data-report'] for t in doc.select('script[src$="measure.js"]')],
                                 [path.rstrip('/') or 'home'])
                prefix = '../' if path else ''
                analytics = doc.select('script[data-metrica],script[src$="measure.js"]')
                self.assertEqual([s['src'] for s in analytics], [prefix + 'metrica.js', prefix + 'measure.js'])
                self.assertTrue(all(s.has_attr('defer') for s in analytics))
                self.assertEqual(analytics[0]['data-metrica'], '115854295')
                self.assertEqual(analytics[0]['data-report'], path.rstrip('/') or 'home')
                self.assertFalse(doc.select('[src*="mc.yandex."]'))
                self.assertEqual(doc.select_one('link[href$="consent.css"]')['href'], prefix+'consent.css')
                for ident in ('awb-choice', 'awb-allow', 'awb-decline', 'awb-privacy'):
                    self.assertEqual(len(doc.select('#'+ident)),1)
                self.assertTrue(doc.select_one('#awb-choice').has_attr('hidden'))
                self.assertIn(BASE+path, (self.site / 'llms.txt').read_text('utf-8'))
                for link in doc.select('a[data-provider="firecrawl"], a[data-provider="scraperapi"]'):
                    self.assertIn("sponsored", link.get('rel',[]))
        for filename in self.site.rglob('*'):
            if filename.is_file():
                actual = ROOT / 'site' / filename.relative_to(self.site)
                self.assertEqual(filename.read_text('utf-8'), actual.read_text('utf-8'), str(actual))

    def test_free_demo(self):
        home = self.pages['']
        self.assertEqual(len(home.select('section#demo')), 1)
        self.assertTrue(home.select_one('a[href="#demo"]'))
        self.assertTrue(home.select_one('script[defer][src="demo.js"]'))
        self.assertTrue(home.select_one('link[rel="stylesheet"][href="demo.css"]'))
        demo = home.select_one('#demo')
        self.assertFalse(demo.find_parent('form') or demo.select('form, [name], [form]'))
        self.assertIsNotNone(demo.select_one('#demo-status[role="status"]'))
        self.assertEqual(len(demo.select('button[type="button"]')), 3)
        for field in ('demo-left', 'demo-right', 'demo-phrase'):
            control = demo.find(id=field)
            self.assertEqual(control['autocomplete'], 'off')
            self.assertEqual(control['spellcheck'], 'false')
            self.assertIn('ym-disable-keys', control['class'])
            self.assertIsNotNone(demo.find('label', attrs={'for': field}))
        for path, page in self.pages.items():
            if path and page.select_one('#offline-checker'):
                self.assertIsNotNone(page.find('a', href='../#demo'), path)
        self.assertTrue(self.pages['http-200-extraction-failures/'].find(
            'a', href='../firecrawl-vs-tavily/#fallback'))

    def test_gumroad_placements_match_registered_links(self):
        product = 'https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily'
        def destination(source, content):
            return (f'{product}?utm_source={source}&utm_medium=referral'
                    f'&utm_campaign=extraction-kit&utm_content={content}')

        placements = {'', 'firecrawl-vs-tavily/', 'firecrawl-alternatives/',
                      'cheapest-web-scraping-api/', 'best-web-scraping-api-for-ai-agents/',
                      'http-200-extraction-failures/', 'scraping-api-repeatability/'}
        self.assertTrue(placements.issubset(self.pages))
        for path, doc in self.pages.items():
            with self.subTest(path=path):
                links = doc.select('a[href*="gumroad.com"]')
                self.assertEqual(len(links), int(path in placements))
                self.assertEqual(len(doc.select('link[href$="storefront.css"]')), len(links))
                if not links:
                    continue
                link, = links
                self.assertEqual(link['href'], destination(
                    'benchmark-guides' if path else 'benchmark', path.rstrip('/') or 'home'))
                self.assertIn('noopener', link['rel'])
                self.assertFalse(link.has_attr('data-provider'))
                self.assertEqual(link['data-product'], 'offline-extraction-kit')
                box = link.find_parent('aside', id='offline-checker')
                self.assertIsNotNone(box.find(id=box['aria-labelledby']))
                for text in ('Our offline tool', '$9 once', '10 page pairs', 'Python 3.9+'):
                    self.assertIn(text, box.get_text())
        for file, tag in [('README.md', 'readme'), ('docs/check-extraction.md', 'check-extraction')]:
            md = (ROOT / file).read_text('utf-8')
            self.assertEqual(md.count('gumroad.com'), 1)
            self.assertIn('](' + destination('github', tag) + ')', md)
            self.assertIn('$9 once', md)

    def test_fallback_example(self):
        doc = self.pages['firecrawl-vs-tavily/']
        paragraph = doc.select_one('#fallback + p')
        self.assertEqual([b.text for b in paragraph.select('b')], ['1', '36', '92 of 105'])
        self.assertIn('14 checks Firecrawl missed', paragraph.text)
        self.assertIn('49 checks Tavily missed', paragraph.text)
        self.assertIn('did not run live retries', paragraph.find_next_sibling('p').text)

    def test_all_explorer_cells(self):
        data = json.loads(self.pages['http-200-extraction-failures/'].select_one('#probe-data').string)
        self.assertEqual(len(data),35)
        with (self.site / 'data/attempts.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),455)
        self.assertEqual(sum(row[1] == 'No run' for rounds in data.values()
                             for sample in rounds for row in sample),70)
        for row in rows:
            found = next(entry for entry in data[row['url_id']][int(row['attempt'])-1]
                         if entry[0].split()[0].lower() == row['provider'])
            self.assertEqual(found[1], row['http_status'] or '—')
            self.assertEqual(found[2] == 'Pass',row['success'] == 'True')
            if row['returned_tokens']:
                self.assertEqual(int(found[3].replace(',', '')),int(row['returned_tokens']))

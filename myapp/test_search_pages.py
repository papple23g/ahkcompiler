import json
import re
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from django.test import SimpleTestCase

from myapp.search_pages import ORIGIN, PAGES


class Document(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.h1_count = 0
        self.canonical: list[str] = []
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == 'h1':
            self.h1_count += 1
        if tag == 'link' and values.get('rel') == 'canonical':
            self.canonical.append(values['href'] or '')
        if tag == 'meta':
            self.meta[values.get('property') or values.get('name') or ''] = values.get('content') or ''


class SearchPageTests(SimpleTestCase):
    def test_sitemap_exposes_only_readable_pages(self) -> None:
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        urls = [node.text for node in ET.fromstring(response.content).findall('{*}url/{*}loc')]
        self.assertEqual(urls, [f'{ORIGIN}/{slug}' for slug in PAGES])
        self.assertIn(f'Sitemap: {ORIGIN}/sitemap.xml', self.client.get('/robots.txt').content.decode())
        for slug in PAGES:
            with self.subTest(slug=slug):
                html = self.client.get(f'/{slug}/?ref=link').content.decode()
                page = Document()
                page.feed(html)
                self.assertEqual(page.h1_count, 1)
                self.assertEqual(page.canonical, [f'{ORIGIN}/{slug}'])
                self.assertEqual(page.meta['og:url'], page.canonical[0])
                self.assertEqual(page.meta['description'], PAGES[slug][1])
                self.assertIn('aria-current="page"', html)
                if slug in ('ahktool', 'ahkblockly'):
                    script = re.search(r'<script type="application/ld\+json">(.*?)</script>', html)
                    self.assertEqual(json.loads(script.group(1))['url'], page.canonical[0])
                self.assertEqual(self.client.get(f'/{slug}/missing').status_code, 404)
        self.assertRedirects(self.client.get('/'), '/ahkblockly')

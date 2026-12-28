"""Opt-in browser contract: the records page searches, filters, sorts and pages every citation, and keeps its filters in the address."""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from genealogy.config import ProjectConfig
from genealogy.site import build_site


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class RecordsBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        from test_records_page import CONFIG, case
        from test_scale import large_case
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        build_site(case(), CONFIG, cls.root / 'small')
        build_site(large_case(), ProjectConfig(name='Fictional large records'), cls.root / 'large')
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(cls.root)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}/'
        cls.pw = sync_playwright().start()
        executable = os.environ.get('GENEALOGY_BROWSER_EXECUTABLE')
        cls.browser = cls.pw.chromium.launch(headless=True, **({'executable_path': executable} if executable else {}))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1280, 'height': 1000})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.context.close()
        self.assertEqual([], self.errors, 'Browser runtime errors')

    def open(self, site, query=''):
        self.page.goto(self.base + site + '/records.html' + query, wait_until='networkidle')
        self.page.locator('[data-records-count]').wait_for()

    def count(self):
        return self.page.locator('[data-records-count]').inner_text()

    def years(self):
        return self.page.locator('.records-table tbody td[data-label="Year"]').all_inner_texts()

    def query(self):
        return {key: value[0] for key, value in parse_qs(urlsplit(self.page.url).query).items()}

    def axe(self):
        if not os.environ.get('GENEALOGY_AXE_PATH'):
            return
        self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
        violations = self.page.evaluate(
            "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
            "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations.map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
        self.assertEqual([], violations)

    def test_source_register_links_the_cited_event_and_its_evidence(self):
        from genealogy.models import Citation
        from genealogy.site import _key
        from test_place_cards import case

        sample = case()
        record = next(row for row in sample.records(Citation) if row.id == 'register-1')
        record.record_date = '1830'
        record.transcription = 'Invented marriage of Ada and Bram.'
        build_site(sample, ProjectConfig(), self.root / 'register', directory_urls=True)
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'register/people/p-' + _key('ada') + '.html#source-register')
        register = page.locator('#source-register')
        self.assertEqual('1830', register.locator('.profile-date').inner_text())
        register.get_by_role('link', name='Chronology · Marriage').click()
        target = page.locator('#events ~ details[open] [data-event-id="ada-m"]')
        target.wait_for()
        self.assertEqual('1820', target.locator('.event-date').inner_text())
        target.locator('summary', has_text='Record detail').click()
        self.assertIn('Record date · 1830', target.inner_text())
        self.assertEqual(register.locator('h3 a').get_attribute('href'),
                         target.get_by_role('link', name='Open record').get_attribute('href'))
        page.locator('.profile-register > summary').click()
        self.assertTrue(register.is_hidden())
        target.get_by_role('link', name='Source register').click()
        self.assertTrue(register.locator('li:target').is_visible())
        register.get_by_role('link', name='Evidence ·').click()
        self.assertTrue(page.locator('article:target .evidence-table').is_visible())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        register.get_by_role('link', name='Read transcription').click()
        self.assertIn('/readings/', page.url)
        self.assertIn('Invented marriage of Ada and Bram.', page.locator('main').inner_text())

    def test_profile_draft_opens_from_a_bookmark_and_downloads_only_the_biography(self):
        from test_reader import profile_edition_case

        paths = build_site(profile_edition_case(), ProjectConfig(), self.root / 'biography', directory_urls=True)
        target = next(k for k in paths if k.startswith('people/p-') and "profile-update-disclosure" in paths[k].read_text())
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'biography/' + target + '#wikitree-update')
        texts = page.locator('#suggested-update textarea')
        self.assertIn("Before </textarea>.", texts.first.input_value())
        self.assertEqual("A family\nAda Shell.", texts.last.input_value())
        self.assertTrue(texts.evaluate_all("nodes => nodes.length === 2 && nodes.every(el => el.readOnly)"))
        captured = page.locator('#suggested-update .edition-columns summary').first
        captured.click()
        self.assertTrue(texts.first.is_hidden())
        self.assertTrue(texts.last.is_visible())
        captured.click()
        page.get_by_text("Compare the biographies line by line", exact=True).click()
        rows = page.locator(".profile-update-diff tbody tr:visible")
        rows.first.wait_for()
        self.assertEqual(2, rows.count())
        only = page.get_by_role("checkbox", name="Show changes only")
        only.check()
        self.assertEqual(1, rows.count())
        self.assertEqual(["Before </textarea>.", "Ada Shell."], rows.locator(".profile-diff-text").all_text_contents())
        only.uncheck()
        self.assertEqual(2, rows.count())
        page.locator('.profile-update-disclosure > summary').first.click()
        self.assertFalse(texts.first.is_visible())
        page.evaluate("location.hash='research-update'")
        texts.first.wait_for()
        with page.expect_download() as action:
            page.get_by_role("button", name="Download suggested biography").click()
        self.assertEqual(texts.last.input_value(), action.value.path().read_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_notable_portrait_keeps_its_caption_and_source_after_filtering(self):
        from test_reader import manuscript_example

        paths, _ = manuscript_example(self.root / "portraits", portrait=True)
        source, = [k for k in paths if k.startswith("references/r-") and k.endswith(".html")]
        page = self.page
        for width, height in ((1440, 960), (390, 844)):
            with self.subTest(width=width):
                page.set_viewport_size({"width": width, "height": height})
                page.goto(self.base + "portraits/notables.html")
                search = page.get_by_role("search", name="Filter this collection").get_by_role("searchbox")
                figure = page.locator("figure.notable-portrait")
                search.fill("unrelated entry")
                figure.wait_for(state="detached")
                search.fill("Arda")
                image = figure.get_by_role("img", name="Arda & her sketchbook")
                image.scroll_into_view_if_needed()
                self.assertGreater(image.evaluate("async img => {await img.decode(); return img.naturalWidth}"), 0)
                self.assertEqual("images/A%20%26%20B.png", figure.locator("a").first.get_attribute("href"))
                self.assertNotIn("Withheld portrait", page.locator("body").inner_text())
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width + 1)
                self.axe()
                figure.get_by_role("link", name="Image source").click()
                page.wait_for_url(self.base + "portraits/" + source)
                self.assertIn("An invented entry for Arda.", page.locator("body").text_content())

    def test_authored_source_notebook_opens_from_an_old_bookmark_and_locates_a_record(self):
        from test_reader import manuscript_example

        paths, _ = manuscript_example(self.root / "authored", authored=True)
        target, = [k for k in paths if k.startswith("people/p-") and k.endswith(".html")]
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(self.base + "authored/" + target + "#full-research")
        notebook = page.locator("#source-notebook")
        self.assertEqual(["Family & work", "Other records"], notebook.locator(".notebook-account h4").all_inner_texts())
        notebook.get_by_label("Search the source notebook").wait_for()
        self.assertTrue(notebook.evaluate("el => el.open"))
        heading = page.locator(".notebook-heading")
        self.assertGreaterEqual(heading.bounding_box()["y"], page.locator(".site-header").bounding_box()["height"] - 1)
        self.assertLess(heading.bounding_box()["y"], 160)
        page.set_viewport_size({"width": 1440, "height": 960})
        self.assertAlmostEqual(page.locator(".dossier-hero").bounding_box()["width"], notebook.bounding_box()["width"], delta=1)
        self.assertGreater(page.locator("h1").evaluate("el => parseFloat(getComputedStyle(el).fontSize)"), 60)
        preview = page.locator(".profile-document img")
        self.assertTrue(preview.evaluate("img => img.complete && img.naturalWidth > 0"))
        self.assertGreater(preview.bounding_box()["x"], page.locator("h1").bounding_box()["x"])
        views = page.locator(".profile-views")
        self.assertGreater(views.bounding_box()["y"], page.locator(".dossier-hero").bounding_box()["y"])
        views.locator("summary").click()
        views.get_by_label("People to include").select_option("family")
        self.assertIn("scope=family", views.get_by_role("link", name="Records").get_attribute("href"))
        views.locator("summary").click()
        page.set_viewport_size({"width": 390, "height": 844})
        notebook.locator(".study-map-frame select").select_option("0")
        self.assertIn("A record for this person", notebook.inner_text())
        notebook.get_by_role("button", name="Enlarge map").click()
        dialog = page.get_by_role("dialog", name="Places in this notebook")
        self.assertTrue(dialog.is_visible())
        dialog.get_by_role("button", name="Zoom study map in").click()
        self.assertIn("150%", dialog.inner_text())
        page.keyboard.press("Escape")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        notebook.locator(".notebook-account").first.get_by_role("link", name="Open the study").click()
        self.assertEqual("Family & work", page.locator("h1").inner_text())

    def test_biography_notebook_reads_a_copy_beyond_the_preview(self):
        from test_reader import manuscript_example

        paths, _ = manuscript_example(self.root / 'notebook', extra=24)
        target = next(k for k in paths if k.startswith('people/p-') and k.endswith('.html'))
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'notebook/' + target + '#source-notebook')
        notebook = page.locator('#source-notebook')
        together = notebook.get_by_label('Read together')
        together.check()
        self.assertEqual(8, notebook.locator('li details[open]').count())
        self.assertIn("Related claims", notebook.locator('.notebook-evidence').first.inner_text())
        together.uncheck()
        self.assertEqual(0, notebook.locator('li details[open]').count())
        notebook.get_by_role('button', name='Next records').click()
        notebook.locator('li summary').click()
        guide = notebook.get_by_role('combobox', name='Reading guide')
        guide.select_option('0')
        self.assertEqual('An invented entry for Arda.', notebook.locator('mark').inner_text())
        notebook.get_by_role('checkbox', name='Enlarge').check()
        self.assertTrue(notebook.locator('.notebook-large').is_visible())
        self.assertIn('images/A%20%26%20B.png', notebook.locator('img').get_attribute('src'))
        guide.select_option('')
        self.assertEqual(0, notebook.locator('mark').count())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        self.axe()
        search = notebook.get_by_role('searchbox')
        clear = notebook.get_by_role('button', name='Clear notebook search')
        self.assertTrue(clear.is_hidden())
        search.fill('Older register 20')
        self.assertEqual(1, notebook.locator('li').count())
        search.fill('Withheld')
        self.assertEqual(0, notebook.locator('li').count())
        clear.click()
        self.assertEqual('', search.input_value())
        self.assertTrue(clear.is_hidden())
        self.assertTrue(search.evaluate('el => el === document.activeElement'))
        self.assertEqual(24, notebook.locator('li').count())
        format_filter = notebook.get_by_role('combobox', name='Available material')
        format_filter.select_option('copies')
        search.fill('Older register 20')
        self.assertEqual(0, notebook.locator('li').count())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        clear.click()
        self.assertEqual('copies', format_filter.input_value())
        self.assertEqual(1, notebook.locator('li').count())
        self.assertTrue(notebook.locator('details').evaluate("el=>el.open"))
        self.assertIn('invented entry', notebook.locator('.notebook-passage').inner_text())
        format_filter.select_option('citation')
        self.assertEqual(24, notebook.locator('li').count())
        self.assertEqual(0, notebook.locator('img').count())
        search.fill('accounts 1819 older')
        self.assertEqual(1, notebook.locator('li').count())
        self.assertIn('Older register 19', notebook.locator('li').inner_text())

    def test_published_study_opens_an_earlier_copy_and_downloads_the_full_draft(self):
        from test_reader import edition_case

        paths = build_site(edition_case(), ProjectConfig(), self.root / 'edition', directory_urls=True)
        target = next(p for p in paths if p.startswith('studies/s-') and p.endswith('.html')
                      and "and earlier publication" in paths[p].read_text())
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'edition/' + target)
        self.assertEqual(0, page.locator('script[src*="data/studies/"]').count())
        page.locator('.study-edition > summary').click()
        reading = page.locator('.study-edition textarea')
        self.assertIn('Before </textarea>.', reading.first.input_value())
        page.locator('.edition-difference summary').click()
        self.assertIn('+After [[register|the entry]].', page.locator('.edition-difference pre').inner_text())
        with page.expect_download() as action:
            page.get_by_role('button', name='Download draft').click()
        self.assertEqual(reading.last.input_value(), action.value.path().read_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_citation_only_place_opens_its_unlinked_records(self):
        from test_reader import quay_records

        paths = build_site(quay_records(), ProjectConfig(), self.root / 'quay', directory_urls=True)
        target = next(p for p in paths if p.startswith('places/pl-') and p.endswith('.html'))
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'quay/' + target)
        page.locator('.place-origin summary').click()
        self.assertTrue(page.locator('.place-origin .record-id').is_visible())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.get_by_role('link', name='Review records without a linked person').click()
        page.locator('[name=citation]').wait_for()
        self.assertEqual('unresolved', page.locator('[name=citation]').input_value())
        self.assertEqual(['1800', '1820'], self.years())
        self.assertNotIn('Withheld imports', page.locator('main').inner_text())
        page.goto(self.base + 'quay/transcriptions.html?stage=To+transcribe#readings')
        self.assertEqual('To transcribe', page.locator('[name=stage]').input_value())
        page.locator('.reader-list').get_by_role('link', name='Early tolls', exact=False).first.click()
        page.locator('#passage-index-description').wait_for()
        self.assertEqual(0, page.locator('.annotation-lines li button').count())
        self.assertIn('No transcription supplied', page.locator('.annotation-lines').inner_text())
        page.get_by_role('button', name='Add an explicit text line').click()
        self.assertEqual('', page.locator('.annotation-editor').get_by_label('Original wording').input_value())

    def test_filters_sort_and_the_address(self):
        self.open('small')
        self.assertEqual('1–5 of 5 cited records', self.count())
        self.assertEqual(['1801', '1822', '1841', 'Undated', 'Undated'], self.years())
        self.assertTrue(self.page.locator('.records-filters').is_visible())
        self.assertFalse(self.page.locator('[data-records-static]').is_visible())
        # The script draws the same row as the page: links, badge and the abstract's line.
        first = self.page.locator('.records-table tbody tr').first
        self.assertEqual('Ada Fable', first.locator('td[data-label="People"] a').inner_text())
        self.assertEqual('evidence.html#confidence-documented', first.locator('.evidence-badge').get_attribute('href'))
        details = first.locator('td[data-label="Details"]')
        self.assertEqual('Invented parish register (entry 75)', details.locator('a[href^="sources.html#"]').inner_text())
        self.assertTrue(details.get_by_role('link', name='Read record').get_attribute('href').startswith('references/r-'))
        self.assertTrue(first.locator('.records-abstract').inner_text().endswith('…'))
        self.assertIn('+1 more', self.page.locator('.records-table tbody tr').nth(2).inner_text())
        self.page.locator('select[name=type]').select_option('census')
        self.assertEqual('1–3 of 3 matching records (of 5)', self.count())
        self.page.locator('input[name=year_from]').fill('1820')
        self.assertEqual(['1841'], self.years())
        self.assertEqual({'type': 'census', 'year_from': '1820'}, self.query())
        self.page.get_by_role('button', name='Clear filters').click()
        self.assertEqual('1–5 of 5 cited records', self.count())
        self.assertEqual({}, self.query())
        self.page.locator('select[name=evidence]').select_option('unassessed')
        self.assertEqual(['1822', 'Undated'], self.years())
        self.page.locator('select[name=evidence]').select_option('')
        self.page.locator('.records-filters input[name=q]').fill('bram household')
        self.assertEqual(['1841'], self.years())
        self.page.locator('.records-filters input[name=q]').fill('zzz-nothing')
        self.assertIn('No records match these filters', self.count())
        self.assertFalse(self.page.locator('.records-table').is_visible())
        # A shared address opens the same view; newest first keeps undated records last.
        self.open('small', '?sort=year-desc&evidence=assessed')
        self.assertEqual(['1841', '1801', 'Undated'], self.years())
        self.page.locator('select[data-records-sort]').select_option('person')
        self.assertEqual('Ada Fable', self.page.locator('.records-table tbody tr').first.locator('td[data-label="People"] a').first.inner_text())
        self.assertEqual({'sort': 'person', 'evidence': 'assessed'}, self.query())
        self.axe()

    def test_shared_search_filters_other_references_by_words_dates_and_people(self):
        self.open('small')
        page = self.page
        references = page.locator('.reference-summary li')
        self.assertIn('folio 9', page.locator('.reference-summary').inner_text())
        count = references.count()
        page.locator('select[name=type]').select_option('parish-register')
        self.assertEqual(count, references.count())
        query = page.locator('.records-filters input[name=q]')
        query.fill('folio 9')
        self.assertEqual(1, references.count())
        page.locator('[name=year_from]').fill('1800')
        self.assertEqual(0, references.count())
        page.reload(wait_until='networkidle')
        self.assertEqual(0, references.count())
        page.locator('[data-records-clear]').click()
        self.assertEqual(count, references.count())
        self.open('small', '?person=p0001')
        self.assertEqual(0, references.count())
        self.assertGreater(page.locator('.records-table tbody tr').count(), 0)

    def test_source_shortcuts_timeline_scales_and_undated_records(self):
        from genealogy.models import AccessLevel, Citation, Source
        from test_records_page import CONFIG, case
        sample = case()
        sample.add(Source("s3", "Invented household returns", "survey", sensitivity=AccessLevel.PUBLIC))
        for year in (1658, 1803, 1807, 1907):
            sample.add(Citation(f"early-{year}", "s2", locator=f"early folio {year}",
                                record_date=str(year), sensitivity=AccessLevel.PUBLIC))
        build_site(sample, CONFIG, self.root / "source-catalogue", directory_urls=True)
        page = self.page
        home = self.base + "source-catalogue/"
        page.goto(home + "sources/census/unresolved/before-1800/")
        rows = page.locator(".reference-table tbody tr")
        rows.first.wait_for()
        self.assertEqual(1, rows.count())
        self.assertIn("1658", rows.first.inner_text())
        self.assertEqual("Not recorded", page.locator("[name=ref_area]").input_value())
        chart = page.locator(".reference-periods")
        centuries = chart.get_by_role("group", name="Centuries")
        self.assertTrue(centuries.is_visible())
        original = page.viewport_size
        page.set_viewport_size({"width": 360, "height": 800})
        self.assertGreaterEqual(centuries.get_by_role("button").count(), 4)
        self.assertTrue(centuries.evaluate("strip => strip.scrollWidth <= strip.clientWidth"))
        page.set_viewport_size(original)
        self.assertTrue(chart.get_by_role("group", name="Decades").is_visible())
        years = chart.get_by_role("group", name="Years")
        self.assertTrue(years.get_by_role("button", name="1658 · 1 reference", exact=True).is_visible())
        self.assertLessEqual(years.get_by_role("button").count(), 8)
        chart.get_by_role("button", name="Log", exact=True).click()
        page.reload()
        self.assertEqual("true", chart.get_by_role("button", name="Log", exact=True).get_attribute("aria-pressed"))
        chart.locator(".reference-bars button[aria-label^='1800s']").first.click()
        self.assertEqual("1800", page.locator("[name=ref_from]").input_value())
        self.assertEqual("1899", page.locator("[name=ref_to]").input_value())
        chart.locator(".reference-bars").last.locator("button").first.click()
        self.assertEqual("1809", page.locator("[name=ref_to]").input_value())
        chart.locator(".reference-bars").last.locator("button[aria-label^='1807 ']").click()
        self.assertEqual(1, rows.count())
        chart.get_by_role("button", name="Undated", exact=False).click()
        self.assertEqual(2, rows.count())
        for name in ("folio 9", "folio 12"):
            self.assertEqual(1, rows.filter(has_text=name).count())
        chart.get_by_role("group", name="Decades").locator("button[aria-label^='1800s']").click()
        self.assertEqual(2, rows.count())
        self.assertEqual("", page.locator("[name=ref_dated]").input_value())
        page.locator('[name=ref_q]').fill("folio 12")
        self.assertTrue(chart.locator(".reference-bars").first.is_hidden())
        self.assertIn("no recorded year", chart.inner_text())
        page.goto(home + "sources/census/unresolved/1803/")
        self.assertIn("1803", rows.first.inner_text())
        self.assertEqual(1, rows.count())
        page.goto(home + "sources.html")
        page.locator('.library-guides a', has_text='Census').click()
        self.assertEqual(1, page.locator('[data-collection=census]').count())
        page.locator('.collection-locations a[href*="?coll=s2"]').click()
        self.assertEqual(7, rows.count())
        self.assertIn("s2", page.locator('[name=ref_source]').input_value())

    def test_published_collection_filters_open_citations_and_can_be_removed_separately(self):
        page = self.page
        page.goto(self.base + 'small/sources.html?cat=parish-register&ev=r&linked=yes&period=1800-1849')
        rows = page.locator('.reference-table tbody tr')
        self.assertEqual(1, rows.count())
        self.assertIn('1801', rows.first.inner_text())
        self.assertEqual(5, rows.first.locator('td').count())
        page.locator('details.reference-filters summary').click()
        self.assertTrue(page.locator('[name=ref_q]').is_visible())
        self.assertTrue(page.locator('[name=ref_sort]').is_visible())
        self.assertTrue(page.get_by_role('button', name='Clear reference filters').is_visible())
        page.get_by_role('button', name='Remove Evidence held filter', exact=False).click()
        self.assertEqual(2, rows.count())
        self.assertNotIn('ev=', page.url)
        page.reload()
        self.assertEqual(2, rows.count())
        page.get_by_role('button', name='Clear reference filters').click()
        self.assertEqual(5, rows.count())
        page.goto(self.base + 'small/sources.html?coll=s2&year=undated&linked=no')
        self.assertEqual(1, rows.count())
        self.assertIn('folio 9', rows.first.inner_text())
        page.goto(self.base + 'small/sources.html?id=c2')
        self.assertEqual(1, rows.count())
        self.assertIn('folio 3', rows.first.inner_text())
        page.goto(self.base + 'small/sources.html?cat=unknown-collection')
        self.assertEqual(0, rows.count())
        self.assertIn('No references', page.locator('.collected .reader-count').inner_text())

    def test_year_links_match_each_explicit_year_without_inventing_intervening_records(self):
        from genealogy.models import Citation
        from test_records_page import CONFIG, case

        sample = case()
        next(c for c in sample.records(Citation) if c.id == "c2").record_date = "1841 and 1911"
        build_site(sample, CONFIG, self.root / "returns")
        page = self.page
        page.goto(self.base + "returns/sources.html?year=1911#source-list")
        rows = page.locator(".reference-table tbody tr")
        self.assertEqual(1, rows.count())
        self.assertIn("1841 and 1911", rows.first.inner_text())
        page.get_by_role("link", name="Search records and references together").click()
        page.locator("[data-records-count]").wait_for()
        self.assertEqual(["1841 and 1911"], self.years())
        page.goto(self.base + "returns/sources.html?year=1901#source-list")
        self.assertIn("No references", page.locator(".collected .reader-count").inner_text())
        page.goto(self.base + "returns/sources.html?period=1900-1949#source-list")
        self.assertIn("No references", page.locator(".collected .reader-count").inner_text())

    def test_reference_index_retry_reuses_the_address_and_the_latest_record_filters(self):
        page = self.page
        endpoint = "**/data/references-directory.js"
        for path in ("sources.html?period=undated&coll=s2#source-list", "records.html"):
            with self.subTest(path=path):
                page.route(endpoint, lambda route: route.abort())
                page.goto(self.base + "small/" + path)
                warning = page.locator(".reference-loading")
                warning.get_by_role("link", name="Browse the reference index").wait_for()
                if path.startswith("records"):
                    page.locator("[data-records-filters] input[name=q]").first.fill("no-possible-reference")
                page.unroute(endpoint)
                warning.get_by_role("button", name="Try again").click()
                page.locator(".reference-search").wait_for(state="attached")
                self.assertEqual(0, warning.count())
                if path.startswith("sources"):
                    rows = page.locator(".reference-table tbody tr")
                    self.assertEqual(2, rows.count())
                    entries = " ".join(rows.all_inner_texts())
                    self.assertIn("folio 9", entries)
                    self.assertIn("folio 12", entries)
                    self.assertEqual("Undated", page.locator("[name=ref_dated]").input_value())
                else:
                    self.assertEqual("0", page.locator("#other-refs span").inner_text())
                    page.locator("[data-records-filters] input[name=q]").first.fill("")
                    self.assertIn("folio 9", page.locator(".reference-summary").inner_text())

    def test_reference_name_order_uses_recorded_surnames_and_places_unnamed_rows_last(self):
        from genealogy.models import Name, Person
        from test_records_page import CONFIG, case

        sample = case()
        for person in sample.records(Person):
            if person.id == "p0001":
                person.names = [Name("Ada Gale", surname="Gale")]
            if person.id == "p0003":
                person.names = [Name("Cora de Lo", surname="de Lo")]
        build_site(sample, CONFIG, self.root / "surname")
        page = self.page
        page.goto(self.base + "surname/sources.html?sort=name")
        cells = page.locator(".reference-table tbody td[data-label=People]")
        self.assertIn("Cora de Lo", cells.first.inner_text())
        self.assertIn("No person linked", cells.last.inner_text())
        page.locator("[name=ref_sort]").select_option("-people")
        self.assertIn("Ada Gale", cells.first.inner_text())
        self.assertIn("No person linked", cells.last.inner_text())

    def test_library_search_sort_more_and_export_include_all_matching_references(self):
        import json
        page = self.page
        page.goto(self.base + 'large/sources.html', wait_until='networkidle')
        rows = page.locator('.reference-table tbody tr')
        self.assertEqual(40, rows.count())
        page.get_by_role('button', name='Show more references').click()
        self.assertEqual(80, rows.count())
        with page.expect_download() as event:
            page.get_by_role('button', name='Export references').click()
        self.assertEqual(401, len(json.loads(event.value.path().read_text())))
        page.get_by_label('Search references', exact=True).fill('volume 0390')
        self.assertEqual(1, rows.count())
        page.locator('[name=ref_sort]').select_option('-date')
        page.reload(wait_until='networkidle')
        self.assertEqual(1, rows.count())
        self.assertEqual('-date', page.locator('[name=ref_sort]').input_value())
        self.assertIn('0390', rows.first.inner_text())

    def test_a_large_site_searches_and_pages_every_record(self):
        self.open('large')
        self.assertEqual('1–50 of 401 cited records', self.count())
        self.assertFalse(self.page.locator('[data-records-pages]').is_visible())
        self.assertEqual(50, self.page.locator('.records-table tbody tr').count())
        self.page.get_by_role('button', name='Next →').click()
        self.assertEqual('51–100 of 401 cited records', self.count())
        self.page.locator('.records-filters input[name=q]').fill('Person 0390')
        # The shared record also cites this person, beyond its first three displayed names.
        self.assertEqual('1–2 of 2 matching records (of 401)', self.count())
        self.assertIn('Invented register volume 0390 (folio 390)', self.page.locator('.records-table tbody').inner_text())
        self.assertFalse(self.page.locator('.records-table + .pagination, [data-records] + .pagination').is_visible())
        self.axe()

    def test_phone_width_and_no_javascript(self):
        for site in ('small', 'large'):
            self.page.set_viewport_size({'width': 390, 'height': 900})
            self.open(site)
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 391, site)
            self.axe()
        nojs = self.browser.new_context(java_script_enabled=False)
        try:
            page = nojs.new_page()
            page.goto(self.base + 'large/records.html')
            self.assertEqual(100, page.locator('.records-table tbody tr').count())
            self.assertFalse(page.locator('.records-filters').is_visible())
            self.assertTrue(page.locator('[data-records-pages]').is_visible())
            page.locator('[data-records-pages] a').nth(1).click()
            self.assertIn('records/page-2.html', page.url)
            self.assertEqual(100, page.locator('.records-table tbody tr').count())
        finally:
            nojs.close()


if __name__ == '__main__':
    unittest.main()

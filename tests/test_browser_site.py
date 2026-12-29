"""Opt-in browser contract: installed site, mobile navigation, tools and real uploads."""
from __future__ import annotations

import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urljoin, urlsplit

from genealogy.case import CaseStore, ResearchCase
from genealogy.config import ProjectConfig
from genealogy.models import AccessLevel, Event, LivingStatus, Name, Person, Place, ResearchQuestion
from genealogy.server import UploadServer
from genealogy.site import SOURCES_PER_PAGE, build_site

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class BrowserSiteTests(unittest.TestCase):
    page_audits = None  # The serial runner can resume independent page/width checks.

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        config = ProjectConfig.load(ROOT / 'examples/demo/genealogy.toml')
        # The demo sets no contact; a fictional one adds the corrections page and dossier links.
        config.raw.setdefault('site', {})['contact_email'] = 'corrections@example.invalid'
        # A fictional spelling variant: Iona Hayle is grouped and found with the Hale family.
        config.names = {'variants': {'Hale': ['Hayle', 'Hail']}}
        config.validate()
        case = CaseStore(ROOT / 'examples/demo/cases').load(config.default_case)
        case.add_many(cls.variant_person('person:43', 'Iona Hayle', 'Hayle'))
        # The demo study compares three fictional groups and draws how they connect.
        demo = next(s for s in case.records('Study') if s.id == 'study:households')
        demo.groups = [{'id': 'lantern', 'title': 'Lanternford register children', 'member_ids': ['person:01', 'person:05'], 'note': 'One register entry.'},
                       {'id': 'willow', 'title': 'Willowmere household', 'member_ids': ['person:13', 'person:14']},
                       {'id': 'ember', 'title': 'Ember lodgers', 'member_ids': ['person:09', 'person:10']}]
        demo.links = [{'from': 'lantern', 'to': 'willow', 'status': 'probable', 'evidence_ids': ['evidence:parent:5']},
                      {'from': 'willow', 'to': 'ember', 'status': 'possible', 'note': 'A shared surname only.'}]
        demo.next_records = ['The Willowmere returns for 1811.']
        case.add(ResearchQuestion("q-closed-test", "Was the harbour reference resolved?", ["person:01"],
                                  status="resolved", sensitivity=AccessLevel.PUBLIC))
        build_site(case, config, cls.root / 'nested')
        from test_scale import PEOPLE, large_case  # tests/ is on the path under unittest discovery
        cls.large_people = PEOPLE
        build_site(large_case(), ProjectConfig(name='Fictional large tree'), cls.root / 'large')
        # The same on a large site, whose catalogue rows are built from the shared data.
        variants = large_case()
        variants.add_many(cls.variant_person('p9999', 'Odo Fabel', 'Fabel'))
        build_site(variants, ProjectConfig(name='Fictional large variants', names={'variants': {'Fable': ['Fabel']}}), cls.root / 'large-variants')
        from test_reader import manuscript_example
        _, cls.reading = manuscript_example(cls.root / "reading")
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0),
            partial(QuietHandler, directory=str(cls.root)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}/nested/'
        cls.upload = UploadServer(cls.root / 'workspace', port=0)
        cls.upload_thread = threading.Thread(target=cls.upload.serve_forever, daemon=True)
        cls.upload_thread.start()
        cls.pw = sync_playwright().start()
        # Playwright's managed Chromium by default; GENEALOGY_BROWSER_EXECUTABLE
        # selects a locally installed Chromium/Chrome instead.
        executable = os.environ.get('GENEALOGY_BROWSER_EXECUTABLE')
        cls.browser = cls.pw.chromium.launch(headless=True,
            **({'executable_path': executable} if executable else {}))

    @staticmethod
    def variant_person(pid, name, surname):
        return [Person(pid, names=[Name(name, surname=surname)], living=LivingStatus.DECEASED, event_ids=[f'{pid}-birth'],
                       sensitivity=AccessLevel.PUBLIC),
                Event(f'{pid}-birth', 'birth', date='1851', participant_ids=[pid], sensitivity=AccessLevel.PUBLIC)]

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.upload.shutdown()
        cls.upload.server_close()
        cls.thread.join()
        cls.upload_thread.join()
        cls.temp.cleanup()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1000})
        self.page = self.context.new_page()
        self.errors = []
        self.external = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        def route(request):
            if urlsplit(request.request.url).hostname not in ('127.0.0.1', None):
                self.external.append(request.request.url)
                request.abort()
            else:
                request.continue_()
        self.page.route('**/*', route)

    def tearDown(self):
        self.context.close()
        self.assertEqual([], self.errors, 'Browser runtime errors')
        self.assertEqual([], self.external, 'Public site must work without outside requests')

    def filter(self, control):
        """A catalogue filter control, its filter group (a details pill) opened first."""
        group = self.page.locator('details.filter-group', has=control)
        if group.count() and not group.evaluate('d => d.open'):
            group.locator('summary').click()
        return control

    def surname_filter(self):
        """The surname a ?surname= link filters on, shown in the Name menu ("Surname: Hale (5, incl. Hayle) Remove")."""
        return self.filter(self.page.locator('.catalogue-surname-filter'))

    def evidence_dossier(self, routes):
        """A dossier whose claims show their records and assessments as a table."""
        return next(r for r in routes if r.startswith('people/') and 'class="evidence-table"' in (self.root / 'nested' / r).read_text())

    def test_routes_images_mobile_and_no_javascript(self):
        dossier = json.loads((self.root / 'nested' / 'data' / 'routes.json').read_text())
        routes = ['index.html', 'catalogue.html', 'tree.html', 'timeline.html', 'places.html',
                  'sources.html', 'research.html', 'compare.html', 'connections.html', 'evidence.html',
                  'studies.html', 'findings.html', 'branches.html', 'sitemap.html', 'corrections.html',
                  next(route for route in dossier if route.startswith('people/')),
                  next(route for route in dossier if route.startswith('studies/')), self.evidence_dossier(dossier)]
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for route in routes:
                response = self.page.goto(self.base + route, wait_until='networkidle')
                self.assertEqual(200, response.status, (width, route))
                self.assertEqual(1, self.page.locator('h1').count(), route)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1, route)
            if width == 390:
                self.page.locator('#menu-toggle').click()
                self.assertEqual('true', self.page.locator('#menu-toggle').get_attribute('aria-expanded'))
                self.assertTrue(self.page.locator('.site-sidebar').is_visible())
                # A section's link opens its first page, where the section lists its pages.
                self.page.locator('.site-sidebar a[data-group="people"]').click()
                self.assertIn('catalogue.html', self.page.url)
                self.assertEqual('page', self.page.locator('.site-sidebar a[data-view="people"]').get_attribute('aria-current'))
        nojs = self.browser.new_context(java_script_enabled=False)
        try:
            page = nojs.new_page()
            page.goto(self.base + 'catalogue.html')
            self.assertEqual(43, page.locator('[data-person-id]').count())  # the demo's 42 and Iona Hayle
            page.goto(self.base + 'sources.html')
            self.assertEqual(3, page.locator('[data-source-id]').count())
        finally:
            nojs.close()

    def test_comparison_viewer_loads_only_the_open_pair_and_switches_dimensions(self):
        from test_compare_rendered import captured_review

        page = self.page
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            root = Path(folder)
            captured_review(root, page.screenshot(type="jpeg", clip={"x": 0, "y": 0, "width": 30, "height": 20}))
            page.goto(urljoin(self.base, f"../{root.name}/index.html"))
            dialog = page.locator("#viewer")
            images = dialog.locator("img[src]")
            self.assertEqual(0, images.count())
            page.locator(".compare").first.click()
            self.assertEqual(2, images.count())
            self.assertIn("-1440-reference.jpg", images.first.get_attribute("src"))
            page.locator("#next").click()
            self.assertTrue(page.locator("#next").is_disabled())
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator('[data-size="390"]').click()
            page.locator('[data-mode="slider"]').click()
            page.locator("#split").press("ArrowRight")
            self.assertEqual("51%", dialog.locator(".shots").evaluate("el => el.style.getPropertyValue('--split')"))
            self.assertIn("-390-reader.jpg", images.last.get_attribute("src"))
            page.wait_for_function("Array.from(document.images).every(img => img.complete && img.naturalWidth)")
            self.assertTrue(dialog.evaluate("el => el.scrollWidth <= el.clientWidth"))
            page.keyboard.press("Escape")
            page.wait_for_selector("#viewer img[src]", state="detached")
            self.assertEqual(0, images.count())
            self.assertTrue(page.locator(".compare").first.evaluate("el=>document.activeElement===el"))

    def test_layout_comparison_measures_the_reading_width_at_both_breakpoints(self):
        from tools.compare_rendered import MEASURE

        page = self.page
        page.goto(self.base + "compare.html")
        for width in (1440, 390):
            page.set_viewport_size({"width": width, "height": 900})
            measured = page.evaluate(MEASURE)
            main = page.locator("#main-content")
            expected = main.evaluate("""el => {
              const css=getComputedStyle(el);
              return el.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight);
            }""")
            self.assertAlmostEqual(expected, measured["content"]["width"], delta=1)
            self.assertGreater(measured["main"]["width"], measured["content"]["width"])
            self.assertEqual(15 if width == 1440 else 14, measured["main"]["size"])
            self.assertAlmostEqual(24 if width == 1440 else 22.4, measured["main"]["line"], places=1)
            self.assertEqual(width == 1440, measured["rail"] is not None)
            if measured["rail"]:
                self.assertEqual(13, measured["rail"]["size"])
            self.assertEqual(15 if width == 1440 else 13, measured["lead"]["size"])

        # Some readers put the masthead outside main or move a closed menu
        # off canvas without changing its CSS visibility.
        page.evaluate("""() => {
          document.body.innerHTML = `
            <aside class="g-rail" style="position:fixed;width:200px;left:-200px">Menu</aside>
            <div id="g-page"><h1 style="font-size:45px">Family timeline</h1>
              <main><h1 class="sr-only">Timeline</h1><p class="r-kicker">Research</p>
              <p style="font-size:17px">A list of dated findings.</p></main>
            </div>`;
        }""")
        measured = page.evaluate(MEASURE)
        self.assertIsNone(measured["rail"])
        self.assertEqual(45, measured["heading"]["size"])
        self.assertEqual(17, measured["lead"]["size"])

    def test_connections_read_recorded_links_and_compare_the_same_people(self):
        page = self.page
        page.goto(self.base + "connections.html?person=Ada+Alder&b=person%3A05&policy=recorded&partners=0&proposed=1")
        self.assertEqual("person:01", page.locator("[data-connection-a]").input_value())
        self.assertFalse(page.locator("[data-connection-partners]").is_checked())
        self.assertTrue(page.locator("[data-connection-uncertain]").is_checked())
        self.assertEqual(1, page.locator(".connection-steps > li").count())
        page.locator(".pair-tools").get_by_text("Compare people").click()
        page.wait_for_url("**/compare.html?*")
        page.locator(".comparison .card").nth(1).wait_for()
        self.assertEqual(2, page.locator(".comparison .card").count())
        self.assertIn("Open questions", page.locator(".comparison").inner_text())
        self.assertIn("Source readings", page.locator(".comparison").inner_text())
        self.assertIn("Source quality", page.locator(".comparison").inner_text())
        self.assertIn("Recorded date range", page.locator(".comparison").inner_text())
        with page.expect_download() as result:
            page.locator(".pair-tools").get_by_text("Download comparison").click()
        exported = json.loads(result.value.path().read_text())
        self.assertEqual([p["id"] for p in exported["people"]], ["person:01", "person:05"])

    def test_open_one_question_from_the_queue_and_return_to_all_review_items(self):
        page = self.page
        page.goto(self.base + "queue.html", wait_until="networkidle")
        page.locator(".queue-table tbody tr td:first-child a").first.click()
        page.locator(".research-extract summary").click()
        self.assertIn(page.locator("h1").inner_text(), page.locator(".research-extract textarea").input_value())
        page.get_by_role("link", name="Review this item").click()
        page.locator("details.review-editor[open]").wait_for()
        self.assertEqual(1, page.locator(".review-editor").count())
        page.get_by_role("button", name="Show all items").click()
        self.assertGreater(page.locator(".review-editor").count(), 1)
        self.assertNotIn("?item=", page.url)

    def test_annotated_passages_preserve_the_source_and_image_region(self):
        page = self.page
        page.goto(urljoin(self.base, "../reading/transcriptions.html"), wait_until="networkidle")
        page.locator('.reader-list h2 a').first.click()
        workshop = page.locator('.source-workshop')
        if not workshop.evaluate("node => node.open"):
            workshop.locator(':scope > summary').click()
        workshop.get_by_role('button', name='Add an explicit text line').click()
        dialog = page.locator('.annotation-editor')
        dialog.get_by_label('Original wording').fill('The quay')
        dialog.get_by_label('Modern interpretation').fill('The harbour')
        dialog.get_by_label('Mark the reading as uncertain').check()
        for name, value in (("x", 70), ("y", 20), ("w", 40), ("h", 10)):
            dialog.locator(f'[name="{name}"]').fill(str(value))
        dialog.get_by_role('button', name='Save annotation').click()
        self.assertIn("inside the image", dialog.locator('[role=alert]').inner_text())
        dialog.locator('[name=w]').fill('20')
        dialog.get_by_role('button', name='Save annotation').click()
        dialog.wait_for(state='hidden')
        self.assertIn("Uncertain", workshop.locator('.annotation-selection').inner_text())
        workshop.get_by_role("button", name="View cited image", exact=False).click()
        workshop.locator('.document-region').wait_for()
        self.assertEqual("70%", workshop.locator('.document-region').evaluate('e => e.style.left'))
        with page.expect_download() as event:
            workshop.get_by_role("button", name="Export annotations").click()
        payload = json.loads(event.value.path().read_text())
        line = payload['documents']['r1']['lines'][-1]
        self.assertEqual(('The quay', 'The harbour', True), (line['text'], line['modern'], line['uncertain']))
        page.reload(wait_until="networkidle")
        if not workshop.evaluate("node => node.open"):
            workshop.locator(':scope > summary').click()
        workshop.locator('.annotation-lines button').last.click()
        self.assertIn("Uncertain", workshop.locator('.annotation-selection').inner_text())
        self.assertEqual(self.reading, page.locator('[data-reading=transcription]').text_content())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_collection_search_filters_references_and_preserves_the_query_across_collections(self):
        page = self.page
        page.goto(urljoin(self.base, "../reading/sources/accounts/"), wait_until="networkidle")
        box = page.locator('[data-collection="accounts"]')
        box.locator('.reference-table tbody tr').first.wait_for()
        self.assertEqual(1, box.locator('.reference-table tbody tr').count())
        box.get_by_role("searchbox", name="Search references", exact=True).fill("Fictional register")
        self.assertEqual(1, box.locator('.reference-table tbody tr').count())
        box.get_by_role("link", name="Search all collections").click()
        self.assertEqual('Fictional register', page.locator('[name=ref_q]').input_value())
        page.go_back(wait_until="networkidle")
        box.get_by_role("searchbox", name="Search references", exact=True).fill("Withheld reading")
        self.assertEqual(0, box.locator('.reference-table tbody tr').count())
        box.get_by_role("button", name="Clear reference filters").click()
        box.locator('.reference-table tbody tr a').first.click()
        self.assertIn("/references/r-", page.url)

    def test_search_full_transcript_step_through_words_and_inspect_approved_copy(self):
        page = self.page
        page.goto(urljoin(self.base, "../reading/transcriptions.html"), wait_until="networkidle")
        page.locator('.reader-filters [name="q"]').fill("quayside")
        page.locator(".reader-list h2 a").click()
        self.assertIn('/readings/r-', page.url)
        page.get_by_role("button", name="Inspect image", exact=False).click()
        page.get_by_role("button", name="Expand image").click()
        page.locator("dialog.document-expanded img").wait_for()
        page.keyboard.press("Escape")
        page.locator("dialog.document-expanded").wait_for(state="detached")
        page.locator(".manuscript img").wait_for()
        page.get_by_role("button", name="Zoom in").click()
        self.assertEqual("150%", page.locator(".manuscript output").inner_text())
        page.get_by_role("button", name="Clean ink").click()
        self.assertIn("grayscale", page.locator(".manuscript img").get_attribute("style"))
        page.get_by_role("button", name="Next step").click()
        self.assertEqual("invented", page.locator(".passage mark").inner_text())
        page.get_by_role("button", name="Colour letter groups").click()
        self.assertEqual(4, page.locator(".passage mark span").count())
        page.get_by_label("Step by").select_option("line")
        self.assertIn("Arda", page.locator(".passage mark").inner_text())
        page.get_by_role("button", name="Next step").click()
        self.assertIn("quayside", page.locator(".passage mark").inner_text())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.get_by_role("button", name="Close preview").click()
        self.assertEqual(0, page.locator(".manuscript img").count())
        with page.expect_download() as result:
            page.get_by_role("button", name="Download reading").click()
        self.assertEqual(self.reading, result.value.path().read_text())
        page.get_by_role("button", name="Find Arda in the transcription").click()
        self.assertEqual("Arda", page.locator(".passage mark").inner_text())
        self.assertIn("No matching words", page.locator(".spelling-review li").last.inner_text())
        page.get_by_label("Find words in the text").fill("at the quayside")
        page.get_by_role("button", name="Find next").click()
        self.assertEqual("At", page.locator(".passage mark").inner_text())
        page.get_by_role("link", name="Source record").first.click()
        self.assertIn("/references/r-", page.url)
        workshop = page.locator(".source-workshop[open]")
        workshop.wait_for()
        evidence = page.get_by_role("heading", name="Published source evidence")
        assessments = page.get_by_role("heading", name="Assertions and assessments")
        page.set_viewport_size({"width": 1440, "height": 960})
        self.assertGreater(assessments.bounding_box()["x"], evidence.bounding_box()["x"])
        self.assertLess(assessments.bounding_box()["y"], workshop.bounding_box()["y"])
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertGreater(assessments.bounding_box()["y"], evidence.bounding_box()["y"])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_offline_file_navigation_surname_filter_and_family_dossier(self):
        site = self.root / 'nested'
        self.page.goto((site / 'catalogue.html').as_uri() + '?surname=Alder')
        self.page.locator('.pagination').wait_for()
        self.assertEqual('Surname: Alder (6) Remove', self.surname_filter().text_content())
        self.assertEqual(6, self.page.locator('[data-person-id]:visible').count())
        self.page.locator('[data-person-id]:visible a').first.click()
        self.assertIn('/people/', self.page.url)
        family = self.page.locator('.family-summary')
        self.assertTrue(family.is_visible())
        self.assertGreater(family.locator('a.evidence-badge').count(), 0)
        family.locator('a.evidence-badge').first.click()
        self.page.wait_for_url('**/evidence.html#*')
        self.page.locator('dt:target').wait_for(state='visible')
        self.page.goto((site / 'branches.html').as_uri())
        self.page.locator('a[href="catalogue.html?surname=Cairn"]').click()
        self.page.locator('.pagination').wait_for()
        self.assertEqual('Surname: Cairn (6) Remove', self.surname_filter().text_content())
        self.assertEqual(6, self.page.locator('[data-person-id]:visible').count())
        self.page.goto((site / 'branches.html').as_uri())
        self.page.locator('a[href^="tree.html?person="]').first.click()
        self.page.locator('#tree-output svg').wait_for()
        self.assertEqual('true', self.page.locator('[data-tree-view="family"]').get_attribute('aria-pressed'))
        self.page.set_viewport_size({'width': 390, 'height': 900})
        self.page.go_back()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 391)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_wcag_aa_on_every_page_type_at_both_widths(self):
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        routes = json.loads((self.root / 'nested' / 'data' / 'routes.json').read_text())
        pages = [r for r in routes if not r.startswith(('people/', 'studies/'))]
        pages += [next(r for r in routes if r.startswith(prefix)) for prefix in ('people/', 'studies/')]
        self.assertIn('corrections.html', pages)
        pages.append(self.evidence_dossier(routes))
        # The demo study draws a chronology of its people.
        pages.append(next(r for r in routes if r.startswith('studies/s-') and 'class="chronology"' in (self.root / 'nested' / r).read_text()))
        # And its households, connection diagram and records still to inspect.
        pages.append(next(r for r in routes if r.startswith('studies/s-') and 'class="groups-chart"' in (self.root / 'nested' / r).read_text()))
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for route in pages:
                if self.page_audits:
                    token = self.page_audits.token(self.root / 'nested', route, width)
                    if self.page_audits.passed(token):
                        continue
                with self.subTest(width=width, route=route):
                    self.page.goto(self.base + route, wait_until='networkidle')
                    if route.startswith('people/'):  # the section menu and explore links are part of what axe checks
                        self.assertEqual(1, self.page.locator('nav.page-sections').count(), route)
                        self.assertEqual(1, self.page.locator('p.explore').count(), route)
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)
                    if self.page_audits:
                        self.page_audits.record(token)

    def test_large_site_menus_fill_from_the_data_and_pass_axe(self):
        large = self.base.replace('/nested/', '/large/')
        for page, menus in (('compare.html', ('[data-compare-a]', '[data-compare-b]')),
                            ('connections.html', ('[data-connection-a]', '[data-connection-b]')), ('tree.html', ('#tree-root',))):
            self.page.goto(large + page, wait_until='networkidle')
            for menu in menus:
                self.assertEqual(self.large_people + 1, self.page.locator(f'{menu} option').count(), page)
        # The full menus stay in the form, out of sight behind the type-to-find boxes; setting one still draws.
        self.page.goto(large + 'compare.html')
        self.assertEqual(0, self.page.locator('details.picker-menu').count())
        self.page.locator('[data-compare-a]').select_option('p0001', force=True)
        self.page.locator('[data-compare-b]').select_option('p0002', force=True)
        self.assertIn('Person 0002 Fable', self.page.locator('#compare-result').inner_text())
        self.page.goto(large + 'connections.html')
        self.page.locator('[data-connection-a]').select_option('p0001', force=True)
        self.page.locator('[data-connection-b]').select_option('p0003', force=True)
        self.assertIn('Person 0003 Fable', self.page.locator('#connection-result').inner_text())
        if os.environ.get('GENEALOGY_AXE_PATH'):
            axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
            for route in ('tree.html', 'compare.html', 'research.html', 'sitemap.html', 'findings.html', 'findings/page-1.html',
                          'catalogue.html', 'catalogue/page-2.html', 'timeline.html', 'timeline/1700s.html', 'places.html', 'places/fableland.html',
                          'sources.html', 'sources/page-2.html', 'sources/type-register.html', 'studies.html', 'studies/page-2.html'):
                with self.subTest(route=route):
                    self.page.goto(large + route, wait_until='networkidle')
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)
        self.assertEqual([], self.errors)

    def test_home_catalogue_shortcuts_restore_shared_filters(self):
        page = self.page
        page.goto(self.base + '?original=1#catalogue-results')
        page.locator('.pagination').wait_for()
        self.assertEqual('catalogue.html', urlsplit(page.url).path.split('/')[-1])
        self.assertEqual('catalogue-results', urlsplit(page.url).fragment)
        self.assertEqual({'evidence': ['original']}, parse_qs(urlsplit(page.url).query))
        self.assertEqual(7, page.locator('tr[data-person-id]:visible').count())
        page.goto(self.base + 'index.html?missingFather=1&first=Ada')
        page.locator('.pagination').wait_for()
        self.assertEqual({'missing_father': ['1'], 'first': ['Ada']}, parse_qs(urlsplit(page.url).query))
        page.goto(self.base + 'index.html?from=elsewhere#%zz')
        self.assertTrue(page.locator('.home-hero').is_visible())
        self.assertEqual([], self.errors)

    def test_catalogue_saved_page_distance_and_removable_filters(self):
        page = self.page
        page.goto(self.base + 'catalogue.html?perPage=25&page=2&sort=birth:asc')
        self.assertEqual(18, page.locator('tr[data-person-id]:visible').count())
        self.assertIn('page=2', page.url)
        page.get_by_label('People per page').select_option('100')
        self.assertEqual(43, page.locator('tr[data-person-id]:visible').count())
        self.assertNotIn('page=2', page.url)
        self.filter(page.get_by_label('Match location')).select_option('5')
        self.assertEqual(0, page.locator('tr[data-person-id]:visible').count())
        page.get_by_role('combobox', name='Location', exact=True).fill('Reedhaven')
        self.assertGreaterEqual(page.locator('tr[data-person-id]:visible').count(), 14)
        page.get_by_role('button', name='Done', exact=True).click()
        page.locator('.catalogue-chip-remove').first.click()
        self.assertEqual(1, page.locator('.catalogue-chip-remove').count())
        page.locator('.catalogue-chip-remove').click()
        self.assertEqual(43, page.locator('tr[data-person-id]:visible').count())

    def test_inline_queue_loads_on_request_and_preserves_the_people_search(self):
        page = self.page
        page.goto(self.base + 'catalogue.html?first=Ada')
        self.assertFalse(page.evaluate('Boolean(window.GENEALOGY_DIRECTORY)'))
        count = page.locator('.result-count').inner_text()
        page.locator('[data-catalogue-queue] summary').click()
        query = page.locator('#rq-q')
        query.fill('zz-unmatched-queue')
        self.assertEqual(count, page.locator('.result-count').inner_text())
        self.assertIn('first=Ada', page.url)
        self.assertIn('rq-q=zz-unmatched-queue', page.url)
        page.reload()
        self.assertEqual('zz-unmatched-queue', query.input_value())
        page.locator('[data-catalogue-queue] button[type=reset]').click()
        self.assertNotIn('rq-q=', page.url)
        self.assertIn('first=Ada', page.url)
        self.assertGreater(page.locator('[data-catalogue-queue] .review-editor').count(), 0)

    def test_queue_and_profile_audit_filter_history_without_staging_it(self):
        page = self.page
        for route in ('queue', 'profile-matches'):
            with self.subTest(route=route):
                page.goto(self.base + route + '.html?closure=closed&kind=Research+question')
                self.assertEqual('Closed decisions', page.locator('select[name=closure]').input_value())
                self.assertEqual('Question', page.locator('select[name=kind]').input_value())
                self.assertEqual(['Person or study', 'Status', 'Work type', 'Profile match', 'Assessment and evidence'],
                                 page.locator('.queue-table thead th').all_inner_texts())
                self.assertIn('Was the harbour reference resolved?', page.locator('.queue-table').inner_text())
                assessment = page.locator('.queue-table .identity-assessment').first
                assessment.locator('summary').click()
                self.assertTrue(assessment.locator('a').first.is_visible())
                self.assertEqual(0, page.locator('.review-editor').count())
                page.locator('select[name=closure]').select_option('Open actions')
                page.reload()
                self.assertNotIn('Was the harbour reference resolved?', page.locator('.queue-table').inner_text())
                self.assertGreater(page.locator('.queue-table tbody tr').count(), 0)
                if route == 'queue':
                    self.assertGreater(page.locator('.review-editor').count(), 0)
                else:
                    self.assertEqual(0, page.locator('.review-editor').count())

    def test_catalogue_one_tree_restores_filters_and_exports_expanded_matches(self):
        page = self.page
        page.goto(self.base + 'catalogue.html?groupTree=1&first=Elara&treeAncestors=1')
        tree = page.locator('.catalogue-one-tree')
        self.assertTrue(tree.is_visible())
        self.assertEqual(2, tree.locator('[data-tree-person]').count())
        self.assertIn('Elara Cairn', tree.locator('[data-tree-person="person:05"]').inner_text())
        tree.get_by_role('button', name='Collapse descendants of Ada Alder').click()
        self.assertIn('treeCollapsed=', page.url)
        page.reload()
        self.assertEqual(1, tree.locator('[data-tree-person]').count())
        tree.get_by_role('button', name='Expand descendants of Ada Alder').click()
        with page.expect_download() as saved:
            tree.get_by_role('button', name='GEDCOM').click()
        text = saved.value.path().read_text()
        self.assertIn('Ada Alder', text)
        self.assertIn('Elara Cairn', text)
        self.assertNotIn('Bram Alder', text)
        self.assertEqual(2, text.count(' INDI'))
        group = page.get_by_role('combobox', name='Group by', exact=True)
        self.assertEqual('tree', group.input_value())
        group.select_option('none')
        self.assertTrue(tree.is_hidden())
        self.assertNotIn('treeAncestors', page.url)
        self.assertIn('first=Elara', page.url)

    def test_numbered_person_index_restores_page_and_filters_and_works_without_scripts(self):
        base = self.base.replace('/nested/', '/large/')
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 850})
        page.goto(base + 'person-index.html')
        navigation = page.get_by_role('navigation', name='Browse pages')
        second = navigation.get_by_role('link', name='2', exact=True)
        self.assertEqual(100, page.locator('.browse-list > li').count())
        second.click()
        self.assertIn('page=2', page.url)
        page.reload()
        self.assertEqual('2', navigation.locator('[aria-current]').inner_text())
        self.assertIn('Person 0100 Fable', page.locator('.browse-list > li').first.inner_text())
        page.locator('.browse-options summary').click()
        page.locator('.browse-options input[type=search]').fill('Person 0005')
        self.assertTrue(navigation.is_hidden())
        self.assertNotIn('page=2', page.url)
        page.reload()
        self.assertTrue(page.locator('.browse-options').evaluate('d=>d.open'))
        self.assertEqual(1, page.locator('.browse-list > li').count())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        # The directly linked document must also have a complete static list
        # and a way back to the first page.
        self.context.close()
        self.context = self.browser.new_context(java_script_enabled=False)
        self.page = self.context.new_page()
        self.page.goto(base + 'person-index.html')
        self.page.locator('.browse-pages').get_by_role('link', name='2', exact=True).click()
        self.page.wait_for_url('**/browse/person-index-2.html')
        self.assertIn('Person 0100 Fable', self.page.locator('.browse-list > li').first.inner_text())
        self.assertEqual('../person-index.html', self.page.locator('.browse-pages a').first.get_attribute('href'))

    def test_large_site_catalogue_and_timeline_search_everyone_from_the_data(self):
        large = self.base.replace('/nested/', '/large/')
        people = self.large_people
        self.page.goto(large + 'catalogue.html', wait_until='networkidle')
        rows = self.page.locator('[data-person-id]:visible')
        self.assertEqual(50, rows.count())  # 50 a page, as site.py writes the first page
        self.assertIn(f'Browsing all {people:,} people · 1–50 shown', self.page.locator('.result-count').inner_text())
        self.assertFalse(self.page.locator('[data-catalogue-pages]').is_visible())
        self.assertIn(f'Page 1 of {-(-people // 50)}', self.page.locator('.pagination').inner_text())
        # Someone not written into the page is found, shown like the written rows, and linked.
        self.page.get_by_role('searchbox', name='Search people').fill('Person 0399')
        self.assertEqual(2, rows.count())  # the person, and their parent, whose search covers recorded relatives
        row = self.page.locator('[data-person-id="p0399"]')
        # Birth, birth location, and the recorded parent with the link's badge.
        self.assertEqual(['1799', 'Town 0399, Shire 0, Fableland'], row.locator('td').all_inner_texts()[1:3])
        self.assertIn('Person 0199 Fable', row.locator('td').nth(6).inner_text())
        self.assertIn('Unassessed tree link', row.locator('td').nth(6).inner_text())
        row.get_by_role('link', name='Person 0399 Fable').click()
        self.assertEqual('Person 0399 Fable', self.page.locator('h1').inner_text())
        self.page.goto(large + 'catalogue.html?surname=Fable', wait_until='networkidle')
        self.assertIn(f'{people:,} matches of {people:,} people', self.page.locator('.result-count').inner_text())
        self.page.get_by_role('button', name='Birth', exact=True).click()
        self.assertEqual('1700', rows.first.locator('td').nth(1).inner_text())
        # One citation in five is an original record, so a fifth of the people are backed by one.
        self.filter(self.page.get_by_label('Claims', exact=True)).select_option('original')
        self.assertIn(f'{people // 5:,} matches of {people:,} people', self.page.locator('.result-count').inner_text())
        self.assertEqual('1702', rows.first.locator('td').nth(1).inner_text())

        self.page.goto(large + 'timeline.html', wait_until='networkidle')
        self.assertTrue(self.page.locator('.decade-list').first.is_visible())
        self.page.get_by_role('searchbox', name='Search timeline').fill('Person 0399')
        found = self.page.locator('[data-timeline] ul.timeline li')
        self.assertEqual(1, found.count())
        self.assertIn('1799 · birth', found.first.inner_text())
        self.assertFalse(self.page.locator('.decade-list').first.is_visible())
        self.page.get_by_role('searchbox', name='Search timeline').fill('')
        self.page.get_by_label('Event type').select_option('residence')
        self.assertEqual(people // 40, found.count())
        self.page.get_by_label('Event type').select_option('birth')
        self.assertEqual(100, found.count())
        self.assertIn(f'The first 100 of {people:,} matching events', self.page.locator('[data-timeline]').evaluate('n => n.previousElementSibling.textContent'))
        found.first.get_by_role('link').click()
        self.assertTrue(self.page.locator('h1').inner_text().startswith('Person '))

        self.page.goto(large + 'places.html', wait_until='networkidle')
        self.assertEqual(people // 2, self.page.locator('#map-output .map-point').count())
        self.page.goto(large + 'sources.html', wait_until='networkidle')
        self.assertIn(f'{people + 1:,} sources, {SOURCES_PER_PAGE} on this page', self.page.locator('.result-count').inner_text())
        self.page.get_by_role('searchbox', name='Search sources').fill('volume 0390')
        self.assertFalse(self.page.locator('[data-sources]').is_visible())
        self.assertFalse(self.page.locator('[data-source-pages]').is_visible())
        result = self.page.get_by_role('link', name='Invented register volume 0390')
        self.assertEqual(1, result.count())
        result.click()
        self.assertTrue(self.page.locator(':target').inner_text().startswith('Invented register volume 0390'))

        # Studies: the newest are written out; the search covers every study, including linked people's names.
        self.page.goto(large + 'studies.html', wait_until='networkidle')
        self.assertIn(f'{people:,} studies, the 100 most recently updated on this page', self.page.locator('.result-count').inner_text())
        self.assertEqual('status', self.page.locator('.result-count').get_attribute('role'))
        self.assertEqual(100, self.page.locator('[data-study-id]:visible').count())
        self.page.get_by_role('searchbox', name='Search studies').fill('0390 Fable')  # "Fable" is only in the linked person's name
        self.assertFalse(self.page.locator('[data-studies]').is_visible())
        self.assertFalse(self.page.locator('[data-study-pages]').is_visible())
        self.assertIn(f'1 of {people:,} studies shown', self.page.locator('.result-count').inner_text())
        result = self.page.get_by_role('link', name='Study of person 0390')
        self.assertEqual(1, result.count())
        self.assertIn('Updated 2025-07-27', result.locator('..').inner_text())
        result.click()
        self.assertEqual('Study of person 0390', self.page.locator('h1').inner_text())
        self.page.go_back(wait_until='networkidle')
        self.page.get_by_role('searchbox', name='Search studies').fill('weaver')
        self.assertIn(f'The first 100 of {people:,} matching studies', self.page.locator('.result-count').inner_text())
        self.page.get_by_role('searchbox', name='Search studies').fill('')
        self.assertTrue(self.page.locator('[data-study-pages]').is_visible())
        self.page.goto(large + 'studies/page-2.html', wait_until='networkidle')
        # A plain page: no study search of its own, only the sidebar's site search.
        self.assertEqual(['Search the site'], [box.get_attribute('aria-label') or box.evaluate('i => i.labels[0].textContent') for box in self.page.get_by_role('searchbox').all()])
        self.page.get_by_role('link', name='Study of person 0150').click()
        self.assertEqual('Study of person 0150', self.page.locator('h1').inner_text())
        self.page.goto(large + 'timeline/1700s.html', wait_until='networkidle')
        self.assertIn('Timeline: 1700s', self.page.locator('h1').inner_text())
        self.assertEqual([], self.errors)

    def test_search_pagination_tree_compare_and_connections(self):
        self.page.goto(self.base + 'catalogue.html')
        self.assertEqual(43, self.page.locator('[data-person-id]:visible').count())  # 43 people, 50 a page
        self.assertIn('Page 1 of 1', self.page.locator('.pagination').inner_text())
        self.assertTrue(self.page.get_by_role('button', name='Next').is_disabled())
        self.page.get_by_role('searchbox', name='Search people').fill('Ada Alder')
        self.assertGreater(self.page.locator('[data-person-id]:visible').count(), 0)
        self.assertLess(self.page.locator('[data-person-id]:visible').count(), 42)
        self.page.get_by_role('searchbox', name='Search people').fill('no-such-synthetic-name')
        self.assertEqual(0, self.page.locator('[data-person-id]:visible').count())
        # Eight people have supported parent claims; the seven resting on the register's original entry are
        # "backed by an original record", and the one resting on the letters is not.
        self.page.get_by_role('searchbox', name='Search people').fill('')
        self.filter(self.page.get_by_label('Claims', exact=True)).select_option('supported')
        self.assertIn('8 matches of 43 people', self.page.locator('.result-count').inner_text())
        self.page.get_by_label('Claims', exact=True).select_option('original')
        self.assertIn('7 matches of 43 people', self.page.locator('.result-count').inner_text())
        self.assertEqual(0, self.page.locator('[data-person-id="person:10"]:visible').count())
        self.assertEqual(1, self.page.locator('[data-person-id="person:05"]:visible').count())
        self.page.get_by_label('Claims', exact=True).select_option('')
        self.page.goto(self.base + 'tree.html')
        # The atlas is the first view and opens by default; the whole tree is one press away.
        self.assertTrue(self.page.locator('[data-atlas-canvas]').is_visible())
        self.assertEqual('true', self.page.locator('[data-tree-view="atlas"]').get_attribute('aria-pressed'))
        self.page.locator('[data-tree-view="whole"]').click()
        self.assertTrue(self.page.locator('[data-whole-tree]').is_visible())
        self.page.locator('[data-tree-view="family"]').click()
        self.assertGreater(self.page.locator('#tree-output svg').count(), 0)
        self.page.locator('[data-tree-view="branches"]').click()
        self.assertGreater(self.page.locator('#tree-output a').count(), 0)
        self.page.goto(self.base + 'compare.html')
        self.page.locator('[data-compare-a]').select_option('person:01', force=True)
        self.page.locator('[data-compare-b]').select_option('person:02', force=True)
        self.assertIn('Ada Alder', self.page.locator('#compare-result').inner_text())
        self.assertIn('Bram Alder', self.page.locator('#compare-result').inner_text())
        self.page.goto(self.base + 'connections.html')
        self.page.locator('[data-connection-a]').select_option('person:01', force=True)
        self.page.locator('[data-connection-b]').select_option('person:02', force=True)
        self.assertIn('Ada Alder', self.page.locator('#connection-result').inner_text())
        self.assertIn('Bram Alder', self.page.locator('#connection-result').inner_text())

    def test_biography_organises_linked_records_and_returns_to_the_right_person(self):
        dossier = next(p for p in (self.root / 'nested' / 'people').glob('*.html') if 'data-person-id="person:05"' in p.read_text())
        page = self.page
        page.goto(self.base + 'people/' + dossier.name + '#timeline')
        self.assertTrue(page.locator('#timeline #events').is_visible())
        self.assertTrue(page.locator('#family #family-heading').is_visible())
        self.assertIn('Elara Cairn', page.locator('#overview h2').first.inner_text())
        self.assertTrue(page.locator('#timeline details').first.evaluate("el => el.open"))
        archive = page.locator('details#archive-tools')
        self.assertFalse(archive.evaluate("el => el.open"))
        archive.locator(':scope > summary').click()
        self.assertTrue(page.get_by_role('button', name='Copy listed citations').is_visible())
        page.locator('#sources .profile-records a').first.click()
        self.assertIn('/references/r-', page.url)
        page.get_by_role('link', name='Back to biography').click()
        self.assertIn(dossier.name, page.url)
        self.assertEqual('Elara Cairn', page.locator('main h1').inner_text())

    def test_dossier_selection_filters_every_destination_by_id_and_first_degree_family(self):
        page = self.page
        dossier = next(p for p in (self.root / 'nested' / 'people').glob('p-*.html') if 'data-person-id="person:05"' in p.read_text())
        page.goto(self.base + 'people/' + dossier.name)
        scope = page.get_by_role('combobox', name='People to include')
        scope.select_option('family')
        bar = page.locator('.selected-person')
        for label, selector, one, family in (
            ('Life events', '[data-directory] > .reader-count', 8, 42),
            ('Timeline', '#timeline-filter-status', 3, 21),
            ('Map', '[data-geography] .reader-count', 3, 21),
            ('Advanced map', '[data-geography] .reader-count', 3, 21),
            ('Records', '[data-records] tbody tr', 1, 2),
        ):
            bar.get_by_role('link', name=label, exact=True).click()
            self.assertIn('person=person%3A05', page.url)
            self.assertEqual('family', scope.input_value())
            self.assertIn('Elara Cairn', bar.inner_text())
            rows = page.locator(selector)
            rows.first.wait_for()

            def count():
                return rows.count() if label == 'Records' else int(rows.first.inner_text().split()[0])

            self.assertEqual(family, count(), label)
            scope.select_option('')
            self.assertNotIn('scope=family', page.url)
            self.assertEqual(one, count(), label)
            scope.select_option('family')
        bar.get_by_role('link', name='Show everyone').click()
        self.assertNotIn('person=', page.url)
        self.assertEqual(0, bar.count())
        self.assertGreater(page.locator('[data-records] tbody tr').count(), 2)

    def test_member_search_refines_the_family_map_and_restores_a_bookmarked_page(self):
        page = self.page
        family = next(p for p in (self.root / 'nested' / 'branches').glob('g-*.html') if 'around Ada Alder' in p.read_text())
        page.goto(self.base + 'branches/' + family.name)
        directory = page.locator('[data-family-directory]')
        self.assertEqual(12, directory.locator('.family-results li').count())
        directory.get_by_role('button', name='Next →').click()
        self.assertIn('memberPage=2', page.url)
        page.reload(wait_until='networkidle')
        self.assertIn("Page 2 of 2", directory.locator('nav').inner_text())
        search = directory.get_by_role('searchbox', name='Search this family')
        search.fill('person:01')
        self.assertNotIn('memberPage=', page.url)
        self.assertEqual(1, directory.locator('.family-results li').count())
        self.assertEqual('Ada Alder', directory.locator('.family-results a').first.inner_text())
        page.locator('.family-context #map-output svg').wait_for()
        search.fill('No match in this fictional family')
        self.assertTrue(page.locator('.family-context #map-output').is_hidden())
        directory.get_by_role('button', name='Clear search').click()
        self.assertEqual(12, directory.locator('.family-results li').count())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_group_links_follow_family_events_and_keep_place_maps_local(self):
        page = self.page
        family = next(p for p in (self.root / 'nested' / 'branches').glob('g-*.html') if 'around Ada Alder' in p.read_text())
        bar = page.locator('.selected-person')
        page.goto(self.base + 'branches/' + family.name)
        self.assertIn('selected family', bar.locator('.selection-help').inner_text())
        bar.get_by_role('link', name='Life events').click()
        self.assertIn('78 of', page.locator('[data-directory] > .reader-count').inner_text())
        self.assertTrue(page.locator('[data-directory] .browse-options').evaluate('el=>el.open'))
        page.locator('[data-directory] input[name=from]').fill('1800')
        self.assertIn('from=1800', bar.get_by_role('link', name='Records').get_attribute('href'))
        self.assertIn('From 1800', bar.locator('.selection-filters').inner_text())
        bar.get_by_role('link', name='Overview').click()
        self.assertIn(family.name, page.url)
        place = next(p for p in (self.root / 'nested' / 'places').glob('pl-*.html') if 'Lanternford' in p.read_text().split('</title>')[0])
        page.goto(self.base + 'places/' + place.name)
        bar.get_by_role('link', name='Map', exact=True).click()
        summary = page.locator('[data-geography] .reader-count').first
        self.assertIn('· 1 mapped place ·', summary.inner_text())
        bar.get_by_role('link', name='Show everyone').click()
        self.assertNotIn('placeGroup=', page.url)
        self.assertNotIn('· 1 mapped place ·', summary.inner_text())

    def test_line_placements_follow_selection_without_assigning_relatives_to_the_branch(self):
        page = self.page
        page.goto(self.base + 'events.html?person=person%3A05')
        bar = page.locator('.selected-person')
        bar.get_by_role('link', name='DNA connections').click()
        status = page.locator('[data-line-explorer] .reader-count')
        bar.get_by_role('combobox').wait_for()
        self.assertIn('No direct placement', status.inner_text())
        bar.get_by_role('combobox').select_option('family')
        self.assertIn('1 of 2', status.inner_text())
        self.assertIn('Ada Alder', page.locator('.public-lines').inner_text())
        self.assertNotIn('Elara Cairn', page.locator('.public-lines').inner_text())
        bar.get_by_role('link', name='Show everyone').click()
        self.assertIn('2 of 2', status.inner_text())

    def test_early_periods_keep_boundary_years_and_shared_occurrences(self):
        from test_reader import chronology_case
        sample = chronology_case()
        for year in (1449, 1450, 1600, 1601, 1650, 1651):
            people = [f"witness-{year}"]
            if year == 1650:
                people.append("other-witness")
            for pid in people:
                sample.add(Person(pid, names=[Name("Witness " + pid)], event_ids=[str(year)],
                                  living=LivingStatus.DECEASED, sensitivity=AccessLevel.PUBLIC))
            sample.add(Event(str(year), "residence", date=str(year), participant_ids=people))
        build_site(sample, ProjectConfig(), self.root / "early", directory_urls=True)
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        base = urljoin(self.base, "../early/early-records/")
        page.goto(base + "?era=all")
        summary = page.locator("[data-directory] > .reader-count")
        self.assertIn("5 of 8 entries", summary.inner_text())
        era = page.locator("select[name=era]")
        self.assertEqual("all", era.input_value())
        for key, total in (("0-1449", 1), ("1450-1600", 2), ("1601-1650", 2)):
            era.select_option(key)
            self.assertIn(f"{total} of 8 entries", summary.inner_text())
        page.reload()
        self.assertEqual("1601-1650", era.input_value())
        # A shared entry links both witnesses without selecting a head of the family.
        links = page.get_by_role("link", name="Locate in the atlas")
        self.assertEqual(1, links.count())
        self.assertIn("person=witness-1601", links.get_attribute("href"))
        page.locator("input[name=from]").fill("1650")
        self.assertEqual("1650", page.locator("input[name=to]").input_value())
        self.assertIn("1 of 8 entries", summary.inner_text())
        self.assertEqual(0, links.count())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.goto(base + "?era=1651-1800&to=1790")
        self.assertIn("1 of 8 entries", summary.inner_text())

    def test_chronology_links_select_the_right_reading_and_keep_extra_filters(self):
        from test_reader import chronology_case
        build_site(chronology_case(), ProjectConfig(), self.root / "chronology", directory_urls=True)
        page = self.page
        base = urljoin(self.base, "../chronology/")
        page.set_viewport_size({"width": 390, "height": 844})
        for mode, tag, total in [
            ("life", "Life events", 1), ("mention", "Record mentions", 1), ("family", "Family evidence", 1),
            ("unresolved", "Dates needing review", 1), ("research", "Later research & DNA", 2),
        ]:
            page.goto(base + "events.html?person=ada&mode=" + mode)
            self.assertEqual(tag, page.locator("select[name=mode]").input_value())
            self.assertEqual(total, page.locator(".dated-entry").count())
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.get_by_text("More filters and export").click()
        page.locator("input[name=from]").fill("2023")
        page.reload()
        self.assertTrue(page.locator("input[name=from]").is_visible())
        self.assertEqual(1, page.locator(".dated-entry").count())
        self.assertIn("A later assessment", page.locator(".dated-entry").inner_text())
        page.goto(base + "references.html")
        options = page.locator(".browse-options")
        self.assertFalse(options.evaluate("el => el.open"))
        options.locator("summary").click()
        options.locator("input[name=q]").fill("parish")
        page.reload()
        self.assertTrue(options.locator("input[name=q]").is_visible())
        self.assertEqual(1, page.locator(".dated-entry").count())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_record_preview_keeps_focus_while_reading_assessments_and_relatives(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 810})
        page.goto(self.base + 'events.html?mode=Record+mentions')
        original = page.url
        source = page.locator('button[data-preview=record][aria-label*="Lanternford Parish"]').first
        source.click()
        preview = page.locator('dialog.research-preview')
        preview.get_by_role('heading', name='Evidence assessments').wait_for()
        self.assertLessEqual(preview.evaluate('el => el.scrollWidth'), 390)
        preview.locator('button[data-preview=person][aria-label*="Ada Alder"]').click()
        preview.get_by_role('link', name='Elara Cairn').wait_for()
        preview.locator('button[data-preview=person][aria-label*="Elara Cairn"]').click()
        preview.get_by_role('heading', name='Elara Cairn').wait_for()
        preview.get_by_role('button', name='← Back').click()
        preview.get_by_role('heading', name='Ada Alder').wait_for()
        page.keyboard.press('Escape')
        preview.wait_for(state='hidden')
        self.assertEqual(original, page.url)
        # Native dialog.close dispatches the close event on a later task.
        source.and_(page.locator(':focus')).wait_for(state='attached', timeout=2000)
        self.assertTrue(source.evaluate('el => document.activeElement === el'))
        page.locator('select[name=mode]').select_option('Life events')
        page.locator('button[data-preview=evidence]').first.click()
        preview.get_by_role('link', name='Read in context →').wait_for()
        preview.get_by_role('button', name='Close preview').click()
        self.assertFalse(preview.is_visible())

    def test_dossier_menu_and_explore_links_prefill_the_tools(self):
        dossier = next(p for p in (self.root / 'nested' / 'people').glob('*.html') if 'data-person-id="person:01"' in p.read_text())
        self.page.goto(self.base + 'people/' + dossier.name)
        self.page.locator('p.explore').get_by_role('link', name='Find a connection').click()
        self.page.wait_for_url('**/connections.html?a=person%3A01')
        self.assertEqual('person:01', self.page.locator('[data-connection-a]').input_value())
        self.assertTrue(self.page.get_by_role('combobox', name='Find the second person').evaluate('e => e === document.activeElement'))  # the empty box is next
        self.page.locator('[data-connection-b]').select_option('person:02', force=True)
        self.assertIn('Bram Alder', self.page.locator('#connection-result').inner_text())
        # Both people in the address: the result renders without a choice.
        self.page.goto(self.base + 'connections.html?a=person%3A01&b=person%3A02')
        self.assertTrue(self.page.locator('#connection-result .connection-path').is_visible())
        self.assertIn('Ada Alder', self.page.locator('#connection-result').inner_text())
        self.assertIn('Bram Alder', self.page.locator('#connection-result').inner_text())
        self.page.goto(self.base + 'compare.html?a=person%3A01&b=person%3A02')
        self.assertEqual(2, self.page.locator('#compare-result .comparison .card').count())
        self.assertIn('Bram Alder', self.page.locator('#compare-result').inner_text())
        # An id that is not a public person is ignored; the menu it named is the one left to choose.
        self.page.goto(self.base + 'compare.html?a=no-such-person&b=person%3A02')
        self.assertEqual('', self.page.locator('[data-compare-a]').input_value())
        self.assertTrue(self.page.get_by_role('combobox', name='Find the first person').evaluate('e => e === document.activeElement'))
        self.assertEqual(0, self.page.locator('#compare-result .comparison').count())
        # A large site fills its menus from the data before preselecting.
        large = self.base.replace('/nested/', '/large/')
        self.page.goto(large + 'compare.html?a=p0001&b=p0002', wait_until='networkidle')
        self.assertIn('Person 0002 Fable', self.page.locator('#compare-result').inner_text())
        self.page.goto(large + 'connections.html?a=p0001&b=p0003', wait_until='networkidle')
        self.assertIn('Person 0003 Fable', self.page.locator('#connection-result').inner_text())
        self.page.goto(self.base + 'people/' + dossier.name)
        self.page.locator('p.explore').get_by_role('link', name='Family tree').click()
        # The link opens the reading room (Branch cards) on the person.
        self.page.locator('#tree-output [data-reading-room]').wait_for()
        self.assertEqual('true', self.page.locator('[data-tree-view="branches"]').get_attribute('aria-pressed'))
        self.assertEqual('person:01', self.page.locator('#tree-root').input_value())
        # Wide screens keep the numbered menu in view as a column beside the sections; a jump
        # leaves its heading clear of it. Narrow screens leave it in the flow, above the sections.
        for width, position in ((1600, 'sticky'), (1280, 'sticky'), (390, 'static')):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.page.goto(self.base + 'people/' + dossier.name)
            nav = self.page.locator('nav.page-sections')
            self.assertEqual(position, nav.evaluate('n => getComputedStyle(n).position'))
            nav.get_by_role('link', name='Events').click()
            self.page.wait_for_function("location.hash === '#events'")
            heading, menu = self.page.locator('#events').bounding_box(), nav.bounding_box()
            if position == 'sticky':
                self.assertLess(abs(menu['y']), 1)  # held at the top of the window
                self.assertGreaterEqual(heading['x'], menu['x'] + menu['width'] - 1)  # beside the menu, never under it
                self.assertGreaterEqual(heading['y'], self.page.locator('.site-header').bounding_box()['height'] - 1)
                self.assertLess(heading['y'], 100)  # the jump lands at the top of the window
                # Numbered 01, 02 … by a counter outside each link, so the link's name stays the section's.
                self.assertEqual('counter(toc, decimal-leading-zero)', nav.locator('ol > li').first.evaluate("li => getComputedStyle(li, '::before').content"))
            else:
                self.assertGreaterEqual(heading['y'], -1)
                self.assertGreaterEqual(heading['y'], menu['y'] + menu['height'] - 1)  # the menu stays above the sections
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
            if os.environ.get('GENEALOGY_AXE_PATH'):
                self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations, width)

    def test_surname_variants_group_the_filter_and_fold_the_search(self):
        visible = self.page.locator('[data-person-id]:visible')
        self.page.goto(self.base + 'branches.html')
        row = self.page.locator('tr[data-surname="Hale"]')
        self.assertIn('Recorded as Hale (4), Hayle (1)', row.inner_text())
        self.assertEqual(0, self.page.locator('tr[data-surname="Hayle"]').count())
        row.locator('a[href="catalogue.html?surname=Hale"]').click()
        self.page.locator('.pagination').wait_for()
        surname = self.surname_filter()
        self.assertEqual('Surname: Hale (5, incl. Hayle) Remove', surname.text_content())
        self.assertEqual(5, visible.count())
        iona = self.page.locator('[data-person-id="person:43"]')
        self.assertTrue(iona.is_visible())
        self.assertTrue(iona.locator('td').first.inner_text().startswith('Iona Hayle'))  # shown as recorded, grouped as Hale
        self.assertEqual('Hale', iona.get_attribute('data-surname'))
        surname.get_by_role('button', name='Remove the surname filter').click()
        self.assertEqual(43, visible.count())
        # The Name menu's Last name box folds the listed spellings too.
        self.page.get_by_label('Last name', exact=True).fill('hayle')
        self.assertEqual(5, visible.count())
        self.page.get_by_label('Last name', exact=True).fill('')
        for query in ('Iona Hale', 'Iona Hail', 'iona hayle'):  # any listed spelling finds her
            self.page.get_by_role('searchbox', name='Search people').fill(query)
            self.assertTrue(iona.is_visible(), query)
        self.page.goto(self.base + 'catalogue.html?surname=Hayle')
        self.page.locator('.pagination').wait_for()
        self.assertEqual('Surname: Hale (5, incl. Hayle) Remove', self.surname_filter().text_content())
        self.assertEqual(5, visible.count())

        large = self.base.replace('/nested/', '/large-variants/')
        everyone = self.large_people + 1
        self.page.goto(large + 'catalogue.html?surname=Fabel', wait_until='networkidle')
        self.assertEqual(f'Surname: Fable ({everyone}, incl. Fabel) Remove', self.surname_filter().text_content())
        self.assertIn(f'{everyone:,} matches of {everyone:,} people', self.page.locator('.result-count').inner_text())
        self.page.get_by_role('searchbox', name='Search people').fill('Odo Fable')
        self.assertEqual(1, visible.count())
        odo = self.page.locator('[data-person-id="p9999"]')
        self.assertTrue(odo.locator('td').first.inner_text().startswith('Odo Fabel'))  # shown as recorded, grouped as Fable
        self.assertEqual('Fable', odo.get_attribute('data-surname'))

    def test_family_view_draws_recorded_siblings(self):
        from test_siblings import sibling_case
        build_site(sibling_case(), ProjectConfig(name='Fictional siblings'), self.root / 'siblings')
        self.page.goto(urljoin(self.base, '../siblings/tree.html?person=p0001'))
        self.page.locator('#tree-output svg').wait_for()
        # Bram, Iris, Pip and Lark; the disproved link to Nell is not drawn.
        self.assertEqual(4, self.page.locator('#tree-output path.tree-edge.sibling').count())
        self.assertEqual(1, self.page.locator('.tree-node[aria-label="Focus on Bram Fable"]').count())
        self.assertEqual(0, self.page.locator('.tree-node[aria-label="Focus on Nell Fable"]').count())

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_assessment_changes_pass_axe(self):
        from test_finding_changes import case as changes_case, config as changes_config, history
        (self.root / 'changes-project').mkdir(exist_ok=True)
        build_site(changes_case(history()), changes_config(self.root / 'changes-project'), self.root / 'changes')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        dossier = next(p for p in (self.root / 'changes' / 'people').glob('*.html') if 'data-person-id="ada"' in p.read_text())
        for route in (f'people/{dossier.name}', 'findings.html', 'research.html'):
            with self.subTest(route=route):
                self.page.goto(urljoin(self.base, f'../changes/{route}'), wait_until='networkidle')
                self.assertGreater(self.page.locator('.assessment-change, .badge.change').count(), 0)
                self.page.add_script_tag(content=axe)
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_link_reasons_rejected_links_and_opening_pass_axe(self):
        from test_family_reasons import GRADES, family_case
        build_site(family_case(), ProjectConfig(name='Fictional reasons', grades=GRADES), self.root / 'reasons')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        dossier = next(p for p in (self.root / 'reasons' / 'people').glob('*.html') if 'data-person-id="ada"' in p.read_text())
        for width in (1440, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(urljoin(self.base, f'../reasons/people/{dossier.name}'), wait_until='networkidle')
                for selector in ('.lead.intro', '.latest-finding', '.link-reason', '.link-records', '.rejected-links'):
                    self.assertTrue(self.page.locator(selector).first.is_visible(), selector)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                self.page.add_script_tag(content=axe)
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations)

    def test_moved_person_page_sends_the_reader_on_and_passes_axe(self):
        from test_former_ids import case as merges_case, config as merges_config, page as person_page
        build_site(merges_case(), merges_config(), self.root / 'merges')
        stub_url = urljoin(self.base, f'../merges/{person_page("p0009")}')
        self.page.goto(stub_url)
        self.page.wait_for_url(urljoin(self.base, f'../merges/{person_page("p0001")}'))
        self.assertEqual('Ada Fable', self.page.locator('h1').inner_text())
        if os.environ.get('GENEALOGY_AXE_PATH'):
            # The stub itself, held still: served without its refresh so axe can read it.
            html = (self.root / 'merges' / person_page('p0009')).read_text(encoding='utf-8')
            still = html.replace(html[html.index('<meta http-equiv="refresh"'):].split('>', 1)[0] + '>', '')
            self.page.route(stub_url, lambda route: route.fulfill(body=still, content_type='text/html'))
            try:
                self.page.goto(stub_url, wait_until='networkidle')
                self.assertEqual("This person's page has moved", self.page.locator('h1').inner_text())
                self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations)
            finally:
                self.page.unroute(stub_url)

    def test_map_controls_and_source_timeline_filters(self):
        self.page.goto(self.base + 'places.html')
        svg = self.page.locator('#map-output svg')
        # The map opens framed on its places; World shows the whole map and Fit places frames them again.
        framed = svg.get_attribute('viewBox')
        self.assertNotEqual('0 0 900 470', framed)
        self.page.locator('[data-map-world]').click()
        self.assertEqual('0 0 900 470', svg.get_attribute('viewBox'))
        self.page.locator('[data-map-fit]').click()
        self.assertEqual(framed, svg.get_attribute('viewBox'))
        self.page.goto(self.base + 'timeline.html')
        self.page.get_by_role('searchbox', name='Search timeline').fill('no-such-synthetic-event')
        self.assertEqual(0, self.page.locator('[data-event-id]:visible').count())
        self.page.get_by_role('searchbox', name='Search timeline').fill('')
        self.page.get_by_role('combobox', name='Event type').select_option('death')
        self.assertEqual(42, self.page.locator('[data-event-id]:visible').count())
        self.page.goto(self.base + 'sources.html')
        self.page.get_by_role('searchbox', name='Search sources').fill('no-such-synthetic-source')
        self.assertEqual(0, self.page.locator('[data-source-id]:visible').count())
        self.assertEqual(0, self.page.locator('[data-source-type]:visible').count())
        # A record type's section is shown only while one of its sources matches.
        self.page.get_by_role('searchbox', name='Search sources').fill('Family Letters')
        self.assertEqual(1, self.page.locator('[data-source-id]:visible').count())
        self.assertEqual(['Fictional letter collection'], self.page.locator('[data-source-type]:visible > h2').all_inner_texts())
        self.page.goto(self.base + 'studies.html')
        studies = self.page.locator('[data-study-id]')
        self.assertGreater(studies.count(), 0)
        self.page.get_by_role('searchbox', name='Search studies').fill('no-such-synthetic-study')
        self.assertEqual(0, self.page.locator('[data-study-id]:visible').count())
        self.page.get_by_role('searchbox', name='Search studies').fill('Mara Grove')  # a linked person named only in the data
        self.assertEqual(1, self.page.locator('[data-study-id]:visible').count())
        self.page.get_by_role('searchbox', name='Search studies').fill('')
        self.assertEqual(studies.count(), self.page.locator('[data-study-id]:visible').count())

    def test_upload_gedcom_and_onetree_create_private_local_projects(self):
        for filename in ('family.ged', 'one-tree.json'):
            path = ROOT / 'examples/demo/input' / filename
            self.assertTrue(path.is_file(), path)
            self.page.goto(self.upload.origin)
            self.page.locator('#name').fill('Browser synthetic upload')
            self.page.locator('#file').set_input_files(str(path))
            self.page.locator('#review').check()
            if filename.endswith('.ged'):
                self.page.locator('#sources').check()
            self.page.locator('#submit').click()
            preview = self.page.locator('#result a.preview')
            preview.wait_for(timeout=30000)
            self.assertIn('Imported 42 people', self.page.locator('#result').inner_text())
            preview.click()
            self.assertIn('Browser synthetic upload', self.page.locator('h1').inner_text())
            self.page.locator('.site-sidebar a[data-group="people"]').click()
            self.page.locator('.pagination').wait_for()
            self.assertEqual(42, self.page.locator('[data-person-id]:visible').count())  # 50 a page
            self.assertEqual(42, len(self.page.evaluate('window.GENEALOGY_SITE_DATA')['people']))
            # The full public export sits beside the pages; the browser script carries a subset.
            payload = self.page.request.get(urljoin(self.page.url, 'data/site.json')).json()
            self.assertEqual(42, len(payload['people']))
            self.assertTrue(all(p['sensitivity'] == 'public' for p in payload['people']))
            if filename.endswith('.ged'):
                self.assertGreater(len(payload['sources']), 0)
                self.assertTrue(all(c['status'] == 'asserted' for c in payload['claims']))
            denied = self.page.request.get(self.upload.origin + '/private/previews/')
            self.assertEqual(404, denied.status)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_research_log_passes_axe(self):
        from test_research_log import LOG, log_case
        build_site(log_case(*LOG), ProjectConfig(name='Fictional research log'), self.root / 'research-log')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        dossier = next(p for p in (self.root / 'research-log' / 'people').glob('*.html') if 'data-person-id="ada"' in p.read_text())
        for width in (1440, 390):
            for route in (f'people/{dossier.name}', 'research.html'):
                with self.subTest(width=width, route=route):
                    self.page.set_viewport_size({'width': width, 'height': 900})
                    self.page.goto(urljoin(self.base, f'../research-log/{route}'), wait_until='networkidle')
                    self.assertEqual(3, self.page.locator('.research-log .search-details').count())
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'Set GENEALOGY_AXE_PATH for accessibility checks')
    def test_place_pages_pass_axe(self):
        from test_place_pages import case as places_case, page as place_page
        build_site(places_case(), ProjectConfig(name='Fictional places'), self.root / 'place-pages')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            # A country with only a sub-place, a parish with a marker map and people, a town three levels down.
            for pid in ('fableland', 'parish', 'town'):
                with self.subTest(width=width, place=pid):
                    self.page.goto(urljoin(self.base, f'../place-pages/{place_page(pid)}'), wait_until='networkidle')
                    self.assertEqual(1, self.page.locator('h1').count())
                    if pid == 'parish':
                        self.assertTrue(self.page.locator('.place-locator svg').is_visible())
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'Set GENEALOGY_AXE_PATH for accessibility checks')
    def test_guide_basis_and_examples_line_up_and_pass_axe(self):
        from test_guide_examples import case as guide_case, config as guide_config
        (self.root / 'guide-project').mkdir(exist_ok=True)
        build_site(guide_case(), guide_config(self.root / 'guide-project'), self.root / 'guide')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        for width in (1440, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(urljoin(self.base, '../guide/evidence.html'), wait_until='networkidle')
                meaning = self.page.locator('#confidence-documented + dd').bounding_box()
                for selector in ('.guide-basis', '.guide-example'):
                    extra = self.page.locator(f'#confidence-documented ~ dd{selector}').first
                    self.assertTrue(extra.is_visible(), selector)
                    # Under the meaning, in its column, at both widths.
                    self.assertAlmostEqual(meaning['x'], extra.bounding_box()['x'], delta=1)
                    self.assertGreater(extra.bounding_box()['y'], meaning['y'])
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                self.page.add_script_tag(content=axe)
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations)
        self.page.locator('.guide-example a').first.click()
        self.page.wait_for_url('**/people/*.html#family-heading')
        self.assertEqual('Ada Fable', self.page.locator('h1').inner_text())


    def test_daily_findings_follow_link_thresholds_and_calendar_windows(self):
        from test_progress_page import GRADES, ProjectConfig, build_site, case, finding
        out = self.root / 'daily-log'
        sample = case([
            finding('f1', '2026-10-02', [('bram-ada', None, 'documented')]),
            finding('f2', '2026-10-03', [('cara-ada', 'possible', 'strongly_supported')]),
            finding('f3', '2026-10-20', [('ivo-hal', 'probable', 'disproved')]),
            finding('f4', '2026-10-20'),
            finding('f5', '2026-03'),
        ])
        build_site(sample, ProjectConfig(name="Example", grades=GRADES), out, directory_urls=True)
        page = self.page
        page.goto(urljoin(self.base, '../daily-log/onetree/progress/?days=30'))
        chart = page.locator('#progress-history')
        chart.locator('.daily-columns').wait_for()
        self.assertIn('findings.html?days=30#research-progress', page.url)
        self.assertEqual(30, chart.locator('.daily-columns button').count())
        totals = chart.locator('.daily-key strong')
        self.assertEqual(['1', '1', '0', '1'], totals.all_text_contents())
        last = chart.locator('.daily-columns button').last
        last.press('Enter')
        self.assertEqual(['Conclusion f4.', 'Conclusion f3.'],
                         chart.locator('.daily-findings > li > a').all_text_contents())
        self.assertIn('Probable → Disproved', chart.locator('.daily-change').inner_text())
        last.press('Enter')
        self.assertFalse(chart.locator('.daily-detail a').count())
        page.locator('[name=confidence]').first.select_option('3')
        self.assertEqual(['1', '0', '0', '0'], totals.all_text_contents())
        chart.get_by_role('button', name='14 days').click()
        self.assertIn('Findings 2', chart.locator('.daily-key').inner_text())
        self.assertEqual(14, chart.locator('.daily-columns button').count())
        chart.get_by_role('button', name='All dates').click()
        page.reload()
        self.assertEqual(4, chart.locator('.daily-columns button').count())
        chart.locator('.daily-columns button').first.click()
        self.assertIn('Conclusion f5.', chart.locator('.daily-detail').inner_text())

    def test_daily_change_filters_and_individual_findings_restore_bookmarks(self):
        from test_progress_page import GRADES, assessment_dates_case
        build_site(assessment_dates_case(), ProjectConfig(name="Example", grades=GRADES),
                   self.root / "daily-search", directory_urls=True)
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(urljoin(self.base, "../daily-search/findings.html?through=1850&range=14&changes=levels#progress-history"))
        chart = page.locator("#progress-history")
        kind = chart.locator("#progress-changes")
        self.assertEqual("levels", kind.input_value())
        self.assertEqual(14, chart.locator(".daily-columns button").count())
        totals = chart.locator(".daily-key strong")
        self.assertEqual(["0", "0", "0", "1"], totals.all_text_contents())
        kind.select_option("fathers")
        self.assertEqual(["1", "0", "0", "0"], totals.all_text_contents())
        kind.select_option("all")
        self.assertEqual(["1", "1", "0", "1"], totals.all_text_contents())
        chart.locator('.daily-columns button[title^="2026-09-02"]').click()
        page.reload()
        self.assertIn("day=2026-09-02", page.url)
        self.assertIn("68%) → Strongly supported (83%)", page.locator(".daily-change").inner_text())
        chart.get_by_role("link", name="Search across dates").click()
        rows = page.locator("#findings-rows")
        rows.wait_for()
        self.assertEqual(3, rows.locator("tr").count())
        self.assertNotIn("SECRET", rows.inner_text())
        page.locator("#findings-kind").select_option("first")
        self.assertEqual(1, rows.locator("tr").count())
        page.locator("#findings-all-cohorts").check()
        self.assertEqual(2, rows.locator("tr").count())
        self.assertIn("Date not recorded", rows.inner_text())
        page.locator("#findings-kind").select_option("change")
        page.locator("#findings-search").fill("Cara")
        page.reload()
        rows.wait_for()
        self.assertEqual(1, rows.locator("tr").count())
        self.assertIn("The register names both parents.", rows.inner_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.locator("#findings-search").fill("not-in-the-results")
        self.assertFalse(rows.is_visible())
        page.get_by_role("button", name="Clear progress filters").click()
        self.assertEqual("major", kind.input_value())
        self.assertEqual("", page.locator("#findings-search").input_value())
        self.assertFalse(page.locator("#findings-all-cohorts").is_checked())
        self.assertEqual(3, rows.locator("tr").count())

    def test_chart_and_daily_table_count_a_replaced_parent_once(self):
        from test_progress_page import C, GRADES, case, finding, parent
        out = self.root / 'daily-replacement'
        sample = case([finding('switch', '2026-11-09', [
            ('ivo-hal', 'probable', 'disproved'), ('ivo-finn', None, 'documented')])])
        sample.add(parent("ivo-finn", "ivo", "finn", C.DOCUMENTED))
        for link in sample.records("Relationship"):
            if link.id in ("ivo-hal", "ivo-finn"):
                link.kind = "father"
        build_site(sample, ProjectConfig(name="Example", grades=GRADES), out, directory_urls=True)
        page = self.page
        page.goto(urljoin(self.base, '../daily-replacement/findings.html#research-history-table'))
        table = page.locator('#research-history-table table')
        table.wait_for()
        self.assertEqual(['0', '0', '1', '0'], table.locator('tbody td').all_inner_texts())
        self.assertEqual(['0', '0', '1', '0'], page.locator('.daily-key strong').all_inner_texts())
        table.get_by_role('button', name='2026-11-09').click()
        change = page.locator('.daily-change')
        self.assertEqual(3, change.get_by_role('link').count())
        self.assertIn('Probable, withdrawn', change.inner_text())
        self.assertIn('New link → Documented', change.inner_text())
        self.assertTrue(page.locator('.daily-detail').evaluate('el => el === document.activeElement'))
        page.locator('[name=confidence]').first.select_option('3')
        self.assertEqual(['1', '0', '0', '0'], table.locator('tbody td').all_inner_texts())

    def test_priorities_distinguish_working_pairs_from_documented_gains_and_count_family_heads(self):
        from test_progress_page import GRADES, case
        out = self.root / 'priorities'
        build_site(case(), ProjectConfig(name="Example", grades=GRADES), out, directory_urls=True)
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        route = '../priorities/findings.html?priority-order=working&priority-kind=named#uncertain-connections'
        page.goto(urljoin(self.base, route))
        rows = page.locator('#uncertain-connections .cohort-priorities tbody tr')
        self.assertEqual('working', page.locator('[name=rank]').input_value())
        self.assertEqual('uncertain', page.locator('[name=priority]').input_value())
        self.assertEqual(3, rows.count())
        self.assertIn("Cara Fable", rows.first.inner_text())
        self.assertEqual(["1", "4", "3"], rows.first.locator('td').all_text_contents()[1:4])
        self.assertIn('compare.html?', rows.first.get_by_role('link', name='Compare evidence').get_attribute('href'))
        page.locator('[name=priority]').select_option('absent')
        self.assertEqual(4, rows.count())
        self.assertIn("Ada Fable", rows.first.inner_text())
        self.assertEqual(["5", "Unknown", "Unknown"], rows.first.locator('td').all_text_contents()[1:4])
        self.assertIn('records.html?person=ada', rows.first.get_by_role('link', name='Check records').get_attribute('href'))
        heads = page.locator('#family-heads')
        heads.locator(':scope > summary').click()
        families = heads.locator('tbody tr')
        families.first.wait_for()
        self.assertEqual(2, families.count())
        self.assertEqual(["Undated", "2", "4"], families.first.locator('td').all_text_contents())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        if os.environ.get('GENEALOGY_AXE_PATH'):
            self.assertEqual([], self.axe_violations())
        page.set_viewport_size({'width': 1440, 'height': 960})
        heads.locator('[name=headSearch]').fill('Finn')
        self.assertEqual(1, families.count())
        self.assertEqual(["Undated", "1", "1"], families.first.locator('td').all_text_contents())

    def test_publications_change_the_same_people_and_export_selected_thresholds(self):
        from test_progress_page import C, build, case, finding
        out = self.root / 'cohort-history'
        build(out)
        build(out, case([finding('f9', '2026-10-02', [('gwen-finn', 'unknown', 'probable')])], C.PROBABLE))
        page = self.page
        page.goto(urljoin(self.base, '../cohort-history/findings.html#catalogue-history'))
        chart = page.locator('#catalogue-history')
        chart.locator('svg').wait_for()
        chart.locator('.history-totals summary').click()
        cells = chart.locator('tbody tr').last.locator('td')
        self.assertEqual(['9', '4', '2'], cells.all_text_contents())
        chart.locator('[name=level0]').check()
        self.assertEqual(['9', '5', '4', '2'], cells.all_text_contents())
        with page.expect_download() as event:
            chart.get_by_role('button', name='Download history').click()
        history = json.loads(event.value.path().read_text())['publications']
        self.assertEqual([3, 4], [r['values']['Probable or stronger'] for r in history])
        chart.locator('[name=historyMetric]').select_option('largest')
        page.reload()
        self.assertEqual('largest', chart.locator('[name=historyMetric]').input_value())
        self.assertTrue(chart.locator('[name=level0]').is_checked())

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_progress_page_and_its_history_chart_pass_axe(self):
        from test_progress_page import C, build, case, finding
        out = self.root / 'progress'
        build(out)
        build(out, case([finding('f1', '2026-03-01'), finding('f9', '2026-10-02', [('gwen-finn', 'unknown', 'probable')])], C.PROBABLE))
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        for width in (1440, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.goto(urljoin(self.base, '../progress/progress.html'), wait_until='networkidle')
                self.assertTrue(self.page.locator('svg.progress-chart').is_visible())
                self.page.locator('.progress-history-text summary').click()
                self.assertTrue(self.page.locator('.progress-history-text table').is_visible())
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                self.page.add_script_tag(content=axe)
                violations = self.page.evaluate(
                    "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                    "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                    ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                self.assertEqual([], violations)


    def test_statistics_views_keyboard_cumulative_names_and_region_pairs(self):
        from test_statistics import config as statistics_config, statistics_case
        build_site(statistics_case(), statistics_config(), self.root / 'statistics-views')
        page = self.page
        page.goto(urljoin(self.base, '../statistics-views/statistics.html'))
        self.assertEqual(5, page.locator('.statistics-tabs a').count())
        self.assertEqual(2, page.locator('#statistics-view-names .stat-footprint circle').count())
        self.assertTrue(page.locator('.stat-coverage svg').is_visible())
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator('.stat-headlines a[href="#statistics-view-journeys"]').click()
        page.locator('#statistics-view-journeys').wait_for()
        current = page.get_by_role('tab', name='Birth & death regions')
        self.assertLessEqual(current.bounding_box()['x'] + current.bounding_box()['width'], 391)
        current.press('Home')
        page.set_viewport_size({"width": 1440, "height": 960})
        for cutoff, count in [('1800', 1), ('1800s', 3), ('1900', 4)]:
            page.locator('#names-century').select_option(cutoff)
            self.assertEqual(str(count), page.locator('#names-pie strong').inner_text())
        page.locator('.stat-counts summary').click()
        self.assertEqual(4, page.locator('.stat-counts tbody tr').count())
        self.assertEqual('25.0%', page.locator('.stat-counts tbody td').nth(1).inner_text())
        page.locator('.stat-counts').get_by_role('button', name='Ada', exact=True).click()
        self.assertEqual(1, page.locator('[data-cohorts] .cohort-people li:visible').count())
        page.get_by_role('tab', name='Overview').press('ArrowRight')
        self.assertTrue(page.get_by_role('tabpanel', name='Catalogue', exact=True).is_visible())
        page.keyboard.press('ArrowRight')
        self.assertEqual(3, page.locator('.stat-composition-svg g').count())
        page.locator('[data-generation-chart] button', has_text='1800').click()
        self.assertEqual(3, page.locator('[data-generation-chart] .cohort-people li').count())
        page.locator('.stat-generations summary').click()
        self.assertEqual('3', page.locator('.stat-generations tr', has_text='1800s').locator('td').last.inner_text())
        page.get_by_role('tab', name='Generations').press('ArrowRight')
        page.locator('[data-branch-comparison] summary').click()
        branch = page.locator('[data-branch-comparison]')
        branch.locator('input').fill('Iris')
        self.assertEqual('5', branch.locator('tbody td').first.inner_text())
        self.assertIn('branches/g-', branch.locator('tbody a').get_attribute('href'))
        branch.locator('input').fill('Unrelated surname')
        self.assertEqual(0, branch.locator('tbody tr').count())
        page.get_by_role('tab', name='Places & families').press('End')
        page.locator('[name=birthRegion]').select_option('Fableland')
        page.locator('[name=deathRegion]').select_option('Inventia')
        page.reload(wait_until='networkidle')
        self.assertEqual(1, page.locator('.stat-region-map path').count())
        page.locator('.journey-flows button').click()
        self.assertEqual(1, page.locator('.stat-region-map g.is-active').count())
        self.assertEqual(2, page.locator('[data-journey-chart] .cohort-people li').count())
        with page.expect_download() as event:
            page.get_by_role('button', name='Export journeys').click()
        self.assertEqual({'p0001', 'p0003'}, {p['id'] for p in json.loads(event.value.path().read_text())})
        page.get_by_role('tab', name='Places & families').click()
        chart = page.locator('#people-by-region')
        self.assertEqual('catalogue.html?region=Fableland', chart.get_by_role('link', name='Fableland').get_attribute('href'))
        chart.get_by_role('link', name='Browse by country or region').click()
        page.locator('details[open] #catalogue-regions').wait_for()
        self.assertIn('Fableland', page.locator('#catalogue-regions').inner_text())

    def test_statistics_page_reads_without_javascript_and_passes_axe(self):
        from test_statistics import config as statistics_config, statistics_case
        build_site(statistics_case(), statistics_config(), self.root / 'statistics')
        sites = {'statistics': 8, 'nested': None, 'large': None}
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8') if os.environ.get('GENEALOGY_AXE_PATH') else None
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for site, tables in sites.items():
                with self.subTest(width=width, site=site):
                    self.page.goto(urljoin(self.base, f'../{site}/statistics.html'), wait_until='networkidle')
                    self.assertEqual('Statistics explorer', self.page.locator('h1').inner_text())
                    if tables:
                        self.assertEqual(tables, self.page.locator('table.statistics').count())
                    # Every bar is drawn, at its share of the largest row, inside the page width.
                    bar = self.page.locator('table.statistics .bar').first
                    self.assertGreater(bar.bounding_box()['width'], 0)
                    # The KPI panel leads; chart cards sit two to a row on a wide screen and one to a row on a phone.
                    self.assertTrue(self.page.locator('.stat-panel').is_visible())
                    cards = [self.page.locator('.chart-card').nth(n).bounding_box() for n in range(2)]
                    self.assertEqual(width > 1100, abs(cards[0]['y'] - cards[1]['y']) < 1)
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    if axe:
                        self.page.add_script_tag(content=axe)
                        violations = self.page.evaluate(
                            "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                            "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                            ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                        self.assertEqual([], violations)
        nojs = self.browser.new_context(java_script_enabled=False)
        try:
            page = nojs.new_page()
            page.goto(urljoin(self.base, '../statistics/statistics.html'))
            self.assertEqual(8, page.locator('table.statistics').count())
            self.assertIn('Tobin Fable', page.locator('#families + p + .table-wrap').inner_text())
        finally:
            nojs.close()

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'Set GENEALOGY_AXE_PATH for accessibility checks')
    def test_competing_hypotheses_pass_axe(self):
        from test_hypotheses_compare import case as hypotheses_case
        build_site(hypotheses_case(), ProjectConfig(name='Fictional hypotheses'), self.root / 'hypotheses')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        dossier = next(p for p in (self.root / 'hypotheses' / 'people').glob('*.html') if 'data-person-id="p0001"' in p.read_text())
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for route in ('research.html', f'people/{dossier.name}'):
                with self.subTest(width=width, route=route):
                    self.page.goto(urljoin(self.base, f'../hypotheses/{route}'), wait_until='networkidle')
                    cards = self.page.locator('.hypotheses-compare .hypothesis-card')
                    self.assertEqual(2, cards.count())
                    self.assertTrue(self.page.locator('.points-note').first.is_visible())
                    first, second = cards.nth(0).bounding_box(), cards.nth(1).bounding_box()
                    # Side by side where there is room, stacked on a phone.
                    self.assertEqual(width > 900, abs(first['y'] - second['y']) < 1, (first, second))
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_possible_duplicates_pages_pass_axe_and_open_the_comparison(self):
        from test_duplicates import config as duplicates_config, crowd
        build_site(crowd(), duplicates_config(duplicates=True), self.root / 'duplicates')
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for route in ('duplicates.html', 'duplicates/page-2.html'):
                with self.subTest(width=width, route=route):
                    self.page.goto(urljoin(self.base, f'../duplicates/{route}'), wait_until='networkidle')
                    self.assertEqual(100, self.page.locator('table.duplicate-pairs tbody tr').count())
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)
        self.page.goto(urljoin(self.base, '../duplicates/duplicates.html'))
        self.page.locator('table.duplicate-pairs a', has_text='Compare').first.click()
        self.page.locator('#compare-result .comparison').wait_for()
        self.assertEqual(['q000', 'q001'], [self.page.locator(s).input_value() for s in ('[data-compare-a]', '[data-compare-b]')])

    def search_box(self):
        return self.page.get_by_role('searchbox', name='Search the site')

    def search_links(self):
        return self.page.locator('.site-search-results a')

    def test_site_map_searches_profile_and_download_links_then_clears(self):
        page = self.page
        page.goto(self.base + 'sitemap.html')
        search = page.locator('#sitemap-search')
        self.assertEqual(6, page.locator('.sitemap-section:visible').count())
        self.assertEqual(3, page.locator('.sitemap-directories a').count())
        self.assertEqual(0, page.locator('.sitemap-section details[open]').count())
        page.locator('.sitemap-jumps [href="#tree"]').click()
        page.locator('#tree details[open]').wait_for()
        page.locator('#tree summary').click()
        search.fill('Elara Cairn')
        page.locator('[data-sitemap-search] .reader-index a', has_text='Elara Cairn').first.wait_for()
        page.reload(wait_until='networkidle')
        self.assertEqual('Elara Cairn', search.input_value())
        search.fill('data/site.json')
        self.assertEqual(1, page.locator('.sitemap-section:visible').count())
        self.assertTrue(page.locator('#about details[open] a[href="data/site.json"]').is_visible())
        self.assertEqual(1, page.locator('.sitemap-jumps a:visible').count())
        page.locator('[data-sitemap-search] [type=reset]').click()
        self.assertEqual(6, page.locator('.sitemap-section:visible').count())
        self.assertEqual('', search.input_value())
        self.assertTrue(page.locator('#tree details[open]').is_visible())
        self.assertEqual(1, page.locator('.sitemap-section details[open]').count())
        page.goto(self.base + 'corrections.html?person=person%3A01&question=Birth+place')
        original = page.locator('#feedback-person-line a').first
        self.assertTrue(original.get_attribute('href').startswith('people/p-'))
        outline = page.locator('#feedback-template')
        self.assertIn('Ada Alder (person:01)', outline.input_value())
        self.assertIn('Birth place', outline.input_value())
        self.assertIn(original.get_attribute('href'), outline.input_value())
        outline.fill('Fictional album, page 3')
        email = page.locator('a.contact-address[href^="mailto:"]').get_attribute('href')
        self.assertEqual(['Fictional album, page 3'], parse_qs(urlsplit(email).query)['body'])
        page.locator('#feedback-copy').click()
        page.wait_for_function("document.querySelector('#feedback-result').textContent.length > 0")
        self.assertEqual('Fictional album, page 3', page.locator('#feedback-template').input_value())

    def test_reader_mobile_sections_search_and_notebook(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 850})
        page.goto(self.base + 'index.html')
        page.locator('#menu-toggle').click()
        menu = page.locator('[aria-controls=nav-records]')
        menu.focus()
        menu.press('ArrowDown')
        self.assertEqual('true', menu.get_attribute('aria-expanded'))
        self.assertTrue(page.locator('#nav-records a').first.evaluate('link => link === document.activeElement'))
        page.locator('#nav-records a[href="source-copies.html"]').click()
        page.locator('[data-directory=source-copies]').wait_for()
        self.assertEqual('false', page.locator('#menu-toggle').get_attribute('aria-expanded'))
        page.set_viewport_size({'width': 1440, 'height': 940})
        box = self.search_box()
        box.fill('person:01')
        page.locator('.site-search-group a').first.wait_for()
        box.press('Enter')
        page.locator('body[data-person-id="person:01"]').wait_for()
        page.locator('[data-bookmark-person]').click()
        page.goto(self.base + 'tree.html#view=atlas&person=person%3A01')
        saved = page.locator('[data-notebook-id="person:01"]')
        saved.wait_for()
        self.assertEqual('true', saved.get_attribute('aria-pressed'))
        saved.click()
        self.assertEqual('false', saved.get_attribute('aria-pressed'))

    def test_street_layer_needs_a_reader_action_and_uses_only_visible_tiles(self):
        page = self.page
        requested = []

        def tile(route):
            requested.append(route.request)
            route.fulfill(path=self.root / "reading/images/A & B.png", content_type="image/png",
                          headers={"Access-Control-Allow-Origin": "*"})

        # Fulfil every request locally with the fictional fixture. No tile server is contacted.
        page.route("https://tile.openstreetmap.org/**", tile)
        page.goto(self.base + "map.html?tiles=1", wait_until="networkidle")
        page.locator("#r-map-locations button").first.click()
        toggle = page.locator("#r-map-tiles")
        self.assertFalse(toggle.is_checked())
        self.assertFalse(requested)
        toggle.check()
        page.locator(".street-credit").wait_for()
        page.wait_for_function("document.querySelector('#r-tile-status').textContent.startsWith('Street detail from')")
        self.assertGreater(len(requested), 0)
        self.assertLessEqual(len(requested), 32)
        for request in requested:
            self.assertRegex(request.url, r"^https://tile\.openstreetmap\.org/\d+/\d+/\d+\.png$")
            self.assertEqual(urljoin(self.base, "/"), request.headers["referer"])
        toggle.uncheck()
        self.assertTrue(page.locator(".street-credit").is_hidden())
        self.assertFalse(page.locator("#map-output canvas").count())
        page.reload(wait_until="networkidle")
        self.assertFalse(toggle.is_checked())

    def test_map_bookmarks_preserve_specialist_controls_and_ordinary_filters(self):
        page = self.page
        # Historic /map/ addresses belong to the directory-URL edition.
        config = ProjectConfig.load(ROOT / 'examples/demo/genealogy.toml')
        sample = CaseStore(ROOT / 'examples/demo/cases').load(config.default_case)
        build_site(sample, config, self.root / 'map-bookmarks', directory_urls=True)
        base = urljoin(self.base, '../map-bookmarks/')
        page.goto(base + 'map/?firstName=Ada&dateFrom=1750&dateTo=1850&missingLocation=1'
                  '&display=table&view=individuals&lines=1&regions=North&regions=South#results')
        page.locator('.geo-workspace').wait_for()
        self.assertTrue(urlsplit(page.url).path.endswith('/advanced-map.html'))
        self.assertEqual(['North', 'South'], parse_qs(urlsplit(page.url).query)['regions'])
        self.assertEqual('results', urlsplit(page.url).fragment)
        for key, value in [('from', '1750'), ('to', '1850'), ('first', 'Ada'), ('missingVital', 'any'),
                           ('lines', 'family'), ('view', 'table'), ('pins', 'people')]:
            self.assertEqual(value, page.locator(f'[data-geography] [name="{key}"]').input_value())
        ordinary = page.locator('main .reader-links a[href^="map.html"]').first
        shared = parse_qs(urlsplit(ordinary.get_attribute('href')).query)
        self.assertNotIn('firstName', shared)
        self.assertNotIn('regions', shared)
        self.assertEqual(['1750'], shared['from'])

        page.goto(base + 'map/?person=person%3A01&from=1760&to=1840')
        search = page.locator('#r-map-q')
        search.fill('Lanternford')
        self.assertTrue(urlsplit(page.url).path.endswith('/map.html'))
        advanced = page.locator('main .reader-links a[href^="advanced-map.html"]').first
        page.wait_for_function("""() => [...document.querySelectorAll('main .reader-links a')]
            .some(a => a.pathname.endsWith('/advanced-map.html') && a.search.includes('q=Lanternford'))""")
        advanced.click()
        page.locator('.geo-workspace').wait_for()
        query = parse_qs(urlsplit(page.url).query)
        self.assertEqual(['person:01'], query['person'])
        self.assertEqual(['1760'], query['from'])
        self.assertEqual(['1840'], query['to'])
        self.assertEqual(['Lanternford'], query['q'])

    def test_country_bookmarks_keep_their_records_across_maps_and_clear(self):
        sample = ResearchCase("islands", "Fictional voyages")
        sample.add(Person("iona", names=[Name("Iona Harrow")], living=LivingStatus.DECEASED,
                          sensitivity=AccessLevel.PUBLIC))
        for i, region in enumerate(["Australia", "New Zealand", "United States", "USA", "Wales", "Fableland"]):
            sample.add(Place(f"port-{i}", f"Fictional harbour {i}", region=region,
                             latitude=10 + i, longitude=12 + i, sensitivity=AccessLevel.PUBLIC))
            sample.add(Event(f"visit-{i}", "residence", date=str(1830 + i), place_id=f"port-{i}",
                             participant_ids=["iona"], sensitivity=AccessLevel.PUBLIC))
        build_site(sample, ProjectConfig(), self.root / "voyages", directory_urls=True)
        base = urljoin(self.base, "../voyages/")
        page = self.page
        total = page.locator(".record-map-summary strong")
        for code, count in (("america", 2), ("england", 1), ("other", 1), ("ireland", 0), ("oceania", 2)):
            page.goto(base + "map.html?country=" + code)
            self.assertEqual(count, int(total.inner_text().split()[0]), code)
        page.locator("#r-map-from").fill("1831")
        self.assertEqual("1 matching record", total.inner_text())
        page.locator('main .reader-links a[href^="advanced-map.html"]').first.click()
        self.assertEqual("Australia / New Zealand", page.locator('[name="region"]').input_value())
        back = page.get_by_role("link", name="Return to the records map", exact=True)
        back.wait_for(state="visible")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#map-sidebar").get_by_role("link", name="Return to the records map").wait_for()
        page.get_by_role("button", name="Hide filters").click()
        back.click()
        self.assertEqual("1 matching record", total.inner_text())
        self.assertEqual(["1831"], parse_qs(urlsplit(page.url).query)["from"])
        self.assertEqual(["oceania"], parse_qs(urlsplit(page.url).query)["country"])
        page.locator("#r-map-clear").click()
        self.assertEqual("6 matching records", total.inner_text())
        self.assertNotIn("country", parse_qs(urlsplit(page.url).query))

    def test_record_map_lists_visible_locations_and_counts_records_without_pins(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(self.base + 'map.html', wait_until='networkidle')
        listed = page.locator('#r-map-locations button')
        self.assertLess(page.locator('#r-map-clear').bounding_box()['y'], page.locator('#r-map-q').bounding_box()['y'])
        tally = page.locator('.record-map-summary strong')
        self.assertIn('matching records', tally.inner_text())
        self.assertGreater(listed.count(), 0)
        pins = page.locator('.map-marker[data-links]:visible')
        def links():
            return pins.evaluate_all("items => items.reduce((sum,el) => sum + Number(el.dataset.links), 0)")

        expected = page.evaluate("""() => {
          const {places,events} = GENEALOGY_SITE_DATA;
          const located = new Set(places.filter(p => Number.isFinite(p.latitude) && Number.isFinite(p.longitude)).map(p => p.id));
          return events.filter(e => located.has(e.place_id)).length + GENEALOGY_RECORD_PLACES.filter(r => located.has(r.p)).length;
        }""")
        self.assertEqual(expected, links())
        page.locator('[data-map-world]').click()
        self.assertEqual(expected, links())
        self.assertIn('record links', pins.first.locator('circle[role=button]').get_attribute('aria-label'))
        page.locator('#r-map-fit').click()
        self.assertEqual(expected, links())
        place = listed.first.locator('strong').inner_text()
        listed.first.click()
        self.assertEqual(place, page.locator('.place-inspector h2').inner_text())
        self.assertTrue(page.locator('.place-inspector').evaluate('el => el === document.activeElement'))
        page.keyboard.press('Escape')
        self.assertTrue(page.locator('.place-inspector').is_hidden())
        self.assertTrue(page.locator('.map-panel > svg').evaluate('el => el === document.activeElement'))
        listed.first.click()
        labels = page.locator('.map-place-labels rect')
        self.assertGreater(labels.count(), 0)
        self.assertTrue(labels.evaluate_all("""rects => {
          const box = el => el.getBoundingClientRect();
          const frame = box(rects[0].ownerSVGElement);
          const points = [...document.querySelectorAll('.map-marker circle[role=button]')].map(box).filter(p => p.width);
          const outside = (a,b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top;
          return rects.map(box).every((r,i,all) => r.left >= frame.left && r.right <= frame.right &&
            r.top >= frame.top && r.bottom <= frame.bottom && all.slice(i+1).every(b => outside(r,b)) &&
            points.every(p => outside(p,r)));
        }"""))
        page.get_by_role('button', name='Close place').click()
        self.assertTrue(page.locator('.place-inspector').is_hidden())
        page.locator('#r-map-fit').click()
        page.locator('#r-map-q').fill('nonexistent test name')
        self.assertEqual(0, listed.count())
        self.assertEqual(0, links())
        self.assertEqual(0, labels.count())
        self.assertTrue(page.locator('.record-region-key').is_hidden())
        self.assertEqual(0, page.locator('#country-totals tbody tr').count())
        self.assertEqual('0 matching records', tally.inner_text())
        page.locator('#r-map-clear').click()
        page.locator('.map-tools > summary').click()
        page.locator('[name=source]').select_option('record')
        self.assertIn('source=record', page.url)
        self.assertTrue(page.locator('#country-totals table').is_visible())
        self.assertEqual(page.locator('#country-totals p').nth(1).inner_text().split()[0], tally.inner_text().split()[0])
        self.assertEqual(page.evaluate('new Set(GENEALOGY_RECORD_PLACES.map(row=>row.u)).size'),
                         int(page.locator('#country-totals p').nth(1).inner_text().split()[0]))
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

        # The summary link must carry the filters even when a row has no map pin.
        browse = page.get_by_role("link", name="Browse all matching records")
        self.assertIn("source=record", browse.get_attribute("href"))
        before = tally.inner_text()
        browse.click()
        page.locator("#research-table").wait_for()
        self.assertIn("view=table", page.url)
        self.assertTrue(page.locator(".record-map-layout").is_hidden())
        self.assertEqual(before, tally.inner_text())
        page.get_by_role("link", name="Back to the record map").click()
        page.locator(".record-map-layout").wait_for()
        self.assertEqual(before, tally.inner_text())
        self.assertEqual("record", page.locator("[name=source]").input_value())

    def test_family_map_and_advanced_region_groups_share_the_filtered_export(self):
        page = self.page
        page.goto(self.base + 'branches.html')
        page.locator('.family-map-key button').first.click()
        self.assertTrue(page.locator('.place-inspector h3 a').is_visible())
        page.goto(self.base + 'advanced-map.html?missingParents=one&group=county')
        rows = page.locator('[data-geography] table tbody tr')
        self.assertGreater(rows.count(), 0)
        regions = page.locator('.geo-checks > summary', has_text='Include regions')
        self.assertTrue(page.locator('.geo-region').first.is_visible())
        regions.click()
        self.assertFalse(page.locator('.geo-region').first.is_visible())
        regions.click()
        fit_region = page.locator('.geo-region button:enabled').first
        original_count, original_url = rows.count(), page.url
        page.locator('[data-map-world]').click()
        viewport = page.locator('#map-output svg').first
        world = viewport.get_attribute('viewBox')
        fit_region.click()
        self.assertNotEqual(world, viewport.get_attribute('viewBox'))
        self.assertEqual(original_count, rows.count())
        self.assertEqual(original_url, page.url)
        page.get_by_role('button', name='None · Include regions').click()
        self.assertEqual(0, page.locator('.geo-region button:enabled').count())
        self.assertEqual(0, rows.count())
        page.reload()
        self.assertEqual(0, rows.count())
        page.get_by_role('button', name='All · Include regions').click()
        self.assertGreater(rows.count(), 0)
        page.locator('[name=group]').select_option('study')
        with page.expect_download() as saved:
            page.get_by_role('button', name='Download table CSV').click()
        with saved.value.path().open(encoding='utf-8', newline='') as stream:
            self.assertEqual([row['study'] for row in csv.DictReader(stream)],
                             rows.locator('td:first-child').all_text_contents())
        page.locator('.geography-filters [type=reset]').click()
        self.assertFalse(urlsplit(page.url).query)

    def test_map_context_and_pin_modes_do_not_add_records_to_the_filtered_table(self):
        page = self.page
        page.goto(self.base + 'advanced-map.html?q=not-a-registered-name&early=1')
        page.locator('.geo-context summary').first.wait_for()
        self.assertEqual(0, page.locator('.journey-table tbody tr').count())
        self.assertTrue(page.get_by_role('button', name='Download table CSV').is_disabled())
        self.assertTrue(page.locator('.map-marker[data-layer=early]').count())
        page.locator('.geo-side [name=early]').uncheck()
        self.assertEqual(0, page.locator('.map-marker[data-layer=early]').count())
        page.locator('.geography-filters [type=reset]').click()
        page.locator('[name=pins]').select_option('people')
        self.assertIn('earliest matching mapped place', page.locator('.geo-primary .reader-count').inner_text())
        page.locator('[name=lines]').select_option('family')
        self.assertTrue(page.locator('.geo-line-key').is_visible())
        page.locator('.geo-side [aria-controls=map-sidebar]').click()
        self.assertFalse(page.locator('.geo-side').is_visible())
        page.locator('.geo-switch [data-view=table]').click()
        self.assertFalse(page.locator('#map-output').is_visible())
        page.locator('.geo-primary [aria-controls=map-sidebar]').click()
        self.assertTrue(page.locator('.geo-side').is_visible())

    def test_mobile_family_map_opens_filters_and_keeps_the_active_display_accessible(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(self.base + "advanced-map.html")
        panel = page.locator('#map-sidebar')
        self.assertTrue(panel.is_visible())
        self.assertLess(panel.bounding_box()['width'], 390)
        self.assertTrue(panel.get_by_role('button', name='Fit visible').is_enabled())
        self.assertIn('mapped place', panel.locator('.geo-panel-total').inner_text())
        pins = panel.get_by_role("group", name="Pin grouping")
        pins.get_by_role("button", name="Individuals").click()
        self.assertEqual("people", panel.locator("[name=pins]").input_value())
        self.assertIn("pins=people", page.url)
        self.assertEqual("true", pins.get_by_role("button", name="Individuals").get_attribute("aria-pressed"))
        pins.get_by_role("button", name="Locations").click()
        self.assertNotIn("pins=people", page.url)
        panel.get_by_role('button', name='Table', exact=True).click()
        self.assertTrue(panel.is_hidden())
        self.assertTrue(page.locator('.journey-table').is_visible())
        show = page.get_by_role('button', name='Show filters')
        show.click()
        self.assertTrue(page.locator('.geo-primary').evaluate('el=>el.inert'))
        page.keyboard.press("Escape")
        self.assertTrue(show.evaluate('el=>el===document.activeElement'))
        self.assertFalse(page.locator('.geo-primary').evaluate('el=>el.inert'))
        page.set_viewport_size({"width": 1440, "height": 960})
        show.click()
        self.assertFalse(page.locator('.geo-primary').evaluate('el=>el.inert'))
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),1441)
        panel.get_by_role('button', name='Both', exact=True).click()
        page.reload()
        self.assertTrue(page.locator('#map-output').is_visible())
        self.assertTrue(page.locator('.journey-table').is_visible())
        page.locator('.geography-filters button[type=reset]').click()
        self.assertFalse(urlsplit(page.url).query)
        self.assertFalse(page.locator('.journey-table').is_visible())

    def test_journey_overlays_cluster_choices_and_profile_audits_share_the_map(self):
        page = self.page
        page.goto(self.base + "advanced-map.html?movement=person%3A01&group=person", wait_until="networkidle")
        individuals = page.locator(".individual-table-row")
        total = individuals.count()
        self.assertGreater(total, 1)
        self.assertEqual(1, page.locator("polyline.movement-line").count())
        page.locator("#show-movement-paths").uncheck()
        self.assertEqual(0, page.locator("polyline.movement-line").count())
        page.locator("select[name=movement]").select_option("")
        page.locator("select[name=movementRoot]").select_option("person:01")
        page.locator("#show-movement-paths").check()
        self.assertGreater(page.locator("polyline.movement-line").count(), 0)
        self.assertEqual(total, individuals.count())
        page.locator(".geo-location-list summary").click()
        page.locator("#location-list button").first.click()
        page.locator(".geo-profile-audit summary").click()
        self.assertTrue(page.locator('.geo-profile-audit a[href*="records.html?person="]').first.is_visible())
        page.get_by_role("button", name="Close place").click()
        page.locator(".map-controls").get_by_role("button", name="Overview").click()
        self.assertTrue(page.locator(".map-inset").is_visible())
        page.locator("[data-map-world]").click()
        page.locator(".map-cluster-point").first.press("Enter")
        choices = page.locator(".map-spread [role=button]")
        self.assertGreater(choices.count(), 1)
        choices.first.press("Escape")
        self.assertEqual(choices.count(), 0)

    def test_older_map_links_apply_the_table_criteria_then_clear_cleanly(self):
        page = self.page
        page.goto(self.base + "advanced-map.html?display=table&view=individuals&basis=profiles"
                  "&firstName=Ada&hideColumns=father&groupLocations=1&locationLevel=1")
        page.locator(".individual-table-row").first.wait_for()
        self.assertTrue(page.locator("#map-output").is_hidden())
        self.assertEqual("people", page.locator('[name="pins"]').input_value())
        self.assertEqual("event", page.locator('[name="source"]').input_value())
        self.assertFalse(page.locator('th[data-column="father"]').count())
        self.assertTrue(page.locator(".country-group-row").count())
        self.assertFalse(page.locator(".county-group-row").count())
        page.locator(".geography-filters button[type=reset]").click()
        self.assertFalse(urlsplit(page.url).query)
        if not page.locator(".geo-refine").evaluate("el => el.open"):
            page.locator(".geo-refine > summary").click()
        page.locator(".geo-checks > summary", has_text="Evidence").click()
        page.get_by_role("button", name="None · Evidence").click()
        self.assertFalse(page.locator(".journey-table tbody tr").count())
        page.get_by_role("button", name="All · Evidence").click()
        self.assertGreater(page.locator(".journey-table tbody tr").count(), 0)

    def test_individual_map_groups_and_sort_survive_reload_without_losing_export_rows(self):
        page = self.page
        page.goto(self.base + "advanced-map.html?view=table&group=person", wait_until="networkidle")
        individuals = page.locator(".individual-table-row")
        n = individuals.count()
        self.assertGreater(n, 2)
        self.assertFalse(page.locator("#table-location-level").is_enabled())
        page.locator("#table-group-locations").check()
        page.locator("#table-group-clusters").check()
        for level in ("cluster", "country", "county", "location"):
            self.assertTrue(page.locator("." + level + "-group-row").count())
        self.assertEqual(n, individuals.count())
        page.locator("#table-toggle-location-groups").click()
        self.assertEqual(0, individuals.count())
        with page.expect_download() as result:
            page.get_by_role("button", name="Download table CSV").click()
        with result.value.path().open(newline="") as handle:
            self.assertEqual(n, len(list(csv.DictReader(handle))))
        page.locator("#table-toggle-location-groups").click()
        page.locator("#table-location-level").select_option("1")
        self.assertFalse(page.locator(".county-group-row").count())
        page.locator('th[data-column="person"] button').click()
        self.assertIn("tableSort=person", page.url)
        page.reload(wait_until="networkidle")
        self.assertEqual(n, individuals.count())
        self.assertEqual("ascending", page.locator('th[data-column="person"]').get_attribute("aria-sort"))
        self.assertTrue(page.locator("#table-group-clusters").is_checked())
        self.assertEqual("1", page.locator("#table-location-level").input_value())
        page.locator(".cluster-group-row button").first.click()
        self.assertLess(individuals.count(), n)
        page.locator('.geography-filters button[type="reset"]').click()
        self.assertFalse(urlsplit(page.url).query)

    def test_map_person_filters_share_one_participant_and_export_the_matching_table(self):

        page = self.page
        page.goto(self.base + 'advanced-map.html?first=Ada&spouse=Bram&group=person')
        rows = page.locator('.journey-table tbody tr')
        rows.first.wait_for()
        self.assertEqual(1, rows.count())
        self.assertIn('Ada Alder', rows.first.inner_text())
        columns = page.locator('.geo-columns')
        self.assertEqual(18, rows.first.locator('td').count())
        self.assertIn('Bram Alder', rows.first.locator('td').nth(3).inner_text())
        columns.locator('summary').click()
        columns.get_by_role('button', name='Essential columns').click()
        self.assertEqual(7, rows.first.locator('td').count())
        self.assertIn('columns=person', page.url)
        page.reload()
        self.assertEqual(7, rows.first.locator('td').count())
        export = page.get_by_role('button', name='Download table CSV')
        with page.expect_download() as event:
            export.click()
        download = event.value
        self.assertEqual('mapped-person.csv', download.suggested_filename)
        with download.path().open(encoding='utf-8', newline='') as stream:
            csv_rows = csv.DictReader(stream)
            self.assertEqual(['person', 'birth', 'death', 'recorded_location', 'descendants',
                              'events', 'citations', 'id'], csv_rows.fieldnames)
            self.assertEqual(['person:01'], [row['id'] for row in csv_rows])
        page.locator('.geo-refine [name=spouse]').fill('Ada')
        self.assertEqual(0, rows.count())  # Ada and Bram share the event, only Bram has Ada as partner.
        self.assertTrue(export.is_disabled())
        page.locator('.geography-filters [type=reset]').click()
        self.assertFalse(urlsplit(page.url).query)
        page.locator('.geo-refine [name=dateMode]').select_option('only')
        self.assertTrue(page.locator('.geography-filters [name=from]').is_disabled())

    def test_candidate_address_distinguishes_a_place_seen_only_on_the_child(self):
        from test_candidates import CONFIG, candidate_case

        case = candidate_case(2)
        case.add(Event("move", "residence", date="1840", place_id="ford", participant_ids=["junior-1"],
                       sensitivity=AccessLevel.PUBLIC))
        build_site(case, CONFIG, self.root / "locations")
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(urljoin(self.base, "../locations/candidate-matches.html?candidateLocation=Pebbleford&parentRole=father"))
        count = page.locator("[data-lead-count]")
        self.assertEqual("0", count.inner_text())
        scope = page.get_by_label("Candidate location only")
        self.assertTrue(scope.is_checked())
        scope.uncheck()
        self.assertEqual("1", count.inner_text())
        self.assertIn("location=Pebbleford", page.url)
        page.get_by_label("Male subjects only").check()
        self.assertEqual("0", count.inner_text())
        page.reload()
        self.assertTrue(page.get_by_label("Male subjects only").is_checked())
        self.assertEqual("0", count.inner_text())
        page.locator(".reader-filters [type=reset]").click()
        self.assertEqual("2", count.inner_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_calculated_parentage_leads_filter_export_and_open_the_evidence(self):
        from test_candidates import CONFIG, candidate_case

        build_site(candidate_case(122), CONFIG, self.root / 'candidates')
        page = self.page
        page.goto(urljoin(self.base, '../candidates/candidate-matches.html?parentRole=father&minScore=50'))
        primary = page.locator('.reader-directory > .table-wrap tbody tr')
        self.assertEqual(60, primary.count())
        self.assertIn('50/100', primary.first.inner_text())
        self.assertNotIn('%', primary.first.inner_text())
        more = page.locator('.match-overflow')
        self.assertIn('62 more', more.locator('summary').inner_text())
        more.locator('summary').click()
        more.locator('tbody tr').first.wait_for()
        self.assertEqual(60, more.locator('tbody tr').count())
        more.get_by_role('button', name='Next').click()
        self.assertEqual(2, more.locator('tbody tr').count())
        self.assertEqual('121', more.locator('tbody td').first.inner_text())
        self.assertIn('leadPage=3', page.url)
        page.reload()
        self.assertTrue(more.evaluate('el=>el.open'))
        self.assertEqual('121', more.locator('tbody td').first.inner_text())
        self.assertEqual(1, page.locator('.reader-directory .reader-pager:visible').count())
        priority = page.get_by_label('Minimum search priority')
        priority.fill('51')
        self.assertEqual(0, primary.count())
        self.assertFalse(more.is_visible())
        self.assertNotIn('leadPage=', page.url)
        page.reload()
        self.assertEqual('51', priority.input_value())
        page.locator('.reader-filters [type=reset]').click()
        self.assertEqual('40', priority.input_value())
        with page.expect_download() as saved:
            page.get_by_role('button', name='Export matching entries').click()
        rows = json.loads(saved.value.path().read_text())
        self.assertEqual(122, len(rows))
        self.assertTrue(all(row['score'] == 50 and 'estimate' not in row for row in rows))
        primary.first.get_by_role('link', name='Inspect lead').click()
        panel = page.locator('#parent-candidates details[open]')
        panel.wait_for()
        self.assertIn('No relationship has been added', panel.inner_text())

    def test_candidate_table_and_queue_decisions_follow_their_filters(self):
        page = self.page
        page.goto(self.base + 'candidate-matches.html')
        rows = page.locator('.research-table tbody tr')
        self.assertGreater(rows.count(), 0)
        self.assertEqual('Strongest clue', page.locator('.research-table th').nth(4).text_content())
        self.assertEqual('Main caution', page.locator('.research-table th').nth(5).text_content())
        self.assertEqual(6, rows.first.locator('td').count())
        page.get_by_label('Place in either profile').fill('No matching district')
        self.assertEqual(0, rows.count())
        page.locator('.reader-filters [type=reset]').click()
        self.assertGreater(rows.count(), 0)
        page.goto(self.base + 'relationship-audit.html')
        self.assertIn('2026-10-20', rows.first.inner_text())
        self.assertIn('Possible → Probable', rows.first.inner_text())
        for route, position in [('review.html', -1), ('queue.html', 0)]:
            page.goto(self.base + route)
            editor = page.locator('.review-editor').nth(position)
            editor.locator('summary').click()
            editor.locator('[name=summary]').fill('Check ' + route)
            editor.locator('[name=source]').fill('Fictional entry 9')
            editor.locator('[name=confidence]').select_option('Possible')
            editor.get_by_role('button', name='Stage decision').click()
        page.goto(self.base + 'review.html?draft=staged')
        self.assertEqual(2, page.locator('.review-editor').count())

    def test_review_field_edits_export_the_recorded_context_and_require_evidence(self):
        from store_fixtures import Fixture
        from genealogy.store.build import build_from_database
        from genealogy.store.review import prepare
        fx = Fixture()
        self.addCleanup(fx.close)
        with fx.write() as tx:
            qid = fx.research.add_question(tx, question="Where was Iona born?", next_action="Find the register", access="public")
        build_from_database(fx.project, self.root / "review-example")
        page = self.page
        page.set_viewport_size({"width": 390, "height": 850})
        page.goto(urljoin(self.base, "../review-example/review.html"))
        self.assertIn("Find the register", page.locator(".review-columns").inner_text())
        editor = page.locator(".review-editor")
        editor.locator("summary").click()
        editor.locator("[name=summary]").fill("Follow the household")
        editor.locator("[name=source]").fill("Book of Fennwick, entry 12")
        editor.locator("[name=confidence]").select_option("Probable")
        editor.get_by_role("button", name="Edit next record").click()
        changes = editor.locator("[name=changes]")
        self.assertEqual(json.loads(changes.input_value()), {"next_record": "Find the register"})
        editor.locator("[name=confirmed]").check()
        submit = editor.get_by_role("button", name="Stage decision")
        for invalid in ('{"access":"public"}', '[]', '{"next_record":""}', '{'):
            changes.fill(invalid)
            submit.click()
            self.assertFalse(changes.evaluate("el => el.validity.valid"))
        changes.fill('{"next_record":"Read the household roll"}')
        submit.click()
        reason = editor.locator("[name=rationale]")
        self.assertFalse(reason.evaluate("el => el.validity.valid"))
        reason.fill("The entry names the whole household.")
        submit.click()
        page.reload()
        self.assertIn("1 staged decision", page.locator(".review-actions").inner_text())
        editor.locator("summary").click()
        self.assertTrue(editor.locator("[name=confirmed]").is_checked())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        with page.expect_download() as saved:
            page.get_by_role("button", name="Export staged decisions").click()
        edits = json.loads(saved.value.path().read_text())
        op, = prepare(fx.project, edits)["operations"]
        self.assertEqual(op["id"], qid)
        self.assertEqual(op["set"], {"next_action": "Read the household roll"})
        self.assertEqual(fx.project.store.get("question", qid)["next_action"], "Find the register")

    def test_review_compares_conflicting_vital_dates_with_the_other_record(self):
        from store_fixtures import Fixture
        from genealogy.store.build import build_from_database
        from genealogy.store.review import prepare
        fx = Fixture()
        self.addCleanup(fx.close)
        pid = fx.person("Iona Harrow")
        with fx.write() as tx:
            fx.research.add_question(tx, question="Is there a baptism?", access="public")
            for date in ("1812", "1815-06"):
                fx.research.add_event(tx, kind="birth", date_kind="exact", date_start=date,
                                      participants=[(pid, "principal")], access="public")
        build_from_database(fx.project, self.root / "review-dates")
        page = self.page
        page.goto(urljoin(self.base, "../review-dates/review.html?kind=Date%2Frole%20conflict"))
        entries = page.locator(".reader-list > li")
        self.assertEqual(entries.count(), 2)
        other = entries.first.get_by_role("link", name="Other record")
        self.assertEqual(other.get_attribute("href"), entries.last.locator("h2 a").get_attribute("href"))
        kinds = page.locator("select[name=kind]")
        kinds.select_option("Maintained conclusion")
        self.assertEqual(entries.count(), 1)
        self.assertIn("baptism?", entries.first.inner_text())
        kinds.select_option("Date/role conflict")
        editor = entries.first.locator(".review-editor")
        editor.locator("summary").click()
        for key, value in (("summary", "Correct the year"), ("source", "Book, p. 4"), ("rationale", "The page is dated.")):
            editor.locator(f"[name={key}]").fill(value)
        editor.locator("[name=confidence]").select_option("Documented")
        editor.get_by_role("button", name="Edit date").click()
        changes = editor.locator("[name=changes]")
        editor.locator("[name=confirmed]").check()
        submit = editor.get_by_role("button", name="Stage decision")
        changes.fill('{"date":"1815-02-30"}')
        submit.click()
        self.assertFalse(changes.evaluate("el => el.validity.valid"))
        changes.fill('{"date":"1815-06-03"}')
        submit.click()
        with page.expect_download() as saved:
            page.get_by_role("button", name="Export staged decisions").click()
        edits = json.loads(saved.value.path().read_text())
        op, = prepare(fx.project, edits)["operations"]
        self.assertEqual(op["set"]["date_start"], "1815-06-03")
        self.assertIn("Book, p. 4", op["set"]["date_basis"])

    def test_reader_compare_places_and_stage_review(self):
        page = self.page
        page.goto(self.base + 'branch-comparison.html?a=person%3A01&b=person%3A03')
        page.locator('.branch-result a[href^="advanced-map"]').click()
        page.locator('.journey-table tbody tr').first.wait_for()
        self.assertEqual('person:01', page.locator('[name=person]').input_value())
        page.locator('[name=group]').select_option('region')
        self.assertIn('group=region', page.url)
        page.locator('[name=from]').fill('9999')
        self.assertEqual(0, page.locator('.journey-table tbody tr').count())
        page.locator('.geography-filters [type=reset]').click()
        self.assertFalse(urlsplit(page.url).query)
        self.assertTrue(page.locator('#map-output').is_visible())
        self.assertTrue(page.locator('.journey-table').is_hidden())
        self.assertEqual('', page.locator('[name=person]').input_value())
        page.locator('#map-sidebar').get_by_role('button', name='Both', exact=True).click()
        page.locator('.journey-table tbody tr').first.wait_for()
        self.assertIn('view=both', page.url)
        page.goto(self.base + 'review.html')
        editor = page.locator('.review-editor').first
        editor.locator('summary').click()
        editor.locator('[name=summary]').fill('Check the parish entry')
        editor.locator('[name=source]').fill('Fictional book, folio 8')
        editor.locator('[name=confidence]').select_option('Possible')
        editor.get_by_role('button', name='Stage decision').click()
        page.reload()
        self.assertIn('1 staged decision', page.locator('.review-actions').inner_text())
        editor.locator('summary').click()
        self.assertEqual('Fictional book, folio 8', editor.locator('[name=source]').input_value())
        editor.get_by_role('button', name='Remove decision').click()
        self.assertTrue(page.locator('.review-actions button').is_disabled())

    def test_study_map_zooms_and_expands_without_losing_the_selected_location(self):
        page = self.page
        studies = (self.root / 'nested' / 'studies').glob('s-*.html')
        route = next(p.name for p in studies if 'data-members="0' in p.read_text())
        page.goto(self.base + 'studies/' + route)
        page.get_by_role('button', name='Zoom study map in').click()
        self.assertEqual('150%', page.locator('.study-map-controls output').inner_text())
        page.get_by_role('button', name='Enlarge map').click()
        dialog = page.locator('dialog.study-map-dialog')
        mark = dialog.locator('circle[data-members^="0"]').first
        title = mark.get_attribute('aria-label')
        mark.press("Enter")
        self.assertEqual(title, dialog.locator('.study-map-selection > a').inner_text())
        dialog.locator('.study-map-selection > button').click()
        self.assertIn('../people/p-', dialog.locator('li a').first.get_attribute('href'))
        page.keyboard.press("Escape")
        page.locator('.study-locator .study-map-frame').wait_for()
        self.assertEqual(title, page.locator('.study-map-selection > a').inner_text())
        page.locator('.study-map-controls').get_by_role('button', name='Fit', exact=True).click()
        self.assertEqual('100%', page.locator('.study-map-controls output').inner_text())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_study_assessment_opens_the_link_and_a_question_round_trips_through_feedback(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        study = next(p.name for p in (self.root / 'nested' / 'studies').glob('s-*.html')
                     if 'class="groups-chart"' in p.read_text())
        url = self.base + 'studies/' + study
        page.goto(url + '#study-ladder')
        page.locator('#study-ladder a[href="#study-link-2"]').click()
        self.assertTrue(page.locator('.groups-text').evaluate('el=>el.open'))
        self.assertIn('A shared surname only.', page.locator('#study-link-2:target').inner_text())
        page.goto(url + '#study-gaps')
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        gap = page.locator('#research-gap-1')
        question = gap.locator('h3 a').inner_text()
        gap.get_by_role('link', name='Have a record for this question?').click()
        page.wait_for_url('**/corrections.html?*')
        outline = page.locator('#feedback-template').input_value()
        self.assertIn('Research question · ' + question, outline)
        self.assertIn(study + '#research-gap-1', outline)
        page.get_by_role('link', name='Open the original page').click()
        page.wait_for_url(url + '#research-gap-1')
        self.assertTrue(gap.evaluate('el=>el.matches(":target") && el.getBoundingClientRect().top<innerHeight'))

    def test_study_filters_restore_people_events_and_places_independently(self):
        page = self.page
        studies = (self.root / 'nested' / 'studies').glob('s-*.html')
        route = next(p.name for p in studies if 'data-study-profile="person:01' in p.read_text())
        page.goto(self.base + 'studies/' + route)
        members = page.locator('.study-links input[type=search]')
        members.fill("person:01")
        self.assertEqual(1, page.locator('[data-study-profile]:visible').count())
        page.locator('#study-timeline summary').click()
        events = page.locator('#study-timeline input')
        events.fill("No such event")
        self.assertEqual(0, page.locator('#study-timeline li:visible').count())
        page.locator('#study-locations summary').click()
        places = page.locator('#study-locations input')
        places.fill("Lanternford")
        page.reload()
        self.assertEqual("person:01", members.input_value())
        self.assertEqual("No such event", events.input_value())
        self.assertTrue(events.is_visible())
        self.assertEqual("Lanternford", places.input_value())
        page.locator('#study-locations li:visible').first.wait_for()
        page.locator('#study-timeline .study-search button').click()
        page.locator('#study-timeline li:visible').first.wait_for()
        self.assertNotIn('dates=', page.url)
        self.assertIn('locations=Lanternford', page.url)
        self.assertEqual(1, page.locator('[data-study-profile]:visible').count())

    def test_collection_bookmarks_reopen_the_group_and_clear_on_filtering(self):
        page = self.page
        for path, prefix in [('library.html', '#collection-'), ('../reading/transcriptions.html', '#court-')]:
            with self.subTest(path=path):
                url = urljoin(self.base, path)
                page.goto(url)
                bookmark = page.locator('.collection-permalink').last.get_attribute('href')
                self.assertTrue(bookmark.startswith(prefix))
                page.goto(url + '?q=missing&display=list&page=99' + bookmark)
                page.locator('.reader-list ' + bookmark).wait_for()
                self.assertTrue(page.url.endswith(bookmark))
                search = page.locator('.reader-filters input[name=q]')
                self.assertEqual('', search.input_value())
                search.fill('new search')
                self.assertNotIn('#', page.url)
                self.assertIn('q=new+search', page.url)

    def test_study_collections_open_a_filtered_list_and_navigable_reading(self):
        page = self.page
        page.goto(self.base + 'library.html')
        search = page.get_by_role('searchbox', name='Search studies')
        filters = page.locator('.library-refine')
        self.assertTrue(search.is_visible())
        self.assertTrue(filters.is_hidden())
        search.fill('Lanternford')
        self.assertTrue(filters.is_visible())
        self.assertIn('q=Lanternford', page.url)
        page.get_by_role('button', name='Reset', exact=True).click()
        self.assertTrue(filters.is_visible())
        self.assertEqual('', search.input_value())
        page.get_by_role('button', name='Collections', exact=True).click()
        self.assertTrue(filters.is_hidden())
        topic = page.locator('.library-topics a').first
        label = topic.get_attribute('data-topic')
        topic.click()
        page.reload()
        self.assertEqual(label, page.locator('select[name=kind]').input_value())
        self.assertEqual(label, page.locator('#research-studies').inner_text())
        self.assertEqual('true', page.get_by_role('button', name='Study list').get_attribute('aria-pressed'))
        page.get_by_role('button', name='Collections', exact=True).click()
        self.assertEqual('', page.locator('select[name=kind]').input_value())
        page.locator('.collection-body button').first.click()
        page.locator('.reader-list h2 a').first.click()
        contents = page.get_by_role('navigation', name='Study contents')
        target = contents.get_by_role('link', name='Current conclusion')
        if not contents.locator('details').evaluate('el => el.open'):
            contents.locator('summary').click()
        section = target.get_attribute('href')
        target.click()
        self.assertTrue(page.url.endswith(section))
        self.assertEqual('Current conclusion', page.locator(section).inner_text())

    def test_site_search_finds_a_study_and_a_place_by_keyboard(self):
        self.page.goto(self.base + 'index.html')
        # Loaded on first use, not with the page.
        self.assertFalse(self.page.evaluate('"GENEALOGY_SEARCH_INDEX" in window'))
        box = self.search_box()
        panel = self.page.locator('.site-search-panel')
        self.assertEqual('polite', panel.locator('.site-search-count').get_attribute('aria-live'))
        self.assertEqual('site-search-results', box.get_attribute('aria-controls'))
        self.assertTrue(panel.locator('#site-search-results').is_hidden())
        box.fill('Lanternford')
        self.page.locator('.site-search-results:not([hidden])').wait_for()
        self.assertTrue(self.page.evaluate('Array.isArray(window.GENEALOGY_SEARCH_INDEX)'))
        groups = self.page.locator('.site-search-kind').all_text_contents()
        for kind in ('Places', 'Studies', 'Sources'):
            self.assertIn(kind, groups)
        self.assertEqual('Places', groups[0])  # a title starting with the query comes first
        self.assertRegex(self.page.locator('.site-search-count').inner_text(), r'^\d+ match')
        self.assertEqual('polite', self.page.locator('.site-search-count').get_attribute('aria-live'))
        self.page.locator('.site-search-group a', has_text='Two households, one family').click()
        self.page.wait_for_url('**/studies/s-*.html')
        # From a page one folder down, links still resolve from the site root.
        box = self.search_box()
        box.fill('willowmere')
        first = self.search_links().first
        first.wait_for()
        self.assertEqual('Willowmere (fictional)', first.locator('.site-search-title').inner_text())
        self.assertEqual('Places', self.page.locator('.site-search-kind').first.text_content())
        box.press('ArrowDown')
        self.assertTrue(first.evaluate('a => a === document.activeElement'))
        self.page.keyboard.press('ArrowDown')
        self.assertTrue(self.search_links().nth(1).evaluate('a => a === document.activeElement'))
        self.page.keyboard.press('ArrowUp')
        self.page.keyboard.press('ArrowUp')
        self.assertTrue(box.evaluate('i => i === document.activeElement'))
        box.press('Escape')
        self.assertTrue(self.page.locator('.site-search-results').is_hidden())
        self.assertEqual('willowmere', box.input_value())
        box.fill('')
        box.fill('willowmere')
        self.search_links().first.wait_for()
        box.press('ArrowDown')
        self.page.keyboard.press('Enter')
        self.page.wait_for_url('**/places/pl-*.html')  # a place with events has a page of its own
        self.assertIn('Willowmere', self.page.locator('h1').inner_text())

    def test_site_search_enter_opens_the_best_match_offline_and_on_a_phone(self):
        site = self.root / 'nested'
        self.page.set_viewport_size({'width': 390, 'height': 900})
        self.page.goto(next((site / 'people').glob('p-*.html')).as_uri())
        box = self.search_box()
        self.assertTrue(box.is_visible())  # outside the folded menu
        box.fill('Iona Hayle')
        self.search_links().first.wait_for()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 391)
        self.assertEqual(['People'], self.page.locator('.site-search-kind').all_text_contents())
        more = self.page.locator('.site-search-more a')
        self.assertEqual('catalogue.html?q=Iona%20Hayle', more.get_attribute('href').split('/')[-1])
        box.press('Enter')
        self.page.wait_for_url('**/people/p-*.html')
        self.assertEqual('Iona Hayle', self.page.locator('h1').inner_text())
        # No match: Enter searches the catalogue instead.
        box = self.search_box()
        box.fill('no-such-synthetic-record')
        self.page.locator('.site-search-count', has_text='No titles match').wait_for()
        box.press('Enter')
        self.page.wait_for_url(lambda url: url.endswith('/catalogue.html?q=no-such-synthetic-record'))
        nojs = self.browser.new_context(java_script_enabled=False)
        try:
            page = nojs.new_page()
            page.goto(self.base + 'studies.html')
            page.get_by_label('Search the site').fill('Alder')
            page.get_by_label('Search the site').press('Enter')
            page.wait_for_url(lambda url: url.endswith('/catalogue.html?q=Alder'))
            self.assertEqual(43, page.locator('[data-person-id]').count())  # the full catalogue, still readable
        finally:
            nojs.close()

    def test_search_for_a_former_id_opens_the_current_family_not_a_namesake(self):
        from test_former_ids import assessed_case, config, page

        build_site(assessed_case(), config(), self.root / 'merged', directory_urls=True)
        base = urljoin(self.base, '../merged/')
        self.page.goto(base + 'index.html')
        box = self.search_box()
        box.fill('FABLE-OLD-1')
        matches = self.page.locator('.site-search-group a')
        matches.first.wait_for()
        self.assertEqual(1, matches.count())
        self.assertIn('Ada Fable', matches.first.inner_text())
        box.press('Enter')
        self.page.wait_for_url(base + page('p0001'))
        family = self.page.locator('#family-question')
        self.assertIn('Tobin Fable', family.inner_text())
        self.assertIn('Probable', family.inner_text())

    def test_empty_category_can_search_every_section_without_retyping(self):
        self.page.goto(self.base + 'index.html')
        self.page.keyboard.press('ControlOrMeta+k')
        self.page.locator('.search-scopes').get_by_role('button', name='Places').click()
        box = self.search_box()
        self.assertTrue(box.evaluate('input => input === document.activeElement'))
        box.fill('Iona Hayle')
        tips = self.page.locator('.search-tips')
        tips.wait_for()
        self.assertIn('another spelling', tips.inner_text())
        tips.get_by_role('button', name='Search all sections').click()
        self.page.locator('.site-search-group a', has_text='Iona Hayle').first.wait_for()
        self.assertEqual('Iona Hayle', box.input_value())
        self.assertTrue(tips.is_hidden())
        self.assertTrue(box.evaluate('input => input === document.activeElement'))

    def test_site_search_on_a_large_site(self):
        large = self.base.replace('/nested/', '/large/')
        self.page.goto(large + 'catalogue.html')
        box = self.search_box()
        box.fill('fable')
        self.search_links().first.wait_for()
        self.assertEqual(12 + 1, self.search_links().count())  # the mixed preview, then the catalogue link
        groups = self.page.locator('.site-search-kind').all_text_contents()
        self.assertIn('People', groups)
        self.assertIn('Places', groups)  # Matching Fableland places must survive the many Fable names.
        count = self.page.locator('.site-search-count').inner_text()
        self.assertRegex(count, r'^The best 12 of [\d,\s]+ matches$')
        self.assertGreaterEqual(int(''.join(c for c in count.split(' of ')[1] if c.isdigit())), self.large_people)
        scopes = self.page.locator('.search-scopes')
        scopes.get_by_role('button', name='People').click()
        pages = self.page.get_by_role('navigation', name='Search result pages')
        pages.wait_for()
        results = self.page.locator('.site-search-group a')
        self.assertEqual(35, results.count())
        first = results.first.get_attribute('href')
        self.assertTrue(pages.get_by_role('button', name='Previous').is_disabled())
        pages.get_by_role('button', name='Next').click()
        self.page.locator('.site-search-count', has_text='36–70 of').wait_for()
        self.assertNotEqual(first, results.first.get_attribute('href'))
        pages.get_by_role('button', name='Previous').click()
        self.page.locator('.site-search-count', has_text='1–35 of').wait_for()
        self.assertEqual(first, results.first.get_attribute('href'))
        scopes.get_by_role('button', name='All', exact=True).click()
        box.fill('study of person 0042')
        study = self.page.locator('.site-search-group a', has_text='Study of person 0042')
        study.wait_for()
        self.assertEqual('Studies', self.page.locator('.site-search-kind').first.text_content())
        study.click()
        self.page.wait_for_url('**/studies/s-*.html')
        box = self.search_box()
        box.fill('town 0007')
        place = self.search_links().first
        place.wait_for()
        self.assertEqual(('Town 0007', 'Shire 0, Inventia'), (place.locator('.site-search-title').inner_text(), place.locator('.site-search-line').inner_text()))
        box.press('ArrowDown')
        self.page.keyboard.press('Enter')
        self.page.wait_for_url('**/places/pl-*.html')
        self.assertEqual('Town 0007, Shire 0, Inventia', self.page.locator('h1').inner_text())

    @unittest.skipUnless(os.environ.get('GENEALOGY_AXE_PATH'), 'set GENEALOGY_AXE_PATH to an axe-core axe.min.js')
    def test_site_search_results_pass_axe(self):
        axe = Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8')
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for site, route, query in (('nested', 'index.html', 'Lanternford'), ('nested', 'sources.html', 'willow'), ('large', 'tree.html', 'fable')):
                with self.subTest(width=width, route=route):
                    self.page.goto(self.base.replace('/nested/', f'/{site}/') + route, wait_until='networkidle')
                    self.search_box().fill(query)
                    self.search_links().first.wait_for()
                    self.page.keyboard.press('ArrowDown')
                    self.page.add_script_tag(content=axe)
                    violations = self.page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations)

    def axe_violations(self):
        self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
        return self.page.evaluate(
            "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
            "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
            ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")

    def test_person_pickers_find_people_by_typing_on_small_and_large_sites(self):
        page, axe = self.page, bool(os.environ.get('GENEALOGY_AXE_PATH'))
        first = page.get_by_role('combobox', name='Find the first person')
        second = page.get_by_role('combobox', name='Find the second person')
        options = page.locator('[role=listbox]:visible').get_by_role('option')  # a menu's own options are options too
        # The tree's search box is its one control, as are the compare and connections forms' (their menus stay in
        # the form out of sight, so it submits ?a=&b=). Typing and a click choose a person.
        page.goto(self.base + 'tree.html')
        self.assertFalse(page.locator('#tree-root').is_visible())
        self.assertEqual('Search within the family tree', page.locator('.tree-toolbar [role=combobox]').get_attribute('placeholder'))
        page.goto(self.base + 'compare.html')
        self.assertFalse(page.locator('[data-compare-a]').is_visible())
        self.assertEqual(1, page.locator('form[data-person-form] select[name=a][data-compare-a]').count())
        self.assertEqual(0, page.locator('details.picker-menu').count())
        first.fill('ada ald')
        self.assertEqual('true', first.get_attribute('aria-expanded'))
        self.assertEqual(['Ada Alder'], [t.split('\n')[0] for t in options.all_inner_texts()])
        self.assertIn('b. 1754', options.first.inner_text())  # name and lifespan
        if axe:
            self.assertEqual([], self.axe_violations(), 'open listbox')
        options.first.click()
        self.assertEqual('person:01', page.locator('[data-compare-a]').input_value())
        self.assertEqual('false', first.get_attribute('aria-expanded'))
        self.assertEqual('Ada Alder', first.input_value())
        self.assertIn('Choose two people', page.locator('#compare-result').inner_text())
        # Keyboard only: Tab past the swap button, type, arrows move the active option, Escape closes, Enter chooses.
        first.focus()
        page.keyboard.press('Tab')
        page.keyboard.press('Tab')
        self.assertTrue(page.evaluate("document.activeElement.matches('[role=combobox][aria-controls]')"))
        page.keyboard.type('alder')
        count = options.count()
        self.assertGreater(count, 1)
        active = lambda: page.evaluate("document.getElementById(document.activeElement.getAttribute('aria-activedescendant'))?.textContent")
        self.assertTrue(active().startswith('Ada Alder'))
        page.keyboard.press('ArrowDown')
        self.assertTrue(active().startswith('Bram Alder'))
        self.assertEqual(1, page.locator('[role=listbox]:visible [aria-selected=true]').count())
        page.keyboard.press('ArrowUp')
        page.keyboard.press('ArrowUp')  # wraps to the last match
        self.assertEqual(f'{page.locator("[role=listbox]:visible").get_attribute("id")}-{count - 1}',
                         second.get_attribute('aria-activedescendant'))
        page.keyboard.press('Escape')
        self.assertEqual('false', second.get_attribute('aria-expanded'))
        self.assertIsNone(second.get_attribute('aria-activedescendant'))
        self.assertEqual('', page.locator('[data-compare-b]').input_value())
        page.keyboard.press('ArrowDown')  # reopens on the first match
        page.keyboard.press('ArrowDown')
        page.keyboard.press('Enter')
        self.assertEqual('person:02', page.locator('[data-compare-b]').input_value())
        self.assertIn('Bram Alder', page.locator('#compare-result').inner_text())
        self.assertEqual(2, page.locator('#compare-result .comparison .card').count())
        # Choosing from the menu updates the box; a grouped spelling finds the whole surname group.
        page.locator('[data-compare-b]').select_option('person:43', force=True)
        self.assertEqual('Iona Hayle', second.input_value())
        second.fill('iona hale')
        self.assertEqual(['Iona Hayle'], [t.split('\n')[0] for t in options.all_inner_texts()])
        second.fill('hayle')
        self.assertGreater(options.count(), 1)
        second.fill('person:02')  # the ID
        self.assertEqual(['Bram Alder'], [t.split('\n')[0] for t in options.all_inner_texts()])
        second.fill('no-such-synthetic-person')
        self.assertEqual('false', second.get_attribute('aria-expanded'))
        self.assertIn('No public person matches', page.locator('.picker-status').nth(1).inner_text())
        page.goto(self.base + 'connections.html')
        first.fill('ada alder')
        page.keyboard.press('Enter')
        second.fill('bram')
        options.first.click()
        self.assertTrue(page.locator('#connection-result .connection-path').is_visible())
        # The tree: a choice redraws it, and a person chosen in the drawing fills the box.
        page.goto(self.base + 'tree.html?person=person%3A02')
        tree_box = page.get_by_role('combobox', name='Find a person to explore from')
        self.assertEqual('Bram Alder', tree_box.input_value())
        tree_box.fill('ada alder')
        page.keyboard.press('Enter')
        self.assertEqual('person:01', page.locator('#tree-root').input_value())
        self.assertEqual('Family connections around Ada Alder', page.locator('#tree-output svg').get_attribute('aria-label'))
        relative = page.locator('#tree-output .tree-node:not(.focus)').first
        chosen = relative.get_attribute('aria-label').removeprefix('Focus on ')
        relative.click()
        self.assertEqual(chosen, tree_box.input_value())
        # A large site's form keeps its menus out of sight too; matches stop at twelve.
        large = self.base.replace('/nested/', '/large/')
        for width in (1440, 390):
            page.set_viewport_size({'width': width, 'height': 900})
            page.goto(large + 'compare.html', wait_until='networkidle')
            self.assertEqual(0, page.locator('details.picker-menu').count())
            self.assertFalse(page.locator('[data-compare-a]').is_visible())
            first.fill('person 01')
            self.assertEqual(12, options.count())
            self.assertIn('the first 12 shown', page.locator('.picker-status').first.inner_text())
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width + 1)
            if axe:
                self.assertEqual([], self.axe_violations(), f'large compare, open listbox, {width}')
            page.keyboard.press('Enter')
            self.assertEqual('p0001', page.locator('[data-compare-a]').input_value())
            second.fill('person 0002 fable')
            options.first.click()
            self.assertIn('Person 0002 Fable', page.locator('#compare-result').inner_text())
            self.assertEqual('p0001', page.locator('[data-compare-a]').input_value())
            # The tree's search box stands alone on a large site too: its menu stays out of sight.
            page.goto(large + 'tree.html', wait_until='networkidle')
            self.assertEqual(0, page.locator('details.picker-menu').count())
            self.assertFalse(page.locator('#tree-root').is_visible())
            if axe:
                self.assertEqual([], self.axe_violations(), f'large tree, {width}')
        # With one person given, the box for the other takes focus, since its menu is out of sight.
        page.goto(large + 'connections.html?a=p0001', wait_until='networkidle')
        self.assertEqual('Person 0001 Fable', first.input_value())
        self.assertTrue(page.evaluate("document.activeElement.matches('[role=combobox]')"))
        page.keyboard.type('p0003')
        page.keyboard.press('Enter')
        self.assertIn('Person 0003 Fable', page.locator('#connection-result').inner_text())
        page.goto(large + 'tree.html', wait_until='networkidle')
        # The atlas, the default view, has its own search in place of the tree's box; its choice is the tree's too.
        page.get_by_role('searchbox', name='Search within the family tree').fill('person 0007')
        page.keyboard.press('Enter')
        self.assertEqual('p0007', page.locator('#tree-root').input_value())
        self.assertIn('Person 0007 Fable', page.locator('[data-atlas-panel]').inner_text())
        if axe:
            self.assertEqual([], self.axe_violations(), 'large tree')
        # Any listed spelling of a surname finds the group's people.
        page.goto(self.base.replace('/nested/', '/large-variants/') + 'compare.html', wait_until='networkidle')
        first.fill('fabel 0003')
        self.assertEqual(['Person 0003 Fable'], [t.split('\n')[0] for t in options.all_inner_texts()])
        first.fill('odo fable')
        self.assertEqual(['Odo Fabel'], [t.split('\n')[0] for t in options.all_inner_texts()])

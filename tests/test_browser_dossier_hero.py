"""Opt-in browser contract: the dossier hero sits beside its latest finding on wide screens and stacks on phones."""
from __future__ import annotations

from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest

from genealogy.config import ProjectConfig
from genealogy.models import ExternalIdentifier
from genealogy.site import build_site
from test_browser_site import QuietHandler  # tests/ is on the path under unittest discovery
from test_dossier_hero import hero_case, topics_case


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class BrowserDossierHeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        config = ProjectConfig(name='Fictional heroes', raw={'site': {'contact_email': 'corrections@example.invalid'}})
        config.validate()
        case = hero_case()
        ada = next(person for person in case.records("Person") if person.id == "ada")
        ada.external_ids.extend([ExternalIdentifier("wikitree", "Fable_Test-42"),
                                 ExternalIdentifier("familysearch", "9ABC-DEF")])
        for link in case.records('Relationship'):
            if link.id in ('r-tobin', 'r-corin'):
                link.kind = 'father'
                link.rationale = 'The register names him. See the full entry.'
        paths = build_site(case, config, cls.root, directory_urls=True)
        cls.ada = next(key for key, path in paths.items() if key.startswith('people/') and 'data-person-id="ada"' in path.read_text())
        cls.quill = next(key for key, path in paths.items() if key.startswith('people/p-') and 'data-person-id="quill"' in path.read_text())
        from test_study_page import study_case
        areas = build_site(study_case(), config, cls.root / 'areas', directory_urls=True)
        cls.areas = {kind: 'areas/' + next(key for key, path in areas.items() if key.startswith('studies/s-')
                                          and f'id="{kind}-study"' in path.read_text()) for kind in ('county', 'place')}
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

    def open(self, width, javascript=True):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, java_script_enabled=javascript)
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.base + self.ada, wait_until='networkidle')
        return page

    def test_topic_index_reveals_a_long_finding_on_a_phone_and_restores_its_bookmark(self):
        paths = build_site(topics_case(), ProjectConfig(), self.root / 'topics', directory_urls=True)
        profile = next(key for key, path in paths.items()
                       if key.startswith("people/p-") and 'data-person-id="ada"' in path.read_text())
        page = self.open(390)
        page.goto(self.base + 'topics/' + profile + '#research')
        nav = page.get_by_role('navigation', name='Research topics')
        self.assertEqual(5, nav.locator('a').count())
        link = nav.get_by_role('link', name='The <workshop> appears on the return.')
        note = page.locator(link.get_attribute("href"))
        self.assertFalse(note.evaluate("el=>el.open"))
        link.click()
        body = note.locator('.finding-body')
        body.wait_for()
        self.assertIn('The return does not say', body.inner_text())
        self.assertTrue(body.locator('.finding-records a').first.is_visible())
        page.reload()
        body.wait_for()
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        note.locator('summary').click()
        self.assertFalse(body.is_visible())
        link.click()
        body.wait_for()
        self.assertNotIn('PRIVATE-TOPIC', page.content())

    def test_region_map_opens_and_bookmarks_its_local_research(self):
        page = self.open(390)
        page.goto(self.base + 'branches.html')
        region = page.locator('.family-regions li').first
        # A study link in the same card must not cover the region link.
        region.locator('p a').first.click(trial=True)
        region.locator('h3 a').click()
        self.assertTrue(page.locator('.family-map-key .meta', has_text='No map coordinates').first.is_visible())
        page.locator('.family-map-key button').first.click()
        guide = page.locator('.place-inspector a[href^="#study-area-"]')
        fragment = guide.get_attribute('href')
        guide.click()
        page.wait_for_url('**' + fragment)
        page.reload()
        area = page.locator(fragment)
        area.locator('a', has_text='Explore this place').wait_for()
        self.assertTrue(area.evaluate('el=>el.open'))
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        area.locator('a', has_text='Explore this place').click()
        self.assertTrue(page.locator('.place-totals').is_visible())

    def test_numbered_places_match_the_filtered_map_and_return_keyboard_focus(self):
        page = self.open(1440)
        page.goto(self.base + 'areas/branches.html')
        directory = page.locator('.family-map-directory')
        search = page.get_by_role('searchbox', name='Find a study area')
        outline = page.locator('.family-boundary path')
        box = outline.bounding_box()
        outline.click(position={'x':box['width'] * .18, 'y':box['height'] * .3})
        self.assertIn('Quayside', directory.locator('.place-inspector h3').inner_text())
        self.assertTrue(page.locator('.family-boundary.selected').is_visible())
        credit = page.locator('.family-locations .boundary-credit')
        self.assertIn('Quayside & district', credit.inner_text())
        search.fill('Millbrook')
        self.assertEqual(0, outline.count())
        self.assertTrue(credit.is_hidden())
        self.assertEqual(1, directory.locator('.family-map-key button').count())
        self.assertEqual('1', page.locator('.map-marker:visible .area-map-rank').text_content())
        place = directory.locator('.family-map-key button')
        place.press('Enter')
        self.assertIn('Millbrook', directory.locator('.place-inspector h3').inner_text())
        self.assertEqual('true', place.get_attribute('aria-pressed'))
        directory.get_by_role('button', name='Close place').click()
        self.assertTrue(place.evaluate('el=>el===document.activeElement'))
        page.get_by_role('button', name='Reset map', exact=True).click()
        self.assertGreater(directory.locator('.family-map-key button').count(), 1)
        page.set_viewport_size({'width':390, 'height':844})
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),391)

        search.fill('Quayside')
        directory.locator('.family-map-key button').click()
        directory.locator('.place-inspector h3 a').click()
        page.locator('path.place-boundary').wait_for()
        self.assertIn('Quayside & district', page.locator('.boundary-credit').inner_text())
        svg = page.locator('svg.place-map')
        initial = svg.get_attribute('viewBox')
        radius = float(svg.locator('circle').first.get_attribute('r'))
        page.locator('.locator-tools [aria-label="Zoom in"]').click()
        self.assertAlmostEqual(radius / 2, float(svg.locator('circle').first.get_attribute('r')), places=5)
        page.locator('.locator-tools [aria-label="Fit all places"]').click()
        self.assertEqual(initial, svg.get_attribute('viewBox'))
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_county_chapters_and_place_study_filters_follow_public_people(self):
        page = self.open(1440)
        page.goto(self.base + self.areas['county'])
        bar = page.locator('.selected-person')
        self.assertIn('Across the county', bar.inner_text())
        self.assertLess(bar.bounding_box()['height'], 65)
        self.assertEqual(0, page.locator('.study-locator .locator-tools').count())
        self.assertGreater(page.locator('.county-map-label:visible').count(), 0)
        svg = page.locator('.study-locator svg')
        area = svg.locator('path[data-boundary]')
        rect = area.bounding_box()
        area.click(position={'x': rect['width'] * .18, 'y': rect['height'] * .3})
        self.assertIn('Quayside', page.locator('.study-map-selection > a').inner_text())
        self.assertIn('2 matching profiles', page.locator('.study-map-selection > button').inner_text())
        self.assertTrue(area.evaluate("el=>el.classList.contains('selected')"))
        page.locator('.study-locator .study-map-frame select').select_option('')
        self.assertFalse(area.evaluate("el=>el.classList.contains('selected')"))
        width = svg.evaluate('el=>el.viewBox.baseVal.width')
        svg.press('=')
        self.assertAlmostEqual(width / 1.5, svg.evaluate('el=>el.viewBox.baseVal.width'), places=4)
        svg.press('Home')
        self.assertAlmostEqual(width, svg.evaluate('el=>el.viewBox.baseVal.width'), places=4)
        self.assertEqual(['At the mill', 'At the quay'], page.locator('.county-chapters a').all_inner_texts())
        page.locator('.county-chapters a').last.click()
        self.assertIn('#study-body-section-at-the-quay', page.url)
        page.goto(self.base + self.areas['county'] + '#chapter-0')
        page.wait_for_function("() => document.getElementById('study-body-section-at-the-mill').getBoundingClientRect().top < 100")
        events = page.get_by_role('link', name='Dated events', exact=True)
        events.click()
        timeline = page.locator('#study-timeline')
        self.assertTrue(timeline.evaluate('el=>el.open'))
        timeline.locator('summary').first.click()
        self.assertFalse(timeline.evaluate('el=>el.open'))
        events.click()
        self.assertTrue(timeline.evaluate('el=>el.open'))
        bar.get_by_role('link', name='Life events').click()
        count = page.locator('[data-directory] > .reader-count')
        self.assertIn('3 of 5', count.inner_text())
        self.assertIn('studyGroup=s-', page.url)
        bar.get_by_role('link', name='Map', exact=True).click()
        self.assertIn('Across the county', bar.inner_text())
        bar.get_by_role('link', name='Overview').click()
        self.assertIn(self.areas['county'], page.url)
        page.set_viewport_size({'width':390,'height':844})
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),391)
        page.goto(self.base + self.areas['place'])
        self.assertIn('The Fable marriage', bar.inner_text())
        self.assertTrue(bar.locator('.selection-help').is_visible())
        self.assertTrue(page.locator('#place-study a[href="../evidence.html#study-scale"]').is_visible())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),391)
        bar.get_by_role('link', name='Life events').click()
        self.assertIn('4 of 5', count.inner_text())
        bar.get_by_role('link', name='Clear selection').click()
        self.assertNotIn('studyGroup=', page.url)
        self.assertIn('5 of 5', count.inner_text())

    def test_hero_layout_wide_and_stacked(self):
        for width in (1280, 390):
            with self.subTest(width=width):
                page = self.open(width)
                main, aside = page.locator('.dossier-hero-main').bounding_box(), page.locator('.dossier-hero .latest-finding').bounding_box()
                if width > 640:
                    self.assertGreaterEqual(aside['x'], main['x'] + main['width'] - 1)  # beside the main column
                    self.assertLess(abs(aside['y'] - main['y']), 40)
                else:
                    self.assertGreaterEqual(aside['y'], main['y'] + main['height'] - 1)  # stacked below it
                self.assertEqual('Invented Parish', page.locator('.profile-locality a').inner_text())
                self.assertEqual('#archive-tools', page.locator('.profile-guide a').last.get_attribute('href'))
                self.assertTrue(page.locator('.dossier-side .dossier-actions').is_visible())
                shortcuts = page.locator('.dossier-actions .external-profile')
                self.assertEqual(["View on WikiTree", "View on FamilySearch"], shortcuts.all_text_contents())
                self.assertEqual("https://www.familysearch.org/tree/person/details/9ABC-DEF",
                                 shortcuts.last.get_attribute('href'))
                vitals = page.locator('#overview .dossier-facts dt')
                self.assertEqual(['Birth', 'Death', 'Locality', 'Last research entry'], vitals.all_text_contents())
                self.assertTrue(page.locator('#overview .dossier-facts dd a').first.is_visible())
                self.assertFalse(page.locator('details#archive-tools').evaluate('el => el.open'))
                # The save control joins the other actions rather than trailing the page.
                self.assertEqual(1, page.locator('.dossier-actions button[aria-pressed]').count())
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width + 1)
                if os.environ.get('GENEALOGY_AXE_PATH'):
                    page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
                    violations = page.evaluate(
                        "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                        ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
                    self.assertEqual([], violations, width)

    def test_father_question_uses_current_public_links_and_returns_from_the_selected_study(self):
        page = self.open(1280)
        question = page.locator('#family-question')
        self.assertIn('Who was Ada Fable’s father?', question.inner_text())
        self.assertIn('Tobin Fable · Documented', question.inner_text())
        self.assertIn('The register names him.', question.inner_text())
        self.assertNotIn('See the full entry.', question.inner_text())
        self.assertNotIn('Corin Vale', question.inner_text())
        question.get_by_role('link', name='Read the evidence').click()
        self.assertIn('#family-heading', page.url)
        self.assertIn('See the full entry.', page.locator('#family').inner_text())
        question.get_by_role('link', name='A fictional study of Ada').click()
        page.locator('.study-origin').wait_for()
        self.assertIn('Ada Fable', page.locator('.study-origin').inner_text())
        page.get_by_role('link', name='Back to Ada Fable').click()
        question.get_by_role('link', name='Find records for Ada Fable').click()
        self.assertIn('person=ada', page.url)
        page.get_by_role('link', name='Back to biography').click()
        self.assertTrue(question.is_visible())
        page.goto(self.base + self.quill)
        self.assertIn('No father is named', question.inner_text())

    def test_family_tables_preserve_evidence_and_collapse_on_a_phone(self):
        page = self.open(1280)
        group = page.locator('.family-summary .relation-group').filter(has_text='Tobin Fable').first
        table = group.get_by_role('table')
        self.assertEqual(['Person and dates', 'Relationship', 'Current assessment', 'Why this relationship is shown'],
                         table.get_by_role('columnheader').all_text_contents())
        self.assertIn('Tobin Fable', table.locator('td:first-child a').first.inner_text())
        self.assertTrue(table.locator('td:nth-child(3) a.evidence-badge').first.is_visible())
        self.assertNotIn('Corin Vale', table.inner_text())
        rejected = page.locator('.family-summary .rejected-links')
        self.assertIn('Corin Vale', rejected.get_by_role('table').inner_text())
        self.assertIn('Assessed evidence contradicts', rejected.inner_text())
        page.set_viewport_size({'width': 390, 'height': 844})
        group.locator('summary').first.click()
        self.assertFalse(table.is_visible())
        group.locator('summary').first.click()
        self.assertTrue(table.is_visible())
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_compare_entries_keep_the_selected_pair_and_their_published_networks(self):
        page = self.open(390)
        page.goto(self.base + 'compare/advanced.html?a=ada&b=quill')
        page.locator('.comparison-common').wait_for()
        self.assertEqual(2, page.locator('.comparison-common a[href$=".network.json"]').count())
        self.assertIn('Shared places', page.locator('.comparison-common').inner_text())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        page.get_by_role('button', name='Swap the two people').click()
        page.locator('.comparison-edition a').click()
        page.locator('.comparison .card').first.wait_for()
        self.assertIn('edition=shared', page.url)
        self.assertEqual('quill', page.locator('[data-compare-a]').input_value())
        self.assertEqual('ada', page.locator('[data-compare-b]').input_value())
        self.assertTrue(page.locator('.comparison-note').is_visible())
        self.assertEqual(0, page.locator('.comparison-edition').count())
        page.locator('.pair-tools a[href*="edition=advanced"]').click()
        page.locator('.comparison-edition').wait_for()
        self.assertEqual('quill', page.locator('[data-compare-a]').input_value())
        self.assertEqual('ada', page.locator('[data-compare-b]').input_value())

    def test_legacy_family_and_research_bookmarks_select_the_current_sections(self):
        page = self.open(390)
        for previous, current in (('imported-identity', 'family'), ('full-research', 'research-findings'),
                                  ('review-provenance', 'archive-tools')):
            page.evaluate('hash => location.hash = hash', previous)
            page.locator(f'a[href="#{current}"][aria-current="location"]').first.wait_for()
        self.assertTrue(page.locator('details#archive-tools').evaluate('el => el.open'))

        page.goto(self.base + self.quill + '#research')
        self.assertFalse(page.locator('#research-findings').count())
        page.locator('.page-sections a[href="#overview"][aria-current="location"]').wait_for()
        page.evaluate("location.hash='research-update'")
        page.locator('#archive-tools[open]').wait_for()

    def test_archive_retains_profile_and_family_downloads_in_the_enhanced_dossier(self):
        page = self.open(390)
        archive = page.locator('#archive-tools')
        archive.locator(':scope > summary').click()
        self.assertEqual(2, archive.locator('.profile-tools a[download]').count())
        self.assertEqual(0, page.locator('script[src*="data/dossiers/"]').count())
        archive.locator('#original-notes > summary').click()
        archive.get_by_text("Ada Fable's father is Tobin Fable.", exact=True).wait_for()
        downloads = archive.locator('#research-data')
        self.assertFalse(downloads.locator('a[download]').first.is_visible())
        downloads.locator('summary').click()
        self.assertTrue(downloads.locator('a[download]').first.is_visible())
        fields = downloads.get_by_role("region", name="Public person fields")
        self.assertIn('"id": "ada"', fields.inner_text())
        self.assertEqual(1, page.locator('script[src*="data/dossiers/"]').count())
        self.assertNotIn('SECRET-', archive.inner_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        archive.get_by_role("link", name="Original research notes").click()
        page.wait_for_url('**/subjects/notes-*.html')
        band = page.locator('.selected-person')
        self.assertIn('Ada Fable', band.inner_text())
        family = band.get_by_role('link', name='Family', exact=True)
        self.assertEqual('../' + self.ada + '#family-heading', family.get_attribute('href'))
        band.get_by_label('People to include').select_option('family')
        self.assertTrue(family.get_attribute('href').endswith('?scope=family#family-heading'))
        clear = band.get_by_role('link', name='Clear selection & show all')
        self.assertEqual('../catalogue.html', clear.get_attribute('href'))
        self.assertIn('scope=family', band.get_by_role('link', name='Records', exact=True).get_attribute('href'))
        notes = page.locator('.reading-disclosure')
        self.assertIn("Ada Fable's father is Tobin Fable.", notes.inner_text())
        self.assertEqual(2, notes.locator('a[download]').count())
        downloads = notes.locator('.archive-section').filter(has_text="Research data and downloads")
        downloads.locator('summary').click()
        self.assertFalse(downloads.locator('a[download]').first.is_visible())
        self.assertIn("Ada Fable's father is Tobin Fable.", notes.inner_text())
        downloads.locator('summary').click()
        self.assertTrue(downloads.locator('a[download]').first.is_visible())
        self.assertNotIn('SECRET-', notes.inner_text())
        page.get_by_role('link', name='Back to biography').click()
        self.assertTrue(page.url.endswith(self.ada))

    def test_connected_groups_open_without_javascript(self):
        page = self.open(1280, javascript=False)
        self.assertEqual(['Family tree', 'Atlas', 'Find a connection', 'Compare', 'Everyone surnamed Fable'],
                         page.locator('.dossier-hero p.explore a').all_inner_texts())
        group = page.locator('details.connected-group', has_text='Places')
        link = group.get_by_role('link', name='Invented Parish')
        self.assertFalse(link.is_visible())
        group.locator('summary').click()
        self.assertTrue(link.is_visible())
        link.click()
        page.wait_for_url('**/places/pl-*.html')
        self.assertEqual('Invented Parish', page.locator('h1').inner_text())


if __name__ == '__main__':
    unittest.main()

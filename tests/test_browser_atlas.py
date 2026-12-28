"""Opt-in browser contract for the whole-tree atlas, the first view of tree.html."""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest

from genealogy.config import ProjectConfig
from genealogy.site import build_site

from test_atlas import SECRET, atlas_case
from test_scale import large_case


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class AtlasBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        build_site(atlas_case(), ProjectConfig(name='Fictional atlas', raw={'site': {'tree_name': 'FableTree'}}), cls.root / 'atlas')
        build_site(large_case(), ProjectConfig(name='Fictional large tree'), cls.root / 'large')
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

    def open(self, address, width=1440, javascript=True):
        self.context = self.browser.new_context(viewport={'width': width, 'height': 1000}, java_script_enabled=javascript)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.on('console', lambda m: self.errors.append(m.text) if m.type in ('warning', 'error') else None)
        self.page.goto(self.base + address, wait_until='networkidle')
        return self.page

    def tearDown(self):
        if hasattr(self, 'context'):
            self.context.close()
        self.assertEqual([], self.errors, 'Browser runtime errors')

    def hash(self):
        return self.page.evaluate('location.hash')

    def axe(self, label):
        if not os.environ.get('GENEALOGY_AXE_PATH'):
            return
        self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
        violations = self.page.evaluate(
            "async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
            "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
            ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')}`)")
        self.assertEqual([], violations, label)

    def test_atlas_is_the_default_view_with_its_controls(self):
        page = self.open('atlas/tree.html')
        self.assertEqual('Whole tree', page.locator('[data-tree-view]').first.inner_text())
        self.assertEqual('true', page.locator('[data-tree-view="atlas"]').get_attribute('aria-pressed'))
        canvas = page.locator('[data-atlas-canvas]')
        self.assertTrue(canvas.is_visible())
        self.assertIn('Atlas of the whole tree: 7 people', canvas.get_attribute('aria-label'))
        self.assertTrue(page.locator('[data-atlas-panel]').is_hidden())
        # The shared zoom row belongs to the other views; the atlas has its own.
        self.assertTrue(page.locator('.tree-controls').is_hidden())
        self.assertEqual('7 people shown of 7 · 1 family group around the edge, and those with no recorded relatives',
                         page.locator('.atlas-count').inner_text())
        # Filters & tools starts folded, as on the Glasgow site, and opens over the drawing.
        self.assertTrue(page.locator('.atlas-quick-time #atlas-from').is_visible())
        self.assertTrue(page.locator('.atlas-quick-time #atlas-born').is_visible())
        tools = page.get_by_role('button', name='Filters & tools')
        self.assertEqual('false', tools.get_attribute('aria-expanded'))
        self.assertTrue(page.locator('.atlas-tools').is_hidden())
        tools.click()
        self.assertEqual('true', tools.get_attribute('aria-expanded'))
        for name in ('Everyone', 'Year', 'Country'):
            self.assertEqual('true', page.get_by_role('button', name=name, exact=True).get_attribute('aria-pressed'))
        self.assertEqual('all years', page.locator('.atlas-years output').inner_text())
        # Colour by family: the key names the surnames; the choice is kept in the address.
        page.get_by_role('button', name='Family', exact=True).click()
        self.assertEqual('true', page.get_by_role('button', name='Family', exact=True).get_attribute('aria-pressed'))
        self.assertEqual(['Fable 5', 'Vale 1', 'Wanderer 1'], page.locator('.atlas-swatches li').all_inner_texts())
        self.assertIn('colour=family', self.hash())
        page.get_by_role('button', name='Evidence', exact=True).click()
        self.assertEqual(['Documented 2', 'Possible 1', 'No recorded parent 4'], page.locator('.atlas-swatches li').all_inner_texts())
        # Grandparents only: Ada and Bram, whose grandson Eli is recorded.
        page.get_by_role('button', name='Grandparents only').click()
        self.assertIn('2 people shown of 7', page.locator('.atlas-count').inner_text())
        page.get_by_role('button', name='Everyone', exact=True).click()
        page.get_by_role('button', name='Generation', exact=True).click()
        self.assertIn('arrange=generation', self.hash())
        # Born by 1826: Eli (1850) and Cora's later cousins drop out.
        page.get_by_label('Born by').evaluate("s => { s.value = '1826'; s.dispatchEvent(new Event('input', {bubbles: true})); }")
        self.assertEqual('1826', page.locator('.atlas-years output').inner_text())
        self.assertIn('5 people shown of 7', page.locator('.atlas-count').inner_text())
        self.assertIn('born=1826', self.hash())
        page.get_by_role('button', name='All', exact=True).click()
        self.assertEqual('all years', page.locator('.atlas-years output').inner_text())
        # Play grows the tree from the earliest decade; Pause stops it.
        play = page.locator('[data-atlas-play]')
        play.click()
        self.assertEqual('true', play.get_attribute('aria-pressed'))
        page.wait_for_timeout(300)
        play.click()
        self.assertEqual('false', play.get_attribute('aria-pressed'))
        self.assertNotEqual('all years', page.locator('.atlas-years output').inner_text())
        # Zoom and fit.
        level = page.locator('[data-atlas-zoom]')
        page.get_by_role('button', name='Zoom in').click()
        self.assertEqual('140%', level.inner_text())
        page.get_by_role('button', name='Move left').click()
        page.get_by_role('button', name='Fit the whole tree').click()
        self.assertEqual('100%', level.inner_text())
        canvas.focus()
        page.keyboard.press('+')
        self.assertEqual('140%', level.inner_text())
        page.keyboard.press('0')
        self.assertEqual('100%', level.inner_text())
        # Filters & tools folds the controls away again.
        tools.click()
        self.assertEqual('false', tools.get_attribute('aria-expanded'))
        self.assertTrue(page.locator('.atlas-tools').is_hidden())
        self.assertNotIn(SECRET, page.content())

    def test_atlas_colours_death_only_regions_and_remembers_the_first_place_view(self):
        from genealogy.models import Event, Person, Place
        sample = atlas_case()
        sample.add_many([Place("origin", "Alder Harbour", region="North Coast"),
                         Place("end", "Fable Mill", region="East Moor"),
                         Event("after", "death", date="1890", date_precision="after", participant_ids=["p0007"]),
                         Event("final", "death", date="1870", place_id="end", participant_ids=["p0001", "p0003"],
                               non_principal_ids=["p0003"])])
        next(row for row in sample.records(Event) if row.id == "p0001-b").place_id = "origin"
        next(row for row in sample.records(Person) if row.id == "p0001").event_ids.append("final")
        build_site(sample, ProjectConfig(name="Journeys"), self.root / "journeys")
        page = self.open("journeys/tree.html")
        mode = page.get_by_role("combobox", name="Colour by")
        key = page.locator(".atlas-swatches")
        self.assertEqual("journeys", mode.input_value())
        self.assertIn("East Moor 0 first · 1 final", key.inner_text())
        self.assertTrue(mode.is_visible())
        self.assertGreaterEqual(mode.bounding_box()["y"], page.locator(".atlas-quick-time").evaluate("el=>el.getBoundingClientRect().bottom"))
        mode.select_option("first")
        self.assertNotIn("East Moor", key.inner_text())
        self.assertIn("split=0", self.hash())
        page.reload(wait_until="networkidle")
        self.assertEqual("first", mode.input_value())
        page.set_viewport_size({"width": 390, "height": 844})
        mode.select_option("journeys")
        page.get_by_role("button", name="How place colours work").click()
        self.assertTrue(page.locator(".atlas-colour-note").is_visible())
        page.keyboard.press("Escape")
        self.assertTrue(page.locator(".atlas-colour-note").is_hidden())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        self.axe("atlas journey colours")
        page.get_by_role("button", name="Filters & tools").click()
        split = page.get_by_role("button", name="Split birth and death colours")
        self.assertEqual("true", split.get_attribute("aria-pressed"))
        split.click()
        self.assertEqual("first", mode.input_value())
        page.goto(self.base + "journeys/advanced-map.html?missingVital=death&group=person")
        page.locator(".individual-table-row").first.wait_for(state="attached")
        names = page.locator(".individual-table-row td:first-child").all_inner_texts()
        self.assertIn("Corin Fable", names)
        self.assertNotIn("Ada Fable", names)
        page.goto(self.base + "journeys/tree.html#view=atlas&person=p0003")
        panel = page.locator("[data-atlas-panel]")
        self.assertEqual("Born 1825 · Death unknown", panel.locator(".lifespan").inner_text())
        self.assertIn("Mention in death record", panel.inner_text())
        page.goto(self.base + "journeys/catalogue.html?date_type=death&year_from=1890&year_to=1890")
        self.assertIn("0 matches of 7 people", page.locator(".result-count").inner_text())
        page.goto(self.base + "journeys/tree.html#view=atlas&person=p0007")
        self.assertIn("after 1890", panel.locator(".lifespan").inner_text())

    def test_exported_atlas_searches_locally_without_the_rest_of_the_archive(self):
        page = self.open('atlas/tree.html')
        page.evaluate("localStorage.setItem('test', 'local-only-review-draft')")
        page.locator('.atlas-export summary').click()
        with page.expect_download() as export:
            page.get_by_role('button', name='Download interactive atlas').click()
        self.assertEqual('family-atlas.html', export.value.suggested_filename)
        download = self.root / 'saved' / 'family-atlas.html'
        export.value.save_as(download)
        self.assertNotIn('local-only-review-draft', download.read_text())
        requested = []
        page.on('request', lambda r: requested.append(r.url))
        page.goto(download.as_uri())
        self.assertIn('7 people shown', page.locator('.atlas-count').inner_text())
        page.locator('#atlas-search').fill('Bram Fable')
        page.locator('.atlas-result').first.click()
        self.assertIn('Bram Fable', page.locator('.atlas-panel').first.inner_text())
        self.assertNotIn(SECRET, page.content())
        self.assertTrue(page.locator('.portable-search #atlas-search').is_visible())
        page.get_by_label('Filter family branches').fill('Unknown branch fixture')
        self.assertEqual(0, page.locator('[data-atlas-family]').count())
        page.get_by_label('Filter family branches').fill('')
        first = page.locator('[data-atlas-family]').first
        first.click()
        self.assertEqual('true', first.get_attribute('aria-pressed'))
        self.assertIn('6 people shown of 7', page.locator('.atlas-count').inner_text())
        page.locator('.atlas-regions button').nth(1).click()
        self.assertEqual('true', page.locator('.atlas-regions button').nth(1).get_attribute('aria-pressed'))
        page.get_by_role('button', name='People directory', exact=True).click()
        page.locator('.atlas-directory-list .save-profile').first.click()
        saved = page.locator('.portable-saved')
        self.assertIn('1', saved.locator('summary').inner_text())
        page.set_viewport_size({'width': 390, 'height': 844})
        rail = page.locator('#atlas-rail')
        rail.wait_for(state='hidden')
        toggle = page.get_by_role('button', name='Toggle atlas navigation')
        toggle.click()
        self.assertTrue(rail.is_visible())
        page.keyboard.press('Escape')
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))
        toggle.click()
        saved.locator('summary').click()
        saved.locator('button').first.click()
        self.assertTrue(rail.is_hidden())
        self.assertTrue(page.locator('[data-atlas-panel]').is_visible())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        self.assertEqual([download.as_uri()], requested)

    def test_phone_directory_opens_the_matching_household(self):
        page = self.open('atlas/tree.html', 390)
        directory = page.locator('.atlas-directory')
        household = directory.get_by_role('link', name='Group of 6 people around Bram Fable')
        self.assertTrue(household.is_visible())
        self.assertIn('1799 onwards', directory.text_content())
        self.assertIn('unresolved or unassessed links', directory.inner_text())
        self.assertEqual(1, directory.locator('.atlas-family-entry').count())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        household.click()
        page.wait_for_url('**/branches/g-*.html')
        self.assertEqual('Group of 6 people around Bram Fable', page.locator('h1').inner_text())
        self.assertTrue(page.get_by_role('link', name='Ada Fable', exact=True).first.is_visible())

    def test_search_opens_the_named_persons_household_and_trace_link(self):
        page = self.open('atlas/tree.html', 390)
        directory = page.locator('.atlas-directory')
        search = directory.get_by_label('Find a family or person')
        search.fill('Lone Wanderer')
        read = directory.get_by_role('button', name='Read the household')
        read.click()
        detail = directory.locator('.atlas-household')
        self.assertEqual(3, detail.get_by_text('None recorded.', exact=True).count())
        self.assertEqual(0, detail.get_by_text('Full family group', exact=False).count())
        search.fill('Fable-20')
        self.assertTrue(detail.is_hidden())
        read.click()
        self.assertEqual('true', read.get_attribute('aria-expanded'))
        self.assertEqual(['Bram Fable', 'Corin Fable', 'Dora Fable'],
                         detail.locator('.atlas-relatives li > a:first-child').all_inner_texts())
        self.assertEqual(3, detail.locator('.atlas-badges').count())
        self.assertIn('p0001', detail.get_by_role('link', name='Trace a connection').get_attribute('href'))
        self.assertNotIn(SECRET, detail.inner_text())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        read.click()
        self.assertTrue(detail.is_hidden())
        read.click()
        detail.get_by_role('link', name='Trace a connection').click()
        page.wait_for_url('**/connections.html?a=p0001')
        self.assertEqual('p0001', page.locator('[data-connection-a]').input_value())

    def test_readable_phone_entry_and_primary_atlas_views(self):
        page = self.open('atlas/tree.html', 390)
        directory = page.locator('.atlas-directory')
        self.assertTrue(directory.is_visible())
        largest = directory.get_by_role('button', name='Largest families')
        tools = directory.get_by_role('button', name='Sort & download')
        download = directory.get_by_role('button', name='Download selection')
        self.assertTrue(largest.is_hidden())
        self.assertTrue(download.is_hidden())
        self.assertLess(directory.locator('.atlas-family-entry').first.bounding_box()['y'], 560)
        tools.click()
        self.assertTrue(download.is_visible())
        largest.click()
        self.assertEqual('true', largest.get_attribute('aria-pressed'))
        search = directory.get_by_label('Find a family or person')
        search.fill('Fable-20')
        self.assertEqual(1, directory.locator('.atlas-directory-list li').count())
        match = directory.get_by_role("link", name="Ada Fable · 1801")
        self.assertTrue(match.is_visible())
        self.assertIn('data-person-id="p0001"', (self.root / 'atlas' / match.get_attribute('href')).read_text())
        search.fill('')
        directory.get_by_role('button', name='Earliest roots').click()
        self.assertEqual('false', largest.get_attribute('aria-pressed'))
        with page.expect_download() as saved:
            download.click()
        self.assertEqual('atlas-families.json', saved.value.suggested_filename)
        tools.click()
        self.assertTrue(largest.is_hidden())
        page.get_by_role('button', name='Show visual atlas').click()
        self.assertTrue(directory.is_hidden())
        self.assertTrue(page.locator('[data-atlas-canvas]').is_visible())
        page.get_by_role('button', name='More tree views and tools').click()
        page.locator('.atlas-bar + .atlas-extra [data-tree-view=hourglass]').click()
        page.locator('[data-tree-view=atlas]').click()
        self.assertEqual(1, page.locator('.tree-toolbar').count())
        self.assertEqual(1, page.locator('.atlas-bar [data-tree-view=atlas]').count())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        page.set_viewport_size({'width': 1440, 'height': 960})
        self.assertLess(page.locator('[data-atlas-canvas]').bounding_box()['y'], 255)
        self.assertLess(page.locator('.atlas-bar').bounding_box()['height'], 60)

    def test_atlas_birth_range_and_surname_include_the_endpoints_and_restore_after_focus(self):
        page = self.open("atlas/tree.html#view=atlas&person=p0003&bornFrom=1825&born=1826")
        count = page.locator('.atlas-count')
        self.assertIn('2 people shown of 7', count.inner_text())
        page.get_by_role('button', name='Filters & tools').click()
        self.assertEqual('1825', page.get_by_label('Born from').input_value())
        page.locator('[name=atlas-surname]').fill('fable')
        self.assertIn('1 person shown of 7', count.inner_text())
        page.get_by_role('button', name='Filters & tools').click()
        page.get_by_role('button', name='Ancestors', exact=True).click()
        self.assertIn('3 people shown of 7', count.inner_text())
        page.get_by_role('button', name='Back to view').click()
        self.assertIn('1 person shown of 7', count.inner_text())
        self.assertIn('surname=fable', self.hash())
        page.reload()
        self.assertIn('1 person shown of 7', count.inner_text())
        page.get_by_role('button', name='Filters & tools').click()
        page.locator('.atlas-tools').get_by_role('button', name='Clear filters').click()
        self.assertIn('7 people shown of 7', count.inner_text())

    def test_atlas_sector_highlights_and_filters_the_family_without_selecting_a_person(self):
        page = self.open('atlas/tree.html#view=atlas')
        canvas = page.locator('[data-atlas-canvas]')
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        x = box['x'] + box['width'] / 2 + min(box['height'], box['width']) * .33
        y = box['y'] + box['height'] / 2
        page.mouse.move(x, y)
        hint = page.locator('.atlas-hover')
        hint.wait_for()
        self.assertIn('Bram Fable', hint.inner_text())
        self.assertIn('Show family', hint.inner_text())
        page.mouse.click(x, y)
        self.assertIn('line=family', self.hash())
        self.assertIn('focus=p0002', self.hash())
        self.assertNotIn('person=', self.hash())
        self.assertIn('6 people shown of 7', page.locator('.atlas-count').inner_text())
        page.reload(wait_until='networkidle')
        self.assertIn('6 people shown of 7', page.locator('.atlas-count').inner_text())
        page.get_by_role('button', name='Close family').click()
        self.assertIn('7 people shown of 7', page.locator('.atlas-count').inner_text())
        page.get_by_role('button', name='Family directory').click()
        page.locator('.atlas-directory-focus').first.press('Enter')
        self.assertIn('line=family', self.hash())
        page.get_by_role('button', name='Back to view').click()
        self.assertNotIn('line=', self.hash())

    def test_atlas_directory_and_family_focus_use_the_drawn_graph(self):
        page = self.open("atlas/tree.html#view=all&person=p0003")
        def button(label):
            return page.get_by_role("button", name=label, exact=True)
        button("Ancestors").click()
        self.assertIn("3 people shown of 7", page.locator(".atlas-count").inner_text())
        self.assertIn("line=ancestors", self.hash())
        button("Descendants").click()
        self.assertIn("2 people shown of 7", page.locator(".atlas-count").inner_text())
        button("Back to view").click()
        self.assertIn("line=ancestors", self.hash())
        button("Close family").click()
        button("Family directory").click()
        page.get_by_label("Order by").select_option("large")
        self.assertIn("6 people", page.locator(".atlas-directory-list li").first.inner_text())
        page.get_by_label("Find a family or person").fill("Dora")
        self.assertEqual(1, page.locator(".atlas-directory-list li").count())
        page.keyboard.press("Escape")
        self.assertTrue(page.locator(".atlas-directory").is_hidden())
        button("Visible records").click()
        self.assertGreater(page.locator(".atlas-directory-list li").count(), 0)
        button("Return to atlas").click()
        button("Early roots").click()
        page.locator(".atlas-directory-list li button").first.click()
        self.assertEqual(page.locator("[data-atlas-panel] h3").inner_text(),
                         page.locator(".tree-toolbar [role=combobox]").input_value())

    def test_atlas_people_directory_shares_notebook_and_exports_only_the_selection(self):
        page = self.open('atlas/tree.html#view=atlas')
        directory = page.locator('#atlas-directory')
        page.get_by_role('button', name='People directory', exact=True).click()
        directory.get_by_label('Order by').select_option('early')
        people = directory.locator('.atlas-directory-list li')
        self.assertIn('Bram Fable', people.first.inner_text())
        directory.get_by_label('Search this list').fill('Fable-1 1801')
        self.assertEqual(1, people.count())
        directory.locator('.save-profile').click()
        page.reload()
        page.get_by_role('button', name='People directory', exact=True).click()
        directory.get_by_label('Saved people only').check()
        self.assertEqual(1, people.count())
        self.assertIn('Ada Fable', people.first.inner_text())
        with page.expect_download() as exported:
            directory.get_by_role('button', name='Export these records').click()
        rows = exported.value.path().read_text().splitlines()
        self.assertEqual(2, len(rows))
        self.assertIn('"Family anchor ID"', rows[0])
        self.assertIn('"p0001","Ada Fable"', rows[1])
        self.assertNotIn('Bram Fable', rows[1])
        directory.locator('.save-profile').click()
        self.assertEqual(0, people.count())
        self.assertTrue(directory.get_by_role('button', name='Export these records').is_disabled())

    def test_branch_timeline_groups_dated_relatives_and_remembers_the_filtered_band(self):
        page = self.open('atlas/tree.html#view=lanes')
        controls = page.locator('.timeline-controls')
        bands = page.locator('.life-timeline .time-group')
        people = page.locator('.life-timeline .time-region')
        self.assertEqual(2, bands.count())
        self.assertEqual(7, people.count())
        controls.get_by_label('Order').select_option('size')
        self.assertIn('6 people', bands.first.inner_text())
        controls.get_by_label('Find on the timeline').fill('Ada 1801')
        page.locator('.life-timeline').get_by_role('button', name='Ada Fable', exact=True).click()
        page.reload()
        self.assertEqual('size', controls.get_by_label('Order').input_value())
        self.assertEqual('Ada 1801', controls.get_by_label('Find on the timeline').input_value())
        self.assertEqual(1, bands.count())
        self.assertEqual(1, people.count())
        self.assertIn('Ada Fable', page.locator('.life-timeline .is-current').inner_text())
        with page.expect_download() as exported:
            controls.get_by_role('button', name='Export timeline').click()
        self.assertEqual(2, len(exported.value.path().read_text().splitlines()))
        controls.get_by_role('button', name='Clear filters').click()
        controls.get_by_label('Order').select_option('people')
        self.assertEqual(7, people.count())
        self.assertEqual(0, bands.count())

    def test_research_marks_combine_and_export_the_visible_selection(self):
        page = self.open('atlas/tree.html#view=atlas')
        page.get_by_role('button', name='Research marks').click()
        marks = page.locator('#atlas-research')
        marks.get_by_role('checkbox', name='No children recorded').check()
        marks.get_by_role('checkbox', name='No father recorded').check()
        all_people = page.locator('.atlas-count')
        before = all_people.inner_text()
        marks.locator('select').select_option('all')
        self.assertNotEqual(before, all_people.inner_text())
        self.assertIn('match=all', self.hash())
        with page.expect_download() as exported:
            marks.get_by_role('button', name='Export marked people').click()
        rows = exported.value.path().read_text().splitlines()
        self.assertEqual(int(all_people.inner_text().split()[0]), len(rows) - 1)
        self.assertIn('No father recorded | No children recorded', rows[1])
        marks.get_by_role('button', name='Clear marks').click()
        self.assertIn('7 people shown', all_people.inner_text())

    def test_family_research_list_marks_the_heads_and_reloads_the_same_subset(self):
        page = self.open('atlas/tree.html#view=atlas')
        page.get_by_role('button', name='Families to connect').click()
        leads = page.locator('#atlas-leads')
        leads.get_by_role('checkbox', name='Only with people to check').uncheck()
        leads.get_by_label('Family size').select_option('2')
        count = leads.locator('li > h4').count()
        self.assertGreater(count, 0)
        leads.get_by_role('button', name='Mark these on the tree').click()
        self.assertIn('marks=hunt', self.hash())
        self.assertIn('leadOnly=0', self.hash())
        self.assertEqual(str(count), page.locator('.atlas-count').inner_text().split()[0])
        page.reload()
        self.assertEqual(str(count), page.locator('.atlas-count').inner_text().split()[0])
        page.get_by_role('button', name='Paternal lines without placements').click()
        self.assertIn('ten men', leads.inner_text())

    def test_old_atlas_layout_filter_and_person_addresses_open_the_same_views(self):
        page = self.open("atlas/tree.html#view=all&filter=grandparents&layout=gen&colour=branch")
        self.assertIn("2 people shown of 7", page.locator(".atlas-count").inner_text())
        self.assertIn("arrange=generation", self.hash())
        self.assertIn("colour=family", self.hash())
        page.goto(self.base + "atlas/tree.html#view=all&sun=p0003", wait_until="networkidle")
        self.assertEqual("true", page.locator('[data-tree-view="sun"]').get_attribute("aria-pressed"))
        self.assertEqual("p0003", page.locator("#tree-root").input_value())

    def test_person_panel_from_the_address_tabs_and_relatives(self):
        page = self.open('atlas/tree.html#view=atlas&person=p0003')
        panel = page.locator('[data-atlas-panel]')
        self.assertEqual('Corin Fable', panel.locator('h3').inner_text())
        self.assertEqual('Born 1825 · Death unknown', panel.locator('.lifespan').inner_text())
        self.assertEqual('p0003', page.locator('#tree-root').input_value())
        # The atlas has its own search, so the tree's search box is out of sight here but keeps the choice.
        self.assertEqual('Corin Fable', page.locator('.tree-toolbar [role=combobox]').input_value())
        self.assertTrue(page.locator('.tree-toolbar [role=combobox]').is_hidden())
        self.assertTrue(panel.get_by_role('link', name='Read current assessment & sources →').get_attribute('href').startswith('people/p-'))
        self.assertEqual('catalogue.html?q=p0003', panel.get_by_role('link', name='Catalogue').get_attribute('href'))
        self.assertEqual(0, panel.get_by_role('link', name='FableTree ↗').count())  # Corin has no tree profile
        tabs = panel.get_by_role('tab')
        self.assertEqual(['Overview', 'Family', 'Research'], tabs.all_inner_texts())
        self.assertEqual('true', tabs.first.get_attribute('aria-selected'))
        self.assertIn('Birth', panel.get_by_role('tabpanel').inner_text())
        tabs.first.focus()
        page.keyboard.press('ArrowRight')
        self.assertEqual('true', panel.get_by_role('tab', name='Family').get_attribute('aria-selected'))
        self.assertEqual('Family', page.evaluate('document.activeElement.textContent'))
        family = panel.get_by_role('tabpanel')
        self.assertIn('Documented', family.inner_text())
        self.assertEqual(['Select Bram Fable in the atlas', 'Select Ada Fable in the atlas', 'Select Cora Vale in the atlas', 'Select Eli Fable in the atlas'],
                         [b.get_attribute('aria-label') for b in family.locator('button.atlas-relative').all()])
        family.get_by_role('button', name='Select Ada Fable in the atlas').click()
        self.assertEqual('Ada Fable', panel.locator('h3').inner_text())
        self.assertIn('person=p0001', self.hash())
        self.assertEqual('https://example.invalid/Fable-1', panel.get_by_role('link', name='FableTree ↗').get_attribute('href'))
        # Close, then select the person at the centre of the drawing with a click.
        panel.get_by_role('button', name='Close the person profile').click()
        self.assertTrue(panel.is_hidden())
        self.assertNotIn('person=', self.hash())
        box = page.locator('[data-atlas-canvas]').bounding_box()
        page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        self.assertEqual('Ada Fable', panel.locator('h3').inner_text())
        page.locator('[data-atlas-canvas]').focus()
        page.keyboard.press('Escape')
        self.assertTrue(panel.is_hidden())
        # Explore this family opens the branch cards on the person.
        page.goto(self.base + 'atlas/index.html')
        page.goto(self.base + 'atlas/tree.html#view=atlas&person=p0003', wait_until='networkidle')
        panel.get_by_role('button', name='Explore this family →').click()
        self.assertEqual('true', page.locator('[data-tree-view="branches"]').get_attribute('aria-pressed'))
        self.assertEqual('p0003', page.locator('#tree-root').input_value())
        self.assertEqual(0, page.locator('[data-atlas-canvas]').count())

    def test_profile_tree_shortcuts_keep_the_focal_person(self):
        folder = self.root / "atlas/people"
        profile = next(path for path in folder.glob("p-*.html") if 'data-person-id="p0001"' in path.read_text())
        page = self.open("atlas/people/" + profile.name, width=390)
        for mode in ("sun", "hourglass", "atlas", "lanes"):
            page.locator("#profile-tree-links .tree-" + mode).click()
            page.locator(f'[data-tree-view="{mode}"][aria-pressed="true"]').wait_for()
            self.assertEqual("p0001", page.locator("#tree-root").input_value())
            page.go_back()
            page.locator("#profile-tree-links").wait_for()

    def test_exact_identifiers_win_in_person_pickers_and_former_ids_work_on_the_map(self):
        page = self.open('atlas/compare.html')
        first = page.locator('form[data-person-form] input[role=combobox]').first
        first.fill('fable-2')
        first.press('Enter')
        self.assertEqual('p0002', page.locator('[data-compare-a]').input_value())
        page.goto(self.base + 'atlas/advanced-map.html')
        menu = page.locator('.geo-picker').first
        search = menu.get_by_role('searchbox')
        search.fill('Fable-20')
        self.assertEqual('p0001', menu.locator('option').nth(1).get_attribute('value'))
        search.fill('Fable-2')
        self.assertEqual('p0002', menu.locator('option').nth(1).get_attribute('value'))

    def test_search_within_the_tree(self):
        page = self.open('atlas/tree.html')
        search = page.get_by_role('searchbox', name='Search within the family tree')
        search.fill('fable')
        self.assertIn('5 people match', page.locator('.atlas-results [role=status]').inner_text())
        self.assertEqual(5, page.locator('.atlas-results li').count())
        # Ada's former ID also matches, but Bram's exact ID wins over alphabetical order.
        search.fill('fable-2')
        self.assertEqual(2, page.locator('.atlas-results li').count())
        page.keyboard.press('Enter')
        self.assertEqual('Bram Fable', page.locator('[data-atlas-panel] h3').inner_text())
        search.fill('dora')
        page.keyboard.press('Enter')
        self.assertEqual('Dora Fable', page.locator('[data-atlas-panel] h3').inner_text())
        self.assertTrue(page.evaluate("document.activeElement.matches('[data-atlas-panel] h3')"))
        search.fill('nobody here')
        self.assertIn('No public person in the tree matches', page.locator('.atlas-results').inner_text())
        # The static fallback is replaced by the same interactive family
        # directory that opens by default on small screens.
        self.assertEqual(0, page.locator('[data-atlas-families]').count())
        page.get_by_role('button', name='Readable family list').click()
        self.assertTrue(page.locator('.atlas-directory.family-index').is_visible())
        page.get_by_role('button', name='Show visual atlas').click()
        self.assertTrue(page.locator('.atlas-directory').is_hidden())

    def test_atlas_restores_filters_and_person_from_a_new_fragment(self):
        page = self.open('atlas/tree.html#view=atlas&person=p0003&colour=family&location=nowhere', 390)
        root = page.locator('#tree-root')
        page.evaluate("""() => {
            location.hash = 'view=atlas&colour=evidence&arrange=generation&show=grandparents'
                + '&person=p0001&surname=Fable&sex=F';
        }""")
        panel = page.locator('[data-atlas-panel] h3')
        panel.filter(has_text='Ada Fable').wait_for()
        for choice in ('colour:evidence', 'arrange:generation', 'show:grandparents'):
            self.assertEqual('true', page.locator(f'[data-atlas-choice="{choice}"]').get_attribute('aria-pressed'))
        self.assertEqual('Fable', page.locator('[name=atlas-surname]').input_value())
        self.assertEqual('F', page.locator('[name=atlas-sex]').input_value())
        self.assertEqual('', page.locator('[name=atlas-place]').input_value())
        self.assertIn('person=p0001', self.hash())
        # A new bookmark without a person must clear the selection and omitted filters.
        page.evaluate("location.hash = 'view=all&layout=gen&colour=branch'")
        page.locator('[data-atlas-choice="colour:family"][aria-pressed=true]').wait_for(state='attached')
        self.assertEqual('', root.input_value())
        self.assertEqual('', page.locator('[name=atlas-surname]').input_value())
        self.assertEqual('', page.locator('[name=atlas-sex]').input_value())
        self.assertIn('7 people shown of 7', page.locator('.atlas-count').inner_text())
        page.go_back()
        panel.filter(has_text='Ada Fable').wait_for()
        self.assertEqual('Fable', page.locator('[name=atlas-surname]').input_value())

    def test_without_javascript_the_family_list_is_the_tree(self):
        page = self.open('atlas/tree.html', javascript=False)
        families = page.locator('[data-atlas-families]')
        self.assertTrue(families.is_visible())
        self.assertEqual(['Group of 6 people around Bram Fable', 'No recorded relatives (1 person)'], families.locator('h3').all_inner_texts())
        self.assertIn('Bram Fable b. 1799 with Ada Fable b. 1801', families.locator('li[data-person-id="p0002"]').first.inner_text())
        self.assertEqual(0, page.locator('canvas').count())
        families.locator('h3 a').click()
        page.wait_for_url('**/branches/g-*.html')
        self.assertEqual('Group of 6 people around Bram Fable', page.locator('h1').inner_text())

    def test_dossier_atlas_link_opens_the_person(self):
        page = self.open('atlas/catalogue.html')
        page.get_by_role('link', name='Eli Fable').first.click()
        page.locator('p.explore').get_by_role('link', name='Atlas').click()
        page.locator('[data-atlas-panel] h3').wait_for()
        self.assertEqual('Eli Fable', page.locator('[data-atlas-panel] h3').inner_text())
        self.assertEqual('true', page.locator('[data-tree-view="atlas"]').get_attribute('aria-pressed'))

    def test_large_tree_at_both_widths(self):
        for width in (1440, 390):
            page = self.open('large/tree.html', width)
            self.assertIn('400 people shown of 400', page.locator('.atlas-count').inner_text())
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, width)
            # A redraw of 400 people stays quick: ten zoom steps, each painted.
            if width == 390:
                page.get_by_role('button', name='Show visual atlas').click()
            # Check the actual pointer target before timing. Drive ten separate
            # frames inside the page so the repaint budget excludes driver IPC.
            zoom = page.get_by_role('button', name='Zoom in', exact=True)
            zoom.click()
            page.get_by_role('button', name='Zoom level 140%: return to 100%').click()
            elapsed, levels = zoom.evaluate("""async button => {
                const frame = () => new Promise(resolve => requestAnimationFrame(() => resolve()));
                await frame();
                const levels = [], start = performance.now();
                for (let i = 0; i < 10; i++) {
                    button.click();
                    await frame();
                    levels.push(document.querySelector('[aria-label^="Zoom level "]').textContent);
                }
                return [performance.now() - start, levels];
            }""")
            self.assertEqual([f'{round(100 * 1.4 ** n)}%' for n in range(1, 11)], levels)
            self.assertLess(elapsed, 5000, width)
            search = page.get_by_role('searchbox', name='Search within the family tree')
            search.fill('person 0123')
            page.keyboard.press('Enter')
            self.assertEqual('Person 0123 Fable', page.locator('[data-atlas-panel] h3').inner_text())
            self.assertTrue(page.locator('[data-atlas-panel]').is_visible())
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, width)
            self.axe(f'large atlas, person selected, {width}')
            self.context.close()
            self.assertEqual([], self.errors, width)
            del self.context


if __name__ == '__main__':
    unittest.main()

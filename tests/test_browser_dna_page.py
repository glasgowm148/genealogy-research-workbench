"""Opt-in browser contract: the DNA page and its branch pages read at both widths, pass axe and need no script."""
from __future__ import annotations

from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlsplit

from genealogy.config import ProjectConfig
from genealogy.models import AccessLevel, ExternalIdentifier, Finding, Haplogroup, Person, Study
from genealogy.site import _key, build_site
from test_browser_site import QuietHandler  # tests/ is on the path under unittest discovery
from test_dna_page import dna_case, person


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class BrowserDnaPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        build_site(dna_case(), ProjectConfig(name='Fictional DNA', raw={'site': {'dna_heading': 'Y-DNA'}}), cls.root)
        comparison = dna_case()
        next(p for p in comparison.records(Person) if p.id == "ada").external_ids.append(
            ExternalIdentifier("Fictional", "Fable-10")
        )
        comparison.add(Study(
            'study:reported', 'Published distance example', kind='dna-str', sensitivity=AccessLevel.PUBLIC,
            groups=[{'id': item, 'title': item.title(), 'member_ids': []} for item in ('one', 'two', 'three')],
            links=[{'from': a, 'to': b, 'status': 'possible', 'reported_distance': n, 'compared_markers': 37}
                   for a, b, n in [('one', 'two', 0), ('two', 'three', 2), ('three', 'one', 4)]],
        ))
        for i in range(13):
            comparison.add(Finding(f'finding:{i}', f'Register item {i}.', related_ids=['s-dna', 'ada'],
                                   recorded_on=str(1900+i), limitations='Identity remains open.',
                                   sensitivity=AccessLevel.PUBLIC))
        build_site(comparison, ProjectConfig(name='Reported comparisons'), cls.root / 'summary')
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
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1000})
        self.page = self.context.new_page()
        self.errors, self.external = [], []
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

    def axe(self):
        self.page.add_script_tag(content=Path(os.environ['GENEALOGY_AXE_PATH']).read_text(encoding='utf-8'))
        return self.page.evaluate("async () => (await axe.run(document, {runOnly: {type: 'tag', values: "
                                  "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})).violations"
                                  ".map(v => `${v.id}: ${v.nodes[0].target.join(' ')} ${v.nodes[0].failureSummary}`)")

    def test_atlas_searches_public_placement_paths_and_exports_the_selected_branch(self):
        page = self.page
        page.goto(self.base + "tree.html#view=all")
        quick = page.locator("#atlas-search")
        quick.fill("R-FABLE2")
        self.assertEqual(3, page.locator(".atlas-result").count())
        quick.fill("R-FABLE1 Ada")
        self.assertIn("R-FABLE3", page.locator(".atlas-result").inner_text())
        quick.press("Escape")
        page.get_by_role("button", name="DNA placements", exact=True).click()
        directory = page.locator(".atlas-directory")
        search = directory.get_by_role("searchbox")
        search.fill("R-FABLE2")
        results = directory.locator(".atlas-directory-list li")
        self.assertEqual(3, results.count())
        self.assertNotIn("SECRET", directory.inner_text())
        search.fill("R-FABLE1 reported root")
        self.assertEqual(1, results.count())
        self.assertIn("R-FABLE1 → R-FABLE2 → R-FABLE3", results.first.inner_text())
        self.assertTrue(results.get_by_role("link", name="Open R-FABLE3").is_visible())
        with page.expect_download() as selection:
            directory.get_by_role("button", name="Download selection", exact=True).click()
        row, = json.loads(selection.value.path().read_text())
        self.assertEqual(("ada", "R-FABLE3", "reported root"), (row["id"], row["branch"], row["note"]))
        with page.expect_download() as records:
            directory.get_by_role("button", name="Export these records", exact=True).click()
        self.assertIn(row["branchPath"], records.value.path().read_text())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_offline_atlas_controls_fit_on_a_phone_and_survive_switching_views(self):
        page = self.page
        page.goto(self.base + "tree.html")
        page.locator(".atlas-export summary").click()
        with page.expect_download() as download:
            page.get_by_role("button", name="Download interactive atlas").click()
        file = self.root / "downloads" / "tree.html"
        download.value.save_as(file)
        page.set_viewport_size({"width": 1440, "height": 960})
        page.goto(file.as_uri())
        side = page.locator(".atlas-placements")
        side.wait_for()
        self.assertTrue(page.locator(".atlas-quick-time").is_hidden())
        filters = page.get_by_role("button", name="Filters & tools", exact=True)
        filters.click()
        self.assertTrue(page.locator(".atlas-tools #atlas-born").is_visible())
        filters.click()
        self.assertNotIn("SECRET", side.inner_text())
        side.get_by_role("searchbox").fill("R-FABLE1 reported root")
        self.assertEqual(1, side.locator("li").count())
        self.assertIn("R-FABLE3", side.locator("li").inner_text())
        side.locator("li button").click()
        self.assertTrue(side.is_hidden())
        self.assertIn("Ada", page.locator(".atlas-panel h3").inner_text())
        page.get_by_role("button", name="Close the person profile").click()
        side.get_by_role("button", name="Hide Y-DNA placements").click()
        self.assertTrue(side.is_hidden())
        page.get_by_role("button", name="Y-DNA list").click()
        self.assertTrue(side.is_visible())
        self.assertEqual(1, side.locator("li").count())
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertTrue(side.is_hidden())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        bar = page.locator(".atlas-bar")
        self.assertLessEqual(bar.bounding_box()["height"], 52)
        self.assertEqual(3, bar.locator("[data-tree-view]").count())
        zoom = page.locator(".atlas-zoom")
        self.assertLessEqual(zoom.evaluate("el => el.getBoundingClientRect().bottom"), 844)
        pins = bar.get_by_role("button", name="Y-DNA pins")
        pins.click()
        self.assertEqual("false", pins.get_attribute("aria-pressed"))
        page.locator("#atlas-search").fill("R-FABLE2")
        self.assertEqual(3, page.locator(".atlas-result").count())
        page.locator("#atlas-search").press("Escape")
        page.locator(".atlas-early button").first.click()
        page.get_by_role("button", name="List early profiles").click()
        self.assertEqual(1, page.locator(".atlas-directory-list li").count())
        page.get_by_role("button", name="Return to atlas").click()
        page.get_by_role("button", name="Show all years").click()
        bar.get_by_role("button", name="More tree views and tools").click()
        page.locator("[data-tree-view=timeline]").click()
        self.assertEqual(0, page.locator(".portable-bar [aria-label='People directory']").count())
        page.locator("[data-tree-view=atlas]").click()
        self.assertEqual("false", pins.get_attribute("aria-pressed"))
        page.locator(".atlas-guide summary").last.click()
        self.assertIn("Hollow dots", page.locator(".atlas-guide").inner_text())
        people = page.locator(".portable-bar").get_by_role("button", name="People directory")
        people.click()
        self.assertEqual(5, page.locator(".atlas-directory-list li").count())
        self.assertNotIn("SECRET", page.content())

    def test_the_chain_is_a_row_of_links_to_the_branch_pages(self):
        self.page.goto(self.base + 'dna.html', wait_until='networkidle')
        chain = self.page.get_by_role('group', name='Branch chain: each branch under the one it descends from')
        self.assertEqual(4, chain.get_by_role('link').count())
        chain.get_by_role('link', name='R-FABLE2, c. 1300 CE').focus()
        self.page.keyboard.press('Enter')
        self.page.wait_for_url('**/dna/r-fable2.html')
        self.assertEqual('R-FABLE2', self.page.locator('h1').inner_text())
        # The branch page's own chain marks it current and leads on to the branch below.
        line = self.page.get_by_role('group', name='Line of descent of R-FABLE2')
        self.assertEqual('page', line.locator('[aria-current]').get_attribute('aria-current'))
        line.get_by_role('link', name='R-FABLE3', exact=True).click()
        self.page.wait_for_url('**/dna/r-fable3.html')
        self.page.get_by_role('link', name='Ada Fable').click()
        self.page.wait_for_url(f'**/people/p-{_key("ada")}.html')
        self.assertIn('Y-DNA: R-FABLE3 · reported root', self.page.locator('.dna-line').inner_text())

    def test_clade_links_open_the_reported_branch_and_retain_the_selection(self):
        page = self.page
        page.goto(self.base + "ydna.html?clade=R-FABLE2#branch-evidence")
        board = page.locator(".line-clades")
        self.assertEqual("h-mid", board.get_by_role("combobox").input_value())
        self.assertEqual("c. 1300 CE", board.locator(".clade-date").inner_text())
        self.assertIn("Cora Fable", board.locator("summary").first.inner_text())
        board.get_by_role("button", name="Parent branch").click()
        self.assertIn("clade=h-root", page.url)
        page.reload()
        self.assertEqual("R-FABLE1", board.locator('[aria-current="step"] strong').inner_text())
        board.get_by_role("button", name="R-FABLE2").click()
        board.get_by_role("combobox").select_option('h-tip')
        self.assertEqual(0, board.locator('.clade-date').count())
        board.locator("h3 a").click()
        page.get_by_role('link', name='Explore this branch and its evidence').click()
        self.assertEqual('h-tip', board.get_by_role("combobox").input_value())
        page.goto(self.base + "ydna.html?clade=absent#v3-dna-board")
        self.assertIn("missing or ambiguous", board.locator('[role=status]').inner_text())
        self.assertEqual(0, board.locator('.clade-summary a').count())

    def test_overview_diagram_keeps_downstream_placements_on_their_recorded_branches(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'ydna.html?clade=h-root')
        board = page.locator('.line-clades')
        chart = board.locator('.clade-diagram')
        chart.wait_for()
        self.assertEqual(3, chart.locator('svg path').count())
        self.assertEqual(4, chart.get_by_role('button').count())
        self.assertIn('0 direct placements · 3 including branches below', board.get_by_role('status').inner_text())
        cards = board.locator('.clade-placements details')
        self.assertEqual(3, cards.count())
        ada = cards.filter(has_text='Ada Fable')
        self.assertEqual('R-FABLE3', ada.locator('.clade-origin').inner_text())
        ada.locator('summary').click()
        self.assertIn('Downstream placement', ada.inner_text())
        self.assertIn('reported root', ada.inner_text())
        self.assertEqual('dna/r-fable3.html', ada.get_by_role('link', name='R-FABLE3').get_attribute('href'))
        chart.get_by_role('button', name='R-FABLE2').click()
        self.assertIn('clade=h-mid', page.url)
        self.assertIn('1 direct placement', board.get_by_role('status').inner_text())
        board.locator('summary').filter(has_text='Reading the Fable branches').click()
        self.assertIn('How the two tested lines meet.', board.inner_text())
        chart.get_by_role('button', name='R-FABLE4').click()
        self.assertEqual(0, cards.count())
        self.assertIn('No person is placed', board.inner_text())
        self.assertNotIn('How the two tested lines meet.', board.inner_text())
        self.assertNotIn('SECRET', board.text_content())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_large_overview_pages_only_the_selected_line_and_keeps_the_research_context(self):
        wide = dna_case()
        wide.add_many([Haplogroup(f'extra-{i}', f'Side {i}', parent_id='h-root', sensitivity=AccessLevel.PUBLIC)
                       for i in range(31)])
        wide.add_many([person(f'added-{i}', f'Zed Fable {i}', 'h-tip') for i in range(7)])
        wide.add(person('sibling', 'Lara Side', 'h-side'))
        paper = next(s for s in wide.records(Study) if s.id == 's-dna')
        paper.limitations = 'One source is missing.'
        paper.next_records = ['Check the earlier register.']
        build_site(wide, ProjectConfig(name='Wide tree'), self.root / 'wide')
        page = self.page
        page.goto(self.base + 'wide/ydna.html?clade=h-mid')
        board = page.locator('.line-clades')
        self.assertEqual(0, board.locator('.clade-diagram').count())
        cards = board.locator('.clade-placements summary')
        self.assertEqual(8, cards.count())
        page.get_by_role('navigation', name='Documentary lines').get_by_role('button', name='Next').click()
        self.assertEqual(2, cards.count())
        self.assertNotIn('Lara Side', board.locator('.clade-placements').text_content())
        board.locator('summary').filter(has_text='Reading the Fable branches').click()
        self.assertIn('One source is missing.', board.inner_text())
        self.assertIn('Check the earlier register.', board.inner_text())
        board.get_by_role('combobox').select_option('h-side')
        self.assertEqual(1, cards.count())
        self.assertIn('Lara Side', cards.inner_text())
        self.assertNotIn('One source is missing.', board.inner_text())

    def test_branch_diagram_and_hypothetical_split_restore_from_the_address(self):
        page = self.page
        page.goto(self.base + 'ydna.html?focus=h-root#mutation-tree')
        graph = page.get_by_role('region', name='Branch diagram')
        graph.get_by_role('button', name='R-FABLE2').click()
        self.assertIn('focus=h-mid', page.url)
        self.assertEqual('R-FABLE2', graph.locator('[aria-current] strong').inner_text())
        self.assertEqual(2, graph.locator('path').count())
        page.get_by_role('button', name='Recorded fathers').click()
        self.assertTrue(page.locator('[data-line-audit]').is_visible())
        self.assertIn('structure=fathers', page.url)
        page.locator('.line-nav a[href="#snp-splits"]').click()
        scenario = page.locator('.line-scenario')
        scenario.get_by_label('First child line').select_option('h-side')
        self.assertEqual('h-mid', scenario.get_by_label('Second child line').input_value())
        scenario.get_by_label('Hypothetical result').select_option('mixed')
        self.assertIn('scenario=mixed', page.url)
        page.reload()
        self.assertEqual('h-side', scenario.get_by_label('First child line').input_value())
        self.assertIn('independent report', scenario.get_by_role('status').inner_text())
        scenario.get_by_label('Hypothetical result').select_option('')
        self.assertNotIn('scenario=', page.url)

    def test_paternal_chapters_copy_comparisons_and_export_the_visible_matrix(self):
        page = self.page
        page.goto(self.base + "ydna.html?a=ada&b=cora#compare", wait_until="networkidle")
        self.assertIn("R-FABLE2", page.locator(".branch-result").inner_text())
        page.get_by_role("button", name="Swap branches").click()
        self.assertIn("a=cora", page.url)
        page.locator(".line-nav").get_by_text("Branch matrix").click()
        first = page.locator("[data-line-matrix] tbody tr").first
        first.wait_for(state="visible")
        self.assertEqual(["0", "1", "2", "1"], first.locator("td").all_inner_texts())
        with page.expect_download() as value:
            page.get_by_role("button", name="Download matrix CSV").click()
        self.assertEqual("branch-steps.csv", value.value.suggested_filename)
        self.assertIn('"R-FABLE1","0","1","2","1"', value.value.path().read_text())
        page.set_viewport_size({"width": 390, "height": 840})
        chapters = page.locator('.line-nav a[href^="#"]')
        self.assertEqual(11, chapters.count())
        for chapter in chapters.all():
            chapter.click()
            page.locator(chapter.get_attribute("href")).wait_for(state="visible")
            self.assertEqual("location", chapter.get_attribute("aria-current"))
            self.assertEqual(1, page.locator(".line-chapter:visible").count())
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        page.locator(".line-nav").get_by_text("People and placements").click()
        page.get_by_label("Find a documentary line").fill("Cora")
        self.assertEqual(["Cora Fable · R-FABLE2"], page.locator(".public-lines h3").all_inner_texts())

    def test_sidebar_tracks_chapters_and_periods_on_the_selected_line(self):
        page = self.page
        page.goto(self.base + 'ydna.html?branch=h-mid#marker-placement')
        menu = page.locator('#nav-dna')
        chapter = menu.locator('[data-line-chapter][aria-current]')
        self.assertEqual('roots', chapter.get_attribute('data-line-chapter'))
        menu.locator('[data-line-chapter="compare"]').click()
        page.locator('#compare').wait_for()
        self.assertEqual('compare', chapter.get_attribute('data-line-chapter'))
        self.assertIn('branch=h-mid', page.url)
        page.go_back()
        page.locator('#roots').wait_for()
        self.assertEqual('roots', chapter.get_attribute('data-line-chapter'))

        page.goto(self.base + 'paternal-timeline.html?branch=h-tip')
        periods = menu.locator('.nav-period a')
        self.assertEqual(['Medieval', 'Other dates'], periods.all_inner_texts())
        periods.last.click()
        self.assertIn('#stage-r-fable3', page.url)
        page.get_by_label('Trace one branch').select_option('h-side')
        self.assertEqual(['Medieval', 'Early modern'], periods.all_inner_texts())
        self.assertEqual(1, menu.locator('.nav-period [aria-current]').count())

    def test_published_fragments_reveal_the_matching_chapter(self):
        for fragment, target in [('story-family', 'overview'), ('story-next', 'next-steps'),
                                 ('origin-dates', 'origins'), ('marker-placement', 'roots')]:
            with self.subTest(fragment=fragment):
                self.page.goto(self.base + 'ydna.html#' + fragment)
                self.page.locator('#' + target).wait_for()
                self.assertEqual(['#' + target], self.page.locator('.line-nav [aria-current]').evaluate_all(
                    'links => links.map(link => link.hash)'))

    def test_story_links_open_the_terms_and_searchable_finding_register(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + 'summary/ydna.html')
        page.locator('.line-mast a[href="#story-reading"]').click()
        page.locator('#story-reading[open] dt').first.wait_for()
        self.assertEqual(4, page.locator('#story-reading dt').count())
        page.goto(self.base + 'summary/ydna.html#story-surname')
        register = page.locator('#story-surname[open]')
        rows = register.locator('tbody tr')
        rows.first.wait_for()
        self.assertEqual(12, rows.count())
        register.get_by_role('button', name='Next →').click()
        self.assertEqual(1, rows.count())
        self.assertIn('Register item 0.', rows.first.inner_text())
        search = register.get_by_role('searchbox')
        search.fill('no such finding')
        self.assertEqual(0, rows.count())
        search.fill('ada 1912')
        self.assertEqual(1, rows.count())
        self.assertIn('Identity remains open.', rows.first.inner_text())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        page.locator('[data-line-switch]').click()
        register.locator('table').wait_for()
        self.assertEqual('ada 1912', search.input_value())
        self.assertEqual(1, rows.count())
        rows.get_by_role('link', name='Register item 12.').click()
        fragment = 'r-' + _key('finding:12')
        page.wait_for_url(self.base + 'summary/research.html#' + fragment)
        heading = page.locator(f'#{fragment}:target h3')
        heading.wait_for(state='visible')
        self.assertEqual('Register item 12.', heading.inner_text())

    def test_continuous_chapters_switch_depth_and_reveal_the_requested_section(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto(self.base + "paternal-evidence.html#roots")
        self.assertTrue(page.locator('.line-mast + .line-nav').is_visible())
        controls = page.get_by_role("group", name="Evidence detail")
        self.assertEqual(4, page.locator(".line-disclosure[open]").count())
        controls.get_by_role("button", name="Full evidence").click()
        self.assertEqual(10, page.locator(".line-disclosure[open]").count())
        page.reload()
        self.assertEqual(10, page.locator(".line-disclosure[open]").count())
        controls.get_by_role("button", name="Overview").click()
        self.assertFalse(page.locator('[data-line-sources]').is_visible())
        page.locator('.line-nav a[href="#sources"]').click()
        page.locator('[data-line-sources]').wait_for()
        self.assertGreaterEqual(page.locator('#sources summary').first.bounding_box()['y'],
                                page.locator('.line-nav').bounding_box()['y'] + page.locator('.line-nav').bounding_box()['height'] - 1)
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_continuous_evidence_filters_public_identifiers_and_preserves_the_selected_chapter(self):
        page = self.page
        page.goto(self.base + "summary/ydna.html#roots")
        self.assertTrue(page.url.endswith("ydna.html#roots"))
        page.get_by_role("combobox", name="Public identifiers", exact=True).select_option("linked")
        self.assertTrue(page.url.endswith("ydna.html?identifier=linked#roots"))
        self.assertEqual(1, page.locator(".public-lines>li").count())
        page.locator("[data-line-switch]").click()
        page.wait_for_url("**/paternal-evidence.html?identifier=linked#roots")
        self.assertEqual(11, page.locator(".line-chapter:visible").count())
        self.assertIn("Fable-10", page.locator(".public-lines").inner_text())
        self.assertEqual(4, page.locator("[data-line-matrix] tbody tr").count())
        page.get_by_role("combobox", name="Public identifiers", exact=True).select_option("unlinked")
        self.assertEqual(2, page.locator(".public-lines>li").count())
        page.locator(".line-nav a[href='#sources']").click()
        page.locator("[data-line-switch]").click()
        page.wait_for_url("**/ydna.html?identifier=unlinked#sources")
        self.assertEqual(1, page.locator(".line-chapter:visible").count())
        self.assertTrue(page.locator("#sources").is_visible())

    def test_two_line_choices_survive_a_filter_and_open_the_same_readers_comparison(self):
        page = self.page
        for route, width in (("paternal-evidence.html", 1440), ("ydna.html", 390)):
            page.set_viewport_size({"width": width, "height": 940})
            page.goto(self.base + route + "#roots")
            first = page.locator('[data-compare-line="ada"]')
            first.click()
            self.assertEqual("true", first.get_attribute("aria-pressed"))
            page.get_by_role("button", name="Cancel comparison").click()
            self.assertEqual("false", first.get_attribute("aria-pressed"))
            first.click()
            query = page.get_by_role("searchbox", name="Find a documentary line")
            query.fill("Cora")
            self.assertFalse(first.is_visible())
            self.assertIn("Ada Fable selected", page.locator(".line-prompt").inner_text())
            page.get_by_role("button", name="Compare this line", exact=True).click()
            page.wait_for_url("**/" + route + "?*#compare")
            chapter = page.locator("#compare")
            left = chapter.get_by_role("combobox", name="First branch", exact=True)
            right = chapter.get_by_role("combobox", name="Second branch", exact=True)
            for reload in (False, True):
                if reload:
                    page.reload()
                chapter.locator(".branch-pair").wait_for()
                self.assertEqual("ada", left.input_value())
                self.assertEqual("cora", right.input_value())
                self.assertIn("R-FABLE2", chapter.locator(".branch-result").inner_text())
                self.assertIn("line=Cora", page.url)
                self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))

    def test_reported_network_keeps_zero_distances_and_links_to_the_pair(self):
        page = self.page
        page.set_viewport_size({'width': 390, 'height': 840})
        page.goto(self.base + 'summary/ydna.html#str-network')
        self.assertEqual(2, page.locator('.line-network svg a').count())
        self.assertEqual(['0', '2'], page.locator('.line-network svg a text').all_text_contents())
        page.locator('.line-network svg a').first.focus()
        page.keyboard.press('Enter')
        page.locator('.distance-summary').wait_for()
        self.assertIn('0 across 37 markers', page.locator('.distance-summary').inner_text())
        page.get_by_role('button', name='Switch to dark theme').click()
        page.reload()
        self.assertTrue(page.get_by_role('button', name='Switch to light theme').is_visible())
        page.locator('.line-nav a[href="#roots"]').click()
        page.get_by_label('Search reference matches').fill('three')
        self.assertEqual(2, page.locator('[data-line-matches] tbody tr').count())
        page.get_by_role('button', name='Distance · low to high').click()
        self.assertEqual('4', page.locator('[data-line-matches] tbody tr').first.locator('td').nth(1).inner_text())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_timeline_follows_the_selected_line_and_switches_mobile_readings(self):
        page = self.page
        page.goto(self.base + 'paternal-timeline.html?branch=h-tip#R-FABLE2')
        self.assertEqual(3, page.locator('.line-stages>li').count())
        self.assertTrue(page.locator('#stage-r-fable2').is_visible())
        self.assertTrue(page.locator('#evidence-r-fable2').is_visible())
        self.assertTrue(page.locator('#history-r-fable2').is_visible())
        page.set_viewport_size({'width': 390, 'height': 840})
        self.assertFalse(page.locator('#history-r-fable2').is_visible())
        sisters = page.locator('#siblings-r-fable2')
        sisters.locator('summary').click()
        self.assertIn('R-FABLE4', sisters.inner_text())
        self.assertIn('a=h-mid&b=h-side', sisters.get_by_role('link', name='Compare with R-FABLE2').get_attribute('href'))
        page.locator('#stage-r-fable2').get_by_role('button', name='History').click()
        self.assertIn('Cora Fable', page.locator('#history-r-fable2').inner_text())
        self.assertFalse(page.locator('#evidence-r-fable2').is_visible())
        page.get_by_label('Trace one branch').select_option('h-side')
        self.assertIn('branch=h-side', page.url)
        self.assertEqual(2, page.locator('.line-stages>li').count())
        self.assertEqual(0, page.locator('#stage-r-fable3').count())
        self.assertTrue(page.locator('#stage-r-fable4').is_visible())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_lineage_switch_preserves_branch_stage_and_alternative_readings(self):
        page = self.page
        page.goto(self.base + 'paternal-timeline.html?branch=h-tip#history-r-fable2')
        self.assertEqual(3, page.locator('.timeline-opening .lineage-key li').count())
        page.locator('[data-lineage-switch]').click()
        page.wait_for_url('**/paternal-lineage.html?branch=h-tip#history-r-fable2')
        self.assertEqual(3, page.locator('.lineage-cover .lineage-key li').count())
        links = page.get_by_role('navigation', name='Lineage navigation')
        self.assertEqual('index.html', links.get_by_role('link', name='Project home').get_attribute('href'))
        self.assertEqual('map.html', links.get_by_role('link', name='Family map').get_attribute('href'))
        page.set_viewport_size({'width': 390, 'height': 844})
        for name in ('Project home', 'Family map', 'Timeline'):
            self.assertTrue(links.get_by_role('link', name=name).is_visible())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        page.set_viewport_size({'width': 1440, 'height': 960})
        self.assertTrue(page.locator('.lineage-cover').evaluate(
            'el=>el.offsetHeight+document.querySelector(".site-header").offsetHeight>=innerHeight'))
        self.assertEqual('h-tip', page.get_by_label('Trace one branch').input_value())
        self.assertTrue(page.locator('#history-r-fable2').is_visible())
        self.assertFalse(page.locator('#site-sidebar').is_visible())
        page.locator('#menu-toggle').click()
        self.assertTrue(page.locator('#site-sidebar').is_visible())
        page.keyboard.press('Escape')
        self.assertTrue(page.locator('#menu-toggle').evaluate('el=>el===document.activeElement'))
        page.get_by_label('Trace one branch').select_option('h-side')
        page.locator('[data-lineage-switch]').click()
        page.wait_for_url('**/paternal-timeline.html?branch=h-side')
        self.assertTrue(page.locator('#stage-r-fable4').is_visible())

    def test_full_width_reading_switches_themes_and_preserves_the_menu(self):
        page = self.page
        page.goto(self.base + 'paternal-evidence.html')
        self.assertFalse(page.locator('#site-sidebar').is_visible())
        self.assertEqual(4, page.locator('.line-totals a').count())
        chapter = page.locator('.line-nav a[href="#sources"]')
        self.assertTrue(page.locator('.site-header .line-nav').is_visible())
        chapter.focus()
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator('.line-mast + .line-nav').wait_for()
        self.assertTrue(chapter.evaluate('el=>el===document.activeElement'))
        page.set_viewport_size({"width": 1440, "height": 960})
        page.locator('.site-header .line-nav').wait_for()
        self.assertTrue(chapter.evaluate('el=>el===document.activeElement'))
        page.get_by_role('button', name='Switch to light theme').click()
        page.reload()
        self.assertTrue(page.get_by_role('button', name='Switch to dark theme').is_visible())
        page.locator('.line-totals a[href="#roots"]').click()
        self.assertTrue(page.locator('#roots .line-disclosure').evaluate('el=>el.open'))
        page.locator('#menu-toggle').click()
        self.assertTrue(page.get_by_role('navigation', name='Main navigation').is_visible())
        page.keyboard.press('Escape')
        self.assertFalse(page.locator('#site-sidebar').is_visible())

    def test_readable_without_javascript(self):
        context = self.browser.new_context(java_script_enabled=False)
        try:
            page = context.new_page()
            page.goto(self.base + 'dna.html')
            self.assertEqual(['The genetic structure', 'Documentary lines', 'Interpretation'], page.locator('main h2').all_inner_texts())
            self.assertEqual(4, page.locator('.dna-tree a').count())
            self.assertTrue(page.locator('svg.dna-chain').is_visible())
            self.assertEqual(3, page.locator('table.dna-lines tbody tr').count())
            page.goto(self.base + 'dna/r-fable3.html')
            self.assertEqual(2, page.locator('table.dna-lines tbody tr').count())
        finally:
            context.close()

    def test_both_widths_pass_axe_without_sideways_scrolling(self):
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            for path in ('dna.html', 'dna/r-fable1.html', 'dna/r-fable3.html', 'paternal-timeline.html',
                         'paternal-lineage.html', 'ydna.html', 'paternal-evidence.html',
                         f'people/p-{_key("ada")}.html'):
                with self.subTest(width=width, path=path):
                    self.page.goto(self.base + path, wait_until='networkidle')
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    if path.startswith('dna'):
                        box = self.page.locator('svg.dna-chain').bounding_box()
                        self.assertLessEqual(box['x'] + box['width'], width)
                    if os.environ.get('GENEALOGY_AXE_PATH'):
                        self.assertEqual([], self.axe())


if __name__ == '__main__':
    unittest.main()

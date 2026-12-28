"""Opt-in browser contract: update priority in the catalogue — the line and chips under a name, the update sorts, the map disclosure."""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from genealogy.site import build_site

from test_catalogue_find_person import config  # tests/ is on the path under unittest discovery
from test_catalogue_updates import update_case, update_records

ROWS = "[...document.querySelectorAll('tr[data-person-id]')].filter(r => !r.hidden)"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1',
                     'Run make browser-check with the browser extra installed')
class CatalogueUpdatesBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        from test_scale import large_case
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        build_site(update_case(), config(), cls.root / 'updates')
        large = large_case()
        large.add_many(update_records())
        build_site(large, config(), cls.root / 'large')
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
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.context.close()
        self.assertEqual([], self.errors, 'Browser runtime errors')

    def open(self, query='', site='updates'):
        self.page.goto(self.base + site + '/catalogue.html' + query, wait_until='networkidle')
        self.page.locator('.pagination').wait_for()

    def ids(self):
        return self.page.evaluate(f"{ROWS}.map(r => r.dataset.personId)")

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

    def test_rows_built_from_the_data_match_the_written_rows(self):
        # A large site writes its first page (Ada to Jory come before "Person 0000"); the script rebuilds every row, line and chips included.
        self.open(site='large')
        rows = "rows => rows.map(r => [r.dataset.personId, r.innerHTML])"
        written = self.page.evaluate("async () => { const doc = new DOMParser().parseFromString(await (await fetch('catalogue.html')).text(), 'text/html');"
                                     f" return ({rows})([...doc.querySelectorAll('tr[data-person-id]')]); }}")
        live = self.page.evaluate(f"({rows})({ROWS})")
        self.assertEqual(written, live)
        ada = self.page.locator('[data-person-id="f01"] td').first
        self.assertEqual('Needs updated on FableTree · significance 55', ada.locator('.update-line').inner_text())
        self.assertEqual(['father added', 'spouse now Strongly supported 90%'], [t.strip('✓~?○✕ ') for t in ada.locator('.update-chip').all_inner_texts()])
        self.assertEqual(6, sum('update-line' in html for _, html in written))

    def test_profiles_column_follows_pagination_and_grouping_without_losing_updates(self):
        self.open('?groupLocation=1', site='large')
        page = self.page
        group = page.get_by_role('combobox', name='Group by', exact=True)
        self.assertEqual('location', group.input_value())
        toggle = page.get_by_role('button', name='Show profiles & updates')
        toggle.focus()
        page.keyboard.press('Enter')
        self.assertEqual('true', page.locator('[data-toggle-profiles]').get_attribute('aria-expanded'))
        self.assertEqual(9, page.locator('.catalogue-table thead th').count())
        self.assertEqual('9', page.locator('tbody tr.group th').first.get_attribute('colspan'))
        self.assertTrue(page.locator('tbody tr[data-person-id]').first.locator('.catalogue-profiles .record-id').is_visible())
        group.select_option('none')
        ada = page.locator('[data-person-id="f01"]')
        self.assertEqual('Needs updated on FableTree · significance 55',
                         ada.locator('td.catalogue-profiles .update-line').inner_text())
        self.assertEqual(2, ada.locator('td.catalogue-profiles .update-chip').count())
        page.locator('.pagination').get_by_role('button', name='Next').click()
        self.assertEqual(9, page.locator('tbody tr[data-person-id]').first.locator('td').count())
        page.set_viewport_size({'width': 390, 'height': 844})
        page.get_by_role('button', name='Hide profiles & updates').click()
        self.assertEqual(8, page.locator('.catalogue-table thead th').count())
        page.locator('.pagination').get_by_role('button', name='Previous').click()
        self.assertTrue(ada.locator('.record-id').is_hidden())
        self.assertEqual(8, ada.locator('td').count())
        toggle.click()
        self.assertEqual(2, ada.locator('td.catalogue-profiles .update-chip').count())
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 391)
        self.axe()

    def test_the_update_sorts(self):
        self.open()
        sort = self.page.get_by_label('Sort results')
        for value, expected in (
                # Pending father changes first (Jory 70, Ada 55, Finn none), then other pending changes (Dov 70, Bram 55, Hugo none), then name order.
                ('priority', ['f10', 'f01', 'f06', 'f04', 'f02', 'f08', 'f03', 'f05', 'f07', 'f09']),
                ('significance', ['f04', 'f10', 'f01', 'f02', 'f03', 'f05', 'f06', 'f07', 'f08', 'f09']),
                # Ada's new father is documented, Finn's probable, Jory's possible (his disproved one ranks lower); the rest by name.
                ('father-changes', ['f01', 'f06', 'f10', 'f02', 'f03', 'f04', 'f05', 'f07', 'f08', 'f09'])):
            sort.select_option(value)
            self.assertEqual(expected, self.ids(), value)
            self.assertEqual({'sort': value}, self.query())
            self.page.reload(wait_until='networkidle')
            self.assertEqual(value, sort.input_value())
            self.assertEqual(expected, self.ids(), value)
        # After Best match, which is offered with a query.
        self.page.get_by_role('searchbox', name='Search people').fill('fable')
        labels = sort.locator('option').evaluate_all('o => o.filter(n => !n.hidden).map(n => n.textContent)')
        self.assertEqual(['Best match', 'Update priority: new fathers first', 'Update significance', 'Father changes: highest confidence', 'Name A–Z'], labels[:5])

    def test_pending_profile_totals_and_father_filters(self):
        self.open()
        page = self.page
        page.locator('#profile-updates').get_by_role('link', name='See all 6 profiles').click()
        totals = page.get_by_role('navigation', name='Father amendment totals')
        self.assertTrue(totals.is_visible())
        self.assertEqual(6, len(self.ids()))
        totals.get_by_role('link', name='2 replaced').click()
        page.locator('.pagination').wait_for()
        self.assertEqual(['f06', 'f10'], sorted(self.ids()))
        self.assertEqual('replace', self.query()['change_action'])
        totals.get_by_role('link', name='1 confidence change').click()
        page.locator('.pagination').wait_for()
        self.assertEqual(['f10'], self.ids())
        self.open('?needsUpdate=1&changeRelationship=father&changeAction=topology&changeConfidence=confident')
        self.assertEqual(['f01'], self.ids())

    def test_keyboard_map_disclosure_preserves_the_table(self):
        for width in (1440, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.open()
                page = self.page
                toggle = page.get_by_role('button', name='Map of results Expand map')
                self.assertEqual('false', toggle.get_attribute('aria-expanded'))
                view = page.locator(f'#{toggle.get_attribute("aria-controls")}')
                self.assertFalse(view.is_visible())
                self.assertTrue(page.locator('[data-catalogue]').is_visible())
                self.axe()
                toggle.press('Enter')
                expanded = page.get_by_role('button', name='Map of results Collapse map')
                self.assertEqual('true', expanded.get_attribute('aria-expanded'))
                self.assertTrue(expanded.evaluate('b => b === document.activeElement'))
                self.assertTrue(view.is_visible())
                self.assertTrue(page.locator('[data-catalogue]').is_visible())
                self.assertEqual({'view': 'map'}, self.query())
                self.axe()
                expanded.press('Space')
                self.assertEqual('false', toggle.get_attribute('aria-expanded'))
                self.assertFalse(view.is_visible())
                self.assertTrue(page.locator('[data-catalogue]').is_visible())
                self.assertEqual({}, self.query())
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width + 1)

    def test_without_javascript_the_line_and_chips_are_written(self):
        context = self.browser.new_context(java_script_enabled=False)
        try:
            page = context.new_page()
            page.goto(self.base + 'updates/catalogue.html')
            ada = page.locator('[data-person-id="f01"] td').first
            self.assertEqual('Needs updated on FableTree · significance 55', ada.locator('.update-line').inner_text())
            self.assertEqual(2, ada.locator('a.update-chip').count())
            self.assertEqual(0, page.locator('[data-person-id="f07"] .update-line').count())
        finally:
            context.close()


if __name__ == '__main__':
    unittest.main()

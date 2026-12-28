"""Opt-in browser checks for the page shell: search shortcuts, overlay results, sections and the phone menu."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

from genealogy.case import CaseStore
from genealogy.config import ProjectConfig
from genealogy.site import build_site

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get('GENEALOGY_BROWSER_TESTS') == '1', 'Run make browser-check with the browser extra installed')
class BrowserShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        config = ProjectConfig.load(ROOT / 'examples/demo/genealogy.toml')
        build_site(CaseStore(ROOT / 'examples/demo/cases').load(config.default_case), config, cls.root)
        cls.dossier = next((cls.root / 'people').glob('p-*.html')).as_uri()
        cls.pw = sync_playwright().start()
        executable = os.environ.get('GENEALOGY_BROWSER_EXECUTABLE')
        cls.browser = cls.pw.chromium.launch(headless=True, **({'executable_path': executable} if executable else {}))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width': 1280, 'height': 900})

    def tearDown(self):
        self.page.close()

    def box(self):
        return self.page.get_by_role('searchbox', name='Search the site')

    def focused(self):
        return self.box().evaluate('i => i === document.activeElement')

    def test_slash_and_command_k_move_to_the_search(self):
        self.page.goto(self.dossier)
        key = self.page.locator('.site-search-key')
        self.assertTrue(key.is_visible())
        self.assertEqual('true', key.get_attribute('aria-hidden'))
        self.assertIn('Control+K', self.box().get_attribute('aria-keyshortcuts'))
        self.page.keyboard.press('/')
        self.assertTrue(self.focused())
        self.assertFalse(key.is_visible())  # the hint steps aside while the box has focus
        # Typed inside the box, / is a character, not the shortcut.
        self.page.keyboard.type('a/b')
        self.assertEqual('a/b', self.box().input_value())
        self.page.locator('main a').first.focus()
        self.page.keyboard.press('ControlOrMeta+k')
        self.assertTrue(self.focused())
        # The shortcut selects what was typed, so typing replaces it.
        self.page.keyboard.type('Alder')
        self.assertEqual('Alder', self.box().input_value())

    def test_search_and_notebook_dialogs_restore_focus_at_both_widths(self):
        self.page.goto(self.dossier)
        search = self.page.locator('dialog.search-palette')
        notebook = self.page.locator('dialog.saved-people-panel')
        for width in (1440, 390):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.assertEqual(60 if width == 1440 else 54, self.page.locator('.site-header').bounding_box()['height'])
            self.page.locator('.notebook-toggle').click()
            self.assertTrue(notebook.evaluate('el => el.matches(":modal")'))
            self.page.keyboard.press('ControlOrMeta+k')
            self.assertFalse(notebook.is_visible())
            self.assertTrue(search.evaluate('el => el.matches(":modal")'))
            self.assertTrue(self.focused())
            self.box().fill('')
            self.assertEqual(4, search.locator('.search-start a:visible').count())
            self.assertIn('records.html', search.locator('.search-footer a').last.get_attribute('href'))
            self.box().fill('Alder')
            search.locator('.site-search-results:not([hidden])').wait_for()
            rect = search.bounding_box()
            self.assertAlmostEqual(rect['x'] + rect['width'] / 2, width / 2, delta=1)
            self.assertLessEqual(search.locator('.site-search-panel').evaluate('el => el.getBoundingClientRect().bottom'), 900)
            search.get_by_role('button', name='Close search').click()
            self.assertTrue(self.focused())
            self.assertEqual('Alder', self.box().input_value())
            self.box().click()
            self.assertTrue(search.is_visible())
            self.page.mouse.click(4, 4)
            self.assertFalse(search.is_visible())
            self.assertTrue(self.focused())

    def test_arrow_keys_can_open_a_starting_point_before_searching(self):
        self.page.goto(self.dossier)
        self.page.keyboard.press('ControlOrMeta+k')
        starts = self.page.locator('.search-start a')
        self.box().press('ArrowDown')
        self.assertTrue(starts.first.evaluate('a => a === document.activeElement'))
        self.page.keyboard.press('ArrowUp')
        self.assertTrue(self.focused())
        self.box().press('ArrowUp')
        self.assertTrue(starts.last.evaluate('a => a === document.activeElement'))
        self.page.keyboard.press('ArrowDown')
        self.assertTrue(self.focused())
        self.box().press('ArrowDown')
        self.page.keyboard.press('Enter')
        self.page.wait_for_url('**/catalogue.html')

    def test_results_open_over_the_page_without_moving_it(self):
        self.page.goto(self.dossier)
        heading = self.page.locator('h1').bounding_box()
        self.box().fill('Alder')
        results = self.page.locator('.site-search-results:not([hidden])')
        results.wait_for()
        self.assertEqual(heading, self.page.locator('h1').bounding_box())
        panel = self.page.locator('.site-search-panel')
        self.assertEqual('absolute', panel.evaluate('p => getComputedStyle(p).position'))
        under = self.box().bounding_box()
        self.assertGreaterEqual(panel.bounding_box()['y'], under['y'] + under['height'])
        # The panel is on top: the point at its centre belongs to it.
        self.assertTrue(panel.evaluate('p => { const r = p.getBoundingClientRect(); return p.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }'))
        self.box().press('Escape')
        self.assertTrue(panel.is_hidden())

    def test_the_sections_and_the_phone_menu(self):
        self.page.goto(self.dossier)
        saved = self.page.locator('.site-header .notebook-toggle').bounding_box()
        self.assertLess(saved['width'], 100)
        self.assertLessEqual(saved['x'] + saved['width'], self.page.viewport_size['width'])
        sidebar = self.page.locator('.site-sidebar')
        self.assertEqual('true', sidebar.locator('a[data-view="people"]').get_attribute('aria-current'))
        self.assertTrue(sidebar.locator('#nav-people a[href$="queue.html"]').is_visible())
        research = sidebar.locator('button[aria-controls="nav-research"]')
        research.click()
        self.assertTrue(sidebar.locator('#nav-research a[data-view="candidate-matches"]').is_visible())
        research.click()
        self.assertEqual(0, sidebar.locator('a[data-view="tree"]').count())  # other sections load on demand
        places = sidebar.locator('button[aria-controls="nav-places"]')
        self.assertEqual('false', places.get_attribute('aria-expanded'))
        places.click()
        self.assertTrue(sidebar.locator('#nav-places a[href$="branches.html"]').is_visible())
        sidebar.locator('a[data-group="places"]').click()
        self.assertTrue(self.page.url.endswith('/branches.html'))
        self.assertEqual('page', sidebar.locator('a[data-view="branches"]').get_attribute('aria-current'))
        sidebar.locator('a[data-group="family"]').click()
        self.assertTrue(self.page.url.endswith('/tree.html'))
        self.assertEqual('page', sidebar.locator('a[data-view="tree"]').get_attribute('aria-current'))
        self.assertEqual(['Home', 'Family tree'], self.page.locator('.site-breadcrumb li').all_text_contents())
        self.page.set_viewport_size({'width': 390, 'height': 800})
        self.page.goto(self.dossier)
        nav = self.page.get_by_role('navigation', name='Main navigation')
        self.assertTrue(nav.is_hidden())
        self.assertTrue(self.box().is_visible())
        self.page.locator('#menu-toggle').click()
        self.assertTrue(nav.locator('a[data-group="records"]').is_visible())
        self.assertTrue(nav.get_by_role('link', name='Site map').is_visible())
        self.page.locator('.nav-close').click()
        self.box().fill('Alder')
        self.page.locator('.site-search-results:not([hidden])').wait_for()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 391)

    def test_without_javascript_the_menu_is_open_on_a_phone(self):
        context = self.browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 800})
        try:
            page = context.new_page()
            page.goto(self.dossier)
            self.assertTrue(page.get_by_role('navigation', name='Main navigation').locator('a[data-group="family"]').is_visible())
            self.assertTrue(page.locator('#menu-toggle').is_hidden())
            self.assertTrue(page.locator('.site-search-panel').is_hidden())
        finally:
            context.close()

    def open_phone_menu(self):
        self.page.set_viewport_size({'width': 390, 'height': 800})
        self.page.goto(self.dossier)
        toggle = self.page.locator('#menu-toggle')
        toggle.click()
        self.assertEqual('true', toggle.get_attribute('aria-expanded'))
        return toggle

    def test_phone_menu_escape_returns_focus_to_toggle(self):
        toggle = self.open_phone_menu()
        self.page.locator('.site-sidebar a').first.focus()
        self.page.keyboard.press('Escape')
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))
        self.assertTrue(toggle.evaluate('i => i === document.activeElement'))

    def test_phone_menu_closes_on_outside_interaction(self):
        toggle = self.open_phone_menu()
        self.page.locator('.nav-scrim').click(position={'x': 380, 'y': 8})
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))
        self.assertTrue(self.page.locator('.site-sidebar').evaluate("i => !i.classList.contains('menu-open')"))

    def test_phone_menu_closes_when_navigation_starts(self):
        toggle = self.open_phone_menu()
        link = self.page.locator('.site-sidebar a').first
        link.click()
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))

    def test_phone_menu_state_syncs_across_breakpoint_resize(self):
        toggle = self.open_phone_menu()
        self.page.set_viewport_size({'width': 800, 'height': 800})
        self.page.wait_for_timeout(50)
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))
        self.page.set_viewport_size({'width': 640, 'height': 800})
        self.page.wait_for_timeout(50)
        self.assertEqual('false', toggle.get_attribute('aria-expanded'))
        toggle.click()
        self.assertEqual('true', toggle.get_attribute('aria-expanded'))


if __name__ == '__main__':
    unittest.main()

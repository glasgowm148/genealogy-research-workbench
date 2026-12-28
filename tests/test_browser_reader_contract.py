"""Measure the current fictional demo against the Glasgow layout at both widths."""
import os
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urldefrag, urlsplit

from tools.build_demo import build_demo
from tools.compare_reader import PROFILE_FOCUS
from tools.compare_rendered import MEASURE, SIZES, local_reader, page_url
from tools.reader_contract import CONTRACT, examples, load, mismatches


@unittest.skipUnless(os.environ.get("GENEALOGY_BROWSER_TESTS") == "1", "Run make browser-check")
class ReaderLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "demo"
        build_demo(root)
        cls.examples = list(examples(root, load(CONTRACT)))
        cls.host = cls.enterClassContext(local_reader(root))
        runtime = cls.enterClassContext(sync_playwright())
        browser = runtime.chromium.launch(headless=True, timeout=20000)
        cls.addClassCleanup(browser.close)
        context = browser.new_context(service_workers="block", reduced_motion="reduce", accept_downloads=False)
        cls.addClassCleanup(context.close)

        def local(route):
            url = urlsplit(route.request.url)
            if url.scheme == "http" and url.netloc == cls.host and route.request.method == "GET":
                route.continue_(headers={**route.request.headers, "X-Reader-Check": "1"})
            else:
                route.abort()

        context.route("**/*", local)
        context.route_web_socket("**/*", lambda socket: socket.close())
        cls.page = context.new_page()
        cls.addClassCleanup(cls.page.close)

    def verify(self, index):
        width, height = SIZES[index]
        page = self.page
        page.set_viewport_size({"width": width, "height": height})
        for section, path, styles in self.examples:
            with self.subTest(section=section, width=width):
                url = page_url(self.host, path)
                if section in PROFILE_FOCUS:
                    url += "#" + PROFILE_FOCUS[section]
                # Successive embedded sections can share one dossier. A
                # fragment-only navigation has no new HTTP response.
                previous = page.url
                response = page.goto(url, wait_until="load", timeout=15000)
                if response is None:
                    self.assertEqual(urldefrag(previous).url, urldefrag(url).url)
                    self.assertEqual(page.url, url)
                else:
                    self.assertTrue(response.ok)
                page.wait_for_function("""() => document.readyState === 'complete'
                    && !document.querySelector('meta[http-equiv="refresh" i]')""", timeout=10000)
                self.assertEqual(urlsplit(page.url).netloc, self.host)
                differences = list(mismatches(page.evaluate(MEASURE), styles[index]))
                self.assertFalse(differences, f"{section} at {width}px: " + ", ".join(differences))

    def test_desktop(self):
        self.verify(0)

    def test_phone(self):
        self.verify(1)

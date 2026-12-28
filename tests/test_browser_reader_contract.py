"""Measure the current fictional demo against the Glasgow layout at both widths."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urldefrag, urlsplit
from urllib.request import url2pathname
from zipfile import ZipFile

from tools.build_demo import archive_demo, build_demo
from tools.compare_reader import PROFILE_FOCUS
from tools.compare_rendered import MEASURE, SIZES, capture_view, local_reader, page_url, profile_panel
from tools.reader_contract import CONTRACT, examples, load, mismatches


@unittest.skipUnless(os.environ.get("GENEALOGY_BROWSER_TESTS") == "1", "Run make browser-check")
class ReaderLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        work = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        built, package = work / "demo", work / "alderwick.zip"
        _, checked = build_demo(built)
        archive_demo(built, checked, package)
        with ZipFile(package) as archive:
            archive.extractall(work / "Offline study")
        root = cls.extracted = (work / "Offline study/alderwick").resolve()
        index = json.loads((root / "data/people-index.json").read_text())
        cls.iona = next(r["html_url"] for r in index if r["id"] == "person:iona")
        cls.examples = list(examples(root, load(CONTRACT)))
        cls.host = cls.enterClassContext(local_reader(root))
        runtime = cls.enterClassContext(sync_playwright())
        browser = runtime.chromium.launch(headless=True, timeout=20000)
        cls.addClassCleanup(browser.close)
        context = browser.new_context(service_workers="block", reduced_motion="reduce", accept_downloads=True)
        cls.addClassCleanup(context.close)

        def local(route):
            url = urlsplit(route.request.url)
            if url.scheme == "http" and url.netloc == cls.host and route.request.method == "GET":
                route.continue_(headers={**route.request.headers, "X-Reader-Check": "1"})
            elif (url.scheme == "file" and not url.netloc and route.request.method == "GET"
                  and Path(url2pathname(url.path)).resolve().is_relative_to(root)):
                route.continue_()
            else:
                route.abort()

        context.route("**/*", local)
        context.route_web_socket("**/*", lambda socket: socket.close())
        cls.page = context.new_page()
        cls.addClassCleanup(cls.page.close)

    def verify(self, index):
        width, height = SIZES[index]
        page = self.page
        capture = os.environ.get("GENEALOGY_LAYOUT_DIR")
        observed = {}
        if capture:
            Path(capture).mkdir(parents=True, exist_ok=True)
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
                selector = None
                if section in PROFILE_FOCUS:
                    selector = profile_panel(page, PROFILE_FOCUS[section])
                    page.locator(selector).first.evaluate("el => el.scrollIntoView({block: 'start'})")
                measured = page.evaluate(MEASURE, selector)
                if capture:
                    if selector:
                        measured["scope"] = "profile"
                    measured["viewport"] = capture_view(page, Path(capture), section, width, "reader")
                    observed[section] = measured
                differences = list(mismatches(measured, styles[index]))
                self.assertFalse(differences, f"{section} at {width}px: " + ", ".join(differences))
        if capture:
            (Path(capture) / f"{width}.json").write_text(json.dumps(observed, sort_keys=True), encoding="utf-8")

    def test_desktop(self):
        self.verify(0)

    def test_phone(self):
        self.verify(1)

    def test_extracted_demo_search_and_source_image_work_without_a_server(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        network = []

        def request(event):
            if urlsplit(event.url).scheme in ("http", "https"):
                network.append(event.resource_type)

        page.on("request", request)
        try:
            page.goto((self.extracted / "index.html").as_uri())
            box = page.get_by_role("searchbox", name="Search the site")
            box.fill("Iona Harrow")
            page.locator(".site-search-results a").first.wait_for()
            box.press("Enter")
            page.wait_for_url((self.extracted / self.iona).as_uri())
            image = page.locator(".profile-document img").first
            image.scroll_into_view_if_needed()
            self.assertGreater(image.evaluate("async img => {await img.decode(); return img.naturalWidth}"), 1)
            image.click()
            page.wait_for_url("**/references/r-*.html")
            self.assertEqual("file", urlsplit(page.url).scheme)
            self.assertFalse(network)
        finally:
            page.remove_listener("request", request)

    def test_offline_profile_draft_matches_the_public_download(self):
        entry, = load(self.extracted / "data/profile-suggestions.json")["people"]
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto((self.extracted / entry["review_url"]).as_uri())
        page.get_by_text("Complete sourced profile draft", exact=True).click()
        field = page.get_by_role("textbox", name="WikiTree draft")
        field.wait_for(timeout=5000)
        self.assertTrue(field.evaluate("e => e.readOnly"))
        self.assertEqual(entry["draft_wikitext"], field.input_value())
        with page.expect_download(timeout=5000) as result:
            page.get_by_role("button", name="Download WikiTree draft").click()
        self.assertEqual("profile-draft.txt", result.value.suggested_filename)
        self.assertEqual(entry["draft_wikitext"], result.value.path().read_text(encoding="utf-8-sig"))
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_former_profile_bookmark_preserves_the_query_and_family_section(self):
        suffix = "?reading=full#family-heading"
        self.page.goto(page_url(self.host, "people/iona-harrow.html") + suffix)
        self.page.wait_for_url(page_url(self.host, self.iona) + suffix)
        self.assertIn("Iona Harrow", self.page.locator(".dossier-hero h1").inner_text())
        self.assertTrue(self.page.locator("#family-heading").is_visible())

    def test_authored_profile_preserves_the_parent_grade_and_distinct_tree_views(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(page_url(self.host, self.iona))
        hero = page.locator(".dossier-hero")
        parent = hero.locator(".profile-parent a")
        self.assertIn("Otis Harrow", parent.inner_text())
        self.assertIn("Probable (78%)", parent.inner_text())
        self.assertEqual(1, hero.locator('a[href*="view=atlas"]').count())
        self.assertIn("view=branches", hero.get_by_text("Explore family", exact=True).get_attribute("href"))
        self.assertTrue(page.locator("#overview .recorded-sex").is_visible())
        hero.get_by_text("More profile links").click()
        self.assertTrue(hero.get_by_role("link", name="Compare", exact=True).is_visible())
        parent.click()
        self.assertTrue(page.url.endswith("#family-question"))
        self.assertIn("Probable (78%)", page.locator("#family-question").inner_text())

    def test_change_log_bookmarks_preserve_both_reading_orders(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        for path, expected in (("changes/index.html", "latest-research"), ("changes.html", "release-history")):
            page.goto(page_url(self.host, path))
            first = page.locator("#release-history, #latest-research").first
            self.assertEqual(expected, first.get_attribute("id"))
            self.assertEqual(1, page.locator("#release-history").count())
            page.locator('#latest-research a[href="#release-history"]').click()
            self.assertEqual("release-history", page.locator(":target").get_attribute("id"))

    def test_uncited_records_filter_export_and_return_to_the_source(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(page_url(self.host, "records.html"))
        page.locator('main a[href="source-records.html"]').first.click()
        section = page.locator('[data-directory="source-records"]')
        section.locator('[name="type"]').select_option("Notice")
        section.locator('[name="from"]').fill("1820")
        section.locator('[name="q"]').fill("quay")
        section.locator(".reader-count", has_text="1 of 3 entries").wait_for(timeout=5000)
        self.assertEqual(1, section.locator(".reader-list > li").count())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 391)
        with page.expect_download(timeout=5000) as result:
            section.get_by_text("Export matching entries").click()
        rows = json.loads(result.value.path().read_text())
        self.assertEqual(["New ferry timetable for the East Quay"], [row["title"] for row in rows])
        page.reload()
        section.locator(".reader-count", has_text="1 of 3 entries").wait_for(timeout=5000)
        section.get_by_text(rows[0]["title"]).click()
        page.wait_for_url("**/sources.html#*", timeout=5000)
        card = page.locator('article[data-source-id="src:gazette"]')
        self.assertIn("Repairs to the harbour steps", card.inner_text())

    def test_record_search_finds_an_uncited_entry_by_its_own_place_and_date(self):
        page = self.page
        page.set_viewport_size({"width": 1440, "height": 960})
        page.goto(page_url(self.host, "records.html"))
        filters = page.locator("[data-records-filters]")
        filters.locator("[name=place]").fill("East Quay")
        filters.locator("[name=year_from]").fill("1821")
        filters.locator("[name=year_to]").fill("1821")
        filters.locator("[name=q]").fill("ferry")
        result = page.locator(".reference-summary li", has_text="New ferry timetable")
        result.get_by_role("link").wait_for(timeout=5000)
        self.assertIn("Uncited record", result.inner_text())
        self.assertEqual("1", page.locator("#other-refs span").inner_text())
        result.get_by_role("link").click()
        section = page.locator('[data-directory="source-records"]')
        section.locator(".reader-count", has_text="1 of 3 entries").wait_for(timeout=5000)
        self.assertIn("record=record%3Aferry", page.url)
        page.get_by_role("button", name="Show all items").click()
        self.assertNotIn("record=", page.url)
        self.assertEqual(3, section.locator(".reader-list > li").count())

"""Local rendered comparisons stay within the browser runner's single working tab."""
from contextlib import ExitStack
from http.client import HTTPConnection
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import Mock

from tools.compare_reader import compare
from tools.compare_review import review
from tools.compare_rendered import SIZES, capture_name, comparison_suite, differences, fragment_owner, local_file, local_reader, page_url, sample_pairs


def captured_review(root, jpeg):
    old, new, shots = (root / name for name in ("old", "new", "local views"))
    for folder in (old, new, shots):
        folder.mkdir(parents=True)
    (old / "people").mkdir()
    (new / "people").mkdir()
    (new / "people/index.html").write_text("<h1>People</h1>")
    (new / "data").mkdir()
    (new / "data/entry-points.json").write_text('{"people/":"catalogue.html"}')
    for file in (old / "index.html", new / "index.html", old / "people/index.html", new / "catalogue.html"):
        file.write_text("<h1>Invented reader</h1>")
    files, layout, page = (root / name for name in ("files.json", "layout.json", "index.html"))
    files.write_text(json.dumps(compare(old, new)))
    views = {}
    for section, _, _ in sample_pairs(old, new):
        views[section] = {}
        for width, _ in SIZES:
            pair = views[section][str(width)] = {}
            for side in ("reference", "reader"):
                filename = capture_name(section, width, side)
                (shots / filename).write_bytes(jpeg)
                pair[side] = {"counts": {}, "overflow": 0, "viewport": filename}
    layout.write_text(json.dumps(views))
    review(old, new, files, layout, page, screenshots=shots)
    return (old, new, files, layout, page), shots


class RenderedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old, self.new = self.root / "old", self.root / "new"
        for root in (self.old, self.new):
            (root / "people").mkdir(parents=True)
            (root / "index.html").write_text("<h1>Public home</h1>")
        (self.new / "data").mkdir()
        (self.new / "data/entry-points.json").write_text('{"people/":"catalogue.html"}')
        (self.old / "people/index.html").write_text("<h1>Directory</h1>")
        (self.new / "catalogue.html").write_text("<h1>Directory</h1>")
        for key in ("B", "A"):
            (self.old / f"people/Invented-{key}.html").write_text("<h1>Person</h1>")
            (self.new / f"people/p-{key}.html").write_text("<h1>Person</h1>")

    def test_public_identifiers_pair_the_same_people_and_report_only_counts(self):
        rows = []
        for key in ("A", "B"):
            before = {"id": f"Invented-{key}", "name": "Private Example",
                      "vitals": {"birth": {"date": "1817-07-04"}, "death": {"date": "BEF 1900"}}}
            after = {"id": f"local-{key}", "name": before["name"],
                     "external_ids": [{"system": "WikiTree", "value": before["id"].lower()}],
                     "html_url": f"people/p-{key}.html", "vitals": {"birth": {"date": "1817" if key == "A" else "1818"}}}
            before["vitals"]["birth"]["place"] = "Secret Harbour"
            if key == "A":
                after["vitals"]["birth"]["place"] = "Secret Harbour"
                before["relationships"] = {"parents": [{"id": "Invented-B", "status": "contradicted"}],
                                           "children": [{"id": "INVENTED-B"}, {"id": "Invented-B"}],
                                           "spouses": [{"id": "Invented-B"}, {"id": "Invented-Outside"}],
                                           "siblings": [{"id": "Invented-B", "status": "disproved"}]}
                after["relationships"] = {"parents": [{"id": "local-B", "status": "disproved"}],
                                          "children": [{"id": "local-B"}, {"id": "local-Outside"}],
                                          "siblings": [{"id": "local-B"}]}
            if key == "B":
                before["relationships"] = {"parents": [{"id": "Invented-A"}, {"id": "Invented-Outside"}]}
                after["relationships"] = {"parents": [{"id": "local-A"}], "spouses": [{"id": "local-A"}]}
            rows.append(after)
            (self.old / f"people/Invented-{key}.json").write_text(json.dumps(before))
            (self.new / f"people/p-{key}.json").write_text(json.dumps(after))
        # The previous size-based selection would pair Invented-A with B.
        (self.new / "people/p-B.html").write_text("<h1>Longer profile</h1>")
        index = self.new / "data/people-index.json"
        index.write_text(json.dumps(rows))
        self.assertIn(("People", "people/Invented-A.html", "people/p-A.html"), list(sample_pairs(self.old, self.new)))
        report = compare(self.old, self.new)
        self.assertEqual(report["profiles"], {
            "bookmarks": {"not_registered": 2},
            "matched": 2, "same_display_name": 2, "years": {"birth": {"same": 1, "different": 1}, "death": {"neither": 2}},
            "date_text": {"birth": {"different": 2}, "death": {"reference_only": 2}},
            "place_text": {"birth": {"same": 1, "reference_only": 1}, "death": {"neither": 2}},
            "parent_links": {"same": 1, "reference_only": 0, "reader_only": 0},
            "child_links": {"same": 1, "reference_only": 0, "reader_only": 0},
            "spouse_links": {"same": 0, "reference_only": 1, "reader_only": 1},
            "sibling_links": {"same": 0, "reference_only": 0, "reader_only": 1}})
        self.assertNotRegex(json.dumps(report), r"Invented-|local-[AB]|Private Example|1817|Secret Harbour")
        routes = self.new / "data/entry-points.json"
        links = json.loads(routes.read_text())
        links.update({"people/Invented-A.html": "people/p-A.html", "people/Invented-B.html": "people/p-A.html"})
        routes.write_text(json.dumps(links))
        bookmark = self.new / "people/Invented-A.html"
        bookmark.write_text('<script src="../assets/route.js"></script><main><a href="p-B.html">Other</a></main>')
        self.assertEqual({"broken": 1, "different_target": 1}, compare(self.old, self.new)["profiles"]["bookmarks"])
        bookmark.write_text('<script src="../assets/route.js"></script><main><a href="p-A.html">Current</a></main>')
        self.assertEqual({"broken": 1, "different_target": 1}, compare(self.old, self.new)["profiles"]["bookmarks"])
        (self.new / "assets").mkdir()
        (self.new / "assets/route.js").write_text("/* Fictional navigation script */")
        self.assertEqual({"redirected": 1, "different_target": 1}, compare(self.old, self.new)["profiles"]["bookmarks"])
        rows.append({**rows[0], "html_url": "people/p-C.html"})
        index.write_text(json.dumps(rows))
        self.assertEqual(compare(self.old, self.new)["profiles"]["matched"], 1)
        self.assertIn(("People", "people/Invented-B.html", "people/p-B.html"), list(sample_pairs(self.old, self.new)))
        rows[1]["html_url"] = "../outside.html"
        index.write_text(json.dumps(rows))
        self.assertEqual(compare(self.old, self.new)["profiles"]["matched"], 0)

    def test_captures_stay_local_and_must_match_the_selected_pair(self):
        args, shots = captured_review(self.root / "sample", b"jpeg")
        layout, output = args[-2:]
        html = output.read_text()
        self.assertIn("local%20views/", html)
        self.assertIn('class="compare"', html)
        self.assertNotIn('<img src=', html)
        with self.assertRaisesRegex(ValueError, "outside both"):
            review(*args, screenshots=args[0])
        file = next(shots.glob("*.jpg"))
        file.unlink()
        file.symlink_to(output)
        with self.assertRaisesRegex(ValueError, "Unexpected capture"):
            review(*args, screenshots=shots)
        file.unlink()
        file.write_bytes(b"jpeg")
        layout.write_text(layout.read_text().replace(file.name, "../outside.jpg"))
        with self.assertRaisesRegex(ValueError, "Unexpected capture"):
            review(*args, screenshots=shots)

    def test_only_local_public_files_may_be_served(self):
        roots = {"reference.invalid": self.old}
        self.assertEqual(self.old / "people/index.html", local_file(roots, "https://reference.invalid/people/?page=1"))
        self.assertEqual("https://reader.invalid/", page_url("reader.invalid", "index.html"))
        self.assertEqual("https://reader.invalid/an%20index.html", page_url("reader.invalid", "an index.html"))
        (self.old / ".hidden").write_text("withhold")
        (self.old / "escape").symlink_to(self.new, target_is_directory=True)
        for url in ("https://remote.invalid/", "file:///index.html", "https://reference.invalid/escape/",
                    "https://reference.invalid/%2e%2E/new/", "https://reference.invalid/.hidden",
                    "https://reference.invalid/%00", "https://reference.invalid@another.invalid/"):
            self.assertIsNone(local_file(roots, url))

    def test_isolated_origins_stream_only_requested_public_files_and_close(self):
        (self.old / "escape").symlink_to(self.new, target_is_directory=True)
        (self.new / "large.js").write_bytes(b"a" * 150_000)

        def fetch(host, path, headers=None):
            conn = HTTPConnection(host, timeout=2)
            try:
                conn.request("GET", path, headers=headers if headers is not None else {"X-Reader-Check": "1"})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()

        with local_reader(self.old) as first, local_reader(self.new) as second:
            self.assertNotEqual(first, second)
            self.assertEqual((200, b"<h1>Directory</h1>"), fetch(first, "/people/?page=1"))
            self.assertEqual((200, b"a" * 150_000), fetch(second, "/large.js"))
            self.assertEqual(403, fetch(first, "/", {})[0])
            self.assertEqual(403, fetch(first, "/", {"Host": second, "X-Reader-Check": "1"})[0])
            for path in ("/large.js", "/escape/large.js", "/%2e%2e/new/", "/data/"):
                self.assertEqual(404, fetch(first, path)[0])
        with self.assertRaises(ConnectionError):
            fetch(first, "/")

    def test_deterministic_public_samples_and_no_record_paths_in_report(self):
        self.assertEqual([("/", "index.html", "index.html"), ("People", "people/Invented-A.html", "people/p-A.html"),
                          ("people/", "people/index.html", "catalogue.html")],
                         list(sample_pairs(self.old, self.new)))
        owner, output = Mock(), self.root / "report.json"
        lease = owner.start.return_value.chromium.launch.return_value
        context = lease.new_context.return_value
        page = context.new_page.return_value
        page.evaluate.side_effect = lambda _: {"overflow": 0}
        page.screenshot.return_value = b"viewport"

        def visit(url, **kwargs):
            page.url = url
            return Mock(ok=True)

        page.goto.side_effect = visit
        captures = self.root / "local-views"
        (self.old / "index.html").write_bytes(b"z" * (2 * 1024 * 1024 + 1))
        (self.old / "people/index.html").write_bytes(b"a" * 600000)
        (self.new / "catalogue.html").write_bytes(b"b" * 600000)
        suite = comparison_suite(owner, [self.old, self.new, output], screenshots=captures)
        self.assertEqual(6, len({test.id() for test in suite}))
        result = unittest.TestResult()
        suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        context.new_page.assert_called_once()
        self.assertIs(lease.new_context.call_args.kwargs["preload_axe"], False)
        self.assertEqual(12, page.goto.call_count)
        budgets = [call.kwargs["timeout"] for call in page.goto.call_args_list]
        self.assertEqual([45000, 15000, 45000, 15000], budgets[-4:])
        self.assertEqual([15000] * 8, budgets[:-4])
        self.assertEqual(["commit", "load", "commit", "load"],
                         [call.kwargs["wait_until"] for call in page.goto.call_args_list[:4]])
        self.assertEqual(2, page.wait_for_load_state.call_count)
        page.wait_for_load_state.assert_called_with("load", timeout=90000)
        self.assertEqual(["loading large reference table", "loaded reference table"] * 2,
                         [call.args[0] for call in owner.snapshot.call_args_list])
        self.assertEqual(12, page.wait_for_function.call_count)
        self.assertIn('http-equiv="refresh"', page.wait_for_function.call_args.args[0])
        self.assertEqual({"390", "1440"}, set(json.loads(output.read_text())["People"]))
        self.assertNotIn("Invented", output.read_text())
        self.assertEqual(12, len(list(captures.glob("*.jpg"))))
        pair = json.loads(output.read_text())["People"]["390"]
        for side in ("reference", "reader"):
            self.assertEqual(b"viewport", (captures / pair[side]["viewport"]).read_bytes())
        self.assertNotEqual(pair["reader"]["viewport"], pair["reference"]["viewport"])
        lease.close.assert_called_once()

    def test_owner_can_close_both_servers_after_an_interrupted_comparison(self):
        owner = Mock(services=ExitStack())
        page = owner.start.return_value.chromium.launch.return_value.new_context.return_value.new_page.return_value
        page.goto.side_effect = KeyboardInterrupt()
        suite = comparison_suite(owner, [self.old, self.new, self.root / "report.json"])
        fixture = type(next(iter(suite)))
        self.addCleanup(fixture.doClassCleanups)
        try:
            with self.assertRaises(KeyboardInterrupt):
                suite.run(unittest.TestResult())
        finally:
            owner.services.close()
        self.assertEqual(2, len(fixture.hosts))
        for host in fixture.hosts:
            conn = HTTPConnection(host, timeout=1)
            try:
                with self.assertRaises(ConnectionError):
                    conn.connect()
            finally:
                conn.close()

    def test_populated_reader_examples_take_priority_over_empty_records(self):
        (self.new / "people/p-B.html").write_text("<h1>Person</h1><h2>Family</h2><h2>Timeline</h2>")
        self.assertIn(("People", "people/Invented-A.html", "people/p-B.html"), list(sample_pairs(self.old, self.new)))
        (self.old / "people/A-link.html").symlink_to(self.new / "people/p-B.html")
        (self.old / "places").symlink_to(self.new / "people", target_is_directory=True)
        self.assertNotIn("Places", [p[0] for p in sample_pairs(self.old, self.new)])
        self.assertEqual(["people/Invented-A.html"], [p[1] for p in sample_pairs(self.old, self.new) if p[0] == "People"])

    def test_authored_and_standard_profiles_are_compared_separately_including_their_bookmarks(self):
        fragment = "assets/research/fragments/invented-0123456789abcdef.html"
        (self.old / fragment).parent.mkdir(parents=True)
        (self.old / fragment).write_text('<div class="source-register"></div>')
        (self.old / "people/invented.html").write_text(f'<details data-r-fragment="/{fragment}"></details>')
        (self.old / "people/biography.html").write_text('<article data-reading-layout="compact"></article>')
        (self.new / "people/p-A.html").write_text('<section id="sources">Sources</section>')
        self.assertIn("Authored biographies", compare(self.old, self.new)["missing"])
        (self.new / "people/p-B.html").write_text(
            '<section id="sources"><h3 id="authored-notebook">Study</h3><section class="notebook-account"></section></section>')
        samples = {key: page for key, _, page in sample_pairs(self.old, self.new)}
        self.assertEqual("people/p-A.html", samples["People"])
        self.assertEqual("people/p-A.html", samples["Embedded source registers"])
        self.assertEqual("people/p-B.html", samples["Authored biographies"])

    def test_notebook_compares_an_authored_account_before_a_longer_register(self):
        folder = self.old / "assets/research/fragments"
        folder.mkdir(parents=True)
        source = folder / "live-0123456789abcdef.html"
        source.write_text('<details class="source-notebook">Family and records</details>')
        relative = source.relative_to(self.old).as_posix()
        group = "Embedded source notebooks"
        (self.new / "people/p-A.html").write_text('<details data-notebook="a">' + "Records " * 30 + "</details>")
        self.assertIn((group, relative, "people/p-A.html"), list(sample_pairs(self.old, self.new)))
        (self.new / "people/p-B.html").write_text(
            '<details data-notebook="b"><section class="notebook-account">Biography</section></details>')
        self.assertIn((group, relative, "people/p-B.html"), list(sample_pairs(self.old, self.new)))

    def test_local_review_links_the_compared_profile_and_requires_both_widths_and_a_complete_receipt(self):
        folder = self.old / "assets/research/fragments"
        folder.mkdir(parents=True)
        (folder / "live-0123456789abcdef.html").write_text('<details class="source-notebook">Family</details>')
        (self.new / "people/p-A.html").write_text('<details data-notebook="a" id="source-notebook">Study</details>')
        (self.new / "people/index.html").write_text("<h1>Directory</h1>")
        inventory, layout, receipt, output = (self.root / f for f in ("files.json", "layout.json", "test.json", "review.html"))
        inventory.write_text(json.dumps(compare(self.old, self.new)))
        args = self.old, self.new, inventory, layout, output
        item = {"reference": {"counts": {}, "heading": {"size": 24, "width": 300, "font": "<unsafe>"}},
                "reader": {"counts": {"button": 3}, "heading": {"size": 32, "width": 340}, "overflow": 0}}
        panels = {key: {"1440": item} for key, _, _ in sample_pairs(self.old, self.new)}
        layout.write_text(json.dumps(panels))
        with self.assertRaisesRegex(ValueError, "both viewport"):
            review(*args)
        for pair in panels.values():
            pair["390"] = item
        layout.write_text(json.dumps(panels))
        checks = {"complete": True, "passed_test_ids": ["test_focus"]}
        receipt.write_text(json.dumps(checks))
        with self.assertRaisesRegex(ValueError, "Browser receipt"):
            review(*args, receipt=receipt)
        checks["passed_test_ids"].extend(f"test_rendered_reader.{key}.{width}" for key in panels for width in panels[key])
        receipt.write_text(json.dumps(checks))
        review(*args, receipt=receipt, name="Example & study")
        doc = output.read_text()
        self.assertIn('href="new/people/p-A.html#source-notebook"', doc)
        self.assertIn("Example &amp; study", doc)
        self.assertIn("Type · Width", doc)
        self.assertIn("&lt;unsafe&gt;", doc)
        self.assertIn("<b>1</b>Browser tests passed", doc)
        for value in ("<unsafe>", "Invented-A", str(self.root)):
            self.assertNotIn(value, doc)
        for directory in (self.old, self.new):
            with self.assertRaisesRegex(ValueError, "outside both"):
                review(*args[:-1], directory / output.name)

    def test_retained_finding_uses_the_current_profile_only_when_the_entry_is_present(self):
        fragment = "assets/research/fragments/harbour-0123456789abcdef.html"
        path = self.old / fragment
        path.parent.mkdir(parents=True)
        finding = '<details class="research-finding" id="research-note-abc1"><summary>Register</summary></details>'
        path.write_text(finding)
        owner = self.old / "people/harbour.html"
        header = '<span id="research"></span><h2>Findings</h2>'
        owner.write_text(header + finding.replace("abc1", "abc2"))
        self.assertIsNone(fragment_owner(self.old, fragment))
        owner.write_text(header + finding)
        self.assertEqual(("people/harbour.html", True), fragment_owner(self.old, fragment))
        owner.write_text(header + f'<details data-r-fragment="/{fragment}"></details>')
        self.assertEqual(("people/harbour.html", False), fragment_owner(self.old, fragment))

    def test_profile_comparison_requires_a_draft_and_prefers_a_live_disclosure(self):
        folder = self.old / "assets/research/fragments"
        folder.mkdir(parents=True)
        for name in ("earlier", "live"):
            (folder / f"{name}-0123456789abcdef.html").write_text(
                '<details><section class="profile-update-panel">Draft</section></details>')
        relative = "assets/research/fragments/live-0123456789abcdef.html"
        (self.old / "people/live.html").write_text(
            f'<h1>Public profile</h1><details data-r-fragment="/{relative}"></details>')
        group = "Embedded profile comparisons"
        self.assertNotIn(group, [row[0] for row in sample_pairs(self.old, self.new)])
        (self.new / "people/p-B.html").write_text('<h1>Profile</h1><details class="profile-update-disclosure"></details>')
        (self.new / "people/p-A.html").write_text('<h1>Long profile without a comparison</h1>' * 80)
        self.assertIn((group, relative, "people/p-B.html"), list(sample_pairs(self.old, self.new)))

    def test_a_directory_redirect_never_substitutes_for_a_branch(self):
        (self.old / "dna/branch").mkdir(parents=True)
        (self.old / "dna/branch/index.html").write_text("<h1>Branch</h1>")
        (self.new / "dna").mkdir()
        (self.new / "dna/index.html").write_text('<meta http-equiv="refresh" content="0;url=../ydna.html">')
        self.assertNotIn("Public branches", [p[0] for p in sample_pairs(self.old, self.new)])
        (self.new / "dna/r-fable1.html").write_text("<h1>Fictional branch</h1>")
        self.assertIn(("Public branches", "dna/branch/index.html", "dna/r-fable1.html"),
                      list(sample_pairs(self.old, self.new)))

    def test_mark_layout_changes_separately_from_page_length(self):
        old = {"main": {"height": 2430}, "heading": {"size": 36, "x": 44}, "rail": {"x": 1}}
        new = {"main": {"height": 960}, "heading": {"size": 30, "x": 44}}
        self.assertEqual({"heading": ["size"], "rail": ["visibility"]}, differences(old, new))

    def test_rejects_captures_in_public_output(self):
        for root in (self.old, self.new):
            with self.assertRaisesRegex(ValueError, "outside"):
                comparison_suite(Mock(), [self.old, self.new, self.root / "report.json"], screenshots=root / "views")

    def test_rejects_a_report_in_either_public_reader(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            comparison_suite(Mock(), [self.old, self.new, self.new / "report.json"])

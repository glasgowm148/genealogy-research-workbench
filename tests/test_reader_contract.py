"""The committed baseline includes aggregate code checksums and no record content."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.reader_contract import CONTRACT, examples, load, metrics, mismatches, reader_sources, reference_style, snapshot, source_changes


class ReaderContractTests(unittest.TestCase):
    @patch("tools.reader_contract.subprocess.check_output")
    def test_code_drift_is_detected_without_reading_blobs_or_storing_paths(self, git):
        def tree(*paths):
            return b"".join(b"100644 blob abc\ttools/" + name + b"\0" for name in paths)
        script = b"site_sources/performance/site.js"
        git.return_value = tree(script, b"layout.css", b"build_study_pages.py", b"repair_map_legacy_routes.py",
                                b"site_routes.py", b"render_transcription_compact_cards.py",
                                b"study_place_links.py", b"publish_wikitree_redirect_aliases.py")
        sources = reader_sources(Path("repo"))
        self.assertEqual([1, 1, 6], [value[0] for value in sources.values()])
        self.assertNotIn("site.js", json.dumps(sources))
        git.return_value += tree(b"study_stories/Private.json", b"check_sources_page.js", b"private/notes.js")
        self.assertEqual(sources, reader_sources(Path("repo")))
        git.return_value = git.return_value.replace(b"abc\ttools/" + script, b"def\ttools/" + script)
        changed = reader_sources(Path("repo"))
        self.assertEqual(["scripts"], [key for key in sources if sources[key] != changed[key]])

    def test_layout_comparison_ignores_content_length_but_flags_heading_sidebar_and_overflow(self):
        raw = {"heading": {"x": 34, "y": 38, "height": 65, "color": "green", "size": 34, "line": 44,
                           "weight": 400, "font": "Georgia", "text": "Fictional Secret"},
               "header": None, "rail": None, "overflow": 0}
        expected = metrics(raw)
        self.assertNotIn("Fictional Secret", json.dumps(expected))
        raw["heading"]["height"] += 60
        self.assertEqual([], list(mismatches(raw, expected)))
        raw["heading"]["size"] += 1
        raw["overflow"] = 5
        raw["rail"] = {"x": 0, "y": 0, "width": 100, "background": "green", "color": "white"}
        self.assertEqual(len(list(mismatches(raw, expected))), 3)

    @patch("tools.reader_contract.tracked_groups", return_value={"/"})
    def test_staged_and_published_sources_require_an_exact_reviewed_revision(self, tracked):
        first = {"builders": [2, "a"], "scripts": [1, "b"]}
        other = {"builders": [2, "c"], "scripts": [1, "d"]}
        inventory = {"comparison": [{"section": "/", "target": "index.html"}], "missing": []}
        views = {"/": {size: {"reference": {}} for size in ("1440", "390")}}
        with patch("tools.reader_contract.reader_sources", side_effect=(first, other)):
            data = snapshot(inventory, views, Path("local"), Path("public"))
        for sources in (first, other):
            self.assertEqual([], source_changes(sources, data))
        self.assertEqual(["builders"], source_changes({**first, "builders": other["builders"]}, data))
        self.assertEqual(["scripts"], source_changes({"builders": first["builders"]}, data))
        tracked.side_effect = [{"/"}, {"/", "records/"}]
        with patch("tools.reader_contract.reader_sources", return_value=first), self.assertRaisesRegex(ValueError, "routes"):
            snapshot(inventory, views, Path("local"), Path("public"))

    @patch("tools.reader_contract.reader_sources", lambda repo: {})
    @patch("tools.reader_contract.tracked_groups", return_value={"/"})
    def test_cannot_record_unmapped_sections_or_record_paths(self, _):
        layout = {"reference": {"heading": None, "header": None, "rail": None, "name": "Private"}}
        views = {"/": {"390": layout, "1440": layout}}
        record = {"section": "/", "target": "index.html"}
        inventory = {"comparison": [record], "missing": []}
        self.assertNotIn("Private", json.dumps(snapshot(inventory, views, Path("."))))
        for files in ({"same_path": ["data/Private.json"]}, {"missing": ["data/people-index.json"]}):
            with self.assertRaisesRegex(ValueError, "downloads"):
                snapshot({**inventory, "downloads": files}, views, Path("."))
        record["target"] = "people/Private.html"
        with self.assertRaises(ValueError):
            snapshot(inventory, views, Path("."))
        record["section"] = "Private"
        record["target"] = "index.html"
        with self.assertRaises(ValueError):
            snapshot(inventory, {"Private": views["/"]}, Path("."))

    def test_reader_boundaries_allow_rounding_but_detect_shifted_or_narrow_columns(self):
        page = {"heading": {"x": 40, "width": 700}, "main": {"x": 0, "width": 900},
                "content": {"x": 40, "width": 820}, "overflow": 0}
        expected = reference_style("about/", page)
        tool = reference_style("onetree/", page)
        story = reference_style("Supplied paternal timeline", page)
        page["content"].update(x=41, width=818)
        self.assertEqual([], list(mismatches(page, expected)))
        page["content"]["width"] = 710
        self.assertIn("content_edges", next(mismatches(page, expected)))
        self.assertEqual([], list(mismatches(page, tool)))
        page["main"]["width"] = 780
        self.assertIn("main_edges", next(mismatches(page, tool)))
        self.assertEqual([], list(mismatches(page, story)))
        page["heading"]["x"] = 48
        self.assertIn("heading_edges", next(mismatches(page, story)))
        self.assertIn("title_start", " ".join(mismatches(page, expected)))

    def test_landing_title_offset_ignores_scroll_but_detects_a_shift_within_main(self):
        page = {"heading": {"x": 40, "y": 110}, "main": {"x": 0, "y": 40, "width": 900},
                "content": {"x": 40, "width": 820}, "overflow": 0}
        expected = reference_style("branches/", page)
        self.assertEqual([40, 70], expected["title_start"])
        page["heading"]["y"] -= 250
        page["main"]["y"] -= 250
        self.assertEqual([], list(mismatches(page, expected)))
        page["heading"]["y"] += 3
        self.assertIn("title_start", next(mismatches(page, expected)))
        self.assertEqual([40], reference_style("People", page)["title_start"])

    def test_secondary_type_checks_ignore_wrapping_and_keep_navigation_separate(self):
        style = {"font": "Georgia", "size": 18, "line": 24, "color": "green", "weight": 500}
        page = {"main": dict(style), "content": dict(style), "lead": dict(style), "section": dict(style),
                "overflow": 0}
        expected = reference_style("about/", page)
        page["lead"].update(height=120, width=320, text="Private")
        self.assertEqual([], list(mismatches(page, expected)))
        self.assertNotIn("Private", json.dumps(reference_style("about/", page)))
        page["lead"]["line"] = 30
        page["section"]["weight"] = 400
        self.assertEqual(["lead", "section"], [x.split(":")[0] for x in mismatches(page, expected)])
        for route in ("sources/", "Sources by year", "privacy/", "changes.html"):
            self.assertIn("section", reference_style(route, page))
        self.assertIn("lead", reference_style("sources/", page))
        self.assertNotIn("lead", reference_style("Embedded findings", page))
        self.assertIn("content", reference_style("Embedded findings", page))

    def test_embedded_profile_panels_compare_content_at_both_widths(self):
        contract = load(CONTRACT)
        for key in ("Embedded dated records", "Embedded source registers", "Embedded findings",
                    "Embedded research archives", "Embedded profile comparisons", "Embedded source notebooks"):
            for index in contract["groups"][key][1:]:
                style = contract["styles"][index]
                self.assertIsNotNone(style["panel"])
                self.assertEqual(2, len(style["panel_edges"]))
        page = {"panel": {"x": 18, "width": 354, "size": 14, "background": "green"}, "overflow": 0}
        expected = reference_style("Embedded findings", page)
        page["panel"].update(size=26, width=260)
        self.assertEqual(["panel", "panel_edges"], [v.split(":")[0] for v in mismatches(page, expected)])

    def test_bookmark_editions_keep_their_own_type_and_spacing(self):
        contract = load(CONTRACT)
        for section in ("catalogue/", "assets/research/atlas-standalone.html"):
            target, *indices = contract["groups"][section]
            self.assertIn("?edition=", target)
            for index in indices:
                style = contract["styles"][index]
                for key in ("content", "lead", "section"):
                    self.assertIsNotNone(style[key])
                if section == "catalogue/":
                    self.assertEqual(2, len(style["title_start"]))

    def test_control_hints_allow_higher_contrast_but_flag_type_changes(self):
        page = {"lead": {"font": "sans-serif", "size": 11, "line": 16.5, "weight": 400,
                         "color": "gray"}, "overflow": 0}
        expected = reference_style("Embedded atlas", page)
        page["lead"]["color"] = "black"
        self.assertEqual([], list(mismatches(page, expected)))
        page["lead"]["size"] = 16
        self.assertIn("hint_type", next(mismatches(page, expected)))

    def test_missing_shortcut_or_empty_template_fails_even_if_the_home_page_exists(self):
        contract = load(CONTRACT)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<h1>Home</h1>")
            (root / "data").mkdir()
            (root / "data/entry-points.json").write_text("{}")
            for name in ("catalogue/", "People"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                    list(examples(root, {**contract, "groups": {name: contract["groups"][name]}}))

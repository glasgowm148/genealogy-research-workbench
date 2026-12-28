"""Only route names and CSS measurements belong in the committed baseline."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.reader_contract import CONTRACT, examples, load, metrics, mismatches, reference_style, snapshot


class ReaderContractTests(unittest.TestCase):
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
    def test_cannot_record_unmapped_sections_or_record_paths(self, _):
        layout = {"reference": {"heading": None, "header": None, "rail": None, "name": "Private"}}
        views = {"/": {"390": layout, "1440": layout}}
        record = {"section": "/", "target": "index.html"}
        inventory = {"comparison": [record], "missing": []}
        self.assertNotIn("Private", json.dumps(snapshot(inventory, views, Path("."))))
        record["target"] = "people/Private.html"
        with self.assertRaises(ValueError):
            snapshot(inventory, views, Path("."))
        record["section"] = "Private"
        record["target"] = "index.html"
        with self.assertRaises(ValueError):
            snapshot(inventory, {"Private": views["/"]}, Path("."))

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
        self.assertNotIn("section", reference_style("sources/", page))
        self.assertIn("lead", reference_style("sources/", page))
        self.assertNotIn("lead", reference_style("Embedded findings", page))
        self.assertIn("content", reference_style("Embedded findings", page))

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

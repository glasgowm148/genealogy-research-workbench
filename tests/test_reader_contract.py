"""Only route names and CSS measurements belong in the committed baseline."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.reader_contract import CONTRACT, examples, load, metrics, mismatches, snapshot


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

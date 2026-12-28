"""The developer comparison reports layout features, never project data."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from tools.compare_reader import Counts, classify, compare, counterparts, downloads


class CompareReaderTests(unittest.TestCase):
    def test_download_report_separates_portable_readings_and_project_supplements(self):
        with tempfile.TemporaryDirectory() as temp:
            old, new = (Path(temp, name) for name in ("old", "new"))
            for root in (old, new):
                (root / "data").mkdir(parents=True)
                (root / "data/people-index.json").write_text("[]")
            (old / "data/private-filename.json").write_text("Private content")
            (old / "data/glasgow-newspaper-review.json").write_text("{}")
            (old / "data/scotlandspeople-opr-births-to-1700.json").write_text("[]")
            record = new / "data/published-readings.json"
            record.symlink_to(old / "data/glasgow-newspaper-review.json")
            files = downloads(old, new)
            self.assertEqual(["data/people-index.json"], files["same_path"])
            self.assertEqual(1, files["project_supplements"])
            self.assertEqual(["data/published-readings.json"], files["missing"])
            self.assertNotIn("private", str(files).lower())
            record.unlink()
            record.touch()
            self.assertEqual(files, downloads(old, new))
            record.write_text("{}")
            self.assertFalse(downloads(old, new)["missing"])

    def test_profile_sections_count_pages_once_even_across_read_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "profile.html"
            page.write_bytes(b" " * 65532 + b'<h1>Title</h1><details id="archive"></details>' +
                             b" " * (65536 - 40) + b'<a href="#events">Dates</a><a href="#events">Again</a>')
            totals, timeline, archive, missing = (Counts() for _ in range(4))
            totals.add(page, {b'href="#events"': timeline, b'<h1>Title': archive, b'notebook': missing})
            self.assertEqual(totals.files, 1)
            self.assertEqual(totals.report(), archive.report())
            self.assertEqual(totals.report(), timeline.report())
            self.assertEqual(missing.files, 0)
            self.assertEqual(timeline.features["details"], 1)

    def test_grouped_comparison_excludes_names_and_skips_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            old, new = (Path(temp, name) for name in ("old", "new"))
            for root in (old, new):
                (root / "people").mkdir(parents=True)
                (root / "index.html").write_text("<main><h1>Fictional</h1></main>")
            (new / "data").mkdir()
            (new / "data/entry-points.json").write_text('{"people/":"catalogue.html"}')
            (old / "people/index.html").write_text("<main><h1>Search</h1><form></form></main>")
            (new / "people/index.html").write_text('<meta http-equiv="refresh" content="0">')
            (old / "people/made-up-index.html").write_text('<meta http-equiv="refresh" content="0">')
            (old / "people/made-up-example.html").write_text(" " * 65532 + "<h1>Made Up</h1><canvas></canvas>")
            (new / "people/p-000.html").write_text("<h1>Made Up</h1><svg></svg>")
            (new / "catalogue.html").write_text("<h1>Browse</h1><form></form>")
            (old / "ignored.html").symlink_to(old / "index.html")
            result = compare(old, new)
            self.assertEqual([], result["missing"])
            self.assertEqual(4, result["reference_files"])
            rows = {row["section"]: row for row in result["comparison"]}
            self.assertEqual(2, rows["People"]["reference"]["files"])
            self.assertEqual(1, rows["People"]["reference"]["redirects"])
            self.assertEqual(["canvas"], rows["People"]["static_tags_to_review"])
            self.assertEqual(1, rows["people/"]["workbench"]["files_with"]["form"])
            self.assertNotIn("Made Up", json.dumps(result))
            self.assertNotIn("made-up", json.dumps(result))
            (new / "people/index.html").unlink()
            self.assertEqual(["people/"], compare(old, new)["missing"])

    def test_route_variants_get_distinct_readers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "index.html"
            for marker, section, page in (
                ("bd-regional-studymap", "Regional family guides", "branches/region-*.html"),
                ("sp-hero", "Place studies", "studies/s-*.html#place-study"),
                ("cs-county", "County studies", "studies/s-*.html#county-study"),
                ("r-group-stats", "Family groups", "branches/g-*.html"),
            ):
                path.write_text(f'<main><div class="{marker}"></div></main>')
                self.assertEqual((section, page), classify("branches/invented/index.html", {}, path))
        self.assertEqual(("Finding pages", "findings/page-*.html"), classify("latest-findings/page/1/index.html", {}))
        self.assertEqual("collections/t-*.html", classify("sources/records/index.html", {})[1])
        self.assertEqual("references/r-*.html", classify("sources/s-1234abcd/index.html", {})[1])
        self.assertEqual("readings/families.html", classify("research/transcriptions/early-families/index.html", {})[1])
        self.assertEqual("readings/r-*.html", classify("research/transcriptions/invented/index.html", {})[1])
        self.assertEqual("paternal-lineage.html", classify("ydna/story/reference/supplied-timeline.html", {})[1])

    def test_area_studies_require_the_matching_layout_and_do_not_replace_ordinary_readings(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "studies").mkdir()
            target = "studies/s-*.html"
            ordinary = site / "studies/s-1.html"
            ordinary.write_text('<main><h1>Ordinary study</h1></main>')
            for kind in ("county", "place"):
                layout = target + "#" + kind + "-study"
                self.assertFalse(list(counterparts(site, layout)))
                area = site / f"studies/s-{kind}.html"
                area.write_text(f'<main><header id="{kind}-study">Local study</header></main>')
                self.assertEqual([area], list(counterparts(site, layout)))
            self.assertEqual([ordinary], list(counterparts(site, target)))

    def test_embedded_readings_resolve_to_the_matching_profile_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fragment.html"
            for marker, fragment in (
                    ("timeline-group", "events"), ("source-register", "sources"),
                    ("dossier-archive", "archive-tools"), ("research-finding", "research"),
                    ("source-notebook", "source-notebook"), ("profile-update-panel", "updates")):
                path.write_text(f'<details class="{marker}"><summary>Reading</summary></details>')
                _, target = classify("assets/research/fragments/example.html", {}, path)
                self.assertEqual(f"people/p-*.html#{fragment}", target)

    def test_source_redirect_groups_only_match_their_specific_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            for sub, query in [("1800-1849", "period=1800-1849"), ("1801", "year=1801"),
                               ("undated", "year=undated"), ("c-abc", "coll=book"), ("1810", "id=abc"),
                               ("1900-1949", "period=1800-1849"), ("1802", "year=1801")]:
                name = f"sources/register/islands/{sub}/index.html"
                path = site / name
                path.parent.mkdir(parents=True)
                path.write_text(f'<a href="../../../../sources.html?cat=register&amp;country=Islands&amp;{query}#source-list">')
            for sub in ("1800-1849", "1801", "undated", "c-abc"):
                name = f"sources/register/islands/{sub}/index.html"
                self.assertEqual(list(counterparts(site, classify(name, {})[1])), [site / name])

    def test_unknown_groups_do_not_get_credit_for_an_unrelated_page(self):
        self.assertEqual(("Unclassified documents", None), classify("uncatalogued/example.html", {}))
        self.assertEqual("Sources by region", classify("sources/example/sub/index.html", {})[0])
        self.assertEqual("Named collections", classify("sources/example/sub/copy/index.html", {})[0])
        self.assertEqual("Research by person", classify("research/subjects/example/index.html", {})[0])

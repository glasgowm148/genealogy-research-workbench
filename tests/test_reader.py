"""The complete public reader, including its database-backed build and deep links."""

from __future__ import annotations

import csv
import hashlib
from html import escape
from html.parser import HTMLParser
import json
import re
import shutil
import subprocess
from pathlib import Path
import posixpath
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from genealogy.case import CaseStore, ResearchCase
from genealogy.config import ProjectConfig
from genealogy.directories import BROWSE_SIZE, PAGE_SIZE, browse_navigation
from genealogy.models import (
    AccessLevel as A,
    Citation,
    Claim,
    ClaimStatus,
    Event,
    Evidence,
    ExternalIdentifier,
    Finding,
    LivingStatus as L,
    Name,
    Person,
    Place,
    Relationship,
    ResearchQuestion,
    Search,
    Source,
    Study,
)
from genealogy.reader import document_target
from genealogy.routes import entry_path
from genealogy.site import _anchor, _key, _owned, build_site
from genealogy.sitecheck import check_site
from genealogy.store.build import build_from_database
from genealogy.store.importer import new_loader
from genealogy.store.projection import public_case
from store_fixtures import Fixture
from test_store_interchange import research_project

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/demo"


def script(path: Path):
    return json.loads(path.read_text().split("=", 1)[1].strip().removesuffix(";"))


class Targets(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.targets = set()
        self.duplicates = set()
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        key = dict(attrs).get("id")
        if key in self.targets:
            self.duplicates.add(key)
        if key:
            self.targets.add(key)


def edition_case():
    case = ResearchCase("editions", "Fictional editions")
    case.add_many([
        Source("past", "Published family reading", "publication-snapshot", sensitivity=A.PUBLIC),
        Source("book", "Village register", "parish-register", sensitivity=A.PUBLIC),
        Citation("first", "past", transcription="Early wording.", accessed_on="2025-10-01", sensitivity=A.PUBLIC),
        Citation("second", "past", transcription="A family\nBefore </textarea>.", accessed_on="2026-01-01", sensitivity=A.PUBLIC),
        Citation("private", "past", transcription="PRIVATE COPY", accessed_on="2026-11-30", sensitivity=A.PRIVATE),
        Citation("register", "book", locator="line 6", transcription="Record only", accessed_on="2026-08-01", sensitivity=A.PUBLIC),
        Study("a", "A local reading", body="A family\nAfter [[register|the entry]].",
              related_ids=["first", "second", "register"], limitations="The child is unnamed.", sensitivity=A.PUBLIC),
        Study("b", "The source alone", body="Another note", related_ids=["register"], sensitivity=A.PUBLIC),
    ])
    return case


def profile_edition_case():
    case = edition_case()
    case.add_many([
        Person("ada", names=[Name("Ada Shell")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Person("jay", names=[Name("Jay Shell")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Study("replace", "Check the family name", kind="profile-update", status="draft", body="A family\nAda Shell.",
              related_ids=["ada", "first", "second", "register"], sensitivity=A.PUBLIC),
        Study("later", "Private correction", kind="profile-update", status="draft", body="PRIVATE DRAFT",
              related_ids=["ada"], sensitivity=A.PRIVATE),
        Study("group", "Two people", kind="profile-update", body="This is a group.", related_ids=["ada", "jay"],
              sensitivity=A.PUBLIC),
        Study("done", "Earlier version", kind="profile-update", status="reviewed", body="Checked.",
              related_ids=["jay"], sensitivity=A.PUBLIC),
    ])
    return case


def quay_records():
    case = ResearchCase("quay", "Quay records")
    case.add_many([
        Place("quay", "Fiction Quay, Fableland", sensitivity=A.PUBLIC),
        Source("s1", "Harbour papers", "register", sensitivity=A.PUBLIC),
        Citation("c1", "s1", record_title="Ferry roll", record_date="1820", place_id="quay", sensitivity=A.PUBLIC),
        Citation("c2", "s1", record_title="Early tolls", record_date="1800", place_id="quay", sensitivity=A.PUBLIC),
        Citation("c3", "s1", record_title="Withheld imports", place_id="quay", sensitivity=A.PRIVATE),
    ])
    return case


def manuscript_example(root, extra=0, *, authored=False, shared=False, portrait=False):
    """A fictional transcript and a one-pixel PNG stand in for an approved scan."""
    from base64 import b64decode

    case = ResearchCase("fictional-reading", "A transcription")
    case.add(Source("book", "A fictional register", "accounts", sensitivity=A.PUBLIC))
    body = "An invented entry for Arda.\n" + "Another entry. " * 30 + "At the quayside."
    case.add(Citation("r1", "book", locator="entry 1", transcription=body, sensitivity=A.PUBLIC))
    case.add(Person("a", names=[Name("Arda"), Name("Ard", kind="alias")], living=L.DECEASED, sensitivity=A.PUBLIC))
    additional = [f"earlier-{i}" for i in range(extra)]
    for i, cid in enumerate(additional):
        case.add(Citation(cid, "book", record_title=f"Older register {i}", record_date=str(1800 + i), sensitivity=A.PUBLIC))
    case.add(Claim("name", "a", "name", "Arda", citation_ids=["r1", *additional], sensitivity=A.PUBLIC))
    case.add(Citation("r2", "book", locator="entry 2", transcription="Withheld reading", sensitivity=A.PRIVATE))
    if portrait:
        case.add(Claim("distinction", "a", "distinction", "Exhibited a sketch", sensitivity=A.PUBLIC))
        case.add(Claim("portrait", "a", "portrait", "Arda & her sketchbook", ["r1"],
                       status=ClaimStatus.SUPPORTED, sensitivity=A.PUBLIC))
        case.add(Claim("private-caption", "a", "portrait", "Withheld portrait", ["r1"],
                       status=ClaimStatus.SUPPORTED, sensitivity=A.PRIVATE))
    if authored:
        case.add_many([
            Place("port", "Fiction Quay", latitude=54.9, longitude=-4.2),
            Event("job", "occupation", date="1844", place_id="port", participant_ids=["a"], sensitivity=A.PUBLIC),
            Study("account", "Family & work", kind="biography", related_ids=["a", "port", "r1"], status="reviewed",
                  body="# The register\n\nSee [[r1|the entry]] and [[port]].[^a]\n\n[^a]: Signed by [[a]].",
                  updated_on="2026-06-20", sensitivity=A.PUBLIC),
            Study("other", "Other records", kind="source-notebook", related_ids=["a"],
                  body="# The register\n\nAn earlier account.[^a]\n\n[^a]: See [[r1]].",
                  updated_on="2026-05-22", sensitivity=A.PUBLIC),
            Study("unrelated", "A group", kind="county", related_ids=["a"], body="County text", sensitivity=A.PUBLIC),
            Study("hidden", "Hidden profile", kind="biography", related_ids=["a", "r2"],
                  body="Withheld biography", sensitivity=A.PUBLIC),
        ])
    name = "images/A & B.png"
    if shared:
        case.add(Citation("r3", "book", locator="entry 3", abstract="Index entry only.", sensitivity=A.PUBLIC))
    copies = {name: ("r1", "r3") if shared else ("r1",)}
    paths = build_site(case, ProjectConfig(), root, published_files=copies, directory_urls=True)
    (root / "images").mkdir(exist_ok=True)
    (root / name).write_bytes(b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    ))
    return paths, body


def chronology_case():
    sample = ResearchCase("chronology", "Fictional chronology")
    sample.add_many([
        Person("ada", names=[Name("Ada Fable")], event_ids=["born", "will"],
               living=L.DECEASED, sensitivity=A.PUBLIC),
        Person("father", names=[Name("Tobin Fable")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Event("born", "birth", date="1791", participant_ids=["ada"]),
        Event("will", "will", participant_ids=["ada"], description="The will has no surviving date."),
        Event("test", "dna-test", date="2022", participant_ids=["ada"]),
        Relationship("family", "ada", "father", "father", sensitivity=A.PUBLIC),
        Source("book", "Parish record", "register", sensitivity=A.PUBLIC),
        Citation("entry", "book", locator="Page 17", record_date="1791", sensitivity=A.PUBLIC),
        Claim("claim", "ada", "birth", "1791", citation_ids=["entry"], sensitivity=A.PUBLIC),
        Finding("review", "A later assessment of Ada.", related_ids=["ada"], recorded_on="2023-01-01",
                kind="research assessment", sensitivity=A.PUBLIC),
        Finding("private", "HIDDEN-DNA", related_ids=["ada"], kind="dna"),
    ])
    return sample


class ReaderScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is required for source annotations")
    def test_source_annotation_interchange_and_image_bounds(self):
        subprocess.run(["node", str(Path(__file__).with_name("annotations.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the map projection check")
    def test_street_tiles_match_the_local_projection_and_visible_bounds(self):
        subprocess.run(["node", str(Path(__file__).with_name("street-map.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the distance summary check")
    def test_reported_distance_graph_uses_only_comparable_public_edges(self):
        subprocess.run(["node", str(Path(__file__).with_name("reported-distances.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the directory route check")
    def test_shortcuts_merge_their_filter_with_supplied_search_parameters(self):
        subprocess.run(["node", str(Path(__file__).with_name("reader-routes.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the map check")
    def test_catalogue_map_counts_unique_people_and_handles_cycles(self):
        subprocess.run(["node", str(Path(__file__).with_name("catalogue-map.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the atlas research check")
    def test_atlas_marks_respect_uncertainty_and_reported_line_placements(self):
        subprocess.run(["node", str(Path(__file__).with_name("atlas-research.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the tree check")
    def test_catalogue_tree_handles_competing_parents_cycles_paths_and_gedcom(self):
        subprocess.run(["node", str(Path(__file__).with_name("catalogue-tree.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the worker test")
    def test_search_worker_matches_fallback_and_prefers_exact_ids(self):
        subprocess.run(["node", str(Path(__file__).with_name("reader-search.cjs"))], check=True, timeout=20)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the graph algorithm check")
    def test_reachability_and_new_pairs_match_independent_traversal(self):
        subprocess.run(["node", str(Path(__file__).with_name("family-graph.cjs"))], check=True, timeout=30)


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        config = ProjectConfig.load(DEMO / "genealogy.toml")
        config.raw["site"].update(base_url="https://example.invalid/family/", contact_email="editor@example.invalid")
        case = CaseStore(DEMO / "cases").load(config.default_case)
        case.add(Person("person:not-visible", names=[Name("Withheld Example")], living=L.LIVING, sensitivity=A.PUBLIC))
        case.add(
            Person("person:not-approved", names=[Name("Mystery Example")], living=L.DECEASED, sensitivity=A.PRIVATE)
        )
        cls.paths = build_site(case, config, cls.root, directory_urls=True)

    def test_shared_reader_fragments_target_their_sections(self):
        targets = {
            "sitemap.html": {"people", "families", "tree", "sources", "research", "about"},
            "catalogue.html": {"catalogue-results"},
            "index.html": {"research-example"},
            "branches.html": {"study-map", "research-studies"},
            "library.html": {"library", "research-studies"},
        }
        for page, expected in targets.items():
            with self.subTest(page=page):
                actual = Targets(self.paths[page])
                self.assertFalse(actual.duplicates)
                self.assertEqual(set(), expected - actual.targets)

    def test_catalogue_has_a_complete_alphabetical_index_and_geographic_shortcuts(self):
        self.assertEqual("person-index.html", json.loads(self.paths["data/entry-points.json"].read_text())["catalogue/browse/"])
        html = self.paths["catalogue.html"].read_text()
        for heading in ("Catalogue statistics", "How to read the evidence", "Browse the complete catalogue"):
            self.assertIn(heading, html)
        index = script(self.paths["data/person-index-directory.js"])
        self.assertEqual(len(index["rows"]), 42)
        self.assertEqual([r["title"].casefold() for r in index["rows"]], sorted(r["title"].casefold() for r in index["rows"]))
        for title in ("Ada Alder", "Elara Cairn"):
            person = next(r for r in index["rows"] if r["title"] == title)
            self.assertIn("person-index.html?initial=" + title[0], html)
            self.assertIn(person["url"], self.paths)
        self.assertEqual(100, index["size"])
        browse = self.paths["person-index.html"].read_text()
        self.assertIn("42 entries. Page 1 of 1.", browse)
        self.assertNotIn("browse/person-index-2.html", browse)
        self.assertIn('class="reader-list browse-list"', browse)
        self.assertIn("catalogue.html?region=", html)

    def test_notables_group_public_biographies_and_label_partner_connections(self):
        case = ResearchCase("fictional-biographies", "Fictional biographies")
        for pid, name, surname in (("a", "Ada Alder", "Alder"), ("b", "Bram Bell", "Bell"), ("c", "Cara Bell", "Bell")):
            case.add(Person(pid, names=[Name(name, surname=surname)], living=L.DECEASED, sensitivity=A.PUBLIC))
        case.add(Relationship("sp", "a", "b", "spouse", sensitivity=A.PUBLIC))
        for pid in ("a", "b"):
            case.add(Claim("q-" + pid, pid, "distinction", "Published a book", sensitivity=A.PUBLIC))
        case.add(Claim("extra", "a", "notability", "Illustrated the text", sensitivity=A.PUBLIC))
        case.add(Claim("field", "a", "notability_field", "Arts", status=ClaimStatus.SUPPORTED, sensitivity=A.PUBLIC))
        case.add(Claim("private", "a", "notable", "Not for publication", sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(name="Fictional biographies", names={"surname": "Alder"}), Path(tmp))
            directory = script(paths["data/notables-directory.js"])
        a, b = directory["rows"]
        self.assertEqual("Alder surname bearers", a["tags"]["connection"])
        self.assertEqual("Partner connections", b["tags"]["connection"])
        self.assertEqual("Arts", a["tags"]["field"])
        self.assertIn("Illustrated the text", a["detail"])
        self.assertNotIn("Not for publication", str(directory))

    def test_notables_include_all_public_citations_from_biographies_and_distinctions(self):
        case = quay_records()
        case.add(Person("p", names=[Name("Aster")], living=L.DECEASED, sensitivity=A.PUBLIC))
        case.add(Study("bio", "Quay workers", kind="biography", related_ids=["p", "c1"], body="See [[c2]].",
                       sensitivity=A.PUBLIC))
        sources = [f"extra-{n}" for n in range(40)]
        for cid in sources:
            case.add(Citation(cid, "s1", locator=cid, record_date="1811", quality="original", sensitivity=A.PUBLIC))
        case.add(Claim("work", "p", "distinction", "Designed the ferry.", citation_ids=["c1", *sources], sensitivity=A.PUBLIC))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp), directory_urls=True)
            row, = script(paths["data/notables-directory.js"])["rows"]
            readings = [(url, label) for url, label in row["links"] if url.startswith("references/")]
            self.assertEqual(42, len(readings))
            self.assertEqual(42, len({url for url, _ in readings}))
            first, more = paths["notables.html"].read_text(), paths["browse/notables-2.html"].read_text()
            self.assertIn("Sources and evidence continued", more)
            for url, _ in readings:
                self.assertIn(url, first + more)
            self.assertTrue(all(url in paths for url, _ in readings))
            self.assertIn("Original record", str(readings))
            self.assertIn("1811", str(readings))
            self.assertNotIn("Withheld imports", str(row))
            self.assertIn("<summary>Sources &amp; evidence</summary>", paths["notables.html"].read_text())

    def test_notable_portraits_require_one_approved_image_and_a_supported_public_caption(self):
        case = ResearchCase("portraits", "Fictional biographies")
        case.add(Person("a", names=[Name("Ada Alder")], living=L.DECEASED, sensitivity=A.PUBLIC))
        case.add(Claim("award", "a", "distinction", "Won a prize", sensitivity=A.PUBLIC))
        case.add(Source("album", "Fictional photo album", "photograph", sensitivity=A.PUBLIC))
        case.add(Citation("plate", "album", locator="plate 1", sensitivity=A.PUBLIC))
        case.add(Claim("pic", "a", "portrait", "Ada & her sketchbook", ["plate"],
                       status=ClaimStatus.SUPPORTED, sensitivity=A.PUBLIC))
        case.add(Claim("note", "a", "portrait", "WITHHELD CAPTION", ["plate"],
                       status=ClaimStatus.SUPPORTED, sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as tmp:
            files = {"images/A & B.jpg": ("plate",), "images/notes.pdf": ("plate",)}
            paths = build_site(case, ProjectConfig(), Path(tmp), published_files=files)
            row = script(paths["data/notables-directory.js"])["rows"][0]
            self.assertEqual(["images/A%20%26%20B.jpg", "Ada & her sketchbook"], row["portrait"][:2])
            self.assertIn(row["portrait"][2], paths)
            html = paths["notables.html"].read_text()
            self.assertIn('alt="Ada &amp; her sketchbook"', html)
            self.assertNotIn("WITHHELD CAPTION", html)
            files["images/other.jpg"] = ("plate",)
            for approved in (files, {"https://invalid.example/x.jpg": ("plate",)}, {}):
                paths = build_site(case, ProjectConfig(), Path(tmp), published_files=approved)
                self.assertNotIn("portrait", script(paths["data/notables-directory.js"])["rows"][0])
                self.assertNotIn("notable-portrait", paths["notables.html"].read_text())

    def test_events_include_all_public_participants_for_selection(self):
        rows = script(self.paths["data/events-directory.js"])["rows"]
        facets = {row[4]: row[3] for row in script(self.paths["data/record-facets.js"]).values()}
        people = {p["id"] for p in script(self.paths["data/site-data.js"])["people"]}
        self.assertNotIn("person:not-visible", people)
        self.assertNotIn("person:not-approved", people)
        modes = set()
        for row in rows:
            ids = row.get("ids", [])
            self.assertTrue(set(ids) <= people)
            if ids:
                modes.add(row["tags"]["mode"])
            if row["tags"]["mode"] == "Record mentions":
                self.assertEqual(ids, facets[row["url"]])
        self.assertEqual(modes, {"Life events", "Record mentions", "Family evidence"})

    def test_chronology_separates_life_events_review_dates_and_research(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(chronology_case(), ProjectConfig(), Path(temp), directory_urls=True)
            rows = script(paths["data/events-directory.js"])["rows"]
            self.assertEqual(["Life events", "Record mentions"], sorted(row["tags"]["mode"]
                             for row in rows if row.get("year") == 1791))
            self.assertEqual(["Dates needing review", "Family evidence"], sorted(row["tags"]["mode"]
                             for row in rows if not row.get("year")))
            later = [row for row in rows if row["tags"]["mode"] == "Later research & DNA"]
            self.assertEqual([2022, 2023], [row["year"] for row in later])
            self.assertEqual(["ada"], later[-1]["ids"])
            self.assertNotIn("HIDDEN-DNA", str(rows))
            early = script(paths["data/early-records-directory.js"])["rows"]
            self.assertEqual([(1791, "Life event"), (1791, "Record dated")],
                             sorted((row.get("year"), row["tags"]["mode"]) for row in early))
            for row in early:
                self.assertIn(["tree.html#view=family&person=ada", "Locate in the atlas"], row["links"])
            self.assertIn("Source details", [label for row in early for _, label in row["links"]])
            self.assertEqual(6, paths["events.html"].read_text().count('class="dated-entry"'))
            self.assertIn('class="dated-entry"', paths["references.html"].read_text())
            self.assertFalse(check_site(Path(temp))["broken"])

    def test_source_links_in_the_biography_use_record_dates_and_preserve_the_citation(self):
        profile = next(path for key, path in self.paths.items()
                       if key.startswith("people/") and 'data-person-id="person:05"' in path.read_text())
        sources = profile.read_text().split('<section id="sources"', 1)[1].split('</section>', 1)[0]
        self.assertIn('class="profile-records"', sources)
        self.assertIn('class="profile-date"', sources)
        self.assertIn('Date unrecorded', sources)
        self.assertIn('../references/r-', sources)
        self.assertIn('../records.html?person=person%3A05', sources)

    def test_a_shared_record_year_does_not_create_a_chronology_link(self):
        case = chronology_case()
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            profile = next(path.read_text() for key, path in paths.items()
                           if key.startswith("people/p-") and key.endswith(".html")
                           and 'data-person-id="ada"' in path.read_text())
            register = profile.split('id="source-register"', 1)[1].split('</ol>', 1)[0]
            self.assertIn("Evidence · Birth", register)
            self.assertNotIn("Chronology ·", register)
            self.assertNotIn("HIDDEN-DNA", register)

    def test_research_tools_link_to_available_evidence_and_keep_the_notebook_order(self):
        aliases = json.loads(self.paths["data/entry-points.json"].read_text())
        self.assertEqual("research-tools.html", aliases["research/tools.html"])
        guide = self.paths["research-tools.html"].read_text()
        for route in ["catalogue", "records", "compare", "tree", "map", "candidate-matches", "source-copies", "data"]:
            self.assertIn(f'href="{route}.html"', guide.split('<header class="editorial-hero">')[1])
        notebook = self.paths["research.html"].read_text()
        self.assertLess(notebook.index('id="open-questions"'), notebook.index('class="research-grid"'))
        self.assertLess(notebook.index('class="research-grid"'), notebook.index('id="hypotheses"'))

    def test_current_relationship_totals_and_recorded_grade_changes_stay_distinct(self):
        audit = script(self.paths["data/relationship-audit-directory.js"])
        self.assertEqual(len(audit["rows"]), 1)
        change = audit["rows"][0]
        self.assertEqual(change["reviewed_on"], "2026-10-20")
        self.assertEqual(change["tags"]["change"], "Reassessment")
        page = self.paths["relationship-audit.html"].read_text()
        self.assertIn("<dt>Links raised to documented</dt><dd>0</dd>", page)
        self.assertRegex(page, r"<dt>Documented today</dt><dd>[1-9][0-9]*</dd>")
        queue = script(self.paths["data/queue-directory.js"])
        review = script(self.paths["data/review-directory.js"])
        self.assertTrue(queue["review"])
        self.assertLess({r["key"] for r in queue["rows"]}, {r["key"] for r in review["rows"]})

    def test_entry_points_stay_local_and_work_under_a_base_path(self):
        redirects = json.loads(self.paths["data/entry-points.json"].read_text())
        for path in (
            "branches/",
            "people/",
            "records/",
            "onetree/",
            "assets/research/atlas-standalone.html",
            "research/queue/",
            "map/advanced.html",
            "sources/fictional-parish-register/",
            "records/source-copies/",
            "research/subjects/",
            "catalogue/advanced.html",
            "latest-findings/",
            "latest-findings/places/",
            "latest-findings/studies/",
            "compare/advanced.html",
            "dna/",
            "timeline/",
            "data/",
            "feedback/",
            "free-space/",
        ):
            self.assertIn(path, redirects)
        self.assertNotIn("documents/", redirects)
        self.assertEqual(redirects["timeline/"], "paternal-timeline.html")
        self.assertEqual(redirects["catalogue/"], "catalogue.html?edition=directory")
        self.assertEqual(redirects["catalogue/advanced.html"], "catalogue.html")
        self.assertEqual(redirects["assets/research/atlas-standalone.html"],
                         "assets/unified/atlas-standalone.html?edition=research")
        for alias in ("onetree/standalone/", "onetree/standalone/template.html"):
            self.assertEqual(redirects[alias], "assets/unified/atlas-standalone.html")
        self.assertEqual(redirects["compare/advanced.html"], "compare.html?edition=advanced")
        collection = redirects["sources/fictional-parish-register/"]
        self.assertTrue(collection.startswith("collections/t-") and _owned(collection))
        self.assertIn('../sources.html#type-fictional-parish-register', self.paths[collection].read_text())
        self.assertEqual(redirects["records/source-copies/"], "source-copies.html")
        for path, target in redirects.items():
            html = self.paths[entry_path(path)].read_text()
            script_path = posixpath.relpath("assets/route.js", posixpath.dirname(entry_path(path)))
            self.assertIn(f'src="{script_path}"', html, path)
            self.assertIn('content="noindex"', html, path)
            self.assertIn('href="https://example.invalid/family/' + escape(target.split("#")[0]), html, path)
        self.assertEqual(self.paths["findings.xml"].read_bytes(), self.paths["latest-findings/feed.xml"].read_bytes())
        check = check_site(self.root)
        self.assertEqual([], check["broken"])
        self.assertEqual([], check["missing_anchors"])

    def test_printable_name_region_and_group_pages_link_to_people_and_search(self):
        entries = json.loads(self.paths["data/entry-points.json"].read_text())
        catalogue = self.paths["catalogue.html"].read_text()
        for kind, target in [("by-name", "names"), ("locations", "region"), ("clusters", "group")]:
            sheets = [v for k, v in entries.items() if k.startswith(f"people/{kind}/")]
            self.assertTrue(sheets, kind)
            for url in sheets:
                self.assertTrue(url.startswith(f"browse/{target}-"), url)
                html = self.paths[url].read_text()
                self.assertIn(f'href="{url}"', catalogue)
                self.assertIn('href="../people/p-', html)
                self.assertNotIn("site-data.js", html)
                self.assertTrue(_owned(url))
                if kind != "locations":
                    for name in ("Person", "Birth", "Death", "Birth location", "Death location", "Recorded in"):
                        self.assertIn(f'<th scope="col">{name}</th>', html)
                if kind == "clusters":
                    self.assertIn("Membership alone cannot establish", html)
                    self.assertIn("../catalogue.html?study=", html)
                    self.assertIn("../studies/s-", html)
                if kind == "locations":
                    self.assertIn(f'href="{url}"', self.paths["statistics.html"].read_text())
                    self.assertIn("Browse by location", html)
                    self.assertIn("Explore this place", html)

    def test_nested_shortcuts_match_their_own_content_and_can_be_retired(self):
        entries = json.loads(self.paths["data/entry-points.json"].read_text())
        self.assertIn('person-index.html?initial=A', self.paths[entries["people/by-name/a.html"]].read_text())
        for alias in ("people/early-bearers/", "people/early-bearers.html"):
            self.assertEqual("browse/early-bearers.html", entries[alias])
            self.assertIn('href="../browse/early-bearers.html"' if alias.endswith(".html")
                          else 'href="../../browse/early-bearers.html"', self.paths[entry_path(alias)].read_text())
        self.assertIn("people/locations/", " ".join(entries))
        for path in entries:
            self.assertTrue(_owned(entry_path(path)), path)
        for view, folder in (("subjects", "research/subjects/"), ("queue", "research/queue/"),
                             ("transcriptions", "research/transcriptions/"),
                             ("findings-by-study", "latest-findings/studies/")):
            rows = script(self.paths[f"data/{view}-directory.js"])["rows"]
            expected = {r["url"] for r in rows}
            if view == "transcriptions":
                self.assertEqual("readings/families.html", entries[folder + "early-families/"])
                expected.add("readings/families.html")
            self.assertEqual(expected, {v for k, v in entries.items() if k.startswith(folder) and k != folder})
        self.assertFalse(_owned("research/subjects/editor/index.html"))
        self.assertFalse(_owned("people/by-name/../my-notes.html"))

    def test_reader_headings_keep_the_short_directory_labels_for_navigation(self):
        for page, heading in {
            "evidence": "How to read the evidence", "privacy": "Privacy and publication policy",
            "review": "Turn a conclusion into a clear decision.", "early-records": "Before the branches join.",
            "references": "Browse the source library.", "events": "Lives, mentions and family evidence.",
            "resources": "Resources for the research community.",
        }.items():
            with self.subTest(page=page):
                self.assertIn(f"<h1>{heading}</h1>", self.paths[page + ".html"].read_text())
        early = self.paths["early-records.html"].read_text()
        self.assertIn('<summary>Browse by period</summary>', early)
        self.assertIn('aria-label="Early records"', early)
        self.assertIn('aria-label="Review decisions"', self.paths["review.html"].read_text())

    def test_about_counts_and_evidence_guide_describe_the_public_catalogue(self):
        about = self.paths["about.html"].read_text()
        total = len(json.loads(self.paths["data/people.json"].read_text()))
        self.assertIn('class="collection-status"', about)
        self.assertIn('class="about-columns"', about)
        self.assertIn('aria-labelledby="checking"', about)
        self.assertLess(about.index("Where should I start?"), about.index('class="collection-status"'))
        self.assertIn('id="take-part"', about)
        self.assertIn('href="source-copies.html"', about)
        self.assertIn(f'<td>{total:,} people ·', about)
        self.assertIn('Latest research update', about)
        self.assertNotIn("Withheld Example", about)
        evidence = self.paths["evidence.html"].read_text()
        self.assertIn('aria-label="Evidence topics"', evidence)
        self.assertIn('href="#label-wording"', evidence)
        self.assertIn('<details><summary>Wording and standard labels</summary>', evidence)
        self.assertIn('Unassessed tree link</td><td><a href="#confidence-unknown">Unassessed</a>', evidence)

    def test_record_and_study_terms_keep_their_own_evidence_links(self):
        page = Targets(self.paths["evidence.html"])
        self.assertFalse(page.duplicates)
        for group, terms in {
            "state": "proved strongly-supported probable possible uncertain disputed contradicted superseded unmarked confident dna-confirmed non-biological",
            "link": "documented probable profile-lead kin-inferred-profile-lead traditional estimated",
            "tone": "proved supported hypothesis unresolved",
        }.items():
            for term in terms.split():
                self.assertIn(f"{group}-{term}", page.targets)
        for key in ("study-scale", "record-links", "quality-unknown", "dates-and-places", "open-questions-guide"):
            self.assertIn(key, page.targets)

    def test_all_glasgow_sections_have_a_local_entry_when_enabled(self):
        # Section names are the contract. Each project supplies its own records.
        sections = (
            "about branches candidate-matches catalogue changes compare connections coverage data dna "
            "early-records events evidence explore feedback free-space latest-findings map notables onetree "
            "people places privacy records research resources sitemap sources statistics status timeline ydna"
        ).split()
        shortcuts = json.loads(self.paths["data/entry-points.json"].read_bytes())
        for section in sections:
            target = shortcuts[section + "/"]
            self.assertIn(urlsplit(target).path, self.paths)
            self.assertIn(f"{section}/index.html", self.paths)

    def test_only_authored_unmatched_sourced_drafts_reach_the_proposal_list(self):
        case = ResearchCase("proposal", "Fictional profile search")
        case.add_many([
            Person("a", names=[Name("Alice Harbour")], sensitivity=A.PUBLIC, living=L.DECEASED),
            Person("b", names=[Name("Bea Quay")], sensitivity=A.PUBLIC, living=L.DECEASED,
                   external_ids=[ExternalIdentifier("example", "Q-103")]),
            Source("book", "Harbour book", "register", sensitivity=A.PUBLIC),
            Citation("line", "book", locator="line 7", sensitivity=A.PUBLIC),
            Event("burial", "burial", date="1879", place_wording="Harbour Hill", participant_ids=["a"], sensitivity=A.PUBLIC),
            Search("lookup", "Names 1800 to 1810", "No match found.", ["a", "b"], outcome="negative",
                   searched_on="2026-01-09", limitation="Only the index survives.", sensitivity=A.PUBLIC),
            Search("other", "By surname", "Possible identity.", ["a"], outcome="partial", sensitivity=A.PUBLIC),
            Search("hide", "HIDDEN CHECK", "Nothing found.", ["a"], outcome="negative", sensitivity=A.PRIVATE),
        ])
        for key, links in {
            "eligible": ["a", "line", "lookup"], "ambiguous": ["a", "b", "line", "lookup"],
            "linked": ["b", "line", "lookup"], "uncited": ["a", "lookup"], "no-search": ["a", "line"],
            "withheld": ["a", "line", "hide"], "mixed": ["a", "line", "lookup", "other"],
            "done": ["a", "line", "lookup"], "ordinary": ["a", "line", "lookup"],
        }.items():
            case.add(Study(key, "Draft " + key, kind="biography" if key == "ordinary" else "profile-proposal",
                           related_ids=links, status="reviewed" if key == "done" else "draft", sensitivity=A.PUBLIC))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(name="Fictional survey"), Path(temp), directory_urls=True)
            draft, = json.loads(paths["data/profile-suggestions.json"].read_text())["people"]
            self.assertEqual(("a", "eligible", "Alice Harbour"), (draft["id"], draft["study_id"], draft["name"]))
            self.assertEqual("Name · Alice Harbour\nBurial · 1879 · Harbour Hill", draft["minimum_fields"])
            self.assertNotIn("draft_wikitext", draft)  # No authored biography in this study.
            self.assertEqual("Only the index survives.", draft["duplicate_check"][0]["limitation"])
            self.assertEqual(["line"], [r["id"] for r in draft["sources"]])
            self.assertNotIn("HIDDEN CHECK", str(draft))
            self.assertNotIn("data/reading-targets.json", paths)
            self.assertNotIn("data/published-readings.json", paths)
            for route in ("queue.html", "catalogue.html"):
                html = paths[route].read_text()
                self.assertIn("data/profile-suggestions.json", html)
                self.assertIn("Read the new-profile suggestions (1)", html)
                self.assertNotIn("HIDDEN CHECK", html)
            work = script(paths["data/queue-directory.js"])["rows"]
            self.assertEqual(["eligible"], [entry["record_id"] for entry in work])
            self.assertEqual(work[0]["url"], draft["review_url"])
            self.assertEqual("New profile suggested", work[0]["tags"]["profiles"])
            reading = paths[work[0]["url"]].read_text()
            for value in ("Proposed profile fields", "Alice Harbour", "Existing-profile search · 2026-01-09",
                          "No match found.", "Only the index survives.", "Source references"):
                self.assertIn(value, reading)
            self.assertIn("eligible", [e["record_id"] for e in script(paths["data/review-directory.js"])["rows"]])
            self.assertIn("Complete sourced profile draft", reading)
            subject = next(p.read_text() for k, p in paths.items() if k.startswith("subjects/s-") and "Alice Harbour" in p.read_text())
            self.assertIn("Duplicate check and relationship leads", subject)
            self.assertIn("Complete sourced profile draft", subject)
            self.assertEqual([], check_site(Path(temp))["missing_anchors"])

    def test_catalogue_retains_closed_questions_without_reopening_them(self):
        case = ResearchCase("closed-queue", "Fictional closed research")
        case.add(Person("cx", names=[Name("Cora Harbour")], living=L.DECEASED, sensitivity=A.PUBLIC))
        case.add(ResearchQuestion("answered", "Did the two harbour entries agree?", ["cx"],
                                  status="resolved", sensitivity=A.PUBLIC))
        case.add(ResearchQuestion("internal", "PRIVATE DRAFT", ["cx"], status="closed", sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(name="Fictional survey"), Path(temp))
            page = paths["catalogue.html"].read_text()
            self.assertIn("data-catalogue-queue", page)
            self.assertNotIn('src="data/queue-directory.js"', page)
            data = script(paths["data/queue-directory.js"])
            self.assertEqual([], data["rows"])
            self.assertEqual(["Did the two harbour entries agree?"], [r["title"] for r in data["closed"]])
            self.assertNotIn("PRIVATE DRAFT", str(data))
            self.assertFalse(data["review"])
            queue = paths["queue.html"].read_text()
            self.assertNotIn("Did the two harbour entries agree?", queue)
            self.assertIn('data-directory="queue"', queue)
            self.assertNotIn('Stage a decision here', queue)
            for route in ("queue.html", "profile-matches.html"):
                self.assertIn('src="data/queue-directory.js"', paths[route].read_text())

    def test_profile_archive_preserves_public_wording_and_both_downloads(self):
        case = ResearchCase("archive", "Fictional profile material")
        case.add_many([
            Person("a", names=[Name("Anna Bay")], sensitivity=A.PUBLIC, living=L.DECEASED,
                   notes="Harbour <notes>\nSee two entries."),
            Search("lookup", "The harbour index", "Entry under a variant.", ["a"], sensitivity=A.PUBLIC),
            Search("hidden", "Not for release", "Private search.", ["a"], sensitivity=A.PRIVATE),
        ])
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp), directory_urls=True)
            alias = json.loads(paths["data/entry-points.json"].read_text())
            target, = [v for k, v in alias.items() if k.startswith("people/research-material/")]
            self.assertTrue(target.startswith("subjects/notes-"))
            self.assertTrue(_owned(target))
            page = paths[target].read_text()
            self.assertIn("Harbour &lt;notes&gt;\nSee two entries.", page)
            self.assertIn("Entry under a variant.", page)
            self.assertNotIn("Private search", page)
            preview, = [k for k in paths if k.startswith("data/dossiers/") and k.endswith(".js")]
            self.assertTrue(_owned(preview))
            raw = paths[preview].read_text()
            self.assertNotIn("Private search", raw)
            self.assertNotIn("<notes>", raw)
            inline = script(paths[preview])
            self.assertEqual("Harbour <notes>\nSee two entries.", inline["person"]["notes"])
            self.assertIn("Entry under a variant.", str(inline["excerpts"]))
            self.assertIn("Original notes and downloads", page)
            self.assertIn('data-archive-person="a"', page)
            self.assertIn('id="archive-tools"', page)
            self.assertIn('id="review-provenance"', page)
            self.assertIn('id="research-tools"', page)
            self.assertIn('Back to biography', page)
            self.assertEqual(3, page.count('<details class="archive-section" open>'))
            for heading in ("Research notes as originally written", "Search history", "Research data and downloads"):
                self.assertIn(f'<summary><h2>{heading}</h2></summary>', page)
            self.assertEqual(2, page.count("<a download "))
            self.assertIn(".network.json", page)
            self.assertFalse(check_site(Path(temp))["broken"])

    def test_research_subjects_and_queue_have_individual_readings(self):
        work = json.loads(self.paths["data/research-queue.json"].read_text())
        self.assertTrue(work)
        for entry in work:
            self.assertEqual(entry["url"], f'queue/q-{entry["key"]}.html')
            reading = self.paths[entry["url"]].read_text()
            self.assertIn('href="../review.html?item=' + entry["key"] + '"', reading)
            self.assertIn("Original entry", reading)
            self.assertIn("data-research-extract", reading)
        subjects = script(self.paths["data/subjects-directory.js"])["rows"]
        self.assertTrue(subjects)
        for entry in subjects:
            self.assertTrue(entry["url"].startswith("subjects/s-"))
            profile = entry["links"][0][0]
            self.assertIn('href="../' + profile + '"', self.paths[entry["url"]].read_text())
            self.assertIn('href="../' + entry["url"] + '"', self.paths[profile].read_text())
        self.assertTrue(any("../queue/q-" in self.paths[e["url"]].read_text() for e in subjects))

    def test_section_shortcuts_follow_their_reader_and_only_link_to_available_views(self):
        source = self.paths["data/navigation.js"].read_text()
        sections = json.loads(source.split("window.GENEALOGY_SECTIONS=", 1)[1].split(";\n", 1)[0])
        self.assertEqual(
            [href for href, _ in sections["family"][:5]],
            [
                "tree.html#view=atlas",
                "tree.html#view=branches",
                "tree.html#view=timeline",
                "tree.html#view=dna",
                "map.html",
            ],
        )
        self.assertTrue({"evidence.html", "corrections.html", "changes.html"} <= dict(sections["about"]).keys())
        self.assertEqual([["catalogue.html", "People search"], ["statistics.html", "Statistics"],
                          ["catalogue.html?no_external=1", "No external link"],
                          ["catalogue.html?needs_update=1", "Tree updates"],
                          ["queue.html", "Held & pending research"]], sections["people"][:5])
        self.assertEqual(1, [url for url, _ in sections["people"]].count("catalogue.html?no_external=1"))
        self.assertEqual(["research.html", "connections.html", "compare.html", "library.html"],
                         [url for url, _ in sections["research"][:4]])
        self.assertIn("candidate-matches.html", dict(sections["research"]))
        self.assertNotIn("documents.html", dict(sections["records"]))
        for links in sections.values():
            for href, _ in links:
                url = urlsplit(href)
                self.assertIn(url.path, self.paths)
                if url.fragment and not url.fragment.startswith("view="):
                    self.assertIn(unquote(url.fragment), Targets(self.paths[url.path]).targets)

    def test_compare_counts_distinct_records_and_only_their_explicit_dates(self):
        case = quay_records()
        case.add_many([
            Person("a", names=[Name("Arda")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Citation("c4", "s1", locator="Volume 1765", abstract="Copy made in 1945", accessed_on="2026-01-01",
                     quality="derivative", sensitivity=A.PUBLIC),
            Claim("first", "a", "name", "Arda", citation_ids=["c1", "c2", "c4"], sensitivity=A.PUBLIC),
            Claim("next", "a", "occupation", "Sailor", citation_ids=["c1"], sensitivity=A.PUBLIC),
        ])
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp))
            person = script(paths["data/compare-index.js"])["individuals"]["a"]
            self.assertEqual([1800, 1820], person["record_years"])
            self.assertEqual(1, person["undated_records"])
            self.assertEqual({"Unclassified": 2, "Derivative record": 1}, person["source_quality"])
            self.assertCountEqual(["c1", "c2", "c4"], person["citations"])

    def test_connections_resolve_both_ends_sources_and_link_assessments(self):
        pairs = json.loads(self.paths["data/person-links.json"].read_text())
        script_data = script(self.paths["data/compare-index.js"])
        self.assertTrue(script_data["profiles"])
        self.assertEqual(pairs["assessments"], script_data["assessments"])
        self.assertEqual(pairs["relationships"].keys(), script_data["links"].keys())
        for record in pairs["relationships"].values():
            for key in ("subject_id", "object_id"):
                self.assertIn(pairs["profiles"][record[key]], self.paths)
            location = urlsplit(record["url"])
            self.assertIn(location.path, self.paths)
            if location.fragment:
                self.assertIn(location.fragment, Targets(self.paths[location.path]).targets)
            for key in record.get("citations", []):
                self.assertIn(pairs["citations"][key][1], self.paths)
        for page in ("connections.html", "compare.html"):
            self.assertIn("data/compare-index.js", self.paths[page].read_text())
        self.assertNotIn("data/compare-index.js", self.paths["index.html"].read_text())

    def test_search_map_and_ancestry_exports_match_the_publication(self):
        def read(name):
            return json.loads(self.paths[f"data/{name}.json"].read_text())

        rows = read("catalogue-search-index")
        self.assertEqual([p["id"] for p in read("people-index")], [r["id"] for r in rows])
        self.assertEqual(rows, script(self.paths["data/people-index.js"]))
        fast = read("catalogue-search-fast")
        self.assertEqual([[r[k] for k in fast["fields"]] for r in rows],
                         [[json.loads(fast["strings"][index]) for index in r] for r in fast["rows"]])
        for name in ("catalogue-map-people", "catalogue-areas", "catalogue-search-advanced"):
            self.assertEqual([p["id"] for p in rows], [r["id"] for r in read(name)])
        self.assertEqual(len(rows), read("catalogue-statistics")["people"])
        self.assertEqual([r["record_id"] for r in read("research-queue")],
                         read("research-queue-rows")["record_ids"])
        directory = {r["id"]: r for r in rows}
        for row in rows:
            self.assertIn(row["url"], self.paths)
            for key in ("mother", "father", "other_parents"):
                for parent in row[key]:
                    self.assertEqual(parent["name"], directory[parent["id"]]["name"])
        with self.paths["map/data/records.csv"].open(newline="") as handle:
            places = list(csv.DictReader(handle))
        self.assertEqual({r["id"] for r in read("records-index")},
                         {r["record_id"] for r in places if r["association"] == "citation"})
        self.assertTrue(all(r["url"].split("#")[0] in self.paths for r in places))
        self.assertTrue(all(not r["person_id"] or r["person_id"] in directory for r in places))
        current = read("ancestry-connectivity")
        self.assertEqual(len(rows), current["cohorts"]["all"][0])
        self.assertTrue(all(r["child"] in directory and r["parent"] in directory for r in current["links"]))
        baseline = read("ancestry-connectivity-baseline")
        series = read("ancestry-progress-dashboard")["series"]
        if series:
            self.assertEqual(series[min(series)], baseline["cohorts"])
            self.assertEqual(series[max(series)], current["cohorts"])
        bulk = {r["url"] for r in read("manifest")["bulk_exports"]}
        self.assertTrue({"data/catalogue-areas.json", "data/ancestry-connectivity.json",
                         "map/data/records.csv", "map/data/records.csv.txt"} <= bulk)

    def test_public_review_and_map_downloads_follow_the_reader(self):
        page = self.paths["data.html"].read_text()
        for name in ("people", "records", "source-review", "source-gaps"):
            path = f"data/{name}.csv"
            self.assertIn(path + ".txt", page)
            self.assertEqual(self.paths[path].read_bytes(), self.paths[path + ".txt"].read_bytes())
        profiles = json.loads(self.paths["data/profile-evidence.json"].read_text())["people"]
        records = json.loads(self.paths["data/records-index.json"].read_text())
        self.assertEqual({(r["id"], pid) for r in records for pid in r["people"]},
                         {(r["citation_id"], pid) for pid in profiles for r in profiles[pid]})
        audit = json.loads(self.paths["data/research-queue-match-audit.json"].read_text())["rows"]
        self.assertEqual({r["id"] for r in audit}, {p["id"] for p in json.loads(self.paths["data/people.json"].read_text())})
        dated = json.loads(self.paths["map/data/early-bearers.json"].read_text())
        rows = script(self.paths["data/early-records-directory.js"])["rows"]
        self.assertEqual([(r["year"], r["url"]) for r in rows], [(r["year"], r["anchor"]) for r in dated])
        chronologies = [k for k in self.paths if k.startswith("browse/early-bearers")]
        self.assertTrue(all(_owned(path) for path in chronologies))
        listing = "".join(self.paths[path].read_text() for path in chronologies)
        self.assertIn("<th>Map precision</th>", listing)
        self.assertEqual(len(dated), listing.count("<tr><td>"))
        for mention in dated:
            self.assertIn('../' + mention["anchor"], listing)
        branches = json.loads(self.paths["map/data/ydna-timeline.json"].read_text())
        self.assertTrue(branches)
        for row in branches:
            self.assertIn(row["url"], self.paths)
            self.assertIsNone(row["latitude"])
            self.assertIsNone(row["longitude"])

    def test_only_explicit_public_study_anchors_may_locate_a_branch(self):
        config = ProjectConfig.load(DEMO / "genealogy.toml")
        case = CaseStore(DEMO / "cases").load(config.default_case)
        for key, kind, visibility, related in (
            ("mapped", "dna-timeline", A.PUBLIC, ["haplo:fable2", "place:lantern"]),
            ("private", "dna-timeline", A.PRIVATE, ["haplo:fable2", "place:willow"]),
            ("general", "dna", A.PUBLIC, ["haplo:fable3", "place:willow"]),
            ("ambiguous", "dna-timeline", A.PUBLIC, ["haplo:fable3", "place:willow", "place:lantern"]),
        ):
            case.add(Study("study:" + key, title=key, kind=kind, sensitivity=visibility, related_ids=related))
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, config, Path(tmp), directory_urls=True)
            stages = {r["id"]: r for r in json.loads(paths["map/data/ydna-timeline.json"].read_text())}
            stage = stages["haplo:fable2"]
            self.assertEqual(["mapped"], [p["title"] for p in stage["anchors"]])
            self.assertIsNotNone(stage["latitude"])
            self.assertIn(stage["anchors"][0]["url"], paths)
            self.assertIsNone(stages["haplo:fable3"]["latitude"])
            self.assertEqual([], stages["haplo:fable3"]["anchors"])
            self.assertEqual(
                {s["id"]: s["anchors"] for s in stages.values()},
                {s["id"]: s["anchors"] for s in script(paths["data/branch-model.js"])},
            )
            rows = script(paths["data/record-places.js"])
            self.assertEqual(set(r["url"] for r in script(paths["data/references-directory.js"])["rows"]),
                             {r["u"] for r in rows})

    def test_profile_update_uses_the_authored_body_for_one_named_subject(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(profile_edition_case(), ProjectConfig(), Path(tmp), directory_urls=True)
            panels = [page.read_text() for key, page in paths.items()
                      if key.startswith("people/p-") and "profile-update-disclosure" in page.read_text()]
            page, = panels
            self.assertIn('data-person-id="ada"', page)
            self.assertIn('href="#updates"', page)
            self.assertEqual(1, page.count("profile-update-disclosure"))
            token = re.search(r'data-edition="([^"]+)"', page)[1]
            data = script(paths[f"data/studies/{token}.js"])
            self.assertEqual("A family\nAda Shell.", data["biography"])
            self.assertEqual("A family\nBefore </textarea>.", data["snapshot"]["text"])
            self.assertIn("+++ Suggested biography", data["changes"])
            self.assertEqual([["equal", 0, 1, 0, 1], ["replace", 1, 2, 1, 2]], data["alignment"])
            self.assertNotIn("PRIVATE", page + str(data))
            self.assertFalse(check_site(Path(tmp))["broken"])

    def test_study_text_and_comparison_use_only_linked_public_edition_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(edition_case(), ProjectConfig(), Path(tmp), directory_urls=True)
            scripts = {key: script(path) for key, path in paths.items() if key.startswith("data/studies/")}
            self.assertEqual(2, len(scripts))
            self.assertTrue(all(_owned(k) for k in scripts))
            self.assertNotIn("PRIVATE COPY", str(scripts))
            self.assertNotIn("Record only", str(scripts))
            edition, = [item for item in scripts.values() if item.get("snapshot")]
            self.assertEqual("2026-01-01", edition["snapshot"]["date"])
            self.assertIn("-Before </textarea>.", edition["changes"])
            self.assertIn("+After [[register|the entry]].", edition["changes"])
            self.assertIn("The child is unnamed.", edition["draft"])
            self.assertIn("Village register · line 6 [register]", edition["draft"])
            self.assertIn(edition["snapshot"]["url"], paths)
            self.assertEqual([], check_site(Path(tmp))["broken"])
            build_site(quay_records(), ProjectConfig(), Path(tmp), directory_urls=True)
            self.assertFalse(any(paths[key].exists() for key in scripts))

    def test_citation_only_locality_opens_the_unlinked_records_without_private_material(self):
        case = quay_records()
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            html = next(path.read_text() for key, path in paths.items() if key.startswith("places/pl-") and key.endswith(".html"))
            self.assertIn("Identity not yet settled", html)
            self.assertIn("2 records have no public person linked", html)
            self.assertIn("records.html?place_id=quay&amp;citation=unresolved", html)
            self.assertIn("1820 · Recorded here · Harbour papers", html)
            self.assertLess(html.index("Early tolls"), html.index("Ferry roll"))
            self.assertNotIn("Withheld imports", html)
            self.assertEqual([], check_site(Path(tmp))["broken"])

    def test_map_extract_separates_record_place_and_date_from_the_linked_event(self):
        case = ResearchCase("map-sources", "Invented record locations")
        archive = "https://example.invalid/catalogue"
        case.add_many([
            Place("quay", "Fiction Quay, Fableland", sensitivity=A.PUBLIC),
            Place("mill", "Mill, Fableland", sensitivity=A.PUBLIC),
            Person("i1", names=[Name("Abel Invented")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Event("b1", "birth", date="1790", date_precision="year", participant_ids=["i1"], place_id="mill"),
            Source("s1", "Invented ledger", "register", url=archive, sensitivity=A.PUBLIC),
            Citation("c1", "s1", locator="p. 6", sensitivity=A.PUBLIC),
            Citation("c2", "s1", record_date="1820", place_id="quay", sensitivity=A.PUBLIC),
            Claim("assertion", "b1", "birth", "1790", citation_ids=["c1", "c2"], sensitivity=A.PUBLIC),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            with paths["map/data/records.csv"].open(newline="") as handle:
                rows = {r["record_id"]: r for r in csv.DictReader(handle)}
            places = [p.read_text() for path, p in paths.items() if path.startswith("places/pl-") and path.endswith(".html")]
            self.assertIn("No record date · Linked through an event", next(h for h in places if "<h1>Mill," in h))
            self.assertIn("1820 · Recorded here", next(h for h in places if "<h1>Fiction Quay," in h))
            entries = script(paths["data/events-directory.js"])["rows"]
            facets = script(paths["data/record-facets.js"]).values()
            birth_event = next(r for r in entries if r["tags"]["mode"] == "Life events")
            self.assertEqual(set(birth_event["evidence_urls"]), {r[4] for r in facets})
            self.assertTrue(all(r[8]["url"] == archive for r in facets))
            self.assertEqual([("1820", "Fiction Quay, Fableland")],
                             [(r[8]["date"], r[8]["place"]) for r in facets if r[8].get("date")])
        self.assertEqual({"c1", "c2", "b1"}, set(rows))
        first, second, birth = rows["c1"], rows["c2"], rows["b1"]
        self.assertEqual(("mill", "linked event", "", "1790"),
                         tuple(first[k] for k in ("location_id", "location_basis", "year", "filter_year")))
        self.assertEqual(("quay", "record", "1820", "1820"),
                         tuple(second[k] for k in ("location_id", "location_basis", "year", "filter_year")))
        self.assertEqual((archive, "register", "catalogue link"),
                         tuple(first[k] for k in ("source_url", "source_type", "source_status")))
        self.assertTrue(first["url"].startswith("references/"))
        self.assertEqual("year", birth["birth_status"])
        self.assertEqual("", birth["source_url"])
        self.assertEqual("profile event", birth["source_status"])

    def test_map_families_use_the_same_public_people_as_the_family_browser(self):
        families = script(self.paths["data/map-families.js"])
        self.assertIn("assets/map-table.js", self.paths["advanced-map.html"].read_text())
        self.assertNotIn("assets/map-table.js", self.paths["map.html"].read_text())
        group_rows = json.loads(self.paths["data/families-index.json"].read_text())
        self.assertEqual({g["id"]: g["people"] for g in group_rows if len(g["people"]) > 1},
                         {key: people for key, _, people in families})

    def test_individual_family_pages_keep_map_members_and_directories_together(self):
        for key, title, people in script(self.paths["data/map-families.js"]):
            html = self.paths["branches/g-" + key + ".html"].read_text()
            self.assertIn(f'data-geography="group" data-family="{key}"', html)
            self.assertIn(f'href="../map.html?familyGroup={key}"', html)
            self.assertIn(f"<strong>{len(people):,}</strong> catalogue entries", html)
            self.assertIn('data-family-directory', html)
            self.assertIn('aria-label="Birth regions"', html)
            self.assertIn('../data/map-families.js', html)
            self.assertLess(html.index('../assets/family.js'), html.index('../assets/site.js'))
        self.assertNotIn('assets/family.js', self.paths["branches.html"].read_text())

    def test_family_region_guides_link_maps_to_their_studies_and_localities(self):
        branches = self.paths["branches.html"].read_text()
        self.assertIn('id="connected-families"', branches)
        self.assertIn('<details><summary>Families in ', branches)
        self.assertIn('href="branches/g-', branches)
        guides = [k for k in self.paths if k.startswith("branches/region-") and k.count("/") == 1 and k.endswith(".html")]
        areas = {r["tags"]["area"] for r in script(self.paths["data/place-index-directory.js"])["rows"]}
        self.assertTrue(areas)
        self.assertEqual(len(areas), len(guides))
        for path in guides:
            html = self.paths[path].read_text()
            self.assertIn(f'href="{path}"', self.paths["branches.html"].read_text())
            self.assertTrue(_owned(path))
            self.assertIn('data-geography="families" data-area=', html)
            self.assertIn("../data/family-places.js", html)
            self.assertIn("../assets/geography.js", html)
            self.assertIn("Places A–Z", html)
            self.assertIn('id="study-map"', html)
            self.assertIn('class="regional-area"', html)
            self.assertNotIn("Withheld Example", html)
            self.assertLessEqual(html.count('class="regional-area"'), 10)
            totals = [int(n) for n in re.findall(r"<small>(\d+) (?:person|people) recorded</small>", html)]
            self.assertTrue(totals)
            self.assertEqual(sorted(totals, reverse=True), totals)
            self.assertFalse(Targets(self.paths[path]).duplicates)
            alias = path.removesuffix(".html") + "/index.html"
            self.assertTrue(_owned(alias))
            self.assertIn("../" + Path(path).name, self.paths[alias].read_text())

    def test_only_the_records_map_loads_its_location_panel(self):
        self.assertIn("assets/record-map.js", self.paths)
        self.assertIn("assets/street-map.js", self.paths)
        html = self.paths["map.html"].read_text()
        self.assertIn("The family map", html)
        self.assertLess(html.index("assets/record-map.js"), html.index("assets/geography.js"))
        for other in ("advanced-map.html", "branches.html", "places.html"):
            self.assertNotIn("assets/record-map.js", self.paths[other].read_text())
            self.assertNotIn("assets/street-map.js", self.paths[other].read_text())

    def test_manifest_checksums_and_dossiers_describe_the_published_bytes(self):
        manifest = json.loads(self.paths["data/manifest.json"].read_bytes())
        health = json.loads(self.paths["health.json"].read_bytes())
        self.assertEqual(health["build_id"], manifest["build_id"])
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["counts"]["people"], 42)
        self.assertEqual(self.paths["robots.txt"].read_text(), "Sitemap: https://example.invalid/family/sitemap.xml\n")
        self.assertIn("https://example.invalid/family/data/manifest.json", self.paths["llms.txt"].read_text())

        def read(item):
            body = self.paths[item["url"]].read_bytes()
            self.assertEqual(item["bytes"], len(body))
            self.assertEqual(item["sha256"], hashlib.sha256(body).hexdigest())
            return body

        page = self.paths["data.html"].read_text()
        self.assertIn(manifest["build_id"][:12], page)
        self.assertNotIn("<!--reader-build-->", page)
        self.assertIn('<div class="data-download-grid">', page)
        self.assertIn('<summary>Browse small JSON chunks</summary>', page)
        for item in manifest["bulk_exports"]:
            read(item)
        self.assertEqual({d["name"] for d in manifest["datasets"]}, {"people", "records", "families"})
        for dataset in manifest["datasets"]:
            rows = []
            for chunk in dataset["chunks"]:
                batch = json.loads(read(chunk))
                self.assertLessEqual(len(batch), 250)
                self.assertEqual(len(batch), chunk["count"])
                rows.extend(batch)
            self.assertEqual(len(rows), dataset["count"])
            self.assertEqual(rows, json.loads(self.paths["data/" + dataset["name"] + "-index.json"].read_bytes()))
            for row in rows:
                self.assertIn(row["url"], self.paths)
        digest = hashlib.sha256()
        profiles = json.loads(self.paths["data/people-index.json"].read_bytes())
        self.assertEqual(len(profiles), manifest["resolved_dossiers"]["count"])
        for person in sorted(profiles, key=lambda p: p["json_url"]):
            url = person["json_url"]
            content = self.paths[url].read_bytes()
            self.assertEqual(person["id"], json.loads(content)["person"]["id"])
            digest.update(f"{url}\t{hashlib.sha256(content).hexdigest()}\n".encode())
        self.assertEqual(digest.hexdigest(), manifest["resolved_dossiers"]["sha256"])

    def test_birth_and_married_surnames_are_labels_without_changing_identifiers_or_spellings(self):
        from genealogy.catalogue import birth_and_married
        from genealogy.exports import project_for_public_export
        case = ResearchCase("fictional-names", "Fictional names")
        names = [Name("Ada Fable", kind="birth", given="Ada", surname="Fable"),
                 Name("Ada Vale", kind="married", given="Ada", surname="Vale")]
        case.add(Person("ada", names=names, sensitivity=A.PUBLIC, living=L.DECEASED))
        case.add(Person("hidden", names=names, sensitivity=A.PRIVATE, living=L.DECEASED))
        config = ProjectConfig(raw={"site": {"name_style": "birth-and-married"}})
        baseline = case.to_dict()
        self.assertNotIn("display_name", project_for_public_export(case, ProjectConfig())["people"][0])
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, config, Path(temp), directory_urls=True)
            name = "Ada (Fable) Vale"
            person, = script(paths["data/site-data.js"])["people"]
            self.assertEqual(name, person["display_name"])
            self.assertEqual(["Ada Fable", "Ada Vale"], [n["value"] for n in person["names"]])
            row, = json.loads(paths["data/people-index.json"].read_text())
            self.assertEqual(name, row["name"])
            self.assertIn(name, paths[row["html_url"]].read_text())
            self.assertIn(name, paths["catalogue.html"].read_text())
            for alias in ("ada-fable", "ada-vale", "ada-fable-vale"):
                data = json.loads(paths[f"data/resolve/{alias}.json"].read_text())
                self.assertEqual(["ada"], [c["id"] for c in data["candidates"]])
        self.assertEqual(baseline, case.to_dict())
        first, second = person["names"]
        for others in ([second, second], [dict(second, given="Eva")], [dict(second, value="A. Vale")],
                       [dict(second, kind="alias")], [dict(second, kind="preferred"), second]):
            self.assertIsNone(birth_and_married([first, *others]))
        with self.assertRaisesRegex(ValueError, "name_style"):
            ProjectConfig(raw={"site": {"name_style": "guessed"}}).validate()
        case.add(Person("private", names=[Name("ADA (FABLE) VALE")], sensitivity=A.PRIVATE, living=L.DECEASED))
        public, = project_for_public_export(case, config)["people"]
        self.assertNotIn("display_name", public)
        self.assertEqual(["Ada Fable", "Ada Vale"], [n["value"] for n in public["names"]])

    def test_name_lookups_retain_distinct_candidates_and_omit_withheld_people(self):
        case = ResearchCase("fictional-names", "Fictional names")
        for pid, names, access in (
            ("one", ["Áda Fable"], A.PUBLIC), ("two", ["Anna Fable", "Ada Fable"], A.PUBLIC),
            ("three", ["Ada Fable"], A.PUBLIC), ("secret", ["Ada Fable", "Private Alias"], A.PRIVATE),
        ):
            case.add(Person(pid, names=[Name(n) for n in names], sensitivity=access, living=L.DECEASED))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp), directory_urls=True)
            data = json.loads(paths["data/resolve/ada-fable.json"].read_text())
            self.assertEqual(3, data["candidate_count"])
            self.assertEqual(["one", "three", "two"], [p["id"] for p in data["candidates"]])
            self.assertNotIn("data/resolve/private-alias.json", paths)
            self.assertNotIn("secret", str(data))
            self.assertEqual([2, 2, 1], [p["score"] for p in data["candidates"]])
            build_site(ResearchCase("empty", "Empty"), ProjectConfig(), Path(temp), directory_urls=True)
            self.assertFalse(paths["data/resolve/ada-fable.json"].exists())
            self.assertFalse(list((Path(temp)/"people").glob("*.network.json")))

    def test_search_terms_and_previews_do_not_invent_private_names_or_identifiers(self):
        from hashlib import sha256
        from genealogy.directories import short
        from genealogy.store.build import leak_scan

        case = chronology_case()
        case.records("Finding")[0].status = "reviewed"
        ada = case.records("Person")[0]
        ada.external_ids.append(ExternalIdentifier("example", "Alder-12345"))
        case.add_many([Place("p1", "Clover Moor", sensitivity=A.PUBLIC),
                       Place("p2", "Dale Park", sensitivity=A.PUBLIC)])
        born, will = case.records("Event")[:2]
        born.place_id, will.place_id = "p1", "p2"
        will.description = "Note " * 42 + "Alder-12345"
        self.assertEqual(short(will.description), "Note " * 41 + "Note…")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = build_site(case, ProjectConfig(), root, directory_urls=True)
            entries = script(files["data/profile-matches-directory.js"])["rows"]
            terms = next(r["terms"] for r in entries if "Alder-12345" in r.get("terms", ""))
            self.assertIn("Clover Moor · Dale Park", terms)
            self.assertNotIn("data/research-queue.json", files)
            self.assertNotIn("data/research-queue.json", files["data/manifest.json"].read_text())
            # An empty private file is still protected by both checks.
            digest = sha256(b"[]\n").hexdigest()
            protected = {"Alder-123", "Moor Dale", digest}
            self.assertEqual([], leak_scan(root, protected, {digest}))
            (root / "unsafe.txt").write_text("Alder-123")
            (root / "copy.json").write_bytes(b"[]\n")
            self.assertEqual({"unsafe.txt", "copy.json"},
                             {item["file"] for item in leak_scan(root, protected, {digest})})

    def test_profile_export_carries_public_identity_conflicts_and_qualified_dates(self):
        case = chronology_case()
        ada = case.records("Person")[0]
        ada.names.append(Name("A. Fable", kind="alias"))
        ada.external_ids.append(ExternalIdentifier("wikitree", "Fable_Test-42"))
        ada.external_ids.append(ExternalIdentifier("familysearch", "9abc-def"))
        ada.event_ids.extend(["other-birth", "last"])
        case.add_many([
            Event("other-birth", "birth", date="1798", date_precision="year", participant_ids=["ada"]),
            Event("last", "death", date="ABT 1850", place_id="p", participant_ids=["ada"]),
            Place("p", "Fennwick", sensitivity=A.PUBLIC),
            Claim("recorded", "ada", "sex", "F", sensitivity=A.PUBLIC),
            Claim("job", "ada", "occupation", "Stationer", sensitivity=A.PUBLIC),
            Claim("old-job", "ada", "occupation", "Baker", status=ClaimStatus.REJECTED, sensitivity=A.PUBLIC),
        ])
        case.records("Event")[0].date_precision = "year"
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            index = json.loads(paths["data/people-index.json"].read_text())
            row = next(r for r in index if r["id"] == "ada")
            profile = json.loads(paths[row["json_url"]].read_text())
            self.assertEqual(row["html_url"], "people/" + profile["catalogue_id"] + ".html")
            self.assertEqual("https://www.wikitree.com/wiki/Fable_Test-42", profile["wikitree_url"])
            self.assertIn(profile["wikitree_url"], paths[row["html_url"]].read_text())
            self.assertEqual("https://www.familysearch.org/tree/person/details/9ABC-DEF", profile["familysearch_url"])
            self.assertIn(profile["familysearch_url"], paths[row["html_url"]].read_text())
            self.assertEqual(2, paths[row["html_url"]].read_text().count("data-profile-shortcut"))
            self.assertEqual(["A. Fable"], profile["identity"]["aliases"])
            self.assertEqual(["Stationer"], profile["identity"]["occupations"])
            self.assertEqual("Female", profile["identity"]["gender"])
            self.assertEqual(["Fennwick"], profile["identity"]["locations"])
            self.assertEqual("Fennwick", profile["vitals"]["death"]["place"])
            self.assertEqual("estimated", profile["vitals"]["death"]["status"])
            self.assertEqual("uncertain", profile["vitals"]["birth"]["status"])
            self.assertEqual(profile["vitals"], profile["presentation"]["vitals"])
            self.assertEqual(["father"], profile["father_ids"])
            self.assertEqual([], profile["mother_ids"])
            self.assertEqual("entry", profile["presentation"]["record_associations"][0]["citation_id"])
            self.assertEqual(["Two different birth dates are recorded."], profile["warnings"])
            self.assertEqual(["born", "other-birth"], profile["record_comparisons"][0]["record_ids"])

    def test_dossier_and_catalogue_keep_the_same_dated_event_and_disclose_alternatives(self):
        case = chronology_case()
        case.records("Event")[0].date_precision = "year"
        case.records("Person")[0].event_ids.append("undated")
        case.add_many([
            Event("earlier", "birth", date="1789", date_precision="year", participant_ids=["ada"]),
            Event("undated", "birth", place_id="other", participant_ids=["ada"]),
            Place("other", "Fictional Corner", sensitivity=A.PUBLIC),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            people = json.loads(paths["data/people-index.json"].read_text())
            row = next(p for p in people if p["id"] == "ada")
            dossier = json.loads(paths[row["html_url"].replace(".html", ".json")].read_text())
            self.assertEqual(row["birth_year"], 1789)
            self.assertIsNone(row["birth_place"])
            self.assertEqual(dossier["vitals"]["birth"]["event_id"], "earlier")
            shared = script(paths["data/site-data.js"])
            ada = next(p for p in shared["people"] if p["id"] == "ada")
            self.assertEqual(ada["vital_events"], {"birth": "earlier"})
            self.assertEqual({e["id"] for e in dossier["events"] if e["kind"] == "birth"},
                             {"born", "earlier", "undated"})
            self.assertIn("Two different birth dates are recorded.", dossier["warnings"])
            self.assertIn("b. 1789", paths[row["html_url"]].read_text())

    def test_networks_match_both_ends_and_dossier_schema(self):
        index = json.loads(self.paths["data/people-index.json"].read_text())
        schema = json.loads(self.paths["data/schema/person.schema.json"].read_text())
        people = {p["id"]: p for p in index}
        for p in index:
            profile = json.loads(self.paths[p["json_url"]].read_text())
            self.assertFalse(set(schema["required"]) - profile.keys())
            self.assertEqual(profile["canonical_url"], "https://example.invalid/family/" + p["url"])
            self.assertEqual(p["url"][:-5] + ".json", p["json_url"])
            network = json.loads(self.paths[p["network_url"]].read_text())
            self.assertEqual(1, network["depth"])
            self.assertEqual(p["id"], network["person"]["id"])
            self.assertIn(p["resolve_url"], self.paths)
            for edge in network["relationships"]:
                self.assertIn(edge, profile["relationships"][edge["relationship"]])
                self.assertEqual(edge["json_url"], people[edge["id"]]["json_url"])
                self.assertEqual({p["id"], edge["id"]}, {edge["subject_id"], edge["object_id"]})
                claims = edge.get("claim_ids", [])
                if len(claims) == 1:
                    self.assertEqual(claims[0], edge["claim_id"])
                else:
                    self.assertNotIn("claim_id", edge)

    def test_each_dynamic_target_exists_and_every_html_id_is_unique(self):
        targets = {}
        for name, path in self.paths.items():
            if path.suffix == ".html":
                doc = Targets(path)
                self.assertFalse(doc.duplicates, (name, doc.duplicates))
                targets[name] = doc.targets

        def check(url):
            parsed = urlsplit(url)
            self.assertFalse(parsed.netloc, url)
            self.assertIn(parsed.path, targets, url)
            if parsed.fragment and "=" not in parsed.fragment:
                self.assertIn(unquote(parsed.fragment), targets[parsed.path], url)

        for path in self.root.glob("data/*-directory.js"):
            for row in script(path)["rows"]:
                check(row["url"])
                for url, _ in row.get("links", []):
                    check(url)
        for row in script(self.paths["data/search-records.js"]):
            check(row["u"])
        dossiers = list(self.root.glob("data/dossiers/p-*.json"))
        self.assertEqual(len(dossiers), 42)
        for file in dossiers:
            data = json.loads(file.read_text())
            check(data["url"])
            for items in data["references"].values():
                for item in items:
                    check(item["url"])

    def test_complete_chunks_and_no_private_entries_in_any_view(self):
        projected = json.loads(self.paths["data/site.json"].read_text())
        manifest = json.loads(self.paths["data/chunks.json"].read_text())
        for key, group in manifest.items():
            rows = []
            for path in group["files"]:
                chunk = json.loads(self.paths[path].read_text())
                self.assertLessEqual(len(chunk), 250)
                rows.extend(chunk)
            self.assertEqual(rows, projected[key], key)
        for name, path in self.paths.items():
            rendered = path.read_text()
            for sentinel in ("Withheld Example", "Mystery Example", "person:not-visible", "person:not-approved"):
                self.assertNotIn(sentinel, rendered, name)
        self.assertEqual(len(script(self.paths["data/cohorts.js"])["people"]), 42)
        self.assertEqual(len(list(self.root.glob("references/*.html"))), len(projected["citations"]))

    def test_numbered_browse_links_stay_bounded_for_very_large_indexes(self):
        nav = browse_navigation("../", lambda i: f"browse/item-{i}.html", 502, 10000)
        for page in (1, 501, 503, 10000):
            self.assertIn(f'href="../browse/item-{page}.html"', nav)
        self.assertIn('aria-current="page">502', nav)
        self.assertLessEqual(nav.count("href="), 10)

    def test_paged_collections_remove_only_owned_content_on_rebuild(self):
        # Cross the long browse page and several sheets of detailed results.
        page_count = BROWSE_SIZE // PAGE_SIZE + 1
        total = PAGE_SIZE * page_count + 1
        case = ResearchCase("fictional", "Fictional")
        case.add_many(
            [
                Person(f"row:{i}", names=[Name(f"Example {i}")], living=L.DECEASED, sensitivity=A.PUBLIC)
                for i in range(total)
            ]
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            build_site(case, ProjectConfig(), root, directory_urls=True)
            keep = root / "browse/editor.html"
            keep.write_text("Editor copy")
            second = root / "browse/profile-matches-2.html"
            self.assertTrue(second.is_file())
            page_two = root / "catalogue/browse/page-2.html"
            self.assertIn("../../browse/person-index-2.html", page_two.read_text())
            self.assertIn('href="browse/person-index-2.html"', (root / "person-index.html").read_text())
            second_list = (root / "browse/person-index-2.html").read_text()
            self.assertIn('href="../person-index.html"', second_list)
            self.assertIn('aria-current="page">2', second_list)
            self.assertIn("Page 2 of 2.", second_list)
            items = second_list.split('class="reader-list browse-list">')[1].split("</ul>")[0]
            self.assertEqual(total - BROWSE_SIZE, items.count("<li>"))
            self.assertTrue((root / "people/by-name/e.html").is_file())
            sheet = root / json.loads((root / "data/entry-points.json").read_text())["people/by-name/e.html"]
            more = sheet.with_name(sheet.stem + "-2.html")
            self.assertIn(more.name, sheet.read_text())
            self.assertEqual(PAGE_SIZE, sheet.read_text().count('data-label="Person"'))
            self.assertEqual(PAGE_SIZE, more.read_text().count('data-label="Person"'))
            last = sheet.with_name(f"{sheet.stem}-{page_count + 1}.html")
            self.assertEqual(1, last.read_text().count('data-label="Person"'))
            self.assertIn("../people/", second.read_text())
            self.assertEqual(len(script(root / "data/profile-matches-directory.js")["rows"]), total)
            self.assertEqual("timeline.html", json.loads((root / "data/entry-points.json").read_text())["timeline/"])
            build_site(ResearchCase("empty", "Empty"), ProjectConfig(), root)
            self.assertFalse(second.exists())
            self.assertFalse(page_two.exists())
            self.assertFalse((root / "people/by-name/e.html").exists())
            self.assertFalse(sheet.exists())
            self.assertFalse(more.exists())
            self.assertFalse((root / "map/index.html").exists())
            for name in (
                "llms.txt",
                "health.json",
                "data/manifest.json",
                "data/records-index.json",
                "data/chunks/people-index-1.json",
                "data/research-queue.json",
            ):
                self.assertFalse((root / name).exists(), name)
            self.assertFalse((root / "data/profile-matches-directory.js").exists())
            self.assertFalse(list(root.glob("data/dossiers/*.json")))
            self.assertFalse((root / "data/cohorts.js").exists())
            self.assertEqual(keep.read_text(), "Editor copy")
            self.assertFalse(_owned("browse/editor.html"))
            self.assertFalse(_owned("data/dossiers/my-notes.json"))

    def test_multi_year_citation_has_a_bookmark_for_each_stated_year_and_one_chronology_entry(self):
        case = ResearchCase("dual", "A pair of returns")
        case.add_many([
            Source("roll", "The two rolls", "census", sensitivity=A.PUBLIC),
            Citation("a", "roll", record_date="1841 and 1911", sensitivity=A.PUBLIC),
            Citation("b", "roll", record_date="1890 and 1892", sensitivity=A.PRIVATE),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            row, = script(paths["data/references-directory.js"])["rows"]
            self.assertEqual((1841, [1911], "1841 and 1911"), (row["year"], row["other_years"], row["dates"]))
            item, = script(paths["data/records-index.js"])["rows"]
            self.assertEqual((1841, [1911]), (item["y"], item["ys"]))
            aliases = json.loads(paths["data/entry-points.json"].read_text())
            prefix = "sources/census/unresolved/"
            for year in (1841, 1911):
                self.assertIn(f"&year={year}#source-list", aliases[f"{prefix}{year}/"])
            for key in ("1842", "1892", "1900-1949"):
                self.assertNotIn(f"{prefix}{key}/", aliases)

    def test_collected_references_include_unattached_and_uncited_sources_once(self):
        case = ResearchCase("fictional-references", "Fictional reference library")
        case.add(Source("book", "Public book", "accounts", sensitivity=A.PUBLIC))
        case.add(Source("bibliography", "Bibliography only", "handbook", sensitivity=A.PUBLIC))
        case.add(Source("private-book", "Restricted text", "ledger", sensitivity=A.PRIVATE))
        case.add(Citation("r1", "book", locator="entry 1", record_date="1810", sensitivity=A.PUBLIC))
        case.add(Citation("r2", "book", locator="entry 2", record_date="1811", sensitivity=A.PUBLIC))
        case.add(Citation("secret", "book", locator="restricted entry", sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            rows = script(paths["data/references-directory.js"])["rows"]
            self.assertEqual([1810, 1811, None], [r.get("year") for r in rows])
            self.assertEqual(["r1", "r2", "bibliography"], [r["record_id"] for r in rows])
            self.assertEqual(["book", "Public book"], rows[0]["source"])
            self.assertEqual("Citation only", rows[0]["tags"]["held"])
            self.assertEqual("No profile", rows[0]["tags"]["profile"])
            self.assertEqual(["No person linked", "No person linked", "Bibliography only"],
                             [r["tags"]["use"] for r in rows])
            self.assertEqual(3, len(set(r["url"] for r in rows)))
            self.assertNotIn("restricted", str(rows).casefold())
            aliases = json.loads(paths["data/entry-points.json"].read_text())
            self.assertNotIn("sources/ledger/", aliases)
            self.assertFalse(any(path.startswith("sources/ledger/") for path in aliases))
            group = "sources/accounts/unresolved/"
            self.assertEqual(aliases[group], "sources.html?cat=accounts&country=unresolved#source-list")
            self.assertEqual(aliases[group + "1810/"], "sources.html?cat=accounts&country=unresolved&year=1810#source-list")
            self.assertIn("period=1800-1849", aliases[group + "1800-1849/"])
            self.assertIn("year=undated", aliases["sources/handbook/unresolved/undated/"])
            self.assertNotIn(group + "undated/", aliases)
            self.assertIn('aria-label="Record-type guides"', paths["sources.html"].read_text())
            self.assertNotIn(group + "1812/", aliases)
            self.assertEqual(["accounts", "accounts", "handbook"], [r['collection'] for r in rows])
            guide = paths[aliases["sources/accounts/"]].read_text()
            self.assertIn('data-collection="accounts"', guide)
            self.assertIn("1810–1811", guide)
            self.assertIn("Complete collection index · 2 references", guide)
            self.assertLess(guide.index(rows[0]["url"]), guide.index(rows[1]["url"]))
            self.assertIn("Bibliography only", paths[aliases["sources/handbook/"]].read_text())
            self.assertIn("../data/references-directory.js", guide)
            self.assertNotIn("restricted entry", guide)
            self.assertNotIn("Bibliography only", guide)
            self.assertIn("../" + aliases["sources/accounts/"], paths[rows[0]["url"]].read_text())
            self.assertNotIn("map/data/ydna-timeline.json", paths)
            with paths["data/source-review.csv"].open(newline="") as file:
                self.assertEqual([(r["id"], r["direction"]) for r in csv.DictReader(file)],
                                 [("r1", "unassessed"), ("r2", "unassessed")])
            self.assertIn('data-references="other"', paths["records.html"].read_text())
            self.assertEqual("references.html", json.loads(paths["data/entry-points.json"].read_text())["sources/browse/"])

    def test_one_register_with_many_entries_keeps_every_citation_reachable(self):
        count = 252
        case = ResearchCase("fictional", "Fictional")
        case.add(Source("source", "Invented register", "register", sensitivity=A.PUBLIC))
        case.add_many(
            [
                Citation(
                    f"citation:{n}",
                    "source",
                    locator=f"folio {n}",
                    sensitivity=A.PUBLIC,
                    transcription="This is an invented example. " * 95,
                )
                for n in range(count)
            ]
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            build_site(case, ProjectConfig(), root, directory_urls=True)
            manifest = json.loads((root / "data/manifest.json").read_bytes())
            chunks = next(ds["chunks"] for ds in manifest["datasets"] if ds["name"] == "records")
            self.assertEqual([part["count"] for part in chunks], [250, 2])
            rows = [r for part in chunks for r in json.loads((root / part["url"]).read_bytes())]
            self.assertEqual(rows, json.loads((root / "data/records-index.json").read_bytes()))
            listings = list(root.glob("sources/c-*.html"))
            self.assertGreater(len(listings), 1)
            self.assertLess(max(p.stat().st_size for p in listings), 100_000)
            self.assertIn(f"Browse all {count} citations", (root / "sources.html").read_text())
            self.assertEqual(sum(p.read_text().count('class="read-record"') for p in listings), count)
            self.assertEqual(len(list(root.glob("references/*.html"))), count)
            indexes = list(root.glob("collections/t-*.html"))
            self.assertGreater(len(indexes), 1)
            self.assertLess(max(p.stat().st_size for p in indexes), 100_000)
            all_rows = [url for page in indexes for url in re.findall(r'href="\.\./(references/r-[a-f0-9]+\.html)"', page.read_text())]
            self.assertEqual(len(all_rows), count)
            self.assertEqual(set(all_rows), {p.relative_to(root).as_posix() for p in root.glob("references/*.html")})
            self.assertTrue(all(_owned(p.relative_to(root).as_posix()) for p in listings))
            check = check_site(root)
            self.assertEqual(check["broken"] + check["missing_anchors"], [])
            build_site(ResearchCase("empty", "Empty"), ProjectConfig(), root)
            self.assertFalse(any(root.glob("data/chunks/records-index-*.json")))
            self.assertFalse(any(root.glob("sources/c-*.html")))
            self.assertFalse((root / "sources/register/index.html").exists())

    def test_index_descriptions_and_unread_copies_are_distinct_from_transcriptions(self):
        case = quay_records()
        case.add(Citation("c4", "s1", locator="entry 7", abstract="Harbour fees collected from a fisher.", sensitivity=A.PUBLIC))
        case.add(Citation("c5", "s1", locator="entry 9", transcription="Two pennies received.", sensitivity=A.PUBLIC))
        case.add(Citation("c6", "s1", locator="entry 10", sensitivity=A.PUBLIC))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp), directory_urls=True)
            rows = script(paths["data/transcriptions-directory.js"])["rows"]
            self.assertEqual(4, len(rows))
            self.assertEqual("Transcribed", rows[0]["tags"]["stage"])
            self.assertIn('id="passage-index-description"', paths[rows[0]["url"]].read_text())
            aliases = json.loads(paths["data/entry-points.json"].read_text())
            self.assertIn('transcriptions.html?stage=To+transcribe#readings', paths["transcriptions.html"].read_text())
            for row in rows[1:]:
                self.assertEqual("To transcribe", row["tags"]["stage"])
                target, fragment = row["url"].split("#")
                self.assertEqual("passage-index-description", fragment)
                self.assertEqual(row["url"], aliases["research/transcriptions/" + Path(target).stem + "/"])
                page = paths[target].read_text()
                self.assertIn("A record to transcribe", page)
                self.assertIn('data-annotation-source=', page)
                self.assertNotIn('data-reading="transcription"', page)
                self.assertNotIn("Withheld imports", page)
            result = check_site(Path(temp))
            self.assertEqual([], result["broken"] + result["missing_anchors"])

    def test_kinship_register_deduplicates_shared_sources_and_links_to_their_page(self):
        case = quay_records()
        keys = [f"reading-{i}" for i in range(40)]
        for key in keys:
            case.add(Citation(key, "s1", locator=key, transcription="Aster and Birch at the quay. " * 18, sensitivity=A.PUBLIC))
        for name in ("Aster", "Birch"):
            case.add(Person(name, names=[Name(name)], living=L.DECEASED, sensitivity=A.PUBLIC))
            case.add(Claim("note-" + name, name, "name", name, citation_ids=keys, sensitivity=A.PUBLIC))
            partner = name + "-partner"
            case.add(Person(partner, names=[Name(name + " partner")], living=L.DECEASED, sensitivity=A.PUBLIC))
            case.add(Relationship("marriage-" + name, name, partner, "spouse", sensitivity=A.PUBLIC))
        case.add(ResearchQuestion("who", "Who paid the toll?", ["Aster"], next_record="Try the quay register.", sensitivity=A.PUBLIC))
        case.add(ResearchQuestion("secret", "Private follow-up", ["Birch"], sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as temp:
            paths = build_site(case, ProjectConfig(), Path(temp), directory_urls=True)
            pages = {key: path.read_text() for key, path in paths.items() if key.startswith("readings/families")}
            self.assertGreater(len(pages), 1)
            whole = "".join(pages.values())
            self.assertEqual(80, whole.count('class="kinship-reading"'))
            self.assertEqual(40, whole.count('class="kinship-source"'))
            self.assertIn("Try the quay register.", whole)
            self.assertNotIn("Private follow-up", whole)
            for key, page in pages.items():
                self.assertLess(len(page.encode()), 100_000, key)
                target = re.search(r'href="\.\./([^"]+)#original-sources"', page)[1]
                self.assertNotEqual("readings/families.html", target)
                self.assertIn('id="original-sources"', pages[target])

    def test_reading_directory_has_collection_and_person_filters_and_copy_routes(self):
        from urllib.parse import quote

        readings = self.paths["transcriptions.html"].read_text()
        rows = script(self.paths["data/transcriptions-directory.js"])["rows"]
        self.assertIn('<figure class="reading-cover"><blockquote>', readings)
        self.assertIn('class="reading-people"', readings)
        guide = "readings/families.html"
        self.assertIn(guide, readings)
        self.assertTrue(_owned(guide))
        families = self.paths[guide].read_text()
        self.assertIn('class="kinship-reading"', families)
        for target in ("research-followup", "original-families", "original-sources"):
            self.assertEqual(1, families.count(f'id="{target}"'))
            self.assertIn(f'../{guide}#{target}', families)
        self.assertIn('class="kinship-source" id="source-r-', families)
        self.assertIn('Related person', families)
        self.assertEqual(len(set(re.findall(r'id="(source-r-[^"]+)"', families))), families.count('class="kinship-source"'))
        self.assertIn('../branches/g-', families)
        self.assertIn('../readings/r-', families)
        self.assertIn('../references/r-', families)
        self.assertNotIn('Withheld Example', families)
        self.assertNotIn('assets/annotations.js', families)
        for row in rows:
            group = quote(row["tags"]["collection"], safe="")
            self.assertIn(f'transcriptions.html?collection={group}#readings', readings)
            for pid, name in row.get("people", []):
                self.assertIn(f'transcriptions.html?person={quote(pid, safe="")}#readings', readings)
                self.assertIn(name, row["terms"])
        copies = self.paths["source-copies.html"].read_text()
        routes = {r["tags"]["route"] for r in script(self.paths["data/source-copies-directory.js"])["rows"]}
        self.assertTrue(routes)
        for route in routes:
            target = f'source-copies.html?route={quote(route, safe="")}#readings'
            self.assertEqual(copies.count(target), 1)
        self.assertEqual(copies.count('id="readings"'), 1)

    def test_a_public_objection_takes_priority_over_a_supporting_records_limit(self):
        config = ProjectConfig.load(DEMO / "genealogy.toml")
        case = CaseStore(DEMO / "cases").load(config.default_case)
        case.add(Evidence("e-support", "rel:parent:10", "cite:register", "The clerk names the parent.",
                          limitation="A second record would help.", sensitivity=A.PUBLIC))
        case.add(Evidence("e-objection", "rel:parent:10", "cite:returns", "Another father is named.",
                          supports=False, sensitivity=A.PUBLIC))
        case.add(Evidence("e-objection-private", "rel:parent:10", "cite:register", "Withheld objection.",
                          supports=False, sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as directory:
            paths = build_site(case, config, Path(directory))
            data = script(paths["data/candidate-matches-directory.js"])
            entry = next(m for m in data["rows"] if m.get("clue"))
            self.assertEqual("The clerk names the parent.", entry["clue"][1])
            self.assertEqual("Another father is named.", entry["caution"][1])
            self.assertNotEqual(entry["clue"][0], entry["caution"][0])
            page = paths["candidate-matches.html"].read_text()
            self.assertIn("Another father is named.", page)
            self.assertNotIn("Withheld objection.", page + str(data))

    def test_possible_parents_have_individual_readings_with_the_original_assessment(self):
        matches = script(self.paths["data/candidate-matches-directory.js"])["rows"]
        self.assertTrue(matches)
        profiles = [p.read_text() for name, p in self.paths.items() if name.startswith("people/p-") and name.endswith(".html")]
        html = "".join(profiles)
        for match in matches:
            self.assertEqual(1, html.count(f'id="candidate-{match["key"]}"'))
        self.assertIn('id="parent-candidates"', html)
        self.assertIn('>Review the relationship</a>', html)
        self.assertNotIn("Withheld Example", html)

    def test_published_readings_keep_each_citation_on_a_shared_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths, body = manuscript_example(Path(tmp), shared=True)
            targets = json.loads(paths["data/reading-targets.json"].read_text())["targets"]
            self.assertEqual(["images/A%20%26%20B.png"], list(targets))
            self.assertEqual({"r1", "r3"}, {t["citation_id"] for t in next(iter(targets.values()))})
            rows = {r["id"]: r for r in json.loads(paths["data/published-readings.json"].read_text())["rows"]}
            self.assertEqual({"r1", "r3"}, set(rows))
            self.assertEqual(body, rows["r1"]["transcription"])
            self.assertEqual(["a"], rows["r1"]["people"])
            self.assertEqual("Index entry only.", rows["r3"]["abstract"])
            self.assertFalse(rows["r3"]["transcription"])
            self.assertNotIn("Withheld reading", str(rows))
            self.assertNotIn("data/profile-suggestions.json", paths)
            bulk = {r["url"] for r in json.loads(paths["data/manifest.json"].read_text())["bulk_exports"]}
            for name in ("data/reading-targets.json", "data/published-readings.json"):
                self.assertIn(name, bulk)
                self.assertTrue(_owned(name))
                self.assertIn(name, paths["collections/copies.html"].read_text())
                self.assertIn(name, paths["data.html"].read_text())
            self.assertFalse(check_site(Path(tmp))["broken"])

    def test_the_full_transcript_is_searchable_and_copies_use_the_exact_site_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths, body = manuscript_example(Path(tmp))
            index = script(paths["data/transcriptions-directory.js"])
            self.assertEqual(len(index["rows"]), 1)
            entry = index["rows"][0]
            landing = paths["transcriptions.html"].read_text()
            self.assertIn('class="reading-cover"', landing)
            self.assertIn('src="images/A%20%26%20B.png"', landing)
            self.assertIn('class="reading-counts"', landing)
            self.assertIn('transcriptions.html?collection=A%20fictional%20register#readings', landing)
            self.assertNotIn("Withheld reading", landing)
            self.assertNotIn("Withheld reading", str(index))
            self.assertIn("quayside", entry["terms"])
            self.assertNotIn("quayside", entry["detail"])
            self.assertEqual("Published copy", entry["tags"]["copy"])
            url = entry["url"]
            self.assertTrue(url.startswith("readings/r-") and _owned(url))
            html = paths[url].read_text()
            self.assertIn(body, html)
            self.assertIn("transcription-hero", html)
            self.assertIn('data-check-spelling>Arda</span>', html)
            self.assertIn('data-check-spelling>Ard</span>', html)
            self.assertIn("data-guided-passage", html)
            self.assertIn(f'href="{url}"', landing)
            record = url.replace("readings/", "references/")
            self.assertIn(f'href="../{record}"', html)
            source = paths[record].read_text()
            self.assertIn(f'href="../{url}"', source)
            self.assertIn('data-annotation-source="r1" data-expanded', source)
            self.assertIn('<h2>Published source evidence</h2>', source)
            self.assertIn('<h2>Assertions and assessments</h2>', source)
            self.assertIn('data-source-person="a"', source)
            self.assertLess(source.index('class="reference-assessment"'), source.index("data-annotation-source"))
            alias = "research/transcriptions/" + Path(url).stem + "/"
            self.assertIn("../../../" + url, paths[alias + "index.html"].read_text())
            self.assertIn('data-copy href="../images/A%20%26%20B.png"', html)
            self.assertIn('data-reading="transcription"', html)
            self.assertIn("../assets/manuscript.js", html)
            self.assertIn("../assets/annotations.js", html)
            self.assertIn('data-annotation-source="r1"', html)
            item_path = "data/readings/" + Path(entry["url"]).stem + ".json"
            self.assertIn('download href="../' + item_path + '"', html)
            self.assertTrue(_owned(item_path))
            reading = json.loads(paths[item_path].read_text())
            self.assertEqual(body, reading["citation"]["transcription"])
            self.assertEqual(["images/A%20%26%20B.png"], reading["copies"])
            gallery = paths["collections/copies.html"].read_text()
            self.assertIn('../images/A%20%26%20B.png', gallery)
            self.assertIn(body, gallery)
            self.assertNotIn("Withheld reading", gallery)
            self.assertIn("../assets/manuscript.js", gallery)
            self.assertTrue(_owned("collections/copies.html"))
            self.assertNotIn("readings/families.html", paths)
            self.assertNotIn("Withheld reading", str(reading))
            self.assertNotIn("Withheld reading", html)
            self.assertFalse(check_site(Path(tmp))["broken"])

    def test_source_notebook_keeps_authored_groups_with_stable_links_and_one_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths, _ = manuscript_example(root, authored=True)
            profile, = [p for p in paths if p.startswith("people/p-") and p.endswith(".html")]
            html = paths[profile].read_text()
            image = html.split('<header class="dossier-hero">', 1)[1].split('</header>', 1)[0]
            self.assertIn('class="profile-document"', image)
            self.assertIn('src="../images/A%20%26%20B.png"', image)
            self.assertIn("View the record · A fictional register", image)
            notes = html.split('id="source-notebook"', 1)[1].split('data-notebook-body', 1)[0]
            self.assertFalse(Targets(paths[profile]).duplicates)
            self.assertEqual(2, notes.count('class="notebook-account"'))
            self.assertIn('2 studies · ', notes)
            self.assertLess(notes.index("Family &amp; work"), notes.index("Other records"))
            self.assertEqual(1, notes.count('id="notebook-places"'))
            self.assertIn("Fiction Quay", notes)
            self.assertIn("assets/study-map.js", html)
            self.assertIn(">the entry</a>", notes)
            self.assertNotIn("County text", notes)
            self.assertNotIn("Withheld biography", html)
            self.assertNotIn("Withheld reading", html)
            self.assertFalse(check_site(root)["broken"])

    def test_biography_image_requires_one_approved_copy_linked_from_the_account(self):
        case = ResearchCase("previews", "Fictional record previews")
        case.add_many([
            Person("a", names=[Name("Arda")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Source("book", "Register", "register", sensitivity=A.PUBLIC),
            Citation("r1", "book", locator="page 1", sensitivity=A.PUBLIC),
            Citation("r2", "book", locator="page 2", sensitivity=A.PUBLIC),
            Study("work", "Work", kind="biography", related_ids=["a", "r1"], body="A note.", sensitivity=A.PUBLIC),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            for files in ({}, {"other.png": ("r2",)}, {"copy.pdf": ("r1",)},
                          {"one.jpg": ("r1",), "two.png": ("r1",)}):
                paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True, published_files=files)
                profile, = [p for p in paths if p.startswith("people/p-") and p.endswith(".html")]
                self.assertNotIn('class="profile-document"', paths[profile].read_text())

    def test_only_a_single_named_subject_inherits_a_notebook_without_citations(self):
        case = ResearchCase("accounts", "Fictional biographies")
        case.add_many([
            Person("a", names=[Name("Anne")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Person("b", names=[Name("Bea")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Study("one", "The toll bridge", kind="source-notebook", body="The one-person account.",
                  related_ids=["a"], sensitivity=A.PUBLIC),
            Study("two", "Two families", kind="biography", body="Two families shared the bridge.",
                  related_ids=["a", "b"], sensitivity=A.PUBLIC),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp), directory_urls=True)
            pages = [p.read_text() for k, p in paths.items() if k.startswith("people/p-") and k.endswith(".html")]
            self.assertEqual(2, len(pages))
            profile, = [html for html in pages if 'id="source-notebook"' in html]
            self.assertIn("The one-person account.", profile)
            self.assertIn("<span>1 study</span>", profile)
            self.assertNotIn("Two families shared the bridge.", profile)
            self.assertNotIn("data-notebook-body", profile)
            self.assertNotIn("assets/study-map.js", profile)
            self.assertFalse(check_site(Path(tmp))["broken"])

    def test_source_notebook_keeps_records_past_the_preview_and_only_approved_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths, body = manuscript_example(root, extra=24)
            profile, = [p for p in paths if p.startswith("people/p-") and p.endswith(".html")]
            html = paths[profile].read_text()
            self.assertEqual(24, html.count('class="profile-date"'))
            self.assertIn('<span>25 records</span>', html)
            self.assertIn('id="source-notebook"', html)
            index = "data/notebooks/" + Path(profile).stem + ".js"
            rows = script(paths[index])
            self.assertEqual(25, len(rows))
            record = rows[-1]
            self.assertIn(record["reading"], paths)
            self.assertIn(record["url"], paths)
            self.assertEqual([["images/A%20%26%20B.png", "A & B.png"]], record["copies"])
            key = "data/notebooks/" + record["passage"] + ".js"
            self.assertEqual(body, script(paths[key]))
            files = {k for k in paths if k.startswith("data/notebooks/")}
            self.assertEqual({index, key}, files)
            self.assertTrue(all(map(_owned, files)))
            self.assertFalse(_owned("data/notebooks/my-research.js"))
            self.assertNotIn("Withheld reading", str(rows))
            build_site(quay_records(), ProjectConfig(), root, directory_urls=True)
            self.assertFalse(any((root / name).exists() for name in files))

    def test_continuation_pages_share_one_unabridged_reading_and_line_ids(self):
        case = ResearchCase("long", "A long transcription")
        body = ("Paper & ink.\n" * 4800) + "The final line."
        case.add(Source("s", "Fictional ledger", sensitivity=A.PUBLIC))
        case.add(Citation("c", "s", transcription=body, sensitivity=A.PUBLIC))
        for n in range(8):
            pid = f"p{n}"
            case.add(Person(pid, names=[Name(f"Reader {n}")], living=L.DECEASED, sensitivity=A.PUBLIC))
            case.add(Claim(f"claim{n}", pid, "occupation", "scribe", citation_ids=["c"],
                           status=ClaimStatus.SUPPORTED, sensitivity=A.PUBLIC))
        with tempfile.TemporaryDirectory() as tmp:
            paths = build_site(case, ProjectConfig(), Path(tmp))
            pages = [v for k, v in paths.items() if k.startswith("references/")]
            self.assertGreater(len(pages), 1)
            first = next(p for p in pages if "Page 1 of " in p.read_text())
            self.assertIn("Showing 6 of 8 links", first.read_text())
            self.assertEqual(3, first.read_text().count('class="reference-assessment"'))
            last = next(p for p in pages if "<h2>More linked people and places" in p.read_text())
            self.assertIn('data-source-person="p7"', last.read_text())
            self.assertIn("<h2>Further assessments and findings", last.read_text())
            item, = [k for k in paths if k.startswith("data/readings/") and k.endswith(".js")]
            self.assertEqual(body, script(paths[item]))
            self.assertTrue(_owned(item))
            for page in pages:
                html = page.read_text()
                self.assertLess(html.index(item), html.index("assets/manuscript.js"))
                self.assertIn('data-annotation-source="c"', html)
            self.assertFalse(check_site(Path(tmp))["broken"])

    def test_document_links_are_relative_and_passive(self):
        self.assertTrue(document_target("images/Book & will.jpg"))
        for target in (
            "",
            "file:///tmp/x",
            "https://example.invalid/",
            "https://example.invalid/photo.png",
            "C:/tmp/file.pdf",
            "/tmp/test.jpg",
            "../elsewhere.pdf",
            "images/../files/moved.png",
            "maps\\map.pdf",
            "a.js",
            "proof.html",
            "a/b.svg",
            "invalid\n.pdf",
        ):
            self.assertFalse(document_target(target), target)


class DatabaseReaderTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)
        self.ids = research_project(self.fx)
        self.out = self.fx.root / "public"

    def test_held_and_active_work_keeps_its_identity_and_plan(self):
        with self.fx.write() as tx:
            for state in ("in_progress", "parked", "answered", "withdrawn"):
                self.fx.research.add_question(
                    tx,
                    id=f"question:{state}",
                    status=state,
                    access="public",
                    question=f"Which entry should be checked for {state}?",
                    next_action="Find the first volume.",
                    links=[self.ids["isaac"]],
                )
        build_from_database(self.fx.project, self.out, build_date="2026-11-01")
        for view in ("queue", "review"):
            rows = script(self.out / f"data/{view}-directory.js")["rows"]
            by_id = {row["record_id"]: row for row in rows}
            self.assertEqual("In progress", by_id["question:in_progress"]["tags"]["status"])
            held = by_id["question:parked"]
            self.assertEqual("Next record supplied", held["tags"]["plan"])
            self.assertEqual("No external links", held["tags"]["profiles"])
            self.assertIn("Find the first volume.", held["detail"])
            self.assertNotIn("question:answered", by_id)
            self.assertNotIn("question:withdrawn", by_id)

    def test_direct_relationship_assessments_keep_their_stance_and_locator(self):
        with self.fx.write() as tx:
            self.fx.research.add_evidence(
                tx,
                claim_id=self.ids["rival"],
                citation_id=self.ids["citation"],
                stance="opposes",
                interpretation="The stated father differs.",
                limitation="The leaf is torn.",
            )
            self.fx.research.add_evidence(
                tx,
                claim_id=self.ids["rival"],
                citation_id=self.ids["citation"],
                stance="context",
                interpretation="Context alone does not support this link.",
            )
        build_from_database(self.fx.project, self.out, build_date="2026-11-01")
        read = (self.out / "references" / (_anchor(self.ids["citation"]) + ".html")).read_text()
        for term in (
            "Wren Harrow",
            "Isaac Harrow",
            "Caleb Harrow",
            "pp. 279-280",
            "I give to my son Isaac",
            "Supports",
            "The will names Isaac as son.",
            "Challenges",
            "The stated father differs.",
            "The leaf is torn.",
        ):
            self.assertIn(term, read)
        self.assertNotIn("Context alone", read)
        self.assertNotIn("Hidden Quillfeather", read)
        dossier = (self.out / "people" / ("p-" + _key(self.ids["isaac"]) + ".html")).read_text()
        with (self.out / "data/source-review.csv").open(newline="") as file:
            assessments = {r["assessment"]: r for r in csv.DictReader(file)}
        self.assertEqual(assessments["The will names Isaac as son."]["direction"], "supports")
        rival = assessments["The stated father differs."]
        self.assertEqual((rival["claim_id"], rival["limitation"], rival["direction"]),
                         (self.ids["rival"], "The leaf is torn.", "contrary"))
        self.assertNotIn("Context alone does not support this link.", assessments)
        pairs = json.loads((self.out / "data/person-links.json").read_text())
        relationship = pairs["relationships"][self.ids["rival"]]
        self.assertIn(self.ids["citation"], relationship["citations"])
        challenge = next(pairs["assessments"][key] for key in relationship["evidence"]
                         if not pairs["assessments"][key]["supports"])
        self.assertEqual(challenge["limitation"], "The leaf is torn.")
        self.assertNotIn("Context alone", str(pairs))
        self.assertIn("The stated father differs.", dossier)
        self.assertIn("The will names Isaac as son.", dossier)
        self.assertFalse(check_site(self.out)["broken"])

    def test_private_name_in_assessment_is_removed_from_dossier_and_downloads(self):
        with self.fx.write() as tx:
            self.fx.research.add_evidence(
                tx,
                claim_id=self.ids["rival"],
                citation_id=self.ids["citation"],
                interpretation="Hidden Quillfeather supplied this note.",
                limitation="No date supplied.",
            )
        build_from_database(self.fx.project, self.out, build_date="2026-11-01")
        for path in ["data/site.json", "references/" + _anchor(self.ids["citation"]) + ".html"]:
            content = (self.out / path).read_text()
            self.assertIn("Assessment withheld.", content)
            self.assertIn("No date supplied.", content)
            self.assertNotIn("Hidden Quillfeather", content)

    def test_imported_claim_links_survive_without_importing_private_assessments(self):
        cid = self.ids["citation"]
        # In-memory assertions have no originating file or import batch.
        with self.fx.write() as tx:
            loader = new_loader(self.fx.research, tx, batch_id=None, input_path="invented", origin="research")
            records = [
                Claim("clm-public", self.ids["isaac"], "household", "Listed with Sarah", [cid], sensitivity=A.PUBLIC),
                Claim("clm-private", self.ids["isaac"], "personal", "Private assertion", sensitivity=A.PRIVATE),
                Relationship(
                    "rel-mother",
                    self.ids["isaac"],
                    self.ids["sarah"],
                    "mother",
                    claim_ids=["clm-public", "clm-private"],
                    sensitivity=A.PUBLIC,
                ),
                Evidence("ev-private", "clm-public", cid, "Private interpretation", sensitivity=A.PRIVATE),
                Evidence("ev-public", "clm-public", cid, "The household is named.", sensitivity=A.PUBLIC),
            ]
            with patch.object(loader, "trace"):
                loader.load(records)
            loader.finish()
        case, _ = public_case(self.fx.project, build_year=2026)
        mother = next(r for r in case.records("Relationship") if r.id == "rel-mother")
        self.assertEqual(mother.claim_ids, ["clm-public"])
        build_from_database(self.fx.project, self.out, build_date="2026-11-01")
        output = (self.out / "data/site.json").read_text()
        self.assertIn("The household is named.", output)
        self.assertNotIn("Private interpretation", output)
        self.assertNotIn("Private assertion", output)

"""Native round trip, backup/restore, imports, GEDCOM, publication, builds and WikiTree comparison."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import unittest

from genealogy.adapters import resolve_adapter
from genealogy.catalogue import catalogue_data
from genealogy.cli import main
from genealogy.store import open_project
from genealogy.store.assets import prepare_managed, register_asset
from genealogy.store.backup import create_backup, restore_backup, verify_backup
from genealogy.store.build import LeakError, build_from_database, leak_scan, tree_digest
from genealogy.store.errors import StoreError
from genealogy.store.gedcom_export import export_gedcom
from genealogy.store.native import dumps, export_document, import_document, logical_digest
from genealogy.store.operations import import_genealogy_file, upgrade_cases
from genealogy.store.projection import public_case
from genealogy.store import proposals
from genealogy.store.wikitree_sync import compare, verify_applied

from store_fixtures import GEDCOM_7, Fixture
from test_atlas import shared_data


def research_project(fx: Fixture) -> dict[str, str]:
    """A small but complete fictional research picture."""
    r = fx.research
    ids: dict[str, str] = {}
    ids["wren"] = fx.person("Wren Harrow", sex="male", birth="1801")
    ids["sarah"] = fx.person("Sarah Harrow", sex="female", birth="1805")
    ids["isaac"] = fx.person("Isaac Harrow", sex="male", birth="1830")
    ids["caleb"] = fx.person("Caleb Harrow", sex="male", birth="1799")
    ids["living"] = fx.person("Nova Harrow", living="living", birth="1990")
    ids["private"] = fx.person("Hidden Quillfeather", access="private", birth="1802")
    with fx.write() as tx:
        source = r.register_source(tx, title="Invented will book", access="public", originality="original")
        record = r.add_record(tx, title="Will of Wren Harrow", source_id=source, access="public",
                              summary="Names wife Sarah and son Isaac.")
        citation = r.add_citation(tx, source_id=source, record_id=record, locator="pp. 279-280", access="public")
        r.add_transcription(tx, record_id=record, text="I give to my son Isaac...", access="public")
        father = r.relationship_claim(tx, child_id=ids["isaac"], relative_id=ids["wren"], role="father", access="public")
        rival = r.relationship_claim(tx, child_id=ids["isaac"], relative_id=ids["caleb"], role="father", access="public")
        r.relationship_claim(tx, child_id=ids["sarah"], relative_id=ids["wren"], role="spouse", access="public")
        r.add_evidence(tx, claim_id=father, citation_id=citation, interpretation="The will names Isaac as son.")
        r.assess(tx, father, new=True, status="possible", estimate_percent=44, estimate_kind="subjective")
        r.assess(tx, rival, new=True, status="possible", estimate_percent=20, estimate_kind="subjective")
        hidden = r.relationship_claim(tx, child_id=ids["isaac"], relative_id=ids["private"], role="mother", access="public")
        r.assess(tx, hidden, new=True, status="possible")
        r.add_finding(tx, statement="The will names Isaac as Wren's son.", recorded_on="2026-10-23", status="current",
                      access="public", links=[ids["isaac"], ids["wren"], (citation, "citation")])
        r.add_finding(tx, statement="Hidden Quillfeather witnessed the will.", access="public", links=[ids["private"]])
        r.log_search(tx, scope="Invented burials 1860-1875", result="nothing found", outcome="negative",
                     access="public", links=[ids["isaac"]])
        r.add_question(tx, question="Which Isaac does the will mean?", access="public", links=[ids["isaac"]])
    with fx.write() as tx:
        r.assess(tx, father, expected_revision=1, status="proved", estimate_percent=95, estimate_kind="subjective")
    ids.update(father=father, rival=rival, citation=citation, record=record, source=source)
    return ids


class NativeAndBackup(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.ids = research_project(self.fx)
        prose = self.fx.root / "brief.md"
        prose.write_text("# Research brief\n\nInvented prose about the Harrow will.\n", encoding="utf-8")
        prepared = prepare_managed(self.fx.project, prose)
        with self.fx.write() as tx:
            asset = register_asset(self.fx.project, tx, prose, kind="prose", prepared=prepared)
            self.fx.research.add_note(tx, asset_id=asset["id"], kind="brief", links=[self.ids["isaac"]])

    def tearDown(self) -> None:
        self.fx.close()

    def test_native_export_is_deterministic_and_round_trips(self) -> None:
        first = dumps(export_document(self.fx.project.store))
        self.assertEqual(first, dumps(export_document(self.fx.project.store)))
        restored = import_document(json.loads(first), self.fx.root / "copy.sqlite")
        self.assertEqual(dumps(export_document(restored)), first)
        self.assertEqual(logical_digest(restored), logical_digest(self.fx.project.store))
        document = json.loads(first)
        self.assertTrue(document["tables"]["assessment_revision"])
        self.assertTrue(document["tables"]["audit_log"])
        restored.close()

    def test_backup_restores_into_a_fresh_location_with_files(self) -> None:
        backup = create_backup(self.fx.project, self.fx.root / "backup")
        self.assertEqual(verify_backup(Path(backup["path"])), [])
        report = restore_backup(Path(backup["path"]), self.fx.root / "restored")
        restored = open_project(self.fx.root / "restored")
        self.assertEqual(logical_digest(restored.store), logical_digest(self.fx.project.store))
        asset = restored.store.one("SELECT * FROM asset WHERE kind='prose'")
        self.assertIn("Invented prose", (restored.root("managed") / asset["path"]).read_text(encoding="utf-8"))
        self.assertEqual(report["files"], 1)
        restored.close()

    def test_tampered_backup_is_refused(self) -> None:
        backup = Path(create_backup(self.fx.project, self.fx.root / "backup")["path"])
        target = next((backup / "package" / "files").rglob("*.md"))
        target.chmod(0o600)
        target.write_text("changed", encoding="utf-8")
        self.assertTrue(verify_backup(backup))
        with self.assertRaises(ValueError):
            restore_backup(backup, self.fx.root / "restored")


class PublicationAndBuild(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.ids = research_project(self.fx)

    def tearDown(self) -> None:
        self.fx.close()

    def _all_text(self, root: Path) -> str:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace") + path.as_posix()
                         for path in root.rglob("*") if path.is_file())

    def test_rejected_death_leaves_the_witness_link_but_no_death_in_the_rebuilt_tree(self):
        fx, out = self.fx, self.fx.root / "site"
        witness, subject = self.ids["isaac"], self.ids["wren"]
        with fx.write() as tx:
            place = fx.research.create_place(tx, name="East Wick")
            own = fx.research.add_event(tx, kind="death", date_start="1899", date_kind="exact", place_id=place,
                                        participants=[(witness, "principal")], access="public")
            claim = fx.research.create_claim(tx, kind="vital", subject_person_id=witness, event_id=own,
                                             predicate="death", proposition="A proposed death", access="private")
            fx.research.assess(tx, claim, new=True, confidence="probable")
            other = fx.research.add_event(tx, kind="death", date_start="1867", date_kind="exact", place_id=place,
                                          participants=[(subject, "principal"), (witness, "witness")], access="public")
        build_from_database(fx.project, out)
        self.assertIn(own, {e["id"] for e in shared_data(out)["events"]})
        with fx.write() as tx:
            fx.research.assess(tx, claim, expected_revision=1, confidence="disproved")
        build_from_database(fx.project, out)
        public = json.loads((out / "data/site.json").read_text())
        for dataset in (public, shared_data(out)):
            events = {e["id"]: e for e in dataset["events"]}
            self.assertNotIn(own, events)
            self.assertEqual([witness], events[other]["non_principal_ids"])
            self.assertEqual({subject, witness}, set(events[other]["participant_ids"]))
            self.assertEqual("death", events[other]["kind"])
        people = {p["id"]: p for p in catalogue_data(public)["people"]}
        self.assertEqual("1867", people[subject]["death_date"])
        self.assertNotIn("death_date", people[witness])
        self.assertNotIn("death_place", people[witness])
        for index in ("people-index", "catalogue-search-index", "catalogue-map-people"):
            entries = {row["id"]: row for row in json.loads((out / "data" / f"{index}.json").read_text())}
            self.assertEqual(1867, entries[subject]["death_year"])
            self.assertIsNone(entries[witness]["death_year"])
            if index == "people-index":
                profile = json.loads((out / entries[witness]["json_url"]).read_text())
                self.assertNotIn("death", profile["vitals"])
                self.assertIn("mention in death record", [e["kind"] for e in profile["events"]])
            else:
                self.assertIsNone(entries[witness]["death"])
        self.assertIn("mention in death record", [e["kind"] for e in people[witness]["events"]])
        html = next(h for path in (out / "people").glob("p-*.html")
                    if f'data-person-id="{witness}"' in (h := path.read_text()))
        self.assertIn("mention in death record", html)
        self.assertNotIn("d. 1867", html.split('id="family-heading"')[0])
        # Both the candidate anchors and record IDs can contain 1899 by chance.
        # Still check the whole document, including dates in data attributes.
        self.assertNotRegex(html, r"\b1899\b")
        ged = (out / "data/public-tree.ged").read_text()
        self.assertEqual(1, ged.count("1 DEAT"))
        self.assertNotRegex(ged, r"\b1899\b")

    def test_a_last_sighting_is_displayed_as_a_limit_not_a_known_death_year(self):
        fx, out = self.fx, self.fx.root / "sightings"
        subject = fx.person("Quentin Faraway", living="deceased")
        with fx.write() as tx:
            fx.research.add_event(tx, kind="death", date_start="1890", date_kind="after",
                                  participants=[(subject, "principal")], access="public")
            fx.research.add_event(tx, kind="occupation", date_start="1841", date_end="1849", date_kind="between",
                                  participants=[(subject, "principal")], access="public")
            source = fx.research.register_source(tx, title="Harbour book", access="public")
            record = fx.research.add_record(tx, source_id=source, title="Harbour notice", date_start="1870",
                                            date_kind="before", access="public")
            citation = fx.research.add_citation(tx, source_id=source, record_id=record, locator="Page 5", access="public")
        build_from_database(fx.project, out)
        citations = json.loads((out / "data/site.json").read_text())["citations"]
        self.assertEqual("BEF 1870", next(c for c in citations if c["id"] == citation)["record_date"])
        for index in ("people-index", "catalogue-search-index", "catalogue-map-people"):
            rows = json.loads((out / "data" / f"{index}.json").read_text())
            entry = next(row for row in rows if row["id"] == subject)
            self.assertIsNone(entry["death_year"])
            if index == "people-index":
                dossier = json.loads((out / entry["json_url"]).read_text())
                self.assertEqual("AFT 1890", dossier["vitals"]["death"]["date"])
                html = (out / entry["url"]).read_text()
                self.assertIn("after 1890", html)
                self.assertIn("between 1841 and 1849", html)
                self.assertNotIn('datetime="1890"', html)
            else:
                self.assertEqual("AFT 1890", entry["death"])
        self.assertIn("2 DATE AFT 1890", (out / "data/public-tree.ged").read_text())

    def test_a_lower_date_bound_cannot_establish_historical_status(self):
        fx = self.fx
        fx.project.config.privacy["living_birth_years"] = 120
        records = [
            ("birth", "after", "1780", None, False),
            ("census", "between", "1780", "1980", False),
            ("birth", "about", "1903", None, False),
            ("record", "after", "1780", None, False),
            ("record", "range", "1780", "1970", False),
            ("occupation", "range", "1780", "1793", True),
            ("birth", "before", "1890", None, True),
        ]
        subjects = [fx.person(f"Robin Specimen {i}", living="unknown") for i in range(len(records))]
        with fx.write() as tx:
            for pid, (kind, precision, start, end, _) in zip(subjects, records):
                dates = dict(date_kind=precision, date_start=start, date_end=end)
                if kind == "record":
                    record = fx.research.add_record(tx, title="Undated notice", **dates, access="public")
                    mention = fx.research.add_mention(tx, record_id=record)
                    fx.research.identity_claim(tx, mention_id=mention, person_id=pid)
                else:
                    fx.research.add_event(tx, kind=kind, participants=[(pid, "principal")], **dates, access="public")
        public = {p.id for p in public_case(fx.project, build_year=2026)[0].records("Person")}
        self.assertEqual([row[-1] for row in records], [pid in public for pid in subjects])

    def test_rejected_evidence_cannot_place_an_unknown_person_before_the_privacy_cutoff(self):
        fx = self.fx
        fx.project.config.grades["ruled_out"] = {"label": "Ruled out", "meaning": "Wrong person", "confidence": "disproved"}
        people = [fx.person("Example " + surname, living="unknown") for surname in ("Birch", "Rowan", "Ash", "Alder")]
        with fx.write() as tx:
            for kind, pid in zip(("birth", "death", "census"), people):
                event = fx.research.add_event(tx, kind=kind, date_start="1793", participants=[(pid, "principal")], access="public")
                claim = fx.research.create_claim(tx, kind="vital", predicate=kind, proposition="Proposed date",
                                                 subject_person_id=pid, event_id=event,
                                                 publication_status="withheld" if kind == "census" else "unreviewed")
                if kind == "birth":
                    fx.research.assess(tx, claim, new=True, confidence="disproved")
                elif kind == "death":
                    fx.research.assess(tx, claim, new=True, grade="ruled_out")
            record = fx.research.add_record(tx, title="Old register", date_start="1793", access="public")
            mention = fx.research.add_mention(tx, record_id=record)
            identity = fx.research.identity_claim(tx, mention_id=mention, person_id=people[-1])
            fx.research.assess(tx, identity, new=True, confidence="disproved")
        projected, _ = public_case(fx.project, build_year=2026)
        self.assertFalse(set(people) & {row.id for row in projected.record_sets["Person"]})

    def test_published_vital_assessment_selects_its_event_without_losing_the_other_date(self):
        from genealogy.exports import render
        fx = self.fx
        pid = fx.person("Nell Fen", birth="1824")
        with fx.write() as tx:
            for access, date in (("private", "1825"), ("public", "1826")):
                event = fx.research.add_event(tx, kind="birth", participants=[(pid, "principal")],
                                              date_start=date, date_original=date, place_wording="North <Quay>",
                                              description="From the ferry register", access=access)
                claim = fx.research.create_claim(tx, kind="vital", predicate="birth", proposition=f"Born in {date}",
                                                 subject_person_id=pid, event_id=event, value_text=date, access="public",
                                                 publication_status="approved")
                fx.research.assess(tx, claim, new=True, status="estimated", confidence="possible")
                if access == "private":
                    hidden = claim
        out = fx.root / "site"
        build_from_database(fx.project, out)
        public = json.loads((out / "data/site.json").read_text())
        self.assertNotIn(hidden, {c["id"] for c in public["claims"]})
        entry = next(r for r in catalogue_data(public)["people"] if r["id"] == pid)
        self.assertEqual("1826", entry["birth_date"])
        self.assertEqual("North <Quay>", entry["birth_place"])
        self.assertIn("2 PLAC North <Quay>", render(public, "gedcom"))
        self.assertEqual("From the ferry register", entry["events"][-1]["description"])
        self.assertEqual(["1824", "1826"], [e["date"] for e in entry["events"]])
        self.assertEqual({"birth": event}, next(p for p in shared_data(out)["people"] if p["id"] == pid)["vital_events"])
        people = json.loads((out / "data/people-index.json").read_text())
        index = next(p for p in people if p["id"] == pid)
        self.assertEqual((1826, "estimated", "North <Quay>", []),
                         (index["birth_year"], index["birth_status"], index["birth_place"], index["locations"]))
        mapped = json.loads((out / "data/catalogue-map-people.json").read_text())
        row = next(p for p in mapped if p["id"] == pid)
        self.assertEqual(("1826", "estimated"), (row["birth"], row["birth_status"]))
        profile = (out / next(row["html_url"] for row in people if row["id"] == pid)).with_suffix(".json")
        birth = json.loads(profile.read_text())["vitals"]["birth"]
        self.assertEqual((event, "estimated", "1826"), (birth["event_id"], birth["status"], birth["date"]))
        self.assertTrue(birth["assessment_url"])
        hero = profile.with_suffix(".html").read_text().split('class="vitals">')[1].split('</dl>')[0]
        self.assertIn("1826", hero)
        self.assertIn("estimated", hero)
        self.assertIn("North &lt;Quay&gt;", hero)
        self.assertNotIn("North <Quay>", hero)
        self.assertNotIn("1824", hero)
        with fx.write() as tx:
            fx.research.assess(tx, claim, expected_revision=1, confidence="disproved")
        build_from_database(fx.project, out)
        self.assertEqual("1824", json.loads(profile.read_text())["vitals"]["birth"]["date"])

    def test_withheld_place_cannot_return_as_event_wording(self):
        fx = self.fx
        pid = fx.person("Ada Fen")
        with fx.write() as tx:
            private = fx.research.create_place(tx, name="Secret address", access="private")
            event = fx.research.add_event(tx, kind="birth", participants=[(pid, "principal")],
                                          date_start="1800", place_id=private, place_wording="Secret address",
                                          description="From the register", access="public")
        case, _ = public_case(fx.project, build_year=2026)
        row = next(e for e in case.records("Event") if e.id == event)
        self.assertIsNone(row.place_id)
        self.assertIsNone(row.place_wording)
        self.assertEqual("From the register", row.description)
        self.assertNotIn("Secret address", json.dumps(case.to_dict()))

    def test_current_assessed_father_outside_the_project_surname_reaches_the_atlas(self):
        fx = self.fx
        fx.project.config.names["surname"] = "Harrow"
        child = fx.person("Nell Fen", birth="1824")
        father = fx.person("Bram Fen", birth="1800")
        with fx.write() as tx:
            link = fx.research.relationship_claim(tx, child_id=child, relative_id=father, role="father", access="public")
            fx.research.add_evidence(tx, claim_id=link, citation_id=self.ids["citation"], interpretation="Names the father.")
            fx.research.assess(tx, link, new=True, status="proved", confidence="documented",
                               estimate_percent=95, estimate_kind="subjective", working_selection=True)
        out = fx.root / "site"
        build_from_database(fx.project, out)
        data = shared_data(out)
        self.assertEqual([child], data["site"]["atlas"]["kids"][father])
        edge = next(r for r in data["relationships"] if r["subject_id"] == child)
        self.assertEqual((father, "documented", 95), (edge["object_id"], edge["confidence"], edge["estimate"]))
        with fx.write() as tx:
            fx.research.assess(tx, link, expected_revision=1, confidence="disproved")
        build_from_database(fx.project, out)
        self.assertNotIn(child, shared_data(out)["site"]["atlas"]["kids"].get(father, []))

    def test_private_material_is_absent_from_every_public_file(self) -> None:
        out = self.fx.root / "site"
        report = build_from_database(self.fx.project, out, build_date="2026-10-25")
        text = self._all_text(out)
        for leaked in ("Nova Harrow", "Hidden Quillfeather", self.ids["living"], self.ids["private"],
                       "witnessed the will"):
            self.assertNotIn(leaked, text)
        self.assertIn("Isaac Harrow", text)
        self.assertGreater(report["omission_count"], 0)
        self.assertFalse(list(out.rglob("*.sqlite")))

    def test_database_projection_only_maps_grades_from_the_project_vocabulary(self) -> None:
        self.fx.project.config.grades["uncertain"] = {
            "label": "Uncertain", "meaning": "Needs stronger evidence.", "confidence": "possible",
        }
        research = self.fx.research
        with self.fx.write() as tx:
            research.assess(tx, self.ids["father"], expected_revision=2, status="uncertain",
                            grade="uncertain", vocabulary="project-grades")
            research.assess(tx, self.ids["rival"], expected_revision=1, status="uncertain",
                            grade="uncertain", confidence="unknown")
            sibling = research.relationship_claim(tx, child_id=self.ids["wren"], relative_id=self.ids["caleb"],
                                                   role="sibling", access="public")
            research.assess(tx, sibling, new=True, status="uncertain", grade="uncertain",
                            vocabulary="imported-grades", confidence="probable")

        case, _ = public_case(self.fx.project, build_year=2026)
        relationships = {row.id: (row.grade, row.confidence.value) for row in case.records("Relationship")}

        self.assertEqual(("uncertain", "possible"), relationships[self.ids["father"]])
        self.assertEqual((None, "unknown"), relationships[self.ids["rival"]])
        self.assertEqual((None, "probable"), relationships[sibling])

    def test_prose_naming_a_withheld_person_is_not_published(self) -> None:
        with self.fx.write() as tx:
            finding = self.fx.research.add_finding(tx, statement="Isaac lodged with Hidden Quillfeather in 1851.",
                                                   access="public", links=[self.ids["isaac"]])
        out = self.fx.root / "site"
        report = build_from_database(self.fx.project, out, build_date="2026-10-25")
        self.assertNotIn("Quillfeather", self._all_text(out))
        self.assertIn("finding: its text names a withheld person or record", report["omitted"])
        case, _ = public_case(self.fx.project, build_year=2026)
        self.assertNotIn(finding, {f.id for f in case.records("Finding")})

    def test_staging_scan_checks_filenames_text_databases_and_exact_bytes_together(self):
        from hashlib import sha256
        from genealogy.store.projection import withheld_matcher

        root = self.fx.root / "staging"
        root.mkdir()
        raw = b"\xffPrivate entry\r\nHidden Quillfeather"
        (root / "copy.html").write_bytes(raw)
        (root / "second.bin").write_bytes(raw)
        (root / "records.sqlite").touch()
        (root / "Private-901").mkdir()
        (root / "Private-901" / "image.png").touch()
        (root / "unrelated.txt").write_text("Hidden Quillfeathery, Hidden Quill and Not-Private-901")
        terms = {"Hidden Quillfeather", "Hidden Quill", "Private-901", "901", "44", "345678"}
        # A shorter record is also a complete match in the unrelated file.
        hits = leak_scan(root, terms, {sha256(raw).hexdigest()})
        self.assertCountEqual([
            ("copy.html", "the bytes of a withheld file"), ("copy.html", "Hidden Quillfeather"),
            ("second.bin", "the bytes of a withheld file"), ("records.sqlite", "database file"),
            ("Private-901/image.png", "Private-901"), ("unrelated.txt", "Hidden Quill"),
        ], [(hit["file"], hit["term"]) for hit in hits])
        find = withheld_matcher(terms)
        self.assertIsNone(find("Hidden Quillfeathery · Not-Private-901 .Private-901 345678"))
        self.assertEqual("Private-901", find("(Private-901)."))
        self.assertEqual("Hidden Quillfeather", find("Hidden Quillfeather, 1804"))
        self.assertTrue(leak_scan(root, {"entry\nHidden"}))

    def test_leak_guard_reads_the_download_and_rejects_damaged_wrappers(self):
        from base64 import b64encode
        import gzip

        root = self.fx.root / "staging"
        script = root / "data/portable-atlas.js"
        script.parent.mkdir(parents=True)
        encoded = b64encode(gzip.compress(b"<p>Hidden Quillfeather</p>")).decode("ascii")
        wrapper = f'window.GENEALOGY_PORTABLE_ATLAS="{encoded}";\n'
        script.write_text(wrapper)
        self.assertEqual([{"file": "data/portable-atlas.js", "term": "Hidden Quillfeather"}],
                         leak_scan(root, {"Hidden Quillfeather"}))
        self.assertEqual([], leak_scan(root, {"Unrelated Name"}))
        for invalid in (wrapper + "extra()", wrapper.replace(encoded, "YWJj"), wrapper.replace(encoded, "??")):
            script.write_text(invalid)
            self.assertEqual("unreadable portable atlas", leak_scan(root, set())[0]["term"])

    def test_leak_guard_refuses_and_keeps_the_previous_site(self) -> None:
        from genealogy.store import build as build_module
        out = self.fx.root / "site"
        build_from_database(self.fx.project, out, build_date="2026-10-25")
        before = tree_digest(out)
        original = build_module.public_case

        def leaky(project, **kwargs):
            case, omissions = original(project, **kwargs)
            case.records("Person")[0].notes = "Mentions Hidden Quillfeather"
            return case, omissions
        build_module.public_case = leaky
        try:
            with self.assertRaises(LeakError):
                build_from_database(self.fx.project, out, build_date="2026-10-25")
        finally:
            build_module.public_case = original
        self.assertEqual(tree_digest(out), before)

    def test_staged_rebuild_preserves_only_public_progress_counts(self) -> None:
        out = self.fx.root / "published"
        build_from_database(self.fx.project, out, build_date="2026-10-25")
        path = out / "data/progress-history.json"
        old = json.loads(path.read_text())
        old["snapshots"][0].update(note="Hidden Quillfeather", connected_groups="Private text")
        old["unexpected"] = "Hidden Quillfeather"
        path.write_text(json.dumps(old))
        with self.fx.write() as tx:
            self.fx.research.add_finding(tx, statement="A second reading confirms the locality.",
                                         recorded_on="2026-10-26", status="current", access="public",
                                         links=[self.ids["isaac"]])
        build_from_database(self.fx.project, out, build_date="2026-10-26")
        rows = json.loads(path.read_text())["snapshots"]
        self.assertEqual(["2026-10-23", "2026-10-26"], [row["date"] for row in rows])
        self.assertNotIn("connected_groups", rows[0])
        self.assertNotIn("Hidden Quillfeather", self._all_text(out))
        self.assertIn("over 2 snapshots", (out / "progress.html").read_text())

    def test_builds_are_reproducible_and_need_no_previous_output(self) -> None:
        one, two = self.fx.root / "one", self.fx.root / "two"
        build_from_database(self.fx.project, two, build_date="2026-10-25")
        (two / "stale.html").write_text("left over from an old build", encoding="utf-8")
        build_from_database(self.fx.project, one, build_date="2026-10-25")
        build_from_database(self.fx.project, two, build_date="2026-10-25")
        self.assertFalse((two / "stale.html").exists())
        self.assertEqual(tree_digest(one), tree_digest(two))

    def test_builds_match_across_hash_seeds(self) -> None:
        import os
        import subprocess
        import sys
        digests = []
        for seed in ("1", "2"):
            out = self.fx.root / f"seed-{seed}"
            code = ("import sys; from pathlib import Path; from genealogy.store import open_project; "
                    "from genealogy.store.build import build_from_database; "
                    "p = open_project(Path(sys.argv[1])); build_from_database(p, Path(sys.argv[2]), build_date='2026-10-25')")
            subprocess.run([sys.executable, "-c", code, str(self.fx.directory), str(out)], check=True,
                           env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True)
            digests.append(tree_digest(out))
        self.assertEqual(digests[0], digests[1])

    def test_build_never_replaces_a_directory_it_did_not_make(self) -> None:
        other = self.fx.root / "releases"
        other.mkdir()
        (other / "site-2026.tar.gz").write_bytes(b"not a site")
        with self.assertRaisesRegex(ValueError, "not made by a workbench build"):
            build_from_database(self.fx.project, other, build_date="2026-10-25")
        self.assertTrue((other / "site-2026.tar.gz").is_file())

    def test_combined_name_that_would_reproduce_withheld_text_uses_the_recorded_name(self):
        from genealogy.store import NameInput

        self.fx.person("Ada (Vale) Fable", access="private")
        with self.fx.write() as tx:
            for given in ("Ada", "Bea"):
                names = [NameInput(f"{given} Vale", given, "Vale", kind="birth", preferred=True),
                         NameInput(f"{given} Fable", given, "Fable", kind="married")]
                self.fx.research.create_person(tx, id=given.lower(), names=names, living="deceased", access="public")
        self.fx.project.config.raw.setdefault("site", {})["name_style"] = "birth-and-married"
        case, _ = public_case(self.fx.project)
        self.assertEqual({"ada"}, case.recorded_name_ids)
        self.assertNotIn("recorded_name_ids", case.to_dict())
        out = self.fx.root / "site"
        report = build_from_database(self.fx.project, out, build_date="2026-10-25")
        self.assertFalse(report["leaks"])
        data = {row["id"]: row for row in json.loads((out / "data/site.json").read_text())["people"]}
        self.assertNotIn("display_name", data["ada"])
        self.assertEqual(["Ada Vale", "Ada Fable"], [n["value"] for n in data["ada"]["names"]])
        self.assertEqual("Bea (Vale) Fable", data["bea"]["display_name"])
        self.assertNotIn("Ada (Vale) Fable", self._all_text(out))

    def test_tree_bookmarks_respect_the_configured_service_and_existing_addresses(self):
        project, research = self.fx.project, self.fx.research
        wren, isaac = self.ids["wren"], self.ids["isaac"]
        with self.fx.write() as tx:
            research.map_external(tx, wren, "wikitree", "Harrow-14")
            research.map_external(tx, isaac, "familysearch", "Fable-18")
            research.map_external(tx, isaac, "wikitree", "Fable-19", status="former")
            research.map_external(tx, isaac, "wikitree", "Fable-20", status="candidate")
            research.map_external(tx, self.ids["living"], "wikitree", "Fable-21")
            research.map_external(tx, self.ids["private"], "wikitree", "Fable-22")
            research.add_route(tx, "people/earlier.html", wren, kind="former")
        site = project.config.raw.setdefault("site", {})
        site["tree_bookmarks"] = "yes"
        with self.assertRaisesRegex(ValueError, "tree_bookmarks"):
            project.config.validate()
        site.update(tree_bookmarks=True, tree_name=None, tree_system=None)
        with self.assertRaisesRegex(ValueError, "tree_system"):
            project.config.validate()
        site.update(tree_name="Example tree", tree_system="WikiTree")
        project.config.validate()
        current = {"people/harrow-14.html": wren}
        self.assertEqual(current, public_case(project)[1].profile_bookmarks)
        out = self.fx.root / "site"
        build_from_database(project, out, build_date="2026-12-28")
        entries = json.loads((out / "data/entry-points.json").read_text())
        self.assertIn("Wren Harrow", (out / entries["people/harrow-14.html"]).read_text())
        self.assertTrue((out / "people/harrow-14.html").is_file())
        site["profile_bookmarks"] = True
        self.assertEqual({**current, "people/earlier.html": wren}, public_case(project)[1].profile_bookmarks)
        site["tree_bookmarks"] = False
        build_from_database(project, out, build_date="2026-12-28")
        self.assertFalse((out / "people/harrow-14.html").exists())
        self.assertTrue((out / "people/earlier.html").is_file())

    def test_tree_bookmarks_do_not_guess_or_reuse_a_protected_path(self):
        project, research = self.fx.project, self.fx.research
        site = project.config.raw.setdefault("site", {})
        site.update(tree_bookmarks=True, tree_name="WikiTree")
        with self.fx.write() as tx:
            for key, value in [
                ("wren", "Harrow-1"), ("isaac", "harrow-1"),
                ("wren", "Harrow-2"), ("private", "harrow-2"),
                ("wren", "Harrow-3"), ("isaac", "Harrow-4"),
                ("isaac", "../outside"), ("isaac", "COM4"), ("wren", "hidden_quillfeather"),
            ]:
                research.map_external(tx, self.ids[key], "wikitree", value)
            research.add_route(tx, "people/harrow-3.html", self.ids["living"])
            research.add_route(tx, "people/harrow-4.html", self.ids["caleb"])
            research.add_route(tx, "people/earlier.html", self.ids["wren"])
            research.add_route(tx, "people/Earlier.html", self.ids["caleb"])
        self.assertFalse(public_case(project)[1].profile_bookmarks)
        site["profile_bookmarks"] = True
        self.assertFalse(public_case(project)[1].profile_bookmarks)

    def test_profile_bookmarks_require_public_people_and_survive_only_while_eligible(self):
        from genealogy.sitecheck import LinkCheckOptions, check_site

        person = self.fx.person("Amabel Wren", living="unknown", birth="1860")
        unsafe = ["../outside.html", "people/../index.html", "people/old%2fpath.html",
                  "people/aux.html", "people/name.html?x", "people/p-" + "3" * 64 + ".html",
                  "people/hidden-quillfeather.html", "people/secret-42.html"]
        public = ["people/harrow-21.html", "people/former_21.html"]
        hidden = ["people/no-1.html", "people/no-2.html"]
        with self.fx.write() as tx:
            self.fx.research.map_external(tx, self.ids["private"], "wikitree", "Secret-42")
            for path in [public[0], *unsafe, "people/early-bearers.html"]:
                self.fx.research.add_route(tx, path, person)
            self.fx.research.add_route(tx, public[1], person, kind="former")
            self.fx.research.add_route(tx, hidden[0], self.ids["living"])
            self.fx.research.add_route(tx, hidden[1], self.ids["private"])
        project = self.fx.project
        self.assertFalse(public_case(project)[1].profile_bookmarks)
        site = project.config.raw.setdefault("site", {})
        site["profile_bookmarks"] = "false"
        with self.assertRaisesRegex(ValueError, "profile_bookmarks"):
            project.config.validate()
        site["profile_bookmarks"] = True
        self.assertEqual(dict.fromkeys(public, person), public_case(project, build_year=2026)[1].profile_bookmarks)
        out = self.fx.root / "site"
        build_from_database(project, out, build_date="2026-10-25")
        entries = json.loads((out / "data/entry-points.json").read_text())
        self.assertTrue(set(hidden + unsafe).isdisjoint(entries))
        for alias in public:
            target = entries[alias]
            self.assertRegex(target, r"^people/p-[0-9a-f]{64}\.html$")
            self.assertIn("Amabel Wren", (out / target).read_text())
            self.assertIn('href="' + Path(target).name + '"', (out / alias).read_text())
        self.assertNotEqual(entries.get("people/early-bearers.html"), entries[public[0]])
        checked = check_site(out, LinkCheckOptions(same_page=True))
        self.assertEqual([], checked["broken"] + checked["missing_anchors"])
        # Rebuild under a living-person policy that now withholds this person.
        project.config.privacy["living_birth_years"] = 180
        build_from_database(project, out, build_date="2026-10-25")
        for alias in [*public, *hidden]:
            self.assertFalse((out / alias).exists())
            self.assertNotIn(alias, (out / "data/entry-points.json").read_text())

    def test_approved_atlas_owns_its_bookmarks_and_generated_atlas_remains_available(self) -> None:
        from genealogy.store.assets import sha256_file
        original = self.fx.directory / "evidence" / "original.html"
        original.parent.mkdir()
        original.write_text("<p>Alderwick atlas</p>")
        self.fx.project.settings.asset_roots["evidence"] = "evidence"
        originals = ["assets/research/atlas-standalone.html", "assets/unified/atlas-standalone.html", "onetree/index.html"]
        with self.fx.write() as tx:
            register_asset(self.fx.project, tx, original, root="evidence", kind="document")
            for path in originals:
                self.fx.research.add_approval(tx, kind="exact_file", target=path,
                                              sha256=sha256_file(original), authority="Demo owner")
        out = self.fx.root / "site"
        build_from_database(self.fx.project, out, build_date="2026-10-25")
        for path in originals:
            self.assertEqual(original.read_bytes(), (out / path).read_bytes())
        entries = json.loads((out / "data/entry-points.json").read_text())
        self.assertNotIn(originals[0], entries)
        self.assertNotIn("onetree/", entries)
        atlas = entries["onetree/standalone/"]
        self.assertEqual("assets/workbench/atlas-standalone.html", atlas)
        self.assertIn("data-portable", (out / atlas).read_text())
        self.assertIn(atlas, (out / "data.html").read_text())
        self.assertIn(atlas, (out / "data/manifest.json").read_text())
        self.assertFalse((out / "documents.html").exists())
        with self.fx.write() as tx:
            self.fx.research.add_approval(tx, kind="exact_file", target="catalogue.html",
                                          sha256=sha256_file(original), authority="Demo owner")
        with self.assertRaisesRegex(StoreError, "conflicts with another public file"):
            build_from_database(self.fx.project, out, build_date="2026-10-25")
        self.assertEqual(original.read_bytes(), (out / originals[0]).read_bytes())

    def test_document_approvals_leave_the_generated_tree_and_its_shortcuts_intact(self):
        from genealogy.sitecheck import check_site
        from genealogy.store.assets import sha256_file
        fx = self.fx
        assets = fx.directory / "evidence"
        assets.mkdir()
        fx.project.settings.asset_roots["evidence"] = "evidence"
        originals = {"onetree/index.html": b'<a href="old.html">Earlier site</a>',
                     "assets/unified/atlas-standalone.html": b'<script src="old.js"></script>',
                     "assets/legacy.js": b"void 0", "data/archive.json": b"{}",
                     "copies/note.txt": b"A fictional register entry"}
        with fx.write() as tx:
            for target, raw in originals.items():
                path = assets / Path(target).name
                path.write_bytes(raw)
                register_asset(fx.project, tx, path, root="evidence", kind="document")
                fx.research.add_approval(tx, kind="exact_file", target=target,
                                         sha256=sha256_file(path), authority="Demo owner")
        site = fx.project.config.raw.setdefault("site", {})
        site["approved_files"] = "documents"
        out = fx.root / "site"
        report = build_from_database(fx.project, out)
        self.assertEqual(["copies/note.txt"], report["published_files"])
        self.assertEqual(originals["copies/note.txt"], (out / "copies/note.txt").read_bytes())
        self.assertIn("data-portable", (out / "assets/unified/atlas-standalone.html").read_text())
        self.assertIn("tree.html", (out / "onetree/index.html").read_text())
        self.assertFalse((out / "assets/legacy.js").exists())
        self.assertEqual([], check_site(out, jobs=1)["broken"])
        site["approved_files"] = "all"
        build_from_database(fx.project, out)
        for target, raw in originals.items():
            self.assertEqual(raw, (out / target).read_bytes())
        site["approved_files"] = True
        with self.assertRaisesRegex(ValueError, "approved_files"):
            fx.project.config.validate()

    def test_exact_file_approvals_follow_the_bytes(self) -> None:
        crop = self.fx.directory / "evidence" / "will-crop.jpg"
        crop.parent.mkdir()
        crop.write_bytes(b"\xff\xd8 invented crop")
        full = self.fx.directory / "evidence" / "will-full-scan.jpg"
        full.write_bytes(b"\xff\xd8 invented full scan")
        self.fx.project.settings.asset_roots["evidence"] = "evidence"
        from genealogy.store.assets import sha256_file
        with self.fx.write() as tx:
            asset = register_asset(self.fx.project, tx, crop, root="evidence", kind="image")
            source = self.ids["source"]
            for visibility in ("public", "private"):
                copy = self.fx.research.add_copy(tx, source_id=source, asset_id=asset["id"], form="image",
                                                 access=visibility)
                self.fx.research.add_citation(tx, source_id=source, copy_id=copy, locator=visibility + " link",
                                              access="public")
            register_asset(self.fx.project, tx, full, root="evidence", kind="image")
            self.fx.research.add_approval(tx, kind="exact_file", target="images/will-crop.jpg",
                                          sha256=sha256_file(crop), authority="Owner, in writing, 2026-10-25")
        out = self.fx.root / "site"
        build_from_database(self.fx.project, out, build_date="2026-10-25")
        self.assertTrue((out / "images" / "will-crop.jpg").is_file())
        self.assertFalse(any("full-scan" in p.name for p in out.rglob("*")))
        gallery = (out / "documents.html").read_text()
        self.assertIn('href="images/will-crop.jpg"', gallery)
        self.assertNotIn("will-full-scan", gallery)
        self.assertNotIn(str(crop), gallery)
        self.assertIn("public link", gallery)
        self.assertNotIn("private link", gallery)
        linked = [page.read_text() for page in (out / "references").glob("*.html")
                  if 'href="../images/will-crop.jpg"' in page.read_text()]
        self.assertEqual(1, len(linked))
        self.assertIn("public link", linked[0])
        enquiries = (out / "source-copies.html").read_text()
        self.assertIn("private link", enquiries)  # public citation, no public copy link
        self.assertNotIn("public link", enquiries)
        self.assertIn('href="documents.html"', (out / "sources.html").read_text())
        crop.write_bytes(b"\xff\xd8 re-cropped, different bytes")
        build_from_database(self.fx.project, out, build_date="2026-10-25")
        self.assertFalse((out / "images" / "will-crop.jpg").exists())
        self.assertFalse((out / "documents.html").exists())
        self.assertNotIn("will-crop", (out / "data/search-records.js").read_text())
        self.assertIn("public link", (out / "source-copies.html").read_text())
        self.assertFalse(any("will-crop.jpg" in p.read_text() for p in (out / "references").glob("*.html")))

    def test_an_old_record_shows_a_person_is_historical_but_a_recent_one_does_not(self) -> None:
        r = self.fx.research
        old = self.fx.person("Elspet Marrow", living="unknown")
        recent = self.fx.person("Corin Marrow", living="unknown")
        with self.fx.write() as tx:
            source = r.register_source(tx, title="Invented kirk session", access="public")
            for person, year in ((old, "1701"), (recent, "1990")):
                record = r.add_record(tx, title=f"Entry {year}", source_id=source, date_start=year, access="public")
                mention = r.add_mention(tx, record_id=record, name_as_written="named")
                r.identity_claim(tx, mention_id=mention, person_id=person)
        public = {p.id for p in public_case(self.fx.project, build_year=2026)[0].records("Person")}
        self.assertIn(old, public)
        self.assertNotIn(recent, public)

    def test_current_estimate_is_published_once_for_both_directions(self) -> None:
        case, _ = public_case(self.fx.project, build_year=2026)
        links = [r for r in case.records("Relationship") if r.id == self.ids["father"]]
        self.assertEqual([r.estimate for r in links], [95])
        self.assertFalse(any(r.object_id == self.ids["private"] for r in case.records("Relationship")))


class Imports(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.ged = self.fx.root / "harrow.ged"
        self.ged.write_text(GEDCOM_7, encoding="utf-8")

    def tearDown(self) -> None:
        self.fx.close()

    def test_import_is_idempotent_and_refresh_matches_by_uid(self) -> None:
        first = import_genealogy_file(self.fx.project, self.ged, publish_deceased=True)
        self.assertEqual(first["status"], "imported")
        people = self.fx.project.store.one("SELECT count(*) n FROM person")["n"]
        self.assertEqual(import_genealogy_file(self.fx.project, self.ged, publish_deceased=True)["status"], "unchanged")
        renamed = self.fx.root / "harrow-2027.ged"
        renamed.write_text(GEDCOM_7.replace("@I3@", "@I30@").replace("2 DATE 1830", "2 DATE 1831"), encoding="utf-8")
        second = import_genealogy_file(self.fx.project, renamed, publish_deceased=True, lineage=first["lineage"])
        self.assertEqual(self.fx.project.store.one("SELECT count(*) n FROM person")["n"], people)
        self.assertEqual(self.fx.project.store.one("SELECT count(*) n FROM import_batch")["n"], 2)
        self.assertEqual(self.fx.project.store.one("SELECT count(*) n FROM asset WHERE kind='original_import'")["n"], 2)
        self.assertEqual(second["status"], "imported")

    def test_onetree_profiles_are_mapped_as_wikitree_ids(self) -> None:
        tree = self.fx.root / "tree.json"
        tree.write_text(json.dumps({"data": {"Fable-1": {"Name": "Fable-1", "FirstName": "Ada", "LastNameAtBirth": "Fable",
                                                          "BirthDate": "1800-01-01", "DeathDate": "1870-01-01",
                                                          "Privacy": 60}}}), encoding="utf-8")
        import_genealogy_file(self.fx.project, tree, format="one-tree")
        found = self.fx.research.find_external("wikitree", "Fable-1", statuses=("current",))
        self.assertEqual(len(found), 1)
        with self.fx.write() as tx:  # research naming the same profile reuses the person
            self.assertEqual(self.fx.research.find_external("wikitree", "Fable-1"), found)
            del tx

    def test_unknown_gedcom_structures_are_kept_verbatim(self) -> None:
        import_genealogy_file(self.fx.project, self.ged)
        rows = self.fx.project.store.all("SELECT fields_json FROM external_observation")
        self.assertTrue(any("_UNKNOWNTAG kept verbatim" in row["fields_json"] for row in rows))

    def test_legacy_cases_upgrade_into_shared_entities(self) -> None:
        cases = self.fx.directory / "cases"
        cases.mkdir()
        person = {"id": "person:ada", "names": [{"value": "Ada Harrow"}], "living": "deceased", "sensitivity": "public"}
        for name, extra in (("one", []), ("two", [{"id": "q:1", "question": "Who was Ada's father?",
                                                    "related_ids": ["person:ada"]}])):
            (cases / f"{name}.json").write_text(json.dumps({
                "schema_version": 1, "id": name, "title": name, "question_ids": [q["id"] for q in extra],
                "record_sets": {"Person": [person], "ResearchQuestion": extra}}), encoding="utf-8")
        (cases / "three.json").write_text(json.dumps({
            "schema_version": 1, "id": "three", "title": "three",
            "record_sets": {"Person": [{**person, "notes": "a different copy"}]}}), encoding="utf-8")
        report = upgrade_cases(self.fx.project)
        store = self.fx.project.store
        self.assertEqual(store.one("SELECT count(*) n FROM person")["n"], 1)
        self.assertEqual(len(report["conflicts"]), 1)
        self.assertEqual(store.one("SELECT count(*) n FROM legacy_item WHERE disposition='conflict'")["n"], 1)
        self.assertEqual(upgrade_cases(self.fx.project)["unchanged"], ["cases/one.json", "cases/three.json", "cases/two.json"])
        self.assertTrue((cases / "one.json").is_file())


class Gedcom(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.ids = research_project(self.fx)

    def tearDown(self) -> None:
        self.fx.close()

    def test_gedcom_7_exports_competing_fathers_without_an_invented_couple(self) -> None:
        text, report = export_gedcom(self.fx.project.store, version="7.0", export_date="2026-10-25")
        self.assertIn("2 VERS 7.0", text)
        self.assertIn("2 TAG _GRWB_ASSESS", text)
        isaac = text.split(" INDI\n")
        record = next(chunk for chunk in isaac if "NAME Isaac /Harrow/" in chunk)
        self.assertEqual(record.count("1 FAMC"), 3)  # two candidate fathers and the separately assessed mother
        self.assertIn("proved; subjective estimate 95%", record)
        self.assertNotIn("QUAY", text)
        self.assertIn("1 UID ", text)
        self.assertGreater(report["omitted_or_simplified"]["findings (not in GEDCOM)"], 0)
        batch = resolve_adapter("gedcom").ingest(text)
        self.assertEqual(sum(type(e).__name__ == "Person" for e in batch.entities), 6)

    def test_gedcom_551_compatibility_and_public_filtering(self) -> None:
        case, _ = public_case(self.fx.project, build_year=2026)
        allowed = {r.id for records in case.record_sets.values() for r in records}
        text, _ = export_gedcom(self.fx.project.store, version="5.5.1", allowed=allowed)
        self.assertIn("2 VERS 5.5.1", text)
        self.assertIn("1 CHAR UTF-8", text)
        self.assertIn("0 @U1@ SUBM", text)
        self.assertNotIn("Quillfeather", text)
        self.assertNotIn("Nova", text)
        batch = resolve_adapter("gedcom").ingest(text)
        self.assertEqual(sum(type(e).__name__ == "Person" for e in batch.entities), 4)


class WikiTreeThreeWay(unittest.TestCase):
    base = {"FirstName": "Isaac", "BirthDate": "1786-00-00", "Father": "Harrow-7", "Bio": "Old bio"}

    def test_remote_local_conflict_and_redirect(self) -> None:
        local = {**self.base, "BirthDate": "1786-03-02", "Bio": "New sourced bio"}
        remote = {**self.base, "FirstName": "Isaac J.", "Bio": "Someone else's edit", "Name": "Harrow-12"}
        result = compare("Harrow-12", self.base, local, remote)
        states = {item.field: item.state for item in result.fields}
        self.assertEqual(states["BirthDate"], "local")
        self.assertEqual(states["FirstName"], "remote")
        self.assertEqual(states["Bio"], "conflict")
        self.assertEqual(result.proposal(), {"BirthDate": "1786-03-02"})
        self.assertEqual(result.merged()["FirstName"], "Isaac J.")
        moved = compare("Harrow-12", self.base, local, {**remote, "Name": "Harrow-99"})
        self.assertEqual(moved.redirect_to, "Harrow-99")
        self.assertTrue(compare("Harrow-12", self.base, local, None).remote_missing)

    def test_remote_deletion_is_preserved_and_verification_is_separate(self) -> None:
        remote = {key: value for key, value in self.base.items() if key != "Father"}
        result = compare("Harrow-12", self.base, dict(self.base), remote)
        self.assertEqual({i.field: i.state for i in result.fields}["Father"], "remote")
        self.assertTrue(any("removed on WikiTree" in note for note in result.notes))
        self.assertTrue(verify_applied({"BirthDate": "1786-03-02"}, {"BirthDate": "1786-03-02"})["verified"])


class Proposals(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.ids = research_project(self.fx)

    def tearDown(self) -> None:
        self.fx.close()

    def test_stale_proposal_fails_whole_and_fresh_one_applies(self) -> None:
        document = {"format": "genealogy-change-proposal", "format_version": 1, "title": "Reassess rival",
                    "operations": [{"op": "assess", "claim": self.ids["rival"], "expected_revision": 1,
                                    "set": {"status": "unlikely", "reasoning": "dates conflict"}},
                                   {"op": "add_question", "set": {"question": "Is Caleb too old?"}}]}
        self.assertEqual(proposals.check(self.fx.project.store, document), [])
        with self.fx.write() as tx:
            self.fx.research.assess(tx, self.ids["rival"], expected_revision=1, status="possible", reasoning="other agent")
        with self.assertRaises(proposals.StaleProposalError):
            proposals.apply(self.fx.project.store, document, actor="agent")
        self.assertIsNone(self.fx.project.store.one("SELECT 1 FROM question WHERE question='Is Caleb too old?'"))
        document["operations"][0]["expected_revision"] = 2
        result = proposals.apply(self.fx.project.store, document, actor="agent", approved_by="owner")
        events = self.fx.project.store.all("SELECT to_status FROM proposal_event WHERE proposal_id=? ORDER BY seq",
                                           (result["proposal"],))
        self.assertEqual([e["to_status"] for e in events], ["proposed", "approved", "applied"])


class CommandLine(unittest.TestCase):
    def test_new_project_workflow(self) -> None:
        fx = Fixture()
        try:
            ged = fx.root / "harrow.ged"
            ged.write_text(GEDCOM_7, encoding="utf-8")
            project = str(fx.directory)
            self.assertEqual(main(["--project", project, "import", str(ged), "--publish-deceased"]), 0)
            self.assertEqual(main(["--project", project, "validate"]), 0)
            self.assertEqual(main(["--project", project, "build", "--output", str(fx.root / "site")]), 0)
            self.assertTrue((fx.root / "site" / "index.html").is_file())
            self.assertEqual(main(["--project", project, "native", "export", str(fx.root / "n.json")]), 0)
            self.assertEqual(main(["--project", project, "gedcom", "export", str(fx.root / "out.ged")]), 0)
            self.assertEqual(main(["--project", project, "backup", "create", str(fx.root / "bk")]), 0)
            self.assertEqual(main(["backup", "restore", str(fx.root / "bk"), str(fx.root / "restored")]), 0)
            shutil.rmtree(fx.root / "restored")
        finally:
            fx.close()


if __name__ == "__main__":
    unittest.main()

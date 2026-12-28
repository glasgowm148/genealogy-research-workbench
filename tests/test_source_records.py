"""Record descriptions have their own access rules and never create citations."""
import json
import unittest

from genealogy.exports import project_for_public_export, to_ndjson
from genealogy.store.build import build_from_database
from genealogy.store.projection import public_case
from store_fixtures import Fixture


class SourceRecordTests(unittest.TestCase):
    def setUp(self):
        self.fx = fx = Fixture()
        self.addCleanup(fx.close)
        self.r = fx.research
        with fx.write() as tx:
            self.source = self.r.register_source(tx, title="Alderwick parish accounts", access="public")

    def entry(self, tx, title, **values):
        return self.r.add_record(tx, title=title, **{"source_id": self.source, "access": "public", **values})

    def test_projection_requires_each_dependency_and_omits_unreviewed_text(self):
        living = self.fx.person("Nora Glasswing", living="living", birth="2001")
        with self.fx.write() as tx:
            valid = self.entry(tx, "Bell repairs", locator="p. 9", record_type="Payment",
                               date_start="1791", date_end="1794", date_kind="between",
                               summary="Unreviewed notes", url="https://example.invalid/private",
                               extra={"private": "Working notes"})
            self.r.add_transcription(tx, record_id=valid, text="Separate reading", access="public")
            self.r.add_mention(tx, record_id=valid, name_as_written="A witness", access="public")
            self.entry(tx, "Nora Glasswing subscribed")
            self.entry(tx, "Register", locator="Nora Glasswing")
            self.entry(tx, "Loose receipt", source_id=None)
            hidden = self.r.register_source(tx, title="Closed collection", access="restricted")
            self.entry(tx, "Separate source", source_id=hidden)
            named = self.r.register_source(tx, title="Papers of Nora Glasswing", access="public")
            self.entry(tx, "Withdrawn alongside source", source_id=named)
            for level in ("private", "licensed", "restricted", "raw_dna"):
                self.entry(tx, "Closed entry", access=level)
                copy = self.r.add_copy(tx, source_id=self.source, access=level)
                self.entry(tx, "Closed image", copy_id=copy)
            other = self.r.register_source(tx, title="Other account", access="public")
            self.entry(tx, "Wrong copy", copy_id=self.r.add_copy(tx, source_id=other, access="public"))
            self.r.add_mention(tx, record_id=self.entry(tx, "Private witness"), access="private")
            mention = self.r.add_mention(tx, record_id=self.entry(tx, "Proposed identity"), access="public")
            self.r.identity_claim(tx, mention_id=mention, person_id=living, access="public")
            self.r.add_event(tx, kind="birth", record_id=self.entry(tx, "Birth entry"),
                             participants=[(living, "principal")], access="public")
            self.r.add_citation(tx, source_id=self.source, record_id=self.entry(tx, "Closed citation"),
                                access="private")
        case, _ = public_case(self.fx.project, build_year=2026)
        data = project_for_public_export(case, self.fx.project.config)
        self.assertEqual([valid], [r["id"] for r in data["source_records"]])
        self.assertEqual("BET 1791 AND 1794", data["source_records"][0]["date"])
        self.assertFalse(data["citations"])
        self.assertFalse(data["evidence"])
        encoded = to_ndjson(data)
        for protected in ("Nora Glasswing", "Unreviewed notes", "example.invalid", "Working notes",
                          "A witness", "Separate reading"):
            self.assertNotIn(protected, encoded)
        self.assertIn('"record_type": "source_records"', encoded)

    def test_every_record_is_browsable_and_a_citation_replaces_its_catalogue_entry(self):
        site = self.fx.root / "out"
        with self.fx.write() as tx:
            ids = [self.entry(tx, f"Receipt {n:03}", locator=f"Book <{n}>", date_original=str(1700+n))
                   for n in range(101)]
        build_from_database(self.fx.project, site)
        data = json.loads((site / "data/source-records.json").read_text())
        self.assertCountEqual(ids, [row["id"] for row in data])
        self.assertIn("101 uncited records", (site / "records.html").read_text())
        self.assertIn("Browse all 101 entries", (site / "sources.html").read_text())
        self.assertIn("source-records.html", (site / "early-records.html").read_text())
        self.assertIn("Book &lt;100&gt;", (site / "browse/source-records-2.html").read_text())
        self.assertIn("data/source-records.json", (site / "data/manifest.json").read_text())
        self.assertNotIn("Receipt 000", (site / "data/records-index.json").read_text())
        with self.fx.write() as tx:
            for rid in ids:
                self.r.add_citation(tx, source_id=self.source, record_id=rid, locator="book", access="public")
        build_from_database(self.fx.project, site)
        self.assertNotIn("uncited records", (site / "records.html").read_text().lower())
        self.assertNotIn("source-records.html", (site / "early-records.html").read_text())
        self.assertIn("Receipt 000", (site / "data/records-index.json").read_text())
        for path in ("source-records.html", "records/uncited/index.html", "data/source-records.json",
                     "data/source-records-directory.js", "browse/source-records-2.html"):
            self.assertFalse((site / path).exists(), path)

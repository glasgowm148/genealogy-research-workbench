"""Round-trip a sourced browser edit through a disposable public project."""
import json
import unittest

from genealogy.cli import main
from genealogy.store import proposals, review
from genealogy.store.build import build_from_database
from genealogy.store.errors import ConstraintError

from store_fixtures import Fixture


class ReviewDecisionTests(unittest.TestCase):
    def setUp(self):
        fx = self.fx = Fixture()
        self.addCleanup(fx.close)
        self.child, self.parent = fx.person("Ada Harrow"), fx.person("Eve Harrow")
        with fx.write() as tx:
            self.qid = fx.research.add_question(tx, question="Where was Ada born?", links=[self.child],
                                               next_action="Check the register", access="public")
            self.hidden = fx.research.add_question(tx, question="WITHHELD", access="private")
            self.link = fx.research.relationship_claim(tx, child_id=self.child, relative_id=self.parent,
                                                       role="mother", access="public")
            fx.research.assess(tx, self.link, new=True, confidence="possible")
        self.site = fx.root / "site"
        self.rebuild()

    def rebuild(self):
        build_from_database(self.fx.project, self.site)
        raw = (self.site / "data/review-directory.js").read_text()
        self.assertNotIn("WITHHELD", raw)
        rows = json.loads(raw.split("=", 1)[1].strip().removesuffix(";"))["rows"]
        self.rows = {row["record_id"]: row["review_context"] for row in rows}
        self.assertEqual(len(rows), len(self.rows))
        return rows

    def decision(self, rid, **changes):
        return {"record_id": rid, "review_context": self.rows[rid], "summary": "Check parentage",
                "source": "Fictional book, folio 1", "rationale": "The clerk identifies her mother.",
                "confidence": "Probable", "changes": changes, "confirmed": True}

    def test_check_diff_apply_and_rebuild(self):
        decisions = [self.decision(self.link, confidence="probable"),
                     self.decision(self.qid, next_record="Check the baptism"), {"summary": "Unconfirmed note"}]
        fx = self.fx
        data, out = fx.root / "decisions.json", fx.root / "proposed.json"
        data.write_text(json.dumps(decisions))
        self.assertEqual(main(["--project", str(fx.directory), "proposal", "from-review", str(data), "--output", str(out)]), 0)
        document = json.loads(out.read_text())
        self.assertEqual(len(document["operations"]), 2)
        self.assertEqual(fx.research.current_assessment(self.link)["confidence"], "possible")
        self.assertEqual(proposals.check(fx.project.store, document), [])
        self.assertIn("Fictional book", "\n".join(proposals.diff(fx.project.store, document)))
        proposals.apply(fx.project.store, document, actor="researcher")
        self.assertEqual(fx.research.current_assessment(self.link)["confidence"], "probable")
        self.assertEqual(fx.project.store.get("question", self.qid)["next_action"], "Check the baptism")
        build_from_database(fx.project, self.site)
        self.assertIn("Check the baptism", (self.site / "data/review-directory.js").read_text())
        with self.assertRaisesRegex(ConstraintError, "stale"):
            review.prepare(fx.project, decisions)
        with self.assertRaises(proposals.StaleProposalError):
            proposals.apply(fx.project.store, document, actor="researcher")

    def test_notes_wrong_records_and_arbitrary_columns_are_not_applied(self):
        edit = self.decision(self.qid, question="Where was she baptised?")
        for bad in ([], [edit, edit], [{**edit, "record_id": self.hidden}], [{**edit, "rationale": "  "}],
                    [{**edit, "changes": {"access": "public"}}], [{**edit, "confidence": "invented"}], [{**edit, "confirmed": "true"}],
                    [self.decision(self.link, confidence="documented")],
                    [self.decision(self.qid, next_record="Check the register")]):
            with self.subTest(bad=bad), self.assertRaises(ConstraintError):
                review.prepare(self.fx.project, bad)
        self.assertEqual(self.fx.project.store.get("question", self.qid)["question"], "Where was Ada born?")

    def test_conflict_dates_preserve_the_original_and_check_both_public_records(self):
        fx = self.fx
        with fx.write() as tx:
            place = fx.research.create_place(tx, name="North Alderwick")
            withheld = fx.research.create_place(tx, name="WITHHELD", access="private")

            def event(kind, date, precision="exact", role="principal", access="public"):
                return fx.research.add_event(tx, kind=kind, date_original=date, date_start=date, date_kind=precision,
                                             participants=[(self.child, role)], access=access)

            birth = event("birth", "1812-03")
            death = event("death", "1802")
            event("birth", "1812", "about")
            event("death", "1800", role="witness")
            event("birth", "1798", access="private")
            event("baptism", "1800")
        rows = self.rebuild()
        self.assertEqual({row["record_id"] for row in rows if row["tags"]["kind"] == "Date conflict"}, {birth, death})
        also = self.decision(birth, date="1792")
        for changes in ({"date": "1890-02-30"}, {"place_id": withheld}, {"date_original": "1792"}):
            with self.subTest(changes=changes), self.assertRaises(ConstraintError):
                review.prepare(fx.project, [self.decision(death, **changes)])
        edit = self.decision(death, date="1882-04-03", place_id=place)
        document = review.prepare(fx.project, [edit])
        proposals.apply(fx.project.store, document, actor="reviewer")
        current = fx.project.store.get("event", death)
        self.assertEqual(current["date_original"], "1802")
        self.assertEqual(current["date_start"], "1882-04-03")
        self.assertEqual(current["place_id"], place)
        self.assertIn(edit["source"], current["date_basis"])
        with self.assertRaisesRegex(ConstraintError, "stale"):
            review.prepare(fx.project, [also])
        self.assertFalse(any(row["tags"]["kind"] == "Date conflict" for row in self.rebuild()))

    def test_role_conflicts_cover_both_explicit_claims_until_one_is_disproved(self):
        fx = self.fx
        with fx.write() as tx:
            other = fx.research.relationship_claim(tx, child_id=self.child, relative_id=self.parent,
                                                   role="father", access="public")
            fx.research.assess(tx, other, new=True, confidence="documented")
        rows = self.rebuild()
        self.assertEqual({row["record_id"] for row in rows if row["tags"]["kind"] == "Role conflict"}, {self.link, other})
        edit = self.decision(other, confidence="disproved")
        edit["confidence"] = "Disproved"
        document = review.prepare(fx.project, [edit])
        proposals.apply(fx.project.store, document, actor="reviewer")
        self.assertFalse(any(row["tags"]["kind"] == "Role conflict" for row in self.rebuild()))
        self.assertIn(self.link, self.rows)

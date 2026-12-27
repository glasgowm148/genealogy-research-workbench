"""Calculations rank a search. Only authored material can assert a parent link."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from genealogy.case import ResearchCase
from genealogy.config import ProjectConfig
from genealogy.models import AccessLevel as A, Claim, ClaimStatus, Confidence, Event, LivingStatus as L, Name, Person, Place, Relationship
from genealogy.site import build_site
from genealogy.sitecheck import check_site

CONFIG = ProjectConfig(name="The fictional Fenport project", names={"variants": {"Fable": ["Fabel"]}})


def candidate_case(count=1):
    case = ResearchCase("fictional-leads", "Testing an unlinked household")
    case.add_many([
        Place("port", "Fenport, Inventia", precision="settlement", region="Inventia"),
        Place("ford", "Pebbleford, Inventia", precision="settlement", region="Inventia"),
        Person("sage", names=[Name("Sage Fabel", "birth", surname="Fabel")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Claim("sex", "sage", "sex", "M", sensitivity=A.PUBLIC),
        Event("elder", "birth", date="1770", place_id="port", participant_ids=["sage"], sensitivity=A.PUBLIC),
        Event("shop", "occupation", date="1799", place_id="port", participant_ids=["sage"], sensitivity=A.PUBLIC),
    ])
    for n in range(count):
        pid = f"junior-{n}"
        case.add_many([
            Person(pid, names=[Name(f"Robin {n} Fable", "birth", surname="Fable")], living=L.DECEASED, sensitivity=A.PUBLIC),
            Event("b-" + pid, "birth", date="1801", place_id="port", participant_ids=[pid], sensitivity=A.PUBLIC),
        ])
    return case


def relative(pid, year, surname="Fable", sex="M", kind="birth", access=A.PUBLIC):
    return [
        Person(pid, names=[Name(f"Example {pid} {surname}", kind, surname=surname)],
               living=L.DECEASED, sensitivity=access),
        Claim("sex-" + pid, pid, "sex", sex, sensitivity=access),
        Event("b-" + pid, "birth", date=str(year), place_id="ford", participant_ids=[pid], sensitivity=access),
    ]


def link(pid, other, kind, grade=Confidence.DOCUMENTED):
    return Relationship(f"{pid}-{other}-{kind}", pid, other, kind, confidence=grade, sensitivity=A.PUBLIC)


class ParentageLeads(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def publish(self, case):
        build_site(case, CONFIG, self.out)
        path = self.out / "data/candidate-matches-directory.js"
        if not path.exists():
            return []
        return json.loads(path.read_text().split("=", 1)[1].strip().removesuffix(";"))["rows"]

    def test_places_dates_and_variants_produce_a_comparison_without_a_claim(self):
        case = candidate_case()
        row, = self.publish(case)
        self.assertEqual(50, row["score"])
        self.assertEqual("Fenport, Inventia", row["candidate_location"])
        page = (self.out / "candidate-matches.html").read_text()
        self.assertIn("<dd data-lead-count>1</dd>", page)
        self.assertIn("before 1800</dt><dd>0</dd>", page)
        self.assertIn("1799", row["reasons"][0])
        self.assertIn("31 years", row["reasons"][1])
        self.assertEqual("Father", row["tags"]["role"])
        self.assertNotIn("estimate", row)
        self.assertEqual([], json.loads((self.out / "data/site.json").read_text())["relationships"])
        self.assertEqual([], list(case.records("Relationship")))
        profile = (self.out / row["links"][0][0]).read_text()
        self.assertIn(f'id="candidate-{row["key"]}"', profile)
        self.assertIn("No relationship has been added", profile)
        self.assertEqual([], check_site(self.out)["broken"])

    def test_ineligible_candidates_and_private_records_never_affect_the_score(self):
        case = candidate_case()
        row, = self.publish(case)
        case.add_many([
            *relative("married", 1772, kind="married"),
            *relative("preferred", 1773, kind="preferred"),
            *relative("withheld", 1771, access=A.PRIVATE),
            *relative("young", 1792), *relative("old", 1730), *relative("bounded", "BEF 1770"),
            *relative("early", 1769), *relative("ambiguous", 1770),
            Event("early-end", "death", date="1798", participant_ids=["early"], sensitivity=A.PUBLIC),
            Claim("other-sex", "ambiguous", "sex", "F", sensitivity=A.PUBLIC),
            Claim("rejected", "sage", "sex", "F", status=ClaimStatus.REJECTED, sensitivity=A.PUBLIC),
            Event("other", "occupation", date="1801", place_id="port", participant_ids=["sage"], sensitivity=A.PRIVATE),
        ])
        leads = self.publish(case)
        self.assertEqual([row], [entry for entry in leads if entry["links"][0] == row["links"][0]])
        self.assertNotIn("withheld", json.dumps(leads))
        self.assertNotIn("withheld", (self.out / "candidate-matches.html").read_text())

    def test_settled_parentage_rejected_pairs_relatives_and_in_laws_are_out(self):
        case = candidate_case(6)
        case.add_many([
            *relative("known", 1771, surname="Mallow"),
            *relative("bridge", 1798, surname="Runnel", sex="F"),
            link("junior-0", "known", "father", Confidence.PROBABLE),
            link("junior-1", "sage", "father", Confidence.DISPROVED),
            link("junior-2", "sage", "sibling"),
            link("junior-3", "bridge", "spouse"), link("bridge", "sage", "father"),
            link("junior-4", "known", "parent"), link("known", "sage", "father"),
            link("sage", "junior-5", "parent"),
        ])
        self.assertFalse([r for r in self.publish(case) if r.get("score") is not None])

    def test_partner_birth_surname_and_a_shared_child_identify_a_maternal_lead(self):
        case = candidate_case(2)
        case.add_many([
            *relative("violet", 1775, surname="Dew", sex="F"),
            link("sage", "violet", "partner"),
            link("junior-0", "sage", "father"), link("junior-1", "sage", "father"),
            link("junior-1", "violet", "mother"),
            Event("job-violet", "occupation", date="1800", place_id="port", participant_ids=["violet"], sensitivity=A.PUBLIC),
        ])
        row, = self.publish(case)
        self.assertEqual("Mother", row["tags"]["role"])
        self.assertIn("violet", row["title"])
        self.assertIn("Partner of a recorded parent (+8)", row["reasons"])
        self.assertEqual(84, row["score"])

    def test_country_level_matches_and_missing_places_do_not_receive_locality_points(self):
        case = candidate_case()
        next(p for p in case.records("Place") if p.id == "port").precision = "country"
        row, = self.publish(case)
        self.assertEqual(19, row["score"])
        self.assertEqual("Weak lead", row["detail"])
        self.assertIn("Only a broad area", row["reasons"][1])
        for event in case.records("Event"):
            event.place_id = None
        row, = self.publish(case)
        self.assertEqual("Chronology only", row["detail"])
        self.assertEqual(18, row["score"])

    def test_ambiguity_is_explicit_and_never_assigned_a_percentage(self):
        case = candidate_case()
        case.add_many([
            *relative("other", 1772),
            Event("job-other", "occupation", date="1800", place_id="port", participant_ids=["other"], sensitivity=A.PUBLIC),
        ])
        row, = self.publish(case)
        self.assertIn("2 candidates", row["caution"][1])
        self.assertNotIn("estimate", row)

"""Recorded sibling links: the Family section, the evidence guide and the GEDCOM export."""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import unittest

from genealogy.case import ResearchCase, validate_case
from genealogy.config import ProjectConfig
from genealogy.models import (AccessLevel as A, Claim, Confidence as C, Event, LivingStatus as L, Name, Person,
                              Relationship)
from genealogy.site import build_site
from genealogy.sitecheck import check_site
from tools.check_profiles import ProfileError, check_family, check_profiles


def person(pid, name, year, sex=None):
    records = [Person(pid, names=[Name(name, surname=name.split()[-1])], living=L.DECEASED, sensitivity=A.PUBLIC, event_ids=[f"{pid}-b"]),
               Event(f"{pid}-b", "birth", date=str(year), participant_ids=[pid], sensitivity=A.PUBLIC)]
    if sex:
        records.append(Claim(f"{pid}-sex", pid, "sex", sex, sensitivity=A.PUBLIC))
    return records


def sibling_case():
    case = ResearchCase("fictional-siblings", "Fictional siblings")
    records = [
        *person("p0001", "Ada Fable", 1800, "F"), *person("p0002", "Tobin Fable", 1770, "M"), *person("p0003", "Wren Fable", 1772, "F"),
        *person("p0004", "Iris Fable", 1802, "F"), *person("p0005", "Bram Fable", 1798, "M"), *person("p0006", "Nell Fable", 1805, "F"),
        *person("p0007", "Corin Vale", 1771, "M"), *person("p0008", "Pip Vale", 1804), *person("p0009", "Lark Vale", 1810),
        Relationship("r-af", "p0001", "p0002", "parent", confidence=C.DOCUMENTED, sensitivity=A.PUBLIC),
        Relationship("r-am", "p0001", "p0003", "parent", confidence=C.DOCUMENTED, sensitivity=A.PUBLIC),
        Relationship("r-if", "p0004", "p0002", "parent", sensitivity=A.PUBLIC),
        Relationship("r-im", "p0004", "p0003", "parent", sensitivity=A.PUBLIC),
        Relationship("r-pm", "p0008", "p0003", "parent", sensitivity=A.PUBLIC),
        Relationship("r-pf", "p0008", "p0007", "parent", sensitivity=A.PUBLIC),
        Claim("c-sib", "p0001", "sibling", "Iris Fable", sensitivity=A.PUBLIC),
        # (a) recorded, no parents in common; Ada is the object, so the link is read both ways
        Relationship("r-bram", "p0005", "p0001", "sibling", confidence=C.PROBABLE, sensitivity=A.PUBLIC),
        # (b) recorded and two parents in common, graded
        Relationship("r-iris", "p0001", "p0004", "sibling", confidence=C.DOCUMENTED, estimate=80, claim_ids=["c-sib"], sensitivity=A.PUBLIC),
        # (c) disproved
        Relationship("r-nell", "p0001", "p0006", "sister", confidence=C.DISPROVED, sensitivity=A.PUBLIC),
        # (d) half-siblings: by kind with the mother in common, and by pedigree alone
        Relationship("r-pip", "p0001", "p0008", "half_sibling", confidence=C.POSSIBLE, sensitivity=A.PUBLIC),
        Relationship("r-lark", "p0009", "p0001", "sibling", pedigree="half", sensitivity=A.PUBLIC),
    ]
    for record in records:
        case.add(record)
    return case


class RecordedSiblingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.paths = build_site(sibling_case(), ProjectConfig(name="Fictional siblings"), cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def dossier(self, name):
        return next(path for key, path in self.paths.items() if key.startswith("people/") and f"<h1>{name}</h1>" in path.read_text()).read_text()

    def siblings(self, name):
        # Up to the next heading: rejected links follow the siblings in a list of their own.
        section = self.dossier(name).split("<h3>Siblings</h3>", 1)[1].split("<h3>", 1)[0].split("</section>", 1)[0]
        return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", item)).strip() for item in re.findall(r"<li>(.*?)</li>", section)]

    def test_fixture_is_valid(self):
        self.assertEqual([], validate_case(sibling_case()))

    def test_claim_shorthand_matches_only_a_single_claim_in_all_three_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = build_site(sibling_case(), ProjectConfig(), Path(directory), directory_urls=True)
            people = {r["id"]: r for r in json.loads(paths["data/people-index.json"].read_text())}
            entry = people["p0004"]
            profile = json.loads(paths[entry["json_url"]].read_text())
            network = json.loads(paths[entry["network_url"]].read_text())
            copies = [network["relationships"], profile["relationships"]["siblings"],
                      profile["presentation"]["relationships"]["siblings"]]
            links = [next(r for r in rows if r["id"] == "p0001") for rows in copies]
            for claims in (["c-sib"], [], ["c-sib", "other"]):
                with self.subTest(claims=claims):
                    for link in links:
                        link["claim_ids"] = claims
                        link["claim_id"] = "wrong"
                    with self.assertRaisesRegex(ProfileError, "claim shorthand"):
                        check_family(entry, profile, network, people)
                    for link in links:
                        if len(claims) == 1:
                            link["claim_id"] = claims[0]
                        else:
                            del link["claim_id"]
                    check_family(entry, profile, network, people)

    def test_check_every_profile_including_unmatched_and_derived_relatives(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = build_site(sibling_case(), ProjectConfig(name="Fictional siblings"), root, directory_urls=True)
            report = check_profiles(root, expected=9)
            self.assertEqual(9, report["profiles"])
            # Only Iris and Pip need a link via Wren. Ada has recorded links to both.
            self.assertEqual(2, report["shared_parent_links"])
            with self.assertRaisesRegex(ProfileError, "profile count"):
                check_profiles(root, expected=10)
            index = paths["data/people-index.json"]
            rows = json.loads(index.read_text())
            person = next(row for row in rows if row["id"] == "p0008")
            network_path = paths[person["network_url"]]
            original = network_path.read_text()
            network = json.loads(original)
            link = next(r for r in network["relationships"] if r.get("relationship_source") == "shared_parent")
            link["claim_ids"] = ["invented"]
            network_path.write_text(json.dumps(network))
            with self.assertRaisesRegex(ProfileError, "Network and dossier"):
                check_profiles(root)
            profile_path = paths[person["json_url"]]
            dossier = profile_path.read_text()
            profile = json.loads(dossier)
            for view in (profile, profile["presentation"]):
                sibling = next(r for r in view["relationships"]["siblings"] if r.get("relationship_source"))
                sibling["claim_ids"] = ["invented"]
            profile_path.write_text(json.dumps(profile))
            with self.assertRaisesRegex(ProfileError, "Derived sibling link has an assessment"):
                check_profiles(root)
            network_path.write_text(original)
            profile_path.write_text(dossier)
            # An index must never direct the checker outside the public reader.
            person["json_url"] = "../unrelated.json"
            index.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ProfileError, "download address"):
                check_profiles(root)

    def test_recorded_and_inferred_siblings_are_merged_in_birth_order(self):
        self.assertEqual([
            "Recorded sibling Bram Fable b. 1798 ~ Probable",
            "Sibling (recorded link; two recorded parents in common) Iris Fable b. 1802 ✓ Documented (80%)",
            "Half-sibling (recorded link; shares a recorded parent) Pip Vale b. 1804 ? Possible",
            "Recorded half-sibling Lark Vale b. 1810 ○ Unassessed tree link",
        ], self.siblings("Ada Fable"))

    def test_badges_link_to_the_guide_and_keep_stored_values(self):
        family = self.dossier("Ada Fable").split("<h3>Siblings</h3>", 1)[1].split("</section>", 1)[0]
        self.assertIn('href="../evidence.html#confidence-documented" data-confidence="documented"', family)
        self.assertIn('href="../evidence.html#confidence-tree-link"', family)

    def test_recorded_links_are_symmetric(self):
        self.assertEqual(["Recorded sibling Ada Fable b. 1800 ~ Probable"], self.siblings("Bram Fable"))
        self.assertEqual(["Recorded half-sibling Ada Fable b. 1800 ○ Unassessed tree link"], self.siblings("Lark Vale"))
        self.assertEqual(["Sibling (recorded link; two recorded parents in common) Ada Fable b. 1800 ✓ Documented (80%)",
                          "Shares a recorded parent Pip Vale b. 1804"], self.siblings("Iris Fable"))

    def test_disproved_link_is_not_a_sibling_but_stays_recorded(self):
        self.assertNotIn("Nell Fable", " ".join(self.siblings("Ada Fable")))
        self.assertEqual([], self.siblings("Nell Fable"))
        self.assertIn("No public siblings recorded.", self.dossier("Nell Fable"))
        # Both dossiers set the disproved link apart, with its badge, after the siblings.
        for name, other in (("Ada Fable", "Nell Fable"), ("Nell Fable", "Ada Fable")):
            rejected = self.dossier(name).split("<h3>Rejected and superseded links</h3>", 1)[1].split("</section>", 1)[0]
            self.assertRegex(re.sub(r"<[^>]+>", " ", rejected), rf"Recorded sibling\s+{other}\s+b\. \d+\s+✕\s*Disproved")
        for name in ("Ada Fable", "Nell Fable"):
            recorded = re.sub(r"<[^>]+>", " ", self.dossier(name).split('<h2 id="relationships">All recorded relationships</h2>', 1)[1])
            self.assertRegex(recorded, r"Nell Fable\s+is a sister of\s+Ada Fable\s+✕\s*Disproved")

    def test_guide_explains_recorded_siblings_once(self):
        guide = self.paths["evidence.html"].read_text()
        self.assertEqual(1, guide.count(">Recorded sibling<"))
        roles = guide.split("Relationship roles", 1)[1]
        self.assertIn('id="recorded-sibling"', roles)

    def test_downloads_include_shared_parents_without_creating_assessments(self):
        case = sibling_case()
        case.add(Relationship("r-rejected", "p0005", "p0003", "parent",
                              confidence=C.DISPROVED, sensitivity=A.PUBLIC))
        case.add(Relationship("r-secret", "p0009", "p0002", "parent", sensitivity=A.PRIVATE))
        with tempfile.TemporaryDirectory() as directory:
            paths = build_site(case, ProjectConfig(name=case.title), Path(directory), directory_urls=True)
            people = {p["id"]: p for p in json.loads(paths["data/people.json"].read_text())}

            def siblings(pid):
                profile = json.loads(paths[people[pid]["json_url"]].read_text())
                network = json.loads(paths[people[pid]["network_url"]].read_text())
                rows = profile["relationships"]["siblings"]
                self.assertEqual(rows, [r for r in network["relationships"] if r["relationship"] == "siblings"])
                self.assertEqual(rows, profile["presentation"]["relationships"]["siblings"])
                self.assertEqual(len(rows), len({r["id"] for r in rows}))
                return {r["id"]: r for r in rows}

            iris = siblings("p0004")
            self.assertEqual({"p0001", "p0008"}, set(iris))
            self.assertEqual({"p0001", "p0008"}, set(people["p0004"]["sibling_ids"]))
            self.assertEqual({"Ada Fable", "Pip Vale"}, set(people["p0004"]["sibling_names"]))
            self.assertEqual("r-iris", iris["p0001"]["relationship_id"])
            self.assertEqual("c-sib", iris["p0001"]["claim_id"])
            self.assertEqual(["c-sib"], iris["p0001"]["claim_ids"])
            self.assertEqual("documented", iris["p0001"]["status"])
            for link in (iris["p0008"], siblings("p0008")["p0004"]):
                self.assertEqual("shared_parent", link["relationship_source"])
                self.assertEqual(["p0003"], link["shared_parent_ids"])
                self.assertEqual("unknown", link["status"])
                self.assertEqual([], link["claim_ids"])
                self.assertNotIn("claim_id", link)
                self.assertNotIn("assessment_url", link)
                self.assertNotIn("relationship_id", link)
            self.assertEqual("disproved", siblings("p0001")["p0006"]["status"])
            self.assertNotIn("p0006", people["p0001"]["sibling_ids"])

    def test_gedcom_has_no_sibling_family(self):
        text = self.paths["data/public-tree.ged"].read_text()
        # People are numbered in id order: p0001 is I1.
        families = [sorted(re.findall(r"^1 (HUSB|WIFE|CHIL) @I(\d)@", block, re.M)) for block in text.split(" FAM\n")[1:]]
        self.assertEqual([[("CHIL", "1"), ("CHIL", "4"), ("HUSB", "2"), ("WIFE", "3")],
                          [("CHIL", "8"), ("HUSB", "7"), ("WIFE", "3")]], families)
        for pointer in ("I5", "I6", "I9"):  # Bram, Nell and Lark are linked only as siblings
            self.assertNotRegex(text, rf"0 @{pointer}@ INDI\n(?:[1-9] .*\n)*?1 FAM[CS] ")

    def test_no_broken_links(self):
        self.assertEqual([], check_site(self.root)["broken"])


if __name__ == "__main__":
    unittest.main()

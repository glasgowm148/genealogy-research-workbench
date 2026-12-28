#!/usr/bin/env python3
"""Build and check an entirely fictional public reader from a disposable project."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import tempfile
import zipfile

from genealogy.sitecheck import LinkCheckOptions, check_site
from genealogy.store import NameInput, Research, open_project
from genealogy.store.assets import prepare_managed, register_asset
from genealogy.store.build import SITE_MANIFEST, build_from_database
from genealogy.store.operations import upgrade_cases

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/demo"
READING = """The Harbour Book of Fennwick · entry 16
A fictional record created for the Alderwick teaching example.

12 May 1822
Paid to Iona Harrow for the engraving of two plates of the East Quay.
The sum collected by her father, Otis Harrow, of Thimble Cross.
"""


HOSTED_URL = "https://glasgowm148.github.io/genealogy-research-workbench/"
NOTICE_IMAGE = DEMO / "input/fennwick-gazette.png"
NOTICE_SHA256 = "df06c9d31d576a358c4aa1fa27b5427333f75a05a230489ded020e7fd63503e5"
NOTICE = """THE FENNWICK GAZETTE.
No. 18. SATURDAY, 18 MAY 1822. Page 2.

New Views of the East Quay.
JUST PUBLISHED.
Two plates of the harbour, engraved by
Iona Harrow, may be seen at the bookseller’s
opposite the steps of the East Quay.

FICTIONAL TEACHING EXAMPLE · ALDERWICK FAMILY STUDY"""


def add_notice(project, research, tx, path, prepared):
    """Attach an original illustration through the same file approvals used by a project."""
    if prepared[1] != NOTICE_SHA256:
        raise ValueError("The newspaper image has changed. Review it before approving a new digest.")
    image = register_asset(project, tx, path, kind="image", prepared=prepared, asset_id="asset:gazette")
    research.add_approval(
        tx, id="approval:gazette", target="images/Fennwick-Gazette-1822-05-18.png", kind="exact_file",
        sha256=NOTICE_SHA256, authority="Author of this fictional example",
    )
    source = research.register_source(
        tx, id="src:gazette", title="The Fennwick Gazette (fictional)", kind="newspaper", access="public",
    )
    # A catalogue entry need not be evidence for anyone in the family.
    for key, title, kind, when, locator in (
        ("ferry", "New ferry timetable for the East Quay", "Notice", "1821", "No. 6, p. 3"),
        ("repairs", "Repairs to the harbour steps", "Report", "1823", "No. 29, p. 1"),
        ("sale", "Sale of a warehouse by the quay", "Notice", None, "Loose insert"),
    ):
        research.add_record(tx, id=f"record:{key}", source_id=source, record_type=kind, title=title,
                            date_original=when, locator=locator, place_id="place:quay", access="public")
    record = research.add_record(
        tx, id="record:notice", title="New Views of the East Quay", source_id=source,
        summary="A fictional advertisement names the engraver. It gives no information about her family.",
        date_original="18 May 1822", date_start="1822-05-18", date_kind="exact", place_id="place:quay", access="public",
    )
    copy = research.add_copy(
        tx, id="copy:notice", source_id=source, form="image", inspected=True, asset_id=image["id"], access="public",
    )
    research.add_transcription(tx, id="reading:notice", record_id=record, text=NOTICE, access="public")
    return research.add_citation(
        tx, id="cite:notice", source_id=source, record_id=record, copy_id=copy, locator="No. 18, p. 2", access="public",
    )


def add_example(project):
    """A short example of a record, a reading, and two different uses of it."""
    research = Research(project.store)
    path = project.directory / "invented-harbour-book.txt"
    path.write_text(READING, encoding="utf-8")
    prepared = prepare_managed(project, path)
    image = project.directory / NOTICE_IMAGE.name
    shutil.copyfile(NOTICE_IMAGE, image)
    illustrated = prepare_managed(project, image)
    with project.store.write(actor="Alderwick demo", tool="build_demo") as tx:
        asset = register_asset(project, tx, path, kind="prose", prepared=prepared, asset_id="asset:book")
        research.add_approval(
            tx,
            id="approval:book",
            target="documents/Harbour-book-entry-16.txt",
            kind="exact_file",
            sha256=asset["sha256"],
            authority="Author of this fictional example",
        )
        # The two Ren entries are deliberately unresolved. No relationship
        # or identity assertion connects either entry to the other Harrows.
        for uid, given, sex, born in (
            ("iona", "Iona", "female", "1798"), ("otis", "Otis", "male", "1767"),
            ("ren", "Ren", "female", "1799"), ("ren2", "Ren A.", "female", "1800"),
        ):
            person = research.create_person(
                tx,
                id="person:" + uid,
                living="deceased",
                access="public",
                sex=sex,
                names=[NameInput(given + " Harrow", given=given, surname="Harrow", kind="birth", preferred=True)],
            )
            if uid == "otis":
                research.map_external(tx, person, "example", "Harrow-" + born)
        research.add_route(tx, "people/iona-harrow.html", "person:iona", kind="former")
        research.create_place(
            tx,
            id="place:cross",
            name="Thimble Cross, Fableland",
            latitude=55.1,
            longitude=-5.6,
            region="Fableland",
            precision="district",
            public_boundary={
                "type": "Polygon",
                "coordinates": [[[-6.07, 55.13], [-5.87, 54.87], [-5.42, 54.82], [-5.18, 54.99],
                                 [-5.29, 55.17], [-5.13, 55.38], [-5.55, 55.56], [-5.67, 55.35],
                                 [-5.94, 55.39], [-6.07, 55.13]]],
                "credit": "Fictional district drawn for the Alderwick example.",
            },
        )
        research.create_place(
            tx,
            id="place:quay",
            name="East Quay, Fennwick, Inventia",
            latitude=53.4,
            longitude=-3.3,
            region="Inventia",
            precision="settlement",
        )
        for uid, kind, year, place in (
            ("otis", "birth", "1767", "cross"),
            ("iona", "birth", "1798", "cross"),
            ("ren", "birth", "1799", "cross"),
            ("ren2", "birth", "1800", "cross"),
            ("iona", "occupation", "1822", "quay"),
            ("iona", "death", "1863", "quay"),
        ):
            research.add_event(
                tx,
                id=f"event:{uid}:{kind}",
                kind=kind,
                date_kind="exact",
                date_original=year,
                date_start=year,
                place_id="place:" + place,
                participants=[("person:" + uid, "principal")],
                access="public",
            )
        # One unattached record and one bibliography entry exercise the
        # reference library without suggesting a connection to a person.
        research.register_source(
            tx, id="src:handbook", title="Fennwick pilot's handbook (invented)", kind="handbook", access="public"
        )
        source = research.register_source(
            tx,
            id="src:book",
            title="The Harbour Book of Fennwick (invented)",
            originality="original",
            kind="accounts",
            access="public",
        )
        notice = add_notice(project, research, tx, image, illustrated)
        unassigned = research.add_record(
            tx, id="record:quay-repairs", title="Repairs to the East Quay",
            source_id=source, summary="The account gives the cost of lime for the quay wall. It names no worker.",
            date_original="1821", date_start="1821", date_kind="exact", place_id="place:quay", access="public",
        )
        repairs = research.add_citation(
            tx, id="cite:quay-repairs", source_id=source, record_id=unassigned, locator="entry 9", access="public"
        )
        record = research.add_record(
            tx,
            id="record:plates",
            title="Payment for two engraved plates",
            source_id=source,
            summary="The book names Iona and records Otis collecting payment on her behalf.",
            date_original="1822-05-12",
            date_start="1822-05-12",
            date_kind="exact",
            place_id="place:quay",
            information="primary",
            access="public",
        )
        copy = research.add_copy(
            tx,
            id="copy:plates",
            source_id=source,
            form="transcript_site",
            inspected=True,
            asset_id=asset["id"],
            access="public",
        )
        citation = research.add_citation(
            tx, id="cite:plates", source_id=source, record_id=record, copy_id=copy, locator="entry 16", access="public"
        )
        research.add_transcription(tx, id="reading:plates", record_id=record, text=READING, access="public")
        work = research.create_claim(
            tx, id="claim:engraving", kind="other", event_id="event:iona:occupation",
            extra={"subject_id": "event:iona:occupation"}, predicate="occupation",
            proposition="Iona worked as an engraver in 1822.", value_text="Engraver", access="public",
        )
        research.add_evidence(
            tx, id="evidence:engraving", claim_id=work, citation_id=citation,
            interpretation="The entry names Iona as the engraver of both plates.",
            limitation="The account records one commission and gives no dates for her apprenticeship.",
        )
        research.assess(tx, work, new=True, status="documented", confidence="documented",
                        assessed_on="2026-10-30", reasoning="The account names the worker and the work.")
        earlier = research.register_source(
            tx, id="src:earlier-profile", title="Fennwick family notes (invented)", kind="publication-snapshot",
            access="public",
        )
        biography = research.add_record(
            tx, id="record:earlier-profile", title="A profile of Otis Harrow", source_id=earlier, access="public",
        )
        captured = research.add_citation(
            tx, id="cite:earlier-profile", source_id=earlier, record_id=biography, locator="Otis Harrow",
            accessed_on="2026-10-28", access="public",
        )
        research.add_transcription(
            tx, id="reading:earlier-profile", record_id=biography, access="public",
            text="Otis Harrow lived at Thimble Cross.\nHe received payment for two plates in 1822.",
        )
        check = research.log_search(
            tx, id="search:engraver", scope="Alderwick demonstration tree, Harrow and Harro, born 1793–1803",
            result="No matching engraver was listed.", outcome="negative", searched_on="2026-10-29",
            limitation="Only indexed names were searched. Check the household entries as well.",
            access="public", links=["person:iona"],
        )
        research.add_study(
            tx, id="study:engraver-profile", kind="profile-proposal", status="draft", access="public",
            title="Draft a profile for Iona Harrow", updated_on="2026-10-30",
            summary="Identify her by the 1822 commission. Keep the proposed father separate until the link is checked.",
            body="The payment for [[cite:plates|two plates]] names [[person:iona]] as the engraver.",
            links=["person:iona", citation, check],
        )
        research.add_study(
            tx,
            id="study:engraver",
            title="Iona Harrow and the two plates of East Quay",
            kind="biography",
            status="reviewed",
            access="public",
            updated_on="2026-10-30",
            summary="A single payment records an engraver’s commission and names a relative.",
            rationale="Who made the plates, and what does the payment tell us about her family?",
            body="## Reading the entry\n\nThe clerk names [[person:iona]] as the engraver and [[person:otis]] as "
            "the collector.[^payment] The same entry describes their relationship.\n\n"
            "Six days later an advertisement named Iona again. The two accounts answer different questions.\n\n"
            "| Entry | Who engraved the plates? | Who collected the fee? |\n"
            "|---|---|---|\n"
            "| [[cite:plates|12 May 1822 · Payment]] | Iona Harrow | Otis Harrow |\n"
            "| [[cite:notice|18 May 1822 · Advertisement]] | Iona Harrow | Unstated |\n\n"
            "[^payment]: See [[cite:plates|the payment for the East Quay plates]].",
            limitations="The payment gives no address for Iona. The quay is the subject of the plates.",
            links=["person:iona", "place:quay", citation, notice],
        )
        research.add_finding(
            tx,
            id="finding:plates",
            statement="Iona was paid for engraving two views of East Quay.",
            kind="life",
            status="reviewed",
            recorded_on="2026-10-30",
            access="public",
            links=["person:iona", "place:quay", (citation, "citation"), (notice, "citation")],
            extra={"confidence": "documented"},
            limitations="The advertisement supports the attribution. Only the payment book records the fee.",
        )
        research.log_search(
            tx,
            id="search:quay",
            scope="Fennwick payment book, entries 1–25",
            result="One payment in May.",
            searched_on="2026-10-29",
            access="public",
            limitation="A payment identifies the collector. Household membership needs a separate source.",
            links=["person:iona", "place:quay", citation],
        )
        research.log_search(
            tx, id="search:cross", scope="Thimble Cross household index for 1821",
            result="No entry under Harrow in the surviving index.", outcome="negative",
            limitation="The index omits two streets. The 1822 register remains to be checked.",
            searched_on="2026-10-28", access="public", links=["place:cross"],
        )
        comparison = research.add_study(
            tx, id="study:distances", title="Three teaching groups in the Alderwick model",
            kind="dna-str", status="draft", access="public", updated_on="2026-10-29",
            summary="Three invented pairwise distances illustrate how to read a reported matrix.",
            limitations="All numbers are fictional. The edges describe similarity and establish no relationships.",
            extra={"links": [
                {"from": a, "to": b, "reported_distance": value, "compared_markers": 37, "status": "possible"}
                for a, b, value in (("north", "quay", 1), ("quay", "hill", 3), ("north", "hill", 4))
            ]},
        )
        for key, title in (("north", "North Field"), ("quay", "East Quay"), ("hill", "Lantern Hill")):
            research.add_group(
                tx, study_id=comparison, id="group:distances-" + key, title=title,
                access="public", extra={"original_id": key},
            )
        research.add_study(
            tx, id="study:cross", title="The Harrows of Thimble Cross", kind="county",
            summary="Four Harrows have births recorded in the district. Which of them can we follow to East Quay?",
            rationale="Two entries for Ren are only a year apart. A shared name and district leave both identities open.",
            body="# Thimble Cross\n\nThe birth entries span 1767 to 1800. They give a district without a street or household.\n\n"
                 "# East Quay\n\nIona’s occupation places her at the quay in 1822. The harbour account names Otis as well.",
            conclusion="The account connects Iona and Otis through a payment. It gives no relationship for either Ren.",
            limitations="A district marker shows an approximate location.",
            links=["person:otis", "person:iona", "person:ren", "person:ren2", "place:cross", "place:quay", citation],
            access="public", updated_on="2026-10-27",
        )
        research.add_study(
            tx, id="study:quay", title="At East Quay, Fennwick", kind="place",
            summary="Two accounts describe work on the quay a year apart. Which one names the people who did the work?",
            rationale="The repairs and the payment for plates appear in the same harbour book.",
            body="# The quay wall\n\nThe 1821 entry covers lime for the wall and names no workers.\n\n"
                 "# The engraved plates\n\nThe entry for 12 May 1822 names Iona and records Otis collecting her payment.",
            conclusion="Only the later entry supports a connection between the Harrows and the work at East Quay.",
            links=["person:iona", "person:otis", "place:quay", repairs, citation, "finding:plates"],
            access="public", updated_on="2026-10-28",
        )
        research.add_study(
            tx,
            id="study:timeline",
            title="A possible setting for the Alderwick line",
            kind="dna-timeline",
            summary="Thimble Cross is an invented reference point for this stage. Its position is illustrative.",
            status="draft",
            links=["haplo:fable2", "place:cross"],
            access="public",
            updated_on="2026-10-29",
        )
        research.add_study(
            tx,
            id="study:placement",
            title="How to check a documentary placement",
            kind="dna",
            summary="An example using fictional branch labels and family records.",
            status="draft",
            links=["person:01", "finding:parent-10"],
            limitations="The Lanternford household entry alone cannot settle the two proposed parent links.",
            access="public",
            updated_on="2026-10-29",
            extra={"next_records": ["Find an independent record for each parent link in the proposed line."]},
        )

    return citation, captured


def add_parent_assessment(project, citation, captured):
    """The next day's finding records a probable father and a follow-up question."""
    research = Research(project.store)
    with project.store.write(actor="Alderwick demo", tool="build_demo") as tx:
        research.add_study(
            tx, id="study:collector", title="Who collected the engraver’s fee?", kind="profile-update",
            status="draft", access="public", updated_on="2026-10-31",
            summary="The earlier wording could be read as crediting Otis with the engraving.",
            body="Otis Harrow lived at Thimble Cross.\nOn 12 May 1822 he collected payment for two plates "
                 "engraved by his daughter Iona. The payment appears in entry 16 of the Harbour Book of Fennwick.",
            links=["person:otis", captured, citation],
        )
        relation = research.relationship_claim(
            tx, id="rel:iona", child_id="person:iona", relative_id="person:otis", role="father", access="public"
        )
        research.add_evidence(
            tx,
            id="evidence:iona",
            claim_id=relation,
            citation_id=citation,
            interpretation="The collector is described as her father.",
            limitation="A second record is needed to distinguish people of the same name.",
        )
        research.assess(
            tx,
            relation,
            new=True,
            status="probable",
            confidence="probable",
            estimate_kind="subjective",
            estimate_percent=78,
            assessed_on="2026-10-31",
            reasoning="The wording is explicit. A household record would help confirm both identities.",
        )
        research.add_finding(
            tx,
            id="finding:collector",
            statement="The clerk calls Otis the engraver’s father. The link is probable pending a household record.",
            kind="parentage",
            status="reviewed",
            recorded_on="2026-10-31",
            access="public",
            links=["person:iona", "person:otis", relation, (citation, "citation")],
            extra={"confidence": "probable", "changes": [
                {"record_id": relation, "before": None, "after": "probable", "after_estimate": 78,
                 "note": "The payment entry calls the collector her father."},
            ]},
        )
        research.add_question(
            tx,
            id="question:iona-household",
            question="Did Iona and Otis share a household in 1822?",
            status="parked",
            resolves="A named household entry linking Iona to the collector of her payment.",
            next_action="Check the Thimble Cross household register for 1822.",
            priority="high",
            access="public",
            links=["person:iona", "person:otis", citation],
        )
        research.link(tx, "study:cross", "finding:collector")
        research.link(tx, "study:cross", "question:iona-household")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/alderwick-parity")
    parser.add_argument("--hosted", action="store_true", help="Use the public demo URL for canonical links and feeds")
    parser.add_argument("--archive", type=Path, help="Write a new offline Alderwick ZIP outside the generated site")
    args = parser.parse_args()
    out = args.output.resolve()
    if args.archive and (args.hosted or args.archive.resolve().is_relative_to(out) or args.archive.exists()):
        parser.error("Choose a new archive path outside the offline build and omit --hosted")
    report, result = build_demo(out, hosted=args.hosted)
    print(f"{report['people']} people, {result['pages']} HTML pages, {result['internal_references']} local links checked")
    print(out / "index.html")
    if args.archive:
        archive_demo(out, result, args.archive)
        print(args.archive)


def archive_demo(out: Path, checked: dict, archive: Path) -> None:
    """Package the generated reader and its approved files, excluding local build state."""
    out = out.resolve()
    if archive.resolve().is_relative_to(out):
        raise ValueError("Keep the ZIP outside the site")
    # The checked tree includes the standalone catalogue, timeline and
    # GeoJSON exports as well as the site builder's own HTML manifest.
    if out != Path(checked["site"]).resolve() or checked["broken"] or checked["missing_anchors"]:
        raise ValueError("Use the checked demo site")
    files = checked["files"] - {SITE_MANIFEST}
    for name in files:
        path = out / name
        if (not path.is_relative_to(out) or "\\" in name or ":" in name or name != path.relative_to(out).as_posix()
                or any(part.startswith(".") for part in Path(name).parts)
                or path.resolve() != path or not path.is_file()):
            raise ValueError("Unexpected path in the demo manifest")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "x") as package:
        for name in sorted(files):
            # Fixed order, dates and permissions make repeat builds comparable.
            entry = zipfile.ZipInfo("alderwick/" + name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, (out / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)


def build_demo(out: Path, *, hosted: bool = False):
    """Publish the extended fictional project and check the resulting local links."""
    with tempfile.TemporaryDirectory(prefix="alderwick-reader-") as temp:
        root = Path(temp)
        shutil.copyfile(DEMO / "genealogy.toml", root / "genealogy.toml")
        shutil.copytree(DEMO / "cases", root / "cases")
        with open_project(root, create=True) as project:
            upgrade_cases(project)
            config = project.config
            config.name = "Alderwick Family Study"
            config.names = {"surname": "Alder"}
            config.raw["site"].update(
                brand_name="Alderwick",
                profile_bookmarks=True,
                public_maintainer="Alderwick Family History Circle (fictional)",
                brand_caption="Family study",
                releases=[
                    {"date": "2026-12-25", "title": "Reading room",
                     "changes": ["Compare two Gazette entries in one notebook.",
                                 "View the approved copy alongside the transcription."]},
                    {"date": "2026-12-24", "title": "Family atlas",
                     "changes": ["Search the atlas by place and follow a family to its records."]},
                ],
                dna_heading="Y-DNA",
                description="Follow 46 fictional people through four generations, from Lanternford to the East Quay. "
                "Explore the family links, read the records and see where the evidence runs out.",
                contact_email="corrections@example.invalid",
                tree_name="Example tree",
                tree_system="example",
                base_url=HOSTED_URL if hosted else "https://example.invalid/family/",
            )
            config.raw["publication"] = {"external_id_systems": ["example"]}
            config.research["duplicates"] = True
            config.validate()
            # Publish two actual states of the fictional research. The second
            # build carries forward only validated aggregate history, exactly
            # as it would for a project updated on successive days.
            citation, captured = add_example(project)
            build_from_database(project, out, build_date="2026-12-24")
            add_parent_assessment(project, citation, captured)
            report = build_from_database(project, out, build_date="2026-12-25")
        result = check_site(out, LinkCheckOptions(same_page=True))
        issues = result["broken"] + result["missing_anchors"]
        if issues:
            raise SystemExit(f"Broken links in the fictional build: {issues[:3]}")
        if hosted:
            (out / ".nojekyll").touch()
        return report, result


if __name__ == "__main__":
    main()

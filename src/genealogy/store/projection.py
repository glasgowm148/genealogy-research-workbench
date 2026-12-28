"""The one public projection of a project database.

Every public consumer (the website, its JSON/CSV/GeoJSON/GEDCOM downloads,
feeds, search indexes and sitemaps) is built from :func:`public_case`, which
reads the complete private database and returns an in-memory
:class:`~genealogy.case.ResearchCase` containing only what may be published,
plus a private :class:`Omissions` report saying what was left out and why.

Rules, applied before the site's own fail-closed export gate (which runs again):

* Only rows whose ``access`` is ``public`` are candidates. Unknown or
  ambiguous access is private.
* People must be deceased, or have no living indication and a birth more than
  ``living_birth_years`` before the build year; ``living`` people never appear.
* Claims, findings and other assertions marked ``withheld`` never appear;
  relationship claims appear only when both people do.
* Anything that names, cites or links an omitted entity is omitted with it
  (repeated to a fixed point by the export gate).
* Transcription text appears only from a public transcription whose current
  revision is not withdrawn.
* Files appear only under an active exact-file approval whose SHA-256 equals
  the file's current bytes; a changed file loses its approval.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
import json
import re
from typing import Any

from ..case import ResearchCase
from ..catalogue import birth_and_married
from ..maps import boundary_error
from ..models import (
    Citation, Claim, ClaimStatus, Confidence, Event, Evidence, ExternalIdentifier, Finding, Haplogroup, Hypothesis,
    LivingStatus, Name, Person, Place, Relationship, ResearchQuestion, Search, Sensitivity, Source, SourceRecord, Study,
)
from ..dates import qualified_date
from ..publication import HISTORICAL_YEARS, birth_upper_year
from .project import Project

CONFIDENCES = {c.value for c in Confidence}
DATE_PRECISION = {"exact": "exact", "about": "about", "before": "before", "after": "after", "between": "range",
                  "range": "range", "estimated": "about", "calculated": "about", "inferred": "about",
                  "unknown": "unknown"}
WITHHELD_STATUSES = ("withheld",)
#: Asset kinds that are generated output; their file names reveal nothing.
GENERATED_ASSET_KINDS = ("derivative", "generated", "presentation")
#: Prose fields: a research item naming a withheld entity is withheld; a fact keeps its fact and loses the text.
ITEM_TEXT = {"Finding": ("conclusion", "limitations"), "ResearchQuestion": ("question", "resolves", "next_record"),
             "Search": ("search", "result", "limitation"), "Hypothesis": ("statement", "supports", "objections"),
             "Study": ("title", "summary", "rationale", "body", "conclusion", "limitations"),
             "Source": ("title", "author", "publication", "url"),
             "SourceRecord": ("id", "title", "category", "date", "locator", "place_wording")}
FACT_TEXT = {"Relationship": ("rationale",), "Claim": ("rationale", "value", "vital_status"), "Evidence": ("assessment", "limitation"),
             "Person": ("notes",), "Event": ("description", "place_wording"),
             "Citation": ("abstract", "quotation", "transcription", "record_title", "record_date")}
WORD = re.compile(r"[\w-]+")


def withheld_matcher(terms: set[str]):
    """Share the exact same word boundaries between the projection and the final scan."""
    by_token: dict[str, list[str]] = {}
    for term in terms:
        words = WORD.findall(term)
        if len(term) >= 4 and words and any(character.isalpha() for character in term):
            # Long identifiers and surnames are usually more selective than
            # a shared first name. A match still requires the entire term.
            by_token.setdefault(max(words, key=len), []).append(term)

    def find(text: str) -> str | None:
        if not by_token:
            return None
        for token in set(WORD.findall(text)):
            for term in by_token.get(token, ()):
                if term in text and re.search(
                        r"(?<![\w.-])" + re.escape(term) + r"(?![\w-])", text):
                    return term
        return None
    return find


@dataclass(slots=True)
class Omissions:
    """Private: what the public projection left out, by entity, with reasons."""

    items: list[dict[str, str]] = field(default_factory=list)
    withheld_terms: set[str] = field(default_factory=set)
    withheld_files: set[str] = field(default_factory=set)   # SHA-256 of withheld files: their bytes must not appear
    published_assets: list[dict[str, Any]] = field(default_factory=list)
    profile_bookmarks: dict[str, str] = field(default_factory=dict)

    def add(self, entity_id: str, kind: str, reason: str) -> None:
        self.items.append({"id": entity_id, "type": kind, "reason": reason})

    def counts(self) -> dict[str, int]:
        result: dict[str, int] = {}
        for item in self.items:
            key = f"{item['type']}: {item['reason']}"
            result[key] = result.get(key, 0) + 1
        return dict(sorted(result.items()))


def _extra(row: dict[str, Any]) -> dict[str, Any]:
    value = row.get("extra_json")
    return json.loads(value) if value else {}


def _safe_url(value: str | None) -> str | None:
    from urllib.parse import urlsplit
    if not value:
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if url.scheme not in ("http", "https") or not url.netloc or url.username or url.password:
        return None
    return value


def _iso(value: str | None) -> str | None:
    if value and re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", value):
        return value
    return None


def _recorded_date(row: dict[str, Any], *, record=False) -> str | None:
    """Keep both ends of a structured interval and distinguish a limit from an exact date."""
    start, end = _iso(row["date_start"]), _iso(row["date_end"])
    kind = row["date_kind"]
    original = row["date_original"]
    if kind in {"between", "range"} and start and end:
        if original and start[:4] in original and end[:4] in original:
            return original
        return f"BET {start} AND {end}"
    value = end if kind == "before" and end else start
    if original and (record or not value or re.match(r"\s*(?:aft(?:er)?|bef(?:ore)?|[<>])", original, re.I)):
        value = original
    return qualified_date(value, kind)


def _latest_year(row: dict[str, Any]) -> int | None:
    """Use a conservative upper bound for both vital events and other dated appearances."""
    kind = row["date_kind"]
    start, end = row["date_start"], row["date_end"]
    original = (row["date_original"] or "").strip()
    if kind == "after" or re.match(r"(?:aft(?:er)?(?:\b|(?=\d))|>)", original, re.I):
        return None
    if start and end and (start != end or kind in {"range", "between"}):
        return birth_upper_year(f"BET {start} AND {end}")
    if re.match(r"(?:BET(?:WEEN)?|FROM)\b", original, re.I):
        return birth_upper_year(original)
    if kind in {"range", "between"}:
        return None
    if re.match(r"(?:ABT|ABOUT|CAL|EST|CIRCA|CA|C)\b", original, re.I):
        return birth_upper_year(original)
    if DATE_PRECISION.get(kind) == "about":
        return birth_upper_year(f"ABT {start or original}")
    return birth_upper_year(start or original)


def public_case(project: Project, *, build_year: int | None = None,
                everything: bool = False) -> tuple[ResearchCase, Omissions]:
    """The public projection; ``everything=True`` gives the complete private view for local tools.

    The private view keeps each row's own access level and is never passed to a
    public output (the site's export gate would remove its private rows anyway).
    """
    store = project.store
    config = project.config
    year = build_year or date.today().year
    living_years = int(config.privacy.get("living_birth_years", HISTORICAL_YEARS))
    grades = config.grades
    omissions = Omissions()
    case = ResearchCase(id=config.project_id or "project", title=config.name, summary="",
                        created_at="1970-01-01T00:00:00+00:00", updated_at="1970-01-01T00:00:00+00:00")
    public = Sensitivity.PUBLIC
    # External identifiers are published only for systems the project names
    # (default: WikiTree and FamilySearch); file-local and private ids never.
    public_systems = set(config.raw.get("publication", {}).get("external_id_systems", ["wikitree", "familysearch"]))

    def pub(row: dict[str, Any]) -> bool:
        return everything or row["access"] == "public"

    def sens(row: dict[str, Any]) -> Sensitivity:
        return Sensitivity(row["access"]) if everything else public

    def withheld_status(row: dict[str, Any]) -> bool:
        return not everything and row.get("publication_status") in WITHHELD_STATUSES

    def withhold(row: dict[str, Any], kind: str, reason: str) -> None:
        omissions.add(row["id"], kind, reason)
        omissions.withheld_terms.add(row["id"])

    # ------------------------------------------------------------ places
    places: dict[str, Place] = {}
    for row in store.all("SELECT * FROM place ORDER BY id"):
        if not pub(row):
            withhold(row, "place", f"access {row['access']}")
            continue
        boundary = _extra(row).get("public_map_boundary_v1")
        if boundary is not None and (row["latitude"] is None or boundary_error(boundary)):
            boundary = None
        places[row["id"]] = Place(id=row["id"], name=row["name"], parent_id=row["parent_id"], latitude=row["latitude"],
                                  longitude=row["longitude"], precision=row["precision"], region=row["region"], public_boundary=boundary,
                                  sensitivity=sens(row))
    for place in list(places.values()):
        if place.parent_id and place.parent_id not in places:
            place.parent_id = None
    case.add_many(list(places.values()))

    # A withdrawn event must not supply an apparent birth year, including
    # indirectly through the oldest known appearance of a person.
    rejected_events, rejected_identities = set(), set()
    if not everything:
        for claim in store.all(
            "SELECT c.id, c.kind, c.event_id, c.publication_status, r.confidence, r.grade "
            "FROM claim c LEFT JOIN assessment a ON a.claim_id=c.id AND a.scope_id='project' "
            "LEFT JOIN assessment_revision r ON r.assessment_id=a.id AND r.revision=a.current_revision "
            "WHERE c.event_id IS NOT NULL OR c.kind='identity'"
        ):
            if (withheld_status(claim) or claim["confidence"] == "disproved"
                    or grades.get(claim["grade"], {}).get("confidence") == "disproved"):
                if claim["event_id"]:
                    rejected_events.add(claim["event_id"])
                if claim["kind"] == "identity":
                    rejected_identities.add(claim["id"])

    # ------------------------------------------------------------ people
    births: dict[str, int | None] = {}
    for row in store.all("SELECT p.person_id, e.id, e.date_start, e.date_end, e.date_kind, e.date_original FROM event_participant p "
                         "JOIN event e ON e.id = p.event_id WHERE e.kind='birth' AND p.role='principal' "
                         "ORDER BY e.date_start"):
        if row["id"] not in rejected_events:
            births.setdefault(row["person_id"], _latest_year(row))
    # Appearing in a record or event dated before the cut-off implies a birth before it too.
    earliest: dict[str, int] = {}
    for row in store.all("SELECT p.person_id AS pid, e.date_start, e.date_end, e.date_kind, e.date_original, "
                         "e.id AS event, NULL AS identity_id FROM event_participant p JOIN event e ON e.id=p.event_id "
                         "WHERE e.date_start IS NOT NULL UNION ALL SELECT c.object_person_id, "
                         "r.date_start, r.date_end, r.date_kind, r.date_original, NULL, c.id FROM claim c "
                         "JOIN mention m ON m.id=c.subject_mention_id JOIN record r ON r.id=m.record_id "
                         "WHERE c.kind='identity' AND r.date_start IS NOT NULL"):
        if row["event"] in rejected_events or row["identity_id"] in rejected_identities:
            continue
        upper = _latest_year(row)
        if upper is not None:
            earliest[row["pid"]] = min(upper, earliest.get(row["pid"], upper))
    external = {}
    for row in store.all("SELECT * FROM external_id ORDER BY system, value"):
        external.setdefault(row["entity_id"], []).append(row)
    # A merge is active until its matching undo/split ledger entry.  Retired
    # person rows remain in the database for audit/undo, but must not be
    # projected as a second current person while their former identifiers stay
    # attached to the survivor.  This is ledger state, not a label heuristic.
    retired_by_active_merge: set[str] = set()
    merges = store.all("SELECT em.*, cs.created_at FROM entity_merge em JOIN change_set cs ON cs.id=em.change_set_id "
                       "ORDER BY cs.created_at, em.id")
    undone = {match.group(1) for merge in merges if merge["kind"] == "split"
              for match in [re.match(r"^undo\s+(mrg-[A-Za-z0-9_-]+):", merge["reason"] or "")] if match}
    for merge in merges:
        if merge["kind"] == "merge" and merge["id"] not in undone:
            retired_by_active_merge.update(json.loads(merge["retired_ids"]))
    people: dict[str, Person] = {}
    for row in store.all("SELECT * FROM person ORDER BY id"):
        if row["id"] in retired_by_active_merge:
            continue
        if not pub(row):
            withhold(row, "person", f"access {row['access']}")
            continue
        if row["living"] == "living" and not everything:
            withhold(row, "person", "living")
            continue
        if row["living"] != "deceased" and not everything:
            upper = births.get(row["id"])
            if upper is None and row["id"] in earliest:
                upper = earliest[row["id"]]
            if upper is None or upper >= year - living_years:
                withhold(row, "person", "living status unknown and birth not shown to be historical")
                continue
        names = [Name(value=n["full_name"], kind=n["kind"], given=n["given"], surname=n["surname"],
                      language=n["language"], confidence=Confidence(n["confidence"] or "unknown"))
                 for n in store.all("SELECT * FROM person_name WHERE person_id=? ORDER BY preferred DESC, sort_order, id",
                                    (row["id"],))]
        ids = [ExternalIdentifier(system=x["system"], value=x["value"], url=_safe_url(x["url"]), verified=bool(x["verified"]))
               for x in external.get(row["id"], [])
               if x["status"] == "current" and (everything or x["system"] in public_systems)]
        former = [x["value"] for x in external.get(row["id"], []) if x["status"] in ("former", "redirect")
                  and (everything or x["system"] in public_systems)]
        people[row["id"]] = Person(id=row["id"], names=names or [Name(value=row["label"] or "Unnamed person")],
                                   external_ids=ids, living=LivingStatus(row["living"]) if everything else LivingStatus.DECEASED, notes=row["summary"],
                                   sensitivity=sens(row), former_ids=former)
    for row in store.all("SELECT id FROM person ORDER BY id"):
        if row["id"] not in people:
            omissions.withheld_terms.update(x["value"] for x in external.get(row["id"], []))
            for name in store.all("SELECT full_name FROM person_name WHERE person_id=?", (row["id"],)):
                if " " in name["full_name"].strip():   # a lone surname or forename is not identifying
                    omissions.withheld_terms.add(name["full_name"].strip())

    # ------------------------------------------------------------ sources
    sources: dict[str, Source] = {}
    repositories = {row["id"]: row for row in store.all("SELECT * FROM repository")}
    holdings = {row["source_id"]: row for row in store.all("SELECT * FROM source_holding ORDER BY id DESC")}
    for row in store.all("SELECT * FROM source ORDER BY id"):
        if not pub(row):
            withhold(row, "source", f"access {row['access']}")
            continue
        holding = holdings.get(row["id"])
        repository = repositories.get(holding["repository_id"]) if holding and holding["repository_id"] else None
        sources[row["id"]] = Source(id=row["id"], title=row["title"], source_type=row["kind"],
                                    repository=repository["name"] if repository else None, author=row["author"],
                                    publication=row["publication"], url=_safe_url(row["url"]) if not everything else row["url"],
                                    licence=row["licence"],
                                    access_note=row["access_note"], sensitivity=sens(row))
    case.add_many(list(sources.values()))

    records = {row["id"]: row for row in store.all("SELECT * FROM record ORDER BY id")}
    transcriptions: dict[str, str] = {}
    quotations: dict[str, str] = {}
    for row in store.all("SELECT t.record_id, t.access, r.text, r.status, r.uncertainty FROM transcription t JOIN transcription_revision r "
                         "ON r.transcription_id=t.id AND r.revision=t.current_revision ORDER BY t.id"):
        if pub(row) and (row["status"] == "current" or everything) and row["text"]:
            readings = quotations if row["uncertainty"] == "verbatim quotation" else transcriptions
            readings.setdefault(row["record_id"], row["text"])
    copies = {row["id"]: row for row in store.all("SELECT * FROM source_copy")}
    copy_references: dict[str, list[str]] = {}
    citations: dict[str, Citation] = {}
    cited_records: set[str] = set()
    citations_of_record: dict[str, list[str]] = {}
    for row in store.all("SELECT * FROM citation ORDER BY id"):
        if row["record_id"]:
            # A hidden citation must never reappear as an uncited record.
            cited_records.add(row["record_id"])
        record = records.get(row["record_id"]) if row["record_id"] else None
        if not pub(row) or row["source_id"] not in sources or (record and not pub(record)):
            withhold(row, "citation", "citation, its record or its source is not public")
            continue
        source_row = store.get("source", row["source_id"])
        copy = copies.get(row["copy_id"]) if row["copy_id"] else None
        quality = source_row["originality"] if source_row["originality"] in ("original", "derivative", "authored") else None
        if copy and pub(copy) and copy["asset_id"] and copy["source_id"] == row["source_id"]:
            copy_references.setdefault(copy["asset_id"], []).append(row["id"])
        if copy and copy["form"] in ("transcript_site", "index", "abstract"):
            quality = "derivative"
        if record and _extra(record).get("citation_quality") in ("original", "derivative", "authored"):
            quality = _extra(record)["citation_quality"]
        title = record["title"] if record else None
        if title == " — ".join(filter(None, [source_row["title"], row["locator"]])):
            title = None  # an importer-generated title simply repeats the citation
        citations[row["id"]] = Citation(
            id=row["id"], source_id=row["source_id"], locator=row["locator"] or (record["locator"] if record else None),
            abstract=record["summary"] if record else None, record_title=title,
            record_date=_recorded_date(record, record=True) if record else None,
            place_id=record["place_id"] if record and record["place_id"] in places else None,
            quotation=quotations.get(row["record_id"]) if row["record_id"] else None,
            transcription=transcriptions.get(row["record_id"]) if row["record_id"] else None,
            accessed_on=row["accessed_on"], sensitivity=sens(row), quality=quality,
            information=(record["information"] if record and record["information"] in ("primary", "secondary", "undetermined") else None))
        if row["record_id"]:
            citations_of_record.setdefault(row["record_id"], []).append(row["id"])
    case.add_many(list(citations.values()))

    # ------------------------------------------------------------ events
    event_ids: dict[str, list[str]] = {}
    protected_records: set[str] = set()
    events = []
    for row in store.all("SELECT * FROM event ORDER BY id"):
        roles = store.all("SELECT person_id, role FROM event_participant WHERE event_id=? ORDER BY sort_order, person_id", (row["id"],))
        participants = list(dict.fromkeys(p["person_id"] for p in roles))
        if not pub(row) or row["id"] in rejected_events or any(p not in people for p in participants):
            withhold(row, "event", "not public, rejected, or concerns a withheld person")
            if row["record_id"]:
                protected_records.add(row["record_id"])
            continue
        place_id = row["place_id"] if row["place_id"] in places else None
        # Wording is an independent location only on an unlinked event. Never
        # substitute it for a gazetteer entry the projection has withheld.
        wording = row["place_wording"] if everything or not row["place_id"] else None
        principals = {item["person_id"] for item in roles if item["role"] == "principal"}
        events.append(Event(id=row["id"], kind=row["kind"], date=_recorded_date(row),
                       date_precision=_extra(row).get("date_precision") or DATE_PRECISION.get(row["date_kind"], "unknown"),
                       place_id=place_id, place_wording=wording, participant_ids=participants,
                       description=row["description"], sensitivity=sens(row),
                       non_principal_ids=[pid for pid in participants if pid not in principals],
                       external_ids=[ExternalIdentifier(system=x["system"], value=x["value"], url=x["url"])
                                     for x in external.get(row["id"], []) if everything or x["system"] in public_systems]))
        for pid in principals:
            event_ids.setdefault(pid, []).append(row["id"])
    case.add_many(events)
    public_event_ids = {event.id for event in events}
    for person_id, person in people.items():
        person.event_ids = event_ids.get(person_id, [])

    # ------------------------------------------------------------ DNA branches
    haplogroups: dict[str, Haplogroup] = {}
    for row in store.all("SELECT * FROM haplogroup ORDER BY id"):
        if pub(row):
            haplogroups[row["id"]] = Haplogroup(id=row["id"], name=row["name"], parent_id=row["parent_id"],
                                                date=row["date_text"], note=row["note"], sensitivity=sens(row))
        else:
            withhold(row, "haplogroup", f"access {row['access']}")
    for haplogroup in haplogroups.values():
        if haplogroup.parent_id not in haplogroups:
            haplogroup.parent_id = None
    for row in store.all("SELECT * FROM dna_observation WHERE kind='branch_assignment' AND access='public' "
                         "ORDER BY id"):
        if row["person_id"] in people and row["haplogroup_id"] in haplogroups:
            people[row["person_id"]].haplogroup_id = row["haplogroup_id"]
            people[row["person_id"]].haplogroup_note = row["summary"]
    case.add_many(list(people.values()))
    case.add_many(list(haplogroups.values()))

    # ------------------------------------------------------------ claims
    def grade_and_confidence(revision: dict[str, Any] | None) -> tuple[str | None, Confidence]:
        if not revision:
            return None, Confidence.UNKNOWN
        grade = revision.get("grade")
        if revision.get("vocabulary") == "project-grades" and grade in grades:
            return grade, Confidence(grades[grade]["confidence"])
        if revision.get("confidence") in CONFIDENCES:
            return None, Confidence(revision["confidence"])
        return None, Confidence.UNKNOWN

    def current(claim_id: str) -> dict[str, Any] | None:
        return store.one("SELECT r.* FROM assessment a JOIN assessment_revision r ON r.assessment_id=a.id AND "
                         "r.revision=a.current_revision WHERE a.claim_id=? AND a.scope_id='project'", (claim_id,))

    def evidence_citations(claim_id: str) -> list[str]:
        """Citations the claim itself lists; separately assessed evidence becomes Evidence records."""
        cited: list[str] = []
        for row in store.all("SELECT * FROM claim_evidence WHERE claim_id=? ORDER BY id", (claim_id,)):
            if not _extra(row).get("cited_by_claim"):
                continue
            if row["citation_id"] in citations:
                cited.append(row["citation_id"])
            elif row["record_id"]:
                cited.extend(citations_of_record.get(row["record_id"], []))
        return list(dict.fromkeys(cited))

    public_claims: set[str] = set()
    protected_claims: set[str] = set()
    mention_records: dict[str, str] = {}
    if records.keys() - cited_records:
        for mention in store.all("SELECT id, record_id, access FROM mention"):
            mention_records[mention["id"]] = mention["record_id"]
            if not pub(mention):
                protected_records.add(mention["record_id"])
    assertions = []
    for row in store.all("SELECT * FROM claim ORDER BY id"):
        if (not pub(row) or withheld_status(row)
                or any(pid and pid not in people for pid in (row["subject_person_id"], row["object_person_id"]))
                or (row["event_id"] and row["event_id"] not in public_event_ids)):
            protected_claims.add(row["id"])
            if row["subject_mention_id"] in mention_records:
                protected_records.add(mention_records[row["subject_mention_id"]])
        if not pub(row) or withheld_status(row):
            withhold(row, "claim", "claim not public or withheld")
            continue
        revision = current(row["id"])
        grade, confidence = grade_and_confidence(revision)
        if row["kind"] == "relationship":
            if row["subject_person_id"] not in people or row["object_person_id"] not in people:
                withhold(row, "claim", "relationship concerns a withheld person")
                continue
            estimate = revision.get("estimate_percent") if revision else None
            assertions.append(Relationship(
                id=row["id"], subject_id=row["subject_person_id"], object_id=row["object_person_id"],
                kind=row["predicate"], confidence=confidence, claim_ids=[],
                sensitivity=sens(row), pedigree=None if row["relation_type"] in (None, "unknown") else row["relation_type"],
                tree_status=revision.get("attachment_status") if revision else None,
                estimate=estimate if isinstance(estimate, int) and 1 <= estimate <= 99 else None,
                grade=grade, rationale=revision.get("reasoning") if revision else None))
            public_claims.add(row["id"])
        elif row["kind"] in ("vital", "attribute", "other"):
            subject = row["subject_person_id"] or _extra(row).get("subject_id")
            if row["id"] in protected_claims or (subject not in people and subject not in public_event_ids):
                withhold(row, "claim", "claim concerns a withheld person or record")
                continue
            vital_status = None
            if (row["kind"] == "vital" and row["event_id"] and row["predicate"] in ("birth", "death")
                    and row["publication_status"] == "approved" and revision and confidence is not Confidence.DISPROVED):
                vital_status = (revision.get("status") or revision.get("grade") or "").strip() or None
            status = ClaimStatus.REJECTED if confidence is Confidence.DISPROVED else (
                ClaimStatus.SUPPORTED if confidence in (Confidence.DOCUMENTED, Confidence.PROBABLE) else ClaimStatus.ASSERTED)
            assertions.append(Claim(id=row["id"], subject_id=subject, predicate=row["predicate"],
                           value=row["value_text"] or row["proposition"], citation_ids=evidence_citations(row["id"]),
                           status=status, confidence=confidence, event_id=row["event_id"], vital_status=vital_status,
                           rationale=revision.get("reasoning") if revision else None, sensitivity=sens(row), grade=grade))
            public_claims.add(row["id"])
        else:
            withhold(row, "claim", "identity claims are research material, not published facts")
    for row in store.all("SELECT * FROM person WHERE sex IS NOT NULL AND sex <> 'unknown' ORDER BY id"):
        if row["id"] in people:
            assertions.append(Claim(id=f"{row['id']}--sex", subject_id=row["id"], predicate="sex", value=row["sex"],
                           status=ClaimStatus.ASSERTED, sensitivity=sens(row)))
    # Imported supporting claims and direct assessments have different meanings.
    # Keep their public links intact without manufacturing a second claim.
    relationships = {r.id: r for r in assertions if isinstance(r, Relationship)}
    for row in store.all("SELECT from_id, to_id FROM link WHERE role='supporting_claim' ORDER BY from_id, sort_order, to_id"):
        if row["from_id"] in relationships and row["to_id"] in public_claims and row["to_id"] not in relationships:
            relationships[row["from_id"]].claim_ids.append(row["to_id"])
    case.add_many(assertions)
    public_evidence: set[str] = set()
    assessments = []
    for row in store.all("SELECT * FROM claim_evidence ORDER BY id"):
        extra = _extra(row)
        if row["claim_id"] in protected_claims or extra.get("access", "public") != "public":
            if row["record_id"]:
                protected_records.add(row["record_id"])
            if row["mention_id"] in mention_records:
                protected_records.add(mention_records[row["mention_id"]])
        if not everything and extra.get("access", "public") != "public":
            withhold(row, "evidence", "assessment not public")
            continue
        if row["mention_id"] and not everything:
            # An identity assertion about a mention is not a published identity.
            withhold(row, "evidence", "assessment names a record mention")
            continue
        if row["record_id"] and (row["record_id"] not in records or not pub(records[row["record_id"]])):
            withhold(row, "evidence", "assessment names a withheld record")
            continue
        if row["stance"] == "context":
            # Context has no direction. Do not present it as corroboration or opposition.
            continue
        if row["claim_id"] in public_claims and row["citation_id"] in citations and not extra.get("cited_by_claim"):
            claim_row = store.get("claim", row["claim_id"])
            grade = extra.get("grade") if extra.get("grade") in grades else None
            confidence = Confidence(grades[grade]["confidence"]) if grade else Confidence(extra.get("confidence", "unknown"))
            assessments.append(Evidence(id=row["id"], claim_id=row["claim_id"], citation_id=row["citation_id"],
                              assessment=row["interpretation"] or "Cited for this claim.",
                              supports=row["stance"] != "opposes", sensitivity=sens(claim_row),
                              limitation=row["limitation"], confidence=confidence, grade=grade))
            public_evidence.add(row["id"])
    case.add_many(assessments)

    # A source may have been catalogued without anyone citing it yet. Only
    # describe the entry. A record is not an assessment or a person match.
    descriptions = []
    for rid, record in records.items():
        if rid in cited_records:
            continue
        copy = copies.get(record["copy_id"])
        if (not pub(record) or record["source_id"] not in sources
                or (record["copy_id"] and (not copy or not pub(copy) or copy["source_id"] != record["source_id"]))
                or (record["place_id"] and record["place_id"] not in places)
                or (not everything and rid in protected_records)):
            withhold(record, "record", "record or linked material is not public")
            continue
        descriptions.append(SourceRecord(
            id=rid, source_id=record["source_id"], title=record["title"], category=record["record_type"],
            date=_recorded_date(record, record=True), locator=record["locator"], place_id=record["place_id"],
            place_wording=record["place_wording"] if not record["place_id"] else None,
            sensitivity=sens(record)))
    if descriptions:
        case.add_many(descriptions)

    # ------------------------------------------------------------ research items
    def related(entity_id: str, *roles: str) -> list[str]:
        query = "SELECT to_id FROM link WHERE from_id=?"
        if roles:
            query += " AND role IN (" + ",".join("?" for _ in roles) + ")"
        rows = store.all(query + " ORDER BY sort_order, to_id", (entity_id, *roles))
        return list(dict.fromkeys(row["to_id"] for row in rows))

    visible = set(people) | set(places) | set(sources) | set(citations) | public_claims | public_evidence | set(haplogroups) | public_event_ids

    def confidence_of(row: dict[str, Any]) -> tuple[Confidence, str | None]:
        extra = _extra(row)
        grade = extra.get("grade") if extra.get("grade") in grades else None
        if grade:
            return Confidence(grades[grade]["confidence"]), grade
        return Confidence(extra.get("confidence", "unknown")), None

    def allowed(row: dict[str, Any], kind: str, links: list[str]) -> bool:
        if not pub(row) or withheld_status(row):
            withhold(row, kind, "not public or withheld")
            return False
        hidden = [rid for rid in links if rid not in visible]
        if hidden:
            withhold(row, kind, "names an entity that is not published")
            return False
        return True

    research = []
    for row in store.all("SELECT * FROM hypothesis ORDER BY id"):
        links = related(row["id"])
        if allowed(row, "hypothesis", links):
            confidence, grade = confidence_of(row)
            research.append(Hypothesis(id=row["id"], statement=row["statement"], related_ids=related(row["id"], "related", "subject"),
                                evidence_ids=related(row["id"], "evidence"), status=row["status"],
                                confidence=confidence, grade=grade, sensitivity=sens(row),
                                supports=[s for s in (row["supports"] or "").split("\n") if s.strip()],
                                objections=[s for s in (row["objections"] or "").split("\n") if s.strip()]))
            visible.add(row["id"])
    # Match case append order for same-day discoveries and reassessments.
    # Editing an existing finding must not make it the most recent addition.
    for row in store.all("""
        SELECT f.* FROM finding AS f
        ORDER BY (SELECT MAX(a.seq) FROM audit_log AS a
                  WHERE a.table_name='finding' AND a.row_id=f.id AND a.action='insert'), f.id
    """):
        links = related(row["id"])
        if not allowed(row, "finding", links):
            continue
        confidence, _ = confidence_of(row)
        extra = _extra(row)
        status = row["status_original"] or row["status"]
        research.append(Finding(id=row["id"], conclusion=row["statement"], related_ids=related(row["id"], "related", "subject"),
                         evidence_ids=related(row["id"], "evidence"), status=status,
                         confidence=confidence, recorded_on=_iso(row["recorded_on"]),
                         limitations=row["limitations"] or row["qualification"], kind=row["kind"],
                         citation_ids=related(row["id"], "citation"), sensitivity=sens(row),
                         changes=[change for change in extra.get("changes", []) if change.get("record_id") in visible]))
        visible.add(row["id"])
    for row in store.all("SELECT * FROM question ORDER BY id"):
        links = related(row["id"])
        if allowed(row, "question", links):
            research.append(ResearchQuestion(id=row["id"], question=row["question"], related_ids=links,
                                      priority=row["priority"], status=row["status_original"] or row["status"],
                                      resolves=row["resolves"],
                                      next_record=row["next_action"], sensitivity=sens(row)))
            visible.add(row["id"])
    for row in store.all("SELECT * FROM search ORDER BY id"):
        links = related(row["id"])
        if allowed(row, "search", links):
            scope = f"{row['repository']}: {row['scope']}" if row["repository"] else row["scope"]
            research.append(Search(id=row["id"], search=scope, result=row["result"], outcome=row["outcome"],
                            related_ids=[rid for rid in links if rid not in citations],
                            searched_on=_iso(row["searched_on"]), limitation=row["limitation"],
                            citation_ids=[rid for rid in links if rid in citations], sensitivity=sens(row)))
            visible.add(row["id"])
    for row in store.all("SELECT * FROM study ORDER BY id"):
        links = related(row["id"])
        if not allowed(row, "study", links):
            continue
        groups = []
        for group in store.all("SELECT * FROM research_group WHERE study_id=? ORDER BY id", (row["id"],)):
            members = related(group["id"], "member")
            if pub(group) and all(member in people for member in members):
                extra = _extra(group)
                original = extra.pop("original_id", None) or group["id"]
                groups.append({**extra, "id": original, "title": group["title"], "member_ids": members,
                               "note": group["note"]})
        extra = _extra(row)
        research.append(Study(id=row["id"], title=row["title"], summary=row["summary"], rationale=row["rationale"],
                       body=row["body"], conclusion=row["conclusion"], related_ids=links, status=row["status"],
                       updated_on=_iso(row["updated_on"]), sensitivity=sens(row), groups=groups, kind=row["kind"],
                       limitations=row["limitations"], links=extra.get("links", []),
                       next_records=extra.get("next_records", [])))

    case.add_many(research)

    # ------------------------------------------------------------ files
    from .assets import asset_file, sha256_file
    for approval in store.all("SELECT * FROM approval WHERE kind='exact_file' AND status='active' ORDER BY target"):
        assets = store.all("SELECT * FROM asset WHERE sha256=? ORDER BY id", (approval["sha256"],))
        candidate = next((asset for asset in assets if asset_file(project, asset).is_file()), None)
        if candidate is None:
            omissions.add(approval["id"], "approval", "approved file is not registered or not present")
            continue
        path = asset_file(project, candidate)
        if sha256_file(path) != approval["sha256"]:
            omissions.add(approval["id"], "approval", "file bytes changed since approval")
            continue
        # An exact-file approval publishes the bytes. A citation may identify
        # them only via a separately public copy from that citation's source.
        linked = sorted({cid for asset in assets for cid in copy_references.get(asset["id"], [])})
        omissions.published_assets.append({"target": approval["target"], "path": str(path), "sha256": approval["sha256"],
                                           "citations": linked})
    for asset in store.all("SELECT * FROM asset WHERE access <> 'public' AND sha256 NOT IN (SELECT sha256 FROM "
                           "approval WHERE kind='exact_file' AND status='active') ORDER BY id"):
        omissions.withheld_terms.add(asset["sha256"])
        if asset["kind"] not in GENERATED_ASSET_KINDS:
            omissions.withheld_files.add(asset["sha256"])
    # A withheld name that also forms part of a published person's name ("G Glasgow" in
    # "James G Glasgow") cannot be told apart in text, so it is not used as a leak term;
    # withheld ids, external ids and hashes still are.
    public_text = "\n".join(name.value for person in people.values() for name in person.names)
    omissions.withheld_terms = {
        term for term in omissions.withheld_terms
        if " " not in term or (sum(len(word) > 1 and any(c.isalpha() for c in word) for word in term.split()) >= 2
                               and (term not in public_text or not re.search(
                                   r"(?<![\w.-])" + re.escape(term) + r"(?![\w-])", public_text)))}
    # Identifiers published for a public person (its current and former ids) are public facts,
    # even when another local entity also carries them (an unmerged WikiTree redirect).
    for person in case.records("Person"):
        omissions.withheld_terms.difference_update(person.former_ids)
        omissions.withheld_terms.difference_update(identifier.value for identifier in person.external_ids)
    if not everything:
        _remove_indirect_references(case, omissions)
        if config.profile_bookmarks or config.tree_bookmarks:
            _profile_bookmarks(project, case, omissions)
    return case, omissions


def _profile_bookmarks(project: Project, case: ResearchCase, omissions: Omissions) -> None:
    """Reserve registered paths even when their owner or the address is withheld."""
    from ..routes import profile_bookmark

    config = project.config
    people = {person.id: person for person in case.records("Person")}

    def slug(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")

    # An old address can contain a withheld name after a merge into a public person.
    hidden = {slug(term) for term in omissions.withheld_terms}

    def safe(path: str) -> bool:
        stem = path.removeprefix("people/").removesuffix(".html")
        return profile_bookmark(path) and slug(stem) not in hidden

    reserved: dict[str, set[str]] = {}
    for link in project.store.all("SELECT path, entity_id FROM route_alias ORDER BY path"):
        path, pid = link["path"], link["entity_id"]
        reserved.setdefault(path.casefold(), set()).add(pid)
        if config.profile_bookmarks and pid in people and safe(path):
            omissions.profile_bookmarks[path] = pid

    for path, ids in reserved.items():
        if len(ids) > 1:
            omissions.profile_bookmarks.pop(path, None)

    if config.tree_bookmarks:
        system = config.tree_system.casefold()
        owners: dict[str, set[str]] = {}
        for person in people.values():
            for item in person.external_ids:
                if item.system.casefold() == system and item.value.isascii():
                    path = f"people/{item.value.lower()}.html"
                    owners.setdefault(path, set()).add(person.id)
        for path, ids in owners.items():
            if len(ids) != 1 or (path in reserved and reserved[path] != ids):
                # A registered historical address could now identify someone else.
                omissions.profile_bookmarks.pop(path, None)
            elif path not in reserved and safe(path):
                omissions.profile_bookmarks[path] = next(iter(ids))


def _texts(record: Any, fields: tuple[str, ...]) -> list[tuple[str, str]]:
    found = []
    for name in fields:
        value = getattr(record, name, None)
        if isinstance(value, list):
            value = "\n".join(str(item) for item in value)
        if isinstance(value, str) and value:
            found.append((name, value))
    return found


def _remove_indirect_references(case: ResearchCase, omissions: Omissions) -> None:
    """Prose naming a withheld id, name or file is not published, wherever it appears."""
    find = withheld_matcher(omissions.withheld_terms)
    # Two individually safe names may combine into the full recorded
    # name of a withheld person. Retain both records and skip that label.
    withheld_labels = {term.casefold() for term in omissions.withheld_terms if " " in term}
    for person in case.records("Person"):
        if len(person.names) < 2:
            continue
        label = birth_and_married([asdict(name) for name in person.names])
        if label and (label.casefold() in withheld_labels or find(label)):
            case.recorded_name_ids.add(person.id)
            omissions.add(person.id, "display_name", "combined name matches withheld text")
    for kind, fields in ITEM_TEXT.items():
        kept = []
        for record in case.records(kind):
            if kind == "SourceRecord" and record.source_id in omissions.withheld_terms:
                omissions.add(record.id, "record", "source withheld")
                omissions.withheld_terms.add(record.id)
                continue
            term = next((hit for _, text in _texts(record, fields) if (hit := find(text))), None)
            if term:
                omissions.add(record.id, kind.lower(), "its text names a withheld person or record")
                omissions.withheld_terms.add(record.id)
            else:
                kept.append(record)
        if kind in case.record_sets:
            case.record_sets[kind] = kept
    for kind, fields in FACT_TEXT.items():
        for record in case.records(kind):
            for name, text in _texts(record, fields):
                if name != "value" and find(text):
                    # The assessment is required even when its prose is withheld.
                    setattr(record, name, "Assessment withheld." if name == "assessment" else None)
                    omissions.add(record.id, kind.lower(), f"{name} withheld: it names a withheld person or record")
    questions = {r.id for r in case.records("ResearchQuestion")}
    findings = {r.id for r in case.records("Finding")}
    case.question_ids = [rid for rid in case.question_ids if rid in questions]
    case.finding_ids = [rid for rid in case.finding_ids if rid in findings]

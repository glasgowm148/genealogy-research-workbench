"""Durable, local research-case storage."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .maps import boundary_error
from .markup import references as prose_references
from .models import (
    CASE_SCHEMA_VERSION, CITATION_INFORMATION, CITATION_QUALITIES, MODEL_TYPES, Citation, Claim, ClaimStatus,
    Confidence, Event, Evidence, ExternalIdentifier, Finding, Hypothesis, ImportProvenance, LivingStatus, Name, PLACE_PRECISIONS,
    Person, Place, Record, ResearchQuestion, SEARCH_OUTCOMES, Search, Study, access_level, is_raw_dna, record_from_dict,
)
from .models import Haplogroup


def _reject_raw_dna(record: Record) -> None:
    if is_raw_dna(record):
        raise ValueError("raw DNA material cannot be stored in a research case")


@dataclass(slots=True)
class ResearchCase:
    id: str
    title: str
    summary: str = ""
    record_sets: dict[str, list[Record]] = field(default_factory=dict)
    question_ids: list[str] = field(default_factory=list)
    finding_ids: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    schema_version: int = CASE_SCHEMA_VERSION
    # Public projection only. Keep the IDs that need their recorded label,
    # never the withheld text that led to that decision. Not a stored field.
    recorded_name_ids: set[str] = field(default_factory=set, init=False, repr=False, compare=False)

    def add(self, record: Record) -> None:
        self.add_many([record])

    def add_many(self, records: list[Record]) -> None:
        """Validate an entire batch before inserting it in linear time.

        Imports can contain tens of thousands of records. Build the identity
        index once per batch while still respecting externally edited cases.
        Reference validation remains at the existing save/export boundaries.
        """
        pending = list(records)
        seen = {current.id for values in self.record_sets.values() for current in values}
        for record in pending:
            if not isinstance(record, Record):
                raise TypeError("case records must be Record instances")
            _reject_raw_dna(record)
            if record.id in seen:
                raise ValueError(f"duplicate record id: {record.id}")
            seen.add(record.id)
        for record in pending:
            self.record_sets.setdefault(type(record).__name__, []).append(record)
            if isinstance(record, ResearchQuestion):
                self.question_ids.append(record.id)
            if isinstance(record, Finding):
                self.finding_ids.append(record.id)
        if pending:
            self.updated_at = datetime.now(UTC).isoformat()

    def records(self, kind: type[Record] | str) -> list[Record]:
        return self.record_sets.get(kind if isinstance(kind, str) else kind.__name__, [])

    def to_dict(self) -> dict[str, Any]:
        if type(self.schema_version) is not int or self.schema_version != CASE_SCHEMA_VERSION:
            raise ValueError(f"unsupported research case schema_version: {self.schema_version!r}")
        for records in self.record_sets.values():
            for record in records:
                _reject_raw_dna(record)
        return {
            "schema_version": self.schema_version,
            "id": self.id, "title": self.title, "summary": self.summary,
            "question_ids": self.question_ids, "finding_ids": self.finding_ids,
            "created_at": self.created_at, "updated_at": self.updated_at,
            "record_sets": {kind: [record.to_dict() for record in records]
                            for kind, records in self.record_sets.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchCase":
        if not isinstance(data, dict):
            raise ValueError("research case must be a JSON object")
        schema_version = data.get("schema_version")
        if type(schema_version) is not int or schema_version != CASE_SCHEMA_VERSION:
            raise ValueError(
                f"unsupported or missing research case schema_version: {schema_version!r}; "
                f"expected {CASE_SCHEMA_VERSION}"
            )
        case = cls(id=data["id"], title=data["title"], summary=data.get("summary", ""),
                   question_ids=list(data.get("question_ids", [])),
                   finding_ids=list(data.get("finding_ids", [])),
                   created_at=data.get("created_at", datetime.now(UTC).isoformat()),
                   updated_at=data.get("updated_at", datetime.now(UTC).isoformat()),
                   schema_version=schema_version)
        record_sets = data.get("record_sets", {})
        if not isinstance(record_sets, dict):
            raise ValueError("research case record_sets must be an object")
        case.record_sets = {}
        for kind, records in record_sets.items():
            if kind not in MODEL_TYPES:
                raise ValueError(f"unsupported record type: {kind}")
            if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
                raise ValueError(f"research case {kind} record set must be a list of objects")
            case.record_sets[kind] = [record_from_dict(kind, item) for item in records]
        for records in case.record_sets.values():
            for record in records:
                _reject_raw_dna(record)
        errors = validate_case(case)
        if errors:
            raise ValueError("invalid research case:\n" + "\n".join(f"- {error}" for error in errors))
        return case


def validate_case(case: ResearchCase) -> list[str]:
    """Validate durable record identity, references, indices and place coordinates."""
    errors: list[str] = []
    if not isinstance(case.id, str) or not case.id:
        errors.append("research case id must be a non-empty string")
    if not isinstance(case.title, str) or not isinstance(case.summary, str):
        errors.append("research case title and summary must be strings")
    for index_name in ("question_ids", "finding_ids"):
        if not _string_list(getattr(case, index_name)):
            errors.append(f"{index_name} must be a list of non-empty ids")
    seen: set[str] = set()
    for kind, records in case.record_sets.items():
        expected_type = MODEL_TYPES.get(kind)
        if expected_type is None:
            errors.append(f"unsupported record set: {kind}")
        if not isinstance(records, list):
            errors.append(f"{kind} record set must be a list")
            continue
        for record in records:
            if expected_type is not None and type(record) is not expected_type:
                errors.append(f"{kind} record set contains {type(record).__name__}")
            if not isinstance(record, Record):
                errors.append(f"{kind} contains a non-record value")
                continue
            if not isinstance(record.id, str) or not record.id:
                errors.append(f"{kind} has a missing id")
            elif record.id in seen:
                errors.append(f"duplicate record id: {record.id}")
            seen.add(record.id)
    if type(case.schema_version) is not int or case.schema_version != CASE_SCHEMA_VERSION:
        errors.append("unsupported research case schema_version")
    id_kinds = {
        record.id: kind
        for kind, records in case.record_sets.items()
        if isinstance(records, list)
        for record in records
        if isinstance(record, Record) and isinstance(record.id, str) and record.id
    }
    references: dict[str, dict[str, str | tuple[str, ...] | None]] = {
        "Event": {"place_id": "Place", "participant_ids": "Person", "non_principal_ids": "Person"},
        "Person": {"event_ids": "Event", "haplogroup_id": "Haplogroup"},
        "Haplogroup": {"parent_id": "Haplogroup"},
        "Place": {"parent_id": "Place"},
        "Relationship": {"subject_id": "Person", "object_id": "Person", "claim_ids": "Claim"},
        "Citation": {"source_id": "Source", "place_id": "Place"},
        "SourceRecord": {"source_id": "Source", "place_id": "Place"},
        "Claim": {"subject_id": None, "citation_ids": "Citation", "event_id": "Event"},
        "Evidence": {"claim_id": ("Claim", "Relationship"), "citation_id": "Citation"},
        "Hypothesis": {"related_ids": None, "evidence_ids": "Evidence"},
        "ResearchQuestion": {"related_ids": None},
        "Finding": {"related_ids": None, "evidence_ids": "Evidence", "citation_ids": "Citation",
                    "changes[].record_id": ("Relationship", "Claim")},
        "Study": {"related_ids": None, "groups[].member_ids": "Person", "links[].evidence_ids": ("Evidence", "Citation")},
        "Search": {"related_ids": None, "citation_ids": "Citation"},
        "ImportProvenance": {"entity_ids": None},
    }
    # A former id stays retired: it cannot be a current id or belong to two
    # people, or its old address would send readers to the wrong page.
    former_of: dict[str, str] = {}
    listed = case.records(Person)
    for person in listed if isinstance(listed, list) else []:
        if not isinstance(person, Person) or not _string_list(person.former_ids):
            continue  # reported with the record's other fields
        for former in person.former_ids:
            if former in seen:
                errors.append(f"{person.id}.former_ids lists {former}, which is a current record id")
            elif former_of.setdefault(former, person.id) != person.id:
                errors.append(f"{person.id}.former_ids lists {former}, which {former_of[former]} also lists")

    def missing(reference: str) -> str:
        # References stay strict; a retired id says which id replaced it.
        return f" (a former id of {former_of[reference]}; refer to {former_of[reference]})" if reference in former_of else ""
    for kind, records in case.record_sets.items():
        if not isinstance(records, list):
            continue
        for record in records:
            if not isinstance(record, Record):
                continue
            for reference_field, expected_kind in references.get(kind, {}).items():
                expected = (expected_kind,) if isinstance(expected_kind, str) else expected_kind
                for reference in reference_values(record, reference_field):
                    if reference and reference not in seen:
                        errors.append(f"{record.id}.{reference_field} references missing record: {reference}{missing(reference)}")
                    elif reference and expected and id_kinds.get(reference) not in expected:
                        errors.append(f"{record.id}.{reference_field} must reference a {' or '.join(expected)}: {reference}")
            if kind == "Study":
                for text_field in ("summary", "rationale", "body", "conclusion"):
                    text = getattr(record, text_field, None)
                    for reference in prose_references(text if isinstance(text, str) else ""):
                        if reference not in seen:
                            errors.append(f"{record.id}.{text_field} refers to missing record [[{reference}]]{missing(reference)}")
            sensitivity = access_level(getattr(record, "sensitivity", None))
            if sensitivity is None:
                errors.append(f"{record.id} has an invalid sensitivity")
            elif is_raw_dna(record):
                errors.append(f"{record.id} contains prohibited raw DNA material")
            if kind == "Person":
                living = getattr(record, "living", LivingStatus.UNKNOWN)
                if not (
                    type(living) is bool
                    or living is None
                    or isinstance(living, LivingStatus)
                ):
                    errors.append(f"{record.id} has an invalid living status")
            if kind == "Place":
                latitude, longitude = getattr(record, "latitude", None), getattr(record, "longitude", None)
                if (latitude is None) != (longitude is None):
                    errors.append(f"{record.id} must provide both latitude and longitude")
                if latitude is not None and longitude is not None:
                    if type(latitude) not in (int, float) or type(longitude) not in (int, float):
                        errors.append(f"{record.id} coordinates must be numbers")
                    elif not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                        errors.append(f"{record.id} coordinates are outside valid ranges")
            errors.extend(_validate_record_fields(record))
    errors.extend(_haplogroup_tree_errors(case))
    for index_name, record_type in (("question_ids", "ResearchQuestion"), ("finding_ids", "Finding")):
        ids = getattr(case, index_name)
        if not _string_list(ids):
            continue
        if len(ids) != len(set(ids)):
            errors.append(f"{index_name} contains duplicate ids")
        indexed_records = case.records(record_type)
        actual = {
            record.id
            for record in indexed_records
            if isinstance(record, Record) and isinstance(record.id, str)
        } if isinstance(indexed_records, list) else set()
        if set(ids) != actual:
            errors.append(f"{index_name} must exactly index all {record_type} records")
    return errors


def reference_values(record: Record, reference_field: str) -> list[Any]:
    """The ids a reference field holds; ``changes[].record_id`` reads that key of each listed object."""
    name, _, key = reference_field.partition("[].")
    value = getattr(record, name, None)
    values = value if isinstance(value, list) else [value]
    if key:
        held = [item.get(key) for item in values if isinstance(item, dict)]
        # A key may hold one id (changes[].record_id) or a list (groups[].member_ids).
        return [rid for item in held for rid in (item if isinstance(item, list) else [item]) if isinstance(rid, str)]
    return values


# Ids held inside a record's list of objects, read with reference_values
# wherever references are followed (privacy, bundles, search).
NESTED_REFERENCES = ("changes[].record_id", "groups[].member_ids", "links[].evidence_ids")


GRADE_KEY = r"[a-z0-9][a-z0-9_-]*"
CHANGE_KEYS = {"record_id", "before", "after", "before_estimate", "after_estimate", "note", "significance"}
GROUP_KEYS = {"id", "title", "member_ids", "note"}
LINK_KEYS = {"from", "to", "status", "note", "evidence_ids", "reported_distance", "compared_markers"}


def grade_errors(case: ResearchCase, grades: dict[str, dict[str, Any]]) -> list[str]:
    """Each record's grade must be one the project defines, counted as its confidence."""
    errors = []
    for record in (record for records in case.record_sets.values() for record in records):
        grade = getattr(record, "grade", None)
        if grade is None:
            continue
        if grade not in grades:
            errors.append(f"{record.id}.grade is not defined under [grades] in genealogy.toml: {grade}")
        elif str(record.confidence) != grades[grade]["confidence"]:
            errors.append(f"{record.id}.confidence must be {grades[grade]['confidence']} for grade {grade}")
    # A finding's change names a value this project knows, and the latest
    # change to a record (by recorded_on; undated first, ties to the one
    # recorded last) must leave it where it now stands.
    assessed = {record.id: record for kind in ("Relationship", "Claim") for record in case.records(kind)}
    latest: dict[str, tuple[str, Finding, int, dict[str, Any]]] = {}
    for finding in case.records(Finding):
        for index, change in enumerate(getattr(finding, "changes", None) or []):
            if not isinstance(change, dict):
                continue
            for side in ("before", "after"):
                value = change.get(side)
                if isinstance(value, str) and value not in grades and value not in tuple(Confidence):
                    errors.append(f"{finding.id}.changes[{index}].{side} is neither a confidence value nor a grade defined under [grades]: {value}")
            rid = change.get("record_id")
            if (isinstance(rid, str) and isinstance(assessed.get(rid), Claim)
                    and any(change.get(key) is not None for key in ("before_estimate", "after_estimate"))):
                errors.append(f"{finding.id}.changes[{index}] can record estimates only for a relationship")
            when = finding.recorded_on if isinstance(finding.recorded_on, str) else ""
            if isinstance(rid, str) and rid in assessed and (rid not in latest or when >= latest[rid][0]):
                latest[rid] = (when, finding, index, change)
    for study in case.records("Study"):
        for index, link in enumerate(getattr(study, "links", None) or []):
            status = link.get("status") if isinstance(link, dict) else None
            if isinstance(status, str) and status not in grades and status not in tuple(Confidence):
                errors.append(f"{study.id}.links[{index}].status is neither a confidence value nor a grade defined under [grades]: {status}")
    for rid, (_, finding, index, change) in latest.items():
        current = assessed[rid].grade or str(assessed[rid].confidence)
        if change.get("after") != current:
            errors.append(f"{finding.id}.changes[{index}].after is {change.get('after')}, but {rid} is now {current}; "
                          "the latest change to a record must end at its current grade or confidence")
        estimate = getattr(assessed[rid], "estimate", None)
        if estimate is not None and change.get("after_estimate") not in (None, estimate):
            errors.append(f"{finding.id}.changes[{index}].after_estimate must agree with the current estimate for {rid}")
    return errors


def _iso_date(value: str) -> bool:
    match = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", value)
    if not match:
        return False
    try:
        date(int(match[1]), int(match[2] or 1), int(match[3] or 1))
    except ValueError:
        return False
    return True


def _string(value: Any, *, optional: bool = False) -> bool:
    return (optional and value is None) or isinstance(value, str)


def _string_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _validate_external_ids(record: Record) -> list[str]:
    values = getattr(record, "external_ids", None)
    if values is None:
        return []
    if not isinstance(values, list) or not all(isinstance(item, ExternalIdentifier) for item in values):
        return [f"{record.id}.external_ids must contain ExternalIdentifier values"]
    errors: list[str] = []
    for item in values:
        if not _string(item.system) or not item.system or not _string(item.value) or not item.value:
            errors.append(f"{record.id}.external_ids require non-empty system and value")
        if not _string(item.url, optional=True) or type(item.verified) is not bool:
            errors.append(f"{record.id}.external_ids contain invalid url or verified fields")
    return errors


def _validate_record_fields(record: Record) -> list[str]:
    """Check direct-construction values as strictly as JSON rehydration."""
    errors = _validate_external_ids(record)
    string_fields = {
        "Place": ("name",),
        "Event": ("kind",),
        "Relationship": ("subject_id", "object_id", "kind"),
        "Source": ("title", "source_type"),
        "SourceRecord": ("source_id", "title"),
        "Citation": ("source_id",),
        "Claim": ("subject_id", "predicate", "value"),
        "Evidence": ("claim_id", "citation_id", "assessment"),
        "Hypothesis": ("statement", "status"),
        "ResearchQuestion": ("question", "priority", "status"),
        "Finding": ("conclusion", "status"),
        "Study": ("title", "status"),
        "Search": ("search", "result"),
        "ImportProvenance": ("adapter",),
    }
    for field_name in string_fields.get(type(record).__name__, ()):
        if not _string(getattr(record, field_name, None)) or not getattr(record, field_name):
            errors.append(f"{record.id}.{field_name} must be a non-empty string")
    optional_strings = (
        "parent_id", "date", "place_id", "description", "notes", "repository", "url", "category",
        "access_note", "licence", "locator", "record_title", "record_date", "quotation", "transcription", "accessed_on",
        "rationale", "start_date", "end_date", "summary", "body", "conclusion", "pedigree", "tree_status",
        "author", "publication", "limitations", "abstract", "resolves", "next_record", "limitation",
    )
    for field_name in optional_strings:
        if hasattr(record, field_name) and not _string(getattr(record, field_name), optional=True):
            errors.append(f"{record.id}.{field_name} must be a string or null")
    if isinstance(record, Search) and record.outcome is not None and record.outcome not in SEARCH_OUTCOMES:
        errors.append(f"{record.id}.outcome must be one of {', '.join(SEARCH_OUTCOMES)} or null")
    if isinstance(record, (Finding, Study)) and record.kind is not None and not (_string(record.kind) and record.kind.strip()):
        errors.append(f"{record.id}.kind must be a non-empty string or null")
    grade = getattr(record, "grade", None)
    if grade is not None and not (_string(grade) and re.fullmatch(GRADE_KEY, grade)):
        errors.append(f"{record.id}.grade must be a grade key (lower-case letters, digits, '_' or '-') or null")
    list_fields = (
        "event_ids", "participant_ids", "non_principal_ids", "claim_ids", "citation_ids", "related_ids",
        "evidence_ids", "entity_ids", "former_ids",
    )
    for field_name in list_fields:
        if hasattr(record, field_name) and not _string_list(getattr(record, field_name)):
            errors.append(f"{record.id}.{field_name} must be a list of non-empty ids")
    if (isinstance(record, Event) and _string_list(record.non_principal_ids) and _string_list(record.participant_ids)
            and not set(record.non_principal_ids).issubset(record.participant_ids)):
        errors.append(f"{record.id}.non_principal_ids must be participants in the same event")
    if isinstance(record, Event) and record.place_wording is not None and not isinstance(record.place_wording, str):
        errors.append(f"{record.id}.place_wording must be a string")
    confidence = getattr(record, "confidence", None)
    if confidence is not None and not isinstance(confidence, Confidence):
        errors.append(f"{record.id}.confidence must be a recognised value")
    if isinstance(record, Claim) and not isinstance(record.status, ClaimStatus):
        errors.append(f"{record.id}.status must be a recognised claim status")
    if isinstance(record, Claim) and record.vital_status is not None:
        if (not record.event_id or record.predicate not in ("birth", "death")
                or not isinstance(record.vital_status, str) or not record.vital_status.strip()):
            errors.append(f"{record.id}.vital_status requires a birth or death event and a non-empty label")
    if isinstance(record, Evidence) and type(record.supports) is not bool:
        errors.append(f"{record.id}.supports must be a boolean")
    if isinstance(record, Person):
        if not isinstance(record.names, list) or not all(isinstance(item, Name) for item in record.names):
            errors.append(f"{record.id}.names must contain Name values")
        else:
            for name in record.names:
                if not isinstance(name.value, str) or not name.value:
                    errors.append(f"{record.id}.names require a non-empty value")
                if not isinstance(name.confidence, Confidence):
                    errors.append(f"{record.id}.names require recognised confidence")
    for field_name in ("recorded_on", "updated_on", "searched_on"):
        value = getattr(record, field_name, None)
        if value is not None and not (isinstance(value, str) and _iso_date(value)):
            errors.append(f"{record.id}.{field_name} must be an ISO date (YYYY, YYYY-MM or YYYY-MM-DD)")
    estimate = getattr(record, "estimate", None)
    if estimate is not None and not (type(estimate) is int and 1 <= estimate <= 99):
        errors.append(f"{record.id}.estimate must be a whole percentage from 1 to 99")
    if isinstance(record, Place) and record.public_boundary is not None:
        if error := boundary_error(record.public_boundary):
            errors.append(f"{record.id} {error}")
        if record.latitude is None or record.longitude is None:
            errors.append(f"{record.id} needs a marker for its public boundary")
    if isinstance(record, Place) and record.precision is not None and record.precision not in PLACE_PRECISIONS:
        errors.append(f"{record.id}.precision must be one of: {', '.join(PLACE_PRECISIONS)}")
    if isinstance(record, Place) and record.region is not None and (not isinstance(record.region, str) or not record.region.strip()):
        errors.append(f"{record.id}.region must be a non-empty string or null")
    if isinstance(record, Citation):
        for field_name, allowed in (("quality", CITATION_QUALITIES), ("information", CITATION_INFORMATION)):
            if getattr(record, field_name) is not None and getattr(record, field_name) not in allowed:
                errors.append(f"{record.id}.{field_name} must be one of: {', '.join(allowed)}, or null")
    if isinstance(record, Finding):
        changes = record.changes
        if not isinstance(changes, list) or not all(isinstance(item, dict) for item in changes):
            errors.append(f"{record.id}.changes must be a list of objects")
        else:
            for index, change in enumerate(changes):
                if set(change) - CHANGE_KEYS:
                    errors.append(f"{record.id}.changes[{index}] has unknown keys: {', '.join(sorted(set(change) - CHANGE_KEYS))}")
                if not (_string(change.get("record_id")) and change["record_id"]):
                    errors.append(f"{record.id}.changes[{index}].record_id must be a non-empty id")
                if not (_string(change.get("after")) and change["after"]):
                    errors.append(f"{record.id}.changes[{index}].after must be a confidence value or grade key")
                for key in ("before", "note"):
                    if not _string(change.get(key), optional=True):
                        errors.append(f"{record.id}.changes[{index}].{key} must be a string or null")
                for key in ("before_estimate", "after_estimate"):
                    estimate = change.get(key)
                    if estimate is not None and (type(estimate) is not int or not 1 <= estimate <= 99):
                        errors.append(f"{record.id}.changes[{index}].{key} must be a whole number from 1 to 99, or null")
                if change.get("before_estimate") is not None and not change.get("before"):
                    errors.append(f"{record.id}.changes[{index}].before_estimate requires an earlier grade")
                # How much the change matters to the project, as a whole number out of 100; the catalogue sorts by it.
                significance = change.get("significance")
                if significance is not None and (type(significance) is not int or not 0 <= significance <= 100):
                    errors.append(f"{record.id}.changes[{index}].significance must be a whole number from 0 to 100, or null")
    if type(record).__name__ == "Study":
        errors.extend(_study_group_errors(record))
    errors.extend(_haplogroup_field_errors(record))
    if isinstance(record, Hypothesis):
        for field_name in ("supports", "objections"):
            points = getattr(record, field_name)
            if not (isinstance(points, list) and all(isinstance(item, str) and item.strip() for item in points)):
                errors.append(f"{record.id}.{field_name} must be a list of non-empty text points")
    if isinstance(record, ImportProvenance):
        if not isinstance(record.observations, list) or not all(isinstance(item, dict) for item in record.observations):
            errors.append(f"{record.id}.observations must be a list of objects")
    return errors


def _haplogroup_field_errors(record: Record) -> list[str]:
    """A DNA branch's name, date and note, and a person's place on a branch."""
    errors: list[str] = []
    if isinstance(record, Haplogroup):
        if not (_string(record.name) and record.name.strip()):
            errors.append(f"{record.id}.name must be a non-empty string")
        for field_name in ("parent_id", "date", "note"):
            if not _string(getattr(record, field_name), optional=True):
                errors.append(f"{record.id}.{field_name} must be a string or null")
    if isinstance(record, Person):
        for field_name in ("haplogroup_id", "haplogroup_note"):
            if not _string(getattr(record, field_name), optional=True):
                errors.append(f"{record.id}.{field_name} must be a string or null")
        if record.haplogroup_note is not None and not record.haplogroup_id:
            errors.append(f"{record.id}.haplogroup_note needs a haplogroup_id: it says how the person is attached to that branch")
    return errors


def _haplogroup_tree_errors(case: ResearchCase) -> list[str]:
    """Each branch descends from at most one branch, and never, through its parents, from itself."""
    listed = case.records(Haplogroup)
    parent = {h.id: h.parent_id for h in (listed if isinstance(listed, list) else []) if isinstance(h, Haplogroup) and isinstance(h.parent_id, str)}
    errors, reported = [], set()
    for start in sorted(parent):
        path, current = [start], parent[start]
        while current in parent and current not in path:
            path.append(current)
            current = parent[current]
        if current in path and current not in reported:
            loop = path[path.index(current):]
            reported.update(loop)
            errors.append(f"{current}.parent_id makes a cycle of branches: {' -> '.join(loop + [current])}")
    return errors


def _study_group_errors(record: Record) -> list[str]:
    """A study's groups, the links between them and its records still to inspect."""
    errors: list[str] = []
    groups, links, next_records = record.groups, record.links, record.next_records
    declared: set[str] = set()
    if not isinstance(groups, list) or not all(isinstance(item, dict) for item in groups):
        errors.append(f"{record.id}.groups must be a list of objects")
        groups = []
    for index, group in enumerate(groups):
        where = f"{record.id}.groups[{index}]"
        if set(group) - GROUP_KEYS:
            errors.append(f"{where} has unknown keys: {', '.join(sorted(set(group) - GROUP_KEYS))}")
        gid = group.get("id")
        if not (_string(gid) and gid):
            errors.append(f"{where}.id must be a non-empty string")
        elif gid in declared:
            errors.append(f"{where}.id repeats group {gid}")
        else:
            declared.add(gid)
        if not (_string(group.get("title")) and group["title"].strip()):
            errors.append(f"{where}.title must be a non-empty string")
        if not _string_list(group.get("member_ids")):
            errors.append(f"{where}.member_ids must be a list of non-empty ids")
        if not _string(group.get("note"), optional=True):
            errors.append(f"{where}.note must be a string or null")
    if not isinstance(links, list) or not all(isinstance(item, dict) for item in links):
        errors.append(f"{record.id}.links must be a list of objects")
        links = []
    for index, link in enumerate(links):
        where = f"{record.id}.links[{index}]"
        if set(link) - LINK_KEYS:
            errors.append(f"{where} has unknown keys: {', '.join(sorted(set(link) - LINK_KEYS))}")
        for end in ("from", "to"):
            if link.get(end) not in declared:
                errors.append(f"{where}.{end} must name a group declared in {record.id}.groups: {link.get(end)!r}")
        if link.get("from") == link.get("to") and link.get("from") in declared:
            errors.append(f"{where} links group {link['from']} to itself")
        if not (_string(link.get("status")) and link["status"]):
            errors.append(f"{where}.status must be a confidence value or grade key")
        if not _string(link.get("note"), optional=True):
            errors.append(f"{where}.note must be a string or null")
        if "reported_distance" in link or "compared_markers" in link:
            if str(record.kind or "").strip().casefold() not in {"dna-str", "dna-matches"}:
                errors.append(f"{where} reports a distance outside a dna-str or dna-matches study")
            for key, minimum in (("reported_distance", 0), ("compared_markers", 1)):
                value = link.get(key)
                if type(value) is not int or not minimum <= value <= 2**53 - 1:
                    errors.append(f"{where}.{key} must be a whole number between {minimum} and {2**53 - 1}")
        if not _string_list(link.get("evidence_ids", [])):
            errors.append(f"{where}.evidence_ids must be a list of non-empty ids")
    if not (isinstance(next_records, list) and all(isinstance(item, str) and item.strip() for item in next_records)):
        errors.append(f"{record.id}.next_records must be a list of non-empty strings")
    return errors


@dataclass(slots=True)
class CaseStore:
    directory: Path | str

    def __post_init__(self) -> None:
        self.directory = Path(self.directory)

    def path_for(self, case_id: str) -> Path:
        if not case_id or Path(case_id).name != case_id:
            raise ValueError("case id must be a simple file name")
        return self.directory / f"{case_id}.json"

    def save(self, case: ResearchCase) -> Path:
        errors = validate_case(case)
        if errors:
            raise ValueError("cannot save invalid research case:\n" + "\n".join(f"- {error}" for error in errors))
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path_for(case.id)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(case.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(path)
        return path

    def load(self, case_id: str) -> ResearchCase:
        return ResearchCase.from_dict(json.loads(self.path_for(case_id).read_text(encoding="utf-8")))

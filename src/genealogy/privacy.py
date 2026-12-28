"""Fail-closed privacy checks for publishing and interchange."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable
from urllib.parse import parse_qsl

from .case import NESTED_REFERENCES, ResearchCase, grade_errors, reference_values, validate_case
from .markup import references
from .models import AccessLevel, LivingStatus, Person, Record, Sensitivity, Source, Study, access_level, is_raw_dna


# Keep the archive record and image reference while discarding a search session.
# Work on record copies before building the search indexes and download manifest.
_ARCHIVE_LINK = re.compile(
    r"""(https?://(?:www\.)?scotlandspeople\.gov\.uk/[^\s?<>"'()\[\]]*)\?([^\s<>"'()\[\]]+)""", re.I
)
_NOTEBOOK_COPY = re.compile(r"""https?://(?:www\.)?checkvist\.com/(?:p|checklists)/[^\s<>"'()\[\]]+""", re.I)
_NOTEBOOK_LABEL = re.compile(r"\[([^\]\n]+)\]\(" + _NOTEBOOK_COPY.pattern + r"\)", re.I)
_REFERENCE_FIELDS = ("title", "publication", "access_note", "locator", "abstract", "quotation", "transcription",
                     "description", "notes", "note", "rationale", "body", "summary", "conclusion", "limitations")


def _stable_reference(match: re.Match) -> str:
    path, query = match.groups()
    raw = query.rstrip(".,;:!")
    params = parse_qsl(raw.replace("&amp;", "&"), keep_blank_values=True)
    if not any(k.lower() == "search_token" for k, _ in params):
        return match[0]
    image = next((v for k, v in params if k.lower() == "image_number" and re.fullmatch("[0-9]+", v)), None)
    punctuation = query[len(raw):]
    return path + (f"?image_number={image}" if image else "") + punctuation


def _public_record(record: Record) -> dict:
    row = record.to_dict()
    for source in (row, *row.get("external_ids", [])):
        url = source.get("url")
        if url:
            source["url"] = None if _NOTEBOOK_COPY.fullmatch(url) else _ARCHIVE_LINK.sub(_stable_reference, url)
    for key in _REFERENCE_FIELDS:
        text = row.get(key)
        if isinstance(text, str) and "://" in text:
            text = _ARCHIVE_LINK.sub(_stable_reference, text)
            text = _NOTEBOOK_LABEL.sub(r"\1", text)
            row[key] = _NOTEBOOK_COPY.sub("notebook link omitted", text)
    return row


class PrivacyViolation(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PrivacyPolicy:
    """Only explicitly public, non-living material can leave a case by default."""

    allow_living: bool = False
    allow_licensed: bool = False
    allow_restricted: bool = False

    def __post_init__(self) -> None:
        for name in ("allow_living", "allow_licensed", "allow_restricted"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be a boolean")

    def permits(self, record: Record) -> bool:
        """Apply access and living rules cumulatively, never as alternatives."""
        sensitivity = access_level(getattr(record, "sensitivity", Sensitivity.PRIVATE))
        if sensitivity is None or sensitivity is AccessLevel.RAW_DNA:
            return False
        access_permitted = (
            sensitivity is AccessLevel.PUBLIC
            or (sensitivity is AccessLevel.RESTRICTED and self.allow_restricted)
            or (sensitivity is AccessLevel.LICENSED and self.allow_licensed)
        )
        if not access_permitted:
            return False
        if isinstance(record, Person) and not (
            type(record.living) is bool and record.living is False
            or isinstance(record.living, LivingStatus) and record.living is LivingStatus.DECEASED
        ):
            return self.allow_living
        return True

    def require(self, record: Record) -> None:
        if not self.permits(record):
            raise PrivacyViolation(f"publication rejected for {record.id}: protected or non-public record")

    def require_source(self, source: Source) -> None:
        if source.sensitivity is Sensitivity.RAW_DNA:
            raise PrivacyViolation("raw DNA is never accepted by the public export boundary")
        self.require(source)

    def filter_public(self, case: ResearchCase, *, grades: dict[str, dict[str, Any]] | None = None) -> dict[str, list[dict]]:
        """Produce an export-safe projection; it never leaks omitted records."""
        errors = validate_case(case)
        if grades is not None:
            errors.extend(grade_errors(case, grades))
        if errors:
            raise PrivacyViolation("cannot export invalid research case:\n" + "\n".join(f"- {error}" for error in errors))
        self.reject_raw_dna(record for records in case.record_sets.values() for record in records)
        allowed_ids = {record.id for records in case.record_sets.values() for record in records
                       if self.permits(record)}
        # A relationship, claim or evidence would disclose a protected record by
        # implication, even when its own access level says public.
        def dependencies(record: Record) -> set[str]:
            values: set[str] = set()
            for field in (
                "subject_id", "object_id", "source_id", "citation_id", "claim_id",
                "place_id", "parent_id", "event_id",
            ):
                value = getattr(record, field, None)
                if value:
                    values.add(value)
            for field in (
                "citation_ids", "claim_ids", "participant_ids", "non_principal_ids", "event_ids",
                "related_ids", "evidence_ids",
            ):
                values.update(value for value in getattr(record, field, []) if value)
            # A finding that regraded a withheld link or claim is withheld with
            # it, as is a study grouping a withheld person or citing withheld evidence.
            values.update(rid for nested in NESTED_REFERENCES for rid in reference_values(record, nested))
            if isinstance(record, Study):
                # A study naming a withheld record in its prose is withheld too.
                for text in (record.summary, record.rationale, record.body, record.conclusion):
                    values.update(references(text))
            return values
        # Remove dependent records to a fixed point.  This prevents an otherwise
        # public evidence record from exposing the id of a claim removed because
        # it concerned a protected person or source.
        visible_ids = set(allowed_ids)
        while True:
            next_ids = {
                record.id
                for records in case.record_sets.values()
                for record in records
                if record.id in visible_ids and dependencies(record).issubset(visible_ids)
            }
            if next_ids == visible_ids:
                break
            visible_ids = next_ids
        result: dict[str, list[dict]] = {}
        for kind, records in case.record_sets.items():
            allowed = [
                _public_record(record)
                for record in records
                if record.id in visible_ids and self.permits(record)
            ]
            if allowed:
                result[kind] = allowed
        # A person stays public when their DNA branch is withheld; only their
        # place on it is dropped, so the branch's id and the note never leave.
        for row in result.get("Person", []):
            if row.get("haplogroup_id") and row["haplogroup_id"] not in visible_ids:
                row["haplogroup_id"] = row["haplogroup_note"] = None
        return result

    def reject_raw_dna(self, records: Iterable[Record]) -> None:
        for record in records:
            if is_raw_dna(record):
                raise PrivacyViolation("raw DNA material cannot be imported into a case")

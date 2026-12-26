"""Turn explicitly selected, sourced public review edits into a proposal for inspection."""

from __future__ import annotations

import json

from ..dates import machine_date
from ..exports import project_for_public_export
from ..review import COLLECTION, FIELDS, conflicts, context
from . import proposals
from .errors import ConstraintError
from .projection import public_case
from .services import Research


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise ConstraintError(f"review needs a non-empty {label} of at most 4000 characters")
    return value.strip()


def _event_changes(row, record, values, places, review):
    if "place_id" in values and (values["place_id"] not in places or row["place_id"] != record.get("place_id")):
        raise ConstraintError("the change must use public places")
    if "date_start" not in values:
        return
    date = values["date_start"]
    if machine_date(date) != date:
        raise ConstraintError("use a valid YYYY, YYYY-MM or YYYY-MM-DD date")
    extra = json.loads(row.get("extra_json") or "{}")
    if row["date_end"] or row["calendar"] or extra.get("date_precision") or row["date_kind"] != "exact":
        raise ConstraintError("review this event's date precision or calendar in the research project")
    # Retain the original transcription alongside the corrected interpretation.
    values["date_basis"] = review["rationale"] + "\n" + review["source"]


def prepare(project, decisions):
    """Read the public view and bind edits to revisions in the same snapshot."""
    if not isinstance(decisions, list) or not all(isinstance(item, dict) for item in decisions):
        raise ConstraintError("expected a list of staged decisions")
    selected = [item for item in decisions if item.get("confirmed") is True]
    if not selected:
        raise ConstraintError("no field changes selected for a proposal")
    store = project.store
    research = Research(store)
    store.conn.execute("BEGIN")
    try:
        case, _ = public_case(project)
        public = project_for_public_export(case, project.config)
        targets = {(table, row["id"]): row for table, key in COLLECTION.items() for row in public[key]}
        issues = conflicts(public, project.config.grades)
        places = {place["id"] for place in public["places"]}
        operations = []
        for item in selected:
            basis = item.get("review_context")
            table = basis.get("type") if isinstance(basis, dict) else None
            rid = _text(item.get("record_id"), "record ID")
            record = targets.pop((table, rid), None) if isinstance(table, str) else None
            issue = issues.get(rid)
            if not record or (table == "event" and not issue) or basis != context(table, record, issue):
                raise ConstraintError(f"review of {rid!r} is stale, repeated or unavailable in this public project")
            changes = item.get("changes")
            if not isinstance(changes, dict) or not changes or set(changes) - set(FIELDS[table]):
                raise ConstraintError(f"invalid field changes for {rid!r}")
            review = {k: _text(item.get(k), k) for k in ("summary", "source", "rationale", "confidence")}
            level = review["confidence"].lower()
            if level == "unassessed":
                level = "unknown"
            if level not in {"documented", "probable", "possible", "disproved", "unknown"}:
                raise ConstraintError("unrecognised confidence")
            review["version"] = basis["version"]
            if item.get("next"):
                review["next"] = _text(item["next"], "next check")
            values = {FIELDS[table][key]: _text(value, key) for key, value in changes.items()}
            if any(changes[key].strip() == basis["fields"][key] for key in changes):
                raise ConstraintError(f"unchanged field in the review of {rid!r}")
            if table == "relationship":
                confidence = values["confidence"]
                if confidence != level:
                    raise ConstraintError("proposed confidence and decision disagree")
                current = research.current_assessment(rid) or {}
                # A new assessment has its own reason and date. Do not carry over
                # an old estimate, project grade or publication date as new evidence.
                values.update(status=confidence, reasoning=review["rationale"] + "\n" + review["source"])
                for key in ("working_selection", "research_status", "attachment_status"):
                    if current.get(key) is not None:
                        values[key] = current[key]
                op = {"op": "assess", "claim": rid, "expected_revision": current.get("current_revision", 0)}
            else:
                current = store.get(table, rid)
                if table == "event":
                    _event_changes(current, record, values, places, review)
                op = {"op": "update", "table": table, "id": rid, "expected_revision": current["revision"]}
            operations.append({**op, "set": values, "review": review})
    finally:
        store.conn.rollback()
    return proposals.load({"format": proposals.FORMAT, "format_version": 1, "title": "Public reader review",
                           "operations": operations})

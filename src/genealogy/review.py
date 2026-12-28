"""Public context for the review queue and its offline proposal exchange."""

from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json

from .dates import machine_date


# Keys are the names reviewers encounter in the public project. Only these
# fields can become edits. Access controls and private notes have no mapping.
FIELDS = {
    "event": {"date": "date_start", "place_id": "place_id"},
    "question": {"question": "question", "resolves": "resolves", "next_record": "next_action"},
    "finding": {"conclusion": "statement", "limitations": "limitations"},
    "hypothesis": {"statement": "statement"},
    "study": {"title": "title", "summary": "summary"},
    "relationship": {"confidence": "confidence"},
}
COLLECTION = {
    "event": "events", "question": "questions", "finding": "findings", "hypothesis": "hypotheses",
    "study": "studies", "relationship": "relationships",
}


def context(table, record, conflict=None):
    """Fingerprint the whole *published* item, even if the preview was shortened."""
    value = json.dumps([record, conflict] if conflict else record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fields = {key: record.get(key) or "" for key in FIELDS[table]}
    if table == "event":
        keys = ["kind", "date_precision", "description", "participant_ids"]
    elif table == "relationship":
        keys = ["subject_id", "object_id", "kind", "pedigree", "tree_status", "grade", "estimate", "rationale"]
    else:
        keys = ["related_ids", "status"]
    original = {k: record[k] for k in keys if record.get(k)}
    return {"type": table, "version": sha256(value.encode()).hexdigest(),
            "fields": fields, "original": original}


def conflicts(project, grades):
    """Index one explicit public counterexample per record. Do not infer roles from sex,
    count witnesses as principals or treat an approximate date as an exact one."""
    result = {}
    events = {e["id"]: e for e in project["events"] if e["kind"] in {"birth", "death"}}
    participating = defaultdict(list)
    for eid, event in events.items():
        for pid in event.get("participant_ids", []):
            participating[pid].append(eid)
    for person in project["people"]:
        dates = []
        for eid in dict.fromkeys([*person.get("event_ids", []), *participating.get(person["id"], [])]):
            event = events.get(eid)
            if not event or person["id"] in event.get("non_principal_ids", []):
                continue
            if event.get("date_precision") not in {"year", "month", "day", "exact"}:
                continue
            date = machine_date(event.get("date"), event["date_precision"])
            if date:
                dates.append((date, event))
        for (first, a), (last, b) in combinations(sorted(dates, key=lambda v: v[0]), 2):
            if last.startswith(first):  # e.g. 1822 and 1822-01 can both be true
                continue
            if a["kind"] == b["kind"]:
                reason = f'Two different {a["kind"]} dates are recorded.'
            elif a["kind"] == "death":
                reason = "The recorded death precedes the recorded birth."
            else:
                continue
            for row, other in ((a, b), (b, a)):
                result.setdefault(row["id"], (person["id"], other, reason))
    roles = defaultdict(lambda: defaultdict(list))
    for row in project["relationships"]:
        kind = row["kind"].casefold()
        grade = grades.get(row.get("grade"), {}).get("confidence")
        if kind in {"father", "mother"} and "disproved" not in (grade, row.get("confidence")):
            roles[row["subject_id"], row["object_id"]][kind].append(row)
    for (child, _), pair in roles.items():
        if len(pair) == 2:
            for kind, other in (("father", "mother"), ("mother", "father")):
                for row in pair[kind]:
                    result[row["id"]] = (child, pair[other][0], "The same person is recorded as both father and mother.")
    return result

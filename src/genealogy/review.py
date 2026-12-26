"""Public context for the review queue and its offline proposal exchange."""

from hashlib import sha256
import json


# Keys are the names reviewers encounter in the public project. Only these
# fields can become edits. Access controls and private notes have no mapping.
FIELDS = {
    "question": {"question": "question", "resolves": "resolves", "next_record": "next_action"},
    "finding": {"conclusion": "statement", "limitations": "limitations"},
    "hypothesis": {"statement": "statement"},
    "study": {"title": "title", "summary": "summary"},
    "relationship": {"confidence": "confidence"},
}
COLLECTION = {
    "question": "questions", "finding": "findings", "hypothesis": "hypotheses",
    "study": "studies", "relationship": "relationships",
}


def context(table, record):
    """Fingerprint the whole *published* item, even if the preview was shortened."""
    value = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fields = {key: record.get(key) or "" for key in FIELDS[table]}
    if table == "relationship":
        keys = ["subject_id", "object_id", "kind", "pedigree", "tree_status", "grade", "estimate", "rationale"]
    else:
        keys = ["related_ids", "status"]
    original = {k: record[k] for k in keys if record.get(k)}
    return {"type": table, "version": sha256(value.encode()).hexdigest(),
            "fields": fields, "original": original}

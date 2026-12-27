"""Individual, one-hop and name lookup views of the public projection."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import re
import unicodedata

from .catalogue import personal_event
from .dates import vital_year
from .labels import OUTSTANDING, relationship_label
from .public_index import encode

DIRECT = ("parents", "spouses", "children", "siblings")
SCHEMA = "data/schema/person.schema.json"
RESOLUTION_INDEX = "data/resolve/index.json"


def name_key(name):
    normalized = unicodedata.normalize("NFKD", name).casefold()
    chars = "".join(c for c in normalized if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", chars))


def lookup_file(name):
    """Use readable keys where possible. Keep paths short, portable and unambiguous."""
    key = name_key(name)
    slug = key.replace(" ", "-")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", slug) or len(slug) > 100:
        slug = "n-" + sha256(key.encode()).hexdigest()
    return "data/resolve/" + slug + ".json"


def schema():
    kinds = {
        "schema_version": "string", "id": "string", "name": "string", "person": "object",
        "canonical_url": "string", "json_url": "string", "network_url": "string",
        "relationships": "object", "vitals": "object", "claims": "array", "evidence": "array",
        "events": "array", "open_questions": "array", "research_leads": "array",
        "research_findings": "array", "relationship_history": "array", "references": "object",
        "source_summary": "object", "location_associations": "array", "potential_parentage": "object",
        "provenance": "object",
    }
    props = {k: {"type": t} for k, t in kinds.items()}
    props["relationships"].update(required=list(DIRECT), properties={
        k: {"type": "array", "items": {"type": "object",
            "required": ["id", "name", "relationship", "status", "url"]}}
        for k in DIRECT
    })
    props["schema_version"]["const"] = "1.0"
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Public research profile",
            "type": "object", "required": list(kinds), "properties": props}


class PublicProfiles:
    """Resolve records once. Never access the store or follow a third-party URL."""

    def __init__(self, reader, parent_kinds, partner_kinds, sibling_kinds, base):
        self.reader = reader
        self.base = base or ""
        self.by_id = {row["id"]: row for key in ("questions", "hypotheses", "findings", "searches")
                      for row in reader.project[key]}
        self.related = defaultdict(lambda: {k: [] for k in DIRECT})
        self.candidates = defaultdict(dict)
        self.summary = {}
        self.networks = {}
        self.lookups = {}
        self.claim_evidence = defaultdict(list)
        for eid, entry in reader.evidence.items():
            self.claim_evidence[entry["claim_id"]].append(eid)
        for rel in reader.rels.values():
            a, b = rel["subject_id"], rel["object_id"]
            if a == b or a not in reader.people or b not in reader.people:
                continue
            kind = rel["kind"].casefold()
            category = ("parents", "children") if kind in parent_kinds else (
                ("spouses", "spouses") if kind in partner_kinds else (
                    ("siblings", "siblings") if kind in sibling_kinds else ("other", "other")
                )
            )
            for pid, other, group in ((a,b,category[0]), (b,a,category[1])):
                url = reader.urls[other]
                self.related[pid].setdefault(group, []).append({
                    "id": other, "name": reader.label(other), "relationship": group,
                    "kind": rel["kind"], "relationship_id": rel["id"],
                    "subject_id": a, "object_id": b,
                    "status": reader.config.grades.get(rel.get("grade"), {}).get("confidence") or rel["confidence"],
                    "status_label": relationship_label(rel, reader.config.grades),
                    "tree_status": rel.get("tree_status"), "basis": rel.get("rationale"),
                    "claim_ids": rel.get("claim_ids", []), "url": url, "assessment_url": reader.urls[rel["id"]],
                    "json_url": url.removesuffix(".html") + ".json",
                    "network_url": url.removesuffix(".html") + ".network.json",
                })
        for pid, person in reader.people.items():
            for label in [reader.label(pid), *(n["value"] for n in person.get("names", []) if n.get("value"))]:
                if name_key(label):
                    self.candidates[lookup_file(label)].setdefault(pid, label)

    def write(self, pid, groups, legacy):
        reader, files = self.reader, self.reader.files
        person, url = reader.people[pid], reader.urls[pid]
        stem = url.removesuffix(".html")
        name = reader.label(pid)
        relations = self.related[pid]
        events = [personal_event(reader.events[e], pid) for e in groups.get("events", [])]
        vitals = {}
        for key, aliases in (("birth", ("birth", "baptism", "christening")), ("death", ("death", "burial"))):
            event = next((e for kind in aliases for e in events if e["kind"].casefold() == kind), None)
            if event:
                vitals[key] = {"event_id": event["id"], "kind": event["kind"], "date": event.get("date"),
                               "place_id": event.get("place_id"), "url": reader.urls[event["id"]]}
        identity = {
            "id": pid, "name": name, "html_url": url, "json_url": stem + ".json", "network_url": stem + ".network.json",
        }
        edges = [row for group in relations.values() for row in group]
        files[identity["network_url"]] = encode({
            "schema_version": "1.0", "person": identity, "depth": 1, "relationships": edges,
        })
        self.networks[pid] = identity["network_url"]
        entry = {**identity, "alternate_ids": person.get("former_ids", []),
                 "external_ids": person.get("external_ids", []),
                 "birth_year": vital_year(vitals.get("birth", {}).get("date")),
                 "death_year": vital_year(vitals.get("death", {}).get("date")),
                 "locations": sorted(reader.event_places[pid]),
                 "resolve_url": lookup_file(name) if name_key(name) else None}
        for field, group in zip(("parent", "spouse", "child", "sibling"), DIRECT):
            relatives = {row["id"]: row["name"] for row in relations[group] if row["status"] != "disproved"}
            entry[field + "_ids"] = list(relatives)
            entry[field + "_names"] = list(relatives.values())
        self.summary[pid] = entry

        def research(kind):
            return [self.by_id[key] for key in groups.get(kind, [])]

        claim_ids = list(dict.fromkeys([*groups.get("claims", []),
                                       *(cid for r in edges for cid in r["claim_ids"] if cid in reader.claims)]))
        evidence_ids = list(dict.fromkeys(e for c in claim_ids for e in self.claim_evidence[c]))
        citations = [reader.citations[c] for c in groups.get("citations", [])]
        links = {e["relationship_id"] for e in edges}
        findings = research("findings")
        history = [{"finding_id": f["id"], "date": f.get("recorded_on"), **change}
                   for f in findings for change in f.get("changes", []) if change["record_id"] in links]
        dossier = {
            "schema_version": "1.0", **entry, **legacy, "canonical_url": self.base + url,
            "vitals": vitals, "events": events,
            "location_associations": [reader.places[p] for p in entry["locations"]],
            "relationships": relations, "relationship_history": history,
            "claims": [{**reader.claims[c], "evidence_ids": self.claim_evidence[c]} for c in claim_ids],
            "evidence": [reader.evidence[e] for e in evidence_ids],
            "open_questions": [q for q in research("questions") if (q.get("status") or "open").casefold() in OUTSTANDING],
            "research_leads": research("hypotheses"), "research_findings": findings,
            "potential_parentage": {"links": [e for e in relations["parents"]
                                              if e["status"] not in ("documented", "disproved")]},
            "source_summary": {"citation_ids": [c["id"] for c in citations],
                               "source_ids": sorted({c["source_id"] for c in citations})},
            "provenance": {"research": reader.config.name, "evidence_guide": "evidence.html",
                           "scope": "Public projection. Treat alternative parents as leads. Review the link assessments."},
        }
        files[identity["json_url"]] = encode(dossier)
        reader.dossier_paths[pid] = identity["json_url"]
        return identity

    def finish(self):
        files = self.reader.files
        lookup = []
        for path, members in sorted(self.candidates.items()):
            candidates = []
            for pid, label in members.items():
                entry = self.summary[pid]
                primary = name_key(entry["name"]) == name_key(label)
                candidates.append({**entry, "score": 2 if primary else 1,
                                   "match_reasons": ["Primary name" if primary else "Other recorded name"]})
            candidates.sort(key=lambda row: (-row["score"], row["birth_year"] or 10000, row["id"]))
            label = next(iter(members.values()))
            files[path] = encode({"schema_version": "1.0", "query": {"name": label},
                                  "candidate_count": len(candidates), "candidates": candidates,
                                  "scoring": "Exact normalized primary name = 2, other recorded name = 1. "
                                             "This orders the list and gives no identity probability."})
            lookup.append({"name": label, "candidate_count": len(candidates), "url": path})
        self.lookups = {item["url"]: item["name"] for item in lookup}
        files[RESOLUTION_INDEX] = encode(sorted(lookup, key=lambda row: name_key(row["name"])))
        files[SCHEMA] = encode(schema())
        files["data/people.json"] = encode(list(self.summary.values()))

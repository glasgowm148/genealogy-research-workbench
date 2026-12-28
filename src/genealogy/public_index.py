"""Portable discovery files built entirely from the reader's public projection."""

from __future__ import annotations

from collections.abc import MutableMapping

from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import re
from typing import TYPE_CHECKING

from . import portable, research_exports
from .dates import year_of

if TYPE_CHECKING:
    from .reader import Reader

INDEX_FILES = {
    **research_exports.FILES,
    "data/schema/person.schema.json": "Validation schema for a public profile",
    "data/resolve/index.json": "Names with candidate counts and lookup URLs",
    "data/people.json": "People with family and location associations",
    "data/people-index.json": "Profile names, public identifiers and dossier links",
    "data/records-index.json": "Citations, sources and public readings",
    "data/families-index.json": "Connected family groups",
    "data/places-index.json": "Places and their recorded events",
    "data/latest-findings-index.json": "Public findings in date order",
    "data/findings-by-subject.json": "Finding IDs grouped by public subject",
    "data/research-queue.json": "Published open and held research",
    "data/people.csv": "Public people",
    "data/records.csv": "Cited records",
    "data/source-review.csv": "Citation review with claim assessments and limitations",
    "data/person-links.json": "Relationship links to evidence and immediate family networks",
    "data/profile-evidence.json": "Citations and assessments by public person",
    "data/profile-suggestions.json": "Authored profile drafts with sources and duplicate checks",
    "data/published-readings.json": "Published copies with citation text and assessments",
    "data/reading-targets.json": "People and supporting references for each published file",
    "data/research-queue-match-audit.json": "External profile links and shared identifiers",
    "map/data/early-bearers.json": "Dated mentions with recorded locations",
    "data/source-gaps.csv": "Citations without a linked public copy",
}
TEXT_FILES = {path + ".txt": scope + " (plain text)" for path, scope in INDEX_FILES.items() if path.endswith(".csv")}
OPTIONAL_FILES = {
    "map/data/ydna-timeline.json": "Reported dates and documentary placements by branch",
    "ydna/lines.json": "Paternal lines, interpreted studies and recorded fathers",
}
DISCOVERY = {
    "health.json", "llms.txt", "robots.txt", "data/manifest.json", *INDEX_FILES, *TEXT_FILES, *OPTIONAL_FILES,
}
BULK = {
    "data/site.json": "Full public research data",
    "data/site.csv": "Public records by entity type",
    "data/source-records.json": "Uncited source records and their catalogue links",
    "data/places.geojson": "Places with supplied coordinates",
    "data/public-tree.ged": "Public tree, GEDCOM 5.5.1",
    **dict.fromkeys((portable.STANDALONE, portable.ALTERNATE), "Interactive family atlas, self-contained HTML"),
    "data/dna-branches.csv": "Public documentary placements",
    "data/chunks.json": "Collection chunk directory",
    **INDEX_FILES,
    **TEXT_FILES,
    **OPTIONAL_FILES,
}


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def csv_table(rows: list[dict], columns: tuple[str, ...]) -> str:
    def cell(value):
        if isinstance(value, list):
            value = " | ".join(str(part) for part in value)
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    result = io.StringIO(newline="")
    writer = csv.writer(result)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(cell(row.get(key)) for key in columns)
    return result.getvalue()


def review_records(reader: Reader, records: list[dict], outputs: MutableMapping[str, str]) -> None:
    """Preserve evidence direction per claim, including citations awaiting assessment."""
    rows = []
    by_person = defaultdict(list)
    for record in records:
        cid = record["id"]
        claim_ids = reader.cited_by[cid]
        assessments = reader.assessments[cid]
        assessed = {e["claim_id"] for e in assessments}
        for pid in record["people"]:
            by_person[pid].append({
                "citation_id": cid,
                "url": record["url"],
                "claim_ids": claim_ids,
                "evidence_ids": [e["id"] for e in assessments],
                "finding_ids": reader.findings[cid],
            })
        # A source reading may support one assertion and contradict another.
        # Explicitly include unassessed claims even on a partly assessed record.
        links = [(e["claim_id"], e) for e in assessments]
        links.extend((key, {}) for key in claim_ids if key not in assessed)
        for claim_id, evidence in links or [(None, {})]:
            claim = reader.claims.get(claim_id, {})
            rows.append({
                **record,
                "claim_id": claim_id, "subject_id": claim.get("subject_id"), "status": claim.get("status"),
                "evidence_id": evidence.get("id"), "grade": evidence.get("grade"),
                "confidence": evidence.get("confidence"), "assessment": evidence.get("assessment"),
                "limitation": evidence.get("limitation"),
                "direction": ("supports" if evidence.get("supports", True) else "contrary") if evidence else "unassessed",
            })
    outputs["data/source-review.csv"] = csv_table(rows, (
        "id", "title", "people", "record_date", "record_place", "source_id", "source", "type", "repository",
        "locator", "quality", "information", "claim_id", "subject_id", "status", "evidence_id", "direction",
        "grade", "confidence", "assessment", "limitation", "copies", "url",
    ))
    outputs["data/profile-evidence.json"] = encode({"schema_version": "1.0", "people": by_person})


def reading_indexes(reader: Reader, records: list[dict], outputs: MutableMapping[str, str]) -> None:
    """A file can illustrate several readings and a reading can span several files."""
    rows = []
    targets = defaultdict(list)
    for record in records:
        if not record["copies"]:
            continue
        cid = record["id"]
        citation = reader.citations[cid]
        assessments = reader.assessments[cid]
        rows.append({
            **record,
            **{k: citation.get(k) for k in ("transcription", "quotation", "abstract")},
            "assessments": [{k: a.get(k) for k in (
                "id", "claim_id", "supports", "grade", "confidence", "assessment", "limitation"
            )} for a in assessments],
            "finding_ids": reader.findings[cid],
        })
        for url in dict.fromkeys(record["copies"]):
            targets[url].append({
                "citation_id": cid, "url": record["url"], "record_type": record["type"],
                "title": record["title"], "people": record["people"],
                "evidence_ids": [a["id"] for a in assessments],
            })
    if rows:
        scope = "People are associated with the reading. Check each assessment before identifying a person."
        outputs["data/published-readings.json"] = encode({"schema_version": 1, "scope": scope, "rows": rows})
        outputs["data/reading-targets.json"] = encode({"schema_version": 1, "scope": scope, "targets": targets})


def profile_suggestions(reader: Reader, records: list[dict], outputs: MutableMapping[str, str]) -> None:
    """Keep the queue's eligibility rules and the author's wording in the downloadable drafts."""
    from .research_pages import proposal_fields

    if not reader.proposals:
        return
    citations = {r["id"]: r for r in records}
    people = []
    for sid, (pid, checks) in reader.proposals.items():
        study = reader.studies[sid]
        sources = [citations[rid] for rid in study["related_ids"] if rid in citations]
        people.append({
            "id": pid, "name": reader.label(pid), "url": reader.urls[pid],
            "study_id": sid, "review_url": reader.queue_paths[sid],
            "minimum_fields": "\n".join(f"{k} · {v}" for k, v in proposal_fields(reader, pid)),
            **{key: item["text"] for key, item in reader.proposal_formats.get(sid, {}).items()},
            **{k: study.get(k) for k in ("title", "summary", "body", "conclusion", "updated_on")},
            "duplicate_check": [{k: s.get(k) for k in (
                "search", "result", "limitation", "searched_on", "outcome"
            )} for s in checks],
            "sources": [{k: r[k] for k in ("id", "title", "source", "locator", "url")} for r in sources],
        })
    outputs["data/profile-suggestions.json"] = encode({"schema_version": 1, "people": people})


def map_indexes(reader: Reader, outputs: MutableMapping[str, str]) -> None:
    mentions = []
    for entry, place, date in sorted(reader.dated_mentions, key=lambda item: (item[0].year, item[0].title.casefold())):
        place = place or {}
        mentions.append({
            "anchor": entry.url, "name": entry.title, "date": date, "year": entry.year,
            "place": place.get("name"), "latitude": place.get("latitude"), "longitude": place.get("longitude"),
            "precision": place.get("precision"), "context": entry.detail, "assessment": entry.tags["mode"],
            "kind": entry.tags["type"],
        })
    outputs["map/data/early-bearers.json"] = encode(mentions)
    if reader.branch_model:
        # Only unambiguous, explicitly written geographic context supplies a map position.
        def position(branch):
            points = branch["anchors"]
            single = points[0] if len(points) == 1 else {}
            return {key: single.get(key) for key in ("place", "latitude", "longitude", "precision")}

        outputs["map/data/ydna-timeline.json"] = encode([{
            "haplogroup": branch["name"], "date": branch["date"], "title": branch["name"], "url": branch["url"],
            **position(branch), "anchors": branch["anchors"],
            "phase": branch["depth"], "summary": branch["note"], "parent_id": branch["parent"], "id": branch["id"],
            "sources": [{"title": name, "url": url, "note": note} for _, name, url, note, *_ in branch["people"]],
        } for branch in reader.branch_model])


def indexes(
    reader: Reader, cohorts: list[list], finding_subjects: dict, outputs: MutableMapping[str, str]
) -> dict[str, list[dict]]:
    """Keep stable record IDs and site-root-relative links across related indexes."""
    people = []
    for pid, name, url, year, given, surname, sex, born, died, _ in cohorts:
        person = reader.people[pid]
        people.append(
            {
                **reader.profile_summaries[pid],
                "id": pid,
                "name": name,
                "given": given,
                "surname": surname,
                "sex": sex,
                "birth_year": year,
                "birth_region": born,
                "death_region": died,
                "url": url,
                "json_url": reader.dossier_paths[pid],
                "external_ids": person.get("external_ids", []),
            }
        )
    records = []
    for cid, row in reader.citations.items():
        source = reader.sources[row["source_id"]]
        records.append(
            {
                "id": cid,
                "title": row.get("record_title") or reader.label(cid),
                "source_id": row["source_id"],
                "source": source["title"],
                "type": source.get("source_type"),
                "repository": source.get("repository"),
                "locator": row.get("locator"),
                "record_date": row.get("record_date"),
                "record_place": row.get("place_id"),
                "associated_places": reader.record_locations[cid],
                "people": reader.record_people[cid],
                "quality": row.get("quality"),
                "information": row.get("information"),
                "url": reader.references[cid],
                "citation_url": reader.urls[cid],
                "copies": [url for url, _ in reader.copies[cid]],
            }
        )
    members = defaultdict(set)
    years = defaultdict(list)
    for eid, event in reader.events.items():
        place = event.get("place_id")
        if place in reader.places:
            members[place].update(reader.participants[eid])
            if year := year_of(event.get("date")):
                years[place].append(year)
    places = []
    for pid, place in reader.places.items():
        summary = reader.place_records.get(pid, {})
        identified = summary.get("people", [])
        dates = summary.get("years", [])
        surnames = {name["surname"] for person in members[pid].union(identified)
                    for name in reader.people.get(person, {}).get("names", []) if name.get("surname")}
        places.append({
            "id": pid,
            "name": place["name"],
            "region": reader.region(place),
            "url": reader.urls[pid],
            "people": len(members[pid]),
            "records": summary.get("count", 0),
            "record_people": len(identified),
            "record_year_from": dates[0] if dates else None,
            "record_year_to": dates[-1] if dates else None,
            "surnames": sorted(surnames, key=lambda n: (n.casefold(), n)),
            "year_from": min(years[pid], default=None),
            "year_to": max(years[pid], default=None),
        })
    findings = []
    related = defaultdict(list)
    for finding in reader.findings_by_date:
        fid = finding["id"]
        groups = finding_subjects[fid]
        findings.append(
            {**finding, "url": reader.urls[fid], "study_ids": groups["study"], "place_ids": groups["place"]}
        )
        ids = [
            *finding.get("related_ids", []),
            *finding.get("citation_ids", []),
            *finding.get("evidence_ids", []),
            *groups["study"],
            *groups["place"],
            *(c["record_id"] for c in finding.get("changes", [])),
        ]
        for rid in dict.fromkeys(ids):
            if rid in reader.urls:
                related[rid].append(fid)
    outputs["data/findings-by-subject.json"] = encode({"schema_version": "1.0", "subjects": related})
    if reader.pending:
        outputs["data/research-queue.json"] = encode([row.public() for row in reader.pending])
    outputs["data/latest-findings-index.json"] = encode(findings)
    outputs["data/places-index.json"] = encode(places)
    outputs["data/people.csv"] = csv_table(
        people, ("id", "name", "birth_year", "sex", "birth_region", "death_region", "url", "json_url")
    )
    columns = ("id", "title", "type", "source", "repository", "locator", "record_date", "people", "url", "copies")
    outputs["data/records.csv"] = csv_table(records, columns)
    outputs["data/source-gaps.csv"] = csv_table([r for r in records if not r["copies"]], columns)
    review_records(reader, records, outputs)
    reading_indexes(reader, records, outputs)
    profile_suggestions(reader, records, outputs)
    map_indexes(reader, outputs)
    outputs["data/research-queue-match-audit.json"] = encode({"schema_version": "1.0", "rows": reader.match_audit})
    return {"people": people, "records": records, "families": reader.family_index}


def discover(
    outputs: MutableMapping[str, str],
    reader: Reader,
    cohorts: list[list],
    finding_subjects: dict,
    base: str | None,
    generated: str | None,
    *,
    edges: list[list],
    descendants,
) -> None:
    """Describe the exact UTF-8 bytes in this build. Never read a previous publication."""
    if not generated or not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", generated):
        generated = None
    groups = indexes(reader, cohorts, finding_subjects, outputs)
    research_exports.build(reader, outputs, groups, cohorts, edges, descendants, generated, encode, csv_table)

    for path in TEXT_FILES:
        outputs[path] = outputs[path.removesuffix(".txt")]

    def describe(path):
        body = outputs[path].encode("utf-8")
        return {"url": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}

    datasets = []
    for name, rows in groups.items():
        path = f"data/{name}-index.json"
        outputs[path] = encode(rows)
        chunks = []
        for i in range(0, len(rows), 250):
            batch = rows[i : i + 250]
            url = f"data/chunks/{name}-index-{i // 250 + 1}.json"
            outputs[url] = encode(batch)
            chunks.append({**describe(url), "count": len(batch)})
        datasets.append({"name": name, "scope": INDEX_FILES[path], "count": len(rows), "chunks": chunks})
    dates = {}
    for kind, key in (("findings", "recorded_on"), ("studies", "updated_on"), ("searches", "searched_on")):
        candidates = (row.get(key) for row in reader.project[kind])
        dates[kind] = max(
            (d for d in candidates if d and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", d)), default=None
        )
    latest = max(filter(None, dates.values()), default=None)
    bulk = [{**describe(path), "scope": scope} for path, scope in BULK.items() if path in outputs]

    def fingerprint_group(paths):
        digest = hashlib.sha256()
        for path in sorted(paths):
            digest.update((path + "\t" + describe(path)["sha256"] + "\n").encode())
        return {"count": len(paths), "sha256": digest.hexdigest()}

    fingerprint = fingerprint_group(reader.dossier_paths.values())["sha256"]
    networks = fingerprint_group(reader.network_paths.values())
    lookups = fingerprint_group(reader.lookup_paths)
    build_id = hashlib.sha256(encode([datasets, bulk, fingerprint, networks, lookups]).encode()).hexdigest()
    manifest = {
        "schema_version": "1.0",
        "scope": "Public research. Resolve URLs from the root of this site.",
        "latest_research_update": latest,
        "research_date_basis": dates,
        "generated_at": generated,
        "build_id": build_id,
        "datasets": datasets,
        "bulk_exports": bulk,
        "resolved_dossiers": {
            "count": len(reader.dossier_paths),
            "sha256": fingerprint,
            "fingerprint_basis": "Sorted UTF-8 lines of URL, tab, SHA-256 hex digest and newline.",
            "url_template": "people/p-{hash}.json",
            "schema_url": "data/schema/person.schema.json",
            "scope": "Use json_url in the people index.",
        },
        "family_networks": {**networks, "depth": 1, "url_template": "people/p-{hash}.network.json"},
        "name_lookups": {**lookups, "index_url": "data/resolve/index.json"},
    }
    outputs["data/manifest.json"] = encode(manifest)
    outputs["data.html"] = outputs["data.html"].replace("<!--reader-build-->", build_id[:12], 1)
    checks = {
        "living_people_withheld": all(person.get("living") == "deceased" for person in reader.people.values()),
        "person_dossiers_generated": len(reader.dossier_paths) == len(groups["people"]) == len(reader.people),
        "family_networks_generated": len(reader.network_paths) == len(reader.people),
        "record_search_generated": "data/records-index.js" in outputs and "records.html" in outputs,
        "place_pages_generated": all(reader.urls[p].split("#")[0] in outputs for p in reader.places),
    }
    outputs["health.json"] = encode(
        {
            "status": "ok" if all(checks.values()) else "review",
            "generated": generated,
            "build_id": build_id,
            "latest_research_update": latest,
            "checks": checks,
            "counts": {
                **{key: len(rows) for key, rows in groups.items()},
                "places": len(reader.places),
                "sources": len(reader.sources),
                "findings": len(reader.project["findings"]),
            },
            "source_links": {
                "with_linked_copy": sum(bool(row["copies"]) for row in groups["records"]),
                "with_assessment": sum(bool(a) for a in reader.assessments.values()),
            },
            "evidence_quality": Counter(row.get("quality") or "unknown" for row in groups["records"]),
        }
    )
    root = base or ""
    outputs["llms.txt"] = (
        "# Public family research\n\n"
        f"- [Data manifest]({root}data/manifest.json) lists scoped datasets, dates, counts, hashes and chunks.\n"
        f"- [People]({root}data/people-index.json) links to the public dossiers via json_url.\n"
        f"- [Records]({root}data/records-index.json) links to citations and published readings.\n"
        f"- [Evidence guide]({root}evidence.html) explains the recorded grades and competing claims.\n"
        f"- [Project status]({root}health.json) reports checks on this edition.\n\n"
        "Cite the relevant public page. Retain uncertainty, contrary evidence and source limitations. "
        "An absent relationship is unknown. An import alone does not prove a relationship.\n"
    )
    if base:
        outputs["robots.txt"] = f"Sitemap: {base}sitemap.xml\n"

"""Reader-compatible catalogue, map and progress downloads from the public case."""

from __future__ import annotations

from collections import Counter, defaultdict
import re

from . import progress
from .catalogue import personal_event, vital_event
from .dates import vital_year, year_of
from .directories import external_url, script_data

FILES = {
    "data/catalogue-search-index.json": "Searchable people, families, dates, areas and evidence",
    "data/catalogue-search-fast.json": "Compact catalogue with shared strings",
    "data/catalogue-search-advanced.json": "Relative, biography and place search terms",
    "data/people-index.js": "Catalogue index for local scripts",
    "data/catalogue-map-people.json": "People and parental links for mapping",
    "data/catalogue-areas.json": "Recorded places grouped by area and country",
    "data/catalogue-statistics.json": "Catalogue statistics and readable tables",
    "map/data/records.csv": "People, places, life events and cited records",
    "data/research-queue-rows.json": "Readable queue entries with public record keys",
    "data/ancestry-documentary-people.json": "People linked to public citations and readings",
    "data/ancestry-connectivity.json": "Child and parent links with cohort measures",
    "data/ancestry-connectivity-baseline.json": "Earliest retained publication measurements",
    "data/ancestry-progress-dashboard.json": "Progress snapshots and comparable populations",
    "data/ancestry-progress-sections.json": "Readable progress sections",
    "data/ancestry-confidence-method-review.json": "Confidence thresholds and assessment counts",
    "data/ancestry-tree-publication-review.json": "Published tree coverage and open links",
}
SUFFIX = re.compile(r"(?:^|[\s,])(jr|jnr|junior|sr|snr|senior|ii|iii|iv|esq)\.?$", re.I)


def fast(rows):
    """Each row indexes complete JSON field values in one shared dictionary."""
    fields = ("id", "name", "profile_ids", "first_names", "last_names_at_birth", "last_names_current",
              "gender", "birth_year", "death_year", "regions", "clusters", "locations", "descendants", "url")
    dictionary = {}
    compact = []
    for row in rows:
        compact.append([dictionary.setdefault(script_data(row[key]), len(dictionary)) for key in fields])
    return {"schema_version": 1, "fields": fields, "strings": list(dictionary), "rows": compact,
            "encoding": "Use each integer to select a string, then parse that string as one JSON value."}


def catalogue(reader, people, records, families, edges, descendants):
    events, sources, studies = defaultdict(list), defaultdict(list), defaultdict(list)
    by_id = {row["id"]: row for row in people}
    group = {pid: f for f in families for pid in f["people"]}
    roles = defaultdict(lambda: defaultdict(list))
    for child, parent, role, score, label in edges:
        roles[people[child]["id"]][role].append({
            "id": people[parent]["id"], "name": people[parent]["name"], "certainty": label, "score": score,
        })
    for eid, event in reader.events.items():
        for pid in reader.participants[eid]:
            events[pid].append(personal_event(event, pid, reader.vital_reviews))
    for record in records:
        for pid in record["people"]:
            sources[pid].append(record)
    for sid, members in reader.study_people.items():
        for pid in members:
            studies[pid].append(reader.label(sid))

    full, advanced, mapped, areas, documentary = [], [], [], [], []
    for pid, summary in by_id.items():
        row = reader.people[pid]
        names = row.get("names", [])
        surnames = [n["surname"] for n in names if n.get("surname")]
        birth_names = [n["surname"] for n in names if n.get("kind") == "birth" and n.get("surname")]
        current_names = [n["surname"] for n in names if n.get("kind") != "birth" and n.get("surname")]
        suffixes = [m[1] for n in names if (m := SUFFIX.search(n["value"].strip()))]
        life = sorted(events[pid], key=lambda e: (year_of(e.get("date")) or 10000, e["id"]))

        def vital(kind):
            event = vital_event(life, kind, proxies=False) or {}
            place = reader.places.get(event.get("place_id"), {}).get("name") or event.get("place_wording")
            return event.get("date"), place, event.get("vital_status") or event.get("date_precision")

        birth, birthplace, birth_status = vital("birth")
        death, deathplace, death_status = vital("death")
        places = [reader.places[i] for i in summary["locations"] if i in reader.places]
        place_names = [p["name"] for p in places]
        regions = sorted({reader.region(p) for p in places if reader.region(p)})
        area_groups = []
        for place in places:
            parts = [n.strip() for n in place["name"].split(",") if n.strip()]
            area = place["name"] if place.get("precision") in {"county", "district"} else (
                ", ".join(parts[-2:]) if len(parts) >= 3 else None)
            area_groups.append({"country": reader.region(place), "area": area, "place_id": place["id"]})
        profile_ids = [v["value"] for v in summary["external_ids"] if v.get("value")]
        profile_urls = {v["value"]: address for v in summary["external_ids"]
                        if v.get("value") and (address := external_url(v.get("url")))}
        parents = roles[pid]
        core = {
            "id": pid, "name": summary["name"], "profile_ids": profile_ids,
            "birth": birth, "birth_year": vital_year(birth), "death": death, "death_year": vital_year(death),
            "birth_status": birth_status, "death_status": death_status,
            "gender": summary["sex"], "father": parents["father"], "mother": parents["mother"],
            "other_parents": parents["parent"], "url": summary["url"],
        }
        mapped.append(core)
        location = {"id": pid, "birth_location": birthplace, "death_location": deathplace,
                    "locations": place_names, "location_groups": area_groups}
        areas.append(location)
        citations = sources[pid]
        recorded = sorted({reader.places[i]["name"] for r in citations
                           for i in r["associated_places"] if i in reader.places})
        full.append({
            **core, **location, **({"profile_urls": profile_urls} if profile_urls else {}),
            "map_key": pid, "first_names": [n["given"] for n in names if n.get("given")],
            "last_names_at_birth": birth_names or surnames, "last_names_current": current_names or surnames[-1:],
            "suffixes": suffixes, "has_suffix": bool(suffixes), "spouses": summary["spouse_names"],
            "children": summary["child_names"], "cluster": group.get(pid, {}).get("title"), "clusters": studies[pid],
            "family_url": group.get(pid, {}).get("url"), "descendants": descendants(pid),
            "evidence": sorted({r["quality"] or "unknown" for r in citations}),
            "record_types": sorted({r["type"] for r in citations if r["type"]}),
            "recorded_in": recorded, "regions": regions, "date_years": sorted({year for e in life
                                                                             if (year := year_of(e.get("date")))}),
            "missing_father": not parents["father"], "missing_mother": not parents["mother"],
            "missing_vital_location": not birthplace or not deathplace,
            "estimated_location": any(p.get("precision") == "approximate" for p in places),
            "has_profile": bool(profile_ids), "missing_profile": not profile_ids,
            "json_url": summary["json_url"], "network_url": summary["network_url"],
        })
        advanced.append({"id": pid, "_location": place_names, "_siblings": summary["sibling_names"],
                         "_biography": row.get("notes") or "", "_recordLocation": recorded})
        if citations:
            years = [y for c in citations if (y := year_of(c["record_date"]))]
            documentary.append({"id": pid, "name": summary["name"], "gender": summary["sex"],
                                "publication_status": "public", "first_record_year": min(years, default=None),
                                "record_place": recorded, "url": summary["url"], "sources": [r["url"] for r in citations]})
    return full, advanced, mapped, areas, documentary


def map_records(reader, rows, records):
    """One row per participant and event or record location, including missing places."""
    by_id = {row["id"]: row for row in rows}

    def association(ids, place_id, date, title, kind, key, url, note, source=None):
        place = reader.places.get(place_id, {})
        citation = source or {}
        original = reader.sources.get(citation.get("source_id"), {})
        archive_url = external_url(original.get("url"))
        year = year_of(date)
        basis = ("place missing" if not place else "event" if not source else
                 "record" if citation.get("record_place") else "linked event")
        for pid in sorted(ids) or [None]:
            p = by_id.get(pid, {})
            yield {
                "person": p.get("name"), "profile_id": p.get("profile_ids"), "person_id": pid,
                "region": reader.region(place) if place else None, "family_group": p.get("cluster"),
                "subcluster": p.get("clusters"), "evidence": citation.get("quality"),
                "year": year, "date": date, "filter_year": reader.record_years.get(key) if source else year,
                "association": kind, "note": note, "location_basis": basis,
                "location_id": place_id, "record_location": place.get("name"),
                "record_precision": place.get("precision"), "latitude": place.get("latitude"),
                "longitude": place.get("longitude"), "birth_date": p.get("birth"), "death_date": p.get("death"),
                "birth_location": p.get("birth_location"), "death_location": p.get("death_location"),
                "birth_status": p.get("birth_status"), "death_status": p.get("death_status"),
                "gender": p.get("gender"), "record_id": key, "title": title, "url": url,
                "source_title": citation.get("source"), "source_url": archive_url,
                "source_type": citation.get("type"),
                "source_status": "profile event" if not source else "catalogue link" if archive_url else "citation only",
            }

    for key, event in reader.events.items():
        yield from association(reader.participants[key], event.get("place_id"), event.get("date"),
                               reader.label(key), event["kind"], key, reader.urls[key], event.get("description"))
    for record in records:
        for place_id in record["associated_places"] or [None]:
            yield from association(record["people"], place_id, record["record_date"], record["title"], "citation",
                                   record["id"], record["url"], record["locator"], record)


def build(reader, outputs, groups, cohorts, edges, descendants, generated, encode, csv_table):
    people, records = groups["people"], groups["records"]
    index, advanced, mapped, areas, documentary = catalogue(reader, people, records, groups["families"], edges, descendants)
    outputs["data/catalogue-search-index.json"] = encode(index)
    outputs["data/catalogue-search-fast.json"] = encode(fast(index))
    outputs["data/catalogue-search-advanced.json"] = encode(advanced)
    outputs["data/catalogue-map-people.json"] = encode(mapped)
    outputs["data/catalogue-areas.json"] = encode(areas)
    outputs["data/people-index.js"] = "window.GENEALOGY_PEOPLE_INDEX=" + script_data(index) + ";\n"
    outputs["data/catalogue-statistics.json"] = encode({
        "people": len(index), "sex": Counter(r["gender"] or "unknown" for r in index),
        "regions": Counter(k for r in index for k in r["regions"]), "html": reader.pages["statistics.html"],
    })
    outputs["map/data/records.csv"] = csv_table(map_records(reader, index, records), (
        "person", "profile_id", "region", "family_group", "subcluster", "evidence", "year", "filter_year",
        "association", "note", "location_id", "record_location", "record_precision", "location_basis", "latitude",
        "longitude", "supplement_id", "birth_date", "birth_status", "death_date", "death_status", "birth_location",
        "death_location", "gender", "source_title", "source_url", "source_type", "source_status",
        "person_id", "date", "record_id", "title", "url",
    ))
    outputs["data/research-queue-rows.json"] = encode({
        "schema_version": 1, "record_ids": [entry.record_id for entry in reader.pending],
        "html": "".join(entry.render("") for entry in reader.pending),
    })
    outputs["data/ancestry-documentary-people.json"] = encode({
        "schema_version": 1, "reviewed": generated, "people": documentary,
    })
    progress_files(reader, outputs, people, cohorts, edges, generated, encode)



def progress_files(reader, outputs, people, cohorts, edges, generated, encode):
    import json

    stored = json.loads(outputs.get("data/progress-history.json", "{}"))
    networks = stored.get("cohorts", {})
    series = networks.get("series", {})
    oldest, latest = min(series, default=None), max(series, default=None)
    totals = series[latest] if latest else progress.measure(cohorts, edges)[0]
    links = [{"child": people[c]["id"], "parent": people[p]["id"], "role": role, "score": score, "assessment": label}
             for c, p, role, score, label in edges]
    fathers = {r["child"] for r in links if r["role"] == "father"}
    rated = {r["child"] for r in links if r["role"] == "father" and r["score"] > 0}
    coverage = {"named_count": len(fathers), "rated_count": len(rated), "unrated_count": len(fathers - rated),
                "coverage_percent": round(100 * len(rated) / len(fathers), 2) if fathers else None}
    schema = {"schema_version": 1, "method_version": 1, "lines": progress.LINES,
              "levels": progress.LEVELS, "columns": progress.COLUMNS,
              "layout": "Each cohort starts with its population, followed by one array per line and level, in order."}
    outputs["data/ancestry-connectivity.json"] = encode({
        **schema, "reviewed": generated, "current_named_father_coverage": coverage, "cohorts": totals, "links": links,
    })
    outputs["data/ancestry-connectivity-baseline.json"] = encode({
        **schema, "captured": oldest, "cohorts": series[oldest] if oldest else {},
        "scope": "Earliest retained aggregate counts. Earlier populations are not reconstructed.",
    })
    outputs["data/ancestry-progress-dashboard.json"] = encode({
        **schema, "reviewed": generated, "current_named_father_coverage": coverage,
        "snapshots": stored.get("snapshots", []), "since": networks.get("since", {}), "series": series,
    })
    outputs["data/ancestry-progress-sections.json"] = encode({"dashboard": reader.pages["progress.html"]})
    outputs["data/ancestry-confidence-method-review.json"] = encode({
        **schema, "reviewed": generated, "scores": {"unassessed": 0, "possible": 1, "probable": 2, "documented": 3},
        "link_counts": Counter(r["score"] for r in links), "assessment_counts": Counter(r["assessment"] for r in links),
        "scope": "The displayed parent-link assessment determines each threshold. Disproved links are excluded.",
    })
    children = {r["child"] for r in links}
    parents = {r["parent"] for r in links}
    outputs["data/ancestry-tree-publication-review.json"] = encode({
        "schema_version": 1, "reviewed": generated,
        "publication_summary": {"people": len(people), "family_heads": len(parents - children),
                                "without_parent_link": len(people) - len(children), "parent_links": len(links),
                                "linked_to_external_profile": sum(bool(p["external_ids"]) for p in people)},
        "scope": "Counts cover this public edition and its non-disproved parent links.",
    })

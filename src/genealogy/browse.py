"""Static catalogue indexes for published projects, usable without scripting."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from typing import TYPE_CHECKING
from urllib.parse import quote

from .dates import display_date, year_of
from .directories import citation_pages, header, link, short, text

if TYPE_CHECKING:
    from .reader import Reader


COLUMNS = ("Person", "Birth", "Death", "Birth location", "Death location", "Recorded in")


def path(kind: str, key: str) -> str:
    return f"browse/{kind}-{sha256(key.encode()).hexdigest()}.html"


def table_pages(reader: Reader, path: str, lead: str, title: str, rows) -> None:
    """Keep the six fields side by side, with a fresh header on every page."""
    headings = "".join(f'<th scope="col">{name}</th>' for name in COLUMNS)
    batches = citation_pages(path[:-5], rows)
    for i, (page, batch) in enumerate(batches):
        pager = ""
        if len(batches) > 1:
            back = link("../" + batches[i-1][0], "← Previous") if i else ""
            more = link("../" + batches[i+1][0], "Next →") if i + 1 < len(batches) else ""
            pager = (f'<nav aria-label="Name pages" class="reader-pager">{back}'
                     f'<span>Page {i+1} of {len(batches)}</span>{more}</nav>')
        reader.indexes.titles[page] = ("person-index", short(title, 110) + (f", page {i+1}" if i else ""))
        style = "possible-group" if path.startswith("browse/group-") else "by-name"
        reader.pages[page] = (
            lead + pager
            + f'<div class="table-wrap {style}"><table class="research-table catalogue-sheet" aria-label="{text(title)}">'
            f'<thead><tr>{headings}</tr></thead><tbody>'
            + "".join(row for _, row in batch) + "</tbody></table></div>" + pager
        )


def region_name(place: dict) -> str:
    """Match the interactive catalogue, including single-part names."""
    parts = [s.strip() for s in place["name"].split(",") if s.strip()]
    return str(place.get("region") or (parts[-1] if parts else "")).strip()


def build(reader: Reader, cohorts, facets) -> tuple[Counter[str], int]:
    """A person's place associations can come from events or a cited record."""
    by_name, by_study = defaultdict(list), defaultdict(list)
    by_region = defaultdict(lambda: defaultdict(set))
    locations = defaultdict(set)
    dates = defaultdict(dict)
    for cid, people in reader.record_people.items():
        for pid in people:
            locations[pid].update(reader.record_locations[cid])
    for event in sorted(reader.events.values(), key=lambda e: (year_of(e.get("date")) or 10000, e["id"])):
        kind = event["kind"].casefold()
        if kind in ("birth", "death"):
            for pid in reader.participants[event["id"]].difference(event.get("non_principal_ids", [])):
                dates[pid].setdefault(kind, event)
    people = {row[0]: row[1] for row in cohorts}
    for pid, name in people.items():
        initial = next((c.upper() for c in name if c.isalpha()), "#")
        by_name[initial].append(pid)
        locations[pid].update(reader.event_places.get(pid, ()))
        for key in locations[pid]:
            if key in reader.places and (area := region_name(reader.places[key])):
                by_region[area][key].add(pid)
    for row in facets:
        for key in dict.fromkeys(row.get("study_ids", [])):
            if key in reader.studies and row["id"] in people:
                by_study[key].append(row["id"])

    def ordered(ids):
        return sorted(ids, key=lambda pid: (people[pid].casefold(), pid))

    def person(pid):
        return link("../" + reader.urls[pid], people[pid])

    def place(key):
        if key not in reader.places:
            return "—"
        name = short(reader.places[key]["name"], 150)
        return link("../" + reader.urls[key], name) if key in reader.urls else text(name)

    def place_order(key):
        return reader.places[key]["name"].casefold(), key

    def rows(ids):
        for pid in ordered(ids):
            events = [dates[pid].get(kind, {}) for kind in ("birth", "death")]
            when = [text(display_date(e.get("date"), e.get("date_precision")) or "—") for e in events]
            where = [place(e.get("place_id")) for e in events]
            places = sorted((i for i in locations[pid] if i in reader.places), key=place_order)
            recorded = " · ".join(place(i) for i in places[:8]) or "—"
            if len(places) > 8:
                recorded += " · " + link("../" + reader.urls[pid], f"{len(places)-8:,} more")
            cells = [person(pid), *when, *where, recorded]
            yield pid, "<tr>" + "".join(f'<td data-label="{k}">{v}</td>' for k, v in zip(COLUMNS, cells, strict=True)) + "</tr>"

    def actions(target, label):
        return '<p class="reader-links">' + link("../" + target, label) + ' · <a href="../catalogue.html">Full catalogue</a></p>'

    for initial, ids in sorted(by_name.items()):
        title = f"Names beginning {initial}"
        lead = header("Browse the dataset", title, f"{len(ids):,} in the alphabetical catalogue.")
        lead += actions("person-index.html?initial=" + quote(initial, safe=""), "Filter these names")
        table_pages(reader, path("names", initial), lead, title, rows(ids))
    for sid, ids in sorted(by_study.items()):
        title = reader.studies[sid]["title"]
        lead = header("Browse the dataset", title, f"{len(ids):,} people studied together. "
                      "Membership alone cannot establish a relationship.")
        lead += actions("catalogue.html?study=" + quote(sid, safe=""), "Filter this group")
        lead += "<p>" + link("../" + reader.urls[sid], "Read the study and its evidence →") + "</p>"
        table_pages(reader, path("group", sid), lead, title, rows(ids))

    counts = Counter()
    unplaced = set(people)
    for area, records in sorted(by_region.items()):
        members = {pid for group in records.values() for pid in group}
        unplaced.difference_update(members)
        count = len(members)
        counts[area] = count
        title = area
        lead = header("Browse by location", title, f"{count:,} {'person' if count == 1 else 'people'} across "
                      f"{len(records):,} {'place' if len(records) == 1 else 'places'}. "
                      "An event or cited record connects each person with a place. Check the profile before assuming residence.")
        if guide := reader.region_guides.get(area):
            lead += '<p>' + link("../" + guide, "Families and studies in this region →") + '</p>'
        if area in reader.areas:
            lead += actions("catalogue.html?region=" + quote(area, safe=""), "Filter life events in this region")
        else:
            lead += actions("places.html", "Browse all places")
        sections = []
        for key in sorted(records, key=place_order):
            ids = ordered(records[key])
            blocks = ["<p>" + " · ".join(person(pid) for pid in ids[i:i+40]) + "</p>" for i in range(0, len(ids), 40)]
            if key in reader.urls:
                blocks.append("<p>" + link("../" + reader.urls[key], "Explore this place →") + "</p>")
            sections.append((reader.places[key]["name"], blocks))
        reader.indexes.article(path("region", area), "person-index", title, lead, sections)
    return counts, len(unplaced)


def early_bearers(reader):
    """A printable chronology with one row per public dated mention."""
    mentions = sorted(reader.dated_mentions, key=lambda item: (item[0].year, item[0].title.casefold(), item[0].url))
    title = "Early bearers and recorded mentions"
    lead = (
        '<header class="early-bearers">'
        + header("Documentary history", title, "Start with the earliest dated entries. Two mentions of the same "
                 "name can refer to different people. A recorded place can be approximate.")
        + '<nav class="reader-links" aria-label="Early records"><a href="../early-records.html">Filter early records</a>'
          '<a href="../events.html">Include undated events</a><a href="../map.html">View the map</a></nav></header>'
    )

    def row(entry, place, date):
        location = link("../" + reader.urls[place["id"]], place["name"]) if place else "Not recorded"
        precision = (place or {}).get("precision")
        mapped = place and place.get("latitude") is not None and place.get("longitude") is not None
        detail = str(precision).replace("_", " ").capitalize() if precision else "Unspecified"
        links = " · ".join(link("../" + reader.urls[pid], reader.label(pid)) for pid in entry.ids[:5])
        who = links or link("../" + entry.url, entry.title)
        context = link("../" + entry.url, entry.tags["type"])
        return (
            f'<tr><td>{who}</td><td>{text(date or entry.year)}</td><td>{location}</td>'
            f'<td>{context}<p>{text(entry.detail)}</p></td><td>{text(entry.tags["mode"])}</td>'
            f'<td>{text(detail) if mapped else "No map point"}</td></tr>'
        )

    blocks = []
    for i in range(0, len(mentions), 30):
        part = mentions[i:i+30]
        blocks.append(
            '<div class="table-wrap"><table class="early-bearer-table"><caption>'
            + f'Entries {i+1:,}–{i+len(part):,} of {len(mentions):,}</caption><thead><tr>'
              '<th>Bearer or entry</th><th>Date</th><th>Documentary place</th><th>Context</th>'
              '<th>Evidence</th><th>Map precision</th></tr></thead><tbody>'
            + "".join(row(*entry) for entry in part) + '</tbody></table></div>'
        )
    if not blocks:
        blocks.append('<p>No dated mentions have been published.</p>')
    path = "browse/early-bearers.html"
    reader.indexes.article(path, "early-records", title, lead, [("", blocks)])
    return '<p class="reader-links">' + link(path, "Early bearers and map precision →") + '</p>'

"""Place and evidence context for a connected component of public people."""

from collections import Counter
from urllib.parse import quote

from .directories import header, link, text


def opening(reader, title, key, ordered, years, tree, associations, supported, areas):
    regions = Counter()
    births = {}
    for pid in ordered:
        birth = reader.births.get(pid, {})
        place = reader.places.get(birth.get("place_id")) if birth.get("kind", "").lower() == "birth" else None
        if place:
            births[pid] = place["name"]
            regions[reader.region(place) or "Region unknown"] += 1
        else:
            regions["Birthplace unknown"] += 1
    legend = "".join(
        f'<li><span>{text(region)}</span> {total:,}</li>' for region, total in regions.most_common(16)
    )
    if len(regions) > 16:
        other = sum(n for _, n in regions.most_common()[16:])
        legend += f"<li>Other regions {other:,}</li>"
    summaries = "".join(
        '<li>' + link("../" + reader.urls[pid], reader.label(pid))
        + f'<span>{text(" · ".join(filter(None, (str(years.get(pid) or ""), births.get(pid)))))}</span></li>'
        for pid in ordered[:5]
    )
    actions = [
        link("../branches.html", "All families & places"),
        link("../family-groups.html", "All connected families"),
        link("../" + tree, "Explore this family tree"),
        *(link("../place-index.html?area=" + quote(region, safe=""), region)
          for region, _ in areas.most_common(3) if region),
    ]
    return (
        '<header class="family-heading">'
        + header("Connected families", title, "Recorded relationships connect these people. "
                 "The earliest dated profile gives the group its name. Check each link against its evidence.")
        + '</header><nav class="family-overview" aria-label="Explore this family"><p>Explore the wider records</p>'
        '<div class="reader-links">' + " ".join(actions) + '</div></nav>'
        f'<div class="family-totals"><span><strong>{len(ordered):,}</strong> catalogue entries</span>'
        f'<span><strong>{associations:,}</strong> recorded relationships</span>'
        f'<span><strong>{supported:,}</strong> supported claims</span></div>'
        '<ul class="birth-regions" aria-label="Birth regions">' + legend + '</ul>'
        '<p class="meta">Birthplaces as recorded, counted once per person. '
        'A birthplace does not establish where the family originated.</p>'
        '<div class="family-context"><section><h2>Earliest entries in this group</h2>'
        f'<ul>{summaries}</ul></section>'
        f'<section data-geography="group" data-family="{key}"><h2>Where the records lead</h2>'
        '<div id="map-output"></div>'
        + link("../map.html?familyGroup=" + key, "Open this group on the map →")
        + '</section></div>'
    )


def recorded_places(reader, members, places):
    """Count distinct group members at a place, including those with repeated visits."""
    totals = Counter(place for pid in members for place in reader.event_places[pid])

    def item(place):
        n = totals[place]
        label = "person" if n == 1 else "people"
        return (
            "<li>" + link("../" + reader.urls[place], reader.label(place))
            + f'<span>{n:,} {label}</span></li>'
        )

    return [
        '<ul class="family-places">' + "".join(item(p) for p in places[start:start + 20]) + "</ul>"
        for start in range(0, len(places), 20)
    ]


def region_guides(reader, places, members, groups, studies):
    """Build an index from each place, including families spanning several regions."""
    from hashlib import sha256

    addresses = {}
    for area, ids in sorted(places.items()):
        path = "branches/region-" + sha256(area.encode()).hexdigest() + ".html"
        addresses[area] = path
        people = {pid for key in ids for pid in members[key]}
        families = {g["id"]: g for key in ids for g in groups[key]}
        papers = sorted(studies[area], key=lambda sid: (reader.label(sid).casefold(), sid))
        query = quote(area, safe="")
        lead = (
            '<header class="family-heading">'
            + header("Families & places", area, f"{len(ids):,} places · {len(people):,} people with records here · "
                     f"{len(families):,} connected families · {len(papers):,} studies")
            + '</header><section class="family-locations"><h2>Study areas</h2>'
            f'<div data-geography="families" data-area="{text(area)}"><div id="map-output"></div></div></section>'
            '<nav class="family-overview" aria-label="Explore this region"><p>Explore the wider records</p>'
            '<div class="reader-links"><a href="../branches.html">All families & places</a>'
            + link("../place-index.html?area=" + query, "Search places")
            + link("../places.html?region=" + query, "Browse this region")
            + '</div></nav>'
        )

        def paper(sid):
            summary = reader.studies[sid].get("summary")
            return (
                '<article class="regional-study"><h3>' + link("../" + reader.urls[sid], reader.label(sid)) + '</h3>'
                + ('<p>' + text(summary[:300] + ("…" if len(summary) > 300 else "")) + '</p>' if summary else "")
                + '</article>'
            )

        def group(g):
            here = len(people.intersection(g["people"]))
            return ("<li>" + link("../" + g["url"], g["title"]) +
                    f'<span>{here:,} of {len(g["people"]):,} recorded here</span></li>')

        def place(pid):
            n = len(members[pid])
            count = f"{n:,} " + ("person" if n == 1 else "people")
            return "<li>" + link("../" + reader.urls[pid], reader.label(pid)) + f"<span>{count}</span></li>"

        def listing(rows, item):
            return [
                '<ul class="family-places">' + "".join(item(v) for v in rows[i:i+20]) + "</ul>"
                for i in range(0, len(rows), 20)
            ]

        ordered = sorted(families.values(), key=lambda g: (-len(g["people"]), g["title"].casefold(), g["id"]))
        reader.indexes.article(path, "family-groups", area, lead, [
            ("Studies in this region", [paper(sid) for sid in papers]),
            ("Connected families", listing(ordered, group)),
            ("Places A–Z", listing(ids, place)),
        ])
    return addresses

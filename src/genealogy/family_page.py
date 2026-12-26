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

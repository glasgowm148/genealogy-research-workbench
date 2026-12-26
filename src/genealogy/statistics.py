"""Accessible statistical sections. All the underlying tables work offline."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from math import ceil, sqrt
from urllib.parse import quote

from .browse import path as browse_path
from .directories import link, text

VIEWS = (
    ("names", "Overview"), ("coverage", "Catalogue"), ("time", "Generations"),
    ("places", "Places & families"), ("journeys", "Birth & death regions"),
)


def bars(counts, total):
    return '<ol class="stat-bars" role="list">' + "".join(
        f'<li><span>{label}</span><meter aria-hidden="true" min="0" max="{max(total, 1)}" value="{n}"></meter>'
        f'<strong>{n:,}</strong></li>' for label, n in counts
    ) + '</ol>'


def people_by_region(counts, unplaced, *, published):
    """Rank the same distinct people as the catalogue's regional pages."""
    if not counts:
        return ""
    rows = []
    for region, n in sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))[:12]:
        url = browse_path("region", region) if published else "catalogue.html?region=" + quote(region, safe="")
        rows.append((link(url, region), n))
    if unplaced:
        rows.append(("Unspecified", unplaced))
    evidence = "events or cited records" if published else "events"
    return ('<section id="people-by-region"><h3>People by region</h3>'
            f'<p>Each person counts once in each region named in their {evidence}. '
            'A mention alone cannot establish residence. Unspecified means no region is recorded.</p>'
            + bars(rows, max(n for _, n in rows))
            + '<p><a href="catalogue.html#catalogue-regions">Browse by country or region →</a></p></section>')


def geography(places, region_of, events):
    """Locate records and select a representative public point for each region."""
    points = Counter()
    anchors = {}
    for place_id, count in sorted(events.items()):
        place = places[place_id]
        lon, lat = place.get("longitude"), place.get("latitude")
        if lon is None or lat is None or not count:
            continue
        x, y = round((float(lon) + 180) * 2.5, 2), round((90 - float(lat)) * 2.5, 2)
        points[x, y] += count
        region = region_of.get(place_id)
        if region and count > anchors.get(region, (0,))[0]:
            anchors[region] = (count, x, y)
    # Combine nearby marks on the small map without dropping records in sparse areas.
    clusters = points
    for size in (25, 50, 90, 150):
        if len(clusters) <= 48:
            break
        cells = defaultdict(list)
        for x, y in points:
            cells[int(x // size), int(y // size)].append((x, y))
        clusters = {max(cell, key=points.get): sum(points[p] for p in cell) for cell in cells.values()}
    total = sum(clusters.values())
    top = max(clusters.values(), default=1)
    dots = "".join(
        f'<circle cx="{x:g}" cy="{y:g}" r="{4 + 12 * sqrt(n / top):.1f}"><title>{n:,} '
        f'{"event" if n == 1 else "events"}</title></circle>'
        for (x, y), n in sorted(clusters.items(), key=lambda item: -item[1])
    )
    label = f"Mapped record footprint · {total:,} of {sum(events.values()):,} events with a place"
    figure = (
        '<figure class="stat-footprint"><figcaption>' + label + '</figcaption>'
        f'<svg viewBox="0 0 900 450" role="img" aria-label="{label}">'
        '<image href="assets/world.svg" width="900" height="450"/>' + dots + '</svg>'
        + ('<p>Nearby points are grouped.</p>' if len(points) > len(clusters) else '')
        + ('<p>No events have mapped coordinates.</p>' if not total else '') + '</figure>'
    )
    return figure, {key: [x, y] for key, (_, x, y) in anchors.items()}


def histogram(generations):
    if not generations:
        return '<p>No recorded birth years.</p>'
    # Use at most twelve equal-width date intervals, including any gaps.
    start, end = min(generations), max(generations)
    width = 100 * ceil(((end - start) // 100 + 1) / 12)
    bins = Counter()
    for year, n in generations.items():
        bins[start + (year - start) // width * width] += n
    dates = range(start, end + 1, width)
    step, high = 448 / len(dates), max(bins.values())
    bars = []
    for index, year in enumerate(dates):
        n = bins[year]
        h = 115 * n / high
        x, w = 16 + (index + .5) * step, min(78, step * .72)
        bars.append(
            f'<g><title>{year}–{year + width - 1} · {n:,}</title>'
            f'<rect x="{x - w / 2:.1f}" y="{141 - h:.1f}" width="{w:.1f}" height="{h:.1f}" rx="3"/>'
            f'<text x="{x:.1f}" y="165">{year}</text>'
            + (f'<text x="{x:.1f}" y="{132 - h:.1f}">{n:,}</text>' if n and (step >= 55 or n < 1000) else "")
            + '</g>'
        )
    return (
        f'<svg class="stat-histogram" viewBox="0 0 480 182" role="img" aria-label="Births in {width}-year intervals">'
        '<path d="M10 141H470 M10 84H470 M10 26H470"/>' + "".join(bars) + '</svg>'
        f'<p>Each bar covers {width} years. <a href="#statistics-view-time">Explore generations →</a></p>'
    )


def overview(project, total, connected, generations, footprint, highlights):
    share = 100 * connected / total
    coverage = f'{connected:,} of {total:,} people in a connected family'
    return (
        '<section class="stat-atlas"><div><p class="eyebrow">The public collection</p>'
        f'<h2>{text(project)}, by the numbers</h2>'
        f'<p>Explore {total:,} {"profile" if total == 1 else "profiles"} through the dates, places and '
        'family links in the records.</p><dl class="stat-headlines">'
        + "".join(f'<div><dt>{link(url, label)}</dt><dd>{value:,}</dd></div>' for label, value, url in highlights)
        + '</dl></div>' + footprint + '</section>'
        '<div class="stat-highlights"><section><p class="eyebrow">Generations</p>'
        '<h3>Birth years across the centuries</h3>' + histogram(generations) + '</section>'
        '<section><p class="eyebrow">Connections</p><h3>Family-tree coverage</h3>'
        f'<div class="stat-coverage"><svg viewBox="0 0 190 170" role="img" aria-label="{coverage}">'
        '<circle cx="95" cy="85" r="71"/>'
        f'<circle cx="95" cy="85" r="71" pathLength="100" stroke-dasharray="{share:.4f} 100" transform="rotate(-90 95 85)"/>'
        f'<text x="95" y="94">{share:.1f}%</text></svg><div><strong>{connected:,} / {total:,}</strong>'
        '<p>profiles linked to at least one relative in the published tree.</p>'
        '<a href="family-groups.html">Find a family →</a></div></div></section></div>'
    )


def family_sizes(branches):
    """The circle area represents family size. Keep all eight labels in the accompanying list."""
    if not branches:
        return ""
    largest = max(count for _, _, count in branches)
    marks = []
    # Two rows of equal cells keep equally-sized families from obscuring one another.
    for index, (name, _, count) in enumerate(branches[:8]):
        x, y = 82 + index % 4 * 166, 82 + index // 4 * 166
        radius = 78 * sqrt(count / largest)
        marks.append(
            f'<g><title>{text(name)} · {count:,}</title><circle cx="{x}" cy="{y}" r="{radius:.2f}"/>'
            f'<text x="{x}" y="{y + 8}">{index + 1}</text></g>'
        )
    height = 330 if len(marks) > 4 else 164
    return (
        '<figure class="stat-family-sizes"><figcaption>Circle areas show each family’s share of the '
        'largest groups, in the order listed below.</figcaption>'
        f'<svg viewBox="0 0 {min(4, len(marks)) * 166} {height}" role="img" aria-label="Largest connected families by size">'
        + "".join(marks) + '</svg></figure>'
    )


def generation_counts(people):
    """Include undated and unclassified records so totals reconcile with the catalogue."""
    counts = defaultdict(Counter)
    for p in people:
        century = p[3] // 100 * 100 if p[3] else None
        counts[century][p[6]] += 1
    rows = []
    for century in sorted(counts, key=lambda y: (y is None, y)):
        row = counts[century]
        male, female, total = row["Male"], row["Female"], sum(row.values())
        label = f"{century}s" if century is not None else "Undated"
        rows.append(f'<tr><th scope="row">{label}</th><td>{male:,}</td><td>{female:,}</td>'
                    f'<td>{total - male - female:,}</td><td>{total:,}</td></tr>')
    return ('<details class="stat-generations"><summary>Exact counts by century</summary>'
            '<div class="table-wrap"><table class="statistics-detail"><caption>Recorded sex by birth century</caption>'
            '<thead><tr><th scope="col">Birth century</th><th scope="col">Male</th><th scope="col">Female</th>'
            '<th scope="col">Other or unknown</th><th scope="col">Total</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div></details>'
            '<details><summary>How these generations are counted</summary>'
            '<p>The 1800s cover 1800 through 1899. The shorter bars cover half a century each. '
            'A dated baptism or christening stands in for a missing birth year. Each person counts once, '
            'including those without a year in the undated row. Other or unknown includes all records '
            'without a female or male designation.</p></details>')


def sections(panel, tables, people, partners, branches, parent_links, *, project, linked, footprint, anchors, highlights):
    if not people:
        return panel + '<p class="empty-state">No public people are available.</p>'
    nav = '<nav class="statistics-tabs" aria-label="Statistics views" id="statistics-detail-title">' + "".join(
        f'<a href="#statistics-view-{key}">{text(title)}</a>' for key, title in VIEWS
    ) + "</nav>"

    methods = {
        "birth-centuries": "A person without a dated birth, baptism or christening counts in the undated row.",
        "given-names": "A name can be common within one century and rare in the whole collection. Use the first name filters to compare periods.",
        "event-kinds": "A shared event counts once even when several public profiles are attached to it.",
        "surnames": "Follow a surname to see the people counted under it in the catalogue.",
        "birth-regions": "A baptism with a location can supply a birthplace when no birth location is recorded.",
        "places": "These counts include all public events located at a place, including events without a date or coordinates.",
        "families": "A child with two recorded parents contributes to each parent's count. A large family here means many recorded children.",
        "migrations": "Each pair joins two recorded places. These endpoints cannot tell us the intermediate stops or whether a move was permanent.",
    }

    def cards(*keys):
        def chart(key):
            if not tables[key]:
                return ""
            about = ('<details class="stat-about"><summary>About this chart</summary>'
                     f'<p>{text(methods[key])}</p></details>')
            return tables[key].removesuffix("</section>") + about + "</section>"

        content = "".join(chart(key) for key in keys)
        return f'<div class="chart-grid">{content}</div>' if content else ""

    def section(key, content):
        return f'<section id="statistics-view-{key}" class="statistics-view" aria-label="{text(dict(VIEWS)[key])}">{content}</section>'

    total = len(people)
    known = lambda pos: sum(bool(p[pos]) for p in people)
    parents = defaultdict(set)
    for child, parent in parent_links:
        parents[child].add(parent)
    two = sum(len(ids) > 1 for ids in parents.values())
    counts = [("Dated births", known(3)), ("Given names", known(4)), ("Surnames", known(5)),
              ("Recorded sex", known(6)), ("Birth regions", known(7)), ("Death regions", known(8)),
              ("External identifiers", known(9))]
    coverage = [("No recorded parent", total - len(parents)), ("One named parent", len(parents) - two),
                ("Two or more named parents", two)]
    generations = Counter(p[3] // 100 * 100 for p in people if p[3])
    main_era = min(generations, key=lambda y: (-generations[y], y)) if generations else None
    time_title = f"Births peak in the {main_era}s" if main_era is not None else "Generations"
    time_note = (f'{generations[main_era]:,} of {total:,} people have a birth or baptism in that century.'
                 if main_era is not None else 'No public birth or baptism has a recorded year.')
    pairs = Counter((p[7], p[8]) for p in people if p[7] and p[8])
    both = sum(pairs.values())
    stayed = sum(n for (a, b), n in pairs.items() if a == b)
    joined = Counter()
    names = {p[0]: p[5] for p in people}
    for a, b in set(tuple(sorted(pair)) for pair in partners):
        left, right = names[a], names[b]
        if left and right and left != right:
            joined[tuple(sorted((left, right)))] += 1
    married = [(link("catalogue.html?surname=" + quote(a, safe=""), a) + " &amp; "
                + link("catalogue.html?surname=" + quote(b, safe=""), b), n)
               for (a, b), n in sorted(joined.items(), key=lambda item: (-item[1], item[0]))[:12]]
    family = [(link(url, name), count) for name, url, count in branches]
    return (
        nav
        + section("names", overview(project, total, linked, generations, footprint, highlights) + panel
                  + '<h2 id="patterns">Names, families, places and events</h2>'
                  + cards("birth-centuries", "given-names") + '<div data-cohorts="statistics"></div>'
                  + '<details class="stat-comparison"><summary>Compare first names across centuries</summary>'
                    '<div data-name-comparison></div></details>')
        + section("coverage", '<h2>Catalogue coverage</h2><p>How much do we know about the people in this catalogue?</p>'
                  '<div class="stat-columns"><section><h3>What each profile records</h3>' + bars(counts, total) + '</section>'
                  '<section><h3>Family-tree coverage</h3>' + bars(coverage, total)
                  + '<p>These counts include alternative parents. They exclude disproved links.</p></section></div>'
                  + cards("event-kinds", "surnames"))
        + section("time", f'<h2>{time_title}</h2><p>{time_note}</p><div data-generation-chart></div>'
                  + generation_counts(people))
        + section("places", '<section class="stat-atlas"><div><p class="eyebrow">Geography</p>'
                  '<h2>Places and families</h2><p>Compare the regions in the records with the families '
                  'connected through the tree.</p><a href="places.html">Visit the place index →</a></div>'
                  + footprint + '</section><div class="stat-columns"><!--statistics:regions-->'
                  + ('<section class="stat-connected"><h3>Largest connected branches</h3>'
                     + family_sizes(branches) + bars(family, total)
                     + '<p><a href="family-groups.html">Browse all connected families →</a></p></section>' if family else '')
                  + ('<section><h3>Surnames joined by marriage or partnership</h3>'
                     + bars(married, max(joined.values())) + '</section>' if married else '')
                  + '</div>' + cards("birth-regions", "places", "families")
                  + ('<details data-branch-comparison><summary>Compare all exported family branches</summary>'
                     '<p><a href="family-groups.html">Browse the family index →</a></p></details>' if family else ''))
        + section("journeys", '<h2>From birth to death</h2>'
                  f'<p>Both regions are recorded for {both:,} of {total:,} people. The same region appears for {stayed:,}. '
                  f'The two regions differ for {both - stayed:,}.</p>'
                  f'<div data-journey-chart data-region-points="{text(json.dumps(anchors, ensure_ascii=False))}"></div>'
                  + cards("migrations"))
        + '<details class="statistics-method"><summary>How the figures are counted</summary>'
          '<p>Births include baptisms when no birth is recorded. Deaths include burials. Regions use the broadest '
          'part of a place name. A difference between the two regions does not establish a route or a date of travel.</p>'
          '<p>Family groups follow recorded relationships. Each pair of partners counts once, even when several '
          'records mention the partnership. Counts cover the public collection only.</p></details>'
    )

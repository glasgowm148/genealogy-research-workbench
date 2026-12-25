"""Accessible statistical sections. All the underlying tables work offline."""

from __future__ import annotations

from collections import Counter, defaultdict
from urllib.parse import quote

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


def sections(panel, tables, people, partners, branches, parent_links):
    if not people:
        return panel + '<p class="empty-state">No public people are available.</p>'
    nav = '<nav class="statistics-tabs" aria-label="Statistics views" id="statistics-detail-title">' + "".join(
        f'<a href="#statistics-view-{key}">{text(title)}</a>' for key, title in VIEWS
    ) + "</nav>"

    def cards(*keys):
        content = "".join(tables[key] for key in keys)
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
        + section("names", panel + '<h2 id="patterns">Names, families, places and events</h2>'
                  + cards("birth-centuries", "given-names") + '<div data-cohorts="statistics"></div>'
                  + '<details class="stat-comparison"><summary>Compare first names across centuries</summary>'
                    '<div data-name-comparison></div></details>')
        + section("coverage", '<h2>Catalogue coverage</h2><p>How much do we know about the people in this catalogue?</p>'
                  '<div class="stat-columns"><section><h3>What each profile records</h3>' + bars(counts, total) + '</section>'
                  '<section><h3>Family-tree coverage</h3>' + bars(coverage, total)
                  + '<p>These counts include alternative parents. They exclude disproved links.</p></section></div>'
                  + cards("event-kinds", "surnames"))
        + section("time", f'<h2>{time_title}</h2><p>{time_note}</p><div data-generation-chart></div>'
                  '<details><summary>Exact counts by century</summary>'
                  + bars([(f"{y}–{y + 99}", n) for y, n in sorted(generations.items())]
                         + [("Undated", total - known(3))], total) + "</details>")
        + section("places", '<h2>Places and families</h2><div class="stat-columns">'
                  + ('<section><h3>Largest connected branches</h3>' + bars(family, total)
                     + '<p><a href="family-groups.html">Browse all connected families →</a></p></section>' if family else '')
                  + ('<section><h3>Surnames joined by marriage or partnership</h3>'
                     + bars(married, max(joined.values())) + '</section>' if married else '')
                  + '</div>' + cards("birth-regions", "places", "families"))
        + section("journeys", '<h2>From birth to death</h2>'
                  f'<p>Both regions are recorded for {both:,} of {total:,} people. The same region appears for {stayed:,}. '
                  f'The two regions differ for {both - stayed:,}.</p>'
                  '<div data-journey-chart></div>' + cards("migrations"))
        + '<details class="statistics-method"><summary>How the figures are counted</summary>'
          '<p>Births include baptisms when no birth is recorded. Deaths include burials. Regions use the broadest '
          'part of a place name. A difference between the two regions does not establish a route or a date of travel.</p>'
          '<p>Family groups follow recorded relationships. Each pair of partners counts once, even when several '
          'records mention the partnership. Counts cover the public collection only.</p></details>'
    )

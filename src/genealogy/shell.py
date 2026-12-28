"""The page shell: sidebar sections, breadcrumb and build stamp."""
from __future__ import annotations

from html import escape
import re
from typing import Any, Iterable

from .paternal import CHAPTERS

# The sidebar's sections, in order, each with its pages; a page that is not
# built (an optional route switched off) is left out. A route listed in no
# section is shown under the last one, so a new page is never unreachable.
NAV_GROUPS = (
    ("people", "People", ("catalogue.html", "statistics.html", "queue.html", "notables.html", "early-records.html",
                          "person-index.html", "duplicates.html")),
    ("places", "Families & places", ("branches.html", "family-groups.html", "places.html", "place-index.html")),
    ("family", "Family tree", ("tree.html", "map.html", "advanced-map.html", "family-list.html", "timeline.html")),
    ("dna", "Y-DNA", ("ydna.html", "dna.html", "branch-comparison.html", "branch-priorities.html", "paternal-timeline.html", "paternal-evidence.html", "paternal-lineage.html")),
    ("records", "Records & sources", ("sources.html", "records.html", "source-copies.html", "transcriptions.html",
                                      "references.html", "collections.html", "source-records.html", "documents.html")),
    ("research", "Research", ("research.html", "connections.html", "compare.html", "library.html", "research-tools.html",
                              "studies.html", "events.html", "subjects.html", "candidate-matches.html", "profile-matches.html", "review.html",
                              "relationship-audit.html", "progress.html")),
    ("findings", "Latest findings", ("findings.html", "findings-by-study.html", "findings-by-place.html")),
    ("about", "About", ("about.html", "evidence.html", "about-data.html", "data.html", "resources.html", "changes.html",
                        "privacy.html", "corrections.html", "status.html", "explore.html", "sitemap.html")),
)
# Sidebar wording where a page's own title would only repeat its section's name.
NAV_LABELS = {"catalogue.html": "People search", "records.html": "Records by person", "places.html": "Map and places", "research.html": "Open questions",
              "sources.html": "Source references", "queue.html": "Held & pending research",
              "sitemap.html": "Site index"}
# One stroked path per section, styled by .nav-icon; kept short because every page carries them.
ICONS = {
    "sun": "M10 14a4 4 0 1 0 0-8 4 4 0 0 0 0 8M10 2v2m0 12v2M2 10h2m12 0h2M4 4l1.6 1.6m8.8 8.8L16 16M4 16l1.6-1.6m8.8-8.8L16 4",
    "hourglass": "M4 3h12M4 17h12M5 3c0 7 10 7 10 14M15 3c0 7-10 7-10 14",
    "lanes": "M2 4h10M5 10h13M3 16h9M8 2v4m6 2v4m-8 2v4",
    "home": "M3 9.5 10 4l7 5.5V17h-4.5v-4.5h-5V17H3z",
    "people": "M7.5 9a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM2.5 16c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5M13 4.3a2.5 2.5 0 0 1 0 4.4m1.5 3.1c1.8.4 3 1.9 3 4.2",
    "family": "M10 17.5V11m0 0L5 7m5 4 5-4M5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
    "places": "M10 18s5.5-5 5.5-9.5a5.5 5.5 0 0 0-11 0C4.5 13 10 18 10 18zm0-7.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
    "dna": "M5 2c0 9 10 7 10 16M15 2c0 9-10 7-10 16M6 4h8M7 7h6M7 13h6M6 16h8",
    "findings": "M4 4h12v13H4zM7 2v4M13 2v4M4 8h12M7 11h3M7 14h6",
    "records": "M5 2.5h7l3 3v12H5zm7 0v3h3m-7.5 4h5m-5 3h5m-5 3h3",
    "research": "M10 5.5C8.5 4 6 3.5 3 3.5v12c3 0 5.5.5 7 2 1.5-1.5 4-2 7-2v-12c-3 0-5.5.5-7 2zm0 0v12",
    "about": "M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16zm0-9.5V14m0-7.5v.1",
    "search": "M8.5 14a5.5 5.5 0 1 0 0-11 5.5 5.5 0 0 0 0 11zm4-1.5L17 17",
}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def icon(name: str) -> str:
    return f'<svg class="nav-icon" viewBox="0 0 20 20" aria-hidden="true"><path d="{ICONS[name]}"/></svg>'


# The sidebar's crest: a tree under an arch, drawn in the sidebar's line colour.
CREST = ('<svg class="brand-crest" viewBox="0 0 40 52" aria-hidden="true"><path d="M2 49V19a18 18 0 0 1 36 0v30Z"/>'
         '<path d="M20 42V15m0 18-9-8m9 0 8-8m-8 20 10-6m-10-9-6-6"/>'
         '<path class="brand-dots" d="M20 12h0M11 23h0M29 15h0M31 29h0M13 14h0"/></svg>')

# Detail pages share the same drawing without repeating every path.
CREST_ASSET = CREST.replace(
    '<svg ', '<svg xmlns="http://www.w3.org/2000/svg" fill="none" stroke="#d2dbbd" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round" ', 1
).replace('class="brand-dots"', 'stroke-width="4.8"')


def brand(prefix: str, name: str, caption: str, short: bool = False) -> str:
    """The sidebar's home link: the crest beside the wordmark and its caption. A short ``[site] brand_name`` is set
    in spaced capitals, as on the Glasgow site; a full project name keeps its own case."""
    crest = f'<img class="brand-crest" src="{prefix}assets/crest.svg" width="34" height="44" alt="">' if prefix else CREST
    return (f'<a class="site-brand brand{" brand-short" if short else ""}" href="{prefix}index.html">{crest}<span class="brand-copy">'
            f'<span class="brand-name">{escape(name)}</span><span class="brand-caption">{escape(caption)}</span></span></a>')


def readable_date(value: str) -> str:
    """An ISO date (YYYY, YYYY-MM or YYYY-MM-DD) as "27 Sep 2026", "Sep 2026" or "2026"."""
    match = re.fullmatch(r"(\d{4})(?:-(\d\d)(?:-(\d\d))?)?", value)
    if not match or (match[2] and not 1 <= int(match[2]) <= 12):
        return value
    return " ".join(([str(int(match[3]))] if match[3] else []) + ([MONTHS[int(match[2]) - 1]] if match[2] else []) + [match[1]])


def latest_date(findings: Iterable[dict[str, Any]], studies: Iterable[dict[str, Any]]) -> str:
    # Dated from the research itself, never the clock, so a rebuild of the same
    # research is identical. ISO strings of any precision compare in date order.
    dates = [str(f["recorded_on"]) for f in findings if f.get("recorded_on")] + [str(s["updated_on"]) for s in studies if s.get("updated_on")]
    dates = [d for d in dates if re.fullmatch(r"\d{4}(?:-\d\d){0,2}", d)]
    return max(dates, default="")


def build_stamp(findings: Iterable[dict[str, Any]], studies: Iterable[dict[str, Any]]) -> str:
    newest = latest_date(findings, studies)
    if not newest:
        return ""
    return (f'<p class="build-stamp" title="The newest recorded finding or study update">Catalogue · '
            f'<time datetime="{escape(newest)}">{escape(readable_date(newest))}</time></p>')


def section_route(path: str, view: str, routes: dict[str, tuple[str, str]]) -> str | None:
    """The route a page belongs to: itself, or for a person, study, place or paged list, the route listing it."""
    if path in routes:
        return path
    view = {"person": "people", "study": "studies"}.get(view, view)
    return next((route for route, (v, _) in routes.items() if v == view), None)


def groups(routes: dict[str, tuple[str, str]]) -> list[tuple[str, str, list[str]]]:
    listed = {route for _, _, members in NAV_GROUPS for route in members}
    built = [
        (key, routes["dna.html"][1] if key == "dna" and "dna.html" in routes else label,
         [r for r in members if r in routes])
        for key, label, members in NAV_GROUPS
    ]
    built[-1][2].extend(r for r in routes if r not in listed and r != "index.html")
    return [group for group in built if group[2]]


def catalogue_views(prefix: str, views: Iterable[tuple[str, str]]) -> str:
    # Saved searches from [[catalogue.views]], listed after the catalogue. A
    # static page cannot read its address, so site.js marks the current one.
    return "".join(f'<li class="nav-view"><a href="{prefix}catalogue.html?{escape(query)}" data-catalogue-view="{escape(query)}">{escape(label)}</a></li>'
                   for label, query in views)


def sidebar_nav(path: str, prefix: str, view: str, routes: dict[str, tuple[str, str]], views: Iterable[tuple[str, str]] = ()) -> str:
    # Only the current section lists its pages, which keeps every page small;
    # each section's link opens its first page, and the site index lists them all.
    # Reuse the icon paths in navigation.js on the many record pages. With
    # scripts off their links still carry full text.
    nav_icon = icon if not prefix else lambda key: ""
    current = section_route(path, view, routes)
    home = ' aria-current="page"' if path == "index.html" else ""
    parts = [f'<a class="nav-home" data-view="overview" href="{prefix}index.html"{home}>{nav_icon("home")}Home</a>']
    for key, label, members in groups(routes):
        if current not in members:
            # data-group identifies and styles the link even without JavaScript.
            # Avoid a redundant class on every repeated sidebar link.
            parts.append(f'<a data-group="{key}" href="{prefix}{members[0]}">{nav_icon(key)}{escape(label)}</a>')
            continue
        # Nested records only need the active page's view to identify their
        # section. The shared navigation index fills in the other views.
        items = "".join('<li><a ' + (f'data-view="{routes[r][0]}" ' if not prefix or r == current else "")
                        + f'href="{prefix}{r}"'
                        + (' aria-current="page"' if r == path else ' aria-current="true"' if r == current else "")
                        + f'>{escape(NAV_LABELS.get(r, routes[r][1]))}</a></li>'
                        + (catalogue_views(prefix, views) if r == "catalogue.html" else "") for r in members)
        parts.append(f'<div class="nav-section"><a class="nav-group" data-group="{key}" href="{prefix}{members[0]}">{nav_icon(key)}{escape(label)}</a>'
                     f'<ul>{items}</ul></div>')
    shortcuts = ([f'<a href="{prefix}connections.html">Find a connection <span aria-hidden="true">→</span></a>'] if "connections.html" in routes else []) + [
        f'<a href="{prefix}sitemap.html">Site map</a>']
    return "".join(parts) + '<p class="nav-shortcuts">' + "".join(shortcuts) + "</p>"


def breadcrumb(path: str, prefix: str, view: str, title: str, routes: dict[str, tuple[str, str]]) -> str:
    """Home / section / page: a person's page reads Home / People / their name."""
    crumbs = [f'<a href="{prefix}index.html">Home</a>'] if path != "index.html" else []
    current = section_route(path, view, routes)
    if path in routes and path != "index.html":
        # A section page sits under its section's name, which is not a page of its own.
        label = next((label for _, label, members in groups(routes) if path in members), "")
        if label and label != title:
            crumbs.append(f"<span>{escape(label)}</span>")
    elif current and path not in routes:
        crumbs.append(f'<a href="{prefix}{current}">{escape(routes[current][1])}</a>')
    crumbs.append(f'<span aria-current="page">{escape(title if path != "index.html" else "Home")}</span>')
    return '<nav class="site-breadcrumb" aria-label="Breadcrumb"><ol>' + "".join(f"<li>{c}</li>" for c in crumbs) + "</ol></nav>"


def reader_sections(routes, catalogue, source_links, pages, *, tree_name=None):
    """Navigation labels and views for the interactive edition, in reading order.

    Keep primary destinations and the fallback HTML links independent of a
    project's size. Only include an optional document or anchor if it exists.
    """
    # Keep the two main filters next to Statistics, using a project's own
    # names when it has saved either search. Other views stay in project order.
    saved = {query: title for title, query in catalogue}
    searches = [
        ("catalogue.html?no_external=1", saved.pop("no_external=1", f"No {tree_name or 'external'} link")),
        ("catalogue.html?needs_update=1", saved.pop("needs_update=1", f"{tree_name or 'Tree'} updates")),
    ]
    families = [("branches.html", "All families")]
    if 'id="family-studies"' in pages["branches.html"]:
        families.append(("branches.html#family-studies", "Family studies"))
    tree = [
        ("tree.html#view=atlas", "Whole tree"),
        ("tree.html#view=branches", "Branch cards"),
        ("tree.html#view=timeline", "Timeline"),
    ]
    if "dna.html" in routes:
        tree.append(("tree.html#view=dna", routes["dna.html"][1]))
    chapters = [("ydna.html#" + key, title) for key, title in CHAPTERS.items()
                if f'id="{key}"' in pages.get("ydna.html", "")]
    links = {
        "people": [
            ("catalogue.html", NAV_LABELS["catalogue.html"]), ("statistics.html", "Statistics"), *searches,
            ("queue.html", "Held & pending research"), ("notables.html", "Notables"),
            ("early-records.html", "Early records"),
            *(("catalogue.html?" + query, title) for query, title in saved.items()),
            ("person-index.html", "Browse people"), ("duplicates.html", "Possible duplicates"),
        ],
        "places": [*families, ("family-groups.html", "Browse family groups"), ("places.html", "Research places"), ("place-index.html", "Places A–Z")],
        "family": [*tree, ("map.html", "Map"), ("advanced-map.html", "Compare places and journeys"),
                   ("family-list.html", "Readable family list"), ("timeline.html", "Life events")],
        "dna": [("ydna.html", "Overview"), *chapters, ("dna.html", "Branch model"),
                ("branch-comparison.html", "Compare branches"), ("branch-priorities.html", "Priorities"),
                ("paternal-evidence.html", "Full evidence"), ("paternal-timeline.html", "Paternal timeline"),
                ("paternal-lineage.html", "Lineage presentation")],
        "records": [("sources.html", "Source references"), *list(source_links)[:8],
                    ("records.html", "Records by person"),
                    ("source-copies.html", "Source copies to obtain"), ("transcriptions.html", "Transcriptions"),
                    ("references.html", "All collected references"), ("collections.html", "Browse source collections"),
                    ("source-records.html", "Uncited records"), ("documents.html", "Documents")],
        "research": [("research.html", "Open questions"),
                     ("connections.html", "Find a relationship"),
                     ("compare.html", "Compare two people"),
                     ("library.html", f"{tree_name} study pages" if tree_name else "Study collections"),
                     ("research-tools.html", "Research tools"),
                     ("studies.html", "Research studies"), ("events.html", "Events and mentions"),
                     ("subjects.html", "Research subjects"), ("candidate-matches.html", "Candidate matches"),
                     ("profile-matches.html", "Profile matching audit"),
                     ("review.html", "Review decisions"), ("relationship-audit.html", "Relationship changes"),
                     ("progress.html", "Research progress")],
        "about": [("about.html", "About this project"), ("evidence.html", "How to read the evidence"),
                  ("about-data.html", "About the data"), ("data.html", "Data & downloads"),
                  ("resources.html", "Resources"), ("changes.html", "Change log"), ("privacy.html", "Privacy"),
                  ("corrections.html", "Report a correction"), ("status.html", "Catalogue status"),
                  ("explore.html", "Explore"), ("sitemap.html", "Site index")],
    }
    return {key: [(path, title) for path, title in group if path.split("#")[0].split("?")[0] in pages]
            for key, group in links.items() if key != "dna" or "dna.html" in routes}

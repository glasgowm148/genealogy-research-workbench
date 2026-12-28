"""Accessible, paged indexes shared by the public reading and review tools.

Only the first page ships in the document. Every following page works without
script. Interactive filtering uses the same rows, in a local script for file://.
"""

from __future__ import annotations

from collections.abc import Iterable, MutableMapping
from dataclasses import asdict, dataclass, field, replace
from html import escape
import json
from typing import Any
from urllib.parse import urlsplit

PAGE_SIZE = 36
BROWSE_SIZE = 100

# The view key also identifies its entry in the reader's navigation.
ROUTES = {
    "research-tools.html": ("research-tools", "Research tools"),
    "explore.html": ("explore", "Explore the collection"),
    "place-index.html": ("place-index", "All places A–Z"),
    "person-index.html": ("person-index", "Browse people"),
    "notables.html": ("notables", "Notables"),
    "early-records.html": ("early-records", "Early records"),
    "events.html": ("events", "Events and mentions"),
    "map.html": ("record-map", "Records on the map"),
    "advanced-map.html": ("advanced-map", "Compare places and journeys"),
    "source-copies.html": ("source-copies", "Source copies to obtain"),
    "references.html": ("references", "Browse source references"),
    "collections.html": ("collections", "Source collections"),
    "transcriptions.html": ("transcriptions", "Transcriptions"),
    "candidate-matches.html": ("candidate-matches", "Candidate matches"),
    "subjects.html": ("subjects", "Research subjects"),
    "family-groups.html": ("family-groups", "Connected families"),
    "family-list.html": ("family-list", "Readable family list"),
    "queue.html": ("queue", "Held and pending research"),
    "profile-matches.html": ("profile-matches", "Profile matching audit"),
    "relationship-audit.html": ("relationship-audit", "Relationship changes"),
    "review.html": ("review", "Review decisions"),
    "library.html": ("library", "Study collections"),
    "status.html": ("status", "Catalogue status"),
    "data.html": ("data", "Research data and downloads"),
    "about.html": ("about", "About this research"),
    "resources.html": ("resources", "Resources"),
    "privacy.html": ("privacy", "Privacy and publication"),
}
FINDING_ROUTES = {
    "findings-by-study.html": ("findings-by-study", "Findings by study"),
    "findings-by-place.html": ("findings-by-place", "Findings by place"),
}
DNA_ROUTES = {
    "ydna.html": ("ydna", "Paternal lines"),
    "paternal-evidence.html": ("paternal-evidence", "Paternal evidence"),
    "branch-comparison.html": ("branch-comparison", "Compare DNA branches"),
    "paternal-timeline.html": ("paternal-timeline", "Paternal-line timeline"),
    "paternal-lineage.html": ("paternal-lineage", "Lineage presentation"),
    "branch-priorities.html": ("branch-priorities", "DNA research priorities"),
}

DIRECTORY_ROUTES = (*ROUTES, *DNA_ROUTES, *FINDING_ROUTES, "documents.html", "source-records.html")


def external_url(value: Any) -> str | None:
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return None


def text(value: Any) -> str:
    return escape(str(value if value is not None else ""))


def short(value: Any, limit: int = 220) -> str:
    """Keep complete words. A shortened record ID can identify somebody else."""
    words = " ".join(str(value or "").split())
    return words if len(words) <= limit else words[:limit].rpartition(" ")[0] + "…"


def script_data(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")


def link(href: str, label: str) -> str:
    """The caller supplies an internal path or a validated project URL."""
    return f'<a href="{text(href)}">{text(label)}</a>' if href else text(label)


def header(section: str, heading: str, lead: str) -> str:
    return f'<p class="eyebrow">{text(section)}</p><h1>{text(heading)}</h1><p class="lead">{text(lead)}</p>'


def cards(items: list[tuple[str, str, str]]) -> str:
    return (
        '<ul class="reader-cards" role="list">'
        + "".join(
            f"<li><h3>{link(url, title)}</h3><p>{text(description)}</p></li>" for url, title, description in items
        )
        + "</ul>"
    )


def citation_pages(base: str, entries: Iterable[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Split at an entry boundary, retaining the IDs for links into each page."""
    batches = []
    size = 0
    for rid, body in entries:
        weight = len(body.encode("utf-8"))
        if not batches or size + weight > 52_000 or len(batches[-1][1]) >= PAGE_SIZE:
            path = f"{base}-{len(batches) + 1}.html" if batches else base + ".html"
            batches.append((path, []))
            size = 0
        batches[-1][1].append((rid, body))
        size += weight
    return batches


@dataclass(slots=True)
class Entry:
    title: str
    url: str
    detail: str = ""
    tags: dict[str, str] = field(default_factory=dict)
    links: list[tuple[str, str]] = field(default_factory=list)
    year: int | None = None
    key: str = ""  # opaque public record key for a locally staged decision
    terms: str = ""  # additional names to match even when the printed list is capped
    estimate: int | None = None  # a published assessment only, never a generated score
    score: int | None = None  # search priority, separate from a researcher's estimate
    reasons: tuple[str, ...] = ()
    record_id: str = ""  # public record the reviewer can look up in their project
    people: list[tuple[str, str]] = field(default_factory=list)  # ID and public label for a reading filter
    ids: list[str] = field(default_factory=list)  # participant IDs include people beyond the visible links
    evidence_urls: list[str] = field(default_factory=list)  # citations for an event or recorded relationship
    portrait: tuple[str, str, str] | None = None  # approved image, caption, citation page
    dates: str = ""
    collection: str = ""  # stable type key for the source library
    source: tuple[str, str] | None = None  # public source ID and title
    record_place: tuple[str, str] | None = None  # location page and name
    record_place_id: str = ""  # location filter for catalogue entries without a citation
    clue: tuple[str, str] | None = None  # public record URL and its supporting assessment
    caution: tuple[str, str] | None = None  # challenge or documented limitation
    review_context: dict = field(default_factory=dict)  # public values behind a staged edit
    reviewed_on: str = ""  # retain the date precision supplied in the finding
    candidate_location: str = ""  # places recorded for the proposed parent only
    sort_name: str = ""  # surname and display name of the first person on a source entry
    other_years: tuple[int, ...] = ()  # additional years written in the same record date

    def public(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v or v == 0}

    def render(self, prefix: str, *, notable: bool = False, index: str = "") -> str:
        portrait = ""
        if self.portrait:
            image, caption, source = self.portrait
            portrait = (
                f'<figure class="notable-portrait"><a href="{text(prefix + image)}">'
                f'<img loading="lazy" src="{text(prefix + image)}" alt="{text(caption)}"></a>'
                f'<figcaption>{text(caption)} · {link(prefix + source, "Image source")}</figcaption></figure>'
            )
        labels = [self.dates or str(self.year)] if self.dates or self.year is not None else []
        labels.extend(v for v in self.tags.values() if v)
        kicker = f'<p class="eyebrow">{text(" · ".join(labels))}</p>' if labels else ""
        detail = f"<p>{text(self.detail)}</p>" if self.detail else ""
        if self.score is not None:
            detail += f'<p>Search priority {self.score}/100</p><ul>' + "".join(
                f"<li>{text(reason)}</li>" for reason in self.reasons
            ) + "</ul>"
        for heading, reading in (("Strongest clue", self.clue), ("Main caution", self.caution)):
            if reading:
                url, words = reading
                action = link(prefix + url, "Read evidence") if url else ""
                detail += f'<p><strong>{heading}</strong> {text(words)} {action}</p>'
        related = " · ".join(link(prefix + url, label) for url, label in self.links if url)
        if related:
            related = f'<p class="meta">{related}</p>'
            if notable:
                related = '<details><summary>Sources &amp; evidence</summary>' + related + '</details>'
        if index in ("events", "references"):
            date = self.dates or str(self.year or "Undated")
            area = self.tags.get("area" if index == "references" else "region")
            dateline = text(date) + (f'<small>{text(area)}</small>' if area else "")
            tag = self.tags.get("type")
            heading = f'<p class="eyebrow">{text(tag)}</p>' if tag else ""
            status = self.tags.get("held") or self.tags.get("mode")
            badge = f'<span class="entry-status">{text(status)}</span>' if status else ""
            return (f'<li class="dated-entry"><div>{dateline}</div><div>{heading}'
                    f'<h2>{link(prefix + self.url, self.title)}</h2>{detail}{related}</div>{badge}</li>')
        return (
            f"<li>{portrait}{kicker}<h2>{link(prefix + self.url if self.url else '', self.title)}</h2>{detail}"
            + related + "</li>"
        )


def notable_pages(entries: list[Entry]) -> list[list[Entry]]:
    """Keep even a long bibliography complete when JavaScript is disabled."""
    pages = [[]]
    size = 0
    for entry in entries:
        for start in range(0, max(len(entry.links), 1), 32):
            links = entry.links[start : start + 32]
            item = (Entry(entry.title, entry.url, "Sources and evidence continued", links=links)
                    if start else replace(entry, links=links))
            weight = len(item.render("../", notable=True).encode())
            if pages[-1] and (start or len(pages[-1]) >= PAGE_SIZE or size + weight > 52_000):
                pages.append([])
                size = 0
            pages[-1].append(item)
            size += weight
    return pages


def browse_navigation(prefix: str, path, page: int, last: int) -> str:
    """Keep direct links on short indexes and bound output on very large builds."""
    if last < 2:
        return ""
    numbers = (range(1, last + 1) if last <= 100 else
               sorted({1, last, *range(max(1, page - 4), min(page + 5, last + 1))}))
    links = []
    previous = 0
    for n in numbers:
        if n > previous + 1:
            links.append("…")
        links.append(f'<strong aria-current="page">{n}</strong>' if n == page else link(prefix + path(n), str(n)))
        previous = n
    return '<nav class="browse-pages" aria-label="Browse pages">' + " ".join(links) + "</nav>"


@dataclass
class Directories:
    pages: MutableMapping[str, str]
    titles: dict[str, tuple[str, str]]
    files: MutableMapping[str, str]

    def article(self, path: str, view: str, title: str, lead: str, sections: list[tuple[str, list[str]]],
                *, disclosure: str = "", expanded: bool = True, list_tag: str = "", fold_sections: bool = False) -> list[str]:
        """Split a reading between blocks, repeat section titles and return the page paths in order."""
        batches = [[]]
        size = 0
        for heading, blocks in sections:
            first = True
            for block in blocks:
                weight = len(block.encode("utf-8"))
                if size and size + weight > 56_000:
                    batches.append([])
                    size = 0
                    first = True
                if first:
                    batches[-1].append((heading, []))
                batches[-1][-1][1].append(block)
                size += weight
                first = False

        def section(heading, blocks):
            body = "".join(blocks)
            if not heading:
                return body
            title = f"<h2>{text(heading)}</h2>"
            if fold_sections:
                return f'<details class="archive-section" open><summary>{title}</summary>{body}</details>'
            return title + body

        def address(n):
            return path if n == 1 else path[:-5] + f"-{n}.html"

        start = 1
        for n, parts in enumerate(batches, 1):
            page = address(n)
            nav = ""
            if len(batches) > 1:
                prev = link("../" + address(n - 1), "← Previous") if n > 1 else ""
                more = link("../" + address(n + 1), "Next →") if n < len(batches) else ""
                nav = (
                    f'<nav class="reader-pager" aria-label="Reading pages">{prev}'
                    f"<span>Page {n} of {len(batches)}</span>{more}</nav>"
                )
            self.titles[page] = (view, short(title, 110) + (f", page {n}" if n > 1 else ""))
            body = "".join(section(heading, blocks) for heading, blocks in parts)
            if list_tag:
                number = f' start="{start}"' if list_tag == "ol" else ""
                body = f'<{list_tag} class="record-list"{number}>{body}</{list_tag}>'
                start += sum(len(blocks) for _, blocks in parts)
            if disclosure:
                opened = " open" if expanded or n > 1 else ""
                body = (f'<details{opened} class="reading-disclosure"><summary>{text(disclosure)}</summary>'
                        + body + '</details>')
            self.pages[page] = lead + nav + body + nav
        return [address(n) for n in range(1, len(batches) + 1)]

    def add(
        self,
        view: str,
        section: str,
        heading: str,
        lead: str,
        entries: list[Entry],
        facets: dict[str, str],
        *,
        before: str = "",
        opening: str = "",
        headline: str = "",
        empty: str = "No public entries in this collection.",
        years: bool = False,
        review: bool = False,
        closed: list[Entry] | None = None,
        after: str = "",
    ) -> None:
        route = view + ".html"
        compact = view in {"person-index", "family-groups"}
        if compact or view in ("references", "source-records"):
            size = BROWSE_SIZE
        else:
            size = {"review": 12, "library": 12, "early-records": 24}.get(view, PAGE_SIZE)
        intro = (opening or header(section, headline or heading, lead)) + before
        if not entries:
            self.pages[route] = intro + f'<p class="empty-state">{text(empty)}</p>' + after
            if not closed:
                return
        available = [*entries, *(closed or [])]
        facets = {k: label for k, label in facets.items() if any(e.tags.get(k) for e in available)}
        self.files[f"data/{view}-directory.js"] = (
            ("window.GENEALOGY_QUEUE=" if view == "queue" else "window.GENEALOGY_DIRECTORY=")
            + script_data(
                {
                    "facets": facets,
                    "years": years,
                    "review": review,
                    **({"closed": [e.public() for e in closed]} if closed else {}),
                    "size": size,
                    "rows": [e.public() for e in entries],
                }
            )
            + ";\n"
        )
        if not entries:
            # Closed actions remain read-only. Give the interactive history
            # a host even when the open list is empty.
            self.pages[route] += (
                f'<section class="reader-directory" data-directory="{view}" aria-label="{text(heading)}">'
                '<ol class="reader-list" role="list"></ol></section>'
            )
            return
        total = len(entries)
        biographies = notable_pages(entries) if view == "notables" else []
        last = len(biographies) or (total + size - 1) // size

        def path(n: int) -> str:
            return route if n == 1 else f"browse/{view}-{n}.html"

        for i in range(last):
            n = i + 1
            prefix = "../" if i else ""
            start = i * size
            batch = biographies[i] if biographies else entries[start : start + size]
            if compact:
                # Each numbered page is a complete document. All filtering
                # remains available from the first page of the collection.
                self.titles[path(n)] = (view, f"{heading}, page {n}" if i else heading)
                actions = f'<p>{link(prefix + route, "Search the full collection")}</p>' if i else before
                body = (f'<h1>{text(heading)}</h1><p class="browse-summary">{total:,} entries. '
                        f'Page {n} of {last}.</p>' + actions)
                pages = browse_navigation(prefix, path, n, last)
                listing = '<ul class="reader-list browse-list">' + "".join(e.render(prefix) for e in batch) + "</ul>"
                self.pages[path(n)] = body + (pages + listing if i else
                    f'<section class="reader-directory" data-directory="{view}" aria-label="{text(heading)}">'
                    + pages + listing + "</section>" + after)
                continue
            summary = f"Page {n} of {last}" if biographies else f"{start + 1:,}–{start + len(batch):,} of {total:,}"
            prev = link(prefix + path(n - 1), "← Previous") if i else ""
            more = link(prefix + path(n + 1), "Next →") if n < last else ""
            nav = (
                f'<nav class="reader-pager" aria-label="Result pages">{prev}<span>{summary}</span>{more}</nav>'
                if last > 1
                else ""
            )
            body = '<ol class="reader-list" role="list">' + "".join(e.render(prefix, notable=view == 'notables', index=view) for e in batch) + "</ol>" + nav
            if i:
                self.titles[path(n)] = (view, f"{heading}, page {n}")
                self.pages[path(n)] = (
                    header(section, heading, f"Page {n} of {last}")
                    + f"<p>{link(prefix + route, 'Search the full collection')}</p>"
                    + body
                )
            else:
                self.pages[route] = (
                    intro + f'<section class="reader-directory" data-directory="{view}" '
                    f'aria-label="{text(heading)}">' + body + "</section>" + after
                )

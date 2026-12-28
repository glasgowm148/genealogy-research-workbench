"""Public type-specific finding aids backed by the shared reference index."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import quote, urlencode

from .directories import header, link, short, text


@dataclass(frozen=True)
class Collection:
    key: str
    title: str
    catalogue: str
    sources: list[str]
    note: str

    @property
    def path(self) -> str:
        return "collections/t-" + sha256(self.key.encode()).hexdigest() + ".html"


def library(collections, rows):
    counts = Counter(row.collection for row in rows)
    guides = "".join(
        f'<li><a href="{group.path}">{text(group.title)}<span>{counts[group.key]:,}</span></a></li>'
        for group in collections
    )
    return (
        '<header class="collection-hero">'
        + header("The source library", "Sources",
                 "Search references by record type, collection, country, repository or date. "
                 "Follow each entry to its source and the people it mentions.")
        + f'<a class="collection-total" href="#source-list">{len(rows):,} collected references</a></header>'
        '<p class="library-intro"><a href="records.html">Search records and references together</a> '
        'by name, place or year, or browse the guides below.</p>'
        '<nav aria-label="Record-type guides" class="library-guides"><p class="eyebrow">Record-type guides</p>'
        f'<ul>{guides}</ul></nav>'
    )


def _browse(rows, tag, heading):
    counts = Counter(r.tags.get(tag) for r in rows if r.tags.get(tag))
    if not counts:
        return ""
    links = []
    for name, n in counts.most_common(24):
        if tag == "area":
            filters = urlencode({"cat": rows[0].collection, "country": name})
            url = "../sources.html?" + filters + "#source-list"
        else:
            url = f"?ref_{tag}=" + quote(name, safe="") + "#collected"
        links.append('<li>' + link(url, name)
                     + f'<span>{n:,} {"reference" if n == 1 else "references"}</span></li>')
    return f'<section><h2>{heading}</h2><ul class="collection-locations">' + "".join(links) + '</ul></section>'


def _titles(rows):
    counts = Counter(r.source for r in rows if r.source)
    items = []
    for (sid, title), count in counts.most_common(24):
        url = "../sources.html?" + urlencode({"coll": sid}) + "#source-list"
        items.append("<li>" + link(url, short(title, 90)) + f"<span>{count:,} " +
                     ("reference" if count == 1 else "references") + "</span></li>")
    if not items:
        return ""
    return '<section><h2>Collections</h2><ul class="collection-locations">' + "".join(items) + '</ul></section>'


def _entries(rows):
    """Keep the full public index available even without the interactive search."""
    for start in range(0, len(rows), 24):
        items = []
        for row in rows[start:start + 24]:
            place = row.record_place[1] if row.record_place else ""
            held = row.tags.get("held") or row.tags.get("use")
            description = " · ".join(v for v in (place, held) if v)
            items.append(
                f'<li><span class="collection-year">{row.year or "Undated"}</span><div>'
                + link("../" + row.url, short(row.title, 180))
                + (f'<span class="meta">{text(short(description, 125))}</span>' if description else "")
                + "</div></li>"
            )
        yield f'<ol class="collection-entries" start="{start + 1}">' + "".join(items) + "</ol>"


def publish(reader, references, collections):
    groups = defaultdict(list)
    for row in references:
        groups[row.collection].append(row)

    for collection in collections:
        rows = groups[collection.key]
        path = collection.path
        dated = [r.year for r in rows if r.year]
        span = " · ".join(filter(None, [
            f"{len(collection.sources):,} " + ("source" if len(collection.sources) == 1 else "sources"),
            "–".join(dict.fromkeys(map(str, (dated[0], dated[-1])))) if dated else "",
        ]))
        lead = (
            '<header class="collection-hero">'
            + header("The source library", collection.title, span)
            + collection.note
            + f'<a class="collection-total" href="#collected">{len(rows):,} collected references</a>'
            + '<nav class="reader-links" aria-label="Source library">'
            '<a href="../sources.html">All source types</a>'
            + link("../" + collection.catalogue, "See source descriptions")
            + link("../records.html?type=" + quote(collection.key, safe=""), "Search records")
            + '</nav></header>'
            + _browse(rows, "area", "By country &amp; location")
            + _browse(rows, "repository", "By repository")
            + _titles(rows)
            + f'<section class="collected" data-references="collection" data-collection="{text(collection.key)}" '
            'id="collected" aria-labelledby="all-refs"><h2 id="all-refs">Collected references '
            f'<span>{len(rows):,}</span></h2>'
            '<p>These counts describe the material in this project. The original collection may contain other records.</p>'
            '</section>'
        )
        source_list = [
            '<ul class="collection-sources">' + "".join(
                '<li>' + link("../" + reader.urls[sid], reader.sources[sid]["title"])
                + (f'<p>{text(short(reader.sources[sid]["publication"], 220))}</p>'
                   if reader.sources[sid].get("publication") else "") + '</li>'
                for sid in collection.sources[start:start + 24]
            ) + '</ul>'
            for start in range(0, len(collection.sources), 24)
        ]
        reader.indexes.article(
            path, "sources", collection.title, lead,
            [("Sources in this collection", source_list), ("References by date", list(_entries(rows)))],
            disclosure=f"Complete collection index · {len(rows):,} references", expanded=False
        )
        reader.search_rows.append({"t": collection.title, "k": "page", "u": path, "s": span})


def published_copies(reader):
    """Show the supplied public file beside its own citation, never an internal asset path."""
    sections = defaultdict(list)
    for cid, row in reader.citations.items():
        copies = reader.copies[cid]
        if not copies:
            continue
        sid = row["source_id"]
        title = row.get("record_title") or reader.label(cid)
        detail = " · ".join(str(v) for v in (row.get("record_date"), row.get("locator")) if v)
        field = next((field for field in ("transcription", "quotation", "abstract") if row.get(field)), "")
        passage = row.get(field, "")
        if len(passage) > 2200:
            passage = passage[:2199].rstrip() + "…"
        links = [link("../" + reader.references[cid], "Source record"), link("../" + reader.urls[sid], "Collection details")]
        if cid in reader.transcription_paths:
            links.append(link("../" + reader.transcription_paths[cid], "Guided reading"))
        media = []
        for url, name in copies:
            image = url.lower().endswith((".jpg", ".jpeg", ".webp", ".png", ".gif", ".avif"))
            visible = (f'<a href="../{text(url)}"><img loading="lazy" alt="{text(name)}" '
                       f'src="../{text(url)}"></a>') if image else ""
            media.append(
                '<figure>' + visible + '<figcaption>'
                + f'<a data-copy href="../{text(url)}">{text(name)}</a></figcaption></figure>'
            )
        sections[sid].append(
            '<article class="published-copy"><header><h3>' + text(title) + '</h3>'
            + ('<p class="meta">' + text(detail) + '</p>' if detail else "") + '</header>'
            '<div>' + "".join(media) + '</div><div>'
            + ('<h4>' + field.capitalize() + '</h4><p class="copy-reading">' + text(passage) + '</p>' if passage else "")
            + '<p class="reader-links">' + " · ".join(links) + '</p></div></article>'
        )
    if not sections:
        return ""
    path = "collections/copies.html"
    title = "Published copies and readings"
    lead = (
        '<header class="collection-hero">'
        + header("Records & sources", title, "Compare the published files with the accompanying text. "
                 "Open a source record for the full passage, publication details and evidence.")
        + '<nav class="reader-links" aria-label="More source material"><a href="../documents.html">All documents</a>'
          '<a href="../transcriptions.html">Transcriptions</a><a href="../sources.html">Source collections</a>'
          '<a download href="../data/published-readings.json">Readings and assessments (JSON)</a>'
          '<a download href="../data/reading-targets.json">Index by file (JSON)</a></nav>'
          '</header>'
    )
    reader.indexes.article(path, "sources", title, lead, [
        (reader.sources[sid]["title"], sections[sid]) for sid in sorted(sections, key=lambda s: reader.label(s).casefold())
    ])
    reader.search_rows.append({"t": title, "k": "page", "u": path, "s": "Files with their citations and readings"})
    return link(path, "Copies and readings")

"""Public type-specific finding aids backed by the shared reference index."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import quote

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


def _browse(rows, tag, heading):
    counts = Counter(r.tags.get(tag) for r in rows if r.tags.get(tag))
    if not counts:
        return ""
    links = []
    for name, n in counts.most_common(24):
        links.append('<li>' + link(f"?ref_{tag}=" + quote(name, safe="") + "#collected", name)
                     + f'<span>{n:,} {"reference" if n == 1 else "references"}</span></li>')
    return f'<section><h2>{heading}</h2><ul class="collection-locations">' + "".join(links) + '</ul></section>'


def publish(reader, references, collections):
    groups = defaultdict(list)
    for row in references:
        groups[row.collection].append(row)

    for collection in collections:
        rows = groups[collection.key]
        path = collection.path
        dated = [r.year for r in rows if r.year]
        span = " · ".join(filter(None, [
            f"{len(rows):,} collected references",
            f"{len(collection.sources):,} sources",
            "–".join(dict.fromkeys(map(str, (dated[0], dated[-1])))) if dated else "",
        ]))
        lead = (
            '<header class="collection-hero">'
            + header("Source collections", collection.title, span)
            + '<nav class="reader-links" aria-label="Source library">'
            '<a href="../sources.html">All source types</a>'
            + link("../" + collection.catalogue, "See source descriptions")
            + link("../records.html?type=" + quote(collection.key, safe=""), "Search records")
            + '</nav>' + collection.note + '</header>'
            + _browse(rows, "area", "By country and location")
            + _browse(rows, "repository", "By repository")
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
        reader.indexes.article(path, "sources", collection.title, lead, [("Sources in this collection", source_list)])
        reader.search_rows.append({"t": collection.title, "k": "page", "u": path, "s": span})

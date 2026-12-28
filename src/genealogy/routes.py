"""Directory entry points for sites served over HTTP, alongside portable HTML."""

from __future__ import annotations

from collections.abc import MutableMapping

from hashlib import sha256
from html import escape
import json
from pathlib import Path
import posixpath
import re
import unicodedata
from urllib.parse import urlencode, urlsplit

from . import browse
from .portable import STANDALONE

# The permanent documents and their canonical URLs remain the flat portable files.
# The shared reader also understands older bookmarks to the surname project's sections.
ENTRY_POINTS = {
    "catalogue/": "catalogue.html?edition=directory",
    "people/": "catalogue.html",
    "people/early-bearers/": "browse/early-bearers.html",
    "people/early-bearers.html": "browse/early-bearers.html",
    "catalogue/advanced.html": "catalogue.html",
    "catalogue/browse/": "person-index.html",
    "branches/": "branches.html",
    "onetree/": "tree.html",
    "onetree/standalone/": STANDALONE,
    "onetree/standalone/template.html": STANDALONE,
    "assets/research/atlas-standalone.html": STANDALONE + "?edition=research",
    "onetree/progress/": "findings.html#research-progress",
    "map/": "map.html",
    "map/advanced.html": "advanced-map.html",
    "places/": "places.html",
    "statistics/": "statistics.html",
    "compare/": "compare.html?edition=shared",
    "connections/": "connections.html",
    "records/": "records.html",
    "records/uncited/": "source-records.html",
    "sources/": "sources.html",
    "sources/browse/": "references.html",
    "sources/collections/": "collections.html",
    "early-records/": "early-records.html",
    "events/": "events.html",
    "notables/": "notables.html",
    "research/": "research.html",
    "research/queue/": "queue.html",
    "research/review/": "review.html",
    "research/profile-matches/": "profile-matches.html",
    "research/relationship-audit/": "relationship-audit.html",
    "research/transcriptions/": "transcriptions.html",
    "candidate-matches/": "candidate-matches.html",
    "research/tools.html": "research-tools.html",
    "free-space/": "library.html",
    "latest-findings/": "findings.html",
    "latest-findings/studies/": "findings-by-study.html",
    "latest-findings/places/": "findings-by-place.html",
    "data/": "data.html",
    "evidence/": "evidence.html",
    "explore/": "explore.html",
    "about/": "about.html",
    "coverage/": "about-data.html",
    "resources/": "resources.html",
    "privacy/": "privacy.html",
    "changes/": "changes.html?edition=updates",
    "feedback/": "corrections.html",
    "sitemap/": "sitemap.html",
    "status/": "status.html",
    "dna/": "ydna.html",
    "ydna/": "ydna.html",
    "ydna/reference/original-upload.html": "paternal-evidence.html",
    "ydna/reference/supplied-timeline.html": "paternal-lineage.html",
    "timeline/": "paternal-timeline.html",
    "compare/advanced.html": "compare.html?edition=advanced",
    "branches/browse/": "family-groups.html",
    "research/subjects/": "subjects.html",
    "research/recovered-sources/": "collections.html",
    "records/source-copies/": "source-copies.html",
    "documents/": "documents.html",
    "sources/collections/published/": "collections/copies.html",
    "research/transcriptions/early-families/": "readings/families.html",
    "feedback.html": "corrections.html",
}


def entry_path(alias: str) -> str:
    return alias + "index.html" if alias.endswith("/") else alias


def owned(alias: str) -> bool:
    return (
        alias in ENTRY_FILES
        or bool(ITEM_ALIAS.fullmatch(alias))
        or bool(SOURCE_ALIAS.fullmatch(alias))
        or alias == "latest-findings/feed.xml"
        or bool(re.fullmatch(r"(?:dna|sources)/[a-z0-9-]+/index\.html", alias))
    )


ENTRY_FILES = frozenset(entry_path(alias) for alias in ENTRY_POINTS)
BOOKMARK_START = '<!doctype html><html lang="en" data-workbench-bookmark>'


def profile_bookmark(path: str) -> bool:
    """Only plain, portable person filenames outside the generated route space."""
    return bool(re.fullmatch(r"people/[a-z0-9][a-z0-9_-]{0,179}\.html", path)
                and path not in ENTRY_FILES
                and not re.fullmatch(r"people/(?:p-[0-9a-f]{64}|con|prn|aux|nul|com[1-9]|lpt[1-9])\.html", path))


def generated_bookmark(page: Path) -> bool:
    """A friendly address might instead be a hand-written profile."""
    if page.is_symlink() or not page.is_file():
        return False
    with page.open("rb") as stream:
        return stream.read(len(BOOKMARK_START)) == BOOKMARK_START.encode("ascii")


# Only these generated paths can be retired on a later build.
ITEM_ALIAS = re.compile(
    r"(?:people/(?:by-name|locations)/[a-z0-9-]+\.html"
    r"|people/clusters/s-[0-9a-f]{64}\.html"
    r"|(?:sources|branches|catalogue)/browse/page-[1-9][0-9]*\.html"
    r"|latest-findings/page/[1-9][0-9]*/index\.html"
    r"|(?:research/queue/q|research/subjects/p|people/research-material/p|research/transcriptions/r"
    r"|branches/(?:g|region)|free-space/s|latest-findings/studies/s|latest-findings/places/pl"
    r"|sources/collections/c|sources/collections/c-[0-9a-f]{64}/r)-[0-9a-f]{64}/index\.html)"
)


SOURCE_ALIAS = re.compile(
    r"sources/[a-z0-9-]+/[a-z0-9-]+/(?:"
    r"(?:before-1800|1800-1849|1850-1899|1900-1949|1950-onwards|undated|[0-9]{1,4}|c-[0-9a-f]{64})/"
    r")?index\.html"
)


def _names(values, reserved=()):
    """Readable ASCII shortcuts with disambiguation for folded and non-Latin names."""
    used = set(reserved)
    for value in sorted(values):
        ascii_name = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        name = re.sub("[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:72]
        if not name or name in used:
            name = (name or "other") + "-" + sha256(value.encode()).hexdigest()
        used.add(name)
        yield name, value


def _source_filters(groups):
    """Create bookmarks only for combinations present in the public index."""
    regions = {area: slug for slug, area in _names({area for _, area, _, _, _ in groups if area},
                                                  {"unresolved", "supplied-clippings", "published"})}
    regions[""] = "unresolved"
    for kind, area, year, source, extra in sorted(groups, key=lambda g: (g[0], g[1], g[2] or 0, g[3], g[4])):
        if not re.fullmatch(r"[a-z0-9-]+", kind):
            continue
        prefix = f"sources/{kind}/{regions[area]}/"
        filters = {"cat": kind, "country": area or "unresolved"}
        if area == "unresolved":
            filters["ref_area"] = area

        def target(**extra):
            return "sources.html?" + urlencode({**filters, **extra}) + "#source-list"

        yield prefix, target()
        key = sha256(source.encode()).hexdigest()
        yield f"{prefix}c-{key}/", target(coll=source)
        if not year:
            yield prefix + "undated/", target(year="undated")
        else:
            for written in (year, *extra):
                yield f"{prefix}{written}/", target(year=written)
            period = ("before-1800" if year < 1800 else "1800-1849" if year < 1850 else
                      "1850-1899" if year < 1900 else "1900-1949" if year < 1950 else "1950-onwards")
            yield f"{prefix}{period}/", target(period=period)


def item_routes(reader, outputs):
    """Resolve each nested directory to the exact public record, filter or archive page."""
    targets = {}
    for slug, initial in _names(reader.initials):
        targets[f"people/by-name/{slug}.html"] = browse.path("names", initial)
    for slug, area in _names(reader.areas):
        targets[f"people/locations/{slug}.html"] = browse.path("region", area)
    for page in reader.region_guides.values():
        targets[page.removesuffix(".html") + "/"] = page
    for sid in reader.catalogue_studies:
        key = "s-" + sha256(sid.encode()).hexdigest()
        targets[f"people/clusters/{key}.html"] = browse.path("group", sid)
    for subject, ids in reader.finding_groups.items():
        for rid in ids:
            key = ("s-" if subject == "study" else "pl-") + sha256(rid.encode()).hexdigest()
            group = "studies" if subject == "study" else "places"
            targets[f"latest-findings/{group}/{key}/"] = reader.finding_paths[rid]
    for sid in reader.sources:
        key = sha256(sid.encode()).hexdigest()
        targets[f"sources/collections/c-{key}/"] = reader.urls[sid]
    for cid, row in reader.citations.items():
        target = reader.references[cid]
        key = posixpath.basename(target).removesuffix(".html")
        targets[f"sources/{key}/"] = target
        if cid in reader.reading_targets:
            targets[f"research/transcriptions/{key}/"] = reader.reading_targets[cid]
        if reader.copies[cid]:
            source = sha256(row["source_id"].encode()).hexdigest()
            targets[f"sources/collections/c-{source}/{key}/"] = target
    for file in outputs:
        match = re.fullmatch(r"(studies/s|queue/q|subjects/s|branches/g)-([0-9a-f]{64})\.html", file)
        if match:
            route, key = match.groups()
            if route == "subjects/s":
                targets[f"research/subjects/p-{key}/"] = file
            else:
                prefix = {"branches/g": "branches/g", "studies/s": "free-space/s", "queue/q": "research/queue/q"}[route]
                targets[f"{prefix}-{key}/"] = file
        if archive := re.fullmatch(r"subjects/notes-([0-9a-f]{64})\.html", file):
            targets[f"people/research-material/p-{archive[1]}/"] = file
        if page := re.fullmatch(r"browse/(person-index|family-groups|references)-(\d+)\.html", file):
            section = {"person-index": "catalogue", "family-groups": "branches", "references": "sources"}[page[1]]
            targets[f"{section}/browse/page-{page[2]}.html"] = file
        if page := re.fullmatch(r"findings/page-(\d+)\.html", file):
            targets[f"latest-findings/page/{page[1]}/"] = file
    for key in ("catalogue", "branches", "sources"):
        targets[key + "/browse/page-1.html"] = ENTRY_POINTS[key + "/browse/"]
    targets.setdefault("latest-findings/page/1/", "findings.html")
    return dict(sorted(targets.items()))


def directory_routes(
    outputs: MutableMapping[str, str], routes: dict[str, tuple[str, str]], base: str | None,
    source_types: dict[str, str], reader, *, reserved: frozenset[str] = frozenset(),
    profile_bookmarks: dict[str, str] | None = None
) -> None:
    """Add redirects only to documents produced in this build, never to upstream sites."""
    aliases = {**item_routes(reader, outputs), **ENTRY_POINTS}
    if profile_bookmarks:
        # Only the final public reader can choose the target. Keep exact-file
        # approvals intact on case-insensitive hosts as well.
        taken = {path.casefold() for path in reserved}
        for path, pid in profile_bookmarks.items():
            if profile_bookmark(path) and path not in taken and pid in reader.people and pid in reader.urls:
                aliases.setdefault(path, reader.urls[pid])
    for alias, target in _source_filters(reader.source_groups):
        aliases.setdefault(alias, target)
    for slug, target in source_types.items():
        if re.fullmatch(r"[a-z0-9-]+", slug):
            aliases.setdefault(f"sources/{slug}/", target)
    if "paternal-timeline.html" not in routes:
        aliases["timeline/"] = "timeline.html"
    if 'id="research-progress"' not in outputs.get("findings.html", ""):
        aliases["onetree/progress/"] = "progress.html"
    for target in list(outputs):
        if re.fullmatch(r"dna/[a-z0-9-]+\.html", target):
            aliases[target[:-5] + "/"] = target
    built = {}
    for alias, target in aliases.items():
        url = urlsplit(target)
        if url.path == STANDALONE:
            url = url._replace(path=reader.atlas_path)
            target = url.geturl()
        document, fragment = url.path, url.fragment
        path = entry_path(alias)
        if document not in outputs or path in outputs or path in reserved:
            continue
        title = escape(routes.get(document, ("", "Open this section"))[1])
        relative = posixpath.relpath(document, posixpath.dirname(path))
        query = "?" + url.query if url.query else ""
        href = escape(relative + query + ("#" + fragment if fragment else ""))
        script = posixpath.relpath("assets/route.js", posixpath.dirname(path))
        canonical = f'<link rel="canonical" href="{escape(base + document + query)}">' if base else ""
        start = BOOKMARK_START if profile_bookmark(path) else '<!doctype html><html lang="en">'
        outputs[path] = (
            f'{start}<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><meta name="robots" content="noindex">{canonical}'
            f'<noscript><meta http-equiv="refresh" content="0; url={href}"></noscript>'
            f'<script defer src="{script}"></script></head>'
            f'<body><main><h1>{title}</h1><a href="{href}">Open {title}</a></main></body></html>'
        )
        built[alias] = target
    if "findings.xml" in outputs and "latest-findings/feed.xml" not in reserved:
        outputs["latest-findings/feed.xml"] = outputs["findings.xml"]
    outputs["data/entry-points.json"] = json.dumps(built, indent=2, sort_keys=True) + "\n"

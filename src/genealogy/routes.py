"""Directory entry points for sites served over HTTP, alongside portable HTML."""

from __future__ import annotations

from html import escape
import json
import posixpath
import re

# The permanent documents and their canonical URLs remain the flat portable files.
# The shared reader also understands older bookmarks to the surname project's sections.
ENTRY_POINTS = {
    "catalogue/": "catalogue.html",
    "people/": "catalogue.html",
    "catalogue/advanced.html": "catalogue.html",
    "catalogue/browse/": "person-index.html",
    "branches/": "branches.html",
    "onetree/": "tree.html",
    "onetree/progress/": "progress.html",
    "map/": "map.html",
    "map/advanced.html": "advanced-map.html",
    "places/": "places.html",
    "statistics/": "statistics.html",
    "compare/": "compare.html",
    "connections/": "connections.html",
    "records/": "records.html",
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
    "changes/": "changes.html",
    "feedback/": "corrections.html",
    "sitemap/": "sitemap.html",
    "status/": "status.html",
    "dna/": "dna.html",
    "ydna/": "dna.html",
    "timeline/": "paternal-timeline.html",
    "compare/advanced.html": "compare.html",
    "branches/browse/": "family-groups.html",
    "research/subjects/": "subjects.html",
    "research/recovered-sources/": "collections.html",
    "records/source-copies/": "source-copies.html",
    "documents/": "documents.html",
    "feedback.html": "corrections.html",
    "ydna.html": "dna.html",
}


def entry_path(alias: str) -> str:
    return alias + "index.html" if alias.endswith("/") else alias


def owned(alias: str) -> bool:
    return (
        alias in ENTRY_FILES
        or alias == "latest-findings/feed.xml"
        or bool(re.fullmatch(r"(?:dna|sources)/[a-z0-9-]+/index\.html", alias))
    )


ENTRY_FILES = frozenset(entry_path(alias) for alias in ENTRY_POINTS)


def directory_routes(
    outputs: dict[str, str], routes: dict[str, tuple[str, str]], base: str | None, source_types: dict[str, str]
) -> None:
    """Add redirects only to documents produced in this build, never to upstream sites."""
    aliases = dict(ENTRY_POINTS)
    for slug, target in source_types.items():
        if re.fullmatch(r"[a-z0-9-]+", slug):
            aliases.setdefault(f"sources/{slug}/", target)
    if "paternal-timeline.html" not in routes:
        aliases["timeline/"] = "timeline.html"
    for target in list(outputs):
        if re.fullmatch(r"dna/[a-z0-9-]+\.html", target):
            aliases[target[:-5] + "/"] = target
    built = {}
    for alias, target in aliases.items():
        document, _, fragment = target.partition("#")
        path = entry_path(alias)
        if document not in outputs or path in outputs:
            continue
        title = escape(routes.get(document, ("", "Open this section"))[1])
        relative = posixpath.relpath(document, posixpath.dirname(path))
        href = escape(relative + ("#" + fragment if fragment else ""))
        script = posixpath.relpath("assets/route.js", posixpath.dirname(path))
        canonical = f'<link rel="canonical" href="{escape(base + document)}">' if base else ""
        outputs[path] = (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><meta name="robots" content="noindex">{canonical}'
            f'<noscript><meta http-equiv="refresh" content="0; url={href}"></noscript>'
            f'<script defer src="{script}"></script></head>'
            f'<body><main><h1>{title}</h1><a href="{href}">Open {title}</a></main></body></html>'
        )
        built[alias] = target
    if "findings.xml" in outputs:
        outputs["latest-findings/feed.xml"] = outputs["findings.xml"]
    outputs["data/entry-points.json"] = json.dumps(built, indent=2, sort_keys=True) + "\n"

"""Compare two already-built public readers without importing their records.

Run with --reference /path/to/www --site output/alderwick-parity. Stream each
HTML document, group data-dependent routes and record structural differences.
No HTML, record names, record paths or database contents go into the report.
The counts flag areas for review, they cannot establish visual or interactive
equivalence. Browser contracts and viewport checks are separate.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))

from genealogy.dates import vital_year
from genealogy.public_index import DISCOVERY
from genealogy.routes import ENTRY_POINTS, entry_path

# Compare only known, fixed reader endpoints. Do not report individual dossier paths.
DOWNLOADS = DISCOVERY | {"sitemap.xml", "findings.xml"}
ALTERNATIVES = {
    "data/wikitree-profile-evidence.json": "data/profile-evidence.json",
    "data/wikitree-new-profile-suggestions.json": "data/profile-suggestions.json",
    "data/glasgow-newspaper-review.json": "data/published-readings.json",
    "data/newspaper-targets.json": "data/reading-targets.json",
}
SUPPLEMENTS = {
    "data/irish-civil-deaths-1864-1900.csv", "map/data/recent-profile-supplement.json",
    *(f"data/scotlandspeople-opr-{kind}-to-1700.json" for kind in ("births", "marriages", "deaths")),
}


def present(root, path):
    """Require a nonempty file inside the reader without following linked directories."""
    candidate = root / path
    return (candidate.resolve() == root.resolve() / path and candidate.is_file()
            and candidate.stat().st_size > 0)


def downloads(reference, site):
    direct = sorted(k for k in DOWNLOADS if present(reference, k))
    alternatives = {k: v for k, v in ALTERNATIVES.items() if present(reference, k)}
    targets = set(direct) | set(alternatives.values())
    return {
        "same_path": direct,
        "alternatives": alternatives,
        "missing": sorted(k for k in targets if not present(site, k)),
        "project_supplements": sum(present(reference, k) for k in SUPPLEMENTS),
    }


# Only fixed public routes are reportable. Never use a record slug as a key.
SECTIONS = {entry_path(alias): alias for alias in ENTRY_POINTS}
SECTIONS["index.html"] = "/"
LEGACY = {
    "catalogue.html": "catalogue.html",
    "changes.html": "changes.html",
    "compare.html": "compare.html",
    "candidate-matches.html": "candidate-matches.html",
    "timeline.html": "paternal-timeline.html",
    "ydna.html": "ydna.html",
    "status.html": "status.html",
}
# Reference pattern, report heading, portable counterpart. Patterns do not
# match path separators unless a nested segment is explicitly present.
SOURCE_PERIOD = r"before-1800|1800-1849|1850-1899|1900-1949|1950-onwards"
TEMPLATES = [
    (r"people/by-name/[^/]+\.html", "Name indexes", "browse/names-*.html"),
    (r"people/locations/[^/]+\.html", "Regional indexes", "browse/region-*.html"),
    (r"people/clusters/[^/]+\.html", "Possible groups", "browse/group-*.html"),
    (r"people/research-material/[^/]+/index\.html", "Profile research material", "subjects/notes-*.html"),
    (r"people/[^/]+\.html", "People", "people/p-*.html"),
    (r"places/[^/]+\.html", "Places", "places/pl-*.html"),
    (r"branches/browse/page-\d+\.html", "Family index pages", "family-groups.html"),
    (r"branches/[^/]+/index\.html", "Family groups", "branches/g-*.html"),
    (r"catalogue/browse/page-\d+\.html", "People index pages", "person-index.html"),
    (r"sources/browse/page-\d+\.html", "Source index pages", "references.html"),
    (r"sources/[^/]+/supplied-clippings/index\.html", "Collected clippings", "collections/copies.html"),
    (r"sources/[^/]+/[^/]+/index\.html", "Sources by region", "sources/*/*/index.html"),
    (rf"sources/[^/]+/[^/]+/(?:{SOURCE_PERIOD})/index\.html",
     "Sources by period", "sources/*/*/*/index.html#period"),
    (r"sources/[^/]+/[^/]+/\d{1,4}/index\.html", "Sources by year", "sources/*/*/*/index.html#year"),
    (r"sources/[^/]+/[^/]+/undated/index\.html", "Undated sources", "sources/*/*/undated/index.html"),
    (r"sources/[^/]+/[^/]+/[^/]+/index\.html", "Named collections", "sources/*/*/c-*/index.html"),
    (r"sources/s-[0-9a-f]+/index\.html", "Record and source pages", "references/r-*.html"),
    (r"sources/[^/]+/index\.html", "Source types", "collections/t-*.html"),
    (r"research/queue/[^/]+/index\.html", "Queue items", "queue/q-*.html"),
    (r"research/transcriptions/[^/]+/index\.html", "Transcription reviews", "readings/r-*.html"),
    (r"research/subjects/[^/]+/index\.html", "Research by person", "subjects/s-*.html"),
    (r"free-space/[^/]+/index\.html", "Studies", "studies/s-*.html"),
    (r"latest-findings/page/[^/]+/index\.html", "Finding pages", "findings/page-*.html"),
    (r"latest-findings/studies/[^/]+/index\.html", "Findings by study", "findings/s-*.html"),
    (r"latest-findings/places/[^/]+/index\.html", "Findings by place", "findings/pl-*.html"),
    (r"dna/[^/]+/index\.html", "Public branches", "dna/*.html"),
    (r"ydna/[^/]+/[^/]+/supplied-timeline\.html", "Supplied paternal timeline", "paternal-lineage.html"),
    (r"ydna/[^/]+/[^/]+/[^/]+\.html", "Paternal-line readings", "paternal-evidence.html"),
    (r"ydna/[^/]+/index\.html", "Embedded paternal-line explorer", "ydna.html"),
    (r"onetree/[^/]+/template\.html", "Atlas page template", "assets/unified/atlas-standalone.html"),
    (r"onetree/[^/]+/index\.html", "Older atlas addresses", "assets/unified/atlas-standalone.html"),
    (r"assets/(?:research|unified)/atlas-standalone\.html", "Embedded atlas", "assets/unified/atlas-standalone.html"),
    (r"assets/research/fragments/[^/]+\.html", "Embedded readings", "people/p-*.html"),
]
# Different templates share the same address shape. Identify them by
# presentation classes without reporting project-specific slugs.
BRANCH_LAYOUTS = (
    (b'bd-regional-studymap', "Regional family guides", "branches/region-*.html"),
    (b'cs-county', "County studies", "studies/s-*.html#county-study"),
    (b'sp-hero', "Place studies", "studies/s-*.html#place-study"),
)
STUDY_MARKERS = {target: f'id="{target.split("#")[1]}"'.encode() for _, _, target in BRANCH_LAYOUTS if "#" in target}

# Collapsed parts of a dossier live in separate files on large builds. A
# plain profile cannot stand in for an actual comparison or source notebook.
PROFILE_SECTIONS = (
    (b'dossier-archive', "Embedded research archives", "archive-tools", b'dossier-material'),
    (b'source-notebook', "Embedded source notebooks", "source-notebook", b'data-notebook="'),
    (b'research-finding', "Embedded findings", "research", b'href="#research"'),
    (b'profile-update-panel', "Embedded profile comparisons", "updates", b'profile-update-disclosure'),
    (b'source-register', "Embedded source registers", "sources", b'id="sources"'),
    (b'timeline-group', "Embedded dated records", "events", b'href="#events"'),
)
PROFILE_FOCUS = {title: fragment for _, title, fragment, _ in PROFILE_SECTIONS}
PROFILE_MARKERS = {"people/p-*.html#" + key: marker for _, _, key, marker in PROFILE_SECTIONS}
AUTHORED_PROFILE = "people/p-*.html#authored-notebook"
PROFILE_MARKERS[AUTHORED_PROFILE] = b'class="notebook-account"'


def authored_profile(path: Path) -> bool:
    """Identify the alternate profile template from the opening article."""
    with path.open("rb") as stream:
        return b'data-reading-layout="compact"' in stream.read(32768)


ALLOWED = frozenset({
    *ENTRY_POINTS.values(), *LEGACY.values(), *PROFILE_MARKERS, *(target for _, _, target in TEMPLATES),
    *(target for _, _, target in BRANCH_LAYOUTS), "index.html", "timeline.html", "progress.html",
})
FEATURES = re.compile(rb"<(h1|h2|form|input|select|textarea|button|table|details|nav|canvas|svg|iframe|dialog|audio|video|script)\b", re.I)
REDIRECT = re.compile(rb"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh", re.I)


@dataclass
class Counts:
    files: int = 0
    redirects: int = 0
    features: Counter = field(default_factory=Counter)
    missing_title: int = 0

    def add(self, path: Path, sections: dict[bytes, Counts] | None = None):
        # Only structural tag names are counted. Limit working memory even on
        # a standalone page containing several megabytes of inline data.
        seen = set()
        matched = set()
        refresh = False
        with path.open("rb") as stream:
            tail = b""
            while block := stream.read(65536):
                chunk = tail + block
                seen.update(match[1].lower().decode("ascii") for match in FEATURES.finditer(chunk))
                refresh |= bool(REDIRECT.search(chunk))
                if sections:
                    matched.update(marker for marker in sections if marker in chunk)
                tail = chunk[-128:]
        counters = [self]
        if sections:
            counters.extend(sections[marker] for marker in matched)
        for counts in counters:
            counts.files += 1
            counts.redirects += int(refresh)
            counts.missing_title += int("h1" not in seen and not refresh)
            counts.features.update(seen)

    def report(self):
        return {"files": self.files, "redirects": self.redirects, "without_h1": self.missing_title,
                "files_with": dict(sorted(self.features.items()))}


def documents(root):
    # DirEntry knows the file type on common filesystems. Avoid a pair of
    # separate stat calls per public document on a large export.
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                elif entry.name.endswith(".html") and entry.is_file(follow_symlinks=False):
                    yield Path(entry.path)


def classify(key, entries, path=None):
    if key in SECTIONS:
        alias = SECTIONS[key]
        return alias, "index.html" if alias == "/" else entries.get(alias, ENTRY_POINTS.get(alias))
    if key in LEGACY:
        return key, LEGACY[key]
    if path and re.fullmatch(r"people/[^/]+\.html", key) and authored_profile(path):
        return "Authored biographies", AUTHORED_PROFILE
    if path and re.fullmatch(r"branches/[^/]+/index\.html", key):
        with path.open("rb") as stream:
            header = stream.read(65536)
        for marker, title, target in BRANCH_LAYOUTS:
            if marker in header:
                return title, target
    if path and re.fullmatch(r"assets/research/fragments/[^/]+\.html", key):
        with path.open("rb") as stream:
            header = stream.read(2048)
        for marker, title, fragment, _ in PROFILE_SECTIONS:
            if marker in header:
                return title, "people/p-*.html#" + fragment
    for pattern, heading, target in TEMPLATES:
        if re.fullmatch(pattern, key):
            return heading, target
    return "Unclassified documents", None


def contains(path: Path, marker: bytes, *more: bytes) -> bool:
    """Look for all requested markers in one bounded pass through a document."""
    missing = {marker, *more}
    overlap = max(map(len, missing))
    with path.open("rb") as stream:
        tail = b""
        while block := stream.read(65536):
            chunk = tail + block
            missing = {item for item in missing if item not in chunk}
            if not missing:
                return True
            tail = chunk[-overlap:] if overlap else b""
    return False


def counterparts(site: Path, target: str):
    """Select public pages, keeping directory-entry redirects out of detail samples."""
    root = site.resolve()
    pattern = target.split("#", 1)[0].split("?", 1)[0]
    # A large project can have thousands of collection redirects next to
    # the few year and period indexes. Skip unrelated subtrees before opening files.
    if target.endswith("#year"):
        pattern = "sources/*/*/[0-9]*/index.html"
    elif target.endswith("#period"):
        pattern = "sources/*/*/[0-9b]*-*/index.html"
    for path in site.glob(pattern):
        if path.name == "index.html" and target.endswith("*.html"):
            continue
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root):
            if target.startswith("sources/*/"):
                markers = [b"country=", b"#source-list"]
                name = path.parent.name
                if target.endswith("#year"):
                    if not re.fullmatch("[0-9]{1,4}", name):
                        continue
                    markers.append(f"year={name}#source-list".encode())
                elif target.endswith("#period"):
                    if not re.fullmatch(SOURCE_PERIOD, name):
                        continue
                    markers.append(f"period={name}#source-list".encode())
                elif "/undated/" in target:
                    markers.append(b"year=undated#source-list")
                elif "/c-*/" in target:
                    markers.append(b"coll=")
                if not contains(path, b"sources.html?cat=", *markers):
                    continue
            marker = PROFILE_MARKERS.get(target) or STUDY_MARKERS.get(target)
            if target == "findings.html#research-progress" and not contains(path, b'id="research-progress"'):
                continue
            if marker and not contains(path, marker):
                continue
            if target == "studies/s-*.html" and any(contains(path, m) for m in STUDY_MARKERS.values()):
                continue
            yield path


def shared_profiles(reference: Path, site: Path):
    """Pair public dossiers by unique current identifiers, never by a similar name.

    Read the public people index and the corresponding published JSON files only.
    All filenames are local to this check. Only aggregate counts leave it.
    """
    index = site / "data/people-index.json"
    if not index.is_file() or index.is_symlink() or not index.resolve().is_relative_to(site.resolve()):
        return
    for root in (site, reference):
        folder = root / "people"
        if not folder.is_dir() or folder.is_symlink():
            return
    people = json.loads(index.read_text(encoding="utf-8"))
    candidates = defaultdict(set)
    for person in people:
        path = person.get("html_url", "")
        if not re.fullmatch(r"people/p-[a-zA-Z0-9-]+\.html", path):
            continue
        for item in person.get("external_ids", []):
            if item.get("system", "").casefold() == "wikitree" and item.get("value"):
                candidates[item["value"].casefold()].add(path)
    if not candidates:
        return
    matches = defaultdict(list)
    for page in sorted((reference / "people").glob("*.html")):
        keys = candidates.get(page.stem.casefold(), ())
        if len(keys) != 1:
            continue
        target = site / next(iter(keys))
        files = (page, page.with_suffix(".json"), target, target.with_suffix(".json"))
        if all(p.is_file() and not p.is_symlink() for p in files):
            matches[target].append(page)
    for target, pages in matches.items():
        if len(pages) != 1:
            continue
        page = pages[0]
        old = json.loads(page.with_suffix(".json").read_text(encoding="utf-8"))
        new = json.loads(target.with_suffix(".json").read_text(encoding="utf-8"))
        key = page.stem.casefold()
        if old.get("id", "").casefold() == key and any(
            item.get("system", "").casefold() == "wikitree" and item.get("value", "").casefold() == key
            for item in new.get("external_ids", [])
        ):
            yield page, target, old, new


def profile_counts(reference: Path, site: Path, routes):
    """Separate absent data, year disagreements and differences in the recorded wording."""
    comparisons = {field: {"birth": Counter(), "death": Counter()}
                   for field in ("years", "date_text", "place_text")}

    def note(counts, before, after):
        if before is None or after is None:
            counts["neither" if before == after else "reference_only" if after is None else "reader_only"] += 1
        else:
            counts["same" if before == after else "different"] += 1

    def wording(record, field):
        value = record.get(field)
        return value if isinstance(value, str) and value.strip() else None

    groups = {"parents": "parent_links", "children": "child_links", "spouses": "spouse_links", "siblings": "sibling_links"}
    ids = {}
    reference_links, reader_links = defaultdict(set), defaultdict(set)
    bookmarks = Counter()
    has_router = present(site, "assets/route.js")
    same_name = 0
    for before, after, old, new in shared_profiles(reference, site):
        # The manifest can name a valid page and still point to the wrong
        # person. Check both the destination and the actual shortcut.
        address = before.relative_to(reference).as_posix()
        destination = after.relative_to(site).as_posix()
        if address == destination:
            bookmarks["direct"] += 1
        elif address not in routes:
            bookmarks["not_registered"] += 1
        elif routes[address] != destination:
            bookmarks["different_target"] += 1
        elif (not has_router or not present(site, address)
              or not contains(site / address, f'<a href="{after.name}"'.encode(), b'src="../assets/route.js"')):
            bookmarks["broken"] += 1
        else:
            bookmarks["redirected"] += 1
        key = old["id"].casefold()
        ids[new["id"]] = key
        same_name += bool(old.get("name") and old["name"] == new.get("name"))
        for event in ("birth", "death"):
            left, right = ((person.get("vitals") or {}).get(event) or {} for person in (old, new))
            first, second = wording(left, "date"), wording(right, "date")
            note(comparisons["years"][event], vital_year(first), vital_year(second))
            note(comparisons["date_text"][event], first, second)
            note(comparisons["place_text"][event], wording(left, "place"), wording(right, "place"))
        for person, links in ((old, reference_links), (new, reader_links)):
            for group in groups:
                for row in (person.get("relationships") or {}).get(group, []):
                    if row.get("id") and row.get("status") not in ("disproved", "contradicted"):
                        links[group].add((key, row["id"]))
    shared = set(ids.values())
    # Check each dossier's outgoing links separately. A reciprocal link in
    # the relative's dossier cannot repair a missing link on this page.
    for group, field in groups.items():
        before = {(key, other.casefold()) for key, other in reference_links[group] if other.casefold() in shared}
        after = {(key, ids[other]) for key, other in reader_links[group] if other in ids}
        comparisons[field] = {"same": len(before & after), "reference_only": len(before - after),
                              "reader_only": len(after - before)}
    return {"matched": len(shared), "same_display_name": same_name, "bookmarks": bookmarks, **comparisons}


def compare(reference: Path, site: Path):
    for root in (reference, site):
        if not (root / "index.html").is_file():
            raise ValueError("Each build needs an index.html at its root")
    routes = json.loads((site / "data/entry-points.json").read_text(encoding="utf-8"))
    groups = {}
    total = 0
    for path in documents(reference):
        name, target = classify(path.relative_to(reference).as_posix(), routes, path)
        if name not in groups:
            groups[name] = (target, Counts())
        groups[name][1].add(path)
        total += 1
    comparisons = []
    samples = {}
    # The same dossier can have an archive, notebook, findings and a
    # timeline. Count all its sections in one bounded read, even on disk.
    profiles = "people/p-*.html"
    targets = {target for target, _ in groups.values()}
    sections = {marker: Counts() for target, marker in PROFILE_MARKERS.items() if target in targets}
    if sections:
        samples[profiles] = Counts()
        for path in counterparts(site, profiles):
            samples[profiles].add(path, sections)
        samples.update({target: sections[marker] for target, marker in PROFILE_MARKERS.items() if target in targets})
    for name, (target, counts) in sorted(groups.items()):
        # Never follow a path given by a project's generated manifest outside
        # this small set of known portable pages.
        if target not in ALLOWED:
            target = None
        if target not in samples:
            workbench = Counts()
            if target:
                for path in counterparts(site, target):
                    workbench.add(path)
            samples[target] = workbench
        workbench = samples[target]
        entry = name in SECTIONS.values() and name != "/"
        route = site / entry_path(name) if entry else None
        available = bool(workbench.files and (not entry or name in routes and route.is_file()))
        comparisons.append({
            "section": name,
            "target": target,
            "available": available,
            "reference": counts.report(),
            "workbench": workbench.report(),
            "static_tags_to_review": sorted(counts.features.keys() - workbench.features.keys()),
        })
    return {
        "reference_files": total,
        "workbench_files": sum(1 for _ in documents(site)),
        "profiles": profile_counts(reference, site, routes),
        "downloads": downloads(reference, site),
        "missing": [row["section"] for row in comparisons if not row["available"]],
        "comparison": comparisons,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = compare(args.reference.resolve(), args.site.resolve())
    if args.output:
        if args.output.suffix != ".json":
            parser.error("Use a .json path outside the published site")
        if any(args.output.resolve().is_relative_to(root.resolve()) for root in (args.site, args.reference)):
            parser.error("Save the comparison outside both public readers")
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for row in report["comparison"]:
        print(f"{row['section']:<36} {row['reference']['files']:>6}  "
              f"{row['target'] or '—':<32} {'ready' if row['available'] else 'MISSING'}  "
              + " ".join(row["static_tags_to_review"]))
    print(f"{report['reference_files']:,} reference files and {report['workbench_files']:,} workbench files. "
          f"{len(report['missing'])} unmapped groups.")
    if report["profiles"]["matched"]:
        print("Shared public profiles:", json.dumps(report["profiles"], sort_keys=True))
    files = report["downloads"]
    print(f"Download checks cover {len(files['same_path'])} shared routes and {len(files['alternatives'])} "
          f"portable alternatives. {files['project_supplements']} project supplements counted separately.")
    if files["missing"]:
        print("Unavailable downloads:", ", ".join(files["missing"]))
    print("Static inventory only. Dynamic behaviour, layout and data contents need separate checks.")
    return int(bool(report["missing"]))


if __name__ == "__main__":
    raise SystemExit(main())

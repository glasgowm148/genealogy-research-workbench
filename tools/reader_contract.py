"""Keep the Glasgow page checks reproducible without storing any research in CI."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from tools.compare_reader import (
    ALLOWED, AUTHORED_PROFILE, BRANCH_LAYOUTS, ENTRY_POINTS, LEGACY, PROFILE_FOCUS, PROFILE_SECTIONS, SECTIONS,
    DOWNLOADS, TEMPLATES, classify, entry_path, present,
)
from tools.compare_rendered import SIZES, representative

CONTRACT = ROOT / "tests" / "reader-layout.json"
HEAD = ("font", "size", "weight", "line", "color")
SHELL = ("x", "y", "width", "height", "background", *HEAD)
GROUPS = {*SECTIONS.values(), *LEGACY, "Authored biographies",
          *(x[1] for x in (*TEMPLATES, *BRANCH_LAYOUTS, *PROFILE_SECTIONS))}
# A first paragraph or h2 is only comparable if it serves the same purpose
# in both templates. Keep the complete measurements in the visual review.
PROFILE_PAGES = {"People", "Authored biographies", *PROFILE_FOCUS}
CONTROL_HINTS = {"Atlas page template", "Embedded atlas", "Older atlas addresses",
                 "assets/research/atlas-standalone.html", "map/advanced.html", "onetree/"}
# A presentation has a full-bleed canvas behind its title. Its reading
# column can sit outside main. Compare its visible masthead in both builds.
PRESENTATIONS = {"Paternal-line readings", "Supplied paternal timeline", "timeline/", "timeline.html"}
# Check the heading's vertical position on fixed landing pages. A map
# toolbar, a wrapping comparison notice or an article masthead can change
# height.
LANDINGS = (set(SECTIONS.values()) | set(LEGACY)) - CONTROL_HINTS - PRESENTATIONS - {
    "map/", "compare/advanced.html", "research/transcriptions/early-families/",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tracked_groups(repo):
    """Inspect the tracked route shapes without opening a dossier or checking out the tree."""
    names = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-rz", "--name-only", "HEAD", "--", "www"], timeout=60
    ).split(b"\0")
    return {classify(name[4:].decode("utf-8", "replace"), ENTRY_POINTS)[0]
            for name in names if name.startswith(b"www/") and name.endswith(b".html")}


def reader_sources(repo):
    """Summarise tracked reader code using Git metadata only, including on a blobless clone."""
    tree = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-rz", "HEAD", "--", "tools"], timeout=60
    )
    groups = {"styles": [], "scripts": [], "builders": []}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        metadata, path = entry.split(b"\t", 1)
        if metadata.split()[1] != b"blob":
            continue
        name = path.removeprefix(b"tools/")
        if b"/" in name and not name.startswith(b"site_sources/"):
            continue
        if name.endswith(b".css"):
            group = "styles"
        elif name.endswith(b".js") and not name.startswith(b"check_"):
            group = "scripts"
        elif name.endswith(b".py") and (
            name.startswith((b"build_", b"catalogue_", b"reader_", b"render_", b"repair_", b"site_")) or
            name in (b"about_pages.py", b"finalize_site.py", b"notables_cards.py", b"profile_tree_links.py",
                     b"public_archive_links.py", b"publish_clean_urls.py", b"publish_resolved_dossiers.py",
                     b"publish_retired_record_redirects.py", b"publish_reviewed_collections.py",
                     b"publish_static_sources.py", b"publish_testament_reviews.py", b"publish_wikitree_redirect_aliases.py",
                     b"records_page.py", b"refresh_place_pages.py", b"source_collection_index.py",
                     b"source_master_index.py", b"study_place_links.py", b"sync_onetree_map_assets.py")
        ):
            group = "builders"
        else:
            continue
        groups[group].append(name + b"\0" + metadata.split()[2])
    return {key: [len(items), sha256(b"\0".join(sorted(items))).hexdigest()] for key, items in groups.items()}


def metrics(page):
    def pick(area, fields):
        values = page.get(area)
        return [values.get(k) for k in fields] if values else None
    return {**{key: pick(key, HEAD) for key in ("heading", "main", "content", "lead", "section")},
            "header": pick("header", SHELL), "rail": pick("rail", SHELL),
            "panel": pick("panel", ("background", *HEAD))}


def edges(page, area):
    box = page.get(area)
    if not box or box.get("x") is None or box.get("width") is None:
        return None
    return [box["x"], box["x"] + box["width"]]


def title_start(page, *, vertical):
    heading = page.get("heading")
    if not heading:
        return None
    if not vertical:
        return [heading["x"]]
    main = page.get("main")
    if not main or main.get("y") is None or heading.get("y") is None:
        return None
    # Anchored views can scroll before the screenshot is taken.
    return [heading["x"], heading["y"] - main["y"]]


def reference_style(section, page):
    style = metrics(page)
    # Map and tree controls occupy the full workspace and supply their
    # own gutters. Other reading pages use the content area's padding.
    column = "content"
    if section in PRESENTATIONS:
        column = "heading"
    elif section in CONTROL_HINTS:
        column = "main"
    style[column + "_edges"] = edges(page, column)
    if column != "heading" and page.get("heading"):
        style["title_start"] = title_start(page, vertical=section in LANDINGS and "y" in page["heading"])
    if section in PROFILE_FOCUS:
        style["panel_edges"] = edges(page, "panel")
    else:
        style.pop("panel")
    if section in PROFILE_PAGES:
        # A dossier may open with dates, an authored introduction or a research update.
        style.pop("lead")
        style.pop("section")
    elif section in CONTROL_HINTS and section != "assets/research/atlas-standalone.html":
        # The controls use darker help text for contrast. Compare all its
        # typography to Glasgow and check contrast separately with axe.
        lead = style.pop("lead")
        style["hint_type"] = lead[:-1] if lead else None
    return style


def snapshot(inventory, layout, repo, also_reviewed=None):
    """Keep fixed routes, portable targets, source checksums and measured CSS properties."""
    rows = {r["section"]: r["target"] for r in inventory["comparison"]}
    if (not rows or inventory["missing"] or rows.keys() != layout.keys()
            or not rows.keys() <= GROUPS or not set(rows.values()) <= ALLOWED):
        raise ValueError("A complete, classified comparison is required")
    tracked = tracked_groups(repo)
    if not tracked or not tracked <= rows.keys():
        raise ValueError("Check the tracked Glasgow paths against the full build")
    styles, groups = [], {}
    for section, target in sorted(rows.items()):
        viewports = []
        for width, _ in SIZES:
            style = reference_style(section, layout[section][str(width)]["reference"])
            if style not in styles:
                styles.append(style)
            viewports.append(styles.index(style))
        groups[section] = [target, *viewports]
    files = inventory.get("downloads", {})
    targets = set(files.get("same_path", [])) | set(files.get("alternatives", {}).values())
    if files.get("missing") or not targets <= DOWNLOADS:
        raise ValueError("Check the fixed downloads against the extended fictional reader")
    result = {"tracked": sorted(tracked), "sources": reader_sources(repo), "downloads": sorted(targets),
              "styles": styles, "groups": groups}
    if also_reviewed:
        if tracked_groups(also_reviewed) != tracked:
            raise ValueError("Both reviewed revisions must have the same tracked routes")
        other = reader_sources(also_reviewed)
        if other != result["sources"]:
            result["also_reviewed"] = other
    return result


def write_snapshot(data):
    # One line per layout and page group keeps subsequent reviews small.
    parts = ['  "tracked": ' + json.dumps(data["tracked"])]
    parts.append('  "sources": ' + json.dumps(data["sources"]))
    if "also_reviewed" in data:
        parts.append('  "also_reviewed": ' + json.dumps(data["also_reviewed"]))
    parts.append('  "downloads": ' + json.dumps(data["downloads"]))
    parts.append('  "styles": [\n    ' + ',\n    '.join(map(json.dumps, data["styles"])) + '\n  ]')
    parts.append('  "groups": {\n' + ',\n'.join(
        f'    {json.dumps(k)}: {json.dumps(v)}' for k, v in data["groups"].items()) + '\n  }')
    CONTRACT.write_text('{\n' + ',\n'.join(parts) + '\n}\n', encoding="utf-8")


def examples(site, baseline):
    entries = load(site / "data/entry-points.json")
    for key, (target, *styles) in baseline["groups"].items():
        if key not in GROUPS or target not in ALLOWED or len(styles) != len(SIZES):
            raise ValueError(f"Unknown page group or layout: {key}")
        if key in SECTIONS.values() and key != "/":
            if entries.get(key) != target or not (site / entry_path(key)).is_file():
                raise ValueError(f"Missing or changed public route: {key}")
        authored = target == AUTHORED_PROFILE or target.endswith("#source-notebook")
        path = representative(site, key, target, authored=authored)
        if not path:
            raise ValueError(f"No workbench page for {key}")
        yield key, path.relative_to(site).as_posix(), [baseline["styles"][i] for i in styles]
    for name in baseline["downloads"]:
        if name not in DOWNLOADS or not present(site, name):
            raise ValueError(f"Missing or invalid reader download: {name}")


def mismatches(page, expected):
    actual = metrics(page)
    actual["hint_type"] = actual["lead"][:-1] if actual["lead"] else None
    if page["overflow"] > 1:
        yield "horizontal overflow"
    for area, values in expected.items():
        if area.endswith("_edges") or area == "title_start":
            if values is None:
                continue
            if area == "title_start":
                measured = title_start(page, vertical=len(values) == 2)
            else:
                measured = edges(page, area.removesuffix("_edges"))
            # Browser rounding can move a boundary by a single CSS pixel.
            if not measured or any(abs(a - b) > 1 for a, b in zip(values, measured, strict=True)):
                yield f"{area}: expected {values}, received {measured}"
            continue
        # Standalone originals can gain the workbench menu. A hidden heading
        # or absent shell supplies no reference dimensions to compare against.
        if values is not None and actual[area] != values:
            yield f"{area}: expected {values}, received {actual[area]}"
        elif area == "rail" and values is None and actual[area] is not None:
            yield "unexpected sidebar"


def source_changes(sources, baseline):
    # Require one complete revision. Combining scripts from one reviewed
    # build with different builders from the other calls for a fresh review.
    if sources == baseline.get("also_reviewed"):
        return []
    first = baseline["sources"]
    return sorted(key for key in sources.keys() | first.keys() if sources.get(key) != first.get(key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, help="Check an extended fictional build")
    parser.add_argument("--glasgow", type=Path, help="Check the tracked routes of a Glasgow checkout")
    parser.add_argument("--also-reviewed", type=Path,
                        help="With --record, include a second reviewed checkout while publication is pending")
    parser.add_argument("--record", type=Path, nargs=2, metavar=("INVENTORY", "LAYOUT"),
                        help="Explicitly review a new baseline from a full local comparison")
    args = parser.parse_args()
    if args.record:
        if not args.glasgow or args.site:
            parser.error("Recording requires --glasgow and no --site")
        write_snapshot(snapshot(*map(load, args.record), args.glasgow, args.also_reviewed))
        return
    if args.also_reviewed:
        parser.error("--also-reviewed only applies when recording a baseline")
    if not args.site and not args.glasgow:
        parser.error("Select --site, --glasgow or both")
    baseline = load(CONTRACT)
    if args.glasgow:
        actual, expected = tracked_groups(args.glasgow), set(baseline["tracked"])
        if actual != expected:
            raise SystemExit(f"Glasgow route groups changed. Added {sorted(actual-expected)}, removed {sorted(expected-actual)}")
        print(f"Verified {len(actual)} tracked Glasgow route groups")
        sources = reader_sources(args.glasgow)
        changed = source_changes(sources, baseline)
        if changed:
            raise SystemExit("Glasgow reader code changed (" + ", ".join(changed) +
                             "). Compare both builds before refreshing the baseline. See docs/development.md.")
        print("Verified Glasgow reader code including " + ", ".join(f"{v[0]} {k}" for k, v in sources.items()))
    if args.site:
        print(f"Verified {len(list(examples(args.site, baseline)))} workbench page groups "
              f"and {len(baseline['downloads'])} downloads")


if __name__ == "__main__":
    main()

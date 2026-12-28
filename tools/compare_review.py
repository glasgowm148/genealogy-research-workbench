"""Join the reader inventory and viewport measurements in a local, searchable review."""

from __future__ import annotations

import argparse
from html import escape
import json
import os
from pathlib import Path
from string import Template
import sys
from urllib.parse import quote

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root), str(root / "src")]

from tools.compare_reader import PROFILE_FOCUS
from tools.compare_rendered import SIZES, capture_name, differences, sample_pairs

LABELS = {"x": "left", "y": "top", "line": "line height", "size": "font size", "visibility": "visible"}


def table(column, rows):
    def show(value):
        if value is None:
            return "—"
        return escape(str(round(value, 2) if isinstance(value, float) else value))

    cells = "".join("<tr>" + "".join(f"<td>{show(x)}</td>" for x in row) + "</tr>" for row in rows)
    if not cells:
        return ""
    return (f"<table><thead><tr><th>{column}</th><th>Glasgow</th><th>Workbench</th></tr></thead>"
            f"<tbody>{cells}</tbody></table>")


def viewport(width, item):
    left, right = item["reference"], item["reader"]
    tags, changes = [], []
    for area, keys in differences(left, right).items():
        if area in ("header", "content", "heading", "panel") and "width" in keys:
            tags.append("Width")
        if area in ("heading", "lead", "section") and ("font" in keys or "size" in keys):
            tags.append("Type")
        for key in keys:
            values = ["Yes" if side.get(area) else "No" for side in (left, right)] if key == "visibility" else [
                side[area].get(key) for side in (left, right)
            ]
            changes.append((area.capitalize() + " " + LABELS.get(key, key), *values))
    counts = [(key, left["counts"].get(key, 0), right["counts"].get(key, 0))
              for key in sorted(left["counts"].keys() | right["counts"].keys())
              if left["counts"].get(key) or right["counts"].get(key)]
    caption = " · ".join(sorted(set(tags))) or ("Other details" if changes else "Same measures")
    body = table("Difference", changes) + table("Elements", counts)
    return caption, f"<section><h3>{width} px</h3>{body}</section>"


def review(reference, site, inventory, layout, output, *, receipt=None, archive=None, screenshots=None, name="the workbench"):
    reference, site = reference.resolve(), site.resolve()
    if (output.suffix != ".html" or output.is_symlink()
            or any(output.resolve().is_relative_to(p) for p in (reference, site))):
        raise ValueError("Choose an HTML file outside both public readers")
    directory = output.resolve().parent

    def href(path):
        if not path.is_file():
            raise ValueError(f"Missing local file {path.name}")
        return quote(Path(os.path.relpath(path.resolve(), directory)).as_posix(), safe="/")

    def load(path):
        return json.loads(path.read_text(encoding="utf-8"))

    report, views = load(inventory), load(layout)
    groups = report["comparison"]
    widths = [str(w) for w, _ in SIZES]
    if (report["missing"] or not groups or {group["section"] for group in groups} != set(views)
            or any(set(items) != set(widths) for items in views.values())):
        raise ValueError("Complete the inventory and both viewport checks for every page group")
    cards = {"Glasgow HTML files": report["reference_files"], "Workbench HTML files": report["workbench_files"],
             "Page groups": len(groups), "Paired views": len(groups) * len(widths)}
    if files := report.get("downloads"):
        total = len(set(files["same_path"]) | set(files["alternatives"].values()))
        cards["Downloads available"] = total - len(files["missing"])
        if files["missing"]:
            cards["Downloads missing"] = len(files["missing"])
        cards["Project supplements"] = files["project_supplements"]
    links = {"Open " + name: site / "index.html", "File inventory": inventory, "Layout measurements": layout}
    if archive:
        links["Download offline ZIP"] = archive
    if receipt:
        checks = load(receipt)
        expected = {f"test_rendered_reader.{key}.{w}" for key in views for w in widths}
        passed = set(checks["passed_test_ids"])
        if not checks["complete"] or checks.get("test_failures") or checks.get("skipped") or not passed >= expected:
            raise ValueError("Browser receipt lacks completed tests for this comparison")
        cards["Browser tests passed"] = len(passed - expected)
        links["Browser checks"] = receipt

    examples = {key: path for key, _, path in sample_pairs(reference, site)}
    if examples.keys() != views.keys():
        raise ValueError("Page groups have changed since the browser comparison")
    if screenshots is not None:
        if screenshots.is_symlink() or any(screenshots.resolve().is_relative_to(p) for p in (reference, site)):
            raise ValueError("Keep local captures outside both public readers")
        screenshots = screenshots.resolve()
    rows = []
    for group in groups:
        key = group["section"]
        path = site / examples[key]
        if not path.resolve().is_relative_to(site):
            raise ValueError("Example outside the workbench build")
        url = href(path) + ("#" + PROFILE_FOCUS[key] if key in PROFILE_FOCUS else "")
        captions, panels = zip(*(viewport(w, views[key][w]) for w in widths))
        tags = " ".join(captions).lower()
        headings = "".join(f"<span>{caption}</span>" for caption in captions)
        controls = ""
        if screenshots is not None:
            images = {}
            for w in widths:
                for side in ("reference", "reader"):
                    filename = capture_name(key, w, side)
                    image = screenshots / filename
                    if views[key][w][side].get("viewport") != filename or image.is_symlink():
                        raise ValueError(f"Unexpected capture for {key} at {w} px")
                    images[f"{side}{w}"] = href(image)
            controls = (f'<button class="compare" data-images="{escape(json.dumps(images))}" '
                        f'aria-label="Compare {escape(key)} screenshots" aria-haspopup="dialog">Compare</button>')
        rows.append(
            f'<article data-match="{tags}"><details><summary><span>{escape(key)}</span>'
            f'<span>{group["reference"]["files"]:,}</span>{headings}</summary>'
            f'<p>Workbench template <code>{escape(group["target"])}</code></p>'
            f'<div class="grid">{"".join(panels)}</div></details>'
            f'<div class="actions">{controls}<a href="{url}" aria-label="View the {escape(key)} example">View ↗</a></div></article>'
        )
    template = Template(Path(__file__).with_name("reader_review.html").read_text(encoding="utf-8"))
    html = template.substitute(
        name=escape(name), rows="\n".join(rows),
        instructions=('<p>Choose <strong>Compare</strong> to see the local screenshots side by side or use the slider '
                      'to compare the same area. Only the selected pair loads. Keep these captures private.</p>'
                      if screenshots is not None else ""),
        cards="".join(f"<div><b>{value:,}</b>{label}</div>" for label, value in cards.items()),
        links="".join(f'<a href="{href(p)}">{escape(label)}</a>' for label, p in links.items()),
        overflow=max(int(item["reader"]["overflow"]) for pair in views.values() for item in pair.values()),
    )
    directory.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("reference", "site", "inventory", "layout", "output", "receipt", "archive", "screenshots"):
        parser.add_argument("--" + arg, type=Path, required=arg not in {"receipt", "archive", "screenshots"})
    parser.add_argument("--name", default="the workbench")
    args = parser.parse_args()
    try:
        review(**vars(args))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

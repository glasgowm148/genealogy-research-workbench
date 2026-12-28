"""Check every public workbench dossier, including people absent from the comparison site."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re


class ProfileError(ValueError):
    """Report the failed check without including a name, identifier or path."""


def require(condition, message):
    if not condition:
        raise ProfileError(message)


def read(path):
    require(path.is_file() and not path.is_symlink(), "Missing or linked profile file")
    return json.loads(path.read_text(encoding="utf-8"))


def profile_path(pid):
    return "people/p-" + sha256(pid.encode("utf-8")).hexdigest() + ".html"


def check_addresses(root, entries):
    """Account for every generated person page, including old bookmarks after merges."""
    current = set()
    former = {}
    for entry in entries:
        path = profile_path(entry["id"])
        require(entry["html_url"] == path, "Profile has the wrong address")
        current.add(path)
        for previous in entry["alternate_ids"]:
            old = profile_path(previous)
            require(old not in former, "Ambiguous former profile address")
            former[old] = path
    require(current.isdisjoint(former), "Former address belongs to an active profile")
    pages = {"people/" + p.name for p in (root / "people").glob("p-*.html")
             if re.fullmatch(r"p-[a-f0-9]{64}\.html", p.name)}
    require(current.union(former) == pages, "Index and profile pages differ")
    manifest = root / "data/redirects.json"
    if former or manifest.exists() or manifest.is_symlink():
        require(read(manifest) == former, "Redirect map differs from former IDs")
    for old, target in former.items():
        stub = root / old
        require(stub.is_file() and not stub.is_symlink(), "Missing or linked profile redirect")
        html = stub.read_text(encoding="utf-8")
        destination = Path(target).name
        require(f'<meta http-equiv="refresh" content="0; url={destination}">' in html
                and f'<a href="{destination}">' in html, "Former profile redirects to the wrong person")
    return len(former)


def check_family(entry, profile, network, people):
    """Check the same relatives are reachable from all three public downloads."""
    relations = profile["relationships"]
    require(relations == profile["presentation"]["relationships"], "Dossier presentation differs")
    relatives = defaultdict(list)
    for row in network["relationships"]:
        relatives[row["relationship"]].append(row)
    derived = 0
    fields = {"parents": "parent", "children": "child", "siblings": "sibling", "spouses": "spouse"}
    inverse = {"parents": "child", "children": "parent", "siblings": "sibling", "spouses": "spouse"}
    require(fields.keys() <= relations.keys(), "Incomplete family groups")
    require(relatives.keys() <= relations.keys(), "Unexpected family network links")
    for group, rows in relations.items():
        require(rows == relatives[group], "Network and dossier relationships differ")
        active = {}
        for row in rows:
            other = people[row["id"]]
            require(row["relationship"] == group and other["id"] != entry["id"], "Invalid relative")
            require({row["subject_id"], row["object_id"]} == {entry["id"], other["id"]},
                    "Relationship endpoints differ")
            claims = row.get("claim_ids")
            require(isinstance(claims, list) and all(isinstance(c, str) and c for c in claims),
                    "Invalid relationship claims")
            require(row["url"] == other["html_url"] and all(row[key] == other[key]
                    for key in ("name", "json_url", "network_url")), "Relative points to the wrong profile")
            if row["status"] != "disproved":
                active[other["id"]] = other["name"]
                if group in inverse:
                    require(entry["id"] in other[inverse[group] + "_ids"], "Missing reciprocal family link")
            if row.get("relationship_source") == "shared_parent":
                parents = set(entry["parent_ids"]).intersection(other["parent_ids"])
                require(group == "siblings" and parents and sorted(parents) == row["shared_parent_ids"],
                        "Sibling link has no matching set of public parents")
                require(row["status"] == "unknown" and not claims
                        and "assessment_url" not in row and "relationship_id" not in row,
                        "Derived sibling link has an assessment")
                derived += 1
            if len(claims) == 1:
                require(row.get("claim_id") == claims[0], "Relationship claim shorthand differs")
            else:
                require("claim_id" not in row, "Relationship claim shorthand is ambiguous")
        if group in fields:
            for suffix, values in (("_ids", list(active)), ("_names", list(active.values()))):
                key = fields[group] + suffix
                require(entry[key] == profile[key] == values, "Family list differs from dossier")
    # Even if all downloads omit the same sibling, the parents' own lists
    # still provide an independent check. Keep recorded rejections visible.
    siblings = {row["id"] for row in relations["siblings"]}
    for parent in entry["parent_ids"]:
        require(set(people[parent]["child_ids"]) - {entry["id"]} <= siblings, "Missing sibling via public parent")
    return len(network["relationships"]), derived


def check_profiles(site: Path, expected: int | None = None):
    """Read one family at a time. Only the input root may be a symbolic link."""
    root = site.resolve()
    for folder in (root / "data", root / "people"):
        require(folder.is_dir() and not folder.is_symlink(), "Missing or linked reader directory")
    try:
        entries = read(root / "data/people-index.json")
        people = {row["id"]: row for row in entries}
        require(len(entries) == len(people), "Duplicate profile ID")
        require(expected is None or len(people) == expected, "Unexpected profile count")
        redirects = check_addresses(root, entries)
        for entry in entries:
            stem = entry["html_url"].removesuffix(".html")
            require(entry["json_url"] == stem + ".json" and entry["network_url"] == stem + ".network.json",
                    "Unexpected profile download address")
        # The searchable index adds fields to the downloadable directory.
        # Compare by ID because the two lists need not have the same order.
        directory = read(root / "data/people.json")
        require(len(directory) == len(entries) and {row["id"] for row in directory} == people.keys()
                and all(people[row["id"]][k] == v for row in directory for k, v in row.items()),
                "People directory and index differ")
        del directory
        links = derived = 0
        for pid, entry in people.items():
            page = root / entry["html_url"]
            require(page.is_file() and not page.is_symlink(), "Missing or linked profile page")
            tag = f'<body data-view="person" data-person-id="{escape(pid)}"'
            require(tag in page.read_text(encoding="utf-8"), "HTML page belongs to another person")
            profile = read(page.with_suffix(".json"))
            network = read(page.with_suffix(".network.json"))
            require(all(entry[key] == profile[key] == network["person"][key]
                        for key in ("id", "name", "html_url", "json_url", "network_url")),
                    "Downloads and index identify different profiles")
            require(entry["alternate_ids"] == profile["alternate_ids"], "Former IDs differ from dossier")
            total, siblings = check_family(entry, profile, network, people)
            links += total
            derived += siblings
        return {"profiles": len(people), "former_profile_redirects": redirects,
                "relationship_rows": links, "shared_parent_links": derived}
    except (KeyError, TypeError, AttributeError, UnicodeError, json.JSONDecodeError, OSError):
        raise ProfileError("Unreadable or incomplete public profile data") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--expected", type=int, help="Require exactly this many public profiles")
    args = parser.parse_args()
    try:
        print(json.dumps(check_profiles(args.site, args.expected)))
    except ProfileError as error:
        raise SystemExit(str(error)) from None

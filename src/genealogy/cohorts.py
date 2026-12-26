"""Small, shared inputs for statistics and research progress, from the public view."""

from __future__ import annotations

from typing import Any, Callable

from .directories import script_data, short
from .labels import relationship_label


def sex_label(value: str | None) -> str:
    return {"male": "Male", "m": "Male", "female": "Female", "f": "Female"}.get(
        (value or "").strip().casefold(), value or ""
    )


SCORES = {"documented": 3, "probable": 2, "possible": 1, "unknown": 0, "disproved": -1}


def _role(link, parent_row):
    role = link["kind"].casefold()
    if role in {"father", "mother"}:
        return role
    return {"Male": "father", "Female": "mother"}.get(parent_row[6], "parent")


def parent_edges(
    rows: list[list],
    links: list[dict],
    grades: dict,
    rejected: Callable[[dict[str, Any]], bool],
) -> list[list]:
    """Refer to a person by row number within this file. No private ids or inferred dates."""
    position = {row[0]: i for i, row in enumerate(rows)}
    edges = []
    for link in links:
        if rejected(link):
            continue
        child, parent = position[link["subject_id"]], position[link["object_id"]]
        if child == parent:
            continue
        role = _role(link, rows[parent])
        grade = grades.get(link.get("grade"), {}).get("confidence") or link.get("confidence")
        score = SCORES.get(grade, 0)
        edges.append([child, parent, role, score, relationship_label(link, grades)])
    return edges


def index(rows, edges, findings, urls, history, networks, parent_links, grades) -> str:
    positions = {row[0]: i for i, row in enumerate(rows)}
    parents = {link["id"]: link for link in parent_links}

    def score(label):
        return SCORES.get(grades.get(label, {}).get("confidence") or label)

    def assessments(finding):
        # A disclosed reassessment can include a link that has since been disproved.
        # Never reconstruct a previous rating from the current network.
        for change in finding.get("changes", []):
            link = parents.get(change["record_id"])
            if not link or link["subject_id"] == link["object_id"]:
                continue
            before, after = score(change.get("before")), score(change["after"])
            if after is None or (change.get("before") and before is None):
                continue
            child, parent = positions[link["subject_id"]], positions[link["object_id"]]
            yield [child, parent, _role(link, rows[parent]), before, after]

    log = []
    for finding in findings:
        date = finding["recorded_on"]
        log.append([date, short(finding["conclusion"], 130), urls[finding["id"]],
                    len(finding.get("changes", [])), list(assessments(finding))])
    data = {"people": rows, "links": edges, "findings": log, "history": history,
            "networks": {k: v for k, v in networks.items() if k != "current"}}
    return "window.GENEALOGY_COHORTS=" + script_data(data) + ";\n"

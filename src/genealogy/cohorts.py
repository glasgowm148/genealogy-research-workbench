"""Small, shared inputs for statistics and research progress, from the public view."""

from __future__ import annotations

from typing import Any, Callable

from .directories import script_data, short
from .labels import relationship_label


def sex_label(value: str | None) -> str:
    return {"male": "Male", "m": "Male", "female": "Female", "f": "Female"}.get(
        (value or "").strip().casefold(), value or ""
    )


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
        role = link["kind"].casefold()
        if role not in {"father", "mother"}:
            role = {"Male": "father", "Female": "mother"}.get(rows[parent][6], "parent")
        grade = grades.get(link.get("grade"), {}).get("confidence") or link.get("confidence")
        score = {"documented": 3, "probable": 2, "possible": 1}.get(grade, 0)
        edges.append([child, parent, role, score, relationship_label(link, grades)])
    return edges


def index(rows, edges, findings, urls, history, networks) -> str:
    log = []
    for finding in findings:
        date = finding["recorded_on"]
        log.append([date, short(finding["conclusion"], 130), urls[finding["id"]], len(finding.get("changes", []))])
    data = {"people": rows, "links": edges, "findings": log, "history": history,
            "networks": {k: v for k, v in networks.items() if k != "current"}}
    return "window.GENEALOGY_COHORTS=" + script_data(data) + ";\n"

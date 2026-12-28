"""Small, shared inputs for statistics and research progress, from the public view."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from .directories import script_data, short
from .labels import assessment_label, parent_role, relationship_label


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


def _replacements(assessments, links, rows):
    """Pair an explicitly withdrawn birth parent with a new one in the same finding.

    A confidence change, a different pedigree or several alternatives do not
    establish a one-for-one reassignment. Keep those assessments separate.
    """
    roles = defaultdict(list)
    for i, (change, link) in enumerate(zip(assessments, links)):
        child, parent, role, before, after = change
        if parent_role(link, rows[parent][6]) in {"Father", "Mother"}:
            roles[child, role].append(i)
    pairs = []
    for indices in roles.values():
        if len(indices) != 2:
            continue
        old, new = sorted(indices, key=lambda i: assessments[i][4])
        _, previous, _, before, withdrawn = assessments[old]
        _, current, _, initial, after = assessments[new]
        if (previous != current and before is not None and before >= 0 and withdrawn == -1
                and initial is None and after >= 0):
            pairs.append([old, new])
    return pairs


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
            # A repeat review remains a finding on its own date, but it
            # isn't a second change. Preserve the original first assessment,
            # a different named grade and changes in percentage alone.
            if (change.get("before") == change["after"] and change.get("before_estimate") is not None
                    and change["before_estimate"] == change.get("after_estimate")):
                continue
            child, parent = positions[link["subject_id"]], positions[link["object_id"]]
            # Preserve only the public finding's historical wording and estimates.
            # The current link's estimate cannot fill a gap in this history.
            detail = {key: change[key] for key in ("before_estimate", "after_estimate") if change.get(key) is not None}
            for side in ("before", "after"):
                if change.get(side) in grades:
                    detail[side] = assessment_label(change[side], grades)
            if change.get("note"):
                detail["note"] = short(change["note"], 240)
            yield [child, parent, _role(link, rows[parent]), before, after], link, detail

    log, undated = [], []
    for finding in findings:
        date = finding.get("recorded_on")
        changes, links, details = [], [], {}
        for assessment, link, detail in assessments(finding):
            if detail:
                details[len(changes)] = detail
            changes.append(assessment)
            links.append(link)
        if not date and not changes:
            continue
        entry = [date, short(finding["conclusion"], 130), urls[finding["id"]], len(finding.get("changes", [])), changes]
        pairs = _replacements(changes, links, rows) if len(changes) >= 2 else []
        if pairs or details:
            entry.append(pairs)
        if details:
            entry.append(details)
        (log if date else undated).append(entry)
    data = {"people": rows, "links": edges, "findings": log, "history": history,
            "networks": {k: v for k, v in networks.items() if k != "current"}}
    if undated:
        data["undated"] = undated
    return "window.GENEALOGY_COHORTS=" + script_data(data) + ";\n"

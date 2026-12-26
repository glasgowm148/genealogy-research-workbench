"""Open a public study with its account, its locality or its county map."""
from __future__ import annotations

from .directories import text


def layout(row: dict) -> str:
    """Only an explicit editorial designation changes the reading layout."""
    kind = " ".join(str(row.get("kind") or "").lower().replace("_", " ").replace("-", " ").split())
    if kind in ("county", "county study"):
        return "county"
    if kind in ("place", "place study"):
        return "place"
    return "document"


def opening(row: dict, *, meta: str, stats: str, rationale: str, locator: str,
            has_timeline: bool, has_evidence: bool) -> str:
    """Keep the stats at the boundary between the introduction and the reading."""
    variant = layout(row)
    back = '<p class="back-link"><a href="../studies.html">← Studies</a></p>'
    title = f'<h1>{text(row["title"])}</h1>'
    lead = f'<p class="lead">{text(row["summary"])}</p>' if row.get("summary") else ""
    info = f'<p class="study-meta">{meta}</p>'
    actions = []
    if row.get("body"):
        actions.append('<a class="button" href="#study-story">Read the full study →</a>')
    if has_evidence:
        actions.append('<a href="#study-evidence">People and records</a>')
    if has_timeline:
        actions.append('<a href="#study-timeline">Dated events</a>')
    links = ('<nav class="reader-links" aria-label="Explore the study">' + "".join(actions) + '</nav>') if actions else ""
    if variant == "county":
        intro = (
            '<div class="county-introduction"><p class="eyebrow"><a href="../branches.html">Families &amp; places</a>'
            ' <span aria-hidden="true">/</span> County study</p>' + title + lead + links + info + back + '</div>'
        )
        head = f'<header class="study-opening" id="county-study">{intro}{locator}</header>'
        locator = ""
    elif variant == "place":
        head = (
            '<header class="study-opening" id="place-study">' + back + '<p class="eyebrow">Place study</p>'
            + title + lead + info + links + '</header>'
        )
    else:
        head = (
            '<header class="study-opening" id="document-study"><p class="eyebrow">Research study</p>'
            + title + lead + '<div class="study-summary">' + back + info + '</div></header>'
        )
    question = ('<h2>Why this study</h2>' + rationale) if rationale else ""
    if question or locator:
        columns = " with-map" if locator and question else ""
        question = f'<div class="study-question">{question}</div>' if question else ""
        return head + stats + f'<div class="study-header{columns}">{question}{locator}</div>'
    return head + stats

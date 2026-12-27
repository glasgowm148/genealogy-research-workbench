"""Open a public study with its account, its locality or its county map."""
from __future__ import annotations

from collections import defaultdict

from .directories import text


def _kind(row: dict) -> str:
    return " ".join(str(row.get("kind") or "").lower().replace("_", " ").replace("-", " ").split())


def notebook_guides(studies, people, urls, prose, locator) -> dict[str, str]:
    """Keep the author's reading with a single subject, ahead of the original records."""
    accounts = defaultdict(list)
    for sid, row in studies.items():
        if not row.get("body") or _kind(row) not in {"biography", "biographical study", "source notebook"}:
            continue
        subjects = {rid for rid in row.get("related_ids", []) if rid in people}
        if len(subjects) == 1:
            accounts[subjects.pop()].append(sid)

    guides = {}
    for pid, ids in accounts.items():
        sections = []
        linked = [rid for sid in ids for rid in studies[sid].get("related_ids", [])]
        places = locator(pid, linked)
        for sid in sorted(ids, key=lambda key: (studies[key].get("updated_on") or "", key), reverse=True):
            row = studies[sid]
            target = "notebook-" + urls[sid].split("/")[-1].removesuffix(".html")
            status = " · ".join(str(v) for v in (row.get("status"), row.get("updated_on")) if v)
            sections.append(f'<section class="notebook-account" aria-labelledby="{target}">'
                            f'<h4 id="{target}">{text(row["title"])}</h4>'
                            f'<p class="meta"><a href="../{text(urls[sid])}">Open the study</a>'
                            + (f' · {text(status)}' if status else "") + '</p>'
                            + prose(row["body"], "../", target, heading_offset=4)
                            + (places if not sections else "") + '</section>')
        guides[pid] = "".join(sections)
    return guides


def layout(row: dict) -> str:
    """Only an explicit editorial designation changes the reading layout."""
    kind = _kind(row)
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

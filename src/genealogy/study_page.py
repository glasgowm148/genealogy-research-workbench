"""Open a public study with its account, its locality or its county map."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .directories import link, short, text
from .editorial import correction_link
from .labels import CONFIDENCE, OUTSTANDING, assessment_anchor, assessment_label, status_label


def _kind(row: dict) -> str:
    return " ".join(str(row.get("kind") or "").lower().replace("_", " ").replace("-", " ").split())


@dataclass
class Notebook:
    sections: list[str]
    related_ids: list[str]


def notebook_guides(studies, people, urls, prose, locator) -> dict[str, Notebook]:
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
        guides[pid] = Notebook(sections, linked)
    return guides


def layout(row: dict) -> str:
    """Only an explicit editorial designation changes the reading layout."""
    kind = _kind(row)
    if kind in ("county", "county study"):
        return "county"
    if kind in ("place", "place study"):
        return "place"
    return "document"


def map_xy(longitude: float, latitude: float) -> tuple[float, float]:
    """Use the same equirectangular coordinates for outlines and markers."""
    return (longitude + 180) * 960 / 360, (90 - latitude) * 480 / 180


def study_boundaries(places, members) -> tuple[str, str, list[tuple[float, float]]]:
    """Draw only supplied rings, with the index of the matching focusable marker."""
    paths, points, credits = [], [], {}
    bands = [(0, "0"), (1, "1–9"), (10, "10–19"), (20, "20–39"), (40, "40+")]
    omitted = 0
    for index, place in enumerate(places):
        boundary = place.get("public_boundary")
        if not boundary:
            continue
        polygons = boundary["coordinates"]
        if boundary["type"] == "Polygon":
            polygons = [polygons]
        if len(points) + sum(len(ring) for polygon in polygons for ring in polygon) > 16_000:
            omitted += 1
            continue
        count = len(members[place["id"]])
        band = max(n for n, _ in bands if n <= count)
        title = text(place["name"]) + f' · {count:,} ' + ("profile" if count == 1 else "profiles")
        credits[boundary["credit"]] = None
        for polygon in polygons:
            commands = []
            for ring in polygon:
                xy = [map_xy(*p) for p in ring]
                points.extend(xy)
                commands.append("M" + "L".join(f"{x:.6f},{y:.6f}" for x, y in xy[:-1]) + "Z")
            paths.append(f'<path data-boundary="{index}" data-band="{band}" aria-hidden="true" fill-rule="evenodd" '
                         f'd="{"".join(commands)}"><title>{title}</title></path>')
    if not paths:
        return "", "", []
    legend = "".join(f'<span data-band="{n}">{label}</span>' for n, label in bands)
    notes = "".join(f'<small>{text(credit)}</small>' for credit in credits)
    if omitted:
        notes += f"<small>{omitted:,} additional areas are shown as points only.</small>"
    key = f'<div class="boundary-key">Profiles in this study {legend}{notes}</div>'
    return "".join(paths), key, points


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
            + title + lead + info
            + '<p class="study-guide"><a href="../evidence.html#study-scale">How to read the evidence</a></p>'
            + links + '</header>'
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


def ladder(items: list[tuple[str, str, str, str]], grades: dict) -> str:
    """Compare only recorded assessments. A study's own status does not grade its members."""
    if not items:
        return ""
    grouped = defaultdict(list)
    for value, href, title, context in items:
        grouped[value].append(f'<li><small>{text(context)}</small>{link(href, short(title))}</li>')

    def confidence(value):
        return grades[value]["confidence"] if value in grades else value

    order = {value: i for i, value in enumerate(CONFIDENCE)}
    columns = []
    for value in sorted(grouped, key=lambda key: order.get(confidence(key), len(order))):
        guide = link("../evidence.html#" + assessment_anchor(value, grades), assessment_label(value, grades))
        columns.append(f'<article data-level="{text(confidence(value))}"><h3>{guide}</h3>'
                       f'<ul>{"".join(grouped[value])}</ul></article>')
    return ('<section id="study-ladder"><h2>How much can we say?</h2>'
            '<p>Each assessment applies to the statement or link below it. Follow the link to check the evidence.</p>'
            f'<div class="study-ladder">{"".join(columns)}</div></section>')


def gaps(row, questions, *, routes, page, record_routes, people) -> str:
    """Link to each question's own public record and prefill its local correction outline."""
    cards = []
    for q in questions:
        if str(q.get("status") or "open").casefold() not in OUTSTANDING:
            continue
        title = q["question"]
        label = link("../" + record_routes[q["id"]], title)
        subject = list(dict.fromkeys(rid for rid in q.get("related_ids", []) if rid in people))
        priority = f'{q["priority"]} priority · ' if q.get("priority") else ""
        status = priority + status_label(q.get("status") or "open")
        details = "".join(f'<p><strong>{words}</strong> {text(q[key])}</p>' for key, words in
                          (("resolves", "What would answer this"), ("next_record", "Next record to check")) if q.get(key))
        cards.append((title, label, status, details, subject[0] if len(subject) == 1 else None))
    heading = "What would settle it" if cards else "Records still to inspect"
    for item in row.get("next_records", []):
        if isinstance(item, str) and item.strip():
            cards.append((item, text(item), "Record to check", "", None))
    if not cards:
        return ""
    output = []
    for i, (title, label, status, details, person) in enumerate(cards, 1):
        anchor = f"research-gap-{i}"
        action = correction_link(routes, f"{page}#{anchor}", label="Have a record for this question?",
                                 study=row["title"], question=title, person=person)
        output.append(f'<li id="{anchor}"><span aria-hidden="true">{i:02}</span><div>'
                      f'<small>{text(status)}</small><h3>{label}</h3>{details}{action}</div></li>')
    return (f'<section id="study-gaps"><h2>{heading}</h2>'
            f'<ol class="next-records">{"".join(output)}</ol></section>')

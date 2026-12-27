"""A chapter reader for published DNA studies, branches and documentary evidence."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from .directories import cards, link, script_data, short, text
from .labels import parent_role, relationship_label

if TYPE_CHECKING:
    from .reader import Reader

CHAPTERS = {
    "overview": "The family story",
    "origins": "Origins and dates",
    "mutation-tree": "Branch structure",
    "roots": "People and placements",
    "compare": "Compare lines",
    "str-network": "Branch matrix",
    "snp-splits": "Branch splits",
    "sapp-model": "Placement models",
    "next-steps": "Next steps",
    "sources": "Sources and methods",
}
# The evidence reader starts with the people. The guided edition introduces
# the history first and then brings the reader to the same placements.
EVIDENCE_ORDER = ("roots", "compare", "mutation-tree", "str-network", "sapp-model",
                  "snp-splits", "origins", "overview", "next-steps", "sources")
STUDY_TYPES = {
    "dna": "overview", "dna-origins": "origins", "dna-timeline": "origins", "dna-inheritance": "mutation-tree",
    "dna-matches": "roots", "dna-comparison": "compare", "dna-str": "str-network",
    "dna-snp": "snp-splits", "dna-sapp": "sapp-model", "dna-priorities": "next-steps",
    "dna-methods": "sources",
}


TIMELINE_KEY = (
    '<ul class="lineage-key" role="list"><li>Branch evidence</li><li>History and sources</li>'
    '<li>Related branches</li></ul>'
)


def timeline_opening(section: str, lead: str) -> str:
    return (
        '<header class="timeline-opening"><h1>The paternal-line timeline.</h1>'
        f'<p class="eyebrow">{text(section)} · Paternal branches and family history</p>'
        f'<p class="lead">{text(lead)}</p>'
        '<p class="line-caution"><strong>How to read this timeline.</strong> '
        'The dates belong to the published branch model. A family record can help place someone on a branch, '
        'but it cannot establish which markers they carried. The study author has interpreted the locations.</p>'
        + TIMELINE_KEY
        + '<a data-lineage-switch href="paternal-lineage.html">Open lineage presentation →</a></header>'
    )


def chapter(study):
    return STUDY_TYPES.get(str(study.get("kind") or "").strip().casefold())


def fathers(reader: Reader, parent_links, sex, rejected):
    """Walk only documented roles reachable from a placement. Keep alternatives and cycles."""
    by_child = defaultdict(list)
    for row in parent_links:
        if rejected(row) or row["kind"].casefold() in {"mother", "adoptive_parent"}:
            continue
        role = "m" if row["kind"].casefold() == "father" else sex.get(row["object_id"])
        if parent_role(row, role) == "Father":
            by_child[row["subject_id"]].append(row)
    queue = [person[0] for branch in reader.branch_model for person in branch["people"]]
    seen, rows = set(), []
    while queue:
        pid = queue.pop()
        if pid in seen:
            continue
        seen.add(pid)
        for row in by_child[pid]:
            other = row["object_id"]
            rows.append({
                "child": pid, "parent": other, "name": reader.label(other), "profile": reader.urls[other],
                "relationship": reader.urls[row["id"]], "assessment": relationship_label(row, reader.config.grades),
            })
            queue.append(other)
    return rows


def reading(reader: Reader, study: dict) -> dict:
    return {
        "title": study["title"], "status": study["status"], "updated_on": study.get("updated_on"),
        "url": reader.urls[study["id"]], "chapter": chapter(study), "summary": study.get("summary"),
        "rationale": study.get("rationale"), "conclusion": study.get("conclusion"),
        "kind": study.get("kind"), "limitations": study.get("limitations"),
        "next_records": study.get("next_records", []),
        "references": [{"url": reader.urls[key], "label": reader.label(key)}
                       for key in study.get("related_ids", []) if key in reader.urls],
        "groups": [{"title": g["title"], "note": g.get("note"), "id": g["id"],
                    "members": reader.links(g.get("member_ids", []), len(g.get("member_ids", [])))}
                   for g in study.get("groups", [])],
        "links": [{"from": edge["from"], "to": edge["to"], "status": edge.get("status"), "note": edge.get("note"),
                   "confidence": reader.config.grades.get(edge["status"], {}).get("confidence", edge["status"]),
                   **{k: edge[k] for k in ("reported_distance", "compared_markers") if k in edge},
                   "evidence": reader.links(edge.get("evidence_ids", []), len(edge.get("evidence_ids", [])))}
                  for edge in study.get("links", [])],
    }


def documentary_rows(reader: Reader) -> list[dict]:
    """Only explicit links to published studies count. A shared surname or subject is insufficient."""
    studies = {sid: study for sid, study in reader.studies.items() if chapter(study)}
    if not studies:
        return []
    findings = {row["id"] for row in reader.project["findings"]}
    linked = defaultdict(list)
    for sid, study in studies.items():
        for rid in study.get("related_ids", []):
            if rid in findings:
                linked[rid].append(sid)
    rows = []
    for finding in reader.project["findings"]:
        fid = finding["id"]
        related = finding.get("related_ids", [])
        contexts = dict.fromkeys([*linked.get(fid, []), *(rid for rid in related if rid in studies)])
        if not contexts:
            continue
        rows.append({
            "date": finding.get("recorded_on"), "status": finding["status"],
            "finding": short(finding["conclusion"], 380), "url": reader.urls[fid],
            "limits": short(finding.get("limitations"), 300),
            "study_limits": [[reader.urls[sid], short(studies[sid]["limitations"], 240)]
                             for sid in contexts if studies[sid].get("limitations")],
            "people": reader.links([rid for rid in related if rid in reader.people], len(related)),
            "studies": reader.links(contexts, len(contexts)),
        })
    return sorted(rows, key=lambda row: row["date"] or "", reverse=True)


TERMS = (
    '<details class="line-guide" id="story-reading"><summary>Four terms used in this guide</summary>'
    '<dl><dt>Haplogroup</dt><dd>A named branch on the paternal tree. Several surnames can share a branch.</dd>'
    '<dt>TMRCA</dt><dd>Time to the most recent common ancestor. An estimate for a group of lines '
    'can span many generations.</dd>'
    '<dt>STR distance</dt><dd>A reported measure of difference between two lines. '
    'Check how many markers the study compared before reading the distance.</dd>'
    '<dt>Kit</dt><dd>A test sample identified by its provider. A family record must still connect '
    'the person who tested to the ancestor named in a study.</dd></dl></details>'
)


def build(reader: Reader, parent_links, sex, rejected):
    branches = reader.branch_model
    studies = [reading(reader, s) for s in reader.studies.values() if chapter(s)]
    studies.sort(key=lambda s: s["updated_on"] or "", reverse=True)
    register = documentary_rows(reader)
    lines = {"studies": studies, "parents": fathers(reader, parent_links, sex, rejected), "findings": register}
    ledger = (
        '<details class="line-guide" id="story-surname"><summary>Documentary findings and open questions '
        f'({len(register):,})</summary>'
        '<p>These findings are linked directly to the published studies. Open a finding for the full wording '
        'and evidence. Dates show when researchers recorded their conclusions.</p>'
        '<div data-line-register></div><noscript><a href="findings-by-study.html">Browse findings by study</a></noscript>'
        '</details>'
    ) if register else ""
    reader.files["data/paternal.js"] = "window.GENEALOGY_PATERNAL=" + script_data(lines) + ";\n"
    reader.files["ydna/lines.json"] = script_data({"schema_version": "1.0", "branches": branches, **lines}) + "\n"
    placed = sum(len(row["people"]) for row in branches)
    dated = sum(bool(row["date"]) for row in branches)
    counts = [(len(branches), "Branches", "#mutation-tree"), (placed, "Placements", "#roots"),
              (dated, "Reported dates", "#origins"), (len(studies), "Studies", "#sources")]
    totals = ('<ul class="line-totals" role="list">' + "".join(
        f'<li><a href="{url}"><strong>{count:,}</strong> {label}</a></li>' for count, label, url in counts
    ) + "</ul>")
    guide = '<a href="#story-reading">Four terms</a>'
    if register:
        guide += '<a href="#story-surname">Documentary findings</a>'
    intro = (
        '<header class="line-chapter line-mast" id="dna-overview">'
        '<h1>Three ways to read a paternal line</h1>'
        '<p class="lead">Start with the reported branches. Compare them with the family records and the historical accounts of where each line lived.</p>'
        '<div class="line-hero"><div><h2>The family behind the branches</h2>'
        '<p>Follow a branch back through its reported dates. Then check the evidence connecting each person to that branch.</p>'
        '<p>Family records help explain which person belongs on each branch. '
        'A shared label alone leaves the identity of a common ancestor open.</p>'
        '<div class="reader-links"><a href="dna.html">Full branch list</a><a href="paternal-timeline.html">Timeline</a>'
        f'<a href="tree.html#view=dna">Family atlas</a>{guide}</div>'
        '</div><aside class="line-journey" aria-label="Steps through the evidence"><h2>Follow the evidence</h2>'
        + "".join(
            f'<a href="#{key}"><span>{n:02}</span><strong>{label}</strong><span aria-hidden="true">→</span></a>'
            for n, (key, label) in enumerate([
                ("origins", "Read the reported dates"), ("mutation-tree", "Follow the branches"),
                ("roots", "Find a family"), ("compare", "Compare two lines"),
            ], 1)
        ) + '</aside></div><section class="line-clades" id="branch-evidence" data-line-clades hidden>'
        '<h2>Branch evidence</h2><p>Follow the reported line to see where family records enter the model.</p>'
        '</section>' + totals + '</header>'
    )
    short_labels = {"overview": "The story", "origins": "Origins", "mutation-tree": "Branch tree",
                    "compare": "Compare", "snp-splits": "Splits", "sapp-model": "Models", "sources": "Sources"}
    def navigation(order):
        return (
            '<nav class="line-nav" aria-label="Paternal line chapters"><a href="#dna-overview">Overview</a>'
            + "".join(link("#" + key, short_labels.get(key, CHAPTERS[key])) for key in order)
            + '<a download href="ydna/lines.json">Export data ↓</a></nav>'
        )

    contents = {
        "overview": (
            '<p>A branch name labels a point on a line of descent. Several families can share that label. '
            'Each placement needs a documentary trail to explain how the family fits.</p>'
            + cards([
                ("#origins", "Follow one line", "Read the dates and notes from an early branch to a later one."),
                ("#roots", "Find a person", "Search names, places and explanations for a placement."),
                ("#compare", "Where do they meet?", "Trace two paths back to their nearest shared branch."),
            ])
            + TERMS + ledger + '<div data-line-overview></div>'
        ),
        "origins": (
            '<p>Dates are reproduced as reported. A branch date can cover many generations. '
            'A place in a later document alone cannot establish where a branch began.</p>'
            '<div data-branch-history></div>'
        ),
        "mutation-tree": (
            '<p>Follow the published parent branches and check the recorded fathers of a placed person. '
            'Each family link keeps its own assessment. This review cannot establish biological inheritance.</p>'
            '<div data-line-tree></div><div data-line-audit></div>'
        ),
        "roots": (
            '<p>Search the historical people placed in this model and read the explanation for each attachment.</p>'
            + ('<div data-line-explorer></div>' if placed else '<p>No person has a public placement in this edition.</p>')
            + '<div data-line-matches></div>'
        ),
        "compare": (
            '<p>Pick two branches or people. The highlighted step is their closest shared branch in this model.</p>'
            '<div data-branch-comparison></div><div data-line-reported></div>'
        ),
        "str-network": (
            '<div data-line-distances></div><h3>Branch steps</h3>'
            '<p>Each cell counts parent links between two published branches. These counts describe the diagram. '
            'Genetic distance would need separately assessed marker evidence.</p><div data-line-matrix></div>'
        ),
        "snp-splits": (
            '<p>Choose a fork to see how later lines divide. A reported split does not identify the person '
            'in whom a mutation first occurred.</p><div data-line-forks></div>'
        ),
        "sapp-model": (
            '<p>Compare the documentary groups, proposed connections and reasons given in the published studies. '
            'A proposed placement remains open until the evidence supports it.</p><div data-line-models></div>'
        ),
        "next-steps": (
            '<p>Choose the research question you want to pursue. Follow each lead to its public source.</p>'
            '<div data-line-goals></div><p><a href="branch-priorities.html">Browse every research priority →</a></p>'
        ),
        "sources": (
            '<p>Branch dates, names and notes come from the published model. Documentary placements point to '
            'the person’s records. Study authors supply their own interpretation and outstanding questions.</p>'
            '<div data-line-sources></div><p class="reader-links"><a href="data/dna-branches.csv">Branch CSV</a>'
            '<a href="evidence.html">Read evidence grades</a><a href="privacy.html">Publication limits</a></p>'
        ),
    }
    sections = {}
    for key, title in CHAPTERS.items():
        sections[key] = (
            f'<section class="line-chapter" id="{key}" aria-labelledby="line-{key}">'
            f'<h2 id="line-{key}">{text(title)}</h2>{contents[key]}<div data-line-readings="{key}"></div></section>'
        )
    reading_list = [(s["url"], short(s["title"]), short(s["summary"])) for s in studies[:12]]
    fallback = (
        '<noscript><h2>Read the published studies</h2>' + (cards(reading_list) if reading_list else "")
        + '<p><a href="dna.html">Open the full model, placements and study index</a></p></noscript>'
    )
    chapters = "".join(sections.values())
    bar = ('<div class="line-bar"><strong>' + text(reader.config.dna_heading)
           + ' · Paternal lines</strong><a href="#sources">Sources and methods</a>'
           '<a data-line-switch href="paternal-evidence.html">Full evidence</a></div>')
    reader.pages["ydna.html"] = (
        '<div class="line-reader">' + navigation(CHAPTERS) + bar + intro + fallback + chapters + '</div>'
    )

    # The continuous edition shares every chapter, filter and source with the guided one.
    # Keep the two views addressable without requiring JavaScript to follow the links.
    clades = ('<section class="line-clades" id="branch-evidence" data-line-clades hidden>'
              '<h2>Branch evidence</h2></section>')
    evidence = "".join((clades if key == "mutation-tree" else "") + sections[key] for key in EVIDENCE_ORDER)
    reader.pages["paternal-evidence.html"] = (
        '<div class="line-reader line-continuous"><div class="line-bar"><strong><a href="index.html">'
        + text(reader.config.name) + '</a></strong>'
        '<a data-line-switch href="ydna.html">Chapter view</a></div>' + navigation(EVIDENCE_ORDER)
        + '<header class="line-chapter line-mast" id="dna-overview">'
        '<p class="eyebrow">Paternal evidence</p><h1>Which families share a paternal branch?</h1>'
        '<p class="lead">Follow the branches, family records and reported comparisons together. '
        'Use the chapter links to jump between the evidence and the questions it leaves open.</p>'
        + totals + '<aside class="line-boundary"><strong>Reading the evidence.</strong> '
        'A reported paternal ancestor may have no published test. A shared branch tells us about a line of descent. '
        'Each proposed father and son still needs evidence from the family records.</aside>'
        '<p class="reader-links"><a href="paternal-timeline.html">Timeline</a>'
        f'<a href="paternal-lineage.html">Lineage presentation</a>{guide}</p></header>'
        + fallback + evidence + '</div>'
    )

    surname = reader.config.names.get("surname")
    title = f"The {surname} lineage" if surname else "The paternal lineage"
    reader.pages["paternal-lineage.html"] = (
        '<div class="lineage-presentation"><header class="lineage-cover">'
        '<nav class="line-bar lineage-links" aria-label="Lineage navigation">'
        '<a href="index.html" aria-label="Project home"><span>Project </span>Home</a>'
        '<a href="map.html" aria-label="Family map"><span>Family </span>Map</a>'
        '<a data-lineage-switch href="paternal-timeline.html">Timeline<span> view</span></a></nav>'
        '<h1>' + text(title) + '</h1><p class="eyebrow">Paternal branches and family history</p>'
        '<div class="lineage-intro"><p class="lead">Follow one line from its earliest published branch to the families recorded in this collection.</p>'
        '<aside class="line-boundary"><strong>How to read this timeline.</strong> Each stage pairs the reported '
        'branch with the available family history. Dates describe the branch model. They do not date an individual’s '
        'birth or prove where a family lived. Read each placement alongside its historical sources.</aside>'
        + TIMELINE_KEY
        + '<a class="lineage-start" href="#lineage-trace">Follow the line ↓</a></div></header>'
        '<section id="lineage-trace" aria-label="Paternal lineage" data-branch-history></section>'
        '<p id="all-branches"><a href="paternal-timeline.html#all-branches">Browse all published branches</a>'
        ' · <a href="paternal-evidence.html">Read the full evidence</a></p></div>'
    )

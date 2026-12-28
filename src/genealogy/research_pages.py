"""Individual public question and research-subject readings."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import TYPE_CHECKING

from .dates import display_date, year_of
from .directories import header, link, script_data, short, text
from .editorial import correction_link
from .labels import OUTSTANDING, SOURCE_QUALITY

if TYPE_CHECKING:
    from .reader import Reader


def candidate_summary(entries, similar, duplicates_enabled):
    """Keep computed scores, supplied estimates and distinct pairs separate."""
    early = sum(1 for row in entries if row.year and row.year < 1800 and (row.score or 0) >= 40)
    pairs = {(match.left, match.right) for group in similar.values() for _, match in group
             if match.label == "Possible duplicate"}
    metrics = [
        f'<div><dt>Parentage leads matching the filters</dt><dd data-lead-count>{len(entries):,}</dd></div>',
        f'<div><dt>Leads scoring 40+ for people born before 1800</dt><dd>{early:,}</dd></div>',
    ]
    if duplicates_enabled:
        metrics.append(f'<div><dt><a href="#duplicate-matches">Unique possible duplicate pairs</a></dt><dd>{len(pairs):,}</dd></div>')
    return '<dl class="cohort-metrics candidate-totals">' + "".join(metrics) + "</dl>"


def topics(entries: list[tuple[str, str]]) -> str:
    """Give long profile readings a local index independent of the site navigation."""
    if len(entries) <= 4:
        return ""
    items = "".join(f'<li>{link("#" + anchor, short(title, 115))}</li>' for anchor, title in entries)
    return (f'<nav class="finding-contents" aria-label="Research topics"><strong>Topics</strong>'
            f'<ol>{items}</ol></nav>')


def disclosure(anchor: str, title: str, kind: str, body: str, *, expanded: bool) -> str:
    """Keep the whole assessment in the page even when the opening reading is abbreviated."""
    heading = short(title, 160)
    if title.strip() != heading:
        body = f"<p>{text(title)}</p>" + body
    return (f'<li class="finding-entry"><details class="research-finding" id="{anchor}"{" open" if expanded else ""}>'
            f'<summary><span class="finding-kicker">{text(kind)}</span>'
            f'<span class="finding-title">{text(heading)}</span></summary>'
            f'<div class="finding-body">{body}</div></details></li>')


def notes() -> str:
    return '<div data-research-extract></div>'


def paragraphs(value):
    # Keep each block within the reading page budget, even for highly escaped prose.
    return [f'<p class="reading-prose">{text(value[i:i+5000])}</p>' for i in range(0, len(value or ""), 5000)]


def parent_readings(reader: Reader, relationship, by_claim):
    """Keep the leading support and objection attached to the citation they came from."""
    grades = reader.config.grades

    def grade(row):
        return grades.get(row.get("grade"), {}).get("confidence") or row.get("confidence")

    claims = [reader.claims[key] for key in relationship.get("claim_ids", []) if key in reader.claims]
    rejected = {c["id"] for c in claims if c.get("status") == "rejected" or grade(c) == "disproved"}
    rank = {"documented": 0, "probable": 1, "possible": 2}
    evidence = sorted(
        (e for row in [relationship, *claims] for e in by_claim.get(row["id"], ())
         if e["citation_id"] in reader.references),
        key=lambda e: (rank.get(grade(e), 3), e["id"]),
    )
    support = challenge = limit = None
    for e in evidence:
        url = reader.references[e["citation_id"]]
        if not e.get("supports", True) or e["claim_id"] in rejected or grade(e) == "disproved":
            challenge = challenge or (url, short(e["assessment"]))
        else:
            support = support or (url, short(e["assessment"]))
        if e.get("limitation"):
            limit = limit or (url, short(e["limitation"]))
    disputed = next((c for c in claims if c["id"] in rejected or c.get("status") == "disputed"), None)
    if disputed and not challenge:
        challenge = (reader.urls[relationship["id"]], short(disputed.get("rationale") or "A linked claim is disputed or rejected."))
    return support, challenge or limit


def profile_proposals(reader: Reader) -> dict:
    """Read authored drafts, never derive a proposal from an absent profile ID."""
    searches = {row["id"]: row for row in reader.project["searches"]}
    drafts = {}
    for sid, study in reader.studies.items():
        if (study.get("kind") or "").casefold() != "profile-proposal" or study["status"].casefold() not in OUTSTANDING:
            continue
        related = study.get("related_ids", [])
        people = {rid for rid in related if rid in reader.people}
        if len(people) != 1 or not any(rid in reader.references for rid in related):
            continue
        pid = people.pop()
        if reader.people[pid].get("external_ids"):
            continue
        checks = [searches[rid] for rid in related if rid in searches and pid in searches[rid].get("related_ids", [])]
        if checks and all(search.get("outcome") == "negative" for search in checks):
            drafts[sid] = (pid, checks)
    return drafts


def suggestions(reader: Reader) -> str:
    count = len(reader.proposals)
    if not count:
        return ""
    entries = [
        "<li>" + link(reader.queue_paths[sid], reader.label(pid)) + " · " + text(short(reader.studies[sid]["title"])) + "</li>"
        for sid, (pid, _) in list(reader.proposals.items())[:24]
    ]
    if count > len(entries):
        entries.append('<li><a href="queue.html?profiles=New%20profile%20suggested">Read all suggestions →</a></li>')
    tree = text(reader.config.tree_name + " " if reader.config.tree_name else "")
    download = '<p><a download href="data/profile-suggestions.json">Download drafts and duplicate checks (JSON)</a></p>' if reader.publish_readings else ""
    return (
        f'<section class="profile-suggestions" id="wikitree-new-profiles"><h2>Suggested new {tree}profiles</h2>'
        '<p>Each draft includes a source and the search for an existing profile. Check for later matches before creating a profile.</p>'
        f'<details><summary>Read the new-profile suggestions ({count:,})</summary><ol>'
        + "".join(entries) + "</ol>" + download + "</details></section>"
    )


def proposal_fields(reader: Reader, pid: str) -> list[tuple[str, str]]:
    person = reader.people[pid]
    facts = [("Name", reader.label(pid))]
    names = list(dict.fromkeys(n["value"] for n in person.get("names", []) if n["value"] != reader.label(pid)))
    if names:
        facts.append(("Other recorded names", " · ".join(names)))
    for event in (reader.births.get(pid), reader.deaths.get(pid)):
        if not event:
            continue
        where = reader.places.get(event.get("place_id"), {}).get("name") or event.get("place_wording")
        when = display_date(event.get("date"), event.get("date_precision"))
        if when or where:
            facts.append((event["kind"].capitalize(), " · ".join(filter(None, (when, where)))))
    return facts


def proposal_sections(reader: Reader, sid: str):
    pid, checks = reader.proposals[sid]
    facts = proposal_fields(reader, pid)
    facts.insert(1, ("Public ID", pid))
    blocks = [f"<p><strong>{text(k)}</strong> · {text(v)}</p>" for k, v in facts]
    blocks.extend(paragraphs(reader.studies[sid].get("summary")))
    yield "Proposed profile fields", blocks
    for check in checks:
        blocks = paragraphs(check["search"]) + paragraphs(check["result"])
        if check.get("limitation"):
            blocks.extend(paragraphs("Search limits · " + check["limitation"]))
        yield "Existing-profile search" + (" · " + check["searched_on"] if check.get("searched_on") else ""), blocks


def queue(reader: Reader) -> dict[str, str]:
    records = {r["id"]: r for k in ("questions", "hypotheses", "findings", "studies") for r in reader.project[k]}
    articles = {entry.record_id: "queue/q-" + entry.key + ".html" for entry in reader.pending}
    for i, entry in enumerate(reader.pending):
        record = records[entry.record_id]
        path = articles[entry.record_id]
        actions = [("../queue.html", "Research queue"), ("../" + entry.url, "Original entry"),
                   ("../review.html?item=" + entry.key, "Review this item")]
        for j, label in ((i-1, "← Previous item"), (i+1, "Next item →")):
            if 0 <= j < len(reader.pending):
                actions.append(("../" + articles[reader.pending[j].record_id], label))
        lead = (
            header(entry.tags["kind"], entry.title, " · ".join(v for k, v in entry.tags.items() if v and k != "kind"))
            + '<p class="reader-links">' + "".join(link(*a) for a in actions) + "</p>"
        )
        sections = []
        full = record.get("question") or record.get("statement") or record.get("conclusion")
        if entry.record_id in reader.proposals:
            sections.extend(proposal_sections(reader, entry.record_id))
            sections.append(("", [reader.editions[entry.record_id]]))
        if full and full != entry.title:
            sections.append(("Full entry", paragraphs(full)))
        for field, title in (("resolves", "What the answer would settle"), ("next_record", "Next record to check"),
                             ("supports", "Reasons in favour"), ("objections", "Reasons against"),
                             ("limitations", "What remains uncertain")):
            value = record.get(field)
            if value:
                parts = value if isinstance(value, list) else [value]
                sections.append((title, [block for part in parts for block in paragraphs(part)]))
        related = list(record.get("related_ids", [])) + [c["record_id"] for c in record.get("changes", [])]
        links = ["<p>" + link("../" + reader.urls[r], reader.label(r)) + "</p>"
                 for r in dict.fromkeys(related) if r in reader.urls]
        if links:
            sections.append(("People and related research", links))
        citations = list(record.get("citation_ids", []))
        assessments = []
        for eid in record.get("evidence_ids", []):
            evidence = reader.evidence.get(eid)
            if not evidence:
                continue
            citations.append(evidence["citation_id"])
            stance = "Supports" if evidence["supports"] else "Challenges"
            claim = evidence["claim_id"]
            target = link("../" + reader.urls[claim], reader.label(claim)) if claim in reader.urls else "the recorded claim"
            assessments.append(f"<p><strong>{stance}</strong> · {target}</p>")
            assessments.extend(paragraphs(evidence["assessment"]))
            if evidence.get("limitation"):
                assessments.extend(paragraphs("Limitation · " + evidence["limitation"]))
        if assessments:
            sections.append(("Evidence assessments", assessments))
        citations.extend(r for r in related if r in reader.citations)
        readings = ["<p>" + link("../" + reader.references[c], reader.label(c)) + "</p>"
                    for c in dict.fromkeys(citations) if c in reader.references]
        if readings:
            sections.append(("Source references", readings))
        sections.append(("", [notes()]))
        lead += correction_link(reader.routes, path, question=entry.title)
        reader.indexes.article(path, "queue", entry.title, lead, sections)
        entry.links.append((entry.url, "Original entry"))
        entry.url = path
        reader.search_rows.append({"t": entry.title, "k": "page", "u": path, "s": "Queue · " + entry.tags["kind"]})
    return articles


def archive(reader: Reader, pid, groups, originals, downloads: str) -> str:
    """Original public wording beside, but separate from, the interpreted dossier."""
    person = reader.people[pid]
    profile = reader.urls[pid]
    sections = []
    excerpts = []
    if person.get("notes"):
        sections.append(("Research notes as originally written", paragraphs(person["notes"])))
    for key, title, fields in (
        ("questions", "Research questions", (("question", ""), ("resolves", "Evidence needed"), ("next_record", "Next record"))),
        ("hypotheses", "Hypotheses", (("statement", ""), ("supports", "In favour"), ("objections", "Against"))),
        ("findings", "Findings", (("conclusion", ""), ("limitations", "Limitations"))),
        ("searches", "Search history", (("search", ""), ("result", "Result"), ("limitation", "Search limits"))),
    ):
        blocks, lines = [], []
        for rid in dict.fromkeys(groups.get(key, [])):
            record = originals[rid]
            url = reader.queue_paths.get(rid) or reader.urls[rid]
            date = record.get("recorded_on") or record.get("searched_on") or ""
            blocks.append('<p class="archive-link">' + link("../" + url, "Read entry") + " " + text(date) + "</p>")
            for field, label in fields:
                contents = record.get(field)
                if contents:
                    if label:
                        blocks.append(f"<p><strong>{label}</strong></p>")
                    for item in contents if isinstance(contents, list) else [contents]:
                        blocks.extend(paragraphs(item))
                        lines.append((label, item))
        if lines:
            excerpts.append((title, lines))
        if blocks:
            sections.append((title, blocks))
    parents = []
    for parent, assessment, compare, row in reader.parent_candidates.get(pid, []):
        if row.score is not None:  # An automatic search result is not an archived research note.
            continue
        parents.append("<p>" + link("../" + reader.urls[parent], reader.label(parent)) + " · " + text(assessment)
                       + " · " + link("../" + compare, "Compare evidence") + "</p>")
        parents.extend(paragraphs(row.detail))
    if parents:
        sections.append(("Parent comparisons for review", parents))
    studies = ["<p>" + link("../" + reader.urls[sid], short(reader.label(sid))) + "</p>"
               for sid in dict.fromkeys(groups.get("studies", []))]
    if studies:
        sections.append(("Related studies", studies))
    if not sections:
        return ""
    # A local script works from a downloaded site as well as over HTTP. Only
    # the reader opening a disclosure loads this person's archived wording.
    key = profile.removeprefix("people/").removesuffix(".html")
    reader.files[f"data/dossiers/{key}.js"] = (
        "window.GENEALOGY_ARCHIVE_" + key.replace("-", "_") + "="
        + script_data({"person": person, "excerpts": excerpts}) + ";\n"
    )
    path = "subjects/notes-" + profile.removeprefix("people/p-")
    title = reader.label(pid)
    lead = (f'<header class="archive-heading" id="archive-tools" data-archive-person="{text(pid)}">'
            + '<span id="review-provenance"></span><span id="research-tools"></span>'
            + f'<h1>{text(title)}</h1><p class="reader-links">' + link("../" + profile, "Back to biography") + "</p></header>")
    sections.insert(0, ("", ['<p class="archive-note">These public notes preserve the wording of earlier research. '
                             'Check the current profile and its sources before relying on a conclusion.</p>']))
    sections.append(("Research data and downloads", [downloads]))
    reader.indexes.article(path, "person", title, lead, sections, disclosure="Original notes and downloads",
                           fold_sections=True)
    return path


def subject(reader: Reader, pid, groups, detail):
    profile = reader.urls[pid]
    path = "subjects/s-" + profile.removeprefix("people/p-")
    title = reader.label(pid)
    intro = (header("Research subject", title, detail)
             + '<p class="reader-links">' + link("../" + profile, "Biography and family")
             + '<a href="../subjects.html">Other research subjects</a><a href="../queue.html">Research queue</a></p>')
    sections = []
    for sid in dict.fromkeys(groups.get("studies", [])):
        if sid not in reader.proposals or reader.proposals[sid][0] != pid:
            continue
        sections.append(("Profile proposal", [
            '<p>' + link("../" + reader.urls[sid], reader.label(sid)) + '</p>'
            '<details class="profile-checks"><summary>Duplicate check and relationship leads</summary>'
            '<p>Review the searches, possible matches and source readings before adding a profile.</p>'
            '<p class="reader-links">' + link("../" + reader.queue_paths[sid], "Profile fields and search history")
            + link("../" + profile + "#family-heading", "Check relatives") + '</p></details>'
            + reader.editions[sid]
        ]))
    for key, label in (("questions", "Research questions"), ("hypotheses", "Hypotheses"), ("findings", "Findings"),
                       ("studies", "Studies"), ("searches", "Search history"), ("citations", "Source references")):
        links = []
        for rid in dict.fromkeys(groups.get(key, [])):
            url = reader.queue_paths.get(rid) or reader.references.get(rid) or reader.urls.get(rid)
            if url:
                links.append("<p>" + link("../" + url, short(reader.label(rid), 250)) + "</p>")
        if links:
            sections.append((label, links))
    sections.append(("", [notes()]))
    intro += correction_link(reader.routes, path, person=pid)
    reader.indexes.article(path, "subjects", title, intro, sections)
    reader.search_rows.append({"t": title, "k": "page", "u": path, "s": "Research subject · " + detail})
    return path


def pair_index(reader: Reader, *, profiles: bool) -> None:
    """Index the published readings needed beside a comparison or path, offline."""
    individuals = defaultdict(lambda: defaultdict(list))
    records = {}
    for cid, pids in reader.record_people.items():
        if pids:
            records[cid] = [short(reader.label(cid), 150), reader.references[cid]]
            for pid in pids:
                individuals[pid]["citations"].append(cid)
    for person in individuals.values():
        # Count a citation once, even when it supports multiple claims. Only
        # explicitly dated records contribute to the span, never access dates
        # or years inferred from a linked event, abstract or locator.
        rows = [reader.citations[cid] for cid in person["citations"]]
        person["source_quality"] = dict(Counter(
            SOURCE_QUALITY.get(row.get("quality"), ("Unclassified",))[0] for row in rows
        ))
        years = [value for row in rows if (value := year_of(row.get("record_date"))) is not None]
        if years:
            person["record_years"] = [min(years), max(years)]
        if len(rows) != len(years):
            person["undated_records"] = len(rows) - len(years)
    for question in reader.project["questions"]:
        url = reader.queue_paths.get(question["id"])
        if url:
            for pid in sorted({pid for rid in question.get("related_ids", []) for pid in reader.subjects(rid)}):
                individuals[pid]["questions"].append([short(question["question"], 180), url])
    links, assessments = {}, {}
    by_claim = defaultdict(list)
    for key, row in reader.evidence.items():
        by_claim[row["claim_id"]].append(key)
    for rid, link_row in reader.rels.items():
        claims = [rid, *link_row.get("claim_ids", [])]
        findings = [eid for claim in claims for eid in by_claim.get(claim, ())]
        for eid in findings:
            row = reader.evidence[eid]
            assessments[eid] = {
                "supports": row["supports"], "assessment": short(row["assessment"], 320),
                "limitation": short(row.get("limitation"), 180), "citation": row["citation_id"],
            }
        citations = sorted({cid for claim in claims for cid in reader.claim_citations.get(claim, set())
                            if cid in reader.references})
        for cid in citations:
            records.setdefault(cid, [short(reader.label(cid), 150), reader.references[cid]])
        links[rid] = {"url": reader.urls[rid]}
        if link_row.get("rationale"):
            links[rid]["reason"] = short(link_row["rationale"], 320)
        if citations:
            links[rid]["citations"] = citations
        if findings:
            links[rid]["evidence"] = findings
    index = {
        "individuals": individuals, "links": links, "assessments": assessments, "citations": records,
        "profiles": profiles, "studies": {sid: reader.urls[sid] for sid in reader.studies},
    }
    reader.files["data/compare-index.js"] = "window.GENEALOGY_COMPARE=" + script_data(index) + ";\n"
    if profiles:
        reader.files["data/person-links.json"] = script_data({
            "schema_version": "1.0", "profiles": reader.network_paths,
            "relationships": {key: {
                **links[key], **{field: row[field] for field in (
                    "subject_id", "object_id", "kind", "confidence", "estimate", "grade", "tree_status", "pedigree"
                ) if row.get(field) is not None},
            } for key, row in reader.rels.items()},
            "assessments": assessments, "citations": records,
        }) + "\n"

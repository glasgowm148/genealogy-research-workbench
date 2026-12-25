"""Individual public question and research-subject readings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .directories import header, link, short, text

if TYPE_CHECKING:
    from .reader import Reader


def notes() -> str:
    return '<div data-research-extract></div>'


def paragraphs(value):
    # Keep each block within the reading page budget, even for highly escaped prose.
    return [f'<p class="reading-prose">{text(value[i:i+5000])}</p>' for i in range(0, len(value or ""), 5000)]


def queue(reader: Reader) -> dict[str, str]:
    records = {r["id"]: r for k in ("questions", "hypotheses", "findings") for r in reader.project[k]}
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
        if full != entry.title:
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
        reader.indexes.article(path, "queue", entry.title, lead, sections)
        entry.links.append((entry.url, "Original entry"))
        entry.url = path
        reader.search_rows.append({"t": entry.title, "k": "page", "u": path, "s": "Queue · " + entry.tags["kind"]})
    return articles


def subject(reader: Reader, pid, groups, detail):
    profile = reader.urls[pid]
    path = "subjects/s-" + profile.removeprefix("people/p-")
    title = reader.label(pid)
    intro = (header("Research subject", title, detail)
             + '<p class="reader-links">' + link("../" + profile, "Biography and family")
             + '<a href="../subjects.html">Other research subjects</a><a href="../queue.html">Research queue</a></p>')
    sections = []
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
    reader.indexes.article(path, "subjects", title, intro, sections)
    reader.search_rows.append({"t": title, "k": "page", "u": path, "s": "Research subject · " + detail})
    return path

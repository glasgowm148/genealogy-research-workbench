"""Guided readings of explicitly published transcripts and their evidence."""

from .directories import header, link, text


def name_comparison(reader, pid):
    profile = reader.people[pid]
    variants = dict.fromkeys(n["value"].strip() for n in profile.get("names", []) if n.get("value", "").strip())
    names = "".join(f'<li><span data-check-spelling>{text(name)}</span></li>' for name in variants)
    return (
        '<article class="spelling-review">'
        f'<h3><a data-source-person="{text(pid)}" href="../{text(reader.urls[pid])}">{text(reader.label(pid))}</a></h3>'
        + (f"<ul>{names}</ul>" if names else '<p>No name variants supplied.</p>')
        + '</article>'
    )


def guided_reading(reader, cid, title, options, copies, blocks, uses):
    """Share the source ID, approved copies and assessments with the record reader."""
    path = reader.transcription_paths[cid]
    row = reader.citations[cid]
    source = reader.sources[row["source_id"]]
    reference = " · ".join(filter(None, (source.get("repository"), source["title"], row.get("locator"))))
    record = link("../" + reader.references[cid], "Source record")
    lead = (
        '<nav class="breadcrumbs" aria-label="Reading path"><a href="../research.html">Research</a> / '
        '<a href="../transcriptions.html">Transcriptions</a> / ' + record + '</nav>'
        '<header class="transcription-hero">' + header("Transcription review", title, reference)
        + '<p class="reader-links">' + " · ".join(options) + '</p></header>'
    )

    sections = []
    people = reader.record_people[cid]
    if people:
        sections.append(("Check the names", [
            '<p>A spelling can occur in several families. Compare the names on each profile with the words '
            'in the record, then check dates, places and relationships before deciding who is meant.</p>',
            *(
                '<details open class="reading-spellings"><summary>Names in the linked profiles</summary>'
                + "".join(name_comparison(reader, pid) for pid in people[start:start + 10]) + '</details>'
                for start in range(0, len(people), 10)
            ),
            '<p class="meta">Matches ignore case and differences in spacing. An absent spelling may reflect an '
            'abbreviation, another language or a change of name.</p>',
        ]))
    sections.append(("Guided reading", [
        '<details class="reading-handbook" id="passage-index-description"><summary>How to read this entry</summary>'
        '<div><p><strong>Find the passage</strong><br>Read the surrounding sentences first. Check who made '
        'the record and when.</p><p><strong>Compare the hand</strong><br>Look for repeated letters, '
        'ascenders, descenders and contracted endings elsewhere in the same hand.</p>'
        '<p><strong>Test a reading</strong><br>Keep the recorded wording separate from your interpretation. '
        'Use Read together to flag uncertainties or mark an area of the image.</p></div></details>',
        *(copies or ['<p class="note">No published copy accompanies this text. '
                     '<a href="../source-copies.html">Find or request the original</a> before checking the hand.</p>']),
        '<div data-guided-passage></div>',
        f'<div data-annotation-source="{text(cid)}"></div>',
    ]))
    sections.append(("Transcription", blocks))
    for key, heading in (("abstract", "Abstract"), ("quotation", "Quotation")):
        if excerpt := row.get(key):
            sections.append((heading, [
                f'<div class="reference-reading">{text(excerpt[i:i + 6500])}</div>'
                for i in range(0, len(excerpt), 6500)
            ]))
    sections.append(("", [
        '<details class="reading-analysis"><summary>Evidence and interpretation</summary>'
        + "".join(uses[start:start + 10]) + "</details>"
        for start in range(0, len(uses), 10)
    ]))
    sections.append(("", [
        '<p class="reader-links"><a href="../transcriptions.html">← All transcriptions</a> · ' + record + '</p>'
    ]))
    reader.indexes.article(path, "records", title, lead, sections)


def followups(reader, records, people):
    """Prefer direct citations. Research on a named person is context, not support."""
    from .directories import short
    from .labels import status_label

    findings = {fid for cid in records for fid in reader.findings[cid]}
    rows = []
    for group, kind, field, date, note in (
        ("questions", "Question", "question", "", "next_record"),
        ("searches", "Search", "search", "searched_on", "result"),
        ("findings", "Finding", "conclusion", "recorded_on", "limitations"),
        ("studies", "Study", "title", "updated_on", "summary"),
    ):
        for row in reader.project[group]:
            rid = row["id"]
            if rid not in reader.urls:
                continue
            related = set(row.get("related_ids", []))
            direct = rid in findings or not records.isdisjoint(related) or not records.isdisjoint(row.get("citation_ids", []))
            if not direct and people.isdisjoint(related):
                continue
            when = row.get(date) or ""
            caption = " · ".join(filter(None, (kind, when, status_label(row["status"]) if row.get("status") else "",
                                              "Linked record" if direct else "Related person")))
            detail = short(row.get(note), 240)
            if detail and group == "questions":
                detail = "Next record to check — " + detail
            rows.append((direct, when, rid, '<article><p class="eyebrow">' + text(caption) + '</p><h3>'
                         + link("../" + reader.urls[rid], short(row[field], 160)) + '</h3>'
                         + ("<p>" + text(detail) + "</p>" if detail else "") + "</article>"))
    if not rows:
        return ""
    featured = "".join(entry[-1] for entry in sorted(rows, reverse=True)[:10])
    return ('<section class="kinship-followup" id="research-followup"><h2>Following the missing links</h2>'
            '<p>Research linked to a reading appears first. Work on a person named in a reading gives context.</p>'
            '<div>' + featured + '</div>' + link("../research.html", "Explore all research") + '</section>')


def family_guide(reader):
    """Group published readings by existing family links. Sharing a record adds no links."""
    from collections import defaultdict

    from .directories import short
    from .labels import relationship_label

    owners = {pid: group["id"] for group in reader.family_index for pid in group["people"]}
    by_group = defaultdict(list)
    for cid in reader.transcription_paths:
        found = defaultdict(list)
        for pid in reader.record_people[cid]:
            if pid in owners:
                found[owners[pid]].append(pid)
        for group, ids in found.items():
            by_group[group].append((cid, ids))
    if not by_group:
        return ""
    groups = [g for g in reader.family_index if g["id"] in by_group]
    path = "readings/families.html"
    title = "Families in the transcriptions"
    lead = (
        '<nav class="breadcrumbs" aria-label="Reading path"><a href="../research.html">Research</a> / '
        '<a href="../transcriptions.html">Transcriptions</a></nav>'
        '<header class="transcription-hero kinship-hero">'
        + header("Kinship review", title, "Which records connect to each family, and how strong is the link?")
        + '</header><p class="note">Families follow the relationships already recorded in this project. '
          'Being named together does not establish kinship. A single entry may appear under several families.</p>'
    )
    records = {cid for readings in by_group.values() for cid, _ in readings}
    people = {pid for readings in by_group.values() for _, ids in readings for pid in ids}
    updates = followups(reader, records, people)
    sections = [("", [updates])] if updates else []
    sections.append(("", ['<div id="original-families"><p class="eyebrow">Family groups</p></div>']))
    for group in groups:
        rows = sorted(by_group[group["id"]], key=lambda item: (reader.record_years[item[0]] or 10000, item[0]))
        count = "1 linked reading" if len(rows) == 1 else f"{len(rows):,} linked readings"
        blocks = [f'<p class="reader-links" id="family-{text(group["id"])}">' + link("../" + group["url"], "View this family and its places")
                  + f'<span>{count}</span></p>']
        for cid, ids in rows:
            row = reader.citations[cid]
            source = reader.sources[row["source_id"]]
            context = " · ".join(str(v) for v in (row.get("record_date"), source["title"], row.get("locator")) if v)
            claims = reader.cited_by[cid]
            links = dict.fromkeys(
                rid for claim in claims for rid in (claim, *reader.supported_relations[claim])
                if rid in reader.rels and reader.subjects(rid).intersection(ids)
            )
            people = " · ".join(link("../" + reader.urls[pid], reader.label(pid)) for pid in ids[:40])
            if len(ids) > 40:
                people += " · " + link("../" + reader.references[cid], f"All {len(ids):,} names in this group and other participants")
            evidence = "".join(
                '<li>' + link("../" + reader.urls[rid], reader.label(rid))
                + ' · ' + text(relationship_label(reader.rels[rid], reader.config.grades)) + '</li>'
                for rid in list(links)[:20]
            )
            blocks.append(
                '<article class="kinship-reading"><h3>'
                + link("../" + reader.transcription_paths[cid], row.get("record_title") or reader.label(cid)) + '</h3>'
                + '<p class="meta">' + text(context) + '</p>'
                + '<p>' + text(short(row["transcription"], 380)) + '</p>'
                + '<details><summary>People and recorded relationships</summary><p>' + people + '</p>'
                + ('<ul>' + evidence + '</ul>' if evidence else '<p>No relationship is directly cited here.</p>')
                + link("../" + reader.references[cid], "Check the record and its assessments") + '</details></article>'
            )
        sections.append((group["title"], blocks))
    # A record shared by several families has one entry in the source register.
    sources = []
    for cid in sorted(records, key=lambda c: (reader.record_years[c] or 10000, c)):
        row = reader.citations[cid]
        source = reader.sources[row["source_id"]]
        detail = " · ".join(str(v) for v in (row.get("record_date"), source.get("repository"), row.get("locator")) if v)
        key = reader.references[cid].rsplit("/", 1)[-1].removesuffix(".html")
        sources.append(
            f'<article class="kinship-source" id="source-{text(key)}"><h3>'
            + link("../" + reader.references[cid], short(row.get("record_title") or reader.label(cid), 180)) + '</h3>'
            + '<p>' + text(short(source["title"], 220)) + '</p>'
            + ('<p class="meta">' + text(short(detail, 280)) + '</p>' if detail else '')
            + link("../" + reader.transcription_paths[cid], "Read the transcription") + '</article>'
        )
    sources[0] = '<div id="original-sources">' + sources[0] + '</div>'
    sections.append(("Original sources", sources))
    pages = reader.indexes.article(path, "records", title, lead, sections)
    # Build cross-page jumps only after pagination has established each target.
    jumps = []
    for key, label in (("research-followup", "Latest research"), ("original-families", "Family groups"),
                       ("original-sources", "Original sources")):
        target = next((p for p in pages if f'id="{key}"' in reader.pages[p]), None)
        if target:
            jumps.append(link("../" + target + "#" + key, label))
    navigation = '<nav class="reader-links" aria-label="Kinship review">' + "".join(jumps) + '</nav>'
    for page in pages:
        reader.pages[page] = reader.pages[page].replace(lead, lead + navigation, 1)
    reader.search_rows.append({"t": title, "k": "page", "u": path, "s": "Check family links against transcriptions"})
    return link(path, "Compare families in the transcriptions")

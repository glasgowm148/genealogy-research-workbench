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
    sections = []
    for group in groups:
        rows = sorted(by_group[group["id"]], key=lambda item: (reader.record_years[item[0]] or 10000, item[0]))
        blocks = ['<p class="reader-links">' + link("../" + group["url"], "View this family and its places")
                  + f'<span>{len(rows):,} linked readings</span></p>']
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
    reader.indexes.article(path, "records", title, lead, sections)
    reader.search_rows.append({"t": title, "k": "page", "u": path, "s": "Check family links against transcriptions"})
    return link(path, "Compare families in the transcriptions")

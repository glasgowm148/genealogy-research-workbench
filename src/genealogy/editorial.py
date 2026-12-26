"""Public reading guides and navigation built from the available project routes."""

from __future__ import annotations

from urllib.parse import urlencode

from .directories import Entry, link, text
from .shell import icon


def study_library(project: str, studies: list[Entry], counts, updates: list[tuple[str, Entry]]) -> tuple[str, str]:
    """Use the project's featured order and public study types as a reading guide."""
    if not studies:
        return "", ""

    def count(n: int) -> str:
        return "1 study" if n == 1 else f"{n:,} studies"

    principal = studies[0]
    opening = (
        '<header class="library-hero" id="library"><div>'
        f'<p class="eyebrow">{text(project)}</p><h1>Study collections</h1>'
        '<p>Explore the people, places and records behind each conclusion.</p>'
        '<a href="#research-studies">Explore the collections ↓</a>'
        f'<span>{count(len(studies))}</span></div>'
        '<aside><p class="eyebrow">Start here</p>'
        f'<h2>{text(principal.title)}</h2><p>{text(principal.detail)}</p>'
        f'{link(principal.url, "Read the study →")}</aside></header>'
        '<nav aria-label="Browse study topics" class="library-topics">'
    )
    for topic, total in counts.most_common(4):
        query = urlencode({"kind": topic, "display": "list"})
        opening += (
            f'<a href="library.html?{text(query)}#research-studies" data-topic="{text(topic)}">'
            f'<strong>{text(topic)}</strong><span>{count(total)} ↓</span></a>'
        )
    opening += '</nav><h2 id="research-studies" tabindex="-1">Explore the collections</h2>'
    after = ""
    if updates:
        newest = sorted(updates, key=lambda pair: pair[0], reverse=True)[:12]
        readings = "".join(f'<li>{text(date)} · {link(e.url, e.title)}</li>' for date, e in newest)
        after = (
            '<details id="edition-updates" class="library-updates"><summary>Recent study updates</summary>'
            f'<ol>{readings}</ol></details>'
        )
    return opening, after


def route_grid(routes, choices, *, compact: bool = False) -> str:
    kind = "research-grid" if compact else "route-grid"
    items = []
    for target, symbol, title, description, action in choices:
        if target.split("#", 1)[0] not in routes:
            continue
        items.append(
            f'<a href="{text(target)}">' + ("" if compact else icon(symbol))
            + f"<h2>{text(title)}</h2><p>{text(description)}</p>"
            + f'<span>{text(action)} <span aria-hidden="true">→</span></span></a>'
        )
    return f'<div class="{kind}">' + "".join(items) + "</div>"


def research_routes(routes) -> str:
    related = [
        ("library.html", "Study collections"),
        ("early-records.html", "Early surname records"),
        ("review.html", "Review queue"),
        ("data.html", "Data & downloads"),
        ("corrections.html", "Submit a sourced correction"),
        ("research-tools.html", "Research tools"),
    ]
    return route_grid(routes, [
        ("transcriptions.html", "records", "Record transcriptions",
         "Read the text alongside its source and follow the people it names.", "Read transcriptions"),
        ("branches.html", "places", "Family & locality studies",
         "Follow a family through the places and records that connect it.", "Browse families"),
        ("connections.html", "family", "Find a connection",
         "Trace a path between two people and inspect the evidence for each step.", "Find a relationship"),
        ("compare.html", "people", "Compare two people",
         "Set dates, relatives and evidence side by side.", "Compare profiles"),
        ("candidate-matches.html", "search", "Unresolved parentage & matches",
         "Test a proposed parent or check whether two records could describe one person.", "Review leads"),
        ("sources.html", "records", "Read the sources",
         "Look up a citation, find a copy or follow a reference without a named person.", "Search sources"),
        ("dna.html", "family", "DNA in historical context",
         "Compare published line summaries with the documentary tree.", "Explore DNA branches"),
        ("library.html", "research", "Study collections",
         "Read the reasoning, sources and open questions behind each study.", "Read the studies"),
    ], compact=True) + (
        '<nav class="research-more" aria-label="Further research">'
        + "".join(link(url, title) for url, title in related if url in routes) + "</nav>"
    )


def research_tools(routes) -> str:
    lead = route_grid(routes, [
        ("catalogue.html", "people", "Start with a person.",
         "Search by name, identifier, date, place or relative. Check namesakes against the family.", "Open the catalogue"),
        ("records.html", "records", "Go back to the record.",
         "Search the evidence, read the citation and see which people and places it names.", "Search records"),
        ("compare.html", "family", "Check the connection.",
         "Compare two profiles, then follow the relationship and check each link.", "Compare people"),
    ])
    more = route_grid(routes, [
        ("candidate-matches.html", "search", "Unresolved parentage.",
         "Review the possible parents and the evidence each link needs.", "Follow a lead"),
        ("ydna.html" if "ydna.html" in routes else "dna.html", "family", "A genetic connection.",
         "Compare the proposed family lines with the evidence for each branch.", "Explore the branches"),
        ("data.html", "records", "Work with the data.",
         "Download public tables for comparison or further research.", "Browse downloads"),
    ])
    contact = (
        ' or <a href="corrections.html">submit a sourced correction</a>'
        if "corrections.html" in routes else ""
    )
    return (
        '<header class="editorial-hero"><p class="eyebrow">Research tools</p>'
        '<h1>Follow the question.<br>Find the evidence.</h1>'
        '<p class="lead">Begin with a name, a source or a connection you want to test.</p></header>'
        + lead
        + '<div class="editorial-two"><section><h2>From a name to a conclusion</h2>'
        '<ol class="research-steps"><li><h3>Locate the right person.</h3>'
        'Use a <a href="catalogue.html">name or external identifier</a> to narrow the field.</li>'
        '<li><h3>Look at the family in context.</h3>Check dates against the '
        '<a href="tree.html">family tree</a> and <a href="map.html">mapped events</a>.</li>'
        '<li><h3>Read the source and the assessment.</h3>Use the <a href="records.html">record search</a> '
        'to find the original wording and see which claims it supports.</li>'
        '<li><h3>Test the next possibility.</h3>Return to the <a href="candidate-matches.html">candidate matches</a>'
        + contact + '.</li></ol></section>'
        '<section class="evidence-note"><p class="eyebrow">Reading the research</p>'
        '<h2>Keep the evidence in view.</h2>'
        '<p>Two people with similar names may have lived in the same place. '
        'Use an occupation, a witness or a relative to distinguish them.</p>'
        '<p>Check the <a href="evidence.html">confidence labels</a> before following an uncertain link. '
        'See which questions remain on the <a href="queue.html">research queue</a>.</p>'
        '<p><a href="source-copies.html">Find source copies still needed →</a></p></section></div>'
        '<h2>More routes into the collection</h2>' + more
    )

def site_index(routes, shortcuts, titles, downloads):
    """Keep the first links in each group readable without loading the search index."""
    from .shell import groups

    sections = [
        ("people", "People and catalogue"), ("places", "Families and places"),
        ("family", "Family tree and DNA"), ("records", "Records and sources"),
        ("research", "Research and findings"), ("about", "About and downloads"),
    ]
    # The full people index further down already owns #people.
    anchors = {"people": "catalogue", "places": "families", "family": "tree", "records": "sources"}
    links = {key: {} for key, _ in sections}
    links["about"]["index.html"] = "Home"
    for group, _, paths in groups(routes):
        for path in paths:
            category = {"dna": "family", "findings": "research"}.get(group, group)
            links[category][path] = routes[path][1]
    for group, items in shortcuts.items():
        for path, title in items:
            links["family" if group == "dna" else group].setdefault(path, title)
    # Dossiers and individual citations have their own full indexes. The same
    # search worker as the header can also find them directly from here.
    collections = {"branches": "places", "dna": "family", "sources": "records",
                   "timeline": "family", "findings": "research", "research-log": "research"}
    for path, (_, title) in sorted(titles.items()):
        category = collections.get(path.partition("/")[0])
        if category and len(links[category]) < 60:
            links[category].setdefault(path, title)
    links["about"].update(downloads)
    return (
        '<div class="sitemap-groups">'
        + "".join(
            f'<section class="sitemap-section" id="{anchors.get(key, key)}"><h2>{text(title)} '
            f'<span>({len(links[key]):,})</span></h2><ul class="reader-index">'
            + "".join(f"<li>{link(path, label)}</li>" for path, label in links[key].items())
            + "</ul></section>" for key, title in sections
        )
        + "</div>"
    )


def maintainer(config):
    name = config.public_maintainer
    return ('<h2 id="maintainer">Who runs this site</h2>'
            + (f'<p>{text(name)} maintains the public edition of {text(config.name)}.</p>' if name else
               f'<p>This site is the public edition of {text(config.name)}. '
               'The project has not named an individual editor.</p>'))


def correction_link(routes, page, **context):
    """The originating public reading and its question travel with the outline."""
    if "corrections.html" not in routes:
        return ""
    query = urlencode({"page": page, **{k: str(v)[:320] for k, v in context.items() if v}})
    return '<p class="correction-link">' + link("../corrections.html?" + query, "Prepare a correction or add evidence") + "</p>"


def corrections(config):
    return (
        '<section class="correction-outline"><h2>Prepare your message</h2>'
        '<p>Fill in the outline, then copy it into your own message. This page does not save or send a draft.</p>'
        '<p id="feedback-person-line" hidden><strong id="feedback-person"></strong></p>'
        '<label for="feedback-template">Correction or new evidence</label>'
        '<textarea id="feedback-template" rows="12" autocomplete="off" spellcheck="true">'
        'Person or record ID\n\nPage address\n\nSuggested correction\n\n'
        'Source, date and reference\n\nWhat this source establishes\n</textarea>'
        '<button type="button" hidden id="feedback-copy">Copy the outline</button>'
        '<p role="status" id="feedback-result"></p></section>'
        + maintainer(config)
        + '<p><a href="about.html">About the research</a> · <a href="privacy.html">Publication policy</a></p>'
    )


def explore(routes, name):
    return (
        '<header class="editorial-hero"><p class="eyebrow">Explore</p>'
        f'<h1>Choose a way into the family</h1><p class="lead">{text(name)}</p></header>'
        + route_grid(routes, [
            ("catalogue.html", "people", "People", "Find a person by name, place, identifier or relative.", "Search people"),
            ("tree.html", "family", "The family atlas", "See how families fit together across generations.", "Open the tree"),
            ("branches.html", "places", "Families & localities", "Follow one family in the places it lived.", "Read a study"),
            ("connections.html", "family", "A connection between two people",
             "Trace a relationship and check the evidence behind each link.", "Find a connection"),
            ("early-records.html", "records", "The early records",
             "Explore the earliest references and see which ones have a known date.", "Browse early records"),
            ("map.html", "places", "The map", "Locate the places connected with a person or a source.", "Open the map"),
        ])
        + '<p class="research-more"><a href="research-tools.html">Research tools</a>'
          '<a href="sitemap.html">Browse the site map</a><a href="statistics.html">Statistics explorer</a></p>'
    )

def record_groups(entries, field, path, title, labels=None):
    """Keep the group jump links usable on compact pages and without scripts."""
    from collections import defaultdict
    from urllib.parse import quote

    grouped = defaultdict(list)
    for entry in entries:
        grouped[entry.tags.get(field) or ""].append(entry)
    if not grouped:
        return ""
    cards = []
    for key, rows in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0].casefold()))[:24]:
        years = sorted(r.year for r in rows if r.year)
        dates = " · " + "–".join(str(y) for y in dict.fromkeys((years[0], years[-1]))) if years else ""
        count = f"{len(rows):,} record" + ("s" if len(rows) != 1 else "")
        label = (labels or {}).get(key, key)
        url = path + "?" + field + "=" + quote(key, safe="") + "#readings"
        cards.append(f'<a href="{text(url)}"><strong>{text(label)}</strong><span>{count}{dates}</span>'
                     '<span aria-hidden="true">→</span></a>')
    more = '<p>Use the filters to find every group.</p>' if len(grouped) > 24 else ""
    return (f'<section class="reading-groups"><h2>{text(title)}</h2><nav aria-label="{text(title)}">'
            + "".join(cards) + '</nav>' + more + '</section><div id="readings"></div>')


def transcription_guide(reader, transcripts):
    """A cover may use only a public reading and its own approved image."""
    from collections import Counter
    from urllib.parse import quote

    if not transcripts:
        return ""
    originals = sum(r.tags.get("copy") == "Published copy" for r in transcripts)
    people = Counter()
    cover = ""
    featured = None
    for cid, record in reader.citations.items():
        if not record.get("transcription"):
            continue
        people.update(reader.record_people[cid])
        if not featured:
            featured = (reader.transcription_paths[cid], record)
        image = next((url for url, _ in reader.copies[cid]
                      if url.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))), "")
        if image and not cover:
            cover = (f'<a href="{text(reader.transcription_paths[cid])}"><img src="{text(image)}" alt="Open the transcription '
                     'and its published copy"></a>')
    if not cover and featured:
        url, record = featured
        passage = record["transcription"].strip()
        snippet = passage[:270].rstrip() + ("…" if len(passage) > 270 else "")
        cover = (f'<blockquote>{text(snippet)}</blockquote><figcaption>'
                 + link(url, record.get("record_title") or "Read the entry") + "</figcaption>")
    guide = (
        '<nav class="reader-links" aria-label="Reading library"><a href="records.html">Records</a> · '
        '<a href="sources.html">Sources</a> · <a href="source-copies.html">Copies to obtain</a></nav>'
        '<header class="reading-hero"><div><p class="eyebrow">Transcriptions</p>'
        '<h1>Read the records.<br>Follow the evidence.</h1>'
        '<p class="lead">Check a reading against its citation, the people linked to it and any published copy.</p>'
        '<a href="#readings">Search the full text ↓</a></div>'
        f'<figure class="reading-cover">{cover}</figure></header>'
        '<dl class="reading-counts">'
        + "".join(f'<div><dt>{label}</dt><dd>{count:,}</dd></div>' for label, count in (
            ("Transcriptions", len(transcripts)), ("With a linked copy", originals),
            ("Text only", len(transcripts) - originals)))
        + "</dl>"
    )
    if people:
        frequent = sorted(people, key=lambda pid: (-people[pid], reader.label(pid).casefold(), pid))[:24]
        guide += (
            '<details class="reading-people"><summary>People linked to the readings · '
            + f'{len(people):,}</summary><p>A record may mention a witness, a relative or someone with the same name. '
            'Check the source before joining two identities.</p><ul>'
            + "".join(f'<li>{link(reader.urls[pid], reader.label(pid))} · '
                      + link("transcriptions.html?person=" + quote(pid, safe="") + "#readings",
                             f"{people[pid]} reading" + ("s" if people[pid] != 1 else ""))
                      + '</li>' for pid in frequent)
            + '</ul>' + ('<p>Showing the 24 most frequently linked people.</p>' if len(people) > 24 else "")
            + '</details>'
        )
    return guide + record_groups(transcripts, "collection", "transcriptions.html", "Explore the collections")


def _place_letters(places, people, areas, urls):
    groups = {}
    for pid, place in sorted(places.items(), key=lambda pair: (pair[1]["name"].casefold(), pair[0])):
        name = place["name"]
        initial = name[:1].upper() or "#"
        rows = groups.setdefault(initial, [])
        n = len(people[pid])
        row = link(urls[pid], name)
        rows.append(f'<li>{row}<small>{text(areas[pid])} · {n:,} {"person" if n == 1 else "people"}</small></li>')
    buttons, sections = [], []
    for index, (initial, rows) in enumerate(groups.items()):
        suffix = initial.lower() if initial.isascii() and initial.isalpha() else f"group-{index}"
        anchor = "places-" + suffix
        buttons.append(link("#" + anchor, initial))
        sections.append(
            f'<section class="places-letter" id="{anchor}"><h3>{text(initial)}</h3>'
            + '<ul class="places-a-z-list">' + "".join(rows) + "</ul></section>"
        )
    return ('<nav class="place-letters" aria-label="Browse places by letter">' + "".join(buttons)
            + "</nav>" + "".join(sections))


def place_alphabet(places, people, areas, urls, compact):
    """Use the shared data for long lists, keeping the regional pages for offline browsing."""
    if not places:
        return ""
    body = '<div data-place-alphabet></div>' if compact else _place_letters(places, people, areas, urls)
    return (
        '<section id="places-a-z" aria-labelledby="places-az"><h2 id="places-az">All places A–Z</h2>'
        + '<p><a href="place-index.html">Browse all places with their families and studies</a></p>'
        + body + '</section>'
    )


def collection_status(reader):
    """Describe published counts and dates without inventing a compilation timestamp."""
    from .shell import latest_date, readable_date

    def recent(papers=(), findings=()):
        value = latest_date(findings, papers)
        return readable_date(value) if value else "No date supplied"

    mapped = sum(p.get("latitude") is not None and p.get("longitude") is not None for p in reader.places.values())
    rows = [
        ("catalogue.html", "Research catalogue", f"{len(reader.people):,} people · {len(reader.citations):,} citations",
         recent(reader.studies.values(), reader.project["findings"])),
        ("tree.html", "Family tree", f"{len(reader.rels):,} relationships · {len(reader.family_index):,} connected groups", ""),
        ("library.html", "Research studies", f"{len(reader.studies):,} studies", recent(reader.studies.values())),
        ("findings.html", "Latest findings", f'{len(reader.project["findings"]):,} entries',
         recent(findings=reader.project["findings"])),
        ("map.html", "Map", f"{mapped:,} of {len(reader.places):,} places with coordinates", ""),
    ]
    return (
        '<h2>Collection coverage</h2><div class="table-wrap"><table class="collection-status">'
        '<caption>Dates come from the latest published finding or study update.</caption>'
        '<thead><tr><th>Collection</th><th>Coverage</th><th>Latest research update</th></tr></thead><tbody>'
        + "".join(f'<tr><th scope="row">{link(url, title)}</th><td>{text(count)}</td><td>{text(date or "—")}</td></tr>'
                  for url, title, count, date in rows) + '</tbody></table></div>'
    )


def evidence_contents(grades):
    """Jump to a definition without repeating its anchor or changing its meaning."""
    from .labels import guide_entries

    targets = {}
    for key, _, _, group in guide_entries(grades):
        targets.setdefault(group, "#" + key)
    return (
        '<nav class="evidence-contents" aria-label="Evidence topics">'
        '<a href="#at-a-glance">Labels at a glance</a>'
        + "".join(link(url, label) for label, url in targets.items())
        + '<a href="#label-wording">Wording on the page</a><a href="#privacy">Privacy</a></nav>'
    )


def evidence_wording(grades):
    from .labels import CONFIDENCE

    pairs = [(grade["label"], grade["confidence"]) for grade in grades.values()]
    pairs.extend([("Unassessed tree link", "unknown"), ("Probable with a recorded percentage", "probable")])
    return (
        '<section class="label-wording" id="other-wording"><h2 id="label-wording">How the wording maps to confidence</h2>'
        '<p>Project-specific grades can describe the evidence more precisely. The catalogue and charts '
        'group each of these under the standard label shown here.</p>'
        '<details><summary>Wording and standard labels</summary>'
        '<div class="table-wrap"><table><thead><tr><th>Wording on the page</th><th>Standard label</th></tr></thead><tbody>'
        + "".join(
            f'<tr><td>{text(label)}</td><td>{link("#confidence-" + value, CONFIDENCE[value][0])}</td></tr>'
            for label, value in pairs
        ) + '</tbody></table></div></details><p>Marks imported from another tree describe that tree’s assessment. '
          'Check the project’s own confidence label before treating a relationship as established.</p></section>'
    )

"""Public reading guides and navigation built from the available project routes."""

from __future__ import annotations

from .directories import link, text
from .shell import icon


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
        '<nav class="research-secondary" aria-label="Further research">'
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

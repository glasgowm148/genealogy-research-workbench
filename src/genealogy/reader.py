"""Reader views derived from the same privacy-filtered records as the catalogue."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any, Callable
from urllib.parse import quote

from . import browse as catalogue_indexes, candidates, duplicates, family_page, research_pages, source_collections, study_editions
from .editorial import (
    collection_status, correction_link, explore, maintainer, record_groups, research_tools, resources,
    study_library, take_part, transcription_guide,
)
from .transcription import family_guide, guided_reading
from .maps import boundary_paths
from .portable import STANDALONE
from .study_page import Notebook
from .shell import ICONS, latest_date, readable_date
from .config import ProjectConfig, home_settings
from .catalogue import VITAL_KINDS, personal_event, reviewed_vitals, vital_event
from .dates import additional_years, display_date, vital_year, year_of
from .directories import Directories, Entry, cards, external_url, header, link, script_data, short, text
from .review import conflicts, context as review_context
from .labels import OUTSTANDING, assessment_label, change_label, relationship_label, status_label

Row = dict[str, Any]


def document_target(target: str) -> bool:
    """Allow safe relative document links, never an active web page or script."""
    path = PurePosixPath(target)
    return (
        target == path.as_posix()
        and ":" not in target.split("/")[0]
        and not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in target
        and not any(ord(c) < 32 for c in target)
        and path.suffix.lower() in {".jpg", ".jpeg", ".webp", ".png", ".gif", ".avif", ".pdf", ".txt"}
    )


def words(value: Any) -> str:
    return str(value or "").replace("_", " ").replace("-", " ").strip().capitalize()


def opaque(*parts: str) -> str:
    return sha256("\0".join(parts).encode()).hexdigest()


def family_path(root: str) -> str:
    return "branches/g-" + opaque(root) + ".html"


def period(year: int | None) -> str:
    if not year:
        return "Undated"
    return f"{year // 100 * 100}s"


def joined(*parts: Any) -> str:
    """Separate independent facts so neighbouring names cannot create a new name."""
    return " · ".join(str(v) for v in parts if v)


@dataclass
class Reader:
    project: Row
    config: ProjectConfig
    routes: dict[str, tuple[str, str]]
    urls: dict[str, str]
    label: Callable[[str], str]
    region: Callable[[Row], str]
    indexes: Directories
    findings_by_date: list[Row]
    similar: dict[str, list[tuple[str, duplicates.Comparison]]] = field(default_factory=dict)
    area_members: dict[str, tuple[str, list[str]]] = field(default_factory=dict)
    notebook_guides: dict[str, Notebook] = field(default_factory=dict)
    atlas_path: str = STANDALONE

    def __post_init__(self):
        self.source_groups = set()
        self.pages = self.indexes.pages
        self.files = self.indexes.files
        self.people = {r["id"]: r for r in self.project["people"]}
        self.places = {r["id"]: r for r in self.project["places"]}
        self.rels = {r["id"]: r for r in self.project["relationships"]}
        self.events = {r["id"]: r for r in self.project["events"]}
        self.studies = {r["id"]: r for r in self.project["studies"]}
        self.sources = {r["id"]: r for r in self.project["sources"]}
        self.citations = {r["id"]: r for r in self.project["citations"]}
        self.participants = defaultdict(set)
        for eid, event in self.events.items():
            self.participants[eid].update(event.get("participant_ids", []))
        for pid, person in self.people.items():
            for eid in person.get("event_ids", []):
                self.participants[eid].add(pid)
        self.supported_relations = defaultdict(list)
        for rel in self.rels.values():
            for cid in rel.get("claim_ids", []):
                self.supported_relations[cid].append(rel["id"])
        self.claims = {row["id"]: row for row in self.project["claims"]}
        self.vital_reviews = reviewed_vitals(self.claims.values())
        self.claim_citations = {cid: set(c.get("citation_ids", [])) for cid, c in self.claims.items()}
        self.evidence = {e["id"]: e for e in self.project["evidence"]}
        self.disputes = conflicts(self.project, self.config.grades)
        self.assessments = defaultdict(list)
        for evidence in self.project["evidence"]:
            self.assessments[evidence["citation_id"]].append(evidence)
            self.claim_citations.setdefault(evidence["claim_id"], set()).add(evidence["citation_id"])
        self.cited_by = defaultdict(list)
        for cid, refs in self.claim_citations.items():
            for rid in sorted(refs):
                self.cited_by[rid].append(cid)
        self.findings = defaultdict(list)
        self.finding_citations = {}
        for finding in self.findings_by_date:
            cited = [
                *finding.get("citation_ids", []),
                *(self.evidence[e]["citation_id"] for e in finding.get("evidence_ids", []) if e in self.evidence),
            ]
            self.finding_citations[finding["id"]] = list(dict.fromkeys(cited))
            for cid in self.finding_citations[finding["id"]]:
                self.findings[cid].append(finding["id"])
        self.study_people = {
            sid: list(
                dict.fromkeys(
                    [p for p in s.get("related_ids", []) if p in self.people]
                    + [p for g in s.get("groups", []) for p in g.get("member_ids", []) if p in self.people]
                )
            )
            for sid, s in self.studies.items()
        }
        self.search_rows = []
        births, deaths = defaultdict(list), defaultdict(list)
        self.event_places = defaultdict(set)
        for eid, event in self.events.items():
            for pid in self.participants[eid]:
                if event.get("place_id") in self.places:
                    self.event_places[pid].add(event["place_id"])
                if pid in event.get("non_principal_ids", []):
                    continue
                if event["kind"].casefold() in VITAL_KINDS["birth"]:
                    births[pid].append(personal_event(event, pid, self.vital_reviews))
                elif event["kind"].casefold() in VITAL_KINDS["death"]:
                    deaths[pid].append(personal_event(event, pid, self.vital_reviews))
        self.births = {pid: vital_event(events, "birth") for pid, events in births.items()}
        self.deaths = {pid: vital_event(events, "death") for pid, events in deaths.items()}

    def links(self, ids, limit=5) -> list[tuple[str, str]]:
        return [(self.urls[i], short(self.label(i), 78)) for i in dict.fromkeys(ids) if i in self.urls][:limit]

    def subjects(self, subject: str) -> set[str]:
        if subject in self.rels:
            r = self.rels[subject]
            return {r["object_id"], r["subject_id"]}
        if subject in self.events:
            return self.participants[subject]
        return {subject} if subject in self.people else set()

    def review_conflicts(self, grades):
        for rid, conflict in self.disputes.items():
            pid, other, reason = conflict
            if rid in self.events:
                table, row = "event", self.events[rid]
                tag, status = "Date conflict", "Needs review"
                title = joined(self.label(pid), words(row["kind"]), display_date(row["date"], row["date_precision"]))
                alternative = joined(words(other["kind"]), display_date(other["date"], other["date_precision"]))
                related = [pid, row.get("place_id"), other.get("place_id")]
            else:
                table, row = "relationship", self.rels[rid]
                tag, status = "Role conflict", relationship_label(row, grades)
                title = joined(self.label(pid), words(row["kind"]), self.label(row["object_id"]))
                alternative = joined(words(other["kind"]), relationship_label(other, grades))
                related = [pid, row["object_id"]]
            yield Entry(
                short(title), self.urls[rid], reason + " Compare " + alternative + ".",
                {"kind": tag, "status": status},
                [(self.urls[other["id"]], "Other record"), *self.links(related)],
                key=opaque("link" if table == "relationship" else "event", rid), record_id=rid,
                review_context=review_context(table, row, conflict),
            )

    def research(self, parent_kinds: set[str], grades: dict) -> None:
        from .cohorts import sex_label

        sex = self.recorded_sex = {}
        for claim in self.claims.values():
            if claim["predicate"] == "sex" and claim.get("status") != "rejected" and claim.get("value"):
                sex.setdefault(claim["subject_id"], sex_label(claim["value"]))
        pending, audit, matches, staged = [], [], [], []
        closed = []
        documented, promoted = Counter(), set()
        person_links = defaultdict(list)
        self.parent_candidates = defaultdict(list)
        for rel in self.rels.values():
            person_links[rel["subject_id"]].append(rel)
            if (grades.get(rel.get("grade"), {}).get("confidence") or rel["confidence"]) == "documented":
                documented[words(rel["kind"])] += 1

        def item(row, kind, title, detail="", links=(), tags=None):
            rid = row["id"]
            table = {"Question": "question", "Finding": "finding", "Amendment": "finding",
                     "Hypothesis": "hypothesis", "Profile identity": "study"}.get(kind)
            return Entry(
                short(title),
                self.urls[rid],
                short(detail, 370),
                {"kind": kind, "status": status_label(row.get("status")), **(tags or {})},
                self.links(links),
                year_of(row.get("recorded_on")),
                opaque(kind, rid),
                record_id=rid,
                review_context=review_context(table, row) if table else {},
            )

        # The archive keeps closed decisions for browsing. Only open
        # actions go into the editable review queue.
        def collect(row, entry, default="open"):
            status = str(row.get("status") or default).casefold()
            if status in OUTSTANDING:
                pending.append(entry)
            elif status in {"resolved", "closed", "reviewed", "rejected", "final", "confirmed", "disproved", "applied"}:
                closed.append(entry)

        for row in self.project["questions"]:
            collect(row, item(
                row, "Question", row["question"], joined(row.get("resolves"), row.get("next_record")),
                row.get("related_ids", []), {"priority": words(row.get("priority"))},
            ))
        for row in self.project["hypotheses"]:
            collect(row, item(
                row, "Hypothesis", row["statement"],
                joined(*row.get("supports", [])[:1], *row.get("objections", [])[:1]), row.get("related_ids", []),
            ))
        for row in self.project["findings"]:
            if row.get("changes") or str(row.get("status") or "draft").casefold() in OUTSTANDING:
                collect(row, item(
                    row, "Amendment" if row.get("changes") else "Finding",
                    row["conclusion"], row.get("limitations"), row.get("related_ids", []),
                ), "draft")
            for change in row.get("changes", []):
                rid = change["record_id"]
                if rid not in self.rels:
                    continue
                before = change_label(change, "before", grades) if change.get("before") else "Not recorded"
                after = change_label(change, "after", grades)
                relation = self.rels[rid]
                old = grades.get(change.get("before"), {}).get("confidence") or change.get("before")
                new = grades.get(change["after"], {}).get("confidence") or change["after"]
                change_type = "Reassessment"
                if not old:
                    change_type = "First assessment"
                elif new == "documented" and old != new:
                    promoted.add(rid)
                    change_type = "Newly documented"
                elif old == "documented" and new != old:
                    change_type = "Revised down"
                step = f"{before} → {after}"
                entry = item(
                    row,
                    words(relation["kind"]),
                    self.label(rid),
                    joined(step, change.get("note"), row["conclusion"]),
                    [rid, relation["subject_id"], relation["object_id"], *row.get("citation_ids", [])],
                    {"before": before, "after": after, "change": change_type},
                )
                entry.key = opaque(row["id"], rid, step)
                entry.reviewed_on = row.get("recorded_on") or ""
                audit.append(entry)
        assessments = defaultdict(list)
        for evidence in self.evidence.values():
            assessments[evidence["claim_id"]].append(evidence)
        for pid, rels in person_links.items():
            possible = [
                r
                for r in rels
                if r["kind"].casefold() in parent_kinds
                and r.get("confidence") != "disproved"
                and grades.get(r.get("grade"), {}).get("confidence") != "disproved"
            ]
            for row in possible:
                grade = grades.get(row.get("grade"), {}).get("confidence") or row["confidence"]
                if grade == "documented":
                    continue
                role = words(row["kind"])
                if role == "Parent":
                    role = {"Male": "Father", "Female": "Mother"}.get(sex.get(row["object_id"]), role)
                title = f"{self.label(pid)} · {self.label(row['object_id'])}"
                assessment = relationship_label(row, grades)
                comparison = "compare.html?a=" + quote(pid, safe="") + "&b=" + quote(row["object_id"], safe="")
                born = self.births.get(pid, {})
                year = year_of(born.get("date"))
                location = self.places.get(born.get("place_id"))
                area = self.region(location) if location else ""
                places = sorted(self.event_places[pid] | self.event_places[row["object_id"]])
                percent = f"{row['estimate']}% recorded estimate" if row.get("estimate") else ""
                clue, caution = research_pages.parent_readings(self, row, assessments)
                entry = Entry(
                    title,
                    self.urls[row["id"]],
                    short(joined(percent, location and location["name"], row.get("rationale"))),
                    {"role": role, "confidence": words(grade), "area": area, "sex": sex.get(pid, "")},
                    [*self.links([pid, row["object_id"]]), (comparison, "Compare evidence")],
                    year=year,
                    key=opaque("link", row["id"]),
                    estimate=row.get("estimate"),
                    candidate_location=joined(*(self.label(pl) for pl in sorted(self.event_places[row["object_id"]]))),
                    clue=clue, caution=caution,
                    terms=joined(*(self.label(p) for p in places)),
                )
                matches.append(entry)
                self.parent_candidates[pid].append((row["object_id"], assessment, comparison, entry))
                if grade in ("possible", "probable") or row.get("tree_status") or row.get("estimate"):
                    staged.append(
                        Entry(
                            title,
                            entry.url,
                            entry.detail,
                            {"kind": role, "status": assessment},
                            entry.links,
                            key=entry.key,
                            record_id=row["id"],
                            review_context=review_context("relationship", row),
                            clue=clue, caution=caution,
                        )
                    )
        self.proposals = research_pages.profile_proposals(self)
        self.editions = study_editions.publish(self)
        for sid in self.proposals:
            row = self.studies[sid]
            pending.append(item(row, "Profile identity", row["title"], row.get("summary"), row.get("related_ids", [])))
        related = {row["id"]: row.get("related_ids", []) for key in ("questions", "hypotheses", "findings", "studies")
                   for row in self.project[key]}
        questions = {row["id"]: row for row in self.project["questions"]}
        for entry in [*pending, *closed]:
            members = [self.people[pid] for pid in related[entry.record_id] if pid in self.people]
            entry.terms = " · ".join(
                str(value) for p in members
                for value in [self.label(p["id"]), *(v["value"] for v in p.get("external_ids", [])),
                              *(self.label(place) for place in sorted(self.event_places[p["id"]]))]
            )
            if entry.record_id in self.proposals:
                entry.tags["profiles"] = "New profile suggested"
            elif members:
                count = sum(bool(p.get("external_ids")) for p in members)
                entry.tags["profiles"] = (
                    "All named people linked"
                    if count == len(members)
                    else "Some people linked"
                    if count
                    else "No external links"
                )
            if entry.record_id not in questions:
                continue
            question = questions[entry.record_id]
            entry.tags["plan"] = (
                "Next record supplied"
                if question.get("next_record")
                else "Evidence needed"
                if question.get("resolves")
                else "No plan recorded"
            )
        # A proposal is only a local draft. Nothing here writes an assessment or calls a provider.
        self.pending, self.closed = pending, closed
        pending.sort(key=lambda e: (e.tags.get("priority") != "High", -(e.year or 0), e.title.casefold()))
        self.queue_paths = research_pages.queue(self)
        audit.sort(key=lambda e: e.title.casefold())
        audit.sort(key=lambda e: e.reviewed_on, reverse=True)
        automatic = False
        for lead in candidates.leads(self, parent_kinds, grades):
            automatic = True
            child, parent = lead.child, lead.parent
            compare = "compare.html?a=" + quote(child, safe="") + "&b=" + quote(parent, safe="")
            key = opaque("suggestion", child, parent, lead.role)
            location = self.places.get(self.births.get(child, {}).get("place_id"))
            places = sorted(self.event_places[child] | self.event_places[parent])
            entry = Entry(
                f"{self.label(child)} · {self.label(parent)}", self.urls[child] + "#candidate-" + key,
                lead.label,
                {"role": lead.role, "confidence": "Unassessed", "area": self.region(location) if location else "",
                 "sex": sex.get(child, ""), "origin": "Calculated lead"},
                [*self.links([child, parent]), (compare, "Compare evidence")],
                year=year_of(self.births[child].get("date")), key=key, score=lead.score, reasons=lead.reasons,
                clue=(self.urls.get(lead.event, ""), lead.reasons[0]),
                caution=("", lead.caution), terms=joined(*(self.label(p) for p in places)),
                candidate_location=joined(*(self.label(pl) for pl in sorted(self.event_places[parent]))),
            )
            matches.append(entry)
            self.parent_candidates[child].append((parent, f"Search priority {lead.score}/100", compare, entry))
        if automatic:
            for match in matches:
                match.tags.setdefault("origin", "Recorded proposal")
        matches.sort(
            key=lambda e: (
                e.score is not None,
                -(e.score or e.estimate or 0),
                {"Probable": 0, "Possible": 1}.get(e.tags["confidence"], 2),
                e.title.casefold(),
            )
        )
        shortcuts = (
            '<p class="reader-links">'
            + " · ".join(
                link(f"{key}.html", title)
                for key, title in (
                    ("queue", "Pending research"),
                    ("subjects", "Subjects"),
                    ("candidate-matches", "Parentage"),
                    ("profile-matches", "Profiles"),
                    ("relationship-audit", "Changes"),
                    ("review", "Review decisions"),
                )
            )
            + "</p>"
        )
        add = self.indexes.add
        add(
            "queue",
            "Research",
            "Held and pending research",
            "Review open research and check earlier decisions. Closed entries are read-only.",
            pending,
            {
                "kind": "Item type",
                "priority": "Priority",
                "status": "Status",
                "profiles": "External profiles",
                "plan": "Research plan",
            },
            before=shortcuts + research_pages.suggestions(self) + (
                '<p>Stage a decision here or in <a href="review.html">Review decisions</a>. '
                'Staged items are saved only in this browser. Export them to share your decisions.</p>'
                if pending else ""
            ),
            review=bool(pending), closed=closed,
        )
        duplicates_enabled = "duplicates.html" in self.routes
        parent_summary = research_pages.candidate_summary(matches, self.similar, duplicates_enabled)
        add(
            "candidate-matches",
            "Ranked research worklist",
            "Strong candidate matches" if automatic else "Candidate matches",
            "Check the evidence for each possible parent. Years and recorded sex refer to the child. "
            "Percentages are the researcher’s own estimates. A lead alone cannot establish parentage.",
            matches,
            {"role": "Parent role", "confidence": "Confidence", "area": "Birth region", "sex": "Recorded sex",
             "origin": "Lead type"},
            before=parent_summary + '<h2 id="parent-matches">Potential parentage</h2>'
            + (candidates.METHOD if automatic else ""), after=shortcuts,
            years=True,
            empty="There are no unresolved public parent links.",
        )
        audit_summary = (
            '<dl class="cohort-metrics">'
            f'<div><dt>Recorded changes</dt><dd>{len(audit):,}</dd></div>'
            f'<div><dt>Links raised to documented</dt><dd>{len(promoted):,}</dd></div>'
            f'<div><dt>Documented today</dt><dd>{sum(documented.values()):,}</dd></div></dl>'
            '<details class="audit-method"><summary>How these counts differ</summary>'
            '<p>Each change needs a public finding. A first assessment has no earlier grade to compare. '
            'A link can change more than once and counts only once among the links raised to documented. '
            'The current tree also includes documented links without a recorded change.</p></details>'
        )
        by_kind = "".join(
            f"<li>{text(kind)} · {count:,}</li>" for kind, count in sorted(documented.items())
        )
        add(
            "relationship-audit",
            "Research",
            "Relationship changes",
            "Follow the evidence behind each change. An absent earlier assessment means the previous position was not recorded.",
            audit,
            {"kind": "Relationship", "change": "Change", "before": "Earlier assessment",
             "after": "New assessment", "status": "Status"},
            years=True,
            before=shortcuts + audit_summary + "<h2>Recorded confidence changes</h2>",
            after='<h2>Current documented relationships</h2>'
            + ("<ul>" + by_kind + "</ul>" if by_kind else "<p>No relationships are marked documented.</p>")
            + '<p><a href="tree.html">See these relationships in the tree →</a></p>',
            empty="No public finding records a relationship change.",
        )
        issues = list(self.review_conflicts(grades))
        flagged = {e.record_id for e in issues}
        review = pending + issues + [e for e in staged if e.record_id not in flagged]
        add(
            "review",
            "Research",
            "Review decisions",
            "Compare the recorded facts with the research. Stage a sourced decision and export it for review.",
            review,
            {"kind": "Type", "status": "Recorded assessment"},
            review=True,
            headline="Turn a conclusion into a clear decision.",
            before=('<aside class="review-notice"><strong>Decisions stay in this browser.</strong> '
                    'The project changes only after a researcher checks and applies a proposal.</aside>' + shortcuts),
            after='<section class="evidence-note"><h2>Publishing a decision</h2>'
            '<p>Export the staged decisions and give the file to the project researcher. '
            'Each item includes its public record ID, assessment and source. '
            'A reviewer can check the original record and update the project. '
            'Staging or exporting a decision leaves the published tree unchanged.</p></section>',
        )
        profiles = []
        self.match_audit = []
        external = defaultdict(list)
        for pid, person in self.people.items():
            for identifier in person.get("external_ids", []):
                external[identifier["system"], identifier["value"]].append(pid)
        for pid, person in self.people.items():
            refs = person.get("external_ids", [])
            conflicts = {other for ref in refs for other in external[ref["system"], ref["value"]] if other != pid}
            state = "Shared ID" if conflicts else "Linked" if refs else "No external link"
            self.match_audit.append({
                "id": pid, "url": self.urls[pid], "state": state, "identifiers": refs,
                "conflicts": sorted(conflicts), "former_ids": person.get("former_ids", []),
            })
            profiles.append(
                Entry(
                    self.label(pid),
                    self.urls[pid],
                    short(joined(*(f"{r['system']} · {r['value']}" for r in refs))),
                    {"match": state, "merged": "Former IDs" if person.get("former_ids") else "No former IDs"},
                    self.links(sorted(conflicts)),
                    terms=joined(pid, *(v["value"] for v in refs),
                                 *(self.label(place) for place in sorted(self.event_places[pid]))),
                )
            )
        profiles.sort(key=lambda e: (e.tags["match"] != "Shared ID", e.title.casefold()))
        duplicate_link = (
            '<p><a href="duplicates.html">Check possible duplicates →</a></p>'
            if "duplicates.html" in self.routes
            else ""
        )
        states = Counter(entry.tags["match"] for entry in profiles)
        quick_links = " · ".join(
            link("?match=" + quote(state), f"{state} ({count:,})") for state, count in sorted(states.items())
        )
        add(
            "profile-matches",
            "People",
            "Profile matching audit",
            "Check profile identities alongside the research that mentions them. A shared identifier needs a closer look.",
            profiles,
            {"match": "Match", "merged": "ID history"},
            before=shortcuts + duplicate_link + (f"<p>{quick_links}</p>" if quick_links else ""),
        )
        self.pages["research-tools.html"] = research_tools(self.routes)
        self.pages["research.html"] += "<h2>Research tools</h2>" + shortcuts
        self.pages["findings.html"] += "<h2>Follow the research</h2>" + shortcuts

    def finding_indexes(self, groups: dict[str, Counter[str]], newest: dict[str, Row], paths: dict[str, str]) -> None:
        """Make the full groups browsable beyond the most frequent subjects on the log."""
        self.finding_groups = groups
        self.finding_paths = paths
        for key, counts in groups.items():
            if not counts:
                continue
            study = key == "study"
            entries = []
            for rid, count in counts.items():
                row = newest[rid]
                item = self.studies[rid] if study else self.places[rid]
                name = item["title"] if study else item["name"]
                category = words(item.get("kind")) if study else self.region(item)
                when = row.get("recorded_on") or "Undated"
                query = f"findings.html?{key}={quote(rid, safe='')}"
                entries.append(
                    Entry(
                        short(name),
                        paths.get(rid, query),
                        joined(f"{count:,} finding{'s' if count != 1 else ''}", when, short(row["conclusion"])),
                        {"group": short(category, 80)},
                        [(self.urls[rid], f"Open {key}"), (self.urls[row["id"]], "Read finding")]
                        + ([(query, "Filter the complete log")] if rid in paths else []),
                        terms=name if len(name) > 220 else "",
                    )
                )
            entries.sort(key=lambda entry: entry.title.casefold())
            jump = ""
            if not study:
                jump = (
                    '<details class="finding-jump"><summary>Jump to a place '
                    f'({len(entries):,})</summary><ul data-finding-jumps>'
                    + "".join(f'<li>{link(e.url, e.title)}</li>' for e in entries[:18])
                    + '</ul></details>'
                )
            self.indexes.add(
                f"findings-by-{key}",
                "Research",
                f"Findings by {key}",
                ("Choose a study to filter the full log." if study else
                 "Findings include people and events recorded at each place. Choose a place to filter the full log.")
                + " Each entry shows its most recent dated finding when available.",
                entries,
                {"group": "Study type" if study else "Region"},
                before='<p><a href="findings.html">All findings</a></p>' + jump,
            )

    def library(self) -> None:
        from .labels import quality_label
        from .markup import references

        def record_link(cid):
            record = self.citations[cid]
            title = record.get("record_title") or self.label(cid)
            return self.references[cid], joined(short(title, 125), record.get("record_date"), quality_label(record))

        studies = []
        notable_entries = defaultdict(list)
        featured = {}
        fields = {}
        ranks = {}
        portraits = {}
        deaths = {}
        for eid, event in self.events.items():
            if event["kind"].casefold() == "death" and event.get("date"):
                for pid in self.participants[eid].difference(event.get("non_principal_ids", ())):
                    deaths[pid] = vital_year(event["date"])
        related = defaultdict(set)
        surname = self.config.catalogue_surname
        variants = self.config.name_variants
        bearers = set()
        if surname:
            bearers = {
                pid for pid, p in self.people.items()
                if any(variants.get(n.casefold(), n).casefold() == surname.casefold()
                       for item in p.get("names", ()) if (n := item.get("surname")))
            }
        for r in self.rels.values():
            if r["kind"].lower() not in {"spouse", "partner", "husband", "wife", "marriage"} or r.get("confidence") == "disproved":
                continue
            a, b = r["subject_id"], r["object_id"]
            if b in bearers:
                related[a].add(b)
            if a in bearers:
                related[b].add(a)
        for claim in self.claims.values():
            if claim.get("status") != "supported":
                continue
            pid, key, value = claim["subject_id"], claim["predicate"].casefold(), str(claim["value"]).strip()
            # A supported portrait caption identifies its subject explicitly.
            # Never choose from unrelated or ambiguous archival scans.
            if key == "portrait" and value and pid not in portraits:
                images = [
                    (url, short(value, 240), self.references[cid])
                    for cid in claim.get("citation_ids", []) if cid in self.references
                    for url, filename in self.copies.get(cid, [])
                    if PurePosixPath(filename).suffix.lower() not in {".pdf", ".txt"}
                ]
                if len(images) == 1:
                    portraits[pid] = images[0]
            elif key == "notability_field":
                fields[pid] = short(value, 88)
            elif key == "notability_rank" and value.isdecimal() and 0 < len(value) <= 5:
                ranks[pid] = int(value)
        for index, sid in enumerate(home_settings(self.config.raw.get("home", {}))["studies"] or []):
            if isinstance(sid, str) and sid in self.studies:
                featured[sid] = index
        by_type = Counter()
        updates = []
        for sid, study in self.studies.items():
            kind = words(study.get("kind")) or "Study"
            by_type[kind] += 1
            ids = self.study_people[sid]
            locations = set(study.get("related_ids", ())) & self.places.keys()
            for person in ids:
                locations.update(self.event_places[person])
            terms = joined(*(self.label(pid) for pid in [*ids, *sorted(locations)]))
            entry = Entry(
                study["title"],
                self.urls[sid],
                short(study.get("summary") or study.get("rationale")),
                {"kind": kind, "status": status_label(study.get("status"))},
                self.links(ids),
                year_of(study.get("updated_on")),
                terms=terms,
            )
            studies.append((featured.get(sid, 10000), entry))
            if study.get("updated_on"):
                updates.append((study["updated_on"], entry))
            if kind.casefold() in {"notable", "notables", "biography", "biographical study"}:
                cited = dict.fromkeys([*study.get("related_ids", []), *references(study.get("body") or "")])
                readings = [record_link(cid) for cid in cited if cid in self.references]
                for pid in ids:
                    notable_entries[pid].append(
                        Entry(
                            self.label(pid),
                            self.urls[pid],
                            short(study.get("summary") or study["title"]),
                            {"field": kind},
                            self.links([sid]) + readings,
                            entry.year,
                        )
                    )
        # A name or an occupation by itself is never a judgement of notability.
        for claim in self.claims.values():
            pid = claim["subject_id"]
            if (
                pid in self.people
                and claim["predicate"].casefold() in {"notable", "notability", "distinction"}
                and claim["status"] != "rejected"
            ):
                notable_entries[pid].append(
                    Entry(
                        self.label(pid),
                        self.urls[pid],
                        short(claim["value"]),
                        {"field": words(claim["predicate"]), "status": status_label(claim["status"])},
                        self.links([claim["id"]]) + [record_link(cid) for cid in sorted(self.claim_citations[claim["id"]])
                                                    if cid in self.references],
                    )
                )
        studies = [e for _, e in sorted(studies, key=lambda t: (t[0], -(t[1].year or 0), t[1].title.casefold()))]
        notables = []
        for pid in sorted(notable_entries, key=lambda p: (p not in bearers, ranks.get(p, 100000), self.label(p).casefold(), p)):
            entries = notable_entries[pid]
            connection = ""
            if bearers:
                connection = (f"{surname} surname bearers" if pid in bearers else
                              "Partner connections" if related[pid] else "Other connections")
            status = joined(*dict.fromkeys(r.tags.get("status") for r in entries))
            details = joined(*dict.fromkeys(r.detail for r in entries))
            first = self.births.get(pid, {})
            year = year_of(first.get("date"))
            dates = joined(f"{words(first.get('kind'))} {year}" if year else "",
                           f"Death {deaths[pid]}" if deaths.get(pid) else "")
            related_links = self.links(sorted(related[pid]), len(related[pid]))
            links = list(dict.fromkeys([ln for r in entries for ln in r.links] + related_links))
            notables.append(Entry(self.label(pid), self.urls[pid], short(details, 530),
                                  {"connection": connection, "field": fields.get(pid, entries[0].tags.get("field", "")),
                                   "status": status}, links, year, terms=joined(details, dates),
                                  portrait=portraits.get(pid), dates=dates))
        connections = Counter(e.tags["connection"] for e in notables if e.tags["connection"])
        groups = '<nav class="reader-links" id="family-connections" aria-label="Biographical groups">' + " ".join(
            link("notables.html?connection=" + quote(k, safe=""), f"{k} ({n:,})") for k, n in connections.items()
        ) + "</nav>" if connections else ""
        opening, updates_html = study_library(self.config.name, studies, by_type, updates)
        self.indexes.add(
            "library",
            "Research",
            "Study collections",
            "Choose a collection or search by title, topic or person. Each study sets out its reasoning and limits.",
            studies,
            {"kind": "Collection", "status": "Status"},
            opening=opening,
            after=updates_html,
            years=True,
        )
        self.indexes.add(
            "notables",
            "People",
            "Notables",
            "People featured in biographical studies or identified in a public claim about their achievements.",
            notables,
            {"connection": "Connection", "field": "Field", "status": "Status"},
            before=groups, years=True,
            empty="No biographies or distinctions have been published yet.",
            after='<p><a href="catalogue.html">Browse everyone in the catalogue →</a></p>',
        )
        self.pages["studies.html"] = (
            '<p class="reader-links"><a href="library.html">Browse collections and filter studies →</a></p>'
            + self.pages["studies.html"]
        )

    def families(self, groups, earliest_of, cohorts, events_by_person, studies_by_subject, group_name, parent_kinds, rejected) -> None:
        """Every connected group is readable without canvas or an interactive map."""
        self.family_index = []
        links_by_person = Counter(r["subject_id"] for r in self.rels.values() if not rejected(r))
        supported = Counter(c["subject_id"] for c in self.claims.values() if c.get("status") == "supported")
        parent_links = defaultdict(list)
        for rel in self.rels.values():
            if rel["kind"].lower() in parent_kinds and not rejected(rel):
                parent_links[rel["subject_id"]].append(rel)
        years = {p[0]: p[3] for p in cohorts}
        entries = []
        for members in groups:
            root = earliest_of(members)
            path = family_path(root)
            title = group_name(members)
            places = Counter(
                e["place_id"] for pid in members for e in events_by_person[pid] if e.get("place_id") in self.places
            )
            areas = Counter()
            for place_id, total in places.items():
                areas[self.region(self.places[place_id])] += total
            studies = list(dict.fromkeys(s["id"] for pid in members for s in studies_by_subject.get(pid, [])))
            dates = sorted(years[p] for p in members if years[p])
            span = "–".join(str(y) for y in dict.fromkeys(dates[:1] + dates[-1:]))
            area = areas.most_common(1)[0][0] if areas else ""
            detail = joined(span, *(self.label(p) for p, _ in places.most_common(3)))
            self.family_index.append(
                {
                    "id": opaque(root),
                    "title": title,
                    "url": path,
                    "people": sorted(members),
                    "region": area,
                    "places": sorted(places),
                    "studies": sorted(studies),
                }
            )
            tree = "tree.html#view=branches&person=" + quote(root, safe="")
            entries.append(
                Entry(
                    title,
                    path,
                    short(detail),
                    {"area": area, "period": period(dates[0] if dates else None)},
                    [(tree, "Explore the tree"), *self.links(studies, 2)],
                    terms=joined(
                        *(self.label(p) for p in members),
                        *(self.label(pl) for pl in places),
                        *(i["value"] for p in members for i in self.people[p].get("external_ids", [])),
                    ),
                )
            )
            self.search_rows.append({"t": title, "k": "page", "u": path, "s": short(detail, 85)})
            ordered = sorted(members, key=lambda p: (years[p] or 10000, self.label(p).casefold(), p))

            lead = family_page.opening(
                self, title, opaque(root), ordered, years, tree, sum(links_by_person[p] for p in members),
                sum(supported[p] for p in members), areas, studies,
            )

            def listing(ids):
                return [
                    '<ul class="family-members">'
                    + "".join(
                        "<li>"
                        + link("../" + self.urls[pid], self.label(pid))
                        + (f' <span class="meta">{years[pid]}</span>' if years.get(pid) else "")
                        + "</li>"
                        for pid in ids[start : start + 24]
                    )
                    + "</ul>"
                    for start in range(0, len(ids), 24)
                ]

            # A person can have several candidate parents. Use the shortest
            # path to a head for placement and show each recorded alternative.
            family = set(members)
            children = defaultdict(list)
            parents = {}
            for pid in ordered:
                parents[pid] = [r for r in parent_links.get(pid, ()) if r["object_id"] in family]
                for rel in parents[pid]:
                    children[rel["object_id"]].append(pid)
            queue = [pid for pid in ordered if not parents[pid]]
            depth = dict.fromkeys(queue, 0)
            for pid in queue:
                for child in children[pid]:
                    if child not in depth:
                        depth[child] = depth[pid] + 1
                        queue.append(child)
            outline = []
            if children:
                lead += (
                    '<p class="reader-links">'
                    + link("../advanced-map.html?person=" + quote(root, safe="") + "&depth=all&lines=family", "Trace family locations")
                    + " · " + link("../tree.html#view=hourglass&person=" + quote(root, safe=""), "Ancestors and descendants")
                    + '</p><p>Each person appears once. Indentation follows the shortest recorded line to a family head. '
                      'Read each link alongside its assessment, especially when more than one parent is proposed.</p>'
                )
                for pid in [*queue, *(p for p in ordered if p not in depth)]:
                    generation = depth.get(pid)
                    label = f"Generation {generation + 1}" if generation is not None else "Placement unresolved"
                    related = [
                        link("../" + self.urls[r["object_id"]], self.label(r["object_id"])) +
                        ' · ' + link("../" + self.urls[r["id"]], relationship_label(r, self.config.grades))
                        for r in parents[pid][:8]
                    ]
                    if len(parents[pid]) > 8:
                        related.append(link("../" + self.urls[pid] + "#relationships", "All parent links"))
                    outline.append(
                        f'<div class="family-row generation-{min(generation or 0, 5)}">'
                        f'<span class="meta">{label}</span><strong>{link("../" + self.urls[pid], self.label(pid))}</strong>'
                        + (f' <span class="meta">{years[pid]}</span>' if years.get(pid) else "")
                        + ('<p>Parents · ' + ' / '.join(related) + '</p>' if related else "")
                        + '</div>'
                    )
            lead += correction_link(self.routes, path, study=title)
            directory = '<div data-family-directory hidden></div>'
            self.indexes.article(
                path,
                "family-groups",
                title,
                lead,
                [
                    ("Linked studies", listing(studies)),
                    ("Family tree", outline),
                    ("", [directory]),
                    ("Group members", [] if outline else listing(ordered)),
                    ("Places in this group", family_page.recorded_places(self, ordered, [p for p, _ in places.most_common()])),
                ],
            )
        self.indexes.add(
            "family-groups",
            "Families & places",
            "Browse family groups",
            "Search all members, places and external profile identifiers. Families with the most people appear first.",
            entries,
            {"area": "Most recorded region", "period": "Earliest birth"},
            before='<p class="reader-links"><a href="branches.html">Surnames and regions</a> · '
            '<a href="family-list.html">Readable family list</a></p>',
        )

    def catalogue_updates(self, facets):
        """Preview the highest priority public profile changes and their evidence."""
        proposals = [p for p in facets if p.get("changes")]
        if not proposals:
            return ""

        def significance(p):
            return max((c[3] for c in p["changes"] if len(c) > 3 and c[3] is not None), default=-1)

        proposals.sort(key=lambda p: (-significance(p), self.label(p["id"]).casefold(), p["id"]))
        cards = []
        for row in proposals[:8]:
            pid = row["id"]
            title = link(self.urls[pid], self.label(pid))
            value = significance(row)
            labels = []
            for rel, action, after, *_ in row["changes"][:3]:
                verb = {"add": "added", "replace": "replaced", "regrade": "reassessed"}[action]
                labels.append(f'{words(rel)} {verb} · {assessment_label(after, self.config.grades)}')
            profile = external_url(row.get("profile_url"))
            cards.append(
                f'<article><h3>{title}</h3>'
                + (f'<p class="meta">Significance {value} of 100</p>' if value >= 0 else "")
                + '<ul>' + "".join(f'<li>{text(v)}</li>' for v in labels) + '</ul>'
                + (f'<a href="{text(profile)}" target="_blank" rel="noopener noreferrer">Open linked profile</a>'
                   if profile else "")
                + '</article>'
            )
        title = (self.config.tree_name + " profiles to update") if self.config.tree_name else "Profiles to update"
        return (
            '<section class="catalogue-proposals" id="profile-updates"><div class="catalogue-statistics-heading">'
            f'<h2>{text(title)}</h2>'
            + link("catalogue.html?needs_update=1&sort=significance#catalogue-filters",
                   f"See all {len(proposals):,} profiles →")
            + '</div><p>These are proposed changes. Open the biography to check the finding behind each one.</p>'
            + '<div class="catalogue-proposal-grid">' + "".join(cards) + '</div></section>'
        )

    def catalogue(self, cohorts, facets, *, published=False) -> None:
        """Add an alphabetical index with ordinary links and catalogue starting points."""
        people = []
        letters = Counter()
        areas = Counter()
        self.without_region = 0
        groups = Counter()
        crossed = 0
        for pid, name, path, year, _, surname, _, born, died, external in cohorts:
            initial = next((c.upper() for c in name if c.isalpha()), "#")
            letters[initial] += 1
            birth = self.births.get(pid) or {}
            when = display_date(birth.get("date"), birth.get("date_precision"))
            event = "Born" if birth.get("kind") == "birth" else words(birth.get("kind"))
            caption = joined(external, f"{event} {when}" if when else "", born)
            people.append(Entry(name, path, caption, {"initial": initial, "surname": surname, "area": born}, year=year))
            if born and died and born != died:
                crossed += 1
            associated = {catalogue_indexes.region_name(p)
                          for i in self.event_places.get(pid, ()) if (p := self.places.get(i))} - {""}
            areas.update(associated)
            if not associated:
                self.without_region += 1
        people.sort(key=lambda r: (r.title.casefold(), r.url))
        self.indexes.add(
            "person-index", "People", "Browse people",
            f"{len(people):,} entries in name order. Follow a name for family, life events and evidence.",
            people, {"initial": "First letter", "surname": "Surname", "area": "Birth region"},
            before='<p class="reader-links"><a href="catalogue.html">Search with relatives, dates and places</a></p>',
            years=True,
        )
        for row in facets:
            groups.update(row.get("study_ids", []))
        self.initials, self.areas, self.catalogue_studies = letters, areas, groups
        if published:
            self.areas, self.without_region = catalogue_indexes.build(self, cohorts, facets)
        located = sum(p.get("latitude") is not None and p.get("longitude") is not None for p in self.places.values())
        families = [g for g in self.family_index if len(g["people"]) > 1]
        linked = sum(len(g["people"]) for g in families)
        values = (
            (len(people), "Historical people"), (len(self.citations), "Record entries"), (located, "Mapped places"),
            (len(families), "Connected families"), (linked, "People in families"), (crossed, "Cross-region life courses"),
            (sum(not p.get("external_id") for p in facets),
             f"No {self.config.tree_name} link" if self.config.tree_name else "Without an external profile"),
            (sum(bool(p.get("open_question")) for p in facets), "With open questions"),
            (sum("original" in p.get("qualities", ()) for p in facets), "With original evidence"),
        )
        newest = latest_date(self.project["findings"], self.studies.values())
        refresh = (f'<p class="catalogue-refresh">Updated <time datetime="{newest}">{readable_date(newest)}</time></p>'
                   if newest else "")
        stats = (
            '<section class="catalogue-statistics" aria-labelledby="catalogue-statistics-title">'
            f'<div class="catalogue-statistics-heading"><div><h2 id="catalogue-statistics-title">Catalogue statistics</h2>{refresh}</div>'
            '<a href="statistics.html">View all statistics →</a></div><div class="statistics-summary">'
            + "".join(f"<div><strong>{count:,}</strong><span>{label}</span></div>" for count, label in values)
            + "</div></section>"
        )
        page = self.pages["catalogue.html"]
        start = page.index('<form class="catalogue-finder"')
        content = page[:start] + stats + page[start:]

        def browse(title: str, base: str, kind: str, counts: Counter) -> str:
            if not counts:
                return ""
            def label(key):
                return self.studies[key]["title"] if key in self.studies and base.endswith("study=") else key
            keys = sorted(counts, key=lambda k: (label(k).casefold(), k))
            # The catalogue can have thousands of groups. Keep the menus small and link the complete index.
            def entry(key):
                target = base + quote(key, safe="")
                if not published:
                    return link(target, label(key))
                sheet = catalogue_indexes.path(kind, key)
                if sheet not in self.pages:
                    return link(target, label(key))
                if kind == "region" and key not in areas:
                    return link(sheet, label(key))
                return link(sheet, label(key)) + ' · ' + link(target, "Filter")
            items = "".join(f'<li>{entry(k)} ({counts[k]:,})</li>' for k in keys[:96])
            extra = ""
            if len(keys) > 96:
                destination = "studies.html" if base.endswith("study=") else "person-index.html" if base.endswith("initial=") else "places.html"
                extra = f'<p>{link(destination, "Browse the full index")}</p>'
            target = ' id="catalogue-regions"' if kind == "region" else ""
            return f'<details><summary>{title} ({len(keys):,})</summary><ul{target}>{items}</ul>{extra}</details>'

        legend = (
            ("Documented", "A record directly supports this relationship."),
            ("Probable", "Several clues point to this link. The evidence is still incomplete."),
            ("Possible", "A candidate relationship needs further research."),
            ("Unassessed", "A tree link is recorded without an evidence assessment."),
        )
        page_end = (
            '<section class="catalogue-featured"><h2>Explore the research</h2>'
            + cards([
                ("records.html", "Search records", "Find a record behind a name, date or place."),
                ("branches.html", "Families and places", "Explore this family in its local setting."),
                ("tree.html", "Family tree", "Follow the generations and compare different connections."),
            ]) + '</section><section class="catalogue-legend"><h2>How to read the evidence</h2>'
            '<dl>' + "".join(f"<div><dt>{title}</dt><dd>{note}</dd></div>" for title, note in legend)
            + '</dl><p><a href="evidence.html">Read the evidence guide</a> before using a proposed link.</p></section>'
            '<section class="catalogue-browse"><h2>Browse the complete catalogue</h2>'
            f'<p class="catalogue-total"><strong>{len(people):,}</strong> {"person" if len(people) == 1 else "people"} in catalogue</p>'
            '<p class="catalogue-links"><a href="person-index.html">Browse the name index</a> · '
            '<a href="data.html">Download research data</a></p>'
            + (f'<p class="catalogue-held"><a href="queue.html">Held and pending research · {len(self.pending):,} '
               f'{"item" if len(self.pending) == 1 else "items"} →</a></p>' if self.pending else "")
            + browse("Browse by name", "person-index.html?initial=", "names", letters)
            + browse("Browse by country or region", "catalogue.html?region=", "region", self.areas)
            + browse("Browse by possible group", "catalogue.html?study=", "group", groups)
            + '</section><details class="catalogue-about"><summary>About this catalogue, privacy and data downloads</summary>'
            '<p>This catalogue contains the public research selection. See '
            '<a href="about-data.html">what is covered</a>, <a href="privacy.html">privacy and publication</a> and '
            '<a href="data.html">data downloads</a>.</p></details>'
        )
        if self.pending or self.closed:
            pending = len(self.pending)
            detail = " · ".join(f"{text(kind)} {count:,}" for kind, count in sorted(Counter(
                e.tags["kind"] for e in self.pending
            ).items()))
            page_end += research_pages.suggestions(self) + (
                '<section class="catalogue-research" id="research-queue"><h2>Research queue</h2>'
                f'<p>{pending:,} open · {len(self.closed):,} closed</p>'
                '<details data-catalogue-queue><summary>Review questions and proposed changes</summary>'
                + (f'<p>{detail}</p><p>Stage decisions locally or <a href="queue.html">open the full queue</a>.</p>'
                   if pending else '<p>All listed questions have a recorded decision.</p>')
                + '<section class="reader-directory" data-directory="queue" aria-label="Catalogue research queue">'
                '<ol class="reader-list" role="list"></ol></section></details></section>'
            )
        self.pages["catalogue.html"] = content + self.catalogue_updates(facets) + page_end

    def add_profile_actions(self, url: str, actions: str) -> None:
        """Keep the public downloads and notes inside the dossier's reading column."""
        page = self.pages[url]
        pos = page.find('<div class="connected-pages">')
        if pos < 0:
            pos = page.rfind("</div></div>")
        self.pages[url] = page[:pos] + actions + page[pos:]

    def candidate_panel(self, pid: str) -> str:
        """Keep proposed parents distinct from confirmed relationships and link back to each assessment."""
        candidates = self.parent_candidates.get(pid)
        if not candidates:
            return ""
        parts = ['<section id="parent-candidates" aria-labelledby="candidate-title">'
                 '<h2 id="candidate-title">Possible parents</h2>'
                 '<p>These published leads need checking. An estimate describes the researcher’s assessment.</p>']
        for parent, assessment, compare, row in candidates:
            if row.score is not None:
                parts.append(
                    f'<details id="candidate-{row.key}"><summary>'
                    + text(joined(row.tags["role"], self.label(parent), assessment))
                    + "</summary><p>Calculated for investigation. No relationship has been added.</p><ul>"
                    + "".join(f"<li>{text(reason)}</li>" for reason in row.reasons)
                    + "</ul><p>" + text(row.caution[1]) + "</p><p>"
                    + link("../" + self.urls[parent], "Read the biography") + " · "
                    + link("../" + compare, "Compare evidence") + " · "
                    + link("../candidate-matches.html#lead-method", "How the score works") + "</p></details>"
                )
                continue
            parts.append(
                f'<details id="candidate-{row.key}"><summary>'
                + text(joined(row.tags["role"], self.label(parent), assessment))
                + "</summary>"
                + (f"<p>{text(row.detail)}</p>" if row.detail else "")
                + '<p>' + link("../" + self.urls[parent], "Read the biography")
                + " · " + link("../" + row.url, "Review the relationship")
                + " · " + link("../" + compare, "Compare evidence") + '</p></details>'
            )
        if len(candidates) > 12:
            url = "../candidate-matches.html?q=" + quote(self.label(pid), safe="")
            parts.append('<p>' + link(url, "Search all candidate matches") + '</p>')
        return "".join(parts) + "</section>"

    def similar_profiles(self, pid: str) -> str:
        pairs = self.similar.get(pid, [])
        if not pairs:
            return ""
        body = []
        for other, pair in pairs[:8]:
            url = "../compare.html?a=" + quote(pid, safe="") + "&b=" + quote(other, safe="")
            body.append(
                f'<tr><td>{link("../" + self.urls[other], self.label(other))}</td>'
                f'<td>{pair.score}/100<br>{text(pair.label)}</td>'
                f'<td>{text(pair.reasons[0])}<br>{text(" ".join(pair.cautions))}</td>'
                f'<td>{link(url, "Compare evidence")}</td></tr>'
            )
        return ('<section id="similar-people"><h2 id="similar-title">Similar people</h2>'
                '<p>These scores rank names to investigate. Verify each identity in the original records.</p>'
                '<div class="table-wrap"><table><thead><tr><th scope="col">Profile</th><th scope="col">Score</th>'
                '<th scope="col">Clue and caution</th><th scope="col">Check</th></tr></thead><tbody>'
                + "".join(body) + '</tbody></table></div>'
                '<a href="../candidate-matches.html#duplicate-matches">All ranked duplicate comparisons →</a></section>')

    def notebook_image(self, pid: str) -> str:
        """Show a single approved record image explicitly linked from this person's account."""
        notebook = self.notebook_guides.get(pid)
        if not notebook or not self.publish_readings:
            return ""
        images = {
            (cid, url) for cid in notebook.related_ids if cid in self.references
            for url, name in self.copies.get(cid, []) if PurePosixPath(name).suffix.lower() not in {".txt", ".pdf"}
        }
        if len(images) != 1:
            return ""
        cid, url = images.pop()
        row = self.citations[cid]
        title = row.get("record_title") or self.sources[row["source_id"]]["title"]
        caption = joined(short(title, 96), display_date(row.get("record_date")))
        return (f'<figure class="profile-document"><a href="../{text(self.references[cid])}">'
                f'<img src="../{text(url)}" alt=""><span>View the record · {text(caption)}</span></a></figure>')

    def source_notebook(self, pid, citations):
        """Only the people who open a notebook need the source readings."""
        notebook = self.notebook_guides.get(pid)
        accounts = notebook.sections if notebook else []
        guide = "".join(accounts)
        if not self.publish_readings or (not guide and len(citations) <= 24 and not any(cid in self.reading_targets for cid in citations)):
            return ""
        anchor = ' id="authored-notebook"' if guide else ""
        heading = (f'<h3 class="notebook-heading"{anchor}>Source notebook</h3>'
                   '<p class="notebook-guide">Check the account above against the original wording, '
                   'record details and citations collected here.</p>')
        counts = []
        if guide:
            studies = len(accounts)
            counts.append(f"{studies:,} studies" if studies != 1 else "1 study")
        if citations:
            counts.append(f"{len(citations):,} records" if len(citations) != 1 else "1 record")
        summary = '<summary>Read the complete source notebook <span>' + ' · '.join(counts) + '</span></summary>'
        if not citations:
            return (heading + '<details class="source-notebook" id="source-notebook">'
                    + summary + guide + '</details>')
        rows = []
        for cid in citations:
            record = self.citations[cid]
            source = self.sources[record["source_id"]]
            path = self.references[cid]
            item = {
                "title": record.get("record_title") or self.label(cid),
                "collection": words(source.get("source_type")) or "Other",
                "date": display_date(record.get("record_date")),
                "source": joined(source["title"], record.get("locator"), self.places.get(record.get("place_id"), {}).get("name")),
                "url": path,
            }
            for label, ids in (("findings", self.findings.get(cid)), ("claims", self.cited_by.get(cid))):
                if ids:
                    item[label] = self.links(ids)
            if self.copies[cid]:
                item["copies"] = self.copies[cid]
            if reading := self.transcription_paths.get(cid):
                item["reading"] = reading
            for field in ("transcription", "quotation", "abstract"):
                if record.get(field):
                    # A register may name hundreds of people. Write its words only once.
                    key = PurePosixPath(path).stem
                    script = f"data/notebooks/{key}.js"
                    if script not in self.files:
                        self.files[script] = ("window.GENEALOGY_NOTEBOOK_" + key.replace('-', '_') + "="
                                              + script_data(record[field]) + ";\n")
                    item.update(kind=field.capitalize(), passage=key)
                    break
            rows.append(item)
        key = PurePosixPath(self.urls[pid]).stem
        self.files[f"data/notebooks/{key}.js"] = "window.GENEALOGY_NOTEBOOK_" + key.replace('-', '_') + "=" + script_data(rows) + ";\n"
        return (
            heading + f'<details class="source-notebook" id="source-notebook" data-notebook="{key}">'
            + summary
            + guide + '<p class="meta">Read the linked records here or open a source for its full evidence and citations.</p>'
            '<div data-notebook-body></div></details>'
        )

    def profile_record_actions(self, cid, claims, findings):
        """Offer the public reading and the assessments that actually cite this entry."""
        actions = []
        target = self.reading_targets.get(cid)
        if target and target != self.references[cid]:
            actions.append(link("../" + target, "Read transcription" if cid in self.transcription_paths else "Record description"))
        if self.copies[cid]:
            if len(self.copies[cid]) == 1:
                actions.append(link("../" + self.copies[cid][0][0], "Open published copy"))
            else:
                actions.append(link("../" + self.references[cid], f"Published copies ({len(self.copies[cid])})"))
        source = self.sources[self.citations[cid]["source_id"]]
        if url := external_url(source.get("url")):
            actions.append(f'<a href="{text(url)}" target="_blank" rel="noopener noreferrer">Original archive ↗</a>')
        # Event and claim anchors are local to this dossier. A matching
        # year or place on its own cannot establish a link to an event.
        events = dict.fromkeys(row["subject_id"] for row in claims if row["subject_id"] in self.events)
        for eid in list(events)[:3]:
            actions.append(link("#r-" + opaque(eid), "Chronology · " + words(self.events[eid]["kind"])))
        for row in claims[:3]:
            actions.append(link("#r-" + opaque(row["id"]), "Evidence · " + short(words(row["predicate"]), 64)))
        for fid in findings[:2]:
            actions.append(link("../" + self.urls[fid], "Finding · " + short(self.label(fid), 80)))
        return ('<div class="register-actions">' + " · ".join(actions) + '</div>') if actions else ""

    def profile_records(self, pid: str, groups) -> str:
        """Show a dated source separately from an event inferred from it."""
        def order(cid):
            return year_of(self.citations[cid].get("record_date")) or 10_000, self.label(cid).casefold(), cid

        citations = sorted(set(groups.get("citations", [])), key=order)
        if not citations:
            if pid not in self.notebook_guides:
                return ""
            return ('<section id="sources" aria-labelledby="profile-source-heading">'
                    '<h2 id="profile-source-heading">Sources</h2>' + self.source_notebook(pid, citations) + '</section>')
        cited = defaultdict(list)
        findings = defaultdict(list)
        for key in groups.get("claims", []):
            for cid in self.claim_citations[key]:
                cited[cid].append(self.claims[key])
        for fid in groups.get("findings", []):
            for cid in self.finding_citations[fid]:
                findings[cid].append(fid)
        items = []
        for cid in citations[:24]:
            row = self.citations[cid]
            source = self.sources[row["source_id"]]
            date = display_date(row.get("record_date"))
            place = self.places.get(row.get("place_id"), {})
            caption = joined(short(source["title"], 90), short(row.get("locator"), 72),
                             place.get("name"), words(row.get("quality")))
            title = row.get("record_title") or self.label(cid)
            evidence = len(self.cited_by[cid])
            research = len(self.findings[cid])
            context = joined(("1 assessment or claim" if evidence == 1 else f"{evidence:,} assessments or claims") if evidence else "",
                             ("1 finding" if research == 1 else f"{research:,} findings") if research else "")
            note = short(row.get("abstract"), 200)
            items.append(
                f'<li id="source-{opaque(cid)}"><div>'
                f'<h3>{link("../" + self.references[cid], short(title, 150))}</h3>'
                f'<span class="profile-date">{text(date or "Date unrecorded")}</span>'
                f'<p class="meta">{text(caption)}</p>'
                + (f'<p>{text(note)}</p>' if note and note != title else "")
                + (f'<p class="meta">{text(context)}</p>' if context else "")
                + self.profile_record_actions(cid, cited[cid], findings[cid])
                + '</div></li>'
            )
        count = len(citations)
        return (
            '<section id="sources" aria-labelledby="profile-source-heading">'
            '<h2 id="profile-source-heading">Sources</h2>'
            + '<details class="profile-register" open><summary>Source register'
            + '<small>Dates refer to records and may differ from life event dates.</small></summary>'
            + '<div class="register-heading">'
            + link("../records.html?person=" + quote(pid, safe=""), f"Browse all source records ({count:,})")
            + '</div><ol id="source-register" class="profile-records" role="list">' + "".join(items) + '</ol>'
            + (f'<p>{link("../records.html?person=" + quote(pid, safe=""), f"See all {count:,} records")}</p>' if count > len(items) else "")
            + '</details>'
            + ('<p><a href="#source-notebook">Read the source notebook</a></p>' if pid in self.notebook_guides else "")
            + self.source_notebook(pid, citations) + '</section>'
        )

    def profiles(self, profiles) -> None:
        """Index public subjects once, including events attended and research on a family link."""
        self.dossier_paths = {}
        originals = {row["id"]: row for key in ("questions", "hypotheses", "findings", "searches")
                     for row in self.project[key]} if profiles else {}
        related = defaultdict(lambda: defaultdict(list))
        for event_id, participants in self.participants.items():
            for pid in sorted(participants):
                related[pid]["events"].append(event_id)
        for rid in self.rels:
            for pid in self.subjects(rid):
                related[pid]["relationships"].append(rid)
        for cid, row in self.claims.items():
            if row["predicate"] != "sex":
                for pid in self.subjects(row["subject_id"]):
                    related[pid]["claims"].append(cid)
        for sid, members in self.study_people.items():
            for pid in members:
                related[pid]["studies"].append(sid)
        for kind in ("questions", "hypotheses", "findings", "searches"):
            for row in self.project[kind]:
                subjects = list(row.get("related_ids", [])) + [c["record_id"] for c in row.get("changes", [])]
                for pid in {p for rid in subjects for p in self.subjects(rid)}:
                    related[pid][kind].append(row["id"])
        for cid, ids in self.record_people.items():
            for pid in ids:
                related[pid]["citations"].append(cid)
        rows = []
        for pid, person in self.people.items():
            groups = related[pid]
            person_url = self.urls[pid]
            records = self.profile_records(pid, groups) + self.candidate_panel(pid) + self.similar_profiles(pid)
            if records:
                page = self.pages[person_url]
                pos = next((page.index(mark) for mark in ('<h2 id="claims">', '<h2 id="studies">', '<h2 id="research">',
                           '<h2 id="relationships">', '<h2 id="connected">') if mark in page), page.rfind("</div></div>"))
                page = page[:pos] + records + page[pos:]
                if image := self.notebook_image(pid):
                    page = page.replace("</header>", image + "</header>", 1)
                self.pages[person_url] = page
            actions = ""
            if profiles:
                path = "data/dossiers/" + person_url.split("/")[1].removesuffix(".html") + ".json"
                legacy = {
                    "person": person,
                    "url": person_url,
                    "references": {
                        kind: [{"id": rid, "url": self.references.get(rid, self.urls[rid])} for rid in ids]
                        for kind, ids in groups.items()
                    },
                }
                self.files[path] = script_data(legacy) + "\n"
                identity = profiles.write(pid, groups, legacy)
                actions = (
                    f'<p class="dossier-data"><a download href="../{identity["json_url"]}">Download this public profile (JSON)</a>'
                    f' · <a download href="../{identity["network_url"]}">Immediate family (JSON)</a></p>'
                )
                archive = research_pages.archive(self, pid, groups, originals, actions)
                if archive:
                    key = PurePosixPath(person_url).stem
                    actions += (f'<p class="dossier-material" data-archive-source="{key}">'
                                + link("../" + archive, "Original research notes") + "</p>")
            refs = [
                r
                for kind in ("questions", "hypotheses", "findings", "studies", "searches")
                for r in groups.get(kind, [])
            ]
            if not refs:
                if actions:
                    self.add_profile_actions(person_url, actions)
                continue
            detail = joined(
                *(
                    f"{words(k)} {len(groups[k]):,}"
                    for k in ("questions", "hypotheses", "findings", "studies", "searches", "citations")
                    if groups.get(k)
                )
            )
            external = " ".join(r["value"] for r in person.get("external_ids", []))
            status = (
                "Questions" if groups.get("questions") else "Findings" if groups.get("findings") else "Other research"
            )
            material = research_pages.subject(self, pid, groups, detail)
            actions += '<p class="reader-links dossier-material">' + link("../" + material, "Research material") + "</p>"
            self.add_profile_actions(person_url, actions)
            rows.append(
                Entry(
                    self.label(pid),
                    material,
                    detail,
                    {"focus": status, "profile": "Linked" if external else "No external link"},
                    [(person_url, "Biography and family"), *self.links(refs)],
                    terms=joined(external, *(short(self.label(r), 80) for r in refs[:12])),
                )
            )
        rows.sort(key=lambda entry: entry.title.casefold())
        self.indexes.add(
            "subjects",
            "Research",
            "Research subjects",
            "Follow a person from the research log to the questions, findings and studies that name them.",
            rows,
            {"focus": "Research", "profile": "External profile"},
            before='<p class="reader-links"><a href="profile-matches.html">Profile matching audit</a> · '
            '<a href="queue.html">Held and pending research</a></p>',
        )
        if profiles:
            profiles.finish()
            self.profile_summaries = profiles.summary
            self.network_paths = profiles.networks
            self.lookup_paths = profiles.lookups

            self.pages["status.html"] += '<p><a href="health.json">Download the checks for this edition (JSON)</a></p>'

    def download_guide(self, download_table: str, profiles) -> None:
        from .public_index import INDEX_FILES, OPTIONAL_FILES

        public = bool(profiles)
        person = next(iter(self.profile_summaries.values()), None) if public else None
        indexes = {**INDEX_FILES, **(OPTIONAL_FILES if self.branch_model else {})} if public else {}
        if not self.pending:
            indexes.pop("data/research-queue.json", None)
        if not self.proposals:
            indexes.pop("data/profile-suggestions.json", None)
        if not any(self.copies.values()):
            indexes.pop("data/published-readings.json", None)
            indexes.pop("data/reading-targets.json", None)
        choices = []
        if public:
            choices.append(("data/people-index.json", "people-index.json", "Start with names, public identifiers and links to profiles."))
        if person:
            choices.extend([
                (self.atlas_path, "Offline family atlas",
                 "Open the interactive tree and save the single HTML file to explore without a connection."),
                (person["json_url"], "Per-person dossier", "Inspect published claims, sources and findings."),
                (person["network_url"], "Immediate-family network", "Check close relatives and each link’s assessment."),
                ("data/resolve/index.json", "Static name resolver", "Find possible matches for each recorded name."),
            ])
        for path in ("data/people.csv", "data/people.json", "data/records.csv", "data/profile-evidence.json",
                     "data/records.csv.txt", "data/source-gaps.csv", "data/source-review.csv",
                     "map/data/early-bearers.json", "map/data/ydna-timeline.json", "data/schema/person.schema.json"):
            if path in indexes or (public and path == "data/records.csv.txt"):
                label = indexes.get(path, "Plain text copy of the records table.")
                choices.append((path, path.split("/")[-1], label))
        choices.append(("catalogue.html", "HTML catalogue", "Look up a person, then follow the family and its records."))
        if not public:
            choices.extend([
                ("references.html", "Check a record", "Inspect the reading, source, assessed claims and limitations."),
                ("places.html", "Start with a place", "Trace local events, families and related studies."),
            ])

        def section(kicker, title):
            return f'<div class="data-section-head"><span class="eyebrow">{kicker}</span><h2>{title}</h2></div>'

        release = (
            '<p><a href="data/manifest.json">Build manifest (JSON)</a> · Build <code><!--reader-build--></code></p>'
            '<p>Start with the small indexes, then follow a profile’s <code>json_url</code> or '
            '<code>network_url</code>. Resolve these addresses from the site root.</p>'
            '<p>The manifest records each dataset’s scope, available chunks, byte sizes and SHA-256 checksums.</p>'
        ) if public else '<p>Use the collection manifest to find a file by record type or row number.</p>'
        grid = "".join(f'<a href="{text(path)}"><strong>{text(title)}</strong><span>{text(note)}</span></a>'
                       for path, title, note in choices)
        self.pages["data.html"] = (
            '<header class="data-hero">'
            + header("Research tools", "Research data and downloads.",
                     "Use the full public collection for analysis or download a smaller file for a person, family or record.")
            + '</header><section class="data-access">' + section("Current release", "Current data and small downloads")
            + release + self.chunks()
            + '<p class="reader-links"><a href="person-index.html">Browse people A–Z</a> · '
            '<a href="references.html">Browse records and sources</a></p></section>'
            '<section class="data-section">' + section("Downloads", "Choose a starting point")
            + f'<div class="data-download-grid">{grid}</div></section>'
            '<aside class="data-notice"><strong>Privacy.</strong> Each download follows the same publication rules as the reader. '
            'A missing field may reflect a publication limit. <a href="privacy.html">Read the publication policy</a>.</aside>'
            + (self.profile_endpoints() if person else "")
            + '<section class="data-section" id="downloads"><h2>Full downloads</h2>' + download_table + '</section>'
            + self.download_indexes(indexes)
            + '<section class="data-notes"><h2>Claims, evidence and relationships</h2><p>Match <code>subject_id</code> '
            'to a public record. Follow a claim’s <code>citation_ids</code> and the evidence rows with that '
            '<code>claim_id</code>. Each citation links to a source by <code>source_id</code>. A contrary assessment '
            'has <code>supports</code> set to false.</p>'
            '<h2>Research questions and leads</h2><p>Read the <a href="queue.html">research queue</a> alongside '
            'the <a href="findings.html">latest findings</a>. Check the cited record and assessment before using a proposed relationship.</p>'
            '<h2>Provenance and interpretation</h2><p>For a guide to the scope and grades in these files, see '
            '<a href="about-data.html">coverage</a> and <a href="evidence.html">evidence</a>.</p></section>'
        )

    @staticmethod
    def download_indexes(indexes: dict[str, str]) -> str:
        if not indexes:
            return ""
        sections = defaultdict(list)
        for path, scope in indexes.items():
            if path.startswith("data/ancestry-"):
                title = "Ancestry and research progress"
            elif path.startswith(("map/", "ydna/")):
                title = "Maps and paternal lines"
            elif path.startswith(("data/catalogue-", "data/people", "data/resolve/", "data/schema/")):
                title = "People and catalogue"
            else:
                title = "Records, places and research"
            alternate = " · " + link(path + ".txt", "View as text") if path.endswith(".csv") else ""
            sections[title].append(f"<li>{link(path, scope + ' · ' + path.split('.')[-1].upper())}{alternate}</li>")
        return (
            '<section id="indexes" class="data-section"><h2>Research indexes</h2>'
            + "".join(f'<details class="data-chunks"><summary>{text(title)} · {len(items)}</summary>'
                      f'<ul class="reader-index">{"".join(items)}</ul></details>' for title, items in sections.items())
            + '</section>'
        )

    def profile_endpoints(self) -> str:
        person = next(iter(self.profile_summaries.values()))
        entries = [
            (person["json_url"], "One public dossier", "Vitals, family links, reported claims and findings."),
            (person["network_url"], "One family network", "Immediate relatives with the assessment for each link."),
            ("data/resolve/index.json", "Name lookup index", "Find every profile listed under a recorded name."),
            ("data/schema/person.schema.json", "Profile schema", "Validate the fields in an individual dossier."),
        ]
        if person["resolve_url"]:
            entries.append((person["resolve_url"], "Name lookup example", "Check every candidate and the reason for the match."))
        return (
            '<section class="data-section"><h2>Predictable endpoints</h2><div class="table-wrap"><table>'
            '<thead><tr><th scope="col">Use</th><th scope="col">Example</th><th scope="col">Contents</th></tr></thead><tbody>'
            + "".join(f'<tr><th scope="row">{text(title)}</th><td>{link(path, path)}</td><td>{text(note)}</td></tr>'
                      for path, title, note in entries)
            + '</tbody></table></div><p>Follow the <code>json_url</code>, <code>network_url</code> and '
            '<code>resolve_url</code> in the people index. Resolve links from the site root. '
            'An exact match on spelling alone cannot identify a person.</p>'
            '</section>'
        )

    def record_page(self, cid: str, kind: str, quality: str, year: int | None, place: Row | None) -> None:
        """One stable reading address for a citation and the assessments that use it."""
        row = self.citations[cid]
        source = self.sources[row["source_id"]]
        path = self.references[cid]
        title = row.get("record_title") or self.label(cid)

        def ref(rid: str, label: str = "") -> str:
            return link("../" + self.urls[rid], label or self.label(rid))

        parts = [
            header("Record reading", title, joined(year, kind, quality)),
            '<p class="reader-links">'
            + ref(row["source_id"], "Source details")
            + " · "
            + ref(cid, "Citation in context")
            + ' · <a href="../records.html">Search all records</a></p>',
        ]
        facts = [
            ("Source", source.get("title")),
            ("Author", source.get("author")),
            ("Publication", source.get("publication")),
            ("Repository", source.get("repository")),
            ("Locator", row.get("locator")),
            ("Record date", row.get("record_date")),
            ("Recorded place", place and place["name"] if row.get("place_id") else None),
            ("Accessed", row.get("accessed_on")),
        ]
        details = '<dl class="reference-facts">' + "".join(
            f"<dt>{label}</dt><dd>{text(value)}</dd>" for label, value in facts if value
        ) + "</dl>"
        options = []
        if url := external_url(source.get("url")):
            options.append(f'<a rel="noopener noreferrer" target="_blank" href="{text(url)}">Original archive ↗</a>')
        if self.publish_readings:
            download = "data/readings/" + PurePosixPath(path).stem + ".json"
            self.files[download] = script_data({
                "schema_version": 1, "id": cid, "title": title, "citation": row, "source": source,
                "people": self.record_people[cid], "places": self.record_locations[cid],
                "copies": [url for url, _ in self.copies[cid]], "url": path,
                "claims": list(self.cited_by[cid]), "assessments": list(self.assessments.get(cid, ())),
                "findings": list(self.findings[cid]),
            }) + "\n"
            options.append(f'<a download href="../{download}">Source item JSON</a>')
        reading = self.transcription_paths.get(cid)
        record_links = options.copy()
        if group := self.collection_by_source.get(row["source_id"]):
            record_links.append(link("../" + group.path, group.title + " collection"))
        if reading and reading != path:
            record_links.insert(0, link("../" + reading, "Guided reading"))
        if record_links:
            parts.append('<p class="reader-links">' + " · ".join(record_links) + "</p>")
        if cid in self.reading_targets and not reading:
            wording = row.get("abstract") or row.get("quotation") or row.get("record_title")
            kind = "Abstract" if row.get("abstract") else "Quotation" if row.get("quotation") else "Index description"
            parts.append(
                '<section id="passage-index-description" class="record-to-read">'
                '<p class="eyebrow">Transcription review</p><h2>A record to transcribe</h2>'
                + (f'<p><strong>{kind}</strong> · {text(short(wording, 440))}</p>' if wording else "")
                + '<p>No full transcription is published here. Check the original before interpreting names or relationships. '
                'Use Read together to add a local reading or attach your own copy.</p>'
                '<p class="reader-links"><a href="../transcriptions.html?stage=To+transcribe#readings">Other records to transcribe</a>'
                '<a href="../source-copies.html">Find an original</a></p></section>'
            )
        parts.append(f'<div data-annotation-source="{text(cid)}" data-expanded></div>')
        sections = []
        copies = [
            f'<p><a data-copy href="../{text(url)}">{text(filename)}</a></p>' for url, filename in self.copies[cid]
        ]
        if copies:
            sections.append(("Published copies", copies))
        else:
            parts.append('<p class="meta"><a href="../source-copies.html">Plan a source enquiry</a></p>')
        for key, heading in (("abstract", "Abstract"), ("quotation", "Quotation"), ("transcription", "Transcription")):
            if body := row.get(key):
                sections.append(
                    (
                        heading,
                        [
                            f'<div class="reference-reading" data-reading="{key}">{text(body[i : i + 6500])}</div>'
                            for i in range(0, len(body), 6500)
                        ],
                    )
                )
        ids = self.record_people[cid]
        locations = self.record_locations[cid]
        related = ids + locations

        def linked_people_and_places(records):
            return "<p>" + " · ".join(
                f'<a data-source-person="{text(rid)}" href="../{text(self.urls[rid])}">{text(self.label(rid))}</a>'
                if rid in self.people else ref(rid) for rid in records
            ) + "</p>"

        if related:
            details += "<h3>Linked people and places</h3>" + linked_people_and_places(related[:6])
        if len(related) > 6:
            details += f'<p class="meta">Showing 6 of {len(related):,} links. The rest follow the record.</p>'
            sections.append(("More linked people and places", [
                linked_people_and_places(related[start:start + 20]) for start in range(6, len(related), 20)
            ]))
        uses = []
        assessed = defaultdict(list)
        for e in self.assessments.get(cid, ()):
            assessed[e["claim_id"]].append(e)
        for rid in self.cited_by[cid]:
            # Recorded sex appears on the profile, not as a claim card.
            claim = self.claims.get(rid, {})
            target = claim["subject_id"] if claim.get("predicate") == "sex" else rid
            part = ['<article class="reference-assessment"><h3>' + ref(target, self.label(rid)) + "</h3>"]
            for e in assessed[rid]:
                stance = "Supports" if e["supports"] else "Challenges"
                part.append(f"<p><strong>{stance}</strong> · {text(e['assessment'])}</p>")
                if e.get("limitation"):
                    part.append(f'<p class="note">Limitation · {text(e["limitation"])}</p>')
            if not assessed[rid]:
                part.append('<p class="meta">Cited without a separate evidence assessment.</p>')
            part.extend("<p>" + ref(r) + "</p>" for r in self.supported_relations[rid])
            uses.append("".join(part) + "</article>")
        uses.extend("<p>" + ref(fid) + "</p>" for fid in self.findings[cid])
        if not uses:
            uses.append('<p class="meta">No public claim or finding cites this record yet.</p>')
        # Keep a bounded reading beside the citation even for sources shared
        # by many people. Long assessments stay intact in the paginated body.
        shown = 0
        summary = ""
        for entry in uses[:3]:
            if len(summary) + len(entry) > 4000:
                break
            summary += entry
            shown += 1
        if shown < len(uses):
            heading = "Further assessments and findings" if shown else "Assessments and findings"
            summary += f'<p class="meta">{heading} follow the record.</p>'
            sections.append((heading, uses[shown:]))
        parts.insert(1, '<div class="reference-overview"><section><h2>Published source evidence</h2>'
                     + details + '</section><section><h2>Assertions and assessments</h2>'
                     + summary + '</section></div>')
        self.indexes.article(path, "records", title, "".join(parts), sections)
        if reading and reading != path:
            blocks = next(items for title_, items in sections if title_ == "Transcription")
            guided_reading(self, cid, title, options, copies, blocks, uses)
        if reading and any(p[:-5] + "-2.html" in self.pages for p in (path, reading)):
            # Give continuation pages identical line numbers even over file://.
            key = "data/readings/" + PurePosixPath(path).stem + ".js"
            self.files[key] = "window.GENEALOGY_TRANSCRIPTION=" + script_data(row["transcription"]) + ";\n"

    def early_guide(self, entries: list[Entry]) -> str:
        uncited = ""
        if rows := self.project.get("source_records"):
            uncited = '<p class="reader-links"><a href="source-records.html">Browse uncited records separately →</a>'
            total = sum(1 for r in rows if (year := year_of(r.get("date"))) and year <= 1650)
            if total:
                uncited += f' <a href="source-records.html?to=1650">Through 1650 ({total:,})</a>'
            uncited += '</p>'
        if not entries:
            return uncited
        start, end = entries[0].year, entries[-1].year
        periods = Counter(e.year // 50 * 50 for e in entries)
        return (
            '<details class="early-guide"><summary>Browse by period</summary>'
            f'<p>These entries span {start}–{end}. Similar names can belong to different people. '
            'A mention establishes a name in a record, and may leave the family connection open.</p>'
            '<p class="reader-links">' + " ".join(
                link(f"early-records.html?from={y}&to={y + 49}", f"{y}–{y + 49} ({n:,})") for y, n in sorted(periods.items())
            ) + '</p><a href="events.html">Include undated mentions →</a></details>' + uncited
        )

    @staticmethod
    def early_links(links, people, references=()):
        """Keep a shared occurrence distinct from an individual's family tree."""
        result = list(links)
        for n, target in enumerate(sorted(references)[:3], 1):
            result.append((target, f"Record {n}"))
        if len(people) == 1:
            result.append(("tree.html#view=family&person=" + quote(people[0], safe=""), "Locate in the atlas"))
        return result

    def uncited_records(self, references: list[Entry]) -> set[str]:
        """Index catalogue descriptions separately from citations and person evidence."""
        rows = self.project.get("source_records", [])
        if not rows:
            return set()
        entries, catalogue = [], []
        represented = set()
        for row in rows:
            sid = row["source_id"]
            represented.add(sid)
            source = self.sources[sid]
            pid = row.get("place_id")
            place = self.places.get(pid)
            wording = row.get("place_wording") if not place else None
            location = place["name"] if place else wording
            date = row.get("date")
            year = year_of(date)
            entry = Entry(
                row["title"], self.urls[sid],
                joined(source["title"], row.get("locator"), wording),
                {"type": words(row.get("category") or source["source_type"]), "date": "Dated" if date else "Undated"},
                links=[(self.urls[pid], self.places[pid]["name"])] if pid else [],
                dates=display_date(date) if date else "", year=year, other_years=additional_years(date, year),
                source=(sid, source["title"]),
                terms=joined(sid, row["id"], source.get("repository")), record_id=row["id"],
            )
            entries.append(entry)
            url = self.urls[row["id"]]
            catalogue.append({**row, "url": url, "source_url": self.urls[sid], "source_title": source["title"]})
            self.search_rows.append({
                "t": short(entry.title, 180), "k": "record", "u": url,
                "s": short(joined("Uncited record", year, entry.tags["type"]), 64),
                "q": joined(location, short(source["title"], 140), short(row.get("locator"), 80)),
            })
            references.append(Entry(
                entry.title, url, short(joined(entry.detail, place and place["name"]), 270),
                {"type": words(source.get("source_type")) or "Other", "repository": source.get("repository") or "",
                 "area": self.region(place) if place else "", "use": "No person linked",
                 "status": "Uncited record", "held": "Catalogue entry", "profile": "No profile"},
                year=year, dates=entry.dates, other_years=entry.other_years, source=entry.source,
                collection=self.collection_by_source[sid].key if self.collections else "",
                record_id=entry.record_id, record_place_id=pid or "",
                record_place=entry.links[0] if place else ("", wording) if wording else None,
                terms=joined(entry.terms, entry.tags["type"], row.get("locator"), source.get("author"),
                             source.get("publication"), date),
            ))
        entries.sort(key=lambda e: (e.year is None, e.year or 0, e.title.casefold(), e.record_id))
        self.files["data/source-records.json"] = script_data(catalogue) + "\n"
        self.indexes.add(
            "source-records", "Records & sources", "Uncited records",
            "These entries are listed in the sources. No citation connects them to a claim. "
            "Choose a title to see the source and its catalogue details.",
            entries, {"type": "Record type", "date": "Date available"}, years=True,
            before='<p class="reader-links"><a href="records.html">Search cited records</a> · '
            '<a href="sources.html">Sources</a> · <a href="data/source-records.json">Download catalogue (JSON)</a></p>',
        )
        return represented

    def records(self, records_index: dict[str, Any]) -> None:
        """Use the records table's dates and places, including its chronology fallback."""
        from .labels import quality_label

        indexed = {r["u"]: r for r in records_index["rows"]}
        by_source = defaultdict(list)
        locations = {self.urls[pid]: p for pid, p in self.places.items()}
        transcripts, early, events, enquiries, references = [], [], [], [], []
        proposed = {pid for pid, _ in self.proposals.values()}

        def sort_name(pid):
            """Prefer the recorded family name, including any particles or multiple words."""
            label = self.label(pid)
            surname = next((n["surname"] for n in self.people[pid].get("names", []) if n.get("surname")), "")
            return (surname or label.rpartition(" ")[2]) + " " + label

        self.dated_mentions = []
        record_facets = {}
        evidence_urls = defaultdict(set)
        for claim_id, citations in self.claim_citations.items():
            for ref in citations & self.references.keys():
                if claim_id in self.claims:
                    evidence_urls[self.claims[claim_id]["subject_id"]].add(self.references[ref])
                for rid in self.supported_relations[claim_id]:
                    evidence_urls[rid].add(self.references[ref])
        locations_index = []
        self.record_years = {}
        for cid, row in self.citations.items():
            source = self.sources[row["source_id"]]
            by_source[row["source_id"]].append(cid)
            url = self.urls[cid]
            record = indexed.get(url, {})
            place = locations.get(record.get("l", ["", ""])[1])
            area = self.region(place) if place else ""
            year = record.get("y")
            self.record_years[cid] = year
            kind = words(source.get("source_type")) or "Other"
            quality = quality_label(row)
            title = short(joined(row.get("record_title"), self.label(cid)), 180)
            people = set()
            for claim_id in self.cited_by[cid]:
                subject = self.claims[claim_id]["subject_id"] if claim_id in self.claims else claim_id
                people.update(self.subjects(subject))
                for rid in self.supported_relations[claim_id]:
                    people.update(self.subjects(rid))
            for fid in self.findings[cid]:
                people.update(self.finding_people.get(fid, ()))
            name_ids = sorted(people, key=lambda p: (self.label(p).casefold(), p))
            names = joined(*(self.label(p) for p in name_ids))
            participants = self.links(name_ids)
            detail = joined(quality, place and place["name"], short(row.get("abstract")))
            tag = "Cited in research" if self.findings[cid] or self.cited_by[cid] else "Unattached"
            self.record_people[cid] = name_ids
            readings = ["explicit"] if self.findings[cid] or self.cited_by[cid] else []
            if not name_ids:
                readings.append("unresolved")
            if row.get("transcription"):
                readings.append("maintained_reading")
            if any(self.claims.get(claim_id, {}).get("status") in {"asserted", "disputed"}
                   for claim_id in self.cited_by[cid]):
                readings.append("candidate")
            location_ids = sorted(self.record_locations[cid])
            assessments = self.assessments.get(cid, [])
            preview = {
                "date": row.get("record_date"),
                "place": self.places.get(row.get("place_id"), {}).get("name"),
                "repository": source.get("repository"),
                "url": external_url(source.get("url")),
                "quality": quality,
                "assessed": len(assessments),
                "readings": [
                    {
                        "claim": short(self.label(e["claim_id"]), 125),
                        "supports": e["supports"],
                        "assessment": short(e.get("assessment"), 420),
                        "limitation": short(e.get("limitation"), 240),
                    }
                    for e in assessments[:3]
                ],
            }
            record_facets[url] = [
                area, words(row.get("quality")) or "Unknown", tag, name_ids, self.references[cid], location_ids,
                readings, [self.places[i]["name"] for i in location_ids if i in self.places],
                {k: v for k, v in preview.items() if v},
            ]
            self.record_page(cid, kind, quality, year, place)
            held = ("Image or document" if self.copies[cid] else "Transcription" if row.get("transcription")
                    else "Record entry" if row.get("abstract") else "Citation only")
            profiles = ("Profile pending" if name_ids and proposed.issuperset(name_ids)
                        else "Linked profile" if name_ids else "No profile")
            references.append(
                Entry(
                    short(row.get("record_title") or self.label(cid), 170), self.references[cid],
                    short(joined(source["title"], row.get("locator"), place and place["name"], row.get("abstract")), 270),
                    {"type": kind, "repository": source.get("repository") or "", "area": area,
                     "use": "Linked to people" if name_ids else "No person linked",
                     "quality": words(row.get("quality")), "status": tag,
                     "reading": "Transcribed" if row.get("transcription") else "",
                     "copy": "Published copy" if self.copies[cid] else "", "held": held, "profile": profiles},
                    record_id=cid, source=(row["source_id"], source["title"]),
                    sort_name=sort_name(name_ids[0]) if name_ids else "",
                    other_years=tuple(record.get("ys", ())), dates=record.get("d", ""),
                    record_place=(self.urls[place["id"]], place["name"]) if place else None,
                    collection=self.collection_by_source[row["source_id"]].key if self.collections else "",
                    links=participants, year=year, terms=joined(names, source.get("author"), source.get("publication"), row.get("record_date")),
                )
            )
            url = self.references[cid]
            self.search_rows.append(
                {
                    "t": title,
                    "k": "record",
                    "s": short(joined(year, kind, area), 64),
                    "u": url,
                    "q": joined(names, place and place["name"]),
                }
            )
            if not self.copies[cid]:
                route = (
                    "Online catalogue"
                    if source.get("url")
                    else "Archive enquiry"
                    if source.get("repository")
                    else "Locate a collection"
                )
                detail_copy = joined(source.get("title"), row.get("locator"), source.get("access_note"))
                enquiries.append(
                    Entry(
                        title,
                        url,
                        short(detail_copy, 330),
                        {
                            "route": route,
                            "type": kind,
                            "repository": source.get("repository") or "",
                            "reading": "Transcribed" if row.get("transcription") else "No transcription",
                        },
                        [(self.urls[row["source_id"]], "Source details"), *participants[:3]],
                        year,
                        terms=joined(names, place and place["name"]),
                    )
                )
            # A citation with no place still belongs in the map's unresolved-record table.
            for place_id in location_ids or [None]:
                locations_index.append({
                    "p": place_id, "y": year, "date": row.get("record_date"), "t": title,
                    "u": url, "k": kind, "ids": name_ids, "quality": row.get("quality"),
                    "basis": "record" if row.get("place_id") else "linked event" if place_id else "place missing",
                })
            if cid in self.reading_targets:
                complete = bool(row.get("transcription"))
                passage = row.get("transcription") or row.get("abstract") or row.get("quotation") or row.get("locator")
                transcripts.append(
                    Entry(
                        title,
                        self.reading_targets[cid],
                        short(passage, 280),
                        {"type": kind, "collection": source.get("repository") or source["title"],
                         "stage": "Transcribed" if complete else "To transcribe",
                         "copy": "Published copy" if self.copies[cid] else "Text only" if complete else "No published copy"},
                        participants,
                        year,
                        terms=joined(names, passage),
                        people=[(pid, self.label(pid)) for pid in name_ids],
                    )
                )
            if year:
                early.append(
                    Entry(
                        title,
                        url,
                        detail,
                        {"era": period(year), "type": kind, "region": area,
                         "mode": "Record dated" if row.get("record_date") else "Record linked to a dated event"},
                        self.early_links([*participants, (self.urls[row["source_id"]], "Source details")], name_ids),
                        year,
                        terms=names, ids=name_ids if self.publish_readings else [],
                    )
                )
                self.dated_mentions.append((early[-1], place, row.get("record_date")))
            events.append(
                Entry(
                    title,
                    url,
                    detail,
                    {"mode": "Record mentions", "type": kind, "region": area},
                    participants,
                    year,
                    terms=names,
                    ids=name_ids,
                )
            )
        self.files["data/record-facets.js"] = "window.GENEALOGY_RECORD_FACETS=" + script_data(record_facets) + ";\n"
        self.files["data/record-places.js"] = "window.GENEALOGY_RECORD_PLACES=" + script_data(locations_index) + ";\n"
        # Research activity is not a personal milestone. Keep unplaced
        # dates and explicit contradictions available for a separate reading.
        research_kinds = {"research", "research assessment", "dna", "dna test", "genetic test", "dna evidence",
                          "y dna", "y dna test", "genetic genealogy"}
        for eid, row in self.events.items():
            place = self.places.get(row.get("place_id"))
            area = self.region(place) if place else ""
            year = year_of(row.get("date"))
            kind = words(row["kind"])
            who = sorted(self.participants[eid] & self.people.keys(), key=lambda p: (self.label(p).casefold(), p))
            links = self.links(([place["id"]] if place else []) + who)
            # Link labels are already searchable. Keep only names beyond the
            # link limit or shortened for display in the extra search terms.
            linked = {label for _, label in links}
            names = joined(*(name for name in map(self.label, who) if name not in linked))
            detail = short(joined(display_date(row.get("date"), row.get("date_precision")), row.get("description")))
            mode = "Life events"
            if kind.casefold() in research_kinds:
                mode = "Later research & DNA"
            elif not year or eid in self.disputes:
                mode = "Dates needing review"
                if eid in self.disputes:
                    detail = joined(detail, self.disputes[eid][2])
            entry = Entry(
                short(self.label(eid), 170),
                self.urls[eid],
                detail,
                {"mode": mode, "type": kind, "region": area},
                links,
                year,
                terms=names,
                ids=who,
                evidence_urls=sorted(evidence_urls[eid]),
            )
            events.append(entry)
            if year and mode == "Life events":
                early.append(
                    Entry(
                        entry.title,
                        entry.url,
                        detail,
                        {"era": period(year), "type": kind, "region": area, "mode": "Life event"},
                        self.early_links(links, who, entry.evidence_urls),
                        year,
                        terms=names, ids=who if self.publish_readings else [],
                    )
                )
                self.dated_mentions.append((early[-1], place, row.get("date")))
        for rid, row in self.rels.items():
            year = year_of(row.get("start_date"))
            events.append(
                Entry(
                    short(self.label(rid)),
                    self.urls[rid],
                    short(joined(relationship_label(row, self.config.grades), row.get("rationale"))),
                    {"mode": "Family evidence", "type": words(row["kind"])},
                    self.links([row["subject_id"], row["object_id"]]),
                    year,
                    ids=[row["subject_id"], row["object_id"]],
                    evidence_urls=sorted(evidence_urls[rid]),
                )
            )
        for row in self.project["findings"]:
            kind = words(row.get("kind"))
            if kind.casefold() not in research_kinds:
                continue
            subjects = [*row.get("related_ids", []), *(c["record_id"] for c in row.get("changes", []))]
            who = sorted({pid for rid in subjects for pid in self.subjects(rid)} & self.people.keys())
            if who:
                events.append(Entry(
                    short(row["conclusion"], 170), self.urls[row["id"]],
                    short(joined(display_date(row.get("recorded_on")), row.get("limitations"))),
                    {"mode": "Later research & DNA", "type": kind}, self.links(who), year_of(row.get("recorded_on")),
                    ids=who, terms=joined(*map(self.label, who)),
                ))
        events.sort(key=lambda e: (e.year is None, e.year, e.title.casefold()))
        early.sort(key=lambda e: (e.year, e.title.casefold()))
        sources = []
        represented = self.uncited_records(references)
        for sid, source in self.sources.items():
            cited = by_source[sid]
            if not cited and sid not in represented:
                references.append(
                    Entry(
                        source["title"], self.urls[sid],
                        short(joined(source.get("author"), source.get("publication"), source.get("access_note"))),
                        {"type": words(source.get("source_type")), "repository": source.get("repository") or "",
                         "use": "Bibliography only", "status": "No citations", "profile": "No profile"},
                        record_id=sid, source=(sid, source["title"]),
                        collection=self.collection_by_source[sid].key if self.collections else "",
                    )
                )
            locators = " ".join(str(self.citations[r].get("locator") or "") for r in cited)
            sources.append(
                Entry(
                    source["title"],
                    self.urls[sid],
                    short(
                        joined(
                            source.get("author"),
                            source.get("publication"),
                            f"{len(cited):,} cited record{'s' if len(cited) != 1 else ''}",
                        )
                    ),
                    {
                        "type": words(source.get("source_type")),
                        "repository": source.get("repository") or "",
                        "use": "Cited" if cited else "No citations",
                    },
                    self.links(cited, 3),
                    terms=locators,
                )
            )
        sources.sort(key=lambda e: e.title.casefold())
        add = self.indexes.add
        enquiries.sort(key=lambda r: (r.tags["route"], r.tags["repository"].casefold(), r.title.casefold()))
        transcripts.sort(key=lambda r: (r.tags["collection"].casefold(), r.tags["stage"] != "Transcribed", r.year or 10000, r.title.casefold()))
        references.sort(key=lambda e: (e.year is None, e.year or 0, e.title.casefold(), e.url))
        if self.collections:
            self.source_groups = {(row.collection, row.tags.get("area") or "", row.year, row.source[0], row.other_years)
                                  for row in references}
            source_collections.publish(self, references, self.collections)
        add(
            "references", "Records & sources", "Browse source references",
            "Search citations, uncited catalogue records and sources awaiting their first entry.",
            references, {"type": "Collection", "repository": "Repository", "area": "Region", "use": "People",
                         "quality": "Source quality", "status": "Citation status", "reading": "Text", "copy": "Image or document",
                         "held": "Evidence held", "profile": "Linked profile"},
            headline="Browse the source library.",
            before='<p class="reader-links"><a href="sources.html">Explore all sources</a> · '
                   '<a href="records.html">Records linked to people</a></p>',
            years=True,
        )
        add(
            "source-copies",
            "Records & sources",
            "Source copies to obtain",
            "These citations have no published copy linked here. A copy may exist elsewhere. Check the source and "
            "access conditions before ordering. Filter by repository to plan an archive visit.",
            enquiries,
            {"route": "Where to start", "type": "Record type", "repository": "Repository", "reading": "Transcription"},
            years=True,
            before=record_groups(enquiries, "route", "source-copies.html", "Plan a search", {
                "Archive enquiry": "Archive enquiries and reading rooms",
                "Online catalogue": "Indexed records and image downloads",
                "Locate a collection": "Identify the collection",
            }),
            empty="There are no published citations without a linked copy.",
        )
        add(
            "collections",
            "Records & sources",
            "Source collections",
            "Search the bibliography and citation locators, or choose a repository and record type.",
            sources,
            {"type": "Record type", "repository": "Repository", "use": "Citation status"},
        )
        kinship = family_guide(self) if self.publish_readings else ""
        add(
            "transcriptions",
            "Records & sources",
            "Transcriptions",
            "Open a source to examine a reading or start with the published record description.",
            transcripts,
            {"stage": "Reading status", "type": "Record type", "collection": "Collection or repository", "copy": "Published copy"},
            years=True,
            opening=transcription_guide(self, transcripts, kinship),
            before=f'<p class="reader-links">{kinship}</p>' if kinship and not transcripts else "",
            empty="No approved transcriptions have been published.",
        )
        add(
            "events",
            "Records & sources",
            "Lives, mentions and family evidence",
            "A name in a record may be a witness or relative. Check each citation before treating a mention as a life event.",
            events,
            {"mode": "Show", "type": "Type", "region": "Country or region"},
            headline="Lives, mentions and family evidence.",
            years=True,
        )
        add(
            "early-records",
            "People",
            "Early records",
            "Explore dated entries from the earliest mention forward. Narrow by century, place or type. Undated entries remain in the events index.",
            early,
            {"era": "Period", "type": "Type", "region": "Country or region", "mode": "Evidence"},
            headline="Before the branches join.",
            before=self.early_guide(early) + (catalogue_indexes.early_bearers(self) if self.publish_readings else ""),
            years=True,
        )
        tools = (
            '<p class="reader-links"><a href="collections.html">Source collections</a> · '
            '<a href="source-copies.html">Source copies to obtain</a> · '
            '<a href="transcriptions.html">Transcriptions</a> · <a href="events.html">All mentions</a> · '
            '<a href="map.html">Records on the map</a></p>'
        )
        self.pages["timeline.html"] = tools + self.pages["timeline.html"]
        self.pages["sources.html"] = self.pages["sources.html"].replace("</h1>", "</h1>" + tools, 1)
        if references:
            other = sum(row.tags["use"] != "Linked to people" for row in references)
            library = (source_collections.library(self.collections, references) if self.collections
                       else "<h1>Sources and citations</h1>")
            self.pages["sources.html"] = self.pages["sources.html"].replace(
                "<h1>Sources and citations</h1>",
                library + '<section class="collected" data-references="all" aria-labelledby="all-refs" id="source-list">'
                f'<h2 id="all-refs">All collected references <span>{len(references):,}</span></h2>'
                '<p>These counts cover references in this project. Several entries can describe the same record. '
                'Open a reference to see the evidence or <a href="references.html">browse the complete index by date</a>.</p>'
                '</section>', 1)
            if other:
                group = (
                    '<section class="collected" data-references="other" aria-labelledby="other-refs">'
                    f'<h2 id="other-refs">Other collected references <span>{other:,}</span></h2>'
                    '<p>These references have no named person. The main search, recorded place and years filter both lists. '
                    'Type, region, quality and citation filters apply to the records below. '
                    '<a href="references.html">Browse all references</a>.</p></section>'
                )
                marker = '<div class="records-bar"'
                if marker in self.pages["records.html"]:
                    self.pages["records.html"] = self.pages["records.html"].replace(
                        marker, group + '<h2 id="person-record-results">All cited records</h2>' + marker, 1
                    )
                else:
                    self.pages["records.html"] += group
            if not other:
                self.pages["records.html"] += '<p><a href="references.html">Browse all collected references</a></p>'
        self.pages["records.html"] += (
            '<details class="records-method"><summary>Understanding the sources</summary>'
            '<p>A citation identifies the source of a reading. One citation can name several people, '
            'and the evidence badge reports the strongest assessment attached to it. '
            '<a href="evidence.html">Read the evidence guide</a> for the definitions.</p>'
            + tools + '</details>'
        )

    def about(self) -> None:
        overview = [
            (href, self.routes[href][1], desc)
            for href, desc in (
                ("catalogue.html", "Search by name, place, date or relative."),
                ("branches.html", "Follow a family or a locality through the records."),
                ("map.html", "See where events and sources overlap."),
                ("evidence.html", "Learn how to read dates, confidence and sources."),
                ("library.html", "Read the reasoning behind a conclusion."),
                ("queue.html", "Find unresolved questions and the next records to check."),
            )
        ]
        self.pages["explore.html"] = explore(self.routes, self.config.name)
        tree_name = text(self.config.tree_name or "other family trees")
        contact = (
            '<p><a href="corrections.html">Suggest a correction or send evidence →</a></p>'
            if "corrections.html" in self.routes
            else ""
        )
        self.pages["about.html"] = (
            header(
                "About the research",
                "About this research",
                self.config.raw.get("site", {}).get("description")
                or "A public collection of family history and the evidence behind it.",
            )
            + '<div class="about-columns"><section><section class="about-editor" aria-labelledby="maintainer">'
            + maintainer(self.config)
            + contact
            + '</section><h2>What does the website contain?</h2>'
              f'<p>Browse {len(self.people):,} <a href="catalogue.html">people</a>, '
              f'{len(self.citations):,} <a href="records.html">cited records</a> and '
              f'{len(self.studies):,} <a href="library.html">studies</a>. '
              'The <a href="findings.html">latest findings</a> link conclusions to the evidence behind them.</p>'
            + "<h2>Where should I start?</h2><ol>"
            + "".join(f"<li>{link(href, label)}. {text(desc)}</li>" for href, label, desc in overview)
            + "</ol>"
            + f"<h2>How does this relate to {tree_name}?</h2>"
            "<p>Profiles can carry public identifiers from another tree. A shared identifier can help trace an entry "
            'back to its origin. Check the <a href="profile-matches.html">profile matching audit</a> for shared IDs.</p>'
            + '</section><aside aria-labelledby="checking"><h2 id="checking">How is the research checked?</h2>'
            '<p>A source identifies a work or collection. A citation locates a record within it. '
            "Read the claim and its evidence together. An imported family link can remain unassessed even when an adjacent link is documented.</p>"
            '<p>Open the <a href="evidence.html">evidence guide</a> to interpret confidence labels and check '
            'whether dates are recorded, estimated or bounded by other events.</p>'
            '<h2>What is included?</h2><p>These pages contain the people, family links and research released '
            'for public reading. Private notes, living people and restricted record copies are excluded.</p>'
            '<p>See <a href="about-data.html">what the data covers</a>, the <a href="status.html">catalogue status</a> and '
            '<a href="privacy.html">publication policy</a>.</p>'
            '<h2>What is still open?</h2><p>See the <a href="research.html">open questions</a> and '
            '<a href="research-tools.html">how to follow a lead</a>.</p></aside></div>'
            + collection_status(self)
            + take_part(self.routes)
        )
        self.pages["privacy.html"] = (
            '<p class="eyebrow">Project information</p><h1>Privacy and publication policy</h1>'
            '<aside class="publication-note" aria-labelledby="publication-scope">'
            '<strong id="publication-scope">Public records</strong><p>This edition contains only the records released for public reading. '
            'Living people, restricted material and raw genetic data are excluded. '
            'A missing entry cannot establish that a person or event never existed.</p></aside>'
            "<h2>Saved research</h2><p>The notebook, display preferences and staged decisions use storage in your browser. "
            "Remove entries there or clear this site's browser data to forget them. Downloaded copies stay on your device.</p>"
            '<h2>Map detail</h2><p>The <a href="map.html">records map</a> starts with a local overview. '
            'If you turn on street detail, your browser requests tiles for the area in view from OpenStreetMap. '
            'The service receives your IP address, the site origin and tile coordinates. '
            'The reader keeps search terms and records out of these requests. Turn off street detail or leave the page to stop them.</p>'
            "<h2>External links</h2><p>Opening a link to another archive takes you to that provider. Its privacy and access rules apply. "
            "The reader does not send edits to external trees.</p>"
            "<h2>Superseded pages and corrections</h2><p>A previous address may lead to an updated profile "
            "after two entries are reconciled. Check the linked records and "
            '<a href="changes.html">publication history</a> when comparing a saved copy with this edition.</p>'
            "<p>For a correction, give the public page and the reference. Leave out details about living people.</p>"
            + contact
        )
        self.pages["resources.html"] = resources(
            home_settings(self.config.raw.get("home", {}))["resources"], contact,
            self.config.brand[0] if (self.config.raw.get("site") or {}).get("brand_name") else "",
        )
        cited = {c["source_id"] for c in self.citations.values()}
        counts = [
            (len(self.people), "Public people", "catalogue.html"),
            (len(self.rels), "Recorded relationships", "tree.html"),
            (len(self.events), "Life events", "timeline.html"),
            (len(self.sources), "Bibliography entries", "collections.html"),
            (len(cited), "Sources with citations", "sources.html"),
            (len(self.citations), "Cited records", "records.html"),
            (sum(bool(rows) for rows in self.assessments.values()), "Citations with assessments", "evidence.html"),
            (len(self.studies), "Studies", "library.html"),
        ]
        use = Counter()
        for cid, members in self.record_people.items():
            key = "No named person" if not members else "One person" if len(members) == 1 else "Multiple people"
            use[key] += 1
        by_type = Counter(words(self.sources[c["source_id"]].get("source_type")) or "Other"
                          for c in self.citations.values())
        record_table = (
            '<h2>Sources for each record entry</h2><p>A record entry points to one citation. '
            'The same citation may name more than one person. A source may contain many citations.</p>'
            '<div class="stat-columns"><section><h3>References linked to people</h3>'
            + '<ul>' + ''.join(f'<li>{label} · {n:,}</li>' for label, n in sorted(use.items())) + '</ul>'
            + '<p><a href="references.html">Check collected references →</a></p></section>'
            '<section><h3>Records by source type</h3><ul>'
            + ''.join(f'<li>{link("references.html?type=" + quote(label, safe=""), label)} · {n:,}</li>'
                      for label, n in sorted(by_type.items(), key=lambda item: (-item[1], item[0])))
            + '</ul></section></div>'
        ) if self.citations else '<p>No public citations recorded yet.</p>'
        self.pages["status.html"] = (
            header(
                "About the data",
                "Catalogue status",
                "Each total covers this public edition. A citation can support more than one claim.",
            )
            + '<dl class="reader-totals">'
            + "".join(f"<div><dt>{link(url, title)}</dt><dd>{n:,}</dd></div>" for n, title, url in counts)
            + "</dl>" + record_table + "<h2>What these figures leave open</h2><p>Record counts measure coverage. Only the assessment of each claim "
            'explains what the records establish. <a href="progress.html">Check research progress</a> or '
            '<a href="changes.html">read the change log</a>.</p>'
        )
    def chunks(self) -> str:
        manifest, rows = {}, []
        for key, records in sorted(self.project.items()):
            if not isinstance(records, list) or not records:
                continue
            urls = []
            for start in range(0, len(records), 250):
                url = f"data/chunks/{key}-{start // 250 + 1}.json"
                self.files[url] = script_data(records[start : start + 250]) + "\n"
                urls.append(url)
            manifest[key] = {"count": len(records), "files": urls}
            links = [
                link(url, f"{i * 250 + 1:,}–{min((i + 1) * 250, len(records)):,}") for i, url in enumerate(urls[:50])
            ]
            rows.append(
                f"<li><strong>{text(words(key))}</strong> · {len(records):,}<p>{' · '.join(links)}"
                + (" · See manifest for all files" if len(urls) > 50 else "")
                + "</p></li>"
            )
        self.files["data/chunks.json"] = script_data(manifest) + "\n"
        return (
            '<details class="data-chunks"><summary>Browse small JSON chunks</summary><p>Each file contains up to 250 rows. '
            '<a href="data/chunks.json">Download the file manifest</a>.</p><ul class="reader-chunks">'
            + "".join(rows)
            + "</ul></details>"
        )

    def documents(self, published_files: dict[str, tuple[str, ...]]) -> None:
        """Index public targets only. No asset rows, private filenames or approval notes."""
        entries = []
        for target in sorted(set(published_files), key=lambda x: (x.casefold(), x)):
            path = PurePosixPath(target)
            ext = path.suffix.lower()[1:]
            title = path.stem.replace("_", " ").replace("-", " ").strip() or path.name
            href = quote(str(path), safe="/")
            kind = {"pdf": "Document", "txt": "Text"}.get(ext, "Image")
            ids = [cid for cid in published_files[target] if cid in self.references]
            cited = [(self.references[cid], short(self.label(cid), 90)) for cid in ids[:5]]
            terms = joined(*(self.label(cid) for cid in ids))
            entries.append(Entry(title, href, path.name, {"kind": kind, "format": ext.upper()}, cited, terms=terms))
            self.search_rows.append({"t": title, "u": href, "s": "Published " + kind.lower(), "k": "record"})
        if not entries:
            return
        gallery = source_collections.published_copies(self) if self.publish_readings else ""
        self.indexes.add(
            "documents",
            "Records & sources",
            "Published documents",
            "Open a file to read it at full size. Only files individually approved for publication are listed.",
            entries,
            {"kind": "File type", "format": "Format"},
            before=gallery + "<div data-document-viewer></div>",
        )
        browse = (
            f'<p class="reader-links"><a href="documents.html">Browse published documents ({len(entries):,})</a>'
            + (' · ' + gallery if gallery else "") + '</p>'
        )
        for route in ("sources.html", "records.html", "data.html", "transcriptions.html", "source-copies.html"):
            marker = "</section>" if route == "sources.html" and 'id="source-list"' in self.pages[route] else "</h1>"
            if route == "transcriptions.html" and 'class="reading-hero"' in self.pages[route]:
                marker = '</dl>'
            self.pages[route] = self.pages[route].replace(marker, marker + browse, 1)

    def place_sources(self, pid: str, refs: list[str]) -> str:
        """Separate the record's own place and date from inferred links to life events."""
        if not refs:
            return ""
        target = "../records.html?place_id=" + quote(pid, safe="")
        rows = []
        for cid in sorted(refs, key=lambda i: (self.record_years.get(i) is None, self.record_years.get(i), i))[:8]:
            row = self.citations[cid]
            title = row.get("record_title") or self.label(cid)
            place = "Recorded here" if row.get("place_id") == pid else "Linked through an event"
            date = display_date(row["record_date"]) if row.get("record_date") else "No record date"
            source = self.sources[row["source_id"]]
            note = joined(date, place, short(source["title"], 100), short(row.get("locator"), 95))
            rows.append('<li>' + link("../" + self.references[cid], short(title, 150))
                        + f'<span class="meta">{text(note)}</span></li>')
        missing = [cid for cid in refs if not self.record_people.get(cid)]
        unknown = ""
        if missing:
            count = f"{len(missing):,} " + ("record has" if len(missing) == 1 else "records have")
            items = "".join("<li>" + link("../" + self.references[cid], short(self.citations[cid].get("record_title")
                                             or self.label(cid), 130)) + "</li>" for cid in missing[:5])
            unknown = ('<section class="place-directory"><h2>Identity not yet settled</h2>'
                       f'<p>{count} no public person linked. Check the original wording before assigning a name.</p>'
                       f'<ul>{items}</ul>' + link(target + "&citation=unresolved", "Review records without a linked person")
                       + '</section>')
        return ('<section class="place-sources"><h2>Sources</h2><ol>' + "".join(rows) + '</ol>'
                + link(target, f"Browse all {len(refs):,} entries") + '</section>' + unknown)

    def place_views(self) -> None:
        """Join public families, events, studies and citations at their recorded places."""
        people = defaultdict(set)
        events = defaultdict(list)
        groups = defaultdict(list)
        citations = defaultdict(list)
        studies = defaultdict(set)
        for eid, event in self.events.items():
            pid = event.get("place_id")
            if pid in self.places:
                events[pid].append(eid)
                people[pid].update(self.participants[eid] & self.people.keys())
        for group in self.family_index:
            if len(group["people"]) > 1:
                for pid in group["places"]:
                    groups[pid].append(group)
        for cid, locations in self.record_locations.items():
            for pid in locations:
                if pid in self.places:
                    citations[pid].append(cid)
        for sid, study in self.studies.items():
            places = set(study.get("related_ids", [])) & self.places.keys()
            for rid in self.study_people[sid]:
                places.update(self.event_places[rid])
            for pid in places:
                studies[pid].add(sid)
        letters = Counter()
        regions = Counter()
        studies_by_region = defaultdict(set)
        places_by_region = defaultdict(list)
        index, points = [], []
        self.place_records = {}
        for pid in sorted(self.places, key=lambda p: (self.places[p]["name"].casefold(), p)):
            p = self.places[pid]
            name, area, url = p["name"], self.region(p), self.urls[pid]
            letters[name[:1].upper()] += 1
            regions[area] += 1
            studies_by_region[area].update(studies[pid])
            places_by_region[area].append(pid)
            members = sorted(people[pid], key=lambda person: (self.label(person).casefold(), person))
            related = sorted(studies[pid], key=lambda i: (self.label(i).casefold(), i))
            families = groups[pid]
            refs = sorted(set(citations[pid]))
            if refs:
                # Place searches need the dates and names on public records even
                # when no personal event was assigned to the same place.
                self.place_records[pid] = {
                    "count": len(refs),
                    "years": sorted({self.record_years[cid] for cid in refs if self.record_years[cid] is not None}),
                    "people": sorted({person for cid in refs for person in self.record_people[cid]}),
                }
            year = min((y for i in events[pid] if (y := year_of(self.events[i].get("date")))), default=None)
            details = joined(f"{len(members):,} people", f"{len(events[pid]):,} events", f"{len(refs):,} linked records")
            index.append(Entry(name, url, details, {"initial": name[:1].upper(), "area": area},
                               self.links(related, 3), year, terms=joined(*(self.label(i) for i in members))))
            connections = [(g["url"], g["title"]) for g in families[:4]] + self.links(related, 4)
            if members or connections or refs:
                point = [pid, len(members), len(families), len(related), len(refs), connections]
                if boundary := p.get("public_boundary"):
                    paths, vertices = boundary_paths(boundary, width=900)
                    xs, ys = zip(*vertices)
                    point.append({"paths": paths, "credit": boundary["credit"],
                                  "bounds": [min(xs), min(ys), max(xs), max(ys)]})
                points.append(point)
            if not url.startswith("places/pl-") or url not in self.pages:
                continue
            query = quote(name, safe="")
            actions = (
                '<nav aria-label="Explore this place" class="reader-links">'
                + link("../catalogue.html?place=" + query, "Find people here")
                + " · " + link("../map.html?q=" + query, "Show on map")
                + " · " + link("../place-index.html?area=" + quote(area, safe=""), "More places in this region") + "</nav>"
            )
            totals = (
                '<dl class="profile-facts place-totals">'
                + "".join(f'<div><dt>{title}</dt><dd>{n:,}</dd></div>' for title, n in (
                    ("People", len(members)), ("Families", len(families)), ("Events", len(events[pid])), ("Records", len(refs))))
                + "</dl>"
            )
            page = self.pages[url].replace('<details class="place-origin">', actions + '<details class="place-origin">', 1)
            page = page.replace('<div class="place-stats">', '<div class="place-stats">' + totals, 1)

            def links(title, items, total, more):
                if not total:
                    return ""
                body = "".join(f"<li>{link('../' + href, short(label, 105))}</li>" for href, label in items)
                extra = f'<p>{link("../" + more, f"Browse all {total:,} entries")}</p>' if total > len(items) else ""
                return f'<section class="place-directory"><h2>{title}</h2><ul>{body}</ul>{extra}</section>'

            parts = [
                links("People recorded here", self.links(members, 18), len(members), "catalogue.html?place=" + query),
                links("Families studied here", [(g["url"], g["title"]) for g in families[:8]],
                      len(families), "family-groups.html?q=" + query),
                links("Related studies", self.links(related, 8), len(related), "library.html?q=" + query),
                self.place_sources(pid, refs),
                '<p class="reader-links">' + link("../records.html?place_id=" + quote(pid, safe=""), "Find more in the source library")
                + " · " + link("../places.html?placeOrder=az", "All places A–Z") + "</p>",
            ]
            part = "".join(parts)
            self.pages[url] = page.replace('<h2>Places within it</h2>', part + '<h2>Places within it</h2>', 1)
        jump = '<nav class="place-letters" aria-label="Browse places by letter">' + "".join(
            link("place-index.html?initial=" + quote(k, safe=""), k) for k in sorted(letters)
        ) + "</nav>"
        self.indexes.add(
            "place-index", "Families & places", "All places A–Z",
            "Search the place names as recorded, including locations without a map point.",
            index, {"initial": "First letter", "area": "Country or region"}, before=jump, years=True,
        )
        page = self.pages["branches.html"]
        pos = page.find('<form action="family-groups.html"')
        if pos < 0:
            pos = len(page)
        page = page[:pos] + family_page.region_groups(self.family_index) + page[pos:]
        self.pages["branches.html"] = page
        if not index:
            return
        if self.place_records:
            self.files["data/place-records.js"] = (
                "window.GENEALOGY_PLACE_RECORDS=" + script_data(list(self.place_records.items())) + ";\n"
            )
        self.files["data/family-places.js"] = "window.GENEALOGY_FAMILY_PLACES=" + script_data(points) + ";\n"
        if self.publish_readings:
            self.region_guides = family_page.region_guides(self, places_by_region, people, groups, studies_by_region, studies, citations)
        cards_by_region = []
        for area, n in regions.most_common(36):
            items = sorted(studies_by_region[area], key=lambda i: (self.label(i).casefold(), i))
            cards_by_region.append(
                '<li><h3>' + link(self.region_guides.get(area, "place-index.html?area=" + quote(area, safe="")), area)
                + f'</h3><p>{n:,} places · {len(items):,} studies</p>'
                + "".join(f'<p>{link(self.urls[i], short(self.label(i), 80))}</p>' for i in items[:3]) + '</li>'
            )
        feature = (
            '<section class="family-locations" id="study-map" aria-labelledby="family-map-title">'
            '<h2 id="family-map-title">Study areas</h2><p>Choose a numbered place on the map or in the list to explore its families, records and studies.</p>'
            '<div data-geography="families"><div id="map-output"></div></div></section>'
            '<h2>Start with a region</h2><ul class="reader-cards family-regions" role="list">'
            + "".join(cards_by_region) + '</ul><h2>Places A–Z</h2>' + jump
            + '<p><a href="place-index.html">View every region and place →</a></p>'
        )
        self.pages["branches.html"] = page[:pos] + feature + page[pos:]

    def geography(self) -> None:
        self.place_views()
        members = [[g["id"], g["title"], g["people"]] for g in self.family_index if len(g["people"]) > 1]
        self.files["data/map-families.js"] = "window.GENEALOGY_MAP_FAMILIES=" + script_data(members) + ";\n"
        self.files["data/map-studies.js"] = "window.GENEALOGY_MAP_STUDIES=" + script_data(self.area_members) + ";\n"
        counts = Counter()
        for row in self.events.values():
            if row.get("place_id") in self.places:
                counts[self.region(self.places[row["place_id"]])] += 1
        summary = (
            '<h2>Browse by region</h2><ul class="reader-regions">'
            + "".join(
                f"<li>{link('places.html?region=' + quote(area, safe=''), area)} <span>{count:,}</span></li>"
                for area, count in counts.most_common(48)
            )
            + "</ul>"
            if counts
            else ""
        )
        for key, title, intro, next_view in (
            (
                "map",
                "Records in place.",
                "Find recorded events and source associations by name, place, country and year.",
                ("advanced-map.html", "Compare families and journeys"),
            ),
            (
                "advanced-map",
                "Compare places and journeys",
                "Trace the sequence of documented places for one person, or compare two family groups and their recorded movements.",
                ("map.html", "Return to the records map"),
            ),
        ):
            self.pages[key + ".html"] = (
                header("The family map" if key == "map" else "Families & places", title, intro)
                + f'<p class="reader-links">{link(*next_view)} · <a href="places.html">All places A–Z</a></p>'
                f'<div data-geography="{key}"><div id="map-output"></div></div><p class="note">The map uses supplied coordinates. A dashed ring marks a broad location. '
                "Connecting lines show the order of recorded places and do not establish a route travelled. "
                "Events without coordinates remain in the table.</p>"
                + summary
                + "<h2>Source associations</h2><p>Locations come from a record itself or the life events it supports. Several places can refer to the same record. "
                '<a href="records.html">Search all cited records</a>, including those without locations.</p>'
            )
        self.pages["branches.html"] += (
            summary + '<p class="reader-links"><a href="catalogue.html">People catalogue</a> · '
            '<a href="places.html">All places A–Z</a> · <a href="map.html">Records on the map</a> · '
            '<a href="advanced-map.html">Compare the movements of two families →</a></p>'
        )

    def dna(self, branches, dna_people) -> None:
        self.branch_model = []
        if not branches:
            return
        from .haplogroups import children, reading_order
        from .paternal import chapter, timeline_opening

        below = children(branches)
        data, timeline, priorities = self.branch_model, [], []
        anchors = defaultdict(list)
        for study in self.studies.values():
            if str(study.get("kind") or "").strip().casefold() != "dna-timeline":
                continue
            # Only an explicit, unambiguous public study can locate a reported stage.
            related = set(study.get("related_ids", []))
            ids, places = related & branches.keys(), related & self.places.keys()
            if len(ids) != 1 or len(places) != 1:
                continue
            place = self.places[places.pop()]
            anchors[ids.pop()].append({
                "place_id": place["id"], "place": place["name"], "latitude": place.get("latitude"),
                "longitude": place.get("longitude"), "precision": place.get("precision"),
                "title": study["title"], "url": self.urls[study["id"]], "summary": study.get("summary"),
            })
        for bid, depth in reading_order(below):
            row = branches[bid]
            parent = row.get("parent_id")
            names = [
                [
                    pid,
                    self.label(pid),
                    self.urls[pid],
                    self.people[pid].get("haplogroup_note") or "",
                    joined(*(i["value"] for i in self.people[pid].get("external_ids", []))),
                    joined(*(self.label(p) for p in sorted(self.event_places[pid]))),
                ]
                for pid in dna_people[bid]
            ]
            data.append(
                {
                    "id": bid,
                    "name": row["name"],
                    "parent": parent,
                    "date": row.get("date"),
                    "people": names,
                    "anchors": anchors[bid],
                    "url": self.urls[bid],
                    "depth": depth,
                    "note": row.get("note") or "",
                }
            )
            ancestry = f"Parent branch · {self.label(parent)}" if parent in branches else "Root of the published model"
            detail = short(joined(ancestry, row.get("note")))
            tier = "Root" if not depth else "Intermediate" if below.get(bid) else "Terminal"
            timeline.append(
                Entry(
                    joined(row.get("date") or "Date unknown", row["name"]),
                    self.urls[bid],
                    detail,
                    {"tier": tier},
                    self.links(dna_people[bid]),
                    terms=joined(*(v[1] for v in names)),
                )
            )
            if not names:
                priorities.append(
                    Entry(
                        row["name"],
                        self.urls[bid],
                        "No documentary placement is recorded on this branch.",
                        {"type": "No placement", "tier": tier},
                        self.links(below.get(bid, [])),
                    )
                )
            for pid, name, url, note, *_ in names:
                if not note:
                    priorities.append(
                        Entry(
                            name,
                            url,
                            "The attachment to this branch needs an explanation in the documentary record.",
                            {"type": "Attachment needs a note", "tier": tier},
                            self.links([bid]),
                        )
                    )
            self.pages[self.urls[bid]] += (
                '<p class="reader-links">'
                + link("../branch-comparison.html?a=" + quote(bid, safe=""), "Compare this branch")
                + "</p>"
            )
        for study in self.studies.values():
            if chapter(study):
                for question in study.get("next_records", []):
                    priorities.append(
                        Entry(short(question), self.urls[study["id"]], study["title"], {"type": "Next record"})
                    )
        self.files["data/branch-model.js"] = "window.GENEALOGY_BRANCHES=" + script_data(data) + ";\n"
        crosslinks = (
            '<p class="reader-links"><a href="ydna.html">Paternal lines</a> · <a href="dna.html">Branch model</a> · <a href="branch-comparison.html">Compare branches</a> · '
            '<a href="paternal-timeline.html">Paternal-line timeline</a> · <a href="branch-priorities.html">Research priorities</a> · '
            '<a href="tree.html#view=dna">Tree view</a></p>'
        )
        self.pages["dna.html"] = self.pages["dna.html"].replace(
            '<nav class="page-sections"', crosslinks + '<nav class="page-sections"', 1
        )
        self.pages["dna.html"] = self.pages["dna.html"].replace(
            '<h2 id="dna-lines">Documentary lines</h2>',
            '<h2 id="dna-lines">Documentary lines</h2><div data-line-explorer></div>',
            1,
        )
        self.pages["branch-comparison.html"] = (
            header(
                self.config.dna_heading,
                "Compare two branches",
                "Follow each line to its nearest shared branch in the published model. This comparison cannot identify a particular ancestor or a test match.",
            )
            + crosslinks
            + '<section data-branch-comparison aria-label="Compare branches"></section>'
            "<noscript><p>Open the branch model above to follow the two parent chains.</p></noscript>"
            '<p><a download href="data/dna-branches.csv">Download the branch model as CSV</a></p>'
        )
        lead = ("Follow the branching sequence from each root. Dates are reproduced as reported. "
                "The order follows parent links, including branches without dates.")
        self.indexes.add(
            "paternal-timeline",
            self.config.dna_heading,
            "The paternal-line timeline",
            lead,
            timeline,
            {"tier": "Branch level"},
            opening=timeline_opening(self.config.dna_heading, lead),
            before='<div data-branch-history></div>' + crosslinks + '<h2 id="all-branches">All branches</h2>',
        )
        self.indexes.add(
            "branch-priorities",
            self.config.dna_heading,
            "DNA research priorities",
            "Review gaps in documentary placements alongside next steps from published DNA studies.",
            priorities,
            {"type": "Research goal", "tier": "Branch level"},
            before=crosslinks,
            empty="There are no recorded gaps in placement notes or outstanding study targets.",
        )

    def build(
        self,
        *,
        records_index,
        parent_kinds,
        download_table,
        dna_branches,
        dna_people,
        published_files,
        reference_pages,
        profiles,
        record_locations,
        collections,
    ) -> None:
        self.collections = collections
        self.collection_by_source = {sid: group for group in collections for sid in group.sources}
        self.references = reference_pages
        self.publish_readings = profiles is not None
        self.region_guides = {}
        self.transcription_paths = {
            cid: (path.replace("references/", "readings/", 1) if self.publish_readings else path)
            for cid, path in reference_pages.items() if self.citations[cid].get("transcription")
        }
        self.copies = defaultdict(list)
        for target, citation_ids in sorted(published_files.items()):
            for cid in citation_ids:
                if cid in self.citations:
                    self.copies[cid].append((quote(target, safe="/"), PurePosixPath(target).name))
        self.reading_targets = dict(self.transcription_paths)
        if self.publish_readings:
            for cid, row in self.citations.items():
                if cid not in self.reading_targets and (self.copies[cid] or row.get("abstract") or row.get("quotation")
                                                        or (row.get("record_title") and (row.get("locator") or row.get("record_date")))):
                    self.reading_targets[cid] = reference_pages[cid] + "#passage-index-description"
        self.record_people = {}
        self.record_locations = record_locations
        self.finding_people = {
            r["id"]: [p for p in r.get("related_ids", []) if p in self.people] for r in self.project["findings"]
        }
        self.research(parent_kinds, self.config.grades)
        self.records(records_index)
        self.library()
        self.geography()
        self.about()
        self.dna(dna_branches, dna_people)
        self.profiles(profiles)
        self.download_guide(download_table, profiles)
        if self.project.get("source_records"):
            self.pages["data.html"] += '<p><a href="data/source-records.json">Uncited source records (JSON)</a></p>'
        research_pages.pair_index(self, profiles=bool(profiles))
        self.documents(published_files)
        self.search_rows.extend(
            {"t": self.label(bid), "k": "page", "u": self.urls[bid], "s": self.config.dna_heading}
            for bid in sorted(dna_branches)
        )
        # The compact title index truncates its subtitle. Keep the full set of
        # public identifiers and spellings separately so an exact search works
        # even when a date or another identifier filled that subtitle.
        for pid, person in self.people.items():
            names = [n["value"] for n in person.get("names", []) if n.get("value")]
            # Former public IDs are search aliases for this one current
            # profile. Never create another person or duplicate a family link.
            ids = list(dict.fromkeys([pid, *(i["value"] for i in person.get("external_ids", []) if i.get("value")),
                                      *person.get("former_ids", [])]))
            self.search_rows.append({"k": "identity", "u": self.urls[pid], "ids": ids, "names": names})
        self.files["data/search-records.js"] = (
            "window.GENEALOGY_SEARCH_RECORDS=" + script_data(self.search_rows) + ";\n"
        )

    def navigation(self, sections) -> None:
        """Write shared links once all optional pages and chapters exist."""
        navigation = [{"t": title, "u": path, "k": "page", "v": view} for path, (view, title) in self.routes.items()]
        self.files["data/navigation.js"] = (
            "window.GENEALOGY_ICONS=" + script_data(ICONS) + ";\n"
            "window.GENEALOGY_SECTIONS=" + script_data(sections) + ";\n"
            "window.GENEALOGY_SEARCH_SIZE=" + str(len(self.search_rows) + len(self.places)) + ";\n"
            "window.GENEALOGY_NAVIGATION=" + script_data(navigation) + ";\n"
        )

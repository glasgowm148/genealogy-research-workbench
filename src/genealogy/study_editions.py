"""Reader copies of authored studies and explicitly cited public publication snapshots."""

from __future__ import annotations

from difflib import SequenceMatcher, unified_diff
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from .adapters import profile_draft_formats
from .directories import link, script_data, short, text
from .labels import OUTSTANDING
from .markup import references, render

if TYPE_CHECKING:
    from .reader import Reader


MAX_DIFF_LINES = 3_000


def changes(earlier, current, target="Current study body"):
    """Compare the writing itself, without mixing generated headings and citations into the diff."""
    before, after = earlier.splitlines(), current.splitlines()
    if before == after:
        return "The two readings agree line by line."
    if len(before) + len(after) > MAX_DIFF_LINES:
        return "These readings differ. Use the two complete texts below to compare long documents."
    return "\n".join(unified_diff(before, after, "Earlier publication", target, lineterm=""))


def is_profile_update(study):
    return ((study.get("kind") or "").strip().casefold() == "profile-update"
            and study.get("status", "").casefold() in OUTSTANDING and bool((study.get("body") or "").strip()))


def profile_updates(studies, people, urls):
    """Only an explicit, outstanding draft with one named subject belongs on a dossier."""
    panels = {}
    for sid, study in studies.items():
        if not is_profile_update(study):
            continue
        subjects = people.keys() & set(study.get("related_ids", []))
        if len(subjects) != 1:
            continue
        pid = subjects.pop()
        token = PurePosixPath(urls[sid]).stem
        date = " · " + text(study["updated_on"]) if study.get("updated_on") else ""
        panels.setdefault(pid, []).append((
            study.get("updated_on") or "", sid,
            f'<details class="study-edition profile-update-disclosure" data-edition="{text(token)}">'
            f'<summary>Suggested biography{date}</summary>'
            '<p>Check the wording against the sources before making a change. '
            'Copying or saving this draft leaves the published profile unchanged.</p>'
            + '<p>' + link("../" + urls[sid], short(study["title"], 150)) + ' · Read the study and its sources</p></details>'
        ))
    return {pid: "".join(html for _, _, html in sorted(rows, reverse=True)) for pid, rows in panels.items()}


def reading(reader: Reader, sid: str) -> dict:
    row = reader.studies[sid]
    body = row.get("body") or ""
    linked = dict.fromkeys([*row.get("related_ids", []), *references(body)])
    refs, copies = [], []
    citations = {}
    for cid in linked:
        if cid not in reader.references:
            continue
        citation = reader.citations[cid]
        source = reader.sources[citation["source_id"]]
        label = " · ".join(dict.fromkeys(s for s in (
            source["title"], citation.get("record_title"), citation.get("locator"), citation.get("record_date")
        ) if s))
        refs.append(f"- {label} [{cid}]")
        if label and cid in reader.urls:
            citations[reader.urls[cid]] = label
        if source.get("source_type") == "publication-snapshot" and citation.get("transcription"):
            copies.append((citation.get("accessed_on") or "", cid, label, citation["transcription"]))
    parts = ["# " + row["title"]]
    for label, field in (("", "summary"), ("Why this study", "rationale"), ("", "body"),
                         ("Current conclusion", "conclusion"), ("Limitations", "limitations")):
        if row.get(field):
            parts.append(("## " + label + "\n\n" if label else "") + row[field])
    if refs:
        parts.append("## Sources\n\n" + "\n".join(refs))
    data = {"draft": "\n\n".join(parts) + "\n"}
    if sid in reader.proposals and body:
        def resolve(key):
            return (reader.urls[key], reader.label(key)) if key in reader.urls else None

        formats = profile_draft_formats(render(body, resolve), citations)
        if formats:
            data["formats"] = formats
    if is_profile_update(row):
        data["biography"] = body
    if copies:
        date, cid, label, previous = max(copies)
        data["snapshot"] = {"label": label, "date": date, "url": reader.references[cid], "text": previous}
        if body:
            profile = "biography" in data
            data["changes"] = changes(previous, body, "Suggested biography" if profile else "Current study body")
            if profile:
                # Send line ranges, never another pair of complete biographies.
                before, after = previous.splitlines(), body.splitlines()
                if before != after and len(before) + len(after) <= MAX_DIFF_LINES:
                    data["alignment"] = SequenceMatcher(None, before, after).get_opcodes()
    return data


def publish(reader: Reader) -> dict[str, str]:
    """Reuse one lazy payload on the study, subject and proposed-profile pages."""
    actions = {}
    reader.proposal_formats = {}
    for sid, row in reader.studies.items():
        path = reader.urls[sid]
        if not row.get("body") and sid not in reader.proposals:
            continue
        if not reader.publish_readings and sid not in reader.proposals and not is_profile_update(row):
            continue
        token = PurePosixPath(path).stem
        data = reading(reader, sid)
        if data.get("formats"):
            reader.proposal_formats[sid] = data["formats"]
        reader.files["data/studies/" + token + ".js"] = (
            f'window["GENEALOGY_EDITION_{token}"]=' + script_data(data) + ";\n")
        summary = "Complete sourced profile draft" if sid in reader.proposals else "Complete local study text"
        if "snapshot" in data:
            summary += " and earlier publication"
        actions[sid] = (
            f'<details class="study-edition" data-edition="{text(token)}"><summary>{summary}</summary>'
            '<p class="meta">Copy or download the authored text with its source references. '
            'The text is read-only. No changes are sent to another site.</p>'
            '<noscript><p>' + link("../" + path, "Read the study and sources") + '</p></noscript>'
            + ('<p>' + link("../" + data["snapshot"]["url"], "Read the earlier publication") + "</p>"
               if "snapshot" in data else "") + '</details>'
        )
        reader.pages[path] += actions[sid]
    return actions

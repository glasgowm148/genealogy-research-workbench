"""A deliberately small, escaping Markdown subset for research prose.

Supported: ``#``–``####`` headings, paragraphs, ``-``/``*`` and ``1.`` lists,
``> `` quotations, pipe tables (a header row, a ``|---|`` separator, then rows), ``**strong**``, ``*emphasis*``, ```code```, http(s) links
``[label](https://…)`` and record references ``[[record-id]]`` or
``[[record-id|label]]``. Named study sections also support local heading links
and footnotes. Everything else is text. Raw HTML is always escaped.
A reference to a record that is not public renders only its label (or
"withheld record"), never the identifier.
"""
from __future__ import annotations

from html import escape, unescape
import re
from typing import Callable
from urllib.parse import unquote, urlsplit

Resolver = Callable[[str], "tuple[str, str] | None"]  # record id -> (href, default label)

_REFERENCE = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]+))?\]\]")
_LINK = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
_CODE = re.compile(r"`([^`]+)`")
_STRONG = re.compile(r"\*\*(.+?)\*\*")
_EMPHASIS = re.compile(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])")
_HEADING = re.compile(r"(#{1,4})\s+(.+)")
_NOTE = re.compile(r"\[\^([a-zA-Z0-9_-]+)\]")
_DEFINITION = re.compile(_NOTE.pattern + r":\s+(.+)")
_TABLE_ROW = re.compile(r"\s*\|.*\|\s*")
_TABLE_RULE = re.compile(r"\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*")


def _cells(line: str) -> list[str]:
    """Split a table row on its pipes, keeping ``[[id|label]]`` references whole."""
    kept: list[str] = []
    text = _REFERENCE.sub(lambda m: kept.append(m[0]) or f"\x01{len(kept) - 1}\x01", line.strip()[1:-1])
    return [re.sub("\x01(\\d+)\x01", lambda m: kept[int(m[1])], cell).strip()
            for cell in re.split(r"(?<!\\)\|", text)]


def _safe_url(value: str) -> str | None:
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme in ("http", "https") and parts.netloc and not parts.username and not parts.password:
        return value
    return None


def inline(text: str, resolve: Resolver, *, fragments: dict[str, str] | None = None,
           note: Callable[[str], str] | None = None) -> str:
    """Render one line of inline markup to escaped HTML."""
    tokens: list[str] = []

    def stash(html: str) -> str:
        tokens.append(html)
        return f"\x00{len(tokens) - 1}\x00"

    def reference(match: re.Match[str]) -> str:
        record_id, label = match[1].strip(), (match[2] or "").strip()
        target = resolve(record_id)
        if target is None:
            return stash(f'<span class="withheld-reference">{escape(label or "withheld record")}</span>')
        href, default = target
        return stash(f'<a href="{escape(href, quote=True)}">{escape(label or default)}</a>')

    def link(match: re.Match[str]) -> str:
        if fragments and match[2].startswith("#"):
            target = fragments.get(_slug(unquote(match[2][1:])))
            if target:
                return stash(f'<a href="#{target}">{escape(match[1])}</a>')
        url = _safe_url(match[2])
        if not url:
            return stash(escape(match[1]))
        return stash(f'<a href="{escape(url, quote=True)}" rel="noreferrer">{escape(match[1])}</a>')

    text = _REFERENCE.sub(reference, text.replace("\x00", ""))
    text = _LINK.sub(link, text)
    text = _CODE.sub(lambda m: stash(f"<code>{escape(m[1])}</code>"), text)
    if note:
        text = _NOTE.sub(lambda m: stash(note(m[1])), text)
    html = escape(text)
    html = _STRONG.sub(r"<strong>\1</strong>", html)
    html = _EMPHASIS.sub(r"<em>\1</em>", html)
    return re.sub("\x00(\\d+)\x00", lambda m: tokens[int(m[1])], html)


def _slug(label: str) -> str:
    return re.sub(r"[\W_]+", "-", label.casefold()).strip("-")[:90] or "section"


def _sections(lines: list[str], scope: str, resolve: Resolver):
    """Derive fragments only from the visible heading, including resolved link labels."""
    headings = {}
    fragments = {}
    definitions = {}
    suffixes = {}
    for i, line in enumerate(lines):
        if match := _HEADING.fullmatch(line.rstrip()):
            label = unescape(re.sub(r"<[^>]+>", "", inline(match[2], resolve)))
            base = _slug(label)
            suffix = suffixes.get(base, 0) + 1
            key = base if suffix == 1 else f"{base}-{suffix}"
            while key in fragments:
                suffix += 1
                key = f"{base}-{suffix}"
            suffixes[base] = suffix
            headings[i] = fragments[key] = f"{scope}-section-{key}"
        elif (match := _DEFINITION.fullmatch(line)) and match[1] not in definitions:
            definitions[match[1]] = match[2]
            lines[i] = ""
    return headings, fragments, definitions


def render(source: str | None, resolve: Resolver, *, heading_offset: int = 1, scope: str = "") -> str:
    """Render research prose; headings start at h(1 + heading_offset)."""
    if not source:
        return ""
    output: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []
    list_tag = ""
    quote: list[str] = []

    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if scope:
        scope = _slug(scope)
    headings, fragments, definitions = _sections(lines, scope, resolve) if scope else ({}, {}, {})
    cited: dict[str, list[str]] = {}

    def note(key: str) -> str:
        if key not in definitions:
            return f"[^{key}]"
        ids = cited.setdefault(key, [])
        number = numbers[key]
        anchor = f"{scope}-ref-{number}-{len(ids) + 1}"
        ids.append(anchor)
        return (f'<sup id="{anchor}"><a href="#{scope}-note-{number}" '
                f'aria-label="Note {number}">{number}</a></sup>')

    numbers = {key: n for n, key in enumerate(definitions, 1)}

    def formatted(value: str) -> str:
        return inline(value, resolve, fragments=fragments, note=note if definitions else None)

    def flush() -> None:
        nonlocal list_tag
        if paragraph:
            output.append("<p>" + "<br>".join(formatted(line) for line in paragraph) + "</p>")
            paragraph.clear()
        if items:
            output.append(f"<{list_tag}>" + "".join(f"<li>{formatted(item)}</li>" for item in items) + f"</{list_tag}>")
            items.clear()
            list_tag = ""
        if quote:
            output.append("<blockquote><p>" + "<br>".join(formatted(line) for line in quote) + "</p></blockquote>")
            quote.clear()

    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        index += 1
        if _TABLE_ROW.fullmatch(line) and index < len(lines) and _TABLE_RULE.fullmatch(lines[index].rstrip()):
            flush()
            header, index = _cells(line), index + 1
            rows = []
            while index < len(lines) and _TABLE_ROW.fullmatch(lines[index].rstrip()):
                rows.append(_cells(lines[index].rstrip()))
                index += 1
            width = len(header)
            cell = lambda value: formatted(value.replace("\\|", "|"))
            body = "".join("<tr>" + "".join(f"<td>{cell(value)}</td>" for value in (row + [""] * width)[:width]) + "</tr>" for row in rows)
            output.append('<div class="table-wrap"><table><thead><tr>' + "".join(f'<th scope="col">{cell(value)}</th>' for value in header)
                          + f"</tr></thead><tbody>{body}</tbody></table></div>")
            continue
        heading = _HEADING.fullmatch(line)
        bullet = re.fullmatch(r"\s*[-*]\s+(.+)", line)
        number = re.fullmatch(r"\s*\d+[.)]\s+(.+)", line)
        quoted = re.fullmatch(r">\s?(.*)", line)
        if not line.strip():
            flush()
        elif heading:
            flush()
            level = min(6, len(heading[1]) + heading_offset)
            target = f' id="{headings[index - 1]}"' if index - 1 in headings else ""
            output.append(f"<h{level}{target}>{formatted(heading[2])}</h{level}>")
        elif bullet or number:
            tag = "ul" if bullet else "ol"
            if paragraph or quote or (items and list_tag != tag):
                flush()
            list_tag = tag
            items.append((bullet or number)[1])
        elif quoted:
            if paragraph or items:
                flush()
            quote.append(quoted[1])
        else:
            if items or quote:
                flush()
            paragraph.append(line.strip())
    flush()
    if definitions:
        output.append('<section class="study-notes"><h3>Notes and references</h3><ol>')
        for key, value in definitions.items():
            number = numbers[key]
            content = inline(value, resolve, fragments=fragments)
            backlinks = " ".join(
                f'<a href="#{anchor}" aria-label="Return to note {number}, reference {i}">↩</a>'
                for i, anchor in enumerate(cited.get(key, ()), 1)
            )
            output.append(f'<li id="{scope}-note-{number}">{content} {backlinks}</li>')
        output.append("</ol></section>")
    return "".join(output)


def references(source: str | None) -> list[str]:
    """Record ids referenced with ``[[id]]`` in research prose."""
    return [match[1].strip() for match in _REFERENCE.finditer(source or "")]

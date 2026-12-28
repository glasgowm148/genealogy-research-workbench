"""Package the public tree for offline use without an extra page on every visit."""

from __future__ import annotations

from base64 import b64decode, b64encode
from collections.abc import MutableMapping
from gzip import GzipFile, decompress
from html import escape
from io import BytesIO
import zlib

from .shell import CREST


STANDALONE = "assets/unified/atlas-standalone.html"
ALTERNATE = "assets/workbench/atlas-standalone.html"
SCRIPT = "data/portable-atlas.js"
_PREFIX = 'window.GENEALOGY_PORTABLE_ATLAS="'
_SUFFIX = '";\n'


def atlas_document(script: str) -> str:
    """Validate the complete generated script and recover the HTML a visitor saves."""
    if not script.startswith(_PREFIX) or not script.endswith(_SUFFIX):
        raise ValueError("invalid portable atlas wrapper")
    try:
        compressed = b64decode(script[len(_PREFIX):-len(_SUFFIX)], validate=True)
        if not compressed:
            raise ValueError("empty portable atlas")
        return decompress(compressed).decode("utf-8")
    except (ValueError, OSError, EOFError, zlib.error) as error:
        raise ValueError("unreadable portable atlas") from error


def publish_atlas(files: MutableMapping[str, str], tree: str, title: str, *, standalone: str | None) -> None:
    """Bundle only the workspace and the static resources it uses.

    Work from the same public scripts as the main tree. No browser storage,
    user-entered search or pending local decision belongs in this download.
    The script wrapper lets the reader request the bundle on file://.
    """
    scripts = ["assets/reader.js", "data/site-data.js", "assets/family-graph.js"]
    if "data/branch-model.js" in files:
        scripts.append("data/branch-model.js")
    scripts += ["assets/branches.js", "assets/atlas-research.js", "assets/atlas.js", "assets/site.js"]
    content = tree.partition('<footer class="tree-legend">')[0]
    parts = []
    stream = BytesIO()
    with GzipFile(fileobj=stream, mode="wb", compresslevel=6, mtime=0) as bundle:
        def write(text: str) -> None:
            bundle.write(text.encode("utf-8"))
            if standalone:
                parts.append(text)

        write('<!doctype html><html lang="en"><head><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<title>Family atlas — {escape(title)}</title><style>')
        for path in ("assets/site.css", "assets/reader.css"):
            write(files[path])
        write('</style></head><body data-view="tree" data-portable>'
              '<div class="portable-shell"><aside class="portable-rail" id="atlas-rail" aria-label="Atlas navigation">'
              f'<div class="portable-brand">{CREST}<strong>{escape(title)}</strong></div>'
              '<nav aria-label="Tree views"></nav>'
              '<details class="portable-families" open><summary>Explore the branches</summary>'
              '<input type="search" aria-label="Filter family branches" placeholder="Filter branches…">'
              '<div id="portable-groups"></div></details>'
              '<details class="portable-saved"><summary>Saved profiles <span>0</span></summary>'
              '<div id="portable-people"></div></details>'
              '<p>Offline atlas · Saved profiles last for this visit.</p></aside>'
              '<div class="portable-page"><header class="portable-bar">'
              '<button type="button" aria-controls="atlas-rail" aria-label="Toggle atlas navigation">☰</button>'
              '<span class="portable-crumb">Family atlas</span>'
              '<div class="portable-search"><button type="button">Find a person</button></div>'
              '<button type="button" aria-label="Export atlas and data" data-portable-export>⇩</button></header>'
              '<main id="main-content"><p class="eyebrow">Family history · Offline atlas</p>')
        write(content)
        write('<noscript>Enable JavaScript to explore this atlas.</noscript></main></div></div>'
              '<script id="site-data" type="application/json">{"site":{"root":""}}</script>')
        for path in scripts:
            script = files[path]
            if "</script" in script.lower():
                raise ValueError(f"Unexpected script boundary in {path}")
            write("<script>\n")
            write(script)
            write("\n</script>")
        write("</body></html>\n")
    encoded = b64encode(stream.getvalue()).decode("ascii")
    if standalone:
        files[standalone] = "".join(parts)
    files[SCRIPT] = f"{_PREFIX}{encoded}{_SUFFIX}"

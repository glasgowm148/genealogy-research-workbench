"""Package the public tree for offline use without an extra page on every visit."""

from __future__ import annotations

from base64 import b64encode
from gzip import GzipFile
from html import escape
from io import BytesIO


STANDALONE = "assets/unified/atlas-standalone.html"


def publish_atlas(files: dict[str, str], tree: str, title: str, *, standalone: bool) -> None:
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
        write('body[data-portable] #main-content{max-width:1800px;width:96%;margin:auto;padding:16px 0}'
              '</style></head><body data-view="tree" data-portable><main id="main-content">'
              f'<p class="eyebrow">{escape(title)} · Offline atlas</p>')
        write(content)
        write('<noscript>Enable JavaScript to explore this atlas.</noscript></main>'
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
        files[STANDALONE] = "".join(parts)
    files["data/portable-atlas.js"] = f'window.GENEALOGY_PORTABLE_ATLAS="{encoded}";\n'

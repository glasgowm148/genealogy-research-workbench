"""Compare built public pages in the single browser owned by browser_check.py.

The report contains layout measurements and counts. It never contains HTML,
record identifiers or project-specific paths. Optional viewport captures of
these public pages are saved separately in a local directory.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
import json
import re
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from threading import Thread
import unittest
from urllib.parse import quote, unquote, urlsplit

from tools.compare_reader import (
    ALLOWED, AUTHORED_PROFILE, PROFILE_FOCUS, PROFILE_MARKERS, authored_profile, classify, contains, counterparts, documents,
    shared_profiles,
)

SIZES = ((1440, 960), (390, 844))
SIDES = ("reference", "reader")


# Both public builds are static. Never relay analytics, font, image or API
# requests to the network or follow a symlink outside the selected build.
def local_file(roots: dict[str, Path], url: str) -> Path | None:
    address = urlsplit(url)
    scheme = "http" if address.hostname == "127.0.0.1" else "https"
    if address.scheme != scheme or address.netloc not in roots:
        return None
    name = unquote(address.path).lstrip("/")
    if "\\" in name or "\0" in name or any(part.startswith(".") for part in name.split("/")):
        return None
    root = roots[address.netloc]
    path = root / (name + "index.html" if not name or name.endswith("/") else name)
    try:
        if path.is_dir():
            path = path / "index.html"
        if path.is_file() and path.resolve().is_relative_to(root.resolve()):
            return path
    except (OSError, RuntimeError):
        pass
    return None


@contextmanager
def local_reader(root):
    """Stream files directly to Chromium, outside Playwright's base64 message queue."""
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *args):
            pass

        def do_GET(self):
            if (self.headers.get("Host") != host or self.headers.get("X-Reader-Check") != "1"
                    or not self.path.startswith("/")):
                self.send_error(403)
                return
            path = local_file({host: root}, "http://" + host + self.path)
            if path is None:
                self.send_error(404)
                return
            try:
                with path.open("rb") as file:
                    self.send_response(200)
                    self.send_header("Content-Type", mimetypes.guess_type(str(path))[0] or "application/octet-stream")
                    self.send_header("Content-Length", str(path.stat().st_size))
                    self.end_headers()
                    copyfileobj(file, self.wfile, 64 * 1024)
            except (ConnectionError, TimeoutError):
                pass  # A navigation can cancel an in-flight asset.

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        host = f"127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield host
        finally:
            server.shutdown()
            thread.join(timeout=2)


def fragment_owner(reference: Path, name: str) -> tuple[str, bool] | None:
    """Identify the owning page and whether it includes this finding inline."""
    match = re.fullmatch(r"assets/research/fragments/([a-z0-9-]+)-[0-9a-f]{16}\.html", name)
    if match:
        parent = "people/" + match[1] + ".html"
        page = reference / parent
        if not (page.is_file() and not page.is_symlink() and page.resolve().is_relative_to(reference.resolve())):
            return None
        if contains(page, f'data-r-fragment="/{name}"'.encode()):
            return parent, False
        # A later edition can put a former fragment back in the profile.
        # Require the exact finding, not just another dossier at the same path.
        fragment = reference / name
        if fragment.is_file() and not fragment.is_symlink() and fragment.resolve().is_relative_to(reference.resolve()):
            with fragment.open('rb') as source:
                heading = source.read(2048).split(b">", 1)[0]
            finding = re.search(rb'\bid="research-[a-z0-9-]+"', heading)
            if (b'research-finding' in heading and finding and contains(page, finding[0])
                    and contains(page, b'id="research"')):
                return parent, True
    return None


def representative(site, section, target, *, authored=False):
    """Select the same fixture for live comparisons and the saved layout checks."""
    if target not in ALLOWED:
        return None

    def rank(path):
        mismatch = target.startswith("people/p-") and contains(path, PROFILE_MARKERS[AUTHORED_PROFILE]) != authored
        without_topics = section == "Embedded findings" and not contains(path, b'class="finding-contents"')
        return mismatch, without_topics, -path.stat().st_size, path.name

    path = min(counterparts(site, target), key=rank, default=None)
    if path is None:
        return None
    entry = {"Older atlas addresses": "onetree/standalone/index.html",
             "Atlas page template": "onetree/standalone/template.html"}.get(section)
    if target == "findings.html#research-progress" or "?edition=" in target:
        entry = section + "index.html" if section.endswith("/") else section
    if entry and (site / entry).is_file() and not (site / entry).is_symlink() and (
            site / entry).resolve().is_relative_to(site.resolve()):
        return site / entry
    return path


def sample_pairs(reference: Path, site: Path):
    """One deterministic example per known route or data-dependent template."""
    entries = json.loads((site / "data/entry-points.json").read_text(encoding="utf-8"))
    samples, attached = {}, set()
    for path in documents(reference):
        name = path.relative_to(reference).as_posix()
        section, target = classify(name, entries, path)
        if target not in ALLOWED:
            continue
        earlier = name < samples.get(section, ("\U0010ffff",))[0]
        if section in PROFILE_FOCUS and (earlier or section not in attached):
            if fragment_owner(reference, name):
                attached.add(section)
                earlier = True
            elif section in attached:
                continue
        if earlier:
            samples[section] = (name, target)
    # When both builds describe the same study, prefer a genuine match on
    # both identity and page layout over unrelated, similarly sized examples.
    matched = {}
    for before, after, _, _ in shared_profiles(reference, site):
        authored = authored_profile(before)
        key = "Authored biographies" if authored else "People"
        if key in samples and key not in matched and contains(after, PROFILE_MARKERS[AUTHORED_PROFILE]) == authored:
            matched[key] = (before.relative_to(reference).as_posix(), after.relative_to(site).as_posix())
        if len(matched) == 2:
            break
    for section, (name, target) in sorted(samples.items()):
        if section in matched:
            yield section, *matched[section]
            continue
        # Compare the same reading layout on both sides. A long authored
        # notebook otherwise wins every profile sample by file size alone.
        authored = target == AUTHORED_PROFILE or target.endswith("#source-notebook")
        owner = fragment_owner(reference, name) if section in attached else None
        if owner:
            authored = authored_profile(reference / owner[0])
        path = representative(site, section, target, authored=authored)
        if path:
            yield section, name, path.relative_to(site).as_posix()


def page_url(host: str, name: str) -> str:
    if name == "index.html" or name.endswith("/index.html"):
        name = name.removesuffix("index.html")
    scheme = "http://" if host.startswith("127.0.0.1:") else "https://"
    return scheme + host + "/" + quote(name)


MEASURE = """async selector => {
  await Promise.race([document.fonts.ready, new Promise(resolve=>setTimeout(resolve,2000))]);
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  const shell = document.querySelector('#g-page,.site-content,#main-content,main') || document.body;
  const root = shell.querySelector('main') || shell;
  const shown = el => el && !!el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  function first(scope, selector, accept = () => true) {
    for (const el of scope.querySelectorAll(selector)) if (shown(el) && accept(el)) return el;
  }
  // A translated menu still has a layout box. Ignore a closed drawer, but
  // retain the actual document positions of headings above a fragment link.
  function onCanvas(el) {
    const box = el.getBoundingClientRect();
    return box.right > 0 && box.left < innerWidth;
  }
  const readable = el => el.offsetWidth > 1 && el.offsetHeight > 1;
  const heading = first(root,'h1',readable) || first(shell,'h1',readable) || first(document,'h1',readable);
  const lead = first(root,'p.lead,p.lede,p.tool-intro,p.r-lead,p.r-intro,p.g-lead,p.lf-lede,p.records-intro',readable)
    || first(root,'p',el => readable(el)
      && !/(?:^|[ -])(?:eyebrow|kicker|meta|reader-links|breadcrumbs?|byline|caption)(?: |$)/.test(el.className)
      && !el.closest('nav,aside,footer,table,form,dialog')
      && (!heading || heading.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING));
  function measure(el, inner=false) {
    if(!el) return null;
    const r = el.getBoundingClientRect(), css = getComputedStyle(el);
    // One shell uses margins around main, the other uses padding within main.
    // Compare the two text areas independently from their enclosing boxes.
    const inset = side => inner ? (parseFloat(css['padding'+side])||0)+(parseFloat(css['border'+side+'Width'])||0) : 0;
    const left=inset('Left'), top=inset('Top');
    return {x:Math.round(r.x+left),y:Math.round(r.y+top),
      width:Math.round(r.width-left-inset('Right')),height:Math.round(r.height-top-inset('Bottom')),
      size:parseFloat(css.fontSize),weight:parseInt(css.fontWeight),line:parseFloat(css.lineHeight)||null,
      font:css.fontFamily.split(',')[0].replace(/["']/g,''),color:css.color,background:css.backgroundColor};
  }
  const visible = tag => [...root.querySelectorAll(tag)].filter(shown).length;
  return {
    overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),
    rail:measure(first(document,'.g-rail,.site-sidebar',onCanvas)),
    header:measure(first(document,'.g-bar,.site-header')),
    main:measure(shell),content:measure(root,true),
    panel:selector ? measure(first(document,selector)) : null,
    lead:measure(lead),heading:measure(heading),section:measure(first(root,'h2',readable)),
    counts:Object.fromEntries(['input','textarea','select','button','details','table','canvas','svg','iframe','dialog']
      .map(tag=>[tag,visible(tag)]))
  };
}"""


def capture_name(section, width, side):
    """Stable across runs, including when a group is added during a resumed comparison."""
    token = sha256(section.encode()).hexdigest()[:16]
    return f"{token}-{width}-{side}.jpg"


def profile_panel(page, focus):
    """Wait for the interactive panel rather than measuring a collapsed anchor."""
    # Public anchors can point to headings above the interactive panels.
    # Compare the open content while retaining those anchors.
    selector = {"events": "#timeline > .section-details[open]",
                "updates": ".profile-update-disclosure[open] .edition-columns",
                "research": "#research-findings",
                "sources": "#sources > .profile-register[open]"}.get(focus, "#" + focus)
    ready = "[data-notebook-body] input" if focus == "source-notebook" else selector
    page.locator(ready).first.wait_for(state="attached", timeout=8000)
    return selector


def capture_view(page, screenshots, section, width, side):
    """Atomically replace one viewport. Never follow an existing capture symlink."""
    filename = capture_name(section, width, side)
    image = page.screenshot(type="jpeg", quality=87, animations="disabled", timeout=10000)
    with NamedTemporaryFile(dir=screenshots, delete=False) as temp:
        temp.write(image)
    Path(temp.name).replace(screenshots / filename)
    return filename


def differences(reference, reader):
    """Flag layout and type changes for review without treating content lengths as errors."""
    result = {}
    for area in ("rail", "header", "main", "content", "heading", "lead", "section", "panel"):
        left, right = reference.get(area), reader.get(area)
        if left is None or right is None:
            if left != right:
                result[area] = ["visibility"]
            continue
        changes = [key for key in ("x", "y", "width", "size", "weight", "line", "font", "color", "background")
                   if left.get(key) != right.get(key)]
        if changes:
            result[area] = changes
    return result


def comparison_suite(owner, paths, resume=False, screenshots=None):
    """Use the same context and working tab for every comparison and width."""
    reference, site, output = (Path(p).resolve() for p in paths)
    if not all((root / "index.html").is_file() for root in (reference, site)):
        raise ValueError("Each built reader needs an index.html")
    if any(output.is_relative_to(root) for root in (reference, site)):
        raise ValueError("Save the comparison outside the public builds")
    if screenshots is not None:
        screenshots = Path(screenshots).resolve()
        if screenshots == output or any(screenshots.is_relative_to(root) for root in (reference, site)):
            raise ValueError("Save viewport pairs outside both public readers and separate from the report")
        screenshots.mkdir(mode=0o700, parents=True, exist_ok=True)
    report = json.loads(output.read_text()) if resume and output.is_file() else {}
    pairs = list(sample_pairs(reference, site))
    report = {key: report[key] for key, _, _ in pairs if key in report}
    if not pairs:
        raise ValueError("No public reader pages matched")

    class PagePair(unittest.TestCase):
        def __init__(self, section, names, size):
            super().__init__()
            self.section, self.names, self.size = section, names, size

        def id(self):
            return f"test_rendered_reader.{self.section}.{self.size[0]}"

        def __str__(self):
            return self.id()

        @classmethod
        def setUpClass(cls):
            # unittest skips its class cleanup when interrupted between
            # navigations. The owner also closes the stack on that path.
            servers = cls.enterClassContext(ExitStack())
            owner.services.callback(servers.close)
            cls.hosts = [servers.enter_context(local_reader(root)) for root in (reference, site)]

            def serve(route):
                target = urlsplit(route.request.url)
                if target.scheme == "http" and target.netloc in cls.hosts and route.request.method == "GET":
                    route.continue_(headers={**route.request.headers, "X-Reader-Check": "1"})
                else:
                    route.abort()

            browser = owner.start().chromium.launch(headless=True)
            cls.addClassCleanup(browser.close)
            # This tab measures layout only. Avoid parsing the accessibility
            # library in every reference page and frame. The functional
            # browser fixtures still run their normal axe audits.
            context = browser.new_context(reduced_motion="reduce", service_workers="block", accept_downloads=False,
                                          preload_axe=False)
            context.route("**/*", serve)
            context.route_web_socket("**/*", lambda socket: socket.close())
            cls.page = context.new_page()

        def runTest(self):
            width, height = self.size
            page = self.page
            page.set_viewport_size({"width": width, "height": height})
            result = {}
            for side, host, name in zip(SIDES, self.hosts, self.names):
                focus = PROFILE_FOCUS.get(self.section)
                host_page = fragment_owner(reference, name) if focus and side == "reference" else None
                parent, inline = host_page or (None, False)
                url = page_url(host, parent or name)
                if focus and side == "reader":
                    url += "#" + focus
                # Some reference tables contain several megabytes of unpaged
                # markup. Keep the normal reader navigation budget unchanged.
                size = (reference / (parent or name)).stat().st_size if side == "reference" else 0
                if size > 2 * 1024 * 1024:
                    # Separate the local response from the cost of laying out
                    # the largest tables. Never reload or open a second tab.
                    response = page.goto(url, wait_until="commit", timeout=15000)
                    owner.snapshot("loading large reference table")
                    page.wait_for_load_state("load", timeout=90000)
                    owner.snapshot("loaded reference table")
                else:
                    response = page.goto(url, wait_until="load", timeout=45000 if size > 512 * 1024 else 15000)
                self.assertTrue(response and response.ok, "Local page did not load")
                # A legacy entry can finish loading before its meta refresh
                # replaces the document. Wait on the destination, in the same
                # tab, before measuring fonts or collecting a screenshot.
                page.wait_for_function("""() => document.readyState === 'complete'
                    && !document.querySelector('meta[http-equiv="refresh" i]')""", timeout=10000)
                self.assertEqual(urlsplit(page.url).netloc, host, "Reader left its local origin")
                if side == "reference" and self.section == "onetree/":
                    # This atlas unpacks its model in a worker after load.
                    # A blank canvas with placeholder counts is not a view.
                    page.wait_for_function("""() => {
                      const total=document.getElementById('branch-total');
                      return !total || /[0-9]/.test(total.textContent);
                    }""", timeout=12000)
                if focus:
                    if inline:
                        selector = "#research"
                    elif parent:
                        selector = f'details[data-r-fragment="/{name}"]'
                        page.locator(selector).first.evaluate("""el => {
                            for (let item=el;item;item=item.parentElement) if (item.matches('details')) item.open=true;
                        }""")
                        page.locator(selector + '[data-r-loaded="yes"]').first.wait_for(state="attached", timeout=8000)
                    elif side == "reference":
                        selector = "details"
                        page.locator(selector).first.evaluate("el => {el.open = true}")
                    else:
                        selector = profile_panel(page, focus)
                    page.locator(selector).first.evaluate("el => el.scrollIntoView({block: 'start'})")
                result[side] = page.evaluate(MEASURE, selector) if focus else page.evaluate(MEASURE)
                if focus:
                    result[side]["scope"] = "profile" if parent or side == "reader" else "detached fragment"
                if screenshots is not None:
                    result[side]["viewport"] = capture_view(page, screenshots, self.section, width, side)
            result["differences"] = differences(result["reference"], result["reader"])
            report.setdefault(self.section, {})[str(width)] = result
            output.parent.mkdir(parents=True, exist_ok=True)
            pending = output.with_suffix(output.suffix + ".tmp")
            pending.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
            pending.replace(output)
            # Both widths have used the same tab. Release detached DOMs,
            # especially the reference's large table and search indexes.
            if self.size == SIZES[-1]:
                page.request_gc()
            self.assertLessEqual(result["reader"]["overflow"], 1, "Reader has horizontal page overflow")

    return unittest.TestSuite(PagePair(section, (left, right), size)
                              for section, left, right in pairs for size in SIZES)

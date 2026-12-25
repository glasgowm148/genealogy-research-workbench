"""Compare built public pages in the single browser owned by browser_check.py.

The report contains layout measurements and counts. It never contains HTML,
screenshots, record identifiers or project-specific paths.
"""
from __future__ import annotations

import json
from pathlib import Path
import unittest
from urllib.parse import quote, unquote, urlsplit

from tools.compare_reader import ENTRY_POINTS, LEGACY, TEMPLATES, classify, documents

SIZES = ((1440, 960), (390, 844))
ORIGINS = ("reference.invalid", "reader.invalid")


# Both public builds are static. Never relay analytics, font, image or API
# requests to the network or follow a symlink outside the selected build.
def local_file(roots: dict[str, Path], url: str) -> Path | None:
    address = urlsplit(url)
    if address.scheme != "https" or address.netloc not in roots:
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


def sample_pairs(reference: Path, site: Path):
    """One deterministic example per known route or data-dependent template."""
    allowed = {*ENTRY_POINTS.values(), *LEGACY.values(), *(pattern for _, _, pattern in TEMPLATES),
               "index.html", "timeline.html"}
    entries = json.loads((site / "data/entry-points.json").read_text(encoding="utf-8"))
    samples = {}
    for path in documents(reference):
        name = path.relative_to(reference).as_posix()
        section, target = classify(name, entries)
        if target not in allowed or name >= samples.get(section, ("\U0010ffff",))[0]:
            continue
        samples[section] = (name, target)
    for section, (name, target) in sorted(samples.items()):
        candidates = (p for p in site.glob(target) if p.is_file() and not p.is_symlink()
                      and p.resolve().is_relative_to(site.resolve()))
        path = min(candidates, default=None)
        if path:
            yield section, name, path.relative_to(site).as_posix()


def page_url(host: str, name: str) -> str:
    if name == "index.html" or name.endswith("/index.html"):
        name = name.removesuffix("index.html")
    return "https://" + host + "/" + quote(name)


MEASURE = """async () => {
  await Promise.race([document.fonts.ready, new Promise(resolve=>setTimeout(resolve,2000))]);
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  const root = document.querySelector('#g-page,#main-content,main') || document.body;
  const shown = el => el && !!el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  const first = (scope,selector) => [...scope.querySelectorAll(selector)].find(shown);
  function measure(el) {
    if(!el) return null;
    const r = el.getBoundingClientRect(), css = getComputedStyle(el);
    return {x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height),
      size:parseFloat(css.fontSize),weight:parseInt(css.fontWeight),color:css.color,background:css.backgroundColor};
  }
  const visible = tag => [...root.querySelectorAll(tag)].filter(shown).length;
  return {
    overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),
    rail:measure(first(document,'.g-rail,.site-sidebar')),
    header:measure(first(document,'.g-bar,.site-header')),
    main:measure(root),heading:measure(first(root,'h1')),section:measure(first(root,'h2')),
    counts:Object.fromEntries(['input','textarea','select','button','details','table','canvas','svg','iframe','dialog']
      .map(tag=>[tag,visible(tag)]))
  };
}"""


def comparison_suite(owner, paths, resume=False):
    """Use the same context and working tab for every comparison and width."""
    reference, site, output = (Path(p).resolve() for p in paths)
    if not all((root / "index.html").is_file() for root in (reference, site)):
        raise ValueError("Each built reader needs an index.html")
    if any(output.is_relative_to(root) for root in (reference, site)):
        raise ValueError("Save the comparison outside the public builds")
    roots = dict(zip(ORIGINS, (reference, site)))
    report = json.loads(output.read_text()) if resume and output.is_file() else {}
    pairs = list(sample_pairs(reference, site))
    if not pairs:
        raise ValueError("No public reader pages matched")

    def serve(route):
        path = local_file(roots, route.request.url)
        if path is None or route.request.method != "GET":
            route.abort()
        else:
            route.fulfill(path=str(path))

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
            browser = owner.start().chromium.launch(headless=True)
            cls.addClassCleanup(browser.close)
            context = browser.new_context(reduced_motion="reduce", service_workers="block", accept_downloads=False)
            context.route("**/*", serve)
            context.route_web_socket("**/*", lambda socket: socket.close())
            cls.page = context.new_page()

        def runTest(self):
            width, height = self.size
            page = self.page
            page.set_viewport_size({"width": width, "height": height})
            result = {}
            for host, name in zip(ORIGINS, self.names):
                response = page.goto(page_url(host, name), wait_until="load")
                self.assertTrue(response and response.ok, "Local page did not load")
                self.assertEqual(urlsplit(page.url).netloc, host, "Reader left its local origin")
                result[host.split(".")[0]] = page.evaluate(MEASURE)
            report.setdefault(self.section, {})[str(width)] = result
            output.parent.mkdir(parents=True, exist_ok=True)
            pending = output.with_suffix(output.suffix + ".tmp")
            pending.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
            pending.replace(output)
            self.assertLessEqual(result["reader"]["overflow"], 1, "Reader has horizontal page overflow")

    return unittest.TestSuite(PagePair(section, (left, right), size)
                              for section, left, right in pairs for size in SIZES)

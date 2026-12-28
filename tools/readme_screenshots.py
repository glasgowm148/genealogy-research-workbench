#!/usr/bin/env python3
"""Capture the 46-person fictional demo and the upload wizard in one local tab.

    python -m pip install -e '.[browser,docs]'
    python -m playwright install chromium
    python tools/readme_screenshots.py              # all images
    python tools/readme_screenshots.py people tree  # selected pages
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from functools import partial
import http.server
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from genealogy.server import UploadServer
from tools.browser_check import BrowserOwner
from tools.build_demo import DEMO, build_demo

IMAGES = ROOT / "docs" / "images"
WIDTH, HEIGHT = 1440, 1000
SHOTS = {
    "overview": "index.html", "people": "catalogue.html", "tree": "tree.html?person=person%3A05",
    "dossier": "", "research": "research.html", "study": "", "findings": "findings.html",
    "branches": "branches.html", "places": "places.html", "evidence": "evidence.html",
    "records": "records.html", "statistics": "statistics.html", "about-data": "about-data.html",
}
UPLOAD = {"upload", "upload-result"}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def running(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join(timeout=5)


def demo_pages(root):
    build_demo(root)
    people = json.loads((root / "data/people-index.json").read_text(encoding="utf-8"))
    iona = next(p["html_url"] for p in people if p["id"] == "person:iona")
    study = next(p for p in sorted((root / "studies").glob("s-*.html")) if 'id="county-study"' in p.read_text(encoding="utf-8"))
    return {**SHOTS, "dossier": iona, "study": study.relative_to(root).as_posix()}


def save(page, target):
    from PIL import Image

    page.evaluate("document.fonts.ready.then(() => true)")
    if page.evaluate("document.documentElement.scrollWidth") > WIDTH + 1:
        raise ValueError(f"Page overflows the screenshot for {target.stem}")
    with Image.open(io.BytesIO(page.screenshot(type="png", animations="disabled", timeout=15000))) as image:
        image.convert("RGB").save(target, "WEBP", quality=85, method=6)
    print(f"Captured {target.stem}", flush=True)


def capture(owner, wanted, destination=IMAGES):
    """Only the disposable fictional project can supply documentation captures."""
    with tempfile.TemporaryDirectory(prefix="alderwick-pictures-") as temporary, ExitStack() as stack:
        work = Path(temporary)
        pages, origins = {}, set()
        if wanted.intersection(SHOTS):
            site = work / "site"
            paths = demo_pages(site)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
            base = stack.enter_context(running(server))
            origins.add(urlsplit(base).netloc)
            pages = {name: base + path for name, path in paths.items() if name in wanted}
        if wanted & UPLOAD:
            upload = stack.enter_context(running(UploadServer(work / "workspace", 0)))
            origins.add(urlsplit(upload).netloc)
        browser = owner.start().chromium.launch(headless=True)
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, preload_axe=False,
                                reduced_motion="reduce", service_workers="block", accept_downloads=False)
        stack.callback(page.close)
        page.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).netloc in origins else route.abort())
        page.route_web_socket("**/*", lambda socket: socket.close())
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        try:
            for name, url in pages.items():
                response = page.goto(url, wait_until="networkidle")
                if not response or not response.ok:
                    raise ValueError(f"Could not load {name}")
                if name == "people":
                    page.locator("details.filter-group > summary", has_text="Places").first.click()
                if name == "tree":
                    if not page.locator("[data-tree-view=hourglass]:visible").count():
                        page.get_by_role("button", name="More tree views and tools").click()
                    page.locator("[data-tree-view=hourglass]:visible").first.click()
                    page.locator("[data-hourglass] .tree-node").first.wait_for()
                save(page, work / f"{name}.webp")
            if wanted & UPLOAD:
                page.goto(upload, wait_until="networkidle")
                if "upload" in wanted:
                    save(page, work / "upload.webp")
                if "upload-result" in wanted:
                    page.set_input_files("#file", str(DEMO / "input" / "family.ged"))
                    page.fill("#name", "The Alderwick family (fictional)")
                    page.check("#review")
                    page.click("#submit")
                    page.locator("#result a").first.wait_for(timeout=60000)
                    page.locator("#result").scroll_into_view_if_needed()
                    save(page, work / "upload-result.webp")
            if errors:
                raise ValueError(errors[0])
        except BaseException:
            owner.snapshot("capture failed")
            raise
        destination.mkdir(parents=True, exist_ok=True)
        for name in sorted(wanted):
            shutil.copyfile(work / f"{name}.webp", destination / f"{name}.webp")


def main(argv: list[str]) -> int:
    wanted = set(argv) or set(SHOTS) | UPLOAD
    unknown = wanted - set(SHOTS) - UPLOAD
    if unknown:
        print("Unknown image: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 2
    from playwright.sync_api import sync_playwright

    owner = BrowserOwner(sync_playwright)
    owner.snapshot("before launch")
    try:
        capture(owner, wanted)
    finally:
        owner.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

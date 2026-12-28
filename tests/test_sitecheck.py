"""The static-site link checker on a fixture site and the fictional demo."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from genealogy.case import CaseStore
from genealogy.cli import main
from genealogy.config import ProjectConfig
from genealogy.site import build_site
from genealogy.sitecheck import LinkCheckOptions, check_site, pairs_of, ratchet, resolve

ROOT = Path(__file__).resolve().parents[1]


class LinkCheckTests(unittest.TestCase):
    def test_local_jumps_include_the_current_page_and_respect_browser_fragments(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()) as output:
            root = Path(directory)
            (root / "index.html").write_text(
                '<a href="#a%26b">valid</a><h2 id="a&amp;b">Names</h2>'
                '<a href="#top">Top</a><a href="#view=names&amp;id=1">View</a>'
                '<a href="#:~:text=Names">Text</a><a href="#gone">Section</a>'
                '<a href="index.html#other">Section</a>')
            self.assertEqual([], check_site(root)["missing_anchors"])
            checked = check_site(root, LinkCheckOptions(same_page=True))
            self.assertEqual(3, checked["anchor_references"])
            self.assertEqual(["gone", "other"], [r["anchor"] for r in checked["missing_anchors"]])
            self.assertEqual(main(["--project", str(ROOT / "examples/demo"), "check-links",
                                   str(root), "--same-page"]), 1)
            self.assertIn("2 missing anchors", output.getvalue())

    def test_forward_and_backward_links_keep_order_and_optional_generated_reachability(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "generated").mkdir()
            (root / "a.html").write_text('<h1 id="ok">A</h1><a href="z.html#last">Z</a>'
                                         '<a href="generated/b.html#first">B</a>')
            (root / "generated/b.html").write_text('<a href="../a.html#ok">A</a><a href="c.html#ok">C</a>')
            (root / "generated/c.html").write_text('<p id="ok">C</p>')
            (root / "generated/unused.html").write_text('<a href="wrong.html">Unlinked</a>')
            (root / "z.html").write_text('<a href="a.html#other">A</a>')
            for generated in ((), ("generated/",)):
                result = check_site(root, LinkCheckOptions(generated_prefixes=generated))
                self.assertEqual([e["anchor"] for e in result["missing_anchors"]], ["last", "first", "other"])
                self.assertEqual(result["anchor_references"], 5)
                self.assertEqual(result["unreferenced_generated_pages"], ["generated/unused.html"] if generated else [])
                self.assertEqual(len(result["broken"]), 0 if generated else 1)

    def test_resolution_baseline_and_anchors(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "dir").mkdir()
            (root / "dir" / "index.html").write_text('<p id="here">x</p>')
            (root / "page.html").write_text('<h1 id="top">x</h1>')
            (root / "index.html").write_text(
                '<a href="dir/">ok</a><a href="/dir">ok</a><a href="page.html#top">ok</a><a href="page.html#gone">anchor</a>'
                '<a href="missing.html">broken</a><a href="/page">fallback</a><a href="https://other.invalid/x">external</a>'
                '<img srcset="dir/index.html 1x, nope.png 2x"><script>var a = "<a href=nowhere.html>"</script><!-- <a href="old.html"> -->')
            result = check_site(root)
            self.assertEqual({(row["target"], row["how"]) for row in result["broken"]},
                             {("/missing.html", "missing"), ("/page", "html-fallback"), ("/nope.png", "missing")})
            self.assertEqual([row["anchor"] for row in result["missing_anchors"]], ["gone"])
            current = pairs_of(result["broken"])
            new, fixed = ratchet(current, {("index.html", "/missing.html"), ("index.html", "/old.html")})
            self.assertEqual(new, [("index.html", "/nope.png"), ("index.html", "/page")])
            self.assertEqual(fixed, [("index.html", "/old.html")])
            self.assertEqual(resolve("//elsewhere.invalid/x", frozenset()), (None, "outside-site"))
            absolute = check_site(root, LinkCheckOptions(host="example.invalid"))
            self.assertEqual(len(absolute["broken"]), 3)

    def test_cli_on_the_fictional_demo_and_baseline_update(self):
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()) as output:
            site = Path(temporary) / "site"
            config = ProjectConfig.load(ROOT / "examples/demo/genealogy.toml")
            build_site(CaseStore(ROOT / "examples/demo/cases").load(config.default_case), config, site)
            self.assertEqual(main(["--project", str(ROOT / "examples/demo"), "check-links", str(site)]), 0)
            (site / "index.html").write_text((site / "index.html").read_text() + '<a href="lost.html">x</a>')
            baseline = Path(temporary) / "baseline.json"
            self.assertEqual(main(["--project", str(ROOT / "examples/demo"), "check-links", str(site), "--baseline", str(baseline)]), 1)
            self.assertEqual(main(["--project", str(ROOT / "examples/demo"), "check-links", str(site), "--baseline", str(baseline), "--update-baseline"]), 0)
            self.assertEqual(json.loads(baseline.read_text())["count"], 1)
            self.assertEqual(main(["--project", str(ROOT / "examples/demo"), "check-links", str(site), "--baseline", str(baseline)]), 0)
        self.assertIn("0 broken links", output.getvalue())


    def test_cli_exit_status_and_baseline_update(self):
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()) as output:
            site = Path(temporary) / "site"
            site.mkdir()
            (site / "index.html").write_text('<a href="index.html">home</a>')
            project = ROOT / "examples/demo"
            self.assertEqual(main(["--project", str(project), "check-links", str(site)]), 0)
            (site / "index.html").write_text('<a href="lost.html">x</a>')
            baseline = Path(temporary) / "baseline.json"
            self.assertEqual(main(["--project", str(project), "check-links", str(site), "--baseline", str(baseline)]), 1)
            self.assertEqual(main(["--project", str(project), "check-links", str(site), "--baseline", str(baseline), "--update-baseline"]), 0)
            self.assertEqual(json.loads(baseline.read_text())["count"], 1)
            self.assertEqual(main(["--project", str(project), "check-links", str(site), "--baseline", str(baseline)]), 0)
        self.assertIn("1 broken links", output.getvalue())


if __name__ == "__main__":
    unittest.main()

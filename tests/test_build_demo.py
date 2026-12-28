"""The extended fictional example publishes only the reviewed newspaper image."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools.build_demo import DEMO, HOSTED_URL, NOTICE, archive_demo, build_demo
from tools.reader_contract import CONTRACT, examples, load


class DemoTests(unittest.TestCase):
    def test_changed_image_cannot_be_approved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            substitute = root / "fennwick-gazette.png"
            substitute.write_bytes(b"unreviewed")
            with patch("tools.build_demo.NOTICE_IMAGE", substitute):
                with self.assertRaisesRegex(ValueError, "image has changed"):
                    build_demo(root / "site")
            self.assertFalse((root / "site").exists())

    def test_public_copy_connects_reading_catalogue_and_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "site"
            _, result = build_demo(root)
            index = json.loads((root / "data/people-index.json").read_text())
            script = (root / "data/site-data.js").read_text()
            rows = json.loads(script.removeprefix("window.GENEALOGY_SITE_DATA=").removesuffix(";\n"))["people"]
            otis = next(row for row in rows if row["id"] == "person:otis")
            self.assertTrue(otis["external_id"].startswith("Harrow-"))
            proposal, = json.loads((root / "data/profile-suggestions.json").read_text())["people"]
            draft = proposal["draft_wikitext"]
            self.assertIn("Name · Iona Harrow", proposal["minimum_fields"])
            self.assertIn('two plates<ref name="note1">', draft)
            self.assertIn("entry 16", draft)
            self.assertIn("names Iona Harrow as the engraver", draft)
            self.assertNotRegex(draft, r"cite:|person:|\[\[|Keep the proposed father|Only indexed names")
            def dossier(pid):
                path = next(row["json_url"] for row in index if row["id"] == pid)
                return json.loads((root / path).read_text())

            iona, ren = dossier("person:iona"), dossier("person:ren")
            given = iona["potential_parentage"]["candidates"][0]
            lead = ren["potential_parentage"]["candidates"][0]
            self.assertEqual((78, None), (given["recorded_estimate"], given["score"]))
            self.assertIsNone(lead["recorded_estimate"])
            self.assertGreater(lead["score"], 0)
            self.assertEqual("person:ren2", ren["similar_people"][0]["id"])
            self.assertEqual([], ren["relationships"]["parents"])
            self.assertEqual(2, len(iona["presentation"]["record_associations"]))
            self.assertIsNone(iona["wikitree_url"])
            baseline = load(CONTRACT)
            self.assertGreaterEqual(len(list(examples(root, baseline))), 102)
            history = (root / "data/progress-history.json").read_bytes()
            snapshots = json.loads(history)["snapshots"]
            self.assertEqual(["2026-10-30", "2026-10-31"], [s["date"] for s in snapshots])
            calendar = json.loads((root / "data/cohorts.js").read_text().split("=", 1)[1].rstrip(";\n"))
            self.assertEqual(78, calendar["findings"][0][6]["0"]["after_estimate"])
            before, after = snapshots
            self.assertEqual(before["people"], after["people"])
            self.assertEqual(before["assessed_parent_links"] + 1, after["assessed_parent_links"])
            self.assertEqual(before["with_assessed_parent"] + 1, after["with_assessed_parent"])
            self.assertIn('href="https://example.invalid/family/index.html"', (root / "index.html").read_text())
            self.assertFalse((root / ".nojekyll").exists())
            image = "images/Fennwick-Gazette-1822-05-18.png"
            self.assertEqual((root / image).read_bytes(), (DEMO / "input/fennwick-gazette.png").read_bytes())
            archive = root.parent / "alderwick.zip"
            (root / "local.txt").write_text("Unrelated working file")
            archive_demo(root, result, archive)
            with zipfile.ZipFile(archive) as package:
                self.assertIsNone(package.testzip())
                self.assertIn(b"https://example.invalid/family/index.html", package.read("alderwick/index.html"))
                self.assertEqual({"alderwick/" + path for path in result["files"] if not path.startswith(".")},
                                 set(package.namelist()))
                self.assertEqual((root / image).read_bytes(), package.read("alderwick/" + image))
            with self.assertRaises(FileExistsError):
                archive_demo(root, result, archive)
            with self.assertRaises(ValueError):
                archive_demo(root, result, root / "archive.zip")
            build_demo(root, hosted=True)
            self.assertTrue((root / ".nojekyll").is_file())
            self.assertIn(f'href="{HOSTED_URL}index.html"', (root / "index.html").read_text())
            self.assertIn(f"{HOSTED_URL}catalogue.html", (root / "sitemap.xml").read_text())
            self.assertIn(f"{HOSTED_URL}findings.xml", (root / "findings.xml").read_text())
            self.assertEqual(history, (root / "data/progress-history.json").read_bytes())
            plate_study = next(html for p in (root / "studies").glob("s-*.html")
                               if 'Who engraved the plates?' in (html := p.read_text()))
            self.assertIn('<th scope="col">Who collected the fee?</th>', plate_study)
            self.assertIn('18 May 1822 · Advertisement</a></td>', plate_study)
            self.assertIn('<td>Unstated</td>', plate_study)
            county = next(p.read_text() for p in (root / "studies").glob("s-*.html")
                          if 'id="county-study"' in p.read_text())
            self.assertIn('id="study-ladder"', county)
            self.assertIn('<path data-boundary=', county)
            self.assertIn('Thimble Cross, Fableland · 4 profiles', county)
            self.assertIn('Fictional district drawn for the Alderwick example.', county)
            district = next(p.read_text() for p in (root / "places").glob("pl-*.html")
                            if 'class="place-boundary"' in p.read_text())
            self.assertIn('Fictional district drawn for the Alderwick example.', district)
            self.assertIn('data-level="probable"', county)
            self.assertIn('id="research-gap-1"', county)
            self.assertIn("Check the Thimble Cross household register for 1822.", county)
            self.assertIn("Have a record for this question?", county)
            self.assertFalse(list(root.rglob("fennwick-gazette.svg")))
            profiles = []
            for script in (root / "data/notebooks").glob("p-*.js"):
                rows = json.loads(script.read_text(encoding="utf-8").split("=", 1)[1].strip().removesuffix(";"))
                if any(path == image for row in rows for path, _ in row.get("copies", [])):
                    profiles.append(rows)
            self.assertEqual(len(profiles), 1)
            notice, payment = profiles[0]
            reading = root / "data/readings" / f"{notice['passage']}.json"
            self.assertEqual(json.loads(reading.read_text(encoding="utf-8"))["citation"]["transcription"], NOTICE)
            self.assertIn("engraved plates", payment["title"])
            profile = next(p.read_text() for p in (root / "people").glob("p-*.html")
                           if 'data-person-id="person:iona"' in p.read_text())
            register = profile.split('id="source-register"', 1)[1].split("</ol>", 1)[0]
            self.assertEqual(1, register.count("Chronology · Occupation"))
            self.assertIn("Evidence · Occupation", register)
            self.assertIn("Read transcription", register)
            self.assertIn("Open published copy", register)
            self.assertIn("Finding · Iona was paid", register)
            finding, = notice["findings"]
            self.assertIn(finding, payment["findings"])
            self.assertIn("Iona was paid", finding[1])
            link, anchor = finding[0].split("#")
            self.assertIn(f'id="{anchor}"', (root / link).read_text(encoding="utf-8"))
            self.assertFalse(any("father" in label for _, label in notice["findings"]))
            cover = (root / "transcriptions.html").read_text(encoding="utf-8").split('<figure class="reading-cover">')[1].split("</figure>")[0]
            self.assertIn(image, cover)
            self.assertIn("New Views of the East Quay", cover)
            self.assertIn("18 May 1822", cover)
            for path in (notice["reading"], notice["url"], "collections/copies.html", "transcriptions.html"):
                with self.subTest(page=path):
                    self.assertIn(image, (root / path).read_text(encoding="utf-8"))

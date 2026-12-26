"""Studies, dated findings, branches, place precision and prose markup."""
from __future__ import annotations

from html import unescape
from pathlib import Path
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

from genealogy.case import ResearchCase, validate_case
from genealogy.config import ProjectConfig
from genealogy.markup import references, render
from genealogy.models import (AccessLevel as A, Event, Finding, LivingStatus as L, Name, Person, Place, Relationship,
                              ResearchQuestion, Study)
from genealogy.site import build_site
from genealogy.sitecheck import check_site

def resolver(rid):
    return ("people/ada.html", "Ada Fable") if rid == "ada" else None


class MarkupTests(unittest.TestCase):
    def test_heading_links_and_repeatable_notes_are_local_to_the_study_section(self):
        source = ("[Jump](#First_entry) [missing](#nonexistent)\n\n# First *entry*\n\n"
                  "One[^book] and two[^book].\n\n# First entry\n\n"
                  "| Name | Source |\n|---|---|\n| Ada | [^book] |\n\n"
                  "[^book]: Read [[ada]] & [[hidden-id]] <script>\n"
                  "[^second]: [jump](#first-entry-2)")
        body = render(source, resolver, scope="study-body")
        self.assertIn('id="study-body-section-first-entry"', body)
        self.assertIn('href="#study-body-section-first-entry-2"', body)
        self.assertNotIn('href="#nonexistent"', body)
        self.assertEqual(3, body.count('href="#study-body-note-1"'))
        self.assertEqual(1, body.count('id="study-body-note-1"'))
        self.assertIn('<a href="people/ada.html">Ada Fable</a>', body)
        self.assertIn('&lt;script&gt;', body)
        self.assertNotIn("hidden-id", body)
        page = body + render(source, resolver, scope="study-why")
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(set(re.findall(r'href="#([^"]+)"', page)) <= set(ids))

    def test_ids_use_the_rendered_heading_and_unresolved_notes_remain_text(self):
        source = "# [[hidden-id]] and [[ada]]\n\n[^absent] and `[^code]`\n\n[^code]: Note"
        html = render(source, resolver, scope="study-body")
        self.assertIn('id="study-body-section-withheld-record-and-ada-fable"', html)
        self.assertNotIn('hidden-id', html)
        self.assertIn('[^absent]', html)
        self.assertIn('<code>[^code]</code>', html)
        self.assertNotIn('<sup', html)

    def test_subset_renders_and_escapes(self):
        html = render("## Heading <b>\n\nA *small* **bold** `x<y` [site](https://example.invalid/a?b=1&c=2) "
                      "[bad](javascript:alert(1)) [[ada]] [[ada|her]] [[secret-id]] [[secret-id|a cousin]]\n\n"
                      "- one\n- two\n\n1. first\n\n> quoted <script>", resolver)
        self.assertIn("<h3>Heading &lt;b&gt;</h3>", html)
        self.assertIn("<em>small</em>", html)
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<code>x&lt;y</code>", html)
        self.assertIn('<a href="https://example.invalid/a?b=1&amp;c=2" rel="noreferrer">site</a>', html)
        self.assertNotIn('href="javascript', html)
        self.assertIn('<a href="people/ada.html">Ada Fable</a>', html)
        self.assertIn('<a href="people/ada.html">her</a>', html)
        self.assertNotIn("secret-id", html)
        self.assertIn("withheld record", html)
        self.assertIn("a cousin", html)
        self.assertIn("<ul><li>one</li><li>two</li></ul><ol><li>first</li></ol>", html)
        self.assertIn("<blockquote><p>quoted &lt;script&gt;</p></blockquote>", html)
        self.assertEqual(references("[[a]] and [[b|label]]"), ["a", "b"])


def research_case():
    case = ResearchCase("fictional-study", "Fictional study")
    for record in [
        Person("ada", names=[Name("Ada Fable", surname="Fable")], living=L.DECEASED, event_ids=["ada-b"], sensitivity=A.PUBLIC),
        Event("ada-b", "birth", date="1801", place_id="parish", participant_ids=["ada"], sensitivity=A.PUBLIC),
        Person("rowan", names=[Name("Rowan Fable", surname="Fable")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Person("pip", names=[Name("Pip Vale", surname="Vale")], living=L.DECEASED, sensitivity=A.PUBLIC),
        Person("secret", names=[Name("SECRET LIVING")], living=L.LIVING, sensitivity=A.PUBLIC),
        Relationship("r1", "rowan", "ada", "parent", sensitivity=A.PUBLIC),
        Place("parish", "Invented Parish", latitude=55.0, longitude=-4.0, precision="parish", sensitivity=A.PUBLIC),
        ResearchQuestion("q1", "Who were Ada's parents?", related_ids=["ada"], sensitivity=A.PUBLIC),
        Finding("f-old", "Ada was baptised in the invented parish.", related_ids=["ada"], status="reviewed", recorded_on="2026-03-02", sensitivity=A.PUBLIC),
        Finding("f-new", "Rowan is Ada's son.", related_ids=["rowan", "ada"], recorded_on="2026-10-01", sensitivity=A.PUBLIC),
        Finding("f-undated", "An undated observation.", related_ids=["pip"], sensitivity=A.PUBLIC),
        Study("s-public", "The Fable household", summary="Why the Fables matter.", rationale="Because [[ada]] is the earliest.",
              body="## Records\n\n[[rowan|Her son]] appears later. See [[f-new]].", conclusion="Probably one household.",
              related_ids=["ada", "rowan", "parish", "q1", "f-old"], updated_on="2026-10-01", sensitivity=A.PUBLIC),
        Study("s-private-subject", "STUDY ABOUT A LIVING PERSON", related_ids=["secret"], sensitivity=A.PUBLIC),
        Study("s-private-prose", "STUDY NAMING A LIVING PERSON", body="Mentions [[secret]].", sensitivity=A.PUBLIC),
    ]:
        case.add(record)
    return case


class StudySiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.paths = build_site(research_case(), ProjectConfig(name="Fictional", raw={"site": {"base_url": "https://example.invalid/"}}), cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def text(self, name):
        return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", self.paths[name].read_text())))

    def test_study_pages_link_both_ways_and_withhold_private_studies(self):
        studies = [name for name in self.paths if name.startswith("studies/")]
        self.assertEqual(len(studies), 1)
        page = self.paths[studies[0]].read_text()
        self.assertIn("<h1>The Fable household</h1>", page)
        self.assertIn("Why this study", page)
        self.assertIn(">Her son</a>", page)
        self.assertIn("Current conclusion", page)
        self.assertIn("Who were Ada&#x27;s parents?", page)
        dossier = next(path for name, path in self.paths.items() if name.startswith("people/") and "<h1>Ada Fable</h1>" in path.read_text()).read_text()
        self.assertIn(f'href="../{studies[0]}"', dossier)
        everything = "\n".join(path.read_text() for path in self.root.rglob("*") if path.is_file())
        for secret in ("SECRET LIVING", "STUDY ABOUT A LIVING PERSON", "STUDY NAMING A LIVING PERSON", "s-private"):
            self.assertNotIn(secret, everything)
        self.assertIn("The Fable household", self.text("studies.html"))

    def test_findings_log_is_dated_newest_first_with_feed(self):
        log = self.text("findings.html")
        self.assertLess(log.index("October 2026"), log.index("March 2026"))
        self.assertLess(log.index("Rowan is Ada's son"), log.index("Ada was baptised"))
        self.assertGreater(log.index("Undated findings"), log.index("March 2026"))
        self.assertIn("Studies: The Fable household", log)
        feed = ET.fromstring(self.paths["findings.xml"].read_text())
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = feed.findall("a:entry", ns)
        self.assertEqual([e.find("a:updated", ns).text for e in entries], ["2026-10-01T00:00:00Z", "2026-03-02T00:00:00Z"])
        self.assertEqual(feed.find("a:updated", ns).text, "2026-10-01T00:00:00Z")
        self.assertTrue(feed.find("a:link[@rel='self']", ns).get("href").endswith("/findings.xml"))
        self.assertIn("Rowan is Ada's son", entries[0].find("a:summary", ns).text)

    def test_branches_precision_and_links(self):
        branches = self.text("branches.html")
        self.assertRegex(branches, r"Fable 2 1801–1801 Invented Parish Ada Fable")
        self.assertIn('catalogue.html?surname=Fable', self.paths["branches.html"].read_text())
        self.assertIn("Group of 2 people around Ada Fable 2 Fable", branches)
        self.assertIn("1 person has no public recorded relatives", branches)
        places = self.paths["places.html"].read_text()
        self.assertIn("located to parish level", places)
        self.assertIn('class="broad"', places)
        result = check_site(self.root)
        self.assertEqual(result["broken"], [])
        self.assertEqual(result["missing_anchors"], [])

    def test_validation_of_dates_precision_and_prose_references(self):
        case = ResearchCase("invalid", "Invalid")
        case.add(Finding("f", "Text", recorded_on="2026-13-01"))
        case.add(Place("p", "Somewhere", precision="nearby"))
        case.add(Study("s", "Study", body="See [[nobody]].", updated_on="soon"))
        errors = "\n".join(validate_case(case))
        self.assertIn("f.recorded_on must be an ISO date", errors)
        self.assertIn("p.precision must be one of", errors)
        self.assertIn("s.body refers to missing record [[nobody]]", errors)
        self.assertIn("s.updated_on must be an ISO date", errors)


    def test_no_chronology_under_two_dated_events(self):
        # Ada's birth is the study's only dated event; Rowan has none.
        page = self.paths[next(name for name in self.paths if name.startswith("studies/"))].read_text()
        self.assertNotIn("Chronology", page)
        # The study's located parish still gets its locator map.
        self.assertNotIn('<figure class="chronology"', page)
        self.assertEqual(1, page.count("<figure"))
        self.assertIn('<figure class="place-locator study-locator">', page)


def chronology_case(extra: int = 0):
    case = ResearchCase("fictional-chronology", "Fictional chronology")
    case.add(Place("parish", "Invented Parish", sensitivity=A.PUBLIC))
    case.add(Place("hidden-place", "SECRET-PLACE", sensitivity=A.PRIVATE))
    for pid, name, events in (
        ("ada", "Ada Fable", [("birth", "1801"), ("marriage", "12 MAR 1825"), ("census", None)]),
        ("rowan", "Rowan Fable", [("birth", "about 1830"), ("census", "1851"), ("death", "BEF 1890"), ("burial", "unknown")]),
        ("pip", "Pip Vale", [("residence", "")]),
    ):
        case.add(Person(pid, names=[Name(name, surname=name.split()[1])], living=L.DECEASED, sensitivity=A.PUBLIC))
        for n, (kind, date) in enumerate(events):
            case.add(Event(f"{pid}-{n}", kind, date=date, place_id="parish", participant_ids=[pid], sensitivity=A.PUBLIC))
    # Withheld: a private person's own event shared with Ada, and a private event of Ada's.
    # (A study linking a private record directly is withheld whole.)
    case.add(Person("hidden", names=[Name("SECRET-PERSON")], living=L.DECEASED, sensitivity=A.PRIVATE))
    case.add(Event("hidden-b", "baptism", date="1700", place_id="parish", description="SECRET-EVENT", participant_ids=["hidden", "ada"], sensitivity=A.PUBLIC))
    case.add(Event("ada-private", "census", date="1861", place_id="hidden-place", description="SECRET-EVENT", participant_ids=["ada"], sensitivity=A.PRIVATE))
    # A dated event linked to the study whose people are not in it.
    case.add(Event("fire", "fire", date="1842", place_id="parish", sensitivity=A.PUBLIC))
    related = ["rowan", "ada", "pip", "fire", "parish"]
    for n in range(extra):
        pid = f"p{n:04d}"
        case.add(Person(pid, names=[Name(f"Person {n:04d} Fable", surname="Fable")], living=L.DECEASED, sensitivity=A.PUBLIC))
        for kind, year in (("birth", 1810 + n % 60), ("census", 1841 + n % 60), ("census", 1851 + n % 60), ("death", 1880 + n % 60)):
            case.add(Event(f"{pid}-{kind}-{year}", kind, date=str(year), place_id="parish", participant_ids=[pid], sensitivity=A.PUBLIC))
        related.append(pid)
    case.add(Study("study", "The Fable chronology", related_ids=related, sensitivity=A.PUBLIC))
    return case


class ChronologyTests(unittest.TestCase):
    def build(self, extra=0):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        case = chronology_case(extra)
        self.assertEqual([], validate_case(case))
        paths = build_site(case, ProjectConfig(name="Fictional"), Path(temporary.name))
        return paths, paths[next(name for name in paths if name.startswith("studies/s-"))].read_text()

    def test_a_lane_per_person_with_markers_and_a_text_alternative(self):
        paths, page = self.build()
        start = page.index("<svg", page.index("<main"))  # after the shell's sidebar and search icons
        svg = page[start:page.index("</svg>", start)]
        # Ada and Rowan by their first dated event, then the linked fire; Pip has no dated event.
        self.assertEqual(3, svg.count('class="life"'))
        self.assertEqual(6, svg.count("<circle"))
        self.assertLess(svg.index(">Ada Fable<"), svg.index(">Rowan Fable<"))
        self.assertLess(svg.index(">Rowan Fable<"), svg.index(">Other linked events<"))
        self.assertNotIn("Pip Vale", svg)
        self.assertIn('<g role="img" aria-label="Chronology of 2 people, 1800s–1890s">', svg)
        self.assertIn('<a href="../people/p-', svg)
        self.assertIn('<circle class="k-union"', svg)
        self.assertIn("<title>12 Mar 1825 · marriage · Invented Parish</title>", svg)
        # The axis is padded to whole decades; approximate and bounded dates sit at their year.
        ticks = dict((int(year), x) for x, year in re.findall(r'<text x="([\d.]+)" y="\d+" text-anchor="middle">(\d{4})</text>', svg))
        self.assertEqual((1800, 1900), (min(ticks), max(ticks)))
        per_year = (float(ticks[1900]) - float(ticks[1800])) / 100
        for date, year in (("c. 1830", 1830), ("before 1890", 1890), ("1842", 1842)):
            cx = float(re.search(rf'cx="([\d.]+)" cy="\d+" r="4.5"><title>{date} ·', svg)[1])
            self.assertAlmostEqual(cx, float(ticks[1800]) + (year - 1800) * per_year, delta=0.2, msg=date)
        self.assertIn('<figure class="chronology">', page)
        self.assertIn("<figcaption>", page)
        self.assertIn("3 undated events are not shown.", page)
        text = page[page.index('<details class="chronology-text">'):page.index("</details>")]
        self.assertIn("<summary>Chronology of 2 people, 1800s–1890s, as text</summary>", text)
        self.assertIn("c. 1830 · birth · Invented Parish", text)
        self.assertIn(">Rowan Fable</a>", text)
        everything = "\n".join(path.read_text() for path in paths.values() if path.suffix in (".html", ".json", ".js", ".csv", ".xml", ".ged"))
        for secret in ("SECRET-PERSON", "SECRET-EVENT", "SECRET-PLACE"):
            self.assertNotIn(secret, everything)

    def test_a_large_study_draws_thirty_people_and_stays_small(self):
        _, page = self.build(extra=400)
        start = page.index("<svg", page.index("<main"))
        svg = page[start:page.index("</svg>", start) + 6]
        self.assertEqual(30, svg.count('class="life"'))
        self.assertLess(len(svg.encode()), 40_000)
        self.assertIn("And 372 more people are not drawn.", page)
        self.assertEqual(30, page[page.index('<details class="chronology-text">'):].split("</details>")[0].count("<ul>"))



class PlaceRegionTests(unittest.TestCase):
    def test_places_are_grouped_by_their_recorded_country(self):
        case = ResearchCase("regions", "Regions")
        for pid, place in (("a", "Lanternford, Invented Shire, Scotland"), ("b", "Reedhaven, Scotland"), ("c", "Quayside, Ireland"), ("d", "Nowhere")):
            case.add(Place(f"place-{pid}", place, sensitivity=A.PUBLIC))
            case.add(Person(pid, names=[Name(pid)], living=L.DECEASED, event_ids=[f"e-{pid}"], sensitivity=A.PUBLIC))
            case.add(Event(f"e-{pid}", "birth", date="1800", place_id=f"place-{pid}", participant_ids=[pid], sensitivity=A.PUBLIC))
        with tempfile.TemporaryDirectory() as temporary:
            page = build_site(case, ProjectConfig(), Path(temporary))["places.html"].read_text()
            text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", page)))
            self.assertIn("Scotland 2 0 2 2", text)
            self.assertIn("Ireland 1 0 1 1", text)
            self.assertLess(text.index("Scotland 2"), text.index("Ireland 1"))
            self.assertIn("Places without a broader jurisdiction 1", text)
            self.assertEqual(check_site(Path(temporary))["missing_anchors"], [])



class EstimateTests(unittest.TestCase):
    def test_assessed_percentages_are_labelled_and_validated(self):
        from genealogy.labels import relationship_label
        self.assertEqual(relationship_label({"confidence": "probable", "estimate": 70}), "Probable (70%)")
        case = ResearchCase("estimates", "Estimates")
        case.add(Person("a", names=[Name("A")]))
        case.add(Person("b", names=[Name("B")]))
        for number, value in enumerate((0, 100, 55.5, "70")):
            case.add(Relationship(f"r{number}", "a", "b", "parent", estimate=value))
        errors = [error for error in validate_case(case) if "estimate" in error]
        self.assertEqual(len(errors), 4)


if __name__ == "__main__":
    unittest.main()

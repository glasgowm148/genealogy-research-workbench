"""Cohesive offline website derived exclusively from the public export contract."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import MutableMapping
from functools import cache
from hashlib import sha256
from html import escape
from html import unescape  # a finding's badge words, read back for the findings index
import json
from pathlib import Path
import re
from typing import Any
import unicodedata
from urllib.parse import quote, urlsplit
from xml.sax.saxutils import escape as xml_escape
import zlib

from . import cohorts, directories, editorial, exports, paternal, portable, progress, public_index, research_pages, routes as web_routes
from .adapters import public_profile_link, public_profile_links
from .reader import Reader, document_target, family_path
from .study_editions import profile_updates
from .public_profiles import PublicProfiles
from . import statistics as stats
from . import shell, source_collections, study_page
from .catalogue import VITAL_KINDS, personal_event, reviewed_vitals, vital_event
from .directories import external_url as _url
from . import haplogroups
from .case import ResearchCase
from .config import ProjectConfig, site_contact
from .dates import (DISPLAY_PRECISIONS, RECORD_YEAR, SHORT_MONTHS, additional_years, date_sort_key,
                    display_date, machine_date, vital_year, year_of)
from . import duplicates as duplicate_leads
from .feeds import FeedEntry, atom_feed
from .markup import references as prose_references, render as render_prose
from .labels import (assessment_label, change_label, child_role, confidence_label, grade_label, guide_entries, parent_role, quality_parts, relationship_label,
                     status_anchor, status_label)
from .maps import boundary_paths, geojson, locator_box, map_xy
from .home import SUN_SLICES, file_size, rings as sun_rings, sun_svg, sun_tree  # the home page's tree preview
from .home import canopy, priority_map  # the home page's Priority studies map
from .config import home_settings  # [home]: the featured question, studies and resources
from .labels import CLAIM_STATUS, OUTSTANDING, guide_basis  # the evidence guide's basis and example lines
from .labels import plural  # one rule for every printed count
from .labels import BADGE_GLYPHS, assessment_anchor, badge_family  # one badge system
from .labels import RESEARCH_MEANINGS  # the findings legend
from .labels import SOURCE_QUALITY  # the catalogue's Source quality menu

# Lists longer than this are not written out in full: the interactive views
# load them from the shared data script, and readers without JavaScript
# browse the paged pages instead. Keeps every page small at thousands of people.
INLINE_LIMIT = 300
LATEST_FINDINGS = 30  # the findings log opens with the newest; older ones are on archive pages
MONTHS_LISTED = 24  # a findings page's month list names this many months; past that, the older half go by year
FINDING_GROUPS = 30  # studies, places and finding types listed by count on the findings log; the rest are counted
LATEST_SEARCHES = 50  # research.html lists the newest searches; each dossier lists all of its own
SEARCHES_PER_PAGE = 50  # older searches are plain HTML pages under research-log/
QUESTION_RELATED = 4  # hypotheses and findings about a question's people shown on its card; the rest are on their pages
FINDINGS_PER_PAGE = 50
CATALOGUE_PER_PAGE = 50  # people per catalogue page on a large site, in name order; the script pages by the same number
# A recorded date that states a bound or an estimate rather than the day or year itself (site.js has the same pattern).
APPROXIMATE_DATE = re.compile(r"\s*(?:ABOUT|ABT|CALCULATED|CAL|ESTIMATED|EST|CIRCA|CA|C|BEFORE|BEF|AFTER|AFT|BETWEEN|BET|FROM|TO|INT)(?![A-Z])", re.I)
PLACES_PER_PAGE = 100  # places per region page on a large site
SOURCES_PER_PAGE = 80  # sources per page on a large site, in title order; keeps a page of full source cards under 100 KB
STUDIES_PER_PAGE = 100  # studies on a large site's studies page (newest) and on each title page
CITED_FOR_LIMIT = 20  # people, findings or family links listed under a source's "Cited for"
STUDY_GROUPS_DRAWN = 20  # groups drawn in a study's connection diagram; all are listed
CHRONOLOGY_LANES = 30  # people drawn in a study's chronology; the rest are counted, not drawn
CHRONOLOGY_BYTES = 36_000  # lanes stop once the drawing reaches this, so a busy study page stays small
PLACE_LIST_LIMIT = 200  # events, sub-places, surnames or studies listed on a place's page; the rest are counted
PLACE_PEOPLE_BYTES = 40_000  # a place's event table also stops here, and each of its other lists at a third of it
STUDY_MAP_NAMED = 30  # places named under a study's locator map; the rest are counted
STUDY_MAP_DRAWN = 200  # markers on a study's locator map, so a study of a whole region stays small
HOME_PRIORITY_PLACES = 8  # places numbered under the home page's Priority studies
HOME_PRIORITY_STUDIES = 4  # studies listed under each of those places; the rest are counted
HOME_QUESTION_FACTS = 4  # dated events shown under the home page's featured question
BRANCH_STORIES = 24  # family studies as cards atop branches.html, newest first; the studies page lists them all
PLACE_LIST_LIMIT = 200  # people, sub-places, surnames or studies listed on a place's page; the rest are counted
PLACE_PEOPLE_BYTES = 40_000  # a place's people list also stops here, and each of its other lists at a third of it
STATISTICS_ROWS = 25  # rows per statistics table; the rest are counted, so the page stays small on a large site
CONNECTED_LIMIT = 12  # pages listed per group under a dossier's "Connected pages"; the rest are counted
PENDING_LIMIT = 25  # changes listed under a dossier's "Pending … updates"; the rest are counted, and each is noted beside its link
UNPLACED_REGION = "Places without a broader jurisdiction"
PLACE_CARDS = 100  # places drawn as cards on places.html and by its filter; past this a site pages its places by region
PLACE_CARD_BYTES = 50_000  # a large site's places page stops its busiest-places cards here
PLACE_CARD_SURNAMES = 5  # surnames named on a place's card, most people first; the place page lists them all
RECORDS_PER_PAGE = 100  # citations per records page; past this the records table is paged by year
RECORDS_PEOPLE = 3  # people named in a records row; the rest are counted
RECORDS_ABSTRACT = 160  # characters of a citation's abstract shown in a records row
ROUTES = {
    "index.html": ("overview", "Overview"), "catalogue.html": ("people", "People"),
    "tree.html": ("tree", "Family tree"), "branches.html": ("branches", "Families & places"),
    "timeline.html": ("timeline", "Timeline"), "places.html": ("map", "Places"), "sources.html": ("sources", "Sources"),
    "records.html": ("records", "Records"),
    "studies.html": ("studies", "Studies"), "research.html": ("research", "Research"),
    "progress.html": ("progress", "Research progress"),
    "findings.html": ("findings", "Latest findings"), "compare.html": ("compare", "Compare"),
    "connections.html": ("connections", "Connections"), "evidence.html": ("evidence", "Reading the evidence"),
    "sitemap.html": ("sitemap", "Site index"),
    "statistics.html": ("statistics", "Statistics"),
    "about-data.html": ("about-data", "About the data"),
    "changes.html": ("changes", "Change log"),
}
ROUTES.update(directories.ROUTES)
# Pages built only when the project configures them; still owned when switched
# off, so a rebuild removes them.
OPTIONAL_ROUTES = {**directories.DNA_ROUTES, **directories.FINDING_ROUTES, "corrections.html": ("corrections", "Corrections")}
OPTIONAL_ROUTES["documents.html"] = ("documents", "Document viewer")
OPTIONAL_ROUTES["source-records.html"] = ("source-records", "Uncited records")
OPTIONAL_ROUTES["duplicates.html"] = ("duplicates", "Possible duplicates")  # [research] duplicates = true
OPTIONAL_ROUTES["dna.html"] = ("dna", "DNA")  # built when the case has public Haplogroup records; titled by [site] dna_heading
DATA_FILES = {"data/site.json", "data/site.csv", "data/places.geojson", "data/routes.json", "data/site-data.js",
              "data/public-tree.ged", "sitemap.xml", "findings.xml", "data/redirects.json", "_redirects"}
DATA_FILES.update(public_index.DISCOVERY)
DATA_FILES.update({"data/dna-branches.csv", "data/navigation.js", "data/chunks.json", "data/entry-points.json", "data/search-records.js",
                   "data/record-facets.js", "data/record-places.js", "data/place-records.js", "data/family-places.js", "data/map-families.js", "data/map-studies.js", "data/branch-model.js", "data/paternal.js", "ydna/lines.json", "data/compare-index.js", "data/cohorts.js"})
DATA_FILES.update(f"data/{route[:-5]}-directory.js" for route in directories.DIRECTORY_ROUTES)
DATA_FILES.add("data/progress-history.json")  # kept between builds: the progress page appends to it
# The counts a progress snapshot keeps; a previous build's file is read back only for these.
PROGRESS_COUNTS = ("people", "with_assessed_parent", "parent_links", "assessed_parent_links", "connected_groups", "family_heads",
                   "open_questions", "draft_findings")
DATA_FILES |= {"data/search-index.json", "data/search-index.js"}  # the sidebar search: titles and one short line per record
DATA_FILES.update({portable.SCRIPT, portable.STANDALONE, portable.ALTERNATE, "assets/crest.svg"})
DATA_FILES.add("data/source-index.js")  # searchable bibliography on a paginated sources page
DATA_FILES.add("data/source-records.json")
DATA_FILES.add("data/records-index.js")  # the records table: one compact row per public citation
DATA_FILES.add("data/findings-index.js")  # a long findings log's filters search every finding, not only the newest
# The fields the browser script reads. ``data/site.json`` keeps every public
# field; the shared script carries only these, so it stays small to download
# and parse on a large site.
SOURCE_INDEX_FIELDS = ("id", "title", "author", "publication", "source_type", "repository")
BROWSER_FIELDS = {
    "people": ("id", "names", "event_ids", "notes"),
    "events": ("id", "kind", "date", "date_precision", "place_id", "place_wording", "participant_ids", "non_principal_ids", "description"),
    "places": ("id", "name", "parent_id", "latitude", "longitude", "precision", "region"),
    "relationships": ("id", "subject_id", "object_id", "kind", "confidence", "grade", "estimate", "tree_status", "pedigree"),
    # A claim's citations, with each record's stated quality, let the catalogue
    # find people whose supported claims rest on an original record.
    "claims": ("id", "subject_id", "predicate", "value", "status", "citation_ids"),
    "citations": ("id", "source_id", "quality", "information"),
    # Never a study's body or reasoning: long prose, read on the study's own page.
    "studies": ("id", "title", "summary", "status", "updated_on", "related_ids"),
}
# Added per person by the build: the catalogue's recorded sex and external id, and the facets its
# Evidence and tree menus filter on (studies naming them, cited record types and qualities, pending changes).
BROWSER_FIELDS["people"] += ("display_name", "sex", "external_id", "profile_url", "alternate_ids", "study_ids", "record_types", "qualities",
                             "changes", "open_question", "vital_events")
BROAD_PRECISIONS = {"parish", "district", "county", "region", "country", "approximate"}
ASSETS = ("site.css", "site.js", "favicon.svg", "world.svg")
# The branch cards and the catalogue tree each load on their own page.
ASSETS += ("reading_room.js", "source-notebook.js", "catalogue-tree.js", "catalogue-filters.js", "catalogue-map.js", "references.js")
ASSETS += ("atlas.js", "atlas-research.js", "reader.js", "preview.js", "reader.css", "family.js", "study-map.js", "geography.js", "record-map.js", "street-map.js", "map-table.js", "map-navigation.js", "directory.js", "manuscript.js", "annotations.js", "branches.js", "paternal.js", "branch-timeline.js", "reported-distances.js", "route.js", "cohorts.js", "statistics.js", "coverage-history.js", "family-graph.js", "search.js")
ATLAS_LIST_LIMIT = 250  # people the atlas's readable family list writes out; the rest are counted
ATLAS_GENERATIONS = 3  # on a large site, the generations of each group that list writes out
MANIFEST = ".genealogy-site-manifest.json"
PARENT_KINDS = {"parent", "father", "mother", "biological_parent", "adoptive_parent", "parent_child"}
PARTNER_KINDS = {"spouse", "partner", "husband", "wife", "marriage"}
SIBLING_KINDS = {"sibling", "brother", "sister", "half_sibling", "half-sibling"}
FAMILY_EVENTS = {"marriage", "marriage banns", "marriage contract", "marriage licence", "marriage settlement",
                 "engagement", "divorce", "divorce filed", "annulment"}


def _text(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _key(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _anchor(value: str) -> str:
    return "r-" + _key(value)


def _tree_identifiers(person, tree_system):
    """Keep the identifier and its service together, including when two services share a value."""
    for item in person.get("external_ids", []):
        if item.get("value") and (not tree_system or item["system"].casefold() == tree_system.casefold()):
            yield item


def _profile_address(item):
    if link := public_profile_link(item):
        return link[1]
    return _url(item.get("url"))


def _update_profile(person, config):
    for item in _tree_identifiers(person, config.tree_system):
        if address := _profile_address(item):
            return [config.tree_name or item["system"], address]
    return None


def _json(value: Any) -> str:
    # Script elements are raw-text even when their type is application/json.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def browser_data(project: dict[str, Any], people_urls: dict[str, str], *,
                 grades: dict[str, dict[str, str]] | None = None, study_urls: dict[str, str] | None = None,
                 name_variants: dict[str, str] | None = None, tree_system: str | None = None) -> dict[str, Any]:
    """The public records the interactive pages need, without empty values."""
    def slim(row: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
        out = {key: row[key] for key in fields if row.get(key) is not None and row.get(key) != [] and row.get(key) != ""}
        if "names" in out:
            # Given names and a name's kind (birth, married…) for the catalogue's name menu; "unknown" says nothing.
            out["names"] = [{key: n[key] for key in ("value", "surname", "given", "kind") if n.get(key) and (key != "kind" or n[key] != "unknown")} for n in out["names"]]
        return out
    data: dict[str, Any] = {key: [slim(row, fields) for row in project.get(key, [])] for key, fields in BROWSER_FIELDS.items()}
    # A citation stating neither term tells the script nothing; an imported tree
    # can hold tens of thousands of them.
    data["citations"] = [row for row in data["citations"] if row.get("quality") or row.get("information")]
    # A precision that changes no printed date ("unknown", "supplied") is not shipped.
    for row in data["events"]:
        if row.get("date_precision") not in DISPLAY_PRECISIONS or not row.get("date"):
            row.pop("date_precision", None)
    data["project"] = project["project"]
    data["site"] = {"people_urls": people_urls}
    if study_urls:
        data["site"]["study_urls"] = study_urls
    if grades:
        data["site"]["grades"] = {key: grade["label"] for key, grade in grades.items()}
        data["site"]["grade_confidence"] = {key: grade["confidence"] for key, grade in grades.items()}  # each grade badge's family
    if name_variants:
        data["site"]["name_variants"] = name_variants
    # The catalogue's recorded-sex filter: the first sex claim not rejected, as
    # the dossier shows it, folded to "F" or "M" where it says so; one short
    # value per person rather than the claims themselves.
    sex: dict[str, str] = {}
    for row in project.get("claims", []):
        if row.get("predicate") == "sex" and row.get("status") != "rejected":
            sex.setdefault(row["subject_id"], str(row.get("value") or "").strip())
    for row in data["people"]:
        value = sex.get(row["id"], "")
        if value:
            row["sex"] = {"f": "F", "female": "F", "m": "M", "male": "M"}.get(value.casefold(), value)
    # Only an ID from the named tree satisfies the confirmed-profile filter.
    # IDs from other services remain searchable even without a primary ID.
    for row, person in zip(data["people"], project.get("people", []), strict=True):
        if shown := next(_tree_identifiers(person, tree_system), None):
            row["external_id"] = shown["value"]
            if address := _profile_address(shown):
                row["profile_url"] = address
        ids = [i["value"] for i in person.get("external_ids", []) if i.get("value")]
        other = list(dict.fromkeys(i for i in [*ids, *person.get("former_ids", [])] if i != row.get("external_id")))
        if other:
            row["alternate_ids"] = other
    return data


def _owned(name: str) -> bool:
    return (web_routes.owned(name) or name in ROUTES or name in OPTIONAL_ROUTES or name in DATA_FILES or name in {f"assets/{asset}" for asset in ASSETS}
            or bool(re.fullmatch(r"(?:collections/copies|readings/families|browse/early-bearers)(?:-[1-9][0-9]*)?\.html", name))
            or bool(re.fullmatch(r"data/(?:dossiers/p|readings/r|notebooks/[pr]|study-history|studies/s)-[0-9a-f]{64}\.js", name))
            or bool(re.fullmatch(r"people/p-[0-9a-f]{64}(?:\.network)?\.json|data/resolve/[a-z0-9]+(?:-[a-z0-9]+)+\.json", name))
            or bool(re.fullmatch(r"(?:data/(?:dossiers/p|readings/r)-[0-9a-f]{64}\.json|(?:(?:references|readings)/r|branches/(?:g|region)|findings/(?:s|pl)|collections/t|sources/c|queue/q|subjects/(?:s|notes)|studies/(?:timeline|locations)|browse/(?:names|region|group))-[0-9a-f]{64}(?:-[1-9][0-9]*)?\.html)", name))
            or bool(re.fullmatch(r"data/chunks/(?:(?:people|records|families)-index|people|names|events|places|relationships|sources|citations|claims|evidence|hypotheses|questions|findings|studies|searches|haplogroups)-[1-9][0-9]*\.json", name))
            or any(re.fullmatch(rf"browse/{route[:-5]}-[1-9][0-9]*\.html", name) for route in directories.DIRECTORY_ROUTES)
            or bool(re.fullmatch(r"(?:people/p|studies/s|places/pl)-[0-9a-f]{64}\.html|(?:findings|catalogue|sources|studies)/page-[1-9][0-9]*\.html"
                                 r"|duplicates/page-[1-9][0-9]*\.html"
                                 r"|(?:records|research-log)/page-[1-9][0-9]*\.html"
                                 r"|dna/[a-z0-9-]+\.html"
                                 r"|timeline/(?:[1-9][0-9]*0s|undated)\.html|places/[a-z0-9-]+\.html|sources/type-[a-z0-9-]+\.html", name)))


def _slug(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.casefold()).strip("-")


def _decade(row: dict[str, Any]) -> str:
    """The timeline page an event is on: ``1870s``, or ``undated`` without a year."""
    year = year_of(row.get("date"))
    return f"{year // 10 * 10}s" if year else "undated"


def _base_url(config: ProjectConfig) -> str | None:
    site = config.raw.get("site", {})
    value = site.get("base_url") if isinstance(site, dict) else None
    if value is None:
        return None
    url = _url(value)
    if not url:
        raise ValueError("site.base_url must be an absolute http(s) URL without credentials")
    return url.rstrip("/") + "/"


class _PackedPages(MutableMapping[str, str]):
    """Keep a large build's intermediate documents compact until their final write.

    Common navigation and HTML compress well. Keep the mapping in insertion order
    and never unpack a document just to check whether a link target exists.
    """

    def __init__(self):
        self._data: dict[str, bytes] = {}

    def __getitem__(self, key):
        return zlib.decompress(self._data[key]).decode("utf-8")

    def __setitem__(self, key, value):
        self._data[key] = zlib.compress(value.encode("utf-8"), level=1)

    def __delitem__(self, key):
        del self._data[key]

    def __contains__(self, key):
        return key in self._data

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


def _page_store(project: dict[str, Any]) -> MutableMapping[str, str]:
    return _PackedPages() if any(len(project.get(key, ())) > INLINE_LIMIT for key in exports.COLLECTIONS) else {}


def build_site(case: ResearchCase, config: ProjectConfig, directory: Path, *, directory_urls: bool = False,
               include_views: bool = False,
               published_files: dict[str, tuple[str, ...]] | None = None,
               profile_bookmarks: dict[str, str] | None = None,
               build_date: str | None = None, previous_output: Path | None = None) -> dict[str, Path]:
    """Build portable HTML and data, removing only previously generated stale pages.

    The public export gate decides all record eligibility. The original case is
    deliberately never consulted again after that call. No network is used.
    """
    project = exports.project_for_public_export(case, config)
    if include_views:
        exports._write_views(project, config, directory)
    base_url = _base_url(config)
    contact = site_contact(config.raw.get("site", {}))
    routes = {**ROUTES, **({"corrections.html": OPTIONAL_ROUTES["corrections.html"]} if contact.keys() & {"email", "url"} else {})}
    # Bookmarks may coincide with an approved original, including an HTML
    # atlas. Reserve the names before filtering links for the document gallery.
    reserved = frozenset(published_files or ())
    published_files = {p: ids for p, ids in (published_files or {}).items() if document_target(p)}
    if published_files:
        routes["documents.html"] = OPTIONAL_ROUTES["documents.html"]
    uncited = project.get("source_records", [])
    by_source = defaultdict(list)
    for record in uncited:
        by_source[record["source_id"]].append(record)
    if uncited:
        routes["source-records.html"] = OPTIONAL_ROUTES["source-records.html"]
    uncited_link = (f'<p class="reader-links"><a href="source-records.html">Browse {len(uncited):,} uncited '
                    f'record{"" if len(uncited) == 1 else "s"}</a> catalogued in the sources.</p>' if uncited else "")
    if config.boolean("research", "duplicates", False):
        routes["duplicates.html"] = OPTIONAL_ROUTES["duplicates.html"]
    if project.get("haplogroups"):
        routes.update(directories.DNA_ROUTES)
        routes["dna.html"] = (OPTIONAL_ROUTES["dna.html"][0], config.dna_heading)
    directory = Path(directory)
    people = {p["id"]: p for p in project["people"]}
    # Only the surname groups some public person is recorded under are
    # published: a group listed for withheld people alone stays out of the data.
    name_variants = config.name_variants
    public_groups = {name_variants.get(str(n["surname"]).casefold()) for p in people.values() for n in p.get("names", []) if n.get("surname")}
    name_variants = {spelling: canonical for spelling, canonical in name_variants.items() if canonical in public_groups}
    places = {p["id"]: p for p in project["places"]}
    sources = {s["id"]: s for s in project["sources"]}
    citations = {c["id"]: c for c in project["citations"]}
    people_urls = {pid: "people/p-" + _key(pid) + ".html" for pid in people}
    # The address each public person's former id had, after a merge or an id
    # change, and the page it now leads to. A withheld person's former ids are
    # never seen here: the person is not in the projection.
    moved = {"people/p-" + _key(former) + ".html": people_urls[pid] for pid, p in people.items() for former in p.get("former_ids", [])}
    studies = {s["id"]: s for s in project.get("studies", [])}
    study_urls = {sid: "studies/s-" + _key(sid) + ".html" for sid in studies}
    events_by_person: dict[str, list[dict[str, Any]]] = defaultdict(list)
    events_by_place: dict[str, list[dict[str, Any]]] = defaultdict(list)
    relationships_by_person: dict[str, list[dict[str, Any]]] = defaultdict(list)
    claims_by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    evidence_by_claim: dict[str, list[dict[str, Any]]] = defaultdict(list)
    citations_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    research_by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    parents_of: dict[str, list[dict[str, Any]]] = defaultdict(list)
    children_of: dict[str, list[dict[str, Any]]] = defaultdict(list)
    partners_of: dict[str, list[tuple[dict[str, Any], str]]] = defaultdict(list)
    siblings_of: dict[str, list[tuple[dict[str, Any], str]]] = defaultdict(list)
    event_owners: dict[str, set[str]] = defaultdict(set)
    for person in people.values():
        for eid in person.get("event_ids", []):
            event_owners[eid].add(person["id"])
    events_sorted = sorted(project["events"], key=lambda e: (date_sort_key(e.get("date")), e["id"]))
    reviews = reviewed_vitals(project["claims"])
    for event_row in events_sorted:
        for pid in set(event_row.get("participant_ids", [])) | event_owners[event_row["id"]]:
            events_by_person[pid].append(personal_event(event_row, pid, reviews))
        if event_row.get("place_id"):
            events_by_place[event_row["place_id"]].append(event_row)
    for row in project["relationships"]:
        for pid in {row["subject_id"], row["object_id"]}:
            relationships_by_person[pid].append(row)
        kind = str(row["kind"]).casefold()
        if kind in PARENT_KINDS:
            parents_of[row["subject_id"]].append(row)
            children_of[row["object_id"]].append(row)
        elif kind in PARTNER_KINDS:
            partners_of[row["subject_id"]].append((row, row["object_id"]))
            partners_of[row["object_id"]].append((row, row["subject_id"]))
        elif kind in SIBLING_KINDS and row["subject_id"] != row["object_id"]:
            siblings_of[row["subject_id"]].append((row, row["object_id"]))
            siblings_of[row["object_id"]].append((row, row["subject_id"]))
    sex = {}
    for row in project["claims"]:
        claims_by_subject[row["subject_id"]].append(row)
        if row.get("predicate") == "sex" and row.get("status") != "rejected":
            sex.setdefault(row["subject_id"], str(row.get("value") or "").strip())
    for row in project["evidence"]:
        evidence_by_claim[row["claim_id"]].append(row)
    for row in project["citations"]:
        citations_by_source[row["source_id"]].append(row)
    # What each citation supports, for "Cited for" on its source: a claim cites
    # it directly or through an evidence assessment. Built once, not per source.
    claims_by_citation: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in project["claims"]:
        for cid in [*row.get("citation_ids", []), *(e["citation_id"] for e in evidence_by_claim[row["id"]])]:
            claims_by_citation[cid][row["id"]] = row
    findings_by_citation: dict[str, list[dict[str, Any]]] = defaultdict(list)
    latest_first = editorial.findings_newest_first(project["findings"])
    for row in latest_first:
        for cid in dict.fromkeys(row.get("citation_ids", [])):
            findings_by_citation[cid].append(row)
    relationships_by_claim: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in project["relationships"]:
        for cid in dict.fromkeys(row.get("claim_ids", [])):
            relationships_by_claim[cid].append(row)
    relationships_by_id = {r["id"]: r for r in project["relationships"]}
    # Direct assessments and links through a separate claim both lead to
    # the original relationship. Preserve the distinction in the displayed evidence.
    links_by_citation: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in project["evidence"]:
        if (rel := relationships_by_id.get(row["claim_id"])):
            links_by_citation[row["citation_id"]][rel["id"]] = rel
    for cid, cited_claims in claims_by_citation.items():
        for claim_id in cited_claims:
            for rel in relationships_by_claim[claim_id]:
                links_by_citation[cid][rel["id"]] = rel
    events_by_id = {e["id"]: e for e in project["events"]}
    studies_by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in studies.values():
        for rid in dict.fromkeys([*row.get("related_ids", []), *(r for text in (row.get("summary"), row.get("rationale"), row.get("body"), row.get("conclusion")) for r in prose_references(text))]):
            studies_by_subject[rid].append(row)
        # A person the study groups is one it concerns, even when not in related_ids.
        for rid in dict.fromkeys(pid for g in row.get("groups", []) for pid in g.get("member_ids", [])):
            if not studies_by_subject[rid] or studies_by_subject[rid][-1] is not row:
                studies_by_subject[rid].append(row)
    for collection in (project["questions"], latest_first, project["hypotheses"]):
        for row in collection:
            for rid in set(row.get("related_ids", [])):
                research_by_subject[rid].append(row)
    # The findings that reassessed each relationship or claim, oldest first
    # (undated first, then in case order), as the latest-change check reads them.
    relationships_by_id = {r["id"]: r for r in project["relationships"]}
    claims_by_id = {c["id"]: c for c in project["claims"]}
    changes_of: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for row in sorted(project["findings"], key=lambda f: str(f.get("recorded_on") or "")):
        for change in row.get("changes", []):
            changes_of[change["record_id"]].append((row, change))
    # A long findings log keeps each finding on a stable archive page, numbered
    # from the earliest; on a large site that page, not the notebook, is its address.
    dated = [f for f in latest_first if f.get("recorded_on")]
    undated = [f for f in latest_first if not f.get("recorded_on")]
    archive_page = ({row["id"]: (len(dated) - 1 - index) // FINDINGS_PER_PAGE + 1 for index, row in enumerate(dated)}
                    if len(dated) > LATEST_FINDINGS else {})
    compact_findings = len(project["findings"]) > INLINE_LIMIT
    # Family order and duplicate comparisons use actual births, never baptism proxies.
    birth_dates = {pid: (vital_event(events_by_person[pid], "birth", proxies=False) or {}).get("date") for pid in people}
    birth_order = {pid: date_sort_key(date) for pid, date in birth_dates.items()}
    compact_people = len(people) > INLINE_LIMIT
    compact_relationships = len(project["relationships"]) > INLINE_LIMIT
    compact_claims = len(project["claims"]) > INLINE_LIMIT
    compact_events = len(project["events"]) > INLINE_LIMIT
    compact_places = len(project["places"]) > PLACE_CARDS  # a card is larger than a list row
    compact_sources = len(project["sources"]) > INLINE_LIMIT
    compact_studies = len(studies) > INLINE_LIMIT
    sources_ordered = sorted(sources, key=lambda sid: (str(sources[sid]["title"]).casefold(), sid))
    source_page_url = lambda n: "sources.html" if n == 1 else f"sources/page-{n}.html"
    source_pages = ({sid: source_page_url(index // SOURCES_PER_PAGE + 1) for index, sid in enumerate(sources_ordered)}
                    if compact_sources else {})
    # Places group by the region the project files them under, else by their
    # broadest jurisdiction as written ("Town, County, Country" -> "Country");
    # nothing is looked up or inferred. On a large site each region has its own pages.
    def place_region_of(p: dict[str, Any]) -> str:
        if p.get("region"):
            return str(p["region"]).strip()
        parts = [part.strip() for part in str(p["name"]).split(",") if part.strip()]
        return parts[-1] if len(parts) > 1 else UNPLACED_REGION
    regions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in project["places"]:
        regions[place_region_of(p)].append(p)
    for members in regions.values():
        members.sort(key=lambda row: (str(row["name"]).casefold(), row["id"]))
    region_order = sorted(regions, key=lambda r: (r == UNPLACED_REGION, -len(regions[r]), r.casefold()))
    region_pages: dict[str, list[str]] = {}
    place_pages: dict[str, str] = {}
    if compact_places:
        used: set[str] = set()
        for region in region_order:
            slug = "other" if region == UNPLACED_REGION else _slug(region) or "region"
            if slug in used:
                slug = f"{slug}-{_key(region)[:8]}"
            used.add(slug)
            members = regions[region]
            region_pages[region] = [f"places/{slug}.html" if n == 0 else f"places/{slug}--{n + 1}.html"
                                    for n in range(0, max(1, -(-len(members) // PLACES_PER_PAGE)))]
            for index, row in enumerate(members):
                place_pages[row["id"]] = region_pages[region][index // PLACES_PER_PAGE]
    # A place with a cited record, public event or sub-place has a page of
    # its own, named from its id like a person's so its address never moves.
    # Other places keep only their entry on the places or region page.
    sub_places: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in project["places"]:
        if p.get("parent_id") in places and p["parent_id"] != p["id"]:
            sub_places[p["parent_id"]].append(p)
    for members in sub_places.values():
        members.sort(key=lambda row: (str(row["name"]).casefold(), row["id"]))
    cited_places = {c.get("place_id") for c in citations.values()}
    place_urls = {pid: "places/pl-" + _key(pid) + ".html" for pid in places
                  if events_by_place.get(pid) or sub_places.get(pid) or pid in cited_places}
    # Every relationship has a working anchor on its subject's dossier.
    # The small tree's copy lives inside noscript, so the interactive
    # tree cannot resolve an evidence link to that copy.
    home_of = {r["id"]: people_urls[r["subject_id"]] for r in project["relationships"] if r["subject_id"] in people_urls}
    if compact_claims:
        home_of.update({c["id"]: people_urls[c["subject_id"]] for c in project["claims"] if c["subject_id"] in people_urls})
        home_of.update({e["id"]: home_of[e["claim_id"]] for e in project["evidence"] if e["claim_id"] in home_of})
    for row in project["evidence"]:
        if (rel := relationships_by_id.get(row["claim_id"])):
            home_of[row["id"]] = people_urls[rel["subject_id"]]
    record_routes: dict[str, str] = {}
    for collection, rows in project.items():
        if not isinstance(rows, list):
            continue
        for row in rows:
            if collection == "source_records":
                record_routes[row["id"]] = "source-records.html?record=" + quote(row["id"], safe="")
                continue
            route = people_urls.get(row["id"]) or study_urls.get(row["id"]) or place_urls.get(row["id"])
            if not route:
                route = {"events": "timeline.html", "places": "places.html", "sources": "sources.html", "citations": "sources.html", "relationships": "tree.html"}.get(collection, "research.html")
                route = home_of.get(row["id"], route)
                if collection == "events" and compact_events:
                    route = f"timeline/{_decade(row)}.html"
                if collection == "places" and compact_places:
                    route = place_pages[row["id"]]
                if collection in ("sources", "citations") and compact_sources:
                    route = source_pages[row["id"] if collection == "sources" else row["source_id"]]
                if collection == "findings" and compact_findings:
                    route = f"findings/page-{archive_page[row['id']]}.html" if row["id"] in archive_page else "findings.html"
                route += "#" + _anchor(row["id"])
            record_routes[row["id"]] = route
    # The research log: each search is listed, newest first (undated last), on
    # the dossier of every person it was made for, and is addressed on the first
    # of those. One made for no public person is addressed on research.html,
    # anchored only while it is among the newest listed there.
    searches_newest = sorted(project["searches"], key=lambda s: (str(s.get("searched_on") or ""), s["id"]), reverse=True)
    searches_by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in searches_newest:
        for rid in dict.fromkeys(row.get("related_ids", [])):
            searches_by_subject[rid].append(row)
    # Assign canonical routes before other pages render references to searches.
    for index, row in enumerate(searches_newest):
        home = next((people_urls[rid] for rid in row.get("related_ids", []) if rid in people_urls), None)
        if home:
            route = home
        else:
            page = index // SEARCHES_PER_PAGE + 1
            route = "research.html" if page == 1 else f"research-log/page-{page}.html"
        record_routes[row["id"]] = route + "#" + _anchor(row["id"])
    # DNA branches: one page each under dna/, named from the branch, with dna.html over them all.
    dna_branches = {h["id"]: h for h in project.get("haplogroups", [])}
    dna_urls = haplogroups.branch_urls(dna_branches)
    record_routes.update(dna_urls)
    dna_people: dict[str, list[str]] = defaultdict(list)  # the public people on each branch, in name order
    for who in sorted(people.values(), key=lambda row: (next((n["value"] for n in row.get("names", []) if n.get("value")), row["id"]).casefold(), row["id"])):
        if who.get("haplogroup_id") in dna_branches:
            dna_people[who["haplogroup_id"]].append(who["id"])

    def person_name(pid: str) -> str:
        p = people.get(pid, {})
        return p.get("display_name") or next((n["value"] for n in p.get("names", []) if n.get("value")), pid)

    def surname(pid: str) -> str:
        p = people.get(pid, {})
        return next((n["surname"] for n in p.get("names", []) if n.get("surname")), "")

    def canonical_surname(pid: str) -> str:
        """The surname a person is grouped and filtered under: [names.variants] folds other spellings into one."""
        recorded = surname(pid)
        return name_variants.get(recorded.casefold(), recorded)

    def lifespan(pid: str) -> str:
        """Recorded birth/death years, e.g. "b. 1840 – d. 1908"; approximate years keep "c."."""
        parts = []
        for kind, label in (("birth", "b."), ("death", "d.")):
            event = vital_event(events_by_person[pid], kind, proxies=False)
            year = year_of(event.get("date")) if event else None
            if year:
                qualifier = re.match(r"\s*(ABOUT|ABT|EST|CAL|CIRCA|CA|C|BEF|BEFORE|AFT|AFTER|BET|FROM|INT)\b\.?", event["date"].upper())
                marker = {"BEF": "bef. ", "BEFORE": "bef. ", "AFT": "aft. ", "AFTER": "aft. "}.get(qualifier[1], "c. ") if qualifier else ""
                parts.append(f"{label} {marker}{year}")
        return " – ".join(parts)

    # Readable dates and labels. A date is printed as a reader writes it, honouring
    # the event's date_precision, with the recorded value kept in data-date (or
    # <time datetime>); a record is named in words, never by its id alone.
    records_by_id = {row["id"]: (collection, row) for collection, rows in project.items() if isinstance(rows, list)
                     for row in rows if isinstance(row, dict) and "id" in row}

    def event_date(row: dict[str, Any], missing: str = "Date unknown") -> str:
        """An event's date as words, for text contexts such as titles and search text."""
        return display_date(row.get("date"), row.get("date_precision")) or missing

    def when(value: Any, precision: str | None = None, missing: str = "Date unknown") -> str:
        """A date as HTML: <time datetime> for a plain date, otherwise a span keeping the recorded value."""
        if not value:
            return _text(missing)
        words, machine = display_date(str(value), precision), machine_date(str(value), precision)
        if machine:
            return f'<time datetime="{machine}"' + ("" if machine == value else f' data-date="{_text(value)}"') + f">{_text(words)}</time>"
        return f'<span class="date" data-date="{_text(value)}">{_text(words)}</span>' if words != value else _text(value)

    def pills(items: list[str]) -> str:
        """Short items, already escaped, as a row of pills rather than a semicolon-joined string."""
        return '<ul class="pills">' + "".join(f"<li>{item}</li>" for item in items) + "</ul>" if items else ""

    def relation_words(row: dict[str, Any]) -> tuple[str, str, str]:
        """A family link as a sentence that reads the right way round: ("{a} is the mother of {b}", a, b).

        A parent link points from child (subject) to parent (object), and so do
        "father", "mother", "brother", "sister", "husband" and "wife": the object
        is what the kind names. Kinds the site does not know keep their arrow."""
        kind, a, b = str(row["kind"]).casefold(), row["subject_id"], row["object_id"]
        if kind in PARENT_KINDS:
            role = parent_role(row, {"father": "m", "mother": "f"}.get(kind) or sex.get(b)).lower()
            article = "the" if role in ("father", "mother") else "an" if role[:1] in "aeiou" else "a"
            return f"{{a}} is {article} {role} of {{b}}", b, a
        half = "half" in kind or "half" in str(row.get("pedigree") or "").casefold()
        if kind in ("husband", "wife", "brother", "sister"):
            return f"{{a}} is {'the' if kind in ('husband', 'wife') else 'a'} {'half-' if half and kind in ('brother', 'sister') else ''}{kind} of {{b}}", b, a
        if kind in PARTNER_KINDS:
            return "{a} and {b} are " + ("partners" if kind == "partner" else "spouses"), a, b
        if kind in SIBLING_KINDS:
            return "{a} and {b} are " + ("half-siblings" if half else "siblings"), a, b
        return f"{{a}} — {row['kind']} → {{b}}", a, b

    def relation_text(row: dict[str, Any]) -> str:
        words, a, b = relation_words(row)
        return words.replace("{a}", person_name(a)).replace("{b}", person_name(b))

    def readable(rid: str) -> str:
        """Words for any record a page names: a person's name, a place's name, an event as "Birth of Ada Fable, 1801"."""
        if rid in people:
            return person_name(rid)
        collection, row = records_by_id.get(rid, ("", {}))
        if collection == "events":
            who = [person_name(pid) for pid in dict.fromkeys([*row.get("participant_ids", []), *sorted(event_owners.get(rid, ()))]) if pid in people]
            kind = str(row["kind"]).replace("_", " ").capitalize()
            label = (f"{kind} of " + (who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]) if who else kind)
            return label + (f", {event_date(row)}" if row.get("date") else "")
        if collection == "relationships":
            return relation_text(row)
        if collection == "citations":
            title = str(sources.get(row["source_id"], {}).get("title") or "Cited record")
            return title + (f' ({row["locator"]})' if row.get("locator") else "")
        if collection == "claims":
            return (f"{person_name(row['subject_id'])} — " if row.get("subject_id") in people else "") + f'{row["predicate"]}: {row.get("value", "")}'
        if collection == "evidence":
            return "Evidence assessment"
        field = {"places": "name", "sources": "title", "source_records": "title", "studies": "title", "findings": "conclusion", "questions": "question",
                 "hypotheses": "statement", "searches": "search", "haplogroups": "name"}.get(collection)
        return str(row[field]) if field and row.get(field) else "Linked record"

    def ref(rid: str, prefix: str = "", label: str | None = None) -> str:
        title = label or readable(rid)
        route = record_routes.get(rid)
        return f'<a href="{prefix}{_text(route)}">{_text(title)}</a>' if route else _text(title)

    def shift(change: dict[str, Any]) -> str:
        """E.g. "Possible → Documented", in the project's own grade wording where it has one."""
        after = change_label(change, "after", config.grades)
        return f'{change_label(change, "before", config.grades)} → {after}' if change.get("before") else f"Recorded as {after}"

    def change_notes(rid: str, prefix: str = "") -> str:
        """Beside a link or claim: each finding that changed its assessment, linked to that finding."""
        notes = []
        for finding, change in changes_of.get(rid, []):
            after = change_label(change, "after", config.grades)
            words = f'Changed from {change_label(change, "before", config.grades)} to {after}' if change.get("before") else f"Recorded as {after}"
            words += f', {display_date(finding["recorded_on"])}' if finding.get("recorded_on") else ""
            notes.append(f'<p class="meta assessment-change"><a href="{prefix}{_text(record_routes[finding["id"]])}">{_text(words)}</a></p>')
        return "".join(notes)

    def changed_label(rid: str) -> str:
        if rid in relationships_by_id:
            return relation_text(relationships_by_id[rid])
        c = claims_by_id.get(rid, {})
        return f'{c.get("predicate", "")}: {c.get("value", "")}' if c else rid

    def empty(items: list[str], message: str = "No public records recorded.") -> str:
        return '<ul class="record-list">' + "".join(items) + "</ul>" if items else f'<p class="empty-state">{_text(message)}</p>'

    def badge(words: str, anchor: str, prefix: str = "", attrs: str = "", cls: str = "", base: str = "badge evidence-badge") -> str:
        """Every pill on the site: linked to its guide entry, coloured and marked
        by that entry's family; the glyph is decoration, the words carry the label."""
        family = badge_family(anchor, config.grades)
        glyph = f'<span class="badge-glyph" aria-hidden="true">{BADGE_GLYPHS[family]}</span>' if BADGE_GLYPHS[family] else ""
        return f'<a class="{base} badge-{family}{" " + cls if cls else ""}" href="{prefix}evidence.html#{_text(anchor)}"{attrs}>{glyph}{_text(words)}</a>'

    def change_chip(change: dict[str, Any], prefix: str = "") -> str:
        """A finding's change, e.g. "Possible → Documented", marked and linked as its new value."""
        attrs = f' data-after="{_text(change["after"])}"' + (f' data-before="{_text(change["before"])}"' if change.get("before") else "")
        return badge(shift(change), assessment_anchor(change["after"], config.grades), prefix, attrs, "change")

    def metadata(row: dict[str, Any], prefix: str = "", *, relationship: bool = False) -> str:
        """A labelled badge linked to the guide; stored values stay in data attributes."""
        if not (relationship or row.get("status") or row.get("confidence")):
            return ""
        confidence = str(row.get("confidence") or "unknown")
        graded = grade_label(row, config.grades)
        if relationship:
            # The supplying tree's own mark is a second badge, linked to its own entry.
            words = relationship_label({**row, "tree_status": None}, config.grades)
            anchor = f'grade-{row["grade"]}' if graded else "confidence-tree-link" if confidence == "unknown" else f"confidence-{confidence}"
        else:
            words = " · ".join(value for value in (status_label(row.get("status")) if row.get("status") else "",
                                                   graded or (confidence_label(row["confidence"]) if row.get("confidence") else "")) if value)
            anchor = (status_anchor(row["status"]) if row.get("status") and not row.get("confidence") else
                      f'grade-{row["grade"]}' if graded else f"confidence-{confidence}")
        stored = "".join(f' data-{name.replace("_", "-")}="{_text(row[name])}"' for name in ("status", "confidence", "grade", "tree_status") if row.get(name))
        marked = f' {badge("Tree-marked " + str(row["tree_status"]), "tree-marked", prefix)}' if relationship and row.get("tree_status") else ""
        return f' {badge(words, anchor, prefix, stored)}{marked}'

    def record_quality(row: dict[str, Any], prefix: str = "") -> str:
        """A citation's stated form and information, each linked to its guide entry; stored values stay in data attributes."""
        # The shortest class list: a source page lists a hundred citations.
        return " · ".join(badge(words, anchor, prefix, f' data-{name}="{_text(row[name])}"', base="badge") for name, anchor, words in quality_parts(row))

    reference_pages = {cid: "references/" + _anchor(cid) + ".html" for cid in citations}

    def read_reference(cid: str, prefix: str) -> str:
        return f'<a class="read-record" href="{prefix}{reference_pages[cid]}">Read record</a>'

    def citation(row: dict[str, Any], prefix: str) -> str:
        """A short entry under its source heading, linking to the complete reading."""
        parts = []
        if quality_parts(row):
            parts.append(f'<p class="record-quality">{record_quality(row, prefix)}</p>')
        for key in ("locator", "abstract", "quotation", "transcription", "accessed_on"):
            if row.get(key):
                value = row[key]
                if key in ("transcription", "quotation", "abstract", "locator") and len(value) > 1200:
                    value = directories.short(value, 400)
                parts.append(f'<p><strong>{_text(key.replace("_", " ").capitalize())}:</strong> {when(value) if key == "accessed_on" else _text(value)}</p>')
        parts.append(read_reference(row["id"], prefix))
        return f'<article id="{_anchor(row["id"])}">' + "".join(parts) + "</article>"

    def record_link(cid: str, prefix: str = "") -> str:
        """A citation as its source title and locator, linked to the citation."""
        found = citations[cid]
        label = sources.get(found["source_id"], {}).get("title", found["source_id"])
        if found.get("locator"):
            label += f' ({found["locator"]})'
        return ref(cid, prefix, label)

    def finding_details(row: dict[str, Any], prefix: str = "") -> str:
        """A finding's type, stated limits and the records it rests on."""
        parts = []
        if row.get("limitations"):
            parts.append(f'<p class="finding-limitations"><strong>Limits:</strong> {_text(row["limitations"])}</p>')
        cited = [f"<li>{record_link(cid, prefix)}</li>" for cid in row.get("citation_ids", []) if cid in citations]
        if cited:
            parts.append('<p class="meta">Records:</p><ul class="finding-records">' + "".join(cited) + "</ul>")
        changed = [f'<li>{ref(c["record_id"], prefix, changed_label(c["record_id"]))} {change_chip(c, prefix)}'
                   + (f' <span class="meta">{_text(c["note"])}</span>' if c.get("note") else "") + "</li>" for c in row.get("changes", [])]
        if changed:
            parts.append('<p class="meta">Changed:</p><ul class="finding-changes">' + "".join(changed) + "</ul>")
        return "".join(parts)

    def question_next(row: dict[str, Any], prefix: str = "") -> str:
        """An open question's plan; a blank says so rather than leaving the reader to guess."""
        if str(row.get("status", "open")).casefold() not in OUTSTANDING:
            return ""
        gap = f'<a class="not-identified" href="{prefix}evidence.html#not-yet-identified">Not yet identified</a>'
        return ('<dl class="question-next">' + "".join(f'<dt>{label}</dt><dd>{_text(row[key]) if row.get(key) else gap}</dd>'
                for key, label in (("resolves", "What would answer this"), ("next_record", "Next record to check"))) + '</dl>')

    # Competing hypotheses: open ones about the same people (the same set of
    # related_ids) are set side by side, each with the researcher's own points
    # for and against. Nothing is scored, ranked or concluded for the reader.
    evidence_by_id = {e["id"]: e for e in project["evidence"]}

    def competing(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        """Each compared hypothesis's id -> its group, in id order so none is placed first on merit."""
        groups: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            if "statement" in r and r.get("related_ids") and str(r.get("status", "open")).casefold() not in ("rejected", "disproved") and not rejected(r):
                groups[tuple(sorted(set(r["related_ids"])))].append(r)
        return {r["id"]: members for members in (sorted(g, key=lambda m: m["id"]) for g in groups.values() if len(g) > 1) for r in members}

    def hypothesis_points(row: dict[str, Any], prefix: str = "", *, compared: bool = False) -> str:
        """For and Against as recorded; a blank side says so. A lone hypothesis with neither shows nothing."""
        if not (compared or row.get("supports") or row.get("objections")):
            return ""
        side = lambda key: '<ul>' + "".join(f'<li>{_text(p)}</li>' for p in row[key]) + '</ul>' if row.get(key) else '<p class="meta">None recorded</p>'
        return (f'<dl class="hypothesis-points"><dt>For</dt><dd class="points-for">{side("supports")}</dd><dt>Against</dt><dd class="points-against">{side("objections")}</dd></dl>'
                + ("" if compared else f'<p class="meta points-note"><a href="{prefix}evidence.html#for-and-against">Recorded points, not a tally</a></p>'))

    def research_evidence(row: dict[str, Any], prefix: str = "") -> str:
        """The evidence for a hypothesis or finding, named by the claim assessed."""
        links = []
        for eid in row.get("evidence_ids", []):
            e = evidence_by_id.get(eid, {})
            c = claims_by_id.get(e.get("claim_id"))
            links.append(ref(eid, prefix, f'{c["predicate"]}: {c["value"]}' if c else "Evidence assessment")
                         + ("" if e.get("supports", True) else ' <span class="meta">(challenges)</span>'))
        return '<p class="meta hypothesis-evidence">Evidence: ' + ", ".join(links) + "</p>" if links else ""

    def topic_anchor(row):
        return "research-note-" + _key(row["id"])[:16]

    def hypotheses_compare(members: list[dict[str, Any]], prefix: str = "", *, here: bool = False) -> str:
        """One list item holding a group's cards; on research.html (here) each card is its hypothesis's anchor."""
        caption = f'compare-{_anchor(members[0]["id"])}'
        cards = "".join(f'<article class="card hypothesis-card"' + (f' id="{_anchor(r["id"])}"' if here else "") + f' data-status="{_text(r.get("status", ""))}">'
                        + f'<h3>{_text(r["statement"]) if here else ref(r["id"], prefix, r["statement"])}</h3>{metadata(r, prefix)}'
                        + hypothesis_points(r, prefix, compared=True) + research_evidence(r, prefix) + "</article>" for r in members)
        return (f'<li class="hypotheses-group"><p class="compare-caption" id="{caption}">Competing hypotheses about '
                + ", ".join(ref(rid, prefix) for rid in sorted(set(members[0]["related_ids"])))
                + f'. For and Against are the researcher\'s recorded points, not a tally (<a href="{prefix}evidence.html#for-and-against">how to read them</a>).</p>'
                + f'<div class="hypotheses-compare" role="group" aria-labelledby="{caption}">{cards}</div></li>')

    def with_competing(rows: list[dict[str, Any]], item: Any, prefix: str = "", *, here: bool = False,
                       topics: list[tuple[str, str]] | None = None) -> list[str]:
        """List items in order, each group of competing hypotheses once, where its first member falls."""
        groups, shown, items = competing(rows), set(), []
        for r in rows:
            if r["id"] not in groups:
                items.append(item(r))
            elif r["id"] not in shown:
                members = groups[r["id"]]
                shown.update(m["id"] for m in members)
                if topics is not None:
                    subjects = ", ".join(readable(rid) for rid in sorted(set(members[0]["related_ids"])))
                    topics.append((f'compare-{_anchor(members[0]["id"])}', f"Competing hypotheses about {subjects}"))
                items.append(hypotheses_compare(members, prefix, here=here))
        return items

    def hypotheses_section(rows: list[dict[str, Any]], outstanding: int) -> str:
        """research.html's Hypotheses: a lone hypothesis as before, with its points inline."""
        item = lambda r: (f'<li id="{_anchor(r["id"])}" data-status="{_text(r.get("status", ""))}"><h3>{_text(r["statement"])}</h3>{metadata(r)}{hypothesis_points(r)}<p>'
                          + ", ".join(ref(rid) for rid in r.get("related_ids", [])) + '</p><p>' + ", ".join(ref(eid, label="Evidence assessment") for eid in r.get("evidence_ids", [])) + '</p></li>')
        return '<h2 id="hypotheses">Hypotheses</h2>' + (f'<p class="result-count">{outstanding} of {len(rows)} open or in draft</p>' if rows else "") + empty(with_competing(rows, item, here=True))

    def study_topics(pid: str) -> list[tuple[str, str]]:
        return [(topic_anchor(s), s["title"]) for s in studies_by_subject[pid]]

    def profile_research(pid: str) -> str:
        rows = research_by_subject[pid]
        topics: list[tuple[str, str]] = []
        shown = 0

        def item(r):
            nonlocal shown
            title = r.get("question") or r.get("conclusion") or r.get("statement") or "Research item"
            topics.append((topic_anchor(r), title))
            if "question" in r:
                kind, details = "Question", question_next(r, "../")
            elif "statement" in r:
                kind, details = "Hypothesis", hypothesis_points(r, "../") + research_evidence(r, "../")
            else:
                kind = "Finding" + (f' · {r["recorded_on"]}' if r.get("recorded_on") else "")
                details = finding_details(r, "../") + research_evidence(r, "../")
            length = len(title) + len(re.sub(r"<[^>]+>", "", details))
            expanded = length <= 900 or (shown < 4000 and length <= 3000)
            if expanded:
                shown += length
            read = ref(r["id"], "../", "Read in context →")
            body = f'<p>{read}{metadata(r, "../")}</p>' + details
            return research_pages.disclosure(topic_anchor(r), title, kind, body, expanded=expanded)

        items = with_competing(rows, item, "../", topics=topics)
        if rows:
            topics.extend(study_topics(pid))
        return research_pages.topics(topics) + empty(items)

    def finding_kind(row: dict[str, Any], prefix: str = "") -> str:
        return " " + badge(str(row["kind"]).replace("-", " ").replace("_", " ").capitalize(), "finding-kind", prefix, f' data-kind="{_text(row["kind"])}"', "finding-kind") if row.get("kind") else ""

    def event_location(row: dict[str, Any], prefix: str) -> str:
        place = places.get(row.get("place_id"), {})
        return ref(place["id"], prefix, place["name"]) if place else _text(row.get("place_wording") or "")

    def event_records(eid: str, prefix: str) -> str:
        """Only show sources cited for this event, including indirect evidence assessments."""
        cited = {}
        for claim_row in claims_by_subject.get(eid, ()):
            if claim_row["predicate"] == "sex":
                continue
            for cid in claim_row.get("citation_ids", ()):
                cited[cid] = None
            for assessment in evidence_by_claim.get(claim_row["id"], ()):
                cited[assessment["citation_id"]] = None
        items = []
        for cid in cited:
            record = citations.get(cid)
            if not record:
                continue
            source = sources[record["source_id"]]
            title = directories.short(record.get("record_title") or source["title"], 150)
            locator = directories.short(record.get("locator"), 120)
            description = " · ".join(part for part in (source["title"] if record.get("record_title") else "", locator) if part)
            items.append(
                '<div class="event-reference"><details><summary>Record detail</summary>'
                f'<p><strong>{_text(title)}</strong></p>'
                + (f'<p>{_text(description)}</p>' if description else "")
                + f'<p>Record date · {when(record.get("record_date"), missing="Date unrecorded")}</p></details>'
                + f'<a href="{prefix}{reference_pages[cid]}" aria-label="Open record · {_text(title)}">Open record</a></div>'
            )
        return "".join(items)

    def event(row: dict[str, Any], prefix: str = "", *, dossier: bool = False) -> str:
        location = event_location(row, prefix)
        date = when(row.get("date"), row.get("date_precision"))
        kind = _text(row["kind"])
        heading = (f'<strong class="event-date">{date}</strong><div class="event-entry"><strong>{kind}</strong>'
                   if dossier else f'<strong>{date} · {kind}</strong>')
        return (f'<li id="{_anchor(row["id"])}" data-event-id="{_text(row["id"])}">'
                + heading + (f' — {location}' if location else "")
                + (f'<p>{_text(row["description"])}</p>' if row.get("description") else "")
                + '<p>' + ", ".join(ref(pid, prefix) for pid in row.get("participant_ids", [])) + "</p>"
                + (event_records(row["id"], prefix) + "</div>" if dossier else "") + "</li>")

    def relationship(row: dict[str, Any], prefix: str = "") -> str:
        # The sentence already names a parent's or sibling's pedigree ("an adoptive father", "half-siblings").
        named = str(row["kind"]).casefold() in PARENT_KINDS or "half" in str(row.get("pedigree") or "").casefold()
        role = f' <span class="meta">({_text(row["pedigree"])})</span>' if row.get("pedigree") and not named else ""
        words, a, b = relation_words(row)
        direct = assessment_table(row, prefix) if evidence_by_claim.get(row["id"]) else ""
        return f'<li id="{_anchor(row["id"])}">{_text(words).replace("{a}", ref(a, prefix)).replace("{b}", ref(b, prefix))}{role}{metadata(row, prefix, relationship=True)}{change_notes(row["id"], prefix)}' + ("<p>Claims: " + ", ".join(ref(cid, prefix) for cid in row["claim_ids"]) + "</p>" if row.get("claim_ids") else "") + direct + "</li>"

    def claim(row: dict[str, Any], prefix: str = "") -> str:
        parts = [f'<article class="record-card card" id="{_anchor(row["id"])}"><h3>{_text(row["predicate"])}: {_text(row["value"])}</h3>{metadata(row, prefix)}{change_notes(row["id"], prefix)}', f'<p>Subject: {ref(row["subject_id"], prefix)}</p>']
        if row.get("rationale"):
            parts.append(f'<p>{_text(row["rationale"])}</p>')
        parts.append(assessment_table(row, prefix))
        return "".join(parts) + "</article>"

    def assessment_table(row: dict[str, Any], prefix: str) -> str:
        supporting = evidence_by_claim[row["id"]]
        # One row per assessment, in the claim's citation order; a cited record
        # nobody has assessed yet still gets a row, so the gap is visible.
        cited = [cid for cid in row.get("citation_ids", []) if cid in citations]
        pairs = [(cid, e) for cid in cited for e in ([e for e in supporting if e["citation_id"] == cid] or [None])]
        pairs += [(e["citation_id"], e) for e in supporting if e["citation_id"] not in cited]
        rows = []
        for cid, e in pairs:
            found = citations.get(cid, {})
            record = ref(cid, prefix, sources.get(found.get("source_id"), {}).get("title", found.get("source_id", cid)))
            if found.get("locator"):
                record += f'<br><span class="meta">{_text(found["locator"])}</span>'
            if quality_parts(found):
                record += f'<br><span class="record-quality">{record_quality(found, prefix)}</span>'
            says = (_text(found["abstract"]) if found.get("abstract") else
                    f'<q>{_text(found.get("quotation") or found["transcription"])}</q>' if found.get("quotation") or found.get("transcription") else "—")
            assessed = (f'<strong>{"Supports" if e["supports"] else "Challenges"}</strong>: {_text(e["assessment"])}{metadata(e, prefix)}'
                        if e else '<span class="meta">Not yet assessed</span>')
            limit = _text(e["limitation"]) if e and e.get("limitation") else "—"
            rows.append((f'<tr id="{_anchor(e["id"])}">' if e else "<tr>") + f'<td data-label="Record">{record}</td><td data-label="What it says">{says}</td>'
                        f'<td data-label="Assessment">{assessed}</td><td data-label="Limitation">{limit}</td></tr>')
        return ('<div class="table-wrap"><table class="evidence-table"><caption>Records and assessments</caption><thead><tr><th scope="col">Record</th>'
                     '<th scope="col">What it says</th><th scope="col">Assessment</th><th scope="col">Limitation</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
                     if rows else '<p class="empty-state">No public records cited.</p>')

    def link_reason(row: dict[str, Any], prefix: str) -> str:
        """Why a family link is shown: its own rationale, else its first linked
        claim's, and the records those claims cite. Nothing is supplied for a blank."""
        linked = [claims_by_id[cid] for cid in row.get("claim_ids", []) if cid in claims_by_id]
        reason = row.get("rationale") or next((c["rationale"] for c in linked if c.get("rationale")), None)
        cited = list(dict.fromkeys(cid for c in linked for cid in [*c.get("citation_ids", []), *(e["citation_id"] for e in evidence_by_claim[c["id"]])]
                                   if cid in citations))
        more = len(cited) - 5
        direct = evidence_by_claim.get(row["id"], [])
        assessment_link = (f'<p class="meta"><a href="#{_anchor(row["id"])}">Read the evidence for this link ({len(direct)})</a></p>'
                           if direct else "")
        return (assessment_link + (f'<p class="meta link-reason"><strong>Reason:</strong> {_text(reason)}</p>' if reason else "")
                + (f'<p class="meta link-records">Supporting records: ' + ", ".join(record_link(cid, prefix) for cid in cited[:5])
                   + (f" and {more:,} more" if more > 0 else "") + "</p>" if cited else "")
                + (f'<details class="link-records-more"><summary>Show {more:,} additional supporting records</summary>'
                   f'<p class="meta">Additional supporting records: '
                   + ", ".join(record_link(cid, prefix) for cid in cited[5:])
                   + "</p></details>" if more > 0 else ""))

    def person_item(pid: str, role: str, row: dict[str, Any] | None, prefix: str, extra: str = "") -> str:
        span = lifespan(pid)
        # Only current birth fathers belong in the biography's opening question.
        marker = " data-birth-father" if role == "Father" and row and not rejected(row) else ""
        return (f'<li><span class="family-role"{marker}>{_text(role)}</span> {ref(pid, prefix)}' + (f' <span class="meta">{_text(span)}</span>' if span else "")
                + (metadata(row, prefix, relationship=True) + change_notes(row["id"], prefix) + link_reason(row, prefix) if row else "") + extra + "</li>")

    def rejected(row: dict[str, Any]) -> bool:
        """A link assessed evidence contradicts: disproved, or a project grade counted as disproved.
        The family section, its competing-parents notice and the opening sentence all use this."""
        return row.get("confidence") == "disproved" or config.grades.get(str(row.get("grade")), {}).get("confidence") == "disproved"

    def kin(pid: str) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]], list[dict[str, Any]]]:
        """Parent, partner and child links in the order the family section lists them."""
        return (sorted(parents_of[pid], key=lambda r: (person_name(r["object_id"]), r["id"])),
                sorted(partners_of[pid], key=lambda item: (person_name(item[1]), item[0]["id"])),
                sorted(children_of[pid], key=lambda r: (birth_order[r["subject_id"]], person_name(r["subject_id"]))))

    def shared_parents(pid: str) -> dict[str, set[str]]:
        """List the public parent links behind each sibling shown on a dossier."""
        common: dict[str, set[str]] = defaultdict(set)
        for parent in {r["object_id"] for r in parents_of[pid] if not rejected(r)}:
            for row in children_of[parent]:
                if row["subject_id"] != pid and not rejected(row):
                    common[row["subject_id"]].add(parent)
        return common

    def family(pid: str) -> str:
        """Parents, partners, children and siblings, each with its own recorded label.
        Rejected links leave those lists for one list of their own, kept with their reasons."""
        prefix = "../"
        all_parents, all_partners, all_children = kin(pid)
        parents = [r for r in all_parents if not rejected(r)]
        set_apart = [person_item(r["object_id"], parent_role(r, sex.get(r["object_id"])), r, prefix) for r in all_parents if rejected(r)]
        sections = []
        items = [person_item(r["object_id"], parent_role(r, sex.get(r["object_id"])), r, prefix) for r in parents]
        by_birth = [r for r in parents if str(r.get("pedigree") or "birth").casefold() == "birth"
                    and str(r["kind"]).casefold() != "adoptive_parent"]
        fathers = {r["object_id"] for r in by_birth if parent_role(r, sex.get(r["object_id"])) == "Father"}
        mothers = {r["object_id"] for r in by_birth if parent_role(r, sex.get(r["object_id"])) == "Mother"}
        competing = ""
        if len(fathers) > 1 or len(mothers) > 1 or len({r["object_id"] for r in by_birth}) > 2:
            competing = ('<p class="note" data-competing-parents>Competing parent records: more parents are recorded than one person can have by birth. '
                         'Each link keeps its own label until research resolves it. <a href="../evidence.html#alternatives">About alternatives</a></p>')
        sections.append("<h3>Parents</h3>" + competing + empty(items, "No public parents recorded."))
        partner_items = []
        for row, other in all_partners:
            shared = [e for e in events_by_person[pid] if e["kind"] in FAMILY_EVENTS
                      and other in e.get("participant_ids", []) and other not in e.get("non_principal_ids", [])]
            extra = "".join(f'<p class="meta">{_text(e["kind"].capitalize())}: {when(e.get("date"), e.get("date_precision"), "date unknown")}' + (f' · {_text(places[e["place_id"]]["name"])}' if e.get("place_id") in places else "") + "</p>" for e in shared)
            (set_apart if rejected(row) else partner_items).append(person_item(other, "Spouse or partner", row, prefix, extra))
        sections.append("<h3>Spouses and partners</h3>" + empty(partner_items, "No public spouses or partners recorded."))
        child_items = []
        for r in all_children:
            (set_apart if rejected(r) else child_items).append(person_item(r["subject_id"], child_role(r, sex.get(r["subject_id"])), r, prefix))
        sections.append("<h3>Children</h3>" + empty(child_items, "No public children recorded."))
        siblings = shared_parents(pid)
        # A recorded sibling link is symmetric like a partner link; a rejected
        # one is set apart with the other rejected links.
        recorded: dict[str, dict[str, Any]] = {}
        for row, other in sorted(siblings_of[pid], key=lambda item: item[0]["id"]):
            if rejected(row):
                half = "half" in str(row["kind"]).casefold() or "half" in str(row.get("pedigree") or "").casefold()
                set_apart.append(person_item(other, "Recorded half-sibling" if half else "Recorded sibling", row, prefix))
            else:
                recorded.setdefault(other, row)
        sibling_items = []
        for sibling in sorted(set(siblings) | set(recorded), key=lambda s: (birth_order[s], person_name(s), s)):
            shared, row = siblings.get(sibling, set()), recorded.get(sibling)
            in_common = "two recorded parents in common" if len(shared) >= 2 else "shares a recorded parent"
            if row is None:
                role = f"Sibling ({in_common})" if len(shared) >= 2 else "Shares a recorded parent"
            else:
                half = "half" in str(row["kind"]).casefold() or "half" in str(row.get("pedigree") or "").casefold()
                role = (f"{'Half-sibling' if half else 'Sibling'} (recorded link; {in_common})" if shared
                        else "Recorded half-sibling" if half else "Recorded sibling")
            sibling_items.append(person_item(sibling, role, row, prefix))
        sections.append("<h3>Siblings</h3>" + empty(sibling_items, "No public siblings recorded."))
        if set_apart:
            sections.append('<h3>Rejected and superseded links</h3><p class="meta">Assessed evidence contradicts these links. '
                            'They are kept, with their reasons, so the reasoning stays visible.</p><ul class="record-list rejected-links">' + "".join(set_apart) + "</ul>")
        return '<section class="family-summary" aria-labelledby="family-heading"><h2 id="family-heading">Family</h2>' + "".join(sections) + "</section>"

    # A large site's person menus are filled by the script from the shared data.
    options = '<option value="">Choose a person</option>' + ("" if compact_people else "".join(f'<option value="{_text(pid)}">{_text(person_name(pid))}</option>' for pid in people))
    browse_people = (f'<p>All {len(people):,} people are listed in the <a href="catalogue.html">catalogue</a>; each has a page of their own.</p>'
                     if compact_people else empty([f'<li>{ref(pid)}</li>' for pid in people]))
    def catalogue_kin(pid: str) -> dict[str, list[tuple[dict[str, Any], str, str]]]:
        """Spouses, fathers and mothers as (link, relative, role): rejected links left out, each relative once, in name order.
        A parent is placed by their recorded sex; a parent without one is listed as "Parent" under Father."""
        order = lambda item: (person_name(item[1]), item[0]["id"])
        found: dict[str, list[tuple[dict[str, Any], str, str]]] = {"spouses": [], "fathers": [], "mothers": []}
        seen: set[str] = set()
        for row, other in sorted(((r, o) for r, o in partners_of[pid] if o in people and o != pid and not rejected(r)), key=order):
            if other not in seen:
                seen.add(other)
                found["spouses"].append((row, other, ""))
        seen = set()
        for row, other in sorted(((r, r["object_id"]) for r in parents_of[pid] if r["object_id"] in people and r["object_id"] != pid and not rejected(r)), key=order):
            if other not in seen:
                seen.add(other)
                role = parent_role(row, sex.get(other))
                column = "mothers" if role.casefold().endswith("mother") else "fathers"
                found[column].append((row, other, "" if role == column[:-1].capitalize() else role))
        return found

    def catalogue_vital(pid: str, kind: str) -> tuple[str, str]:
        """The first recorded birth or death: its date as written, and its place."""
        event = vital_event(events_by_person[pid], kind, proxies=False) or {}
        place = places.get(event.get("place_id"), {}).get("name") or event.get("place_wording")
        return event.get("date") or "", place or ""

    pending_cache: list[dict[str, list[dict[str, Any]]]] = []  # worked out once, on first use

    def pending_updates() -> dict[str, list[dict[str, Any]]]:
        """Per public person, their pending relationship changes (see catalogue_facets for what is pending and each action),
        in case order, as {"relation", "action", "after", "significance", "estimate"} from that person's side of the link.
        ``estimate`` is the link's recorded percentage while the change leaves the link where it now stands."""
        if pending_cache:
            return pending_cache[0]
        pending: dict[str, list[dict[str, Any]]] = {}
        pending_cache.append(pending)
        sexes = {pid: {"f": "F", "female": "F", "m": "M", "male": "M"}.get(value.casefold(), value) for pid, value in sex.items()}
        def side(row: dict[str, Any], pid: str) -> str:
            kind = str(row["kind"]).casefold()
            if kind in PARENT_KINDS:
                if row["object_id"] == pid:
                    return "child"
                other = sexes.get(row["object_id"])
                return "father" if kind == "father" or (kind != "mother" and other == "M") else "mother" if kind == "mother" or other == "F" else "parent"
            return "spouse" if kind in PARTNER_KINDS else "sibling" if kind in SIBLING_KINDS else kind
        disproved = lambda value: value == "disproved" or config.grades.get(str(value), {}).get("confidence") == "disproved"
        for finding in project["findings"]:
            if str(finding.get("status") or "").casefold() in ("reviewed", "applied"):
                continue
            links = [(change, relationships_by_id[change["record_id"]]) for change in finding.get("changes", []) if change.get("record_id") in relationships_by_id]
            dropped = {(row["subject_id"], side(row, row["subject_id"])) for change, row in links if change.get("before") and disproved(change.get("after"))}
            for change, row in links:
                action = "regrade" if change.get("before") else "replace" if (
                    re.search(r"\breplac", str(change.get("note") or ""), re.I) or (row["subject_id"], side(row, row["subject_id"])) in dropped) else "add"
                current = row.get("grade") or str(row.get("confidence") or "unknown")
                estimate = row["estimate"] if isinstance(row.get("estimate"), int) and change["after"] == current else None
                significance = change.get("significance") if isinstance(change.get("significance"), int) else None
                for pid in dict.fromkeys((row["subject_id"], row["object_id"])):
                    if pid in people:
                        pending.setdefault(pid, []).append({"relation": side(row, pid), "action": action, "after": str(change["after"]),
                                                             "significance": significance, "estimate": estimate})
        return pending

    def update_note(pid: str, prefix: str = "") -> str:
        """Under a catalogue name: "Needs updated on WikiTree · significance 55" (the highest recorded) and a chip per pending change,
        "father now Documented 98%" for a new confidence, "father added" or "father replaced" for a new link; site.js's updateNote agrees."""
        changes = pending_updates().get(pid)
        if not changes:
            return ""
        top = max((c["significance"] for c in changes if c["significance"] is not None), default=None)
        line = f"Needs updated on {config.tree_name or 'the tree'}" + (f" · significance {top}" if top is not None else "")
        def words(c: dict[str, Any]) -> str:
            if c["action"] != "regrade":
                return f'{c["relation"]} {"added" if c["action"] == "add" else "replaced"}'
            return f'{c["relation"]} now {assessment_label(c["after"], config.grades)}' + (f' {c["estimate"]}%' if c["estimate"] is not None else "")
        return (f'<span class="update-line">{_text(line)}</span><span class="update-chips">'
                + "".join(badge(words(c), assessment_anchor(c["after"], config.grades), prefix, cls="update-chip") for c in changes) + "</span>")

    def catalogue_row(pid: str, prefix: str = "") -> str:
        """One person as the research table shows them; site.js's catalogueRow builds the same row from the shared data."""
        person = people[pid]
        shown = next(_tree_identifiers(person, config.tree_system), None)
        shown_id = shown["value"] if shown else pid
        kin = catalogue_kin(pid)
        identifier = _text(shown_id)
        if shown and (address := _profile_address(shown)):
            identifier = f'<a href="{_text(address)}" target="_blank" rel="noopener noreferrer">{identifier}</a>'
        cells = [f'<td>{ref(pid, prefix)}<span class="record-id">{identifier}</span>{update_note(pid, prefix)}</td>']
        words = [n["value"] for n in person.get("names", []) if n.get("value")] + [pid] + [i["value"] for i in person.get("external_ids", []) if i.get("value")]
        if person.get("display_name"):
            words.append(person["display_name"])
        for kind in ("birth", "death"):
            date, place = catalogue_vital(pid, kind)
            # Shading: a bounded or estimated date, a plain one, or none recorded.
            shade = "" if not year_of(date) else ' class="date-approx"' if APPROXIMATE_DATE.match(date) else ' class="date-exact"'
            cells += [f'<td{shade}>{_text(display_date(date) or "—")}</td>', f'<td>{_text(place or "—")}</td>']
        for column in ("spouses", "fathers", "mothers"):
            links = kin[column]
            items = "".join(f'<span class="kin">{ref(other, prefix)}' + (f'<span class="kin-role">{_text(role)}</span>' if role else "")
                            + metadata(row, prefix, relationship=True) + "</span>" for row, other, role in links)
            # Shading: every link shown documented or probable, or not.
            firm = ' class="kin-firm"' if links and all(row.get("confidence") in ("documented", "probable") for row, _, _ in links) else ""
            cells.append(f'<td{firm}>{items or "—"}</td>')
            words += [person_name(other) for _, other, _ in links]
        for e in events_by_person[pid]:
            place = places.get(e.get("place_id"), {}).get("name") or e.get("place_wording")
            words.append(f'{e["kind"]}: {e.get("date") or "date unknown"}' + (f' {place}' if place else ""))
        return (f'<tr data-person-id="{_text(pid)}" data-surname="{_text(canonical_surname(pid))}" data-search-text="{_text(" ".join(words))}">'
                + "".join(cells) + "</tr>")

    def catalogue_table(pids: list[str], prefix: str = "") -> str:
        # The script turns each heading into a sort button; data-sort names the ?sort= value.
        heads = "".join(f'<th scope="col" data-sort="{key}">{label}</th>' for key, label in (
            ("name", "Individual"), ("birth", "Birth"), ("birth-place", "Birth location"), ("death", "Death"), ("death-place", "Death location"),
            ("spouse", "Spouse(s)"), ("father", "Father"), ("mother", "Mother")))
        return (f'<div class="table-wrap"><table class="catalogue-table"><thead><tr>{heads}</tr></thead><tbody>'
                + "".join(catalogue_row(pid, prefix) for pid in pids) + '</tbody></table></div>')

    pages = _page_store(project)
    # Pages other than the fixed routes: (view, title).
    extra_titles: dict[str, tuple[str, str]] = {}
    # A single large register can have thousands of entries even in a project
    # with only a few sources. Assign their page addresses before rendering
    # any of the pages that link to a citation.
    citation_lists = {}
    for sid, entries in citations_by_source.items():
        if len(entries) <= (4 if compact_sources else 20):
            continue
        batches = directories.citation_pages(
            "sources/c-" + _key(sid), ((c["id"], citation(c, "../")) for c in entries))
        citation_lists[sid] = batches[0][0]
        title = sources[sid]["title"]
        for n, (path, items) in enumerate(batches):
            for cid, _ in items:
                record_routes[cid] = path + "#" + _anchor(cid)
            prev = directories.link("../" + batches[n-1][0], "← Previous") if n else ""
            more = directories.link("../" + batches[n+1][0], "Next →") if n+1 < len(batches) else ""
            nav = (f'<nav class="reader-pager" aria-label="Citations">{prev}'
                   f'<span>Page {n+1} of {len(batches)}</span>{more}</nav>') if prev or more else ""
            pages[path] = (directories.header("Citations", title, f"{len(entries):,} records in this source")
                           + f'<p>{ref(sid, "../", "Back to source")} · <a href="../records.html">Search records</a></p>'
                           + nav + empty(["<li>" + body + "</li>" for _, body in items]) + nav)
            extra_titles[path] = ("sources", f"Citations for {title}, page {n + 1}")
    # The home page is written once the family heads are known: home_page(), below.
    catalogue_search = '<h1>People catalogue</h1><label>Search people <input type="search" data-search placeholder="Name, ID or event"></label><p id="site-status" role="status"></p>'
    if compact_people:
        # The first page is written out; the script searches and pages everyone
        # from the shared data, and each later page has its own address.
        ordered = sorted(people, key=lambda pid: (person_name(pid).casefold(), pid))
        chunks = [ordered[i:i + CATALOGUE_PER_PAGE] for i in range(0, len(ordered), CATALOGUE_PER_PAGE)]
        page_url = lambda n: "catalogue.html" if n == 1 else f"catalogue/page-{n}.html"

        def catalogue_pages(prefix: str, current: int) -> str:
            return ('<nav class="catalogue-pages" aria-label="Catalogue pages" data-catalogue-pages><h2>Browse by name</h2><ol>'
                    + "".join(f'<li><a href="{prefix}{page_url(n)}"' + (' aria-current="page"' if n == current else "")
                              + f'>{_text(person_name(chunk[0]))} – {_text(person_name(chunk[-1]))}</a></li>' for n, chunk in enumerate(chunks, 1))
                    + "</ol></nav>")
        pages["catalogue.html"] = (catalogue_search + f'<div id="catalogue-results" data-catalogue data-total="{len(people)}">' + catalogue_table(chunks[0]) + '</div>'
                                   + catalogue_pages("", 1))
        for n, chunk in enumerate(chunks[1:], 2):
            pages[page_url(n)] = (f'<h1>People catalogue, page {n} of {len(chunks)}</h1><p>{len(people):,} people in name order. '
                                  '<a href="../catalogue.html">Search the catalogue</a>.</p>' + catalogue_table(chunk, "../") + catalogue_pages("../", n))
            extra_titles[page_url(n)] = ("people", f"People catalogue, page {n}")
    else:
        pages["catalogue.html"] = catalogue_search + '<div id="catalogue-results" data-catalogue>' + (catalogue_table(sorted(people, key=lambda pid: (person_name(pid).casefold(), pid))) if people else '<p class="empty-state">No public people are available.</p>') + '</div>'
    # The tree page is one workspace, as on the Glasgow site: a short title with the collection's counts, then the
    # stage (the person search, the view switch and the drawing) beside the selected person's profile, and a key.
    # The readable family list and the recorded connections are its text when scripts do not run.
    pages["tree.html"] = (
        '<div class="tree-intro"><h1>The family atlas</h1><!--tree:metrics--></div>'
        '<section class="tree-workspace" aria-label="Family tree"><div class="tree-stage"><div class="tree-toolbar">'
        '<label>Explore from <select id="tree-root">' + options + '</select></label></div><div id="tree-output"></div></div></section>'
        '<footer class="tree-legend"><span><i class="tree-line"></i>Parent link</span><span><i class="tree-line tree-line-uncertain"></i>Possible or unassessed</span>'
        '<span><i class="tree-line tree-line-partner"></i>Partners</span><span class="tree-legend-note">Each label describes the recorded assessment, not proof.</span>'
        '<a href="evidence.html">Reading the evidence ↗</a><a href="branches.html">Families &amp; branches</a></footer>'
        '<noscript><!--tree:families--><h2>Recorded family connections</h2>' + (
        f'<p>{len(project["relationships"]):,} recorded family connections. Each person\'s page lists their parents, partners, children and siblings with these labels, and <a href="branches.html">Families &amp; branches</a> groups them.</p>'
        if compact_relationships else empty([relationship(r) for r in project["relationships"]], "No public family connections recorded.")) + '</noscript>')
    timeline_list = lambda rows, prefix="": empty([event(e, prefix) for e in rows], "No public dated events recorded.").replace('class="record-list"', 'class="record-list timeline"', 1)
    if compact_events:
        # One page per decade; an event keeps its page as others are added.
        by_decade: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in events_sorted:
            by_decade[_decade(row)].append(row)
        decades = sorted((d for d in by_decade if d != "undated"), key=lambda d: int(d[:-1])) + (["undated"] if "undated" in by_decade else [])
        label = lambda d: "Events without a recorded year" if d == "undated" else d
        centuries: dict[str, list[str]] = defaultdict(list)
        for d in decades:
            centuries["Without a year" if d == "undated" else f"{int(d[:-1]) // 100 * 100}s"].append(d)
        index = "".join(f'<h2>{_text(century)}</h2><ul class="decade-list">' + "".join(
            f'<li><a href="timeline/{d}.html">{_text(label(d))}</a> <span class="meta">{len(by_decade[d]):,} event{"" if len(by_decade[d]) == 1 else "s"}</span></li>'
            for d in members) + "</ul>" for century, members in centuries.items())
        pages["timeline.html"] = (f'<h1>Timeline</h1><p>Recorded dates are preserved, including approximate and incomplete dates. {len(events_sorted):,} events, one page per decade.</p>'
                                  f'<div data-timeline data-total="{len(events_sorted)}">' + index + '</div>')
        for n, d in enumerate(decades):
            steps = "".join(link for link in (
                f'<a href="{decades[n - 1]}.html">← {_text(label(decades[n - 1]))}</a>' if n else "",
                f'<a href="{decades[n + 1]}.html">{_text(label(decades[n + 1]))} →</a>' if n + 1 < len(decades) else "") if link)
            nav = f'<nav class="pagination" aria-label="Timeline decades"><div>{steps}</div></nav>'
            pages[f"timeline/{d}.html"] = (f'<h1>Timeline: {_text(label(d))}</h1><p>{len(by_decade[d]):,} event{"" if len(by_decade[d]) == 1 else "s"}. '
                                           'Recorded dates are preserved, including approximate and incomplete dates. <a href="../timeline.html">All decades</a>.</p>'
                                           + nav + timeline_list(by_decade[d], "../") + nav)
            extra_titles[f"timeline/{d}.html"] = ("timeline", f"Timeline: {label(d)}")
    else:
        pages["timeline.html"] = '<h1>Timeline</h1><p>Recorded dates are preserved, including approximate and incomplete dates.</p><div data-timeline>' + timeline_list(events_sorted) + '</div>'
    # A place's people are its events' participants and anyone listing one of
    # those events as their own, as on the place's page.
    place_people = {pid: {person_id for e in events_by_place.get(pid, []) for person_id in set(e.get("participant_ids", [])) | event_owners[e["id"]]
                          if person_id in people} for pid in places}
    place_region = {p["id"]: region for region, members in regions.items() for p in members}
    busiest = lambda p: (-len(place_people[p["id"]]), -len(events_by_place.get(p["id"], [])), str(p["name"]).casefold(), p["id"])
    place_cards = lambda items: '<ul class="place-cards">' + "".join(items) + "</ul>"

    def place_item(p: dict[str, Any], prefix: str = "", *, canonical: bool = True) -> str:
        """A place's summary card. Its events are listed on its own page, so a busy place adds one card, not its events."""
        here, who, region = events_by_place.get(p["id"], []), place_people[p["id"]], place_region[p["id"]]
        years = sorted(y for e in here if (y := year_of(e.get("date"))))
        facts = [region] if region != UNPLACED_REGION else []
        if here:
            facts += [f'{len(who):,} {"person" if len(who) == 1 else "people"}', f'{len(here):,} event{"" if len(here) == 1 else "s"}']
            facts += [f"{years[0]}" if years[0] == years[-1] else f"{years[0]}–{years[-1]}"] if years else []
        else:
            facts.append("No public events recorded")
        names = sorted(Counter(canonical_surname(i) for i in who if canonical_surname(i)).items(), key=lambda item: (-item[1], item[0].casefold()))
        pills = ('<p class="place-surnames"><span class="sr-only">Surnames: </span>' + "".join(
            f'<a class="pill" href="{prefix}catalogue.html?surname={_text(quote(n))}">{_text(n)}</a>' for n, _ in names[:PLACE_CARD_SURNAMES])
            + (f'<span class="meta">and {len(names) - PLACE_CARD_SURNAMES:,} more</span>' if len(names) > PLACE_CARD_SURNAMES else "") + "</p>") if names else ""
        coords = p.get("latitude") is not None and p.get("longitude") is not None
        details = f'{p["latitude"]}, {p["longitude"]}' if coords else "Coordinates not supplied"
        if coords and p.get("precision"):
            details += f' · located to {p["precision"]} level' if p["precision"] != "exact" else " · exact location"
        name = f'<a href="{prefix}{place_urls[p["id"]]}">{_text(p["name"])}</a>' if p["id"] in place_urls else _text(p["name"])
        anchor = f' id="{_anchor(p["id"])}"' if canonical else ""
        return f'<li class="place-card"{anchor}><h3>{name}</h3><p class="place-facts">{_text(" · ".join(facts))}</p>{pills}<p class="meta">{_text(details)}</p></li>'

    points, place_rows = [], []
    region_rows = []
    located_count = 0
    for region in region_order:
        members = regions[region]
        region_events = [e for p in members for e in events_by_place[p["id"]]]
        region_people = {pid for e in region_events for pid in e.get("participant_ids", []) if pid in people}
        located = sum(1 for p in members if p.get("latitude") is not None and p.get("longitude") is not None)
        located_count += located
        target = region_pages[region][0] if compact_places else "#" + _anchor("region:" + region)
        region_rows.append(f'<tr><td><a href="{target}">{_text(region)}</a></td><td>{len(members)}</td><td>{located}</td><td>{len(region_events)}</td><td>{len(region_people)}</td></tr>')
    if compact_places:
        # Each region has pages of its own; the map is drawn by the script from the shared data.
        for region in region_order:
            urls = region_pages[region]
            for n, url in enumerate(urls):
                chunk = regions[region][n * PLACES_PER_PAGE:(n + 1) * PLACES_PER_PAGE]
                nav = ('<nav class="pagination" aria-label="Pages for this region"><div>' + "".join(
                    f'<a href="{other.split("/")[1]}"' + (' aria-current="page"' if other == url else "") + f'>Page {i + 1}</a>' for i, other in enumerate(urls)) + "</div></nav>") if len(urls) > 1 else ""
                page_note = f", page {n + 1} of {len(urls)}" if len(urls) > 1 else ""
                pages[url] = (f'<h1>Places: {_text(region)}</h1><p>{len(regions[region]):,} place{"" if len(regions[region]) == 1 else "s"}{page_note}, '
                              'grouped by the last part of each place name as recorded. <a href="../places.html">All countries and regions</a>.</p>'
                              + nav + place_cards([place_item(p, "../") for p in chunk]) + nav)
                extra_titles[url] = ("map", f"Places: {region}" + (f", page {n + 1}" if n else ""))
        located_note = (f'<p>{located_count:,} of {len(project["places"]):,} places have supplied coordinates. The map needs JavaScript; '
                        'each region\'s page lists the coordinates.</p>' if located_count else "<p>No coordinates supplied.</p>")
        map_block = f'<div id="map-output">{located_note}</div>'
        # The places page opens with the busiest places; every place is on its region's pages.
        featured, size = [], 0
        for p in sorted(project["places"], key=busiest)[:PLACE_CARDS]:
            item = place_item(p, canonical=False)  # its anchor is on its region's page
            size += len(item)
            if featured and size > PLACE_CARD_BYTES:
                break
            featured.append(item)
        place_rows.append('<h2>Places with the most people</h2><p class="meta">Every place is listed on its country or region\'s pages, linked above.</p>'
                          + place_cards(featured))
    else:
        for region in region_order:
            items = []
            for p in regions[region]:
                if p.get("latitude") is not None and p.get("longitude") is not None:
                    x, y = (p["longitude"] + 180) * 960 / 360, (90 - p["latitude"]) * 480 / 180
                    broad = p.get("precision") in BROAD_PRECISIONS
                    points.append(f'<a href="#{_anchor(p["id"])}"><circle cx="{x:.3f}" cy="{y:.3f}" r="{9 if broad else 5}"' + (' class="broad"' if broad else "") + f'><title>{_text(p["name"])}</title></circle></a>')
            items = [place_item(p) for p in sorted(regions[region], key=busiest)]
            place_rows.append(f'<section class="place-region" id="{_anchor("region:" + region)}"><h2>{_text(region)}</h2>' + place_cards(items) + '</section>')
        map_block = ('<div id="map-output"><svg class="place-map" viewBox="0 0 960 480" role="img" aria-label="Places with supplied coordinates"><rect width="960" height="480" fill="#e8efec"/><image href="assets/world.svg" width="960" height="480"/><path d="M0 240H960M480 0V480" stroke="#a8b9af"/>'
                     + "".join(points) + '</svg></div>' + ("<p>No coordinates supplied.</p>" if not points else ""))
    summary_table = ('<h2>By country or region</h2><p class="meta">Grouped by the last part of each place name as recorded.</p><div class="table-wrap"><table><thead><tr><th>Country or region</th><th>Places</th><th>With coordinates</th><th>Events</th><th>People</th></tr></thead><tbody>'
                     + "".join(region_rows) + '</tbody></table></div>') if len(region_rows) > 1 or compact_places else ""
    # The script adds a region menu and a place-or-surname search above the cards; without it the cards and region pages are the list.
    total = len(project["places"])
    shown = f" · the {len(featured):,} with the most people shown" if compact_places and len(featured) < total else ""
    finder = (f'<div class="place-filter" data-place-filter data-unplaced="{_text(UNPLACED_REGION)}"></div>'
              f'<p class="result-count" id="place-count" role="status">{total:,} place{"" if total == 1 else "s"}{shown}</p>') if total else ""
    finder = f'<section class="place-search-panel" aria-label="Search places">{finder}</section>' if finder else ""
    place_navigation = (
        '<nav class="reader-links" aria-label="Browse places">'
        + ('<a href="#places-a-z">All places A–Z</a> · ' if total else "")
        + '<a href="#place-overview">Coordinate overview</a> · <a href="map.html">Map record associations</a> · '
        '<a href="advanced-map.html">Compare journeys</a></nav>'
    )
    pages["places.html"] = (
        '<p class="eyebrow">Families &amp; places</p><h1>Research places</h1>'
        + (f'<p class="lead">Search {total:,} place{"" if total == 1 else "s"} associated with the people and records in this collection.</p>' if total else "")
        + finder
        + ('<div data-place-cards>' + "".join(place_rows) + '</div>' if place_rows else empty([]))
        + place_navigation
        + editorial.place_alphabet(places, place_people, place_region, record_routes, compact_places)
        + '<h2 id="place-overview">Coordinate overview</h2>'
        + '<p class="meta">This offline map uses supplied coordinates only. No geocoding or external map service is used. '
        '<a href="https://www.naturalearthdata.com/">Natural Earth</a> supplies the public domain basemap.</p>'
        + map_block + summary_table
    )
    def cited_for(sid: str) -> tuple[dict[str, list[str]], list[dict[str, Any]], list[dict[str, Any]]]:
        """The public people (with claim predicates), findings and family links resting on a source's citations."""
        claimed: dict[str, dict[str, Any]] = {}
        found: dict[str, dict[str, Any]] = {}
        for c in citations_by_source[sid]:
            claimed.update(claims_by_citation[c["id"]])
            found.update((f["id"], f) for f in findings_by_citation[c["id"]])
        who: dict[str, dict[str, None]] = defaultdict(dict)
        links: dict[str, dict[str, Any]] = {}
        for c in citations_by_source[sid]:
            links.update(links_by_citation[c["id"]])
        for row in claimed.values():
            if row.get("predicate") == "sex":  # never listed as a claim on the site either
                continue
            subject = row["subject_id"]
            # A claim about an event is shown on its people's pages, so it is cited for them.
            if subject in events_by_id:
                subjects = set(events_by_id[subject].get("participant_ids", [])) | event_owners[subject]
            else:
                subjects = {subject}
            for pid in subjects & people.keys():
                who[pid][str(row["predicate"])] = None
            for rel in [*relationships_by_claim[row["id"]], *([relationships_by_id[subject]] if subject in relationships_by_id else [])]:
                links[rel["id"]] = rel
        ordered = sorted(who, key=lambda pid: (person_name(pid).casefold(), pid))
        return ({pid: list(who[pid]) for pid in ordered}, list(found.values()),
                sorted(links.values(), key=lambda r: (person_name(r["subject_id"]).casefold(), r["id"])))

    support = {sid: cited_for(sid) for sid in sources}

    def capped(items: list[str], noun: str) -> str:
        # A source cited hundreds of times stays short; each person's page has the rest.
        more = len(items) - CITED_FOR_LIMIT
        return ('<ul>' + "".join(items[:CITED_FOR_LIMIT]) + "</ul>"
                + (f'<p class="meta">and {more:,} more {noun}</p>' if more > 0 else ""))

    def source_card(src: dict[str, Any], prefix: str = "", level: int = 2) -> str:
        link = _url(src.get("url"))
        fields = "".join(f'<p><strong>{_text(k.replace("_", " ").capitalize())}:</strong> {_text(src[k])}</p>' for k in ("author", "publication", "source_type", "repository", "access_note", "licence") if src.get(k))
        who, found, links = support[src["id"]]
        uses = []
        if who:
            uses.append("<dt>People</dt><dd>" + capped([f'<li>{ref(pid, prefix)} <span class="meta">— {_text(", ".join(predicates))}</span></li>' for pid, predicates in who.items()], "people") + "</dd>")
        if found:
            uses.append("<dt>Findings</dt><dd>" + capped([f'<li>{ref(f["id"], prefix, f["conclusion"])}</li>' for f in found], "findings") + "</dd>")
        if links:
            uses.append("<dt>Family links</dt><dd>" + capped([f'<li>{ref(r["id"], prefix, relation_text(r))}</li>' for r in links], "family links") + "</dd>")
        sub = f"h{level + 1}"
        entries = citations_by_source[src["id"]]
        if path := citation_lists.get(src["id"]):
            reading = f'<p><a href="{prefix}{path}">Browse all {len(entries):,} citations</a></p>'
        else:
            reading = empty(["<li>" + citation(c, prefix) + "</li>" for c in entries])
        if descriptions := by_source.get(src["id"]):
            items = "".join("<li>" + _text(" · ".join(filter(None, (r.get("date"), r["title"], r.get("locator"), r.get("place_wording")))))
                            + "</li>" for r in descriptions[:8])
            reading += f'<{sub}>Uncited records</{sub}><ul>{items}</ul>'
            if len(descriptions) > 8:
                reading += (f'<p><a href="{prefix}source-records.html?source={quote(src["id"], safe="")}">'
                            f'Browse all {len(descriptions):,} entries for this source</a></p>')
        return (f'<article class="record-card card" data-source-id="{_text(src["id"])}" id="{_anchor(src["id"])}"><h{level}>{_text(src["title"])}</h{level}>{fields}' + (f'<p><a href="{_text(link)}" rel="noreferrer">Open original source</a></p>' if link else "")
                + (f'<{sub}>Cited for</{sub}><dl class="cited-for">' + "".join(uses) + "</dl>" if uses else "")
                + f'<{sub}>Citations</{sub}>' + reading + '</article>')

    # Sources by record type, as recorded in ``source_type``. Types written in
    # different styles ("Parish register", "parish-register") are one type, and
    # [source_types.<key>] in genealogy.toml may give a type a label and a caution.
    type_wording = {_slug(key): value for key, value in config.source_types.items()}
    by_type: dict[str, list[str]] = defaultdict(list)
    for sid in (sources_ordered if compact_sources else sources):
        by_type[_slug(str(sources[sid].get("source_type") or "")) or "unknown"].append(sid)
    type_order = sorted(by_type, key=lambda t: (-len(by_type[t]), t))

    def type_label(slug: str) -> str:
        if type_wording.get(slug, {}).get("label"):
            return type_wording[slug]["label"]
        raw = Counter(str(sources[sid].get("source_type") or "unknown") for sid in by_type[slug]).most_common(1)[0][0]
        return raw[:1].upper() + raw[1:]

    def type_note(slug: str) -> str:
        note = type_wording.get(slug, {}).get("note")
        return f'<p class="note source-type-note"><strong>Reading these records:</strong> {_text(note)}</p>' if note else ""

    type_pages = {slug: [f"sources/type-{slug}.html" if n == 0 else f"sources/type-{slug}--{n + 1}.html"
                         for n in range(-(-len(by_type[slug]) // SOURCES_PER_PAGE))] for slug in type_order} if compact_sources else {}
    grouped = compact_sources or len(by_type) > 1 or any(slug in type_wording for slug in by_type)
    type_rows, source_sections, collection_pages = [], {}, []
    for slug in type_order:
        members = by_type[slug]
        cited_people = {pid for sid in members for pid in support[sid][0]}
        target = type_pages[slug][0] if compact_sources else f"#type-{slug}"
        source_sections[slug] = target if compact_sources else "sources.html" + (target if grouped else "")
        if directory_urls:
            guide = source_collections.Collection(slug, type_label(slug), source_sections[slug], members, type_note(slug))
            collection_pages.append(guide)
            target = source_sections[slug] = guide.path
        type_rows.append(f'<tr><td><a href="{target}">{_text(type_label(slug))}</a></td><td>{len(members):,}</td>'
                         f'<td>{sum(len(citations_by_source[sid]) for sid in members):,}</td><td>{len(cited_people):,}</td></tr>')
    type_table = ('<h2>By record type</h2><p class="meta">Grouped by each source\'s recorded type. People cited: public people with a claim resting on the type\'s citations.</p>'
                  '<div class="table-wrap"><table><thead><tr><th>Record type</th><th>Sources</th><th>Citations</th><th>People cited</th></tr></thead><tbody>'
                  + "".join(type_rows) + '</tbody></table></div>') if grouped and sources else ""
    sources_intro = '<h1>Sources and citations</h1><p>Consult original records when assessing a claim. A citation identifies the specific record or passage. Each source lists the people, findings and family links its citations support.</p>' + uncited_link + type_table
    if compact_sources:
        # The first page is written out; the script searches every source from the shared data.
        chunks = [sources_ordered[i:i + SOURCES_PER_PAGE] for i in range(0, len(sources_ordered), SOURCES_PER_PAGE)]

        def source_page_nav(prefix: str, current: int) -> str:
            return ('<nav class="catalogue-pages" aria-label="Source pages" data-source-pages><h2>Browse by title</h2><ol>'
                    + "".join(f'<li><a href="{prefix}{source_page_url(n)}"' + (' aria-current="page"' if n == current else "")
                              + f'>{_text(sources[chunk[0]]["title"])} – {_text(sources[chunk[-1]]["title"])}</a></li>' for n, chunk in enumerate(chunks, 1))
                    + "</ol></nav>")
        pages["sources.html"] = (sources_intro + f'<div data-sources data-total="{len(sources)}">' + "".join(source_card(sources[sid]) for sid in chunks[0]) + '</div>'
                                 + source_page_nav("", 1))
        for n, chunk in enumerate(chunks[1:], 2):
            pages[source_page_url(n)] = (f'<h1>Sources and citations, page {n} of {len(chunks)}</h1><p>{len(sources):,} sources in title order. '
                                         '<a href="../sources.html">Search the sources</a>.</p>' + "".join(source_card(sources[sid], "../") for sid in chunk) + source_page_nav("../", n))
            extra_titles[source_page_url(n)] = ("sources", f"Sources, page {n}")
        # Each record type has pages of its own, in title order.
        for slug, urls in type_pages.items():
            label = type_label(slug)
            for n, url in enumerate(urls):
                chunk = by_type[slug][n * SOURCES_PER_PAGE:(n + 1) * SOURCES_PER_PAGE]
                nav = ('<nav class="pagination" aria-label="Pages for this record type"><div>' + "".join(
                    f'<a href="{other.split("/")[1]}"' + (' aria-current="page"' if other == url else "") + f'>Page {i + 1}</a>' for i, other in enumerate(urls)) + "</div></nav>") if len(urls) > 1 else ""
                page_note = f", page {n + 1} of {len(urls)}" if len(urls) > 1 else ""
                pages[url] = (f'<h1>Sources: {_text(label)}</h1>' + type_note(slug)
                              + f'<p>{len(by_type[slug]):,} source{"" if len(by_type[slug]) == 1 else "s"} of this type{page_note}, in title order. <a href="../sources.html">All sources and record types</a>.</p>'
                              + f'<p><a href="../records.html?type={slug}">Search records of this type</a></p>'
                              + nav + "".join(source_card(sources[sid], "../") for sid in chunk) + nav)
                extra_titles[url] = ("sources", f"Sources: {label}" + (f", page {n + 1}" if n else ""))
    elif grouped:
        pages["sources.html"] = sources_intro + '<div data-sources>' + "".join(
            f'<section class="source-type" id="type-{slug}" data-source-type="{_text(slug)}"><h2>{_text(type_label(slug))}</h2>' + type_note(slug)
            + f'<p><a href="records.html?type={slug}">Search records of this type</a></p>'
            + "".join(source_card(sources[sid], level=3) for sid in by_type[slug]) + '</section>' for slug in type_order) + '</div>'
    else:
        pages["sources.html"] = sources_intro + '<div data-sources>' + ("".join(source_card(src) for src in sources.values()) or '<p class="empty-state">No public sources recorded.</p>') + '</div>'
    # research.html leads with the work still open: a count strip, the open
    # questions as cards, then hypotheses, findings, the claims and the log.
    # A claim's full card lives on its subject's dossier; on a small site the
    # notebook keeps each claim (and each assessment) as a short anchored row
    # so links into research.html still land on it.
    outstanding_rows = lambda rows: sum(str(r.get("status", "open")).casefold() in OUTSTANDING for r in rows)
    research_by_id = {r["id"]: r for collection in ("questions", "findings", "hypotheses") for r in project[collection]}
    PRIORITY_ORDER = {"high": 0, "normal": 1, "low": 2}

    def research_counts() -> str:
        counts = [("open-questions", outstanding_rows(project["questions"]), "open question", "open questions"),
                  ("hypotheses", outstanding_rows(project["hypotheses"]), "open hypothesis", "open hypotheses"),
                  ("findings", outstanding_rows(project["findings"]), "draft finding", "draft findings"),
                  ("research-log", len(project["searches"]), "search logged", "searches logged")]
        return ('<nav class="research-counts" aria-label="Notebook sections"><ul>' + "".join(
            f'<li><a href="#{key}"><strong>{n:,}</strong> {one if n == 1 else many}</a></li>' for key, n, one, many in counts) + "</ul></nav>")

    def linked_label(rid: str) -> str:
        """A linked record by what it says, never by its id."""
        if rid in evidence_by_id:
            c = claims_by_id.get(evidence_by_id[rid].get("claim_id"))
            return f'Evidence for {c["predicate"]}: {c["value"]}' if c else "Evidence assessment"
        if rid in claims_by_id:
            return changed_label(rid)
        if rid in research_by_id:
            r = research_by_id[rid]
            return str(r.get("question") or r.get("statement") or r.get("conclusion"))
        return readable(rid)

    def question_card(row: dict[str, Any]) -> str:
        """An open question as a card: who it concerns, its plan, and what is linked to it."""
        related = list(dict.fromkeys(row.get("related_ids", [])))
        who = [rid for rid in related if rid in people_urls]
        in_studies = list(dict.fromkeys([rid for rid in related if rid in study_urls] + [s["id"] for s in studies_by_subject.get(row["id"], [])]))
        linked = [record_link(rid) if rid in citations else ref(rid, label=linked_label(rid))
                  for rid in related if rid not in people_urls and rid not in study_urls and rid in record_routes]
        # Hypotheses and findings about the same people, open ones first: the work a reader would check next.
        nearby = sorted(dict.fromkeys(r["id"] for pid in who for r in research_by_subject[pid] if "question" not in r and r["id"] not in related),
                        key=lambda rid: str(research_by_id[rid].get("status", "open")).casefold() not in OUTSTANDING)
        priority = str(row.get("priority") or "normal")
        rows_of = lambda label, refs: f'<p class="question-links"><strong>{label}:</strong> ' + " · ".join(refs) + "</p>" if refs else ""
        extra = [f"<li>{html}</li>" for html in linked] + [f'<li>{ref(rid, label=linked_label(rid))}{metadata(research_by_id[rid])}</li>' for rid in nearby[:QUESTION_RELATED]]
        more = len(nearby) - QUESTION_RELATED
        return (f'<li class="card question-card" id="{_anchor(row["id"])}" data-status="{_text(row.get("status", ""))}" data-priority="{_text(priority)}">'
                f'<p class="eyebrow">{_text(priority.replace("_", " ").capitalize())} priority</p><h3>{_text(row["question"])}</h3><p>{metadata(row).strip()}</p>'
                + rows_of("People", [ref(pid) for pid in who]) + rows_of("Study" if len(in_studies) == 1 else "Studies", [ref(sid, label=studies[sid]["title"]) for sid in in_studies if sid in studies])
                + question_next(row)
                + (f'<details class="question-evidence"><summary>Linked evidence and related research</summary><ul>{"".join(extra)}</ul>'
                   + (f'<p class="meta">{more:,} more on the people\'s own pages.</p>' if more > 0 else "") + "</details>" if extra else "")
                + "</li>")

    home = home_settings(config.raw.get("home", {}))

    def questions_section() -> str:
        rows = sorted(project["questions"], key=lambda r: (PRIORITY_ORDER.get(str(r.get("priority") or "normal").casefold(), 1), r["id"]))
        open_rows = [r for r in rows if str(r.get("status", "open")).casefold() in OUTSTANDING]
        closed = [f'<li id="{_anchor(r["id"])}" data-status="{_text(r.get("status", ""))}">{_text(r["question"])}{metadata(r)}'
                  + (' <span class="meta">' + " · ".join(ref(rid) for rid in dict.fromkeys(r.get("related_ids", [])) if rid in people_urls) + "</span>" if any(rid in people_urls for rid in r.get("related_ids", [])) else "")
                  + "</li>" for r in rows if r not in open_rows]
        # Keep a featured open question in sight when following the home page.
        # A resolved or withheld choice never displaces an outstanding question.
        featured = next((q for q in open_rows if q["id"] == home["featured_question"]), None)
        if featured:
            open_rows.remove(featured)
            open_rows.insert(0, featured)
        lead = ('<section class="question-board" aria-labelledby="open-questions"><div class="question-focus">'
                '<p class="eyebrow">Unresolved family history</p><h2 id="open-questions">Open questions</h2>')
        if open_rows:
            lead += ('<p class="question-intro">Follow the people, the evidence and the next record to check.</p>'
                     f'<ul class="question-cards">{question_card(open_rows[0])}</ul>')
        else:
            lead += '<p class="empty-state">No open research questions.</p>'
        lead += '</div>'
        if len(open_rows) > 1:
            lead += ('<div class="question-trails"><p class="eyebrow">Other open questions</p>'
                     '<p class="question-intro">Listed in priority order. Open the linked evidence to explore a possible answer.</p>'
                     f'<ul class="question-cards">{"".join(question_card(r) for r in open_rows[1:])}</ul></div>')
        return (lead + '</section>'
                + (f'<h3 id="closed-questions">Answered or closed questions</h3><ul class="record-list closed-questions">{"".join(closed)}</ul>' if closed else ""))

    def findings_section() -> str:
        rows = sorted(project["findings"], key=lambda r: (str(r.get("status", "open")).casefold() not in OUTSTANDING, r["id"]))
        outstanding = outstanding_rows(rows)
        if compact_findings:
            # The findings log and its archive hold every finding; the notebook keeps the open work.
            return (f'<h2 id="findings">Findings</h2><p class="result-count">{outstanding} of {len(rows):,} open or in draft. All findings are in the <a href="findings.html">findings log</a>.</p>'
                    + empty([f'<li data-status="{_text(r.get("status", ""))}">{ref(r["id"], label=r["conclusion"])}{metadata(r)}</li>' for r in rows if str(r.get("status", "open")).casefold() in OUTSTANDING], "No open or draft findings."))
        line = lambda r: " · ".join(part for part in (", ".join(ref(rid, label=linked_label(rid)) for rid in r.get("related_ids", []) if rid in record_routes),
                                                       ", ".join(ref(eid, label=linked_label(eid)) for eid in r.get("evidence_ids", []) if eid in record_routes)) if part)
        return ('<h2 id="findings">Findings</h2>' + (f'<p class="result-count">{outstanding} of {len(rows)} open or in draft. The <a href="findings.html">findings log</a> lists them by date.</p>' if rows else "")
                + empty([f'<li id="{_anchor(r["id"])}" data-status="{_text(r.get("status", ""))}"><h3>{_text(r["conclusion"])}</h3><p class="finding-meta">'
                         + (f'<span class="meta">{_text(r["recorded_on"])}</span>' if r.get("recorded_on") else "") + f'{metadata(r)}{finding_kind(r)}</p>{finding_details(r)}'
                         + (f'<p class="meta">{line(r)}</p>' if line(r) else "") + "</li>" for r in rows]).replace('class="record-list"', 'class="record-list findings-compact"', 1))

    def claim_row(c: dict[str, Any]) -> str:
        """A claim on research.html as one line, linked to its full card; its assessments keep their anchors."""
        home = people_urls[c["subject_id"]]
        assessed = [f'<a id="{_anchor(e["id"])}" href="{home}#{_anchor(e["id"])}">{"Supports" if e.get("supports", True) else "Challenges"}: '
                    + _text(sources.get(citations.get(e.get("citation_id"), {}).get("source_id"), {}).get("title", "a cited record")) + "</a>" for e in evidence_by_claim[c["id"]]]
        return (f'<li id="{_anchor(c["id"])}"><a href="{home}#{_anchor(c["id"])}">{_text(c["predicate"])}: {_text(c["value"])}</a>{metadata(c)}{change_notes(c["id"])}'
                + ('<span class="claim-assessments meta">' + "; ".join(assessed) + "</span>" if assessed else "") + "</li>")

    def claims_section() -> str:
        shown = [c for c in project["claims"] if c.get("predicate") != "sex"]
        if compact_claims:
            return ('<h2 id="claims">Claims</h2>' + f'<p>{len(project["claims"]):,} claims. Each is shown, with its citations and evidence, on the page of the person it concerns.</p>'
                    + "".join(claim(c) for c in shown if c["id"] not in home_of))
        if not shown:
            return '<h2 id="claims">Claims</h2><p>No public claims recorded.</p>'
        by_person: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in shown:
            if c["subject_id"] in people_urls:
                by_person[c["subject_id"]].append(c)
        order = sorted(by_person, key=lambda pid: (person_name(pid).casefold(), pid))
        groups = "".join(f'<details class="claims-person"><summary>{_text(person_name(pid))} <span class="meta">· {len(by_person[pid])} claim{"" if len(by_person[pid]) == 1 else "s"}</span></summary>'
                         f'<p class="meta">Full records and assessments are on {ref(pid, label=person_name(pid) + chr(8217) + "s page")}.</p><ul class="claim-rows">'
                         + "".join(claim_row(c) for c in by_person[pid]) + "</ul></details>" for pid in order)
        return ('<h2 id="claims">Claims</h2>' + f'<p>{len(shown):,} claim{"" if len(shown) == 1 else "s"} about {len(order):,} {"person" if len(order) == 1 else "people"}, grouped by person. '
                'Each is shown in full, with its records and assessments, on the page of the person it concerns.</p>'
                + groups + "".join(claim(c) for c in shown if c["subject_id"] not in people_urls))

    pages["research.html"] = ('<header class="research-head"><p class="eyebrow">Research notebook</p>'
                              '<h1>Questions we are working on</h1><p class="lead">Start with the open questions, then follow the proposed answers, findings and searches. '
                              '<a href="evidence.html">Reading the evidence</a>.</p></header>' + research_counts() + questions_section()
                              + editorial.research_routes(routes)
                              + hypotheses_section(sorted(project["hypotheses"], key=lambda r: (str(r.get("status", "open")).casefold() not in OUTSTANDING, r["id"])), outstanding_rows(project["hypotheses"]))
                              + findings_section() + claims_section())
    # Compare and connections: one GET form per page (?a=&b=, as a dossier's explore links write them), so the
    # menus still name both people without JavaScript; the script draws the result and adds swap and type-to-find.
    def record_label(rid: str) -> str:
        text = readable(rid)
        return text if len(text) <= 90 else text[:87].rstrip() + "…"

    def prose(text: str | None, prefix: str, scope: str, *, heading_offset=2) -> str:
        return render_prose(text, lambda rid: (prefix + record_routes[rid], record_label(rid)) if rid in record_routes else None, heading_offset=heading_offset, scope=scope)

    def subject_item(rid: str, prefix: str) -> str:
        span = lifespan(rid) if rid in people else ""
        return f'<li>{ref(rid, prefix, record_label(rid))}' + (f' <span class="meta">{_text(span)}</span>' if span else "") + "</li>"

    def study_meta(row: dict[str, Any], prefix: str = "") -> str:
        parts = [badge(status_label(row.get("status")) or "Draft", status_anchor(row.get("status") or "draft"), prefix, f' data-status="{_text(row.get("status", ""))}"')]
        if row.get("updated_on"):
            parts.append(f'<span class="meta">Updated {when(row["updated_on"])}</span>')
        return " ".join(parts)

    # Studies: a written account with its rationale, conclusion and linked subjects.
    def study_card(sid: str, prefix: str = "") -> str:
        row = studies[sid]
        subjects = [rid for rid in row.get("related_ids", []) if rid in record_routes]
        return (f'<article class="card study-card" data-study-id="{_text(sid)}"><h2><a href="{prefix}{study_urls[sid]}">{_text(row["title"])}</a></h2><p>{study_meta(row, prefix)}</p>'
                + (f'<p>{_text(row["summary"])}</p>' if row.get("summary") else "")
                + f'<p class="meta">{plural(len([r for r in subjects if r in people]), "person")} · {plural(len(subjects), "linked record")}</p></article>')

    studies_newest = sorted(studies, key=lambda sid: (str(studies[sid].get("updated_on") or ""), studies[sid]["title"]), reverse=True)
    studies_intro = '<h1>Studies</h1><p>Written research accounts: why each question was investigated, what the records show and the current conclusion. Each study links the people and records it concerns, and their pages link back.</p>'
    if compact_studies:
        # The studies page opens with the most recently updated; the script
        # searches every study from the shared data. The title pages start at
        # page 1, because the studies page itself is in date order, not title order.
        by_title = sorted(studies, key=lambda sid: (str(studies[sid]["title"]).casefold(), sid))
        study_chunks = [by_title[i:i + STUDIES_PER_PAGE] for i in range(0, len(by_title), STUDIES_PER_PAGE)]
        study_page_url = lambda n: f"studies/page-{n}.html"

        def study_page_nav(prefix: str, current: int) -> str:
            return ('<nav class="catalogue-pages" aria-label="Study pages" data-study-pages><h2>Browse by title</h2><ol>'
                    + "".join(f'<li><a href="{prefix}{study_page_url(n)}"' + (' aria-current="page"' if n == current else "")
                              + f'>{_text(studies[chunk[0]]["title"])} – {_text(studies[chunk[-1]]["title"])}</a></li>' for n, chunk in enumerate(study_chunks, 1))
                    + "</ol></nav>")
        pages["studies.html"] = (studies_intro + f'<p>The {STUDIES_PER_PAGE} most recently updated of {len(studies):,} studies. Every study is listed by title on the pages below.</p>'
                                 + f'<div class="card-grid" data-studies data-total="{len(studies)}">' + "".join(study_card(sid) for sid in studies_newest[:STUDIES_PER_PAGE]) + '</div>'
                                 + study_page_nav("", 0))
        for n, chunk in enumerate(study_chunks, 1):
            pages[study_page_url(n)] = (f'<h1>Studies by title, page {n} of {len(study_chunks)}</h1><p>{len(studies):,} studies in title order. '
                                        '<a href="../studies.html">Search the studies</a>.</p><div class="card-grid">' + "".join(study_card(sid, "../") for sid in chunk) + '</div>'
                                        + study_page_nav("../", n))
            extra_titles[study_page_url(n)] = ("studies", f"Studies by title, page {n}")
    else:
        pages["studies.html"] = studies_intro + ('<div class="card-grid" data-studies>' + "".join(study_card(sid) for sid in studies_newest) + '</div>' if studies else '<p class="empty-state">No public studies have been written yet. A tree export cannot supply them; add a <code>Study</code> record to the research case.</p>')

    def kind_class(kind: str) -> str:
        kind = str(kind).casefold()
        return ("k-begin" if kind in ("birth", "baptism", "christening") else "k-end" if kind in ("death", "burial", "cremation")
                else "k-union" if kind in FAMILY_EVENTS else "k-other")

    def event_line(e: dict[str, Any]) -> str:
        """E.g. "c. 1850 · birth · Invented Parish": the date as written, not the year it is drawn at."""
        place = places.get(e.get("place_id"), {}).get("name") or e.get("place_wording")
        return " · ".join(str(part) for part in (event_date(e, ""), e["kind"], place) if part)

    def chronology(row: dict[str, Any], prefix: str) -> str:
        """A static drawing of a study's people over time: a lane per person, a marker per dated event.

        Only public records reach here; events without a year are counted, not placed.
        """
        linked = list(dict.fromkeys(row.get("related_ids", [])))
        lanes: list[tuple[str | None, list[dict[str, Any]]]] = [(rid, events_by_person[rid]) for rid in linked if rid in people]
        covered = {e["id"] for _, evs in lanes for e in evs}
        # An event linked to the study whose people are not in it still belongs on the drawing.
        other = sorted((events_by_id[rid] for rid in linked if rid in events_by_id and rid not in covered), key=lambda e: (date_sort_key(e.get("date")), e["id"]))
        if other:
            lanes.append((None, other))
        undated = {e["id"] for _, evs in lanes for e in evs if not year_of(e.get("date"))}
        lanes = [(pid, dated) for pid, evs in lanes if (dated := [(y, e) for e in evs if (y := year_of(e.get("date")))])]
        if len({e["id"] for _, dated in lanes for _, e in dated}) < 2:
            return ""
        lanes.sort(key=lambda lane: (lane[0] is None, min(y for y, _ in lane[1]), person_name(lane[0]).casefold() if lane[0] else "", lane[0] or ""))
        width, left, right, lane_h, top = 760, 190, 744, 26, 8

        def scale(chosen: list[tuple[str | None, list[tuple[int, dict[str, Any]]]]]) -> tuple[int, int, int, int, Any]:
            """The data's first and last years, the axis padded to whole decades, and the year-to-x mapping."""
            first, last = min(y for _, d in chosen for y, _ in d), max(y for _, d in chosen for y, _ in d)
            lo, hi = first // 10 * 10, last // 10 * 10 + 10
            return first, last, lo, hi, lambda year: left + (right - left) * (year - lo) / (hi - lo)

        def draw(chosen: list[tuple[str | None, list[tuple[int, dict[str, Any]]]]]) -> tuple[list[str], list[str]]:
            x = scale(chosen)[4]
            marks, names = [], []
            for i, (pid, dated) in enumerate(chosen):
                y = top + i * lane_h + lane_h // 2
                years = [year for year, _ in dated]
                born = next((year for year, e in dated if str(e["kind"]).casefold() == "birth"), None) if pid else None
                died = next((year for year, e in dated if str(e["kind"]).casefold() == "death"), None) if pid else None
                start, end = born or min(years), died or max(years)
                lane = f'<path class="life" d="M{x(start):.1f} {y}H{x(end):.1f}"/>'
                at: dict[int, list[dict[str, Any]]] = defaultdict(list)
                for year, e in dated:
                    at[year].append(e)
                # Events in one year would sit on one spot: one marker names them all.
                lane += "".join(f'<circle class="{kind_class(es[0]["kind"])}" cx="{x(year):.1f}" cy="{y}" r="4.5"><title>{_text("; ".join(event_line(e) for e in es))}</title></circle>'
                                for year, es in at.items())
                marks.append(lane)
                label = person_name(pid) if pid else "Other linked events"
                short = label if len(label) <= 27 else label[:26].rstrip() + "…"
                name = f'<text x="{left - 12}" y="{y + 4}" text-anchor="end">{_text(short)}</text>'
                names.append(f'<a href="{prefix}{_text(record_routes[pid])}">' + (f'<title>{_text(label)}</title>' if short != label else "") + name + "</a>"
                             if pid in record_routes else name)
            return marks, names

        chosen = lanes[:CHRONOLOGY_LANES]
        marks, names = draw(chosen)
        size, keep = 0, 0
        for mark, name in zip(marks, names):
            size += len(mark) + len(name)
            if keep and size > CHRONOLOGY_BYTES:
                break
            keep += 1
        if keep < len(chosen):
            chosen = chosen[:keep]
            marks, names = draw(chosen)
        first, last, lo, hi, x = scale(chosen)
        step = next((s for s in (10, 20, 50, 100, 200, 500) if (hi - lo) / s <= 12), 1000)
        bottom = top + len(chosen) * lane_h
        ticks = list(range(lo, hi + 1, step))
        axis = (f'<path class="grid" d="' + "".join(f'M{x(t):.1f} {top}V{bottom}' for t in ticks) + '"/>'
                + "".join(f'<text x="{x(t):.1f}" y="{bottom + 18}" text-anchor="middle">{t}</text>' for t in ticks))
        persons = sum(1 for pid, _ in chosen if pid)
        span = f"{lo}s" if first // 10 == last // 10 else f"{lo}s–{last // 10 * 10}s"
        summary = f'Chronology of {persons} {"person" if persons == 1 else "people"}, {span}' if persons else f"Chronology of linked events, {span}"
        svg = (f'<svg class="chronology-chart" viewBox="0 0 {width} {bottom + 28}"><g role="img" aria-label="{_text(summary)}">{axis}{"".join(marks)}</g>'
               f'<g class="lane-names">{"".join(names)}</g></svg>')
        notes = []
        if undated:
            notes.append(f'{len(undated)} undated event{" is" if len(undated) == 1 else "s are"} not shown.')
        hidden = sum(1 for pid, _ in lanes[len(chosen):] if pid)
        if hidden:
            notes.append(f'And {hidden} more {"person is" if hidden == 1 else "people are"} not drawn.')
        key = "".join(f'<span class="chronology-key"><i class="{cls}"></i>{words}</span>' for cls, words in
                      (("k-begin", "birth or baptism"), ("k-union", "marriage"), ("k-end", "death or burial"), ("k-other", "other events")))
        text = "".join(f'<li>{ref(pid, prefix) if pid else "Other linked events"}<ul>' + "".join(f"<li>{_text(event_line(e))}</li>" for _, e in dated) + "</ul></li>"
                       for pid, dated in chosen)
        return ('<h2>Chronology</h2><figure class="chronology"><div class="chronology-plot">' + svg + '</div><figcaption>'
                'Each line runs from a recorded birth to a recorded death, otherwise from the first to the last dated event. '
                f'Approximate dates are drawn at their recorded year.<span class="chronology-legend">{key}</span></figcaption></figure>'
                + (f'<p class="meta chronology-notes">{" ".join(notes)}</p>' if notes else "")
                + f'<details class="chronology-text"><summary>{_text(summary)}, as text</summary><ol>{text}</ol></details>')

    evidence_by_id = {e["id"]: e for e in project["evidence"]}

    def study_groups(row: dict[str, Any], prefix: str) -> tuple[str, list[tuple[str, str, str, str]]]:
        """The households a study compares, their connections and the grades of those links.

        A published study's members and link evidence are all public: the
        projection withholds a study that names anything else.
        """
        groups = [g for g in row.get("groups", []) if isinstance(g, dict)]
        anchor = {g["id"]: "group-" + _key(g["id"])[:16] for g in groups}
        title = {g["id"]: str(g["title"]) for g in groups}
        out = ""
        assessments = []
        if groups:
            cards = []
            for g in groups:
                members = [pid for pid in dict.fromkeys(g.get("member_ids", [])) if pid in people]
                items = [f'<li>{ref(pid, prefix)}' + (f' <span class="meta">{_text(lifespan(pid))}</span>' if lifespan(pid) else "") + "</li>" for pid in members]
                cards.append(f'<section class="study-group card" id="{anchor[g["id"]]}"><h3>{_text(g["title"])}</h3>'
                             + (f'<p>{_text(g["note"])}</p>' if g.get("note") else "") + empty(items, "No public members recorded.") + "</section>")
            out += ('<h2>Households and groups</h2><p class="meta groups-caution">Membership of a group records who the researcher is studying together; '
                    'it does not by itself assert kinship.</p><div class="study-groups">' + "".join(cards) + "</div>")
        links = [l for l in row.get("links", []) if isinstance(l, dict) and l.get("from") in anchor and l.get("to") in anchor]
        if links:
            drawn = groups[:STUDY_GROUPS_DRAWN]
            index = {g["id"]: i for i, g in enumerate(drawn)}
            box_w, box_h, pitch, top, width = 300, 44, 60, 8, 760
            boxes, curves, labels, repeats = [], [], [], Counter()
            for i, g in enumerate(drawn):
                y = top + i * pitch
                count = sum(1 for pid in dict.fromkeys(g.get("member_ids", [])) if pid in people)
                short = title[g["id"]] if len(title[g["id"]]) <= 38 else title[g["id"]][:37].rstrip() + "…"
                boxes.append(f'<a href="#{anchor[g["id"]]}"><title>{_text(title[g["id"]])}</title><rect x="8" y="{y}" width="{box_w}" height="{box_h}" rx="6"/>'
                             f'<text x="20" y="{y + 19}">{_text(short)}</text><text class="count" x="20" y="{y + 36}">{count} {"person" if count == 1 else "people"}</text></a>')
            for l in links:
                if l["from"] not in index or l["to"] not in index:
                    continue
                a, b = sorted((index[l["from"]], index[l["to"]]))
                repeats[(a, b)] += 1
                # Arcs to the right of the boxes, wider for longer spans and
                # for a second link between the same two groups.
                bulge = min(70 + 60 * (b - a - 1) + 50 * (repeats[(a, b)] - 1), 330)
                ya, yb, x0 = top + a * pitch + box_h / 2, top + b * pitch + box_h / 2, 8 + box_w
                counted = config.grades[l["status"]]["confidence"] if l["status"] in config.grades else l["status"]
                style = "settled" if counted in ("documented", "probable") else "open disproved" if counted == "disproved" else "open"
                curves.append(f'<path class="link {style}" d="M{x0} {ya}C{x0 + bulge} {ya} {x0 + bulge} {yb} {x0} {yb}"/>')
                words = assessment_label(l["status"], config.grades)
                words = words if len(words) <= 26 else words[:25].rstrip() + "…"
                labels.append(f'<text x="{x0 + bulge * 0.75 + 6:.0f}" y="{(ya + yb) / 2 + 4:.0f}">{_text(words)}</text>')
            height = top + len(drawn) * pitch
            summary = f'Diagram of {len(drawn)} groups and {len(curves)} {"link" if len(curves) == 1 else "links"} between them'
            svg = (f'<svg class="groups-chart" viewBox="0 0 {width} {height}"><g role="img" aria-label="{_text(summary)}">{"".join(curves)}'
                   f'<g class="link-labels">{"".join(labels)}</g></g><g class="group-boxes">{"".join(boxes)}</g></svg>')
            notes = (f'<p class="meta">{len(groups) - len(drawn)} more groups are listed above but not drawn; their links are in the text below.</p>'
                     if len(groups) > len(drawn) else "")
            text = []
            for i, l in enumerate(links, 1):
                target = f"study-link-{i}"
                assessments.append((l["status"], "#" + target, f'{title[l["from"]]} → {title[l["to"]]}', "Group link"))
                counted = config.grades[l["status"]]["confidence"] if l["status"] in config.grades else l["status"]
                records = [record_link(eid, prefix) if eid in citations else record_link(e["citation_id"], prefix)
                           for eid in dict.fromkeys(l.get("evidence_ids", []))
                           if eid in citations or ((e := evidence_by_id.get(eid)) and e["citation_id"] in citations)]
                text.append(f'<li id="{target}"><a href="#{anchor[l["from"]]}">{_text(title[l["from"]])}</a> → <a href="#{anchor[l["to"]]}">{_text(title[l["to"]])}</a>'
                            + metadata({"confidence": counted, "grade": l["status"] if l["status"] in config.grades else None}, prefix)
                            + (f'<p>Reported distance · {_text(l["reported_distance"])} across '
                               f'{_text(l["compared_markers"])} markers</p>' if "reported_distance" in l else "")
                            + (f'<p>{_text(l["note"])}</p>' if l.get("note") else "")
                            + (f'<p class="meta">Records: {", ".join(records)}</p>' if records else "") + "</li>")
            out += ('<h3>How the groups connect</h3><figure class="groups-diagram"><div class="groups-plot">' + svg + '</div><figcaption>'
                    'Each line joins two groups and is labelled with how far the link between them is established. '
                    'Solid lines are links assessed as documented or probable; dashed lines are possible, unassessed or disproved links.</figcaption></figure>' + notes
                    + f'<details class="groups-text"><summary>{_text(summary)}, as text</summary><ul>{"".join(text)}</ul></details>')
        return (f'<section id="study-clusters">{out}</section>' if out else ""), assessments

    # The study page: header, stat strip and locator, then the account, its
    # drawings, its limits and conclusion, and its links grouped by type.
    collection_of = {row["id"]: collection for collection, rows in project.items() if isinstance(rows, list) for row in rows}
    STUDY_LINK_GROUPS = (("people", "People"), ("places", "Places"), ("sources", "Sources"), ("findings", "Findings"),
                         ("questions", "Questions"), ("hypotheses", "Hypotheses"), ("other", "Other records"))

    def study_people(row: dict[str, Any]) -> list[str]:
        """The public people a study concerns: those it links, then those it only groups."""
        return [rid for rid in dict.fromkeys([*row.get("related_ids", []), *(pid for g in row.get("groups", []) if isinstance(g, dict) for pid in g.get("member_ids", []))]) if rid in people]

    def study_events(row: dict[str, Any], who: list[str]) -> list[dict[str, Any]]:
        found = {e["id"]: events_by_id[e["id"]] for pid in who for e in events_by_person[pid]}
        found.update((rid, events_by_id[rid]) for rid in row.get("related_ids", []) if rid in events_by_id)
        return list(found.values())

    study_histories: dict[str, str] = {}
    area_members: dict[str, tuple[str, list[str]]] = {}

    def study_timeline(sid, evs, who, prefix):
        """Keep every dated public event available beyond the chart's lane limit."""
        dated = sorted((e for e in evs if year_of(e.get("date")) is not None),
                       key=lambda e: (date_sort_key(e["date"]), e["id"]))
        if not dated or (len(who) < 2 and len(dated) < 4):
            return ""
        places_seen = {}
        rows = []
        history = []
        for event in dated:
            eid, place = event["id"], event.get("place_id")
            participants = event_owners[eid] | set(event.get("participant_ids", ()))
            links = [(pid, readable(pid)) for pid in sorted(participants) if pid in people]
            if place in places:
                places_seen[place] = places_seen.get(place, 0) + 1
                links.append((place, places[place]["name"]))
            label = str(event["kind"]).replace("_", " ").capitalize()
            names = [ref(pid, prefix, title) for pid, title in links]
            if event.get("place_wording") and not place:
                names.append(_text(event["place_wording"]))
                links.append((None, event["place_wording"]))
            date, precision = event["date"], event.get("date_precision")
            rows.append(f'<li>{when(date, precision)} · {ref(eid, prefix, label)}'
                        + (" · " + ", ".join(names) if names else "") + "</li>")
            history.append([display_date(str(date), precision), record_routes.get(eid), label,
                            [[record_routes.get(pid), title] for pid, title in links]])

        ids = sorted(places_seen, key=lambda p: (places[p]["name"].casefold(), p))
        listings = [f'<li>{ref(pid, prefix, places[pid]["name"])} <span class="count">{places_seen[pid]:,}</span></li>'
                    for pid in ids]
        lazy = sum(len(s.encode()) for s in rows + listings) > 12_000
        script = "data/study-history-" + _key(sid)
        if lazy:
            data = {"timeline": history, "locations": [[record_routes.get(pid), places[pid]["name"], places_seen[pid]] for pid in ids]}
            study_histories[script + ".js"] = "window.GENEALOGY_STUDY_HISTORY=" + directories.script_data(data) + ";\n"

        def section(kind, title, summary, items, tag):
            if not items:
                return ""
            head = f'<details id="study-{kind}" class="study-records"><summary>{summary}</summary>'
            if not lazy:
                return head + f'<{tag} class="record-list">' + "".join(items) + f"</{tag}></details>"
            path = f"studies/{kind}-{_key(sid)}.html"
            back = directories.link(prefix + study_urls[sid] + "#study-" + kind, "← " + studies[sid]["title"])
            lead = f'<p class="back-link">{back}</p>' + directories.header("Research study", title, summary)
            directories.Directories(pages, extra_titles, study_histories).article(
                path, "study", title, lead, [("", items)], list_tag=tag)
            return (head + f'<p data-history="{script}">'
                    + directories.link(prefix + path, "Read the full list") + "</p></details>")

        label = "dated event" if len(rows) == 1 else "dated events"
        return (section("timeline", "Dated events", f"Read all {len(rows):,} {label}, earliest first", rows, "ol")
                + section("locations", "Places in this study", f"Places in the dated events ({len(ids):,})", listings, "ul"))

    def study_kind(row: dict[str, Any]) -> str:
        return (f'<span class="badge study-kind" data-kind="{_text(row["kind"])}">{_text(str(row["kind"]).replace("-", " ").replace("_", " ").capitalize())}</span> '
                if row.get("kind") else "")

    def study_stats(counts: list[tuple[int, str, str]]) -> str:
        return ('<ul class="study-stats" aria-label="This study at a glance">'
                + "".join(f'<li><strong>{n:,}</strong> <span>{_text(one if n == 1 else many)}</span></li>' for n, one, many in counts) + "</ul>")

    def study_locator(row: dict[str, Any], evs: list[dict[str, Any]], who: list[str], prefix: str, *, notebook=False) -> str:
        """The place-page basemap cropped to fit every located place of the study, one marker each."""
        ids = dict.fromkeys([*(e["place_id"] for e in evs if e.get("place_id")), *(rid for rid in row.get("related_ids", []) if rid in places)])
        located = sorted((places[i] for i in ids if i in places and places[i].get("latitude") is not None and places[i].get("longitude") is not None),
                         key=lambda p: (str(p["name"]).casefold(), p["id"]))
        if not located:
            return ""
        xy = [map_xy(p["longitude"], p["latitude"]) for p in located]
        # These indexes address only the public people already listed below the map.
        local = defaultdict(list)
        for i, pid in enumerate(who):
            for place in dict.fromkeys(e.get("place_id") for e in events_by_person[pid]):
                if place in places:
                    local[place].append(i)
        areas, key, points = ("", "", []) if notebook else study_page.study_boundaries(located[:STUDY_MAP_DRAWN], local)
        # Fit the supplied outlines as well as the pins. Point-only maps retain the regional context.
        left, top, w, h = locator_box(xy + points, 0.03 if areas else 20)
        marks = "".join(f'<circle cx="{x:.6f}" cy="{y:.6f}" r="{w * (0.022 if p.get("precision") in BROAD_PRECISIONS else 0.011):.6f}"'
                        + f' data-members="{",".join(map(str, local[p["id"]]))}"'
                        + f' data-place="{_text(prefix + record_routes[p["id"]])}"'
                        + (' class="broad"' if p.get("precision") in BROAD_PRECISIONS else "") + f'><title>{_text(p["name"])}</title></circle>'
                        for p, (x, y) in list(zip(located, xy))[:STUDY_MAP_DRAWN])
        named = [ref(p["id"], prefix, p["name"]) for p in located[:STUDY_MAP_NAMED]]
        more = len(located) - len(named)
        context = "notebook" if notebook else "study"
        label = f'Map of {len(located)} {"place" if len(located) == 1 else "places"} in this {context}'
        heading = "h5" if notebook else "h2"
        explanation = ("Each dot marks a place mentioned in this person’s records or linked to an account in this notebook."
                       if notebook else "Each dot marks an event location for someone in the study or a place the study links.")
        return (f'<section class="study-places" aria-labelledby="{context}-places">'
                f'<{heading} id="{context}-places">Places in this {context}</{heading}>'
                f'<figure class="place-locator study-locator"><svg class="place-map" viewBox="{left:.6f} {top:.6f} {w:.6f} {h:.6f}" role="img" aria-label="{_text(label)}">'
                f'<rect width="960" height="480" fill="#e8efec"/><image href="{prefix}assets/world.svg" width="960" height="480"/>{areas}{marks}</svg>{key}'
                f'<figcaption>{explanation} The map uses supplied coordinates on a Natural Earth overview. '
                'Rings mark approximate locations. Shared places do not prove kinship. '
                + (f"The first {STUDY_MAP_DRAWN} by name are drawn. " if len(located) > STUDY_MAP_DRAWN else "")
                + f'<span class="study-place-names">Places: {", ".join(named)}' + (f" and {more:,} more" if more > 0 else "") + '.</span></figcaption></figure></section>')

    def study_relationships(who: list[str], prefix: str) -> str:
        """Only include links whose two endpoints are public members of this study."""
        members = set(who)
        if len(members) < 2:
            return ""
        rows = []
        for pid in dict.fromkeys(who):
            for rel in relationships_by_person[pid]:
                # Each link is indexed under both people. Visit it from its subject only.
                if rel["subject_id"] != pid or rel["object_id"] not in members:
                    continue
                words, a, b = relation_words(rel)
                sentence = _text(words).replace("{a}", ref(a, prefix)).replace("{b}", ref(b, prefix))
                rows.append(f'<tr><th scope="row">{sentence}</th><td>'
                            + metadata(rel, prefix, relationship=True)
                            + '<div>' + ref(rel["id"], prefix, "View record") + '</div></td></tr>')
        if not rows:
            return ""
        return ('<h2 id="study-relationships">Recorded family links</h2>'
                '<table class="study-relationships" aria-labelledby="study-relationships">'
                '<caption>These links come from the catalogue. Appearing in the same study does not establish kinship.</caption>'
                '<thead><tr><th scope="col">Recorded link</th><th scope="col">Assessment</th></tr></thead>'
                '<tbody>' + "".join(rows) + '</tbody></table>')

    def study_limits(row: dict[str, Any]) -> str:
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", str(row.get("limitations") or "")) if part.strip()]
        return ('<aside class="study-limits" aria-labelledby="study-limits"><h2 id="study-limits">What this does not show</h2>'
                + "".join(f"<p>{_text(part)}</p>" for part in paragraphs) + "</aside>") if paragraphs else ""

    # Both directions of a link can identify a study's research. Index the
    # public rows once, including studies cited by many different findings.
    study_research = {r["id"]: r for key in ("findings", "questions", "hypotheses")
                      for r in project[key] if r["id"] in record_routes}
    research_by_study = defaultdict(list)
    for rid, research_row in study_research.items():
        for subject in research_row.get("related_ids", []):
            if subject in studies:
                research_by_study[subject].append(rid)

    def study_links(linked, who, prefix) -> str:
        """The study's people and records, a list per type with its count; research items keep their status."""
        grouped: dict[str, list[str]] = defaultdict(list)
        for rid in dict.fromkeys([*linked, *who]):
            collection = collection_of.get(rid)
            grouped[collection if collection in dict(STUDY_LINK_GROUPS) else "other"].append(rid)

        def item(rid: str) -> str:
            if rid in study_research:
                r = study_research[rid]
                return f'<li>{ref(rid, prefix, r.get("conclusion") or r.get("question") or r.get("statement"))}{metadata(r, prefix)}</li>'
            result = subject_item(rid, prefix)
            if rid in people and len(who) > 1:
                ids = " ".join([rid, *(str(item["value"]) for item in people[rid].get("external_ids", []) if item.get("value"))])
                return result.replace("<li>", f'<li data-study-profile="{_text(ids)}">', 1)
            return result
        targets = {"findings": ' id="study-findings"'}
        sections = "".join(f'<section class="study-links-group"{targets.get(key, "")}><h3>{words} <span class="count">{len(grouped[key]):,}</span></h3>'
                           f'<ul class="record-list">{"".join(item(rid) for rid in grouped[key])}</ul></section>'
                           for key, words in STUDY_LINK_GROUPS if grouped[key])
        return ('<h2>People and records in this study</h2>'
                + (f'<div class="study-links" id="study-evidence">{sections}</div>' if sections else '<p class="empty-state">No public people or records are linked.</p>'))

    for sid, row in studies.items():
        prefix = "../"
        linked = [rid for rid in row.get("related_ids", []) if rid in record_routes]
        who = study_people(row)
        evs = study_events(row, who)
        associated = list(dict.fromkeys([*linked, *research_by_study[sid]]))
        research = [study_research[rid] for rid in associated if rid in study_research]
        findings_linked = [r for r in research if "conclusion" in r]
        timeline = study_timeline(sid, evs, who, prefix)
        evidence = study_links(associated, who, prefix)
        if study_page.layout(row) != "document" and who:
            area_members[study_urls[sid]] = (row["title"], who)
        content = study_page.opening(
            row, meta=study_kind(row) + study_meta(row, prefix),
            stats=study_stats([(len(who), "person", "people"), (len(linked), "linked record", "linked records"),
                               (len(evs), "event", "events"), (len(findings_linked), "finding linked", "findings linked")]),
            rationale=prose(row["rationale"], prefix, "study-why") if row.get("rationale") else "",
            locator=study_locator(row, evs, who, prefix), has_timeline=bool(timeline),
            has_evidence='id="study-evidence"' in evidence,
        )
        if row.get("body"):
            content += '<section class="study-body" id="study-story">' + prose(row["body"], prefix, "study-body") + '</section>'
        content += chronology(row, prefix)
        group_content, assessments = study_groups(row, prefix)
        content += group_content
        content += study_relationships(who, prefix)
        for r in research:
            if "question" in r:
                continue
            kind = "Finding" if "conclusion" in r else "Hypothesis"
            context = kind + (" · " + status_label(r["status"]) if r.get("status") else "")
            assessments.append((r.get("grade") or r.get("confidence") or "unknown", prefix + record_routes[r["id"]],
                                r.get("conclusion") or r.get("statement"), context))
        content += study_page.ladder(assessments, config.grades)
        content += study_page.gaps(row, [r for r in research if "question" in r], routes=routes,
                                   page=study_urls[sid], record_routes=record_routes, people=people)
        content += study_limits(row)
        content += '<h2>Current conclusion</h2>' + (prose(row["conclusion"], prefix, "study-conclusion") if row.get("conclusion") else '<p class="empty-state">No conclusion has been reached yet.</p>')
        content += evidence + timeline
        pages[study_urls[sid]] = (content + editorial.correction_link(
            routes, study_urls[sid], study=row["title"], question=row.get("question")
        ) + research_pages.notes())

    # Latest findings: the dated discovery log; the research page keeps the full account.
    months = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")

    def citation_subjects(c):
        """The public people and events associated with a record, shared by both indexes."""
        kind_of = lambda text: re.sub(r"[\s_-]+", " ", str(text or "")).strip().casefold()
        who: dict[str, None] = {}
        supported: dict[str, dict[str, Any]] = {}
        for claim_row in claims_by_citation[c["id"]].values():
            if claim_row.get("predicate") == "sex":  # never shown as a claim on the site
                continue
            subject = claim_row["subject_id"]
            if subject in events_by_id:  # a claim about an event concerns its people, as on the sources page
                supported[subject] = events_by_id[subject]
                subjects = set(events_by_id[subject].get("participant_ids", [])) | event_owners[subject]
            elif subject in relationships_by_id:
                subjects = {relationships_by_id[subject]["subject_id"], relationships_by_id[subject]["object_id"]}
            else:
                subjects = {subject}
                # A claim about a person's birth, say, supports their birth event.
                supported.update((e["id"], e) for e in events_by_person.get(subject, []) if kind_of(e["kind"]) == kind_of(claim_row["predicate"]))
            who.update((pid, None) for pid in subjects & people.keys())
        for rel in links_by_citation[c["id"]].values():
            who[rel["subject_id"]] = who[rel["object_id"]] = None
        named = sorted(who, key=lambda pid: (person_name(pid).casefold(), pid))
        dated = sorted(supported.values(), key=lambda e: (date_sort_key(e.get("date")), e["id"]))
        return named, dated

    # A finding can concern a place through someone recorded there. Only
    # use explicit public event or citation links, never a name match.
    places_by_person: dict[str, set[str]] = defaultdict(set)
    for location, participants in place_people.items():
        for person in participants:
            places_by_person[person].add(location)
    for citation in project["citations"]:
        if citation.get("place_id") in places and citation["source_id"] in sources:
            for person in citation_subjects(citation)[0]:
                places_by_person[person].add(citation["place_id"])

    # Use one set of public associations for the table, filters, directories and downloads.
    finding_subjects: dict[str, dict[str, list[str]]] = {}
    for row in project["findings"]:
        linked = row.get("related_ids", [])
        locations = [rid for rid in linked if rid in places]
        locations += [events_by_id[rid]["place_id"] for rid in linked
                      if rid in events_by_id and events_by_id[rid].get("place_id") in places]
        locations = list(dict.fromkeys(locations))
        named = [rid for rid in linked if rid in studies]
        named += [s["id"] for rid in [row["id"], *linked, *locations] for s in studies_by_subject.get(rid, [])]
        # Do not propagate an indirect place match into an unrelated study.
        local_people = Counter(location for rid in dict.fromkeys(linked)
                               for location in places_by_person.get(rid, ()))
        locations += sorted(local_people, key=lambda pid: (-local_people[pid], places[pid]["name"].casefold(), pid))
        finding_subjects[row["id"]] = {"study": list(dict.fromkeys(named)), "place": list(dict.fromkeys(locations))}

    # Preserve the recorded distinction between a first grade, a reassessment
    # and a relationship explicitly raised to documented in a finding.
    def finding_changes(row):
        flags = Counter()
        for change in row.get("changes", []):
            before, after = change.get("before"), change["after"]
            old = config.grades.get(before, {}).get("confidence") or before
            new = config.grades.get(after, {}).get("confidence") or after
            flags["reassessed" if old else "first-assessment"] += 1
            relation = relationships_by_id.get(change["record_id"])
            if not relation:
                continue
            role = relation["kind"].casefold()
            father = role == "father" or (role in PARENT_KINDS and role != "mother"
                     and cohorts.sex_label(sex.get(relation["object_id"])) == "Male")
            if father and not old:
                flags["first-father"] += 1
            if new == "documented" and old and old != new:
                flags["relationship-certain"] += 1
                if father:
                    flags["father-certain"] += 1
                if old == "unknown":
                    flags["relationship-ungraded"] += 1
        return dict(flags)

    changes_by_finding = {f["id"]: finding_changes(f) for f in project["findings"] if f.get("changes")}

    def finding_item(row: dict[str, Any], prefix: str = "", *, subject: bool = False) -> str:
        """One row of the findings table; below 640px its cells stack into a card, each with its column's name."""
        # data-ref-id names a linked record, so an archive page (without the shared data) can label its filters.
        groups = finding_subjects[row["id"]]
        tagged = lambda rid, link: f'<span data-ref-id="{_text(rid)}">{link}</span>'
        related = [rid for rid in row.get("related_ids", []) if rid in record_routes]
        named = [rid for rid in related if rid in people]
        # An event it names is shown through its place and people, not as a subject of its own.
        subjects = ", ".join(tagged(rid, ref(rid, prefix, record_label(rid))) for rid in related if rid not in people and rid not in events_by_id)
        in_studies = ", ".join(tagged(s["id"], f'<a href="{prefix}{study_urls[s["id"]]}">{_text(s["title"])}</a>') for s in studies_by_subject.get(row["id"], []))
        cited = [f"<li>{record_link(cid, prefix)}</li>" for cid in row.get("citation_ids", []) if cid in citations]
        assessed = len(row.get("evidence_ids", []))
        records = (('<ul class="finding-records">' + "".join(cited) + "</ul>" if cited else "")
                   + (f'<p class="meta">{assessed} evidence assessment{"" if assessed == 1 else "s"}</p>' if assessed else "")) or '<span class="meta">None cited</span>'
        listed = lambda ids: _text(json.dumps(ids, ensure_ascii=False, separators=(",", ":")))
        changes = changes_by_finding.get(row["id"])
        flags = f' data-changes="{listed(changes)}"' if changes else ""
        assessment = metadata(row, prefix) + finding_details({**row, "citation_ids": []}, prefix)
        assessment = assessment or '<span class="meta">Not assessed</span>'
        assessment_label = "Revised assessment" if subject else "Finding assessment"
        return (f'<tr class="finding-entry" id="{_anchor(row["id"])}" data-finding-id="{_text(row["id"])}" data-recorded-on="{_text(row.get("recorded_on") or "")}"'
                f' data-kind="{_text(row.get("kind") or "")}" data-status="{_text(row.get("status") or "")}" data-people="{listed(named)}"'
                f' data-studies="{listed(groups["study"])}" data-places="{listed(groups["place"])}"{flags}>'
                + f'<td data-label="Found">{when(row.get("recorded_on"), missing="Undated")}</td>'
                + '<td data-label="People">' + ('<ul class="finding-people">' + "".join(f"<li>{tagged(rid, ref(rid, prefix))}</li>" for rid in named) + "</ul>" if named else '<span class="meta">None named</span>') + "</td>"
                + f'<td data-label="Finding">{finding_kind(row, prefix)}<p class="finding-conclusion"><a href="{prefix}{record_routes[row["id"]]}">{_text(row["conclusion"])}</a></p>'
                + (f'<p>About: {subjects}</p>' if subjects else "") + (f'<p>Studies: {in_studies}</p>' if in_studies else "") + "</td>"
                + f'<td data-label="{assessment_label}" class="finding-status">{assessment}</td>'
                + f'<td data-label="Evidence">{records}</td></tr>')

    def by_month(rows: list[dict[str, Any]], prefix: str = "", *, subject: bool = False) -> str:
        """One table body per month, its label a row header, so the log still reads as dated groups."""
        out, current = [], None
        for row in rows:
            month = row["recorded_on"][:7]
            if month != current:
                out.append(("</tbody>" if current else "") + f'<tbody id="month-{_text(month)}"><tr class="findings-month"><th colspan="5" scope="rowgroup">{month_label(month)}</th></tr>')
                current = month
            out.append(finding_item(row, prefix, subject=subject))
        return "".join(out) + ("</tbody>" if current else "")

    month_label = lambda month: (months[int(month[5:7]) - 1] + " " if len(month) == 7 else "") + _text(month[:4])

    def months_nav(rows: list[dict[str, Any]], undated_count: int = 0) -> str:
        """Links to the page's month groups, newest first; past 24 months, the older ones go by year, each to its newest month."""
        counts = Counter(row["recorded_on"][:7] for row in rows)
        ordered = sorted(counts, reverse=True)
        item = lambda month, text, n: f'<li><a href="#month-{_text(month)}">{text}</a> <span class="meta">· {n:,}</span></li>'
        if len(ordered) > MONTHS_LISTED:
            recent, older = ordered[:MONTHS_LISTED // 2], ordered[MONTHS_LISTED // 2:]
            years: dict[str, list[str]] = defaultdict(list)
            for month in older:
                years[month[:4]].append(month)
            earlier = ('<li class="findings-months-earlier"><span>Earlier years:</span> <ul>'
                       + "".join(item(group[0], _text(year), sum(counts[m] for m in group)) for year, group in years.items()) + "</ul></li>")
        else:
            recent, earlier = ordered, ""
        undated = f'<li><a href="#month-undated">Undated</a> <span class="meta">· {undated_count:,}</span></li>' if undated_count else ""
        return (f'<nav class="findings-months" aria-label="Months" data-findings-months><ul>{"".join(item(m, month_label(m), counts[m]) for m in recent)}{earlier}{undated}</ul></nav>'
                if ordered or undated else "")

    def findings_table(body: str, total: int, index: bool = False, *, subject: bool = False) -> str:
        """The log as a 5-column table. data-total and data-index tell the filters when the page holds only some findings."""
        assessment = "Revised assessment" if subject else "Finding assessment"
        heads = "".join(f'<th scope="col">{name}</th>' for name in ("Found", "People", "Finding", assessment, "Evidence"))
        return (f'<div class="table-wrap findings-log" id="lf-feed-title" data-findings data-total="{total}"' + (' data-index="data/findings-index.js"' if index else "")
                + f'><table class="evidence-table findings-table"><caption class="sr-only">Findings, newest first</caption><thead><tr>{heads}</tr></thead>{body}</table></div>')

    def findings_legend(prefix: str = "") -> str:
        """The status and type badges the log uses, each with what it means; a status links to its guide entry."""
        statuses = sorted({str(f["status"]) for f in project["findings"] if f.get("status")}, key=lambda v: (v.casefold(), v))
        kinds = sorted({str(f["kind"]) for f in project["findings"] if f.get("kind")}, key=lambda v: (v.casefold(), v))
        meaning = lambda s: RESEARCH_MEANINGS.get(s.casefold()) or CLAIM_STATUS.get(s.casefold(), ("", "Recorded in this project's own wording."))[1]
        items = []
        for status in statuses:
            attributes = f' data-status="{_text(status)}"'
            items.append(
                f'<li>{badge(status_label(status), status_anchor(status), prefix, attributes)} '
                f'{_text(meaning(status))}</li>'
            )
        if kinds:
            items.append('<li>' + "".join(finding_kind({"kind": k}, prefix) for k in kinds[:FINDING_GROUPS]) + (f' and {len(kinds) - FINDING_GROUPS:,} more' if len(kinds) > FINDING_GROUPS else "")
                         + " The finding's type, in this project's own grouping.</li>")
        example = next((c for f in project["findings"] for c in f.get("changes", [])), None)
        if example:
            items.append(f'<li>{change_chip(example, prefix)} A grade the finding changed, from before to after.</li>')
        return (f'<ul class="findings-legend" aria-label="Badges in the findings log">{"".join(items)}</ul>' if items else "") + f'<p class="meta findings-guide"><a href="{prefix}evidence.html">How to read the evidence</a></p>'

    # Findings by study and by place: counts, each linking to the log filtered to it.
    finding_groups: dict[str, Counter[str]] = {"study": Counter(), "place": Counter()}
    newest_finding: dict[str, dict[str, Any]] = {}
    subject_rows = defaultdict(list)
    subject_paths = {}
    for row in latest_first:
        for key, subjects in finding_subjects[row["id"]].items():
            finding_groups[key].update(subjects)
            for subject in subjects:
                newest_finding.setdefault(subject, row)
                if directory_urls:
                    subject_rows[key, subject].append(row)
                    code = "s" if key == "study" else "pl"
                    subject_paths[subject] = f"findings/{code}-{_key(subject)}.html"

    place_note = '<p class="meta">Includes findings linked directly to the place or to people or events recorded there.</p>'

    def findings_groups(key: str, heading: str, label: Any) -> str:
        counts = finding_groups[key]
        if not counts:
            return ""
        target = f"findings-by-{key}.html"
        routes[target] = directories.FINDING_ROUTES[target]
        top = sorted(counts.items(), key=lambda item: (-item[1], label(item[0]).casefold(), item[0]))[:FINDING_GROUPS]
        caption = f"Showing the {len(top)} most frequent of {len(counts):,}. " if len(counts) > len(top) else ""
        more = f'<p class="meta">{caption}<a href="{target}">Browse all by {key}</a></p>'
        def destination(rid):
            return subject_paths.get(rid, f'findings.html?{key}={quote(rid, safe="")}')
        return (f'<section class="findings-groups" aria-labelledby="by-{key}"><h2 id="by-{key}">{heading}</h2>'
                + (place_note if key == "place" else "") + '<ul class="findings-group-list">'
                + "".join(f'<li><a href="{destination(rid)}">{_text(label(rid))}</a> <span class="meta">{n:,} finding{"" if n == 1 else "s"}</span></li>' for rid, n in top)
                + f'</ul>{more}</section>')

    # A long log opens with the newest findings; archive pages are numbered from
    # the earliest, so a finding keeps its page as newer ones are added.
    archive: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in dated:
        if row["id"] in archive_page:
            archive[archive_page[row["id"]]].append(row)
    archive_url = lambda number: f"findings/page-{number}.html"
    archive_nav = lambda prefix: ('<nav class="pagination findings-archive" aria-label="Finding archive"><span>Archive pages, from the earliest:</span><div>'
                                  + "".join(f'<a href="{prefix}{archive_url(n)}">{n}</a>' for n in sorted(archive)) + "</div></nav>")
    by_study = findings_groups("study", "Findings by study", lambda sid: studies[sid]["title"])
    by_place = findings_groups("place", "Findings by place", lambda pid: places[pid]["name"])
    feed_icon = ('<svg class="feed-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false"><circle cx="3" cy="13" r="2"/>'
                 '<path d="M1 7a8 8 0 0 1 8 8h-2.5A5.5 5.5 0 0 0 1 9.5zM1 1.5A13.5 13.5 0 0 1 14.5 15H12A11 11 0 0 0 1 4z"/></svg>')
    quick = ([f'{feed_icon}<a href="findings.xml" type="application/atom+xml">Follow new findings (Atom feed)</a>'] if base_url else []) + (
        ['<a href="#by-study">Findings by study</a>'] if by_study else []) + (['<a href="#by-place">Findings by place</a>'] if by_place else [])
    if directory_urls and dated:
        quick.append(directories.link(archive_url(max(archive, default=1)), "Dated archive"))
    findings_intro = ('<h1>Latest findings</h1><p class="lead">New evidence, how it changes each family’s story '
                      'and where to find the current account.</p>')
    log = ['<p class="eyebrow">What the research has found</p>' + findings_intro,
           (f'<p class="findings-links">{" · ".join(quick)}</p>' if quick else "")]
    shown = dated[:LATEST_FINDINGS] if archive else dated
    count = (f'The newest {LATEST_FINDINGS} of {len(dated):,} dated findings' if archive else f'{len(dated):,} dated finding{"" if len(dated) == 1 else "s"}') + (f', and {len(undated):,} undated' if undated else "")
    if project["findings"]:
        log.append(f'<div class="findings-summary" id="lf-feed" data-findings-summary><p class="result-count">{count}.</p>{findings_legend()}</div>' + months_nav(shown, len(undated))
                   + findings_table(by_month(shown) + ('<tbody id="month-undated"><tr class="findings-month"><th colspan="5" scope="rowgroup">Undated findings</th></tr>' + "".join(finding_item(row) for row in undated) + "</tbody>" if undated else ""),
                                    len(project["findings"]), bool(archive))
                   + (archive_nav("") if archive else "") + by_study + by_place)
    else:
        log.append('<p class="empty-state">No public findings recorded yet.</p>')
    pages["findings.html"] = "".join(log)
    # Even a small directory edition has a numbered, printable log without
    # the dashboard. Each row still links to the full research record.
    if directory_urls and dated and not archive:
        archive[1] = dated
    chart = "../findings.html#research-progress" if people else "../progress.html"
    shortcuts = [directories.link("../findings.html", "All findings")]
    if base_url:
        shortcuts.append(f'{feed_icon}<a href="../findings.xml" type="application/atom+xml">Follow new findings (Atom feed)</a>')
    if by_study:
        shortcuts.append(directories.link("../findings-by-study.html", "Findings by study"))
    if by_place:
        shortcuts.append(directories.link("../findings-by-place.html", "Findings by place"))
    archive_intro = (findings_intro + f'<a class="findings-chart-link" href="{chart}">Research progress charts →</a>'
                     '<p class="findings-context">Each entry links to the people and evidence behind the finding. '
                     'See how the assessment changed in the <a href="../relationship-audit.html">relationship audit</a>.</p>'
                     + f'<p class="findings-links">{" · ".join(shortcuts)}</p>')
    for number, rows in archive.items():
        newer = f'<a href="{archive_url(number + 1).split("/")[1]}">← Newer</a>' if number + 1 in archive else '<a href="../findings.html">← Latest findings</a>'
        older = f'<a href="{archive_url(number - 1).split("/")[1]}">Older →</a>' if number - 1 in archive else ""
        pages[archive_url(number)] = (f'<p class="eyebrow">Dated archive · Page {number} of {len(archive)}</p>' + archive_intro
                                      + f'<div class="findings-summary" data-findings-summary><p class="result-count">{plural(len(rows), "finding")}, {_text(rows[-1]["recorded_on"])} to {_text(rows[0]["recorded_on"])}.</p>{findings_legend("../")}</div>' + months_nav(rows)
                                      + findings_table(by_month(rows, "../"), len(project["findings"])) + f'<nav class="pagination" aria-label="Finding pages"><div>{newer}{older}</div></nav>' + archive_nav("../"))
        extra_titles[archive_url(number)] = ("findings", f"Findings, page {number}")

    # Printed subject logs retain the same public associations and ordering as
    # the full table, including findings mentioning a study's people or an event's place.
    for (key, rid), records in subject_rows.items():
        path = subject_paths[rid]
        name = studies[rid]["title"] if key == "study" else places[rid]["name"]
        subject = "in this study" if key == "study" else "linked to this place"
        read = ref(rid, "../", "Read the study →" if key == "study" else "Explore the place →")
        dated_count = sum(bool(row.get("recorded_on")) for row in records)
        total = plural(len(records), "dated finding" if dated_count == len(records) else "finding")
        order_note = ", newest first" if dated_count > 1 else ""
        feed = '<a href="../findings.xml" type="application/atom+xml">Follow new findings (Atom feed)</a>' if base_url else ""
        query = f"findings.html?{key}={quote(rid, safe='')}"
        chunks = [records[i:i+FINDINGS_PER_PAGE] for i in range(0, len(records), FINDINGS_PER_PAGE)]
        addresses = [path, *(path[:-5] + f"-{n}.html" for n in range(2, len(chunks) + 1))]
        for index, (address, rows) in enumerate(zip(addresses, chunks)):
            heading = f'Findings by {key}'
            prev = directories.link("../" + addresses[index-1], "← Newer") if index else ""
            more = directories.link("../" + addresses[index+1], "Older →") if index+1 < len(addresses) else ""
            pager = (f'<nav class="reader-pager" aria-label="Subject findings">{prev}'
                     f'<span>Page {index+1} of {len(chunks)}</span>{more}</nav>') if len(chunks) > 1 else ""
            recent = [r for r in rows if r.get("recorded_on")]
            rest = [r for r in rows if not r.get("recorded_on")]
            body = by_month(recent, "../", subject=True)
            if rest:
                body += ('<tbody id="month-undated"><tr class="findings-month"><th colspan="5" scope="rowgroup">'
                         'Undated findings</th></tr>' + "".join(finding_item(r, "../", subject=True) for r in rest) + "</tbody>")
            scope = f" · {len(rows):,} on this page" if pager else ""
            pages[address] = (
                f'<header class="subject-findings" data-findings-summary><p class="eyebrow">{heading}</p>'
                f'<h1>{_text(name)} · Latest findings</h1>'
                f'<p class="lead">{total} {subject}{order_note}{scope}. {read}</p>'
                + (place_note if key == "place" else "")
                + f'<nav class="reader-links" aria-label="Related findings"><a href="../findings.html">All latest findings</a>'
                + directories.link(f"../findings-by-{key}.html", "Other studies" if key == "study" else "Other places")
                + directories.link("../" + query, "Filter the complete log")
                + feed + '</nav></header>' + pager
                + months_nav(recent, len(rest)) + findings_table(body, len(rows), subject=True) + pager
            )
            extra_titles[address] = ("findings", f"{heading} · {name}" + (f", page {index+1}" if index else ""))

    # A branch's story is a public study of kind "family" (or "family study", the kind the docs' example uses)
    # naming people of the branch in its related_ids.
    family_studies = sorted(sorted((sid for sid, s in studies.items() if " ".join(str(s.get("kind") or "").replace("-", " ").replace("_", " ").casefold().split()) in ("family", "family study")
                                    and any(rid in people for rid in s.get("related_ids", []))), key=lambda sid: (str(studies[sid]["title"]).casefold(), sid)),
                            key=lambda sid: str(studies[sid].get("updated_on") or ""), reverse=True)
    story_rank = {sid: n for n, sid in enumerate(family_studies)}
    stories_of: dict[str, list[str]] = defaultdict(list)
    for sid in family_studies:
        for pid in dict.fromkeys(rid for rid in studies[sid].get("related_ids", []) if rid in people):
            stories_of[pid].append(sid)

    def story_kicker(row: dict[str, Any]) -> str:
        return f'<p class="eyebrow story-kicker">{_text(str(row["kind"]).replace("-", " ").replace("_", " ").strip().capitalize())}</p>'

    def story_read(sid: str) -> str:
        # The study's title is in the link's name, so every "Read the study" link says where it goes.
        return f'<a href="{study_urls[sid]}">Read the study<span class="sr-only">: {_text(studies[sid]["title"])}</span> →</a>'

    def branch_story(members: list[str]) -> str:
        """Under a branch's name: the family study naming most of its people in full, any others by title."""
        named = Counter(sid for pid in members for sid in stories_of.get(pid, ()))
        if not named:
            return ""
        found = sorted(named, key=lambda sid: (-named[sid], story_rank[sid]))
        first, row = found[0], studies[found[0]]
        others = [f'<a href="{study_urls[sid]}">{_text(studies[sid]["title"])}</a>' for sid in found[1:4]]
        more = len(found) - 1 - len(others)
        return (f'<div class="branch-story" data-study-id="{_text(first)}">{story_kicker(row)}<p class="branch-story-title">{_text(row["title"])}</p>'
                + (f'<p>{_text(row["summary"])}</p>' if row.get("summary") else "") + f'<p>{story_read(first)}</p>'
                + (f'<p class="meta">Also: {", ".join(others)}' + (f" and {more:,} more" if more > 0 else "") + ".</p>" if others else "") + "</div>")

    def family_stories() -> str:
        """The lead section of branches.html: the family studies as cards, newest first."""
        if not family_studies:
            return ""
        shown = family_studies[:BRANCH_STORIES]
        cards = "".join(f'<article class="card story-card" data-study-id="{_text(sid)}">{story_kicker(studies[sid])}<h3><a href="{study_urls[sid]}">{_text(studies[sid]["title"])}</a></h3>'
                        + (f'<p>{_text(studies[sid]["summary"])}</p>' if studies[sid].get("summary") else "")
                        + f'<p class="meta">{plural(len(set(studies[sid].get("related_ids", [])) & set(people)), "person")}</p><p>{story_read(sid)}</p></article>' for sid in shown)
        return ('<section class="family-stories" id="research-studies" aria-labelledby="family-studies"><h2 id="family-studies">Family studies</h2>'
                '<p>Written accounts of a family: who belonged to it, what the records show and what is still open. Each is also shown beside the surnames and groups below that include its people.</p>'
                + (f'<p class="meta">The {len(shown)} most recently updated of {len(family_studies):,} family studies. <a href="studies.html">All studies →</a></p>' if len(family_studies) > len(shown) else "")
                + f'<div class="card-grid">{cards}</div></section>')

    # Families and branches: surname groups and connected groups of recorded relatives.
    groups: dict[str, list[str]] = defaultdict(list)
    for pid in people:
        groups[canonical_surname(pid) or ""].append(pid)
    branch_rows = []
    for name, members in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0].casefold())):
        years = sorted(y for pid in members for e in events_by_person[pid] if e["kind"] in ("birth", "death", "baptism", "christening", "burial") and (y := year_of(e.get("date"))))
        where = Counter(e["place_id"] for pid in members for e in events_by_person[pid] if e.get("place_id") in places)
        founders = [pid for pid in members if not any(canonical_surname(r["object_id"]) == name for r in parents_of[pid])]
        founders.sort(key=lambda pid: (birth_order[pid], person_name(pid)))
        label = name or "No surname recorded"
        link = f'catalogue.html?surname={quote(name)}' if name else "catalogue.html"
        spellings = Counter(surname(pid) for pid in members)
        recorded_as = ("" if set(spellings) <= {name} else '<br><span class="meta">Recorded as '
                       + _text(", ".join(f"{s} ({n})" for s, n in sorted(spellings.items(), key=lambda item: (-item[1], item[0].casefold())))) + "</span>")
        branch_rows.append(f'<tr data-surname="{_text(name)}"><td><a href="{_text(link)}">{_text(label)}</a>{recorded_as}{branch_story(members)}</td><td>{len(members)}</td><td>{_text(f"{years[0]}–{years[-1]}" if years else "—")}</td><td>{pills([ref(pl, label=places[pl]["name"]) for pl, _ in where.most_common(3)]) or "—"}</td><td>' + ", ".join(ref(pid) for pid in founders[:3]) + "</td></tr>")
    parent_of = {pid: pid for pid in people}

    def find(pid: str) -> str:
        while parent_of[pid] != pid:
            parent_of[pid] = parent_of[parent_of[pid]]
            pid = parent_of[pid]
        return pid
    for row in project["relationships"]:
        if not rejected(row) and row["subject_id"] in people and row["object_id"] in people:
            a, b = find(row["subject_id"]), find(row["object_id"])
            if a != b:
                parent_of[b] = a
    components: dict[str, list[str]] = defaultdict(list)
    for pid in people:
        components[find(pid)].append(pid)
    connected = sorted((members for members in components.values() if len(members) > 1), key=lambda m: (-len(m), min(m)))
    singles = sum(1 for members in components.values() if len(members) == 1)
    def earliest_of(members: list[str]) -> str:
        return min(members, key=lambda pid: (birth_order[pid], person_name(pid)))

    def group_name(members: list[str]) -> str:
        """A connected group named for what it is, e.g. "Group of 42 people around Ada Fable", on branches and progress alike."""
        return f"Group of {plural(len(members), 'person')} around {person_name(earliest_of(members))}"

    component_rows = []
    for number, members in enumerate(connected[:60], 1):
        names = Counter(canonical_surname(pid) for pid in members if surname(pid))
        years = sorted(y for pid in members if (y := year_of(birth_dates[pid])))
        earliest = min(members, key=lambda pid: (birth_order[pid], person_name(pid)))
        component_rows.append(f'<tr><td><a href="tree.html?person={quote(earliest)}">{_text(group_name(members))}</a>{branch_story(members)}</td><td>{len(members)}</td><td>{_text(", ".join(n for n, _ in names.most_common(3)) or "—")}</td><td>{_text(f"{years[0]}–{years[-1]}" if years else "—")}</td><td>{ref(earliest)}</td></tr>')
    pages["branches.html"] = ('<p class="reader-links family-browse"><a href="family-groups.html">Browse family groups</a> · '
                              '<a href="data.html">Download research data</a></p><p class="eyebrow">Families &amp; places</p>'
                              '<h1>Families and places</h1><p>Surname groups use each person\'s first recorded surname'
                              + ("; spellings this project lists as variants of one surname are grouped under it" if name_variants else "")
                              + '. Connected groups are people joined by recorded relationships; separate groups may still be related through records not yet found.</p>'
                              + family_stories()
                              + '<h2>Surnames</h2>' + ('<div class="table-wrap"><table><thead><tr><th>Surname</th><th>People</th><th>Recorded years</th><th>Most recorded places</th><th>Earliest recorded</th></tr></thead><tbody>' + "".join(branch_rows) + '</tbody></table></div>' if branch_rows else '<p class="empty-state">No public people are available.</p>')
                              + '<h2>Connected groups</h2>' + ('<div class="table-wrap"><table><thead><tr><th>Group</th><th>People</th><th>Main surnames</th><th>Births</th><th>Earliest born</th></tr></thead><tbody>' + "".join(component_rows) + '</tbody></table></div>' if component_rows else '<p class="empty-state">No recorded relationships connect public people yet.</p>')
                              + (f'<p class="meta">{plural(len(connected) - 60, "smaller group")} {"is" if len(connected) == 61 else "are"} not listed.</p>' if len(connected) > 60 else "") + (f'<p class="meta">{plural(singles, "person")} {"has" if singles == 1 else "have"} no public recorded relatives.</p>' if singles else ""))

    def guide_examples() -> dict[str, str]:
        """One example from the site per guide entry: the first family link, by
        its first person's name, whose badge leads to that entry, and the first
        claim with each status. The projection holds only public records; both
        people are checked anyway, so a withheld person can never be named."""
        found: dict[str, str] = {}
        family_kinds = PARENT_KINDS | PARTNER_KINDS | SIBLING_KINDS
        links = sorted((r for r in project["relationships"] if str(r["kind"]).casefold() in family_kinds
                        and r["subject_id"] in people and r["object_id"] in people and r["subject_id"] != r["object_id"]),
                       key=lambda r: (person_name(r["subject_id"]), person_name(r["object_id"]), r["id"]))
        for r in links:
            confidence, kind, (a, b) = str(r.get("confidence") or "unknown"), str(r["kind"]).casefold(), (r["subject_id"], r["object_id"])
            # The same anchors metadata() links this link's badge to.
            anchors = [f'grade-{r["grade"]}' if grade_label(r, config.grades) else "confidence-tree-link" if confidence == "unknown" else f"confidence-{confidence}"]
            anchors += ["estimate"] * isinstance(r.get("estimate"), int) + ["tree-marked"] * bool(r.get("tree_status"))
            if all(anchor in found for anchor in anchors):
                continue
            role = (parent_role(r, sex.get(b)).lower() if kind in PARENT_KINDS else "spouse or partner" if kind in PARTNER_KINDS
                    else "half-sibling" if "half" in kind or "half" in str(r.get("pedigree") or "").casefold() else "sibling")
            pronoun = {"m": "his", "male": "his", "f": "her", "female": "her"}.get(sex.get(a, "").casefold(), "their")
            words = f"{person_name(a)} and {pronoun} {role} {person_name(b)}"
            for anchor in anchors:
                found.setdefault(anchor, f'<a href="{_text(people_urls[a])}#family-heading">{_text(words)}</a>')
        for c in sorted((c for c in project["claims"] if c.get("predicate") != "sex" and c["subject_id"] in people and c["id"] in record_routes),
                        key=lambda c: (person_name(c["subject_id"]), str(c["predicate"]), c["id"])):
            key = str(c.get("status") or "").casefold()
            if key in CLAIM_STATUS:
                found.setdefault(f"status-{key}", f'<a href="{_text(record_routes[c["id"]])}">{_text(person_name(c["subject_id"]))} — {_text(c["predicate"])}: {_text(c.get("value", ""))}</a>')
        return found

    examples = guide_examples()

    def guide_more(anchor: str) -> str:
        """Under an entry's meaning: what its grade usually rests on, and one example from the site."""
        basis = guide_basis(anchor, config.grades)
        return ((f'<dd class="guide-basis">Usually rests on: {_text(basis)}</dd>' if basis else "")
                + (f'<dd class="guide-example">Example: {examples[anchor]}</dd>' if anchor in examples else ""))

    def guide_glance() -> str:
        """The guide's index: each badge drawn once, as it appears around the
        site, with the first sentence of its meaning, linked to the full entry."""
        rank = ("documented", "probable", "possible", "unassessed", "conflict", "tree")
        groups: dict[str, list[tuple[str, str, str]]] = {key: [] for key in ("evidence", "Claim status", "Research status", "Record quality and finding types")}
        also = []
        for anchor, label, meaning, group in guide_entries(config.grades):
            family = badge_family(anchor, config.grades)
            if anchor.startswith(("confidence-", "grade-")) or anchor == "tree-marked":
                key = "evidence"
            elif anchor.startswith("status-"):
                key = group
            elif family == "kind":
                key = "Record quality and finding types"
            else:
                also.append(f'<a href="#{_text(anchor)}">{_text(label[0].lower() + label[1:] if label[1:2].islower() else label)}</a>')
                continue
            groups.setdefault(key, []).append((anchor, label, meaning.split(". ")[0].rstrip(".") + "."))
        groups["evidence"].sort(key=lambda row: rank.index(badge_family(row[0], config.grades)))  # stable: grades follow the grade they count as
        item = lambda row: f'<li>{badge(row[1], row[0])} <span class="glance-meaning">{_text(row[2])}</span></li>'
        lists = [f'<h3>From strongest to weakest, then conflicts</h3><ol class="glance-list">{"".join(map(item, groups.pop("evidence")))}</ol>']
        lists += [f'<h3>{_text(key)}</h3><ul class="glance-list">{"".join(map(item, rows))}</ul>' for key, rows in groups.items() if rows]
        return ('<section class="guide-glance" aria-labelledby="at-a-glance"><h2 id="at-a-glance">The labels at a glance</h2>'
                '<p>Each label is drawn here as it appears on the site; select one, here or on any page, to read its full entry.</p>'
                + "".join(lists) + (f'<p class="glance-also">Also: {", ".join(also)}.</p>' if also else "") + "</section>")

    guide = ['<p class="eyebrow">Evidence and confidence</p><h1>How to read the evidence</h1><p>Every relationship, claim and finding on this site carries a label describing how far it has been assessed. Labels never claim more than the record behind them. A family-tree export supplies assertions: it cannot by itself prove parentage, supply missing sources, or establish DNA findings.</p>', editorial.evidence_contents(config.grades), guide_glance()]
    current_group = None
    for anchor, label, meaning, group in guide_entries(config.grades):
        if group != current_group:
            guide.append(("</dl>" if current_group else "") + f'<h2>{_text(group)}</h2><dl class="evidence-guide">')
            current_group = group
        guide.append(f'<dt id="{_text(anchor)}">{_text(label)}</dt><dd>{_text(meaning)}</dd>' + guide_more(anchor))
    guide.append('</dl>' + editorial.evidence_wording(config.grades) + editorial.reading_terms())
    guide.append('<h2 id="privacy">Privacy</h2><p>Living people, people whose status is unknown, and restricted, licensed or private material are withheld from every page, search index, map and download. A missing person or record is therefore not evidence that they did not exist.</p>')
    pages["evidence.html"] = "".join(guide)

    def correction_mailto(pid: str) -> str:
        """A message that starts with the person's name and ID, and their page address when known."""
        body = ([f"Page: {base_url}{quote(people_urls[pid])}", ""] if base_url else []) + [
            "What is wrong, and what it should say:", "", "", "The record that shows it:", ""]
        subject = quote(f"Correction: {person_name(pid)} ({pid})", safe="")
        text = quote("\r\n".join(body), safe="")  # mailto: line breaks are CRLF (RFC 6068)
        return f'mailto:{quote(contact["email"], safe="@+")}?subject={subject}&body={text}'

    if "corrections.html" in routes:
        send = []
        if "email" in contact:
            send.append(f'<li>Email <a class="contact-address" data-feedback-email href="mailto:{_text(quote(contact["email"], safe="@+"))}">{_text(contact["email"])}</a>. '
                        'Each person\'s page has a <strong>Suggest a correction</strong> link that starts the message with their name and record ID.</li>')
        if "url" in contact:
            send.append(f'<li><a class="contact-address" href="{_text(contact["url"])}" rel="noreferrer">Send a correction online</a></li>')
        pages["corrections.html"] = (
            '<h1>Report a correction</h1><p>Found a mistake, or hold a record that would help? Corrections and new evidence are welcome. '
            'Every detail on this site rests on the records it cites, so a correction is most useful when it points to a record too.</p>'
            '<h2>What a useful correction contains</h2><ul>'
            '<li>The person\'s name and the address of their page on this site, or their record ID.</li>'
            '<li>The detail that is wrong, and what you think it should say.</li>'
            '<li>The record that shows it: where it is held, its reference and date, or a copy. If you know it from family papers or memory, say so.</li></ul>'
            '<p class="note"><strong>Please do not send details of people who may still be living.</strong></p>'
            '<h2>How to send it</h2><ul>' + "".join(send) + '</ul>'
            + (f'<p class="preserve-lines">{_text(contact["note"])}</p>' if "note" in contact else "")
            + '<h2>Imported trees</h2><p>Some details here may come from an imported family tree. If a person\'s page lists an external identifier, '
            'such as a profile on an online tree, a correction to an imported detail should also go to that tree, so the two stay in step.</p>'
            + editorial.corrections(config, directory_urls=directory_urls))
    numbers = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
    count = lambda n, one, many: f'{numbers[n] if n < len(numbers) else f"{n:,}"} {one if n == 1 else many}'
    listed = lambda items: items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    finding_ids = {f["id"] for f in project["findings"]}

    def on_date(e: dict[str, Any]) -> str:
        """A date inside a sentence: "on 12 Mar 1870", "in 1802", "c. 1801", or free text as recorded."""
        words, machine = display_date(e["date"], e.get("date_precision")), machine_date(e["date"], e.get("date_precision"))
        preposition = ("on " if machine and len(machine) == 10 else "in ") if words[:1].isdigit() or words[:3] in SHORT_MONTHS else ""
        return preposition + when(e["date"], e.get("date_precision"))

    def introduction(pid: str) -> str:
        """Plain sentences from the public record only: a missing event or relative means a missing clause."""
        prefix = "../"

        def phrase(kinds: tuple[tuple[str, str, str], ...]) -> tuple[str, str] | None:
            # The first recorded event of the first kind recorded, with a date or a place to state.
            for kind, alone, joined in kinds:
                found = next((e for e in events_by_person[pid] if str(e["kind"]).casefold() == kind and (e.get("date") or e.get("place_id") in places)), None)
                if found:
                    words = (f' {on_date(found)}' if found.get("date") else "") + (
                        f' in {ref(found["place_id"], prefix, places[found["place_id"]]["name"])}' if found.get("place_id") in places else "")
                    return alone + words, joined + words
            return None
        start = phrase((("birth", "was born", "was born"), ("baptism", "was baptised", "was baptised"), ("christening", "was baptised", "was baptised")))
        end = phrase((("death", "died", "died"), ("burial", "was buried", "buried")))
        sentences = []
        if start or end:
            sentences.append(f'{_text(person_name(pid))} ' + (f"{start[0]}, and {end[1]}" if start and end else start[0] if start else end[0]) + ".")
        all_parents, all_partners, all_children = kin(pid)
        parents = list(dict.fromkeys(r["object_id"] for r in all_parents if not rejected(r)))
        partners = {other for row, other in all_partners if not rejected(row)}
        children = {r["subject_id"] for r in all_children if not rejected(r)}
        clauses = ([f'{listed([ref(p, prefix) for p in parents])} as {"a parent" if len(parents) == 1 else "parents"}'] if parents else []) + (
            [count(len(partners), "spouse or partner", "spouses or partners")] if partners else []) + ([count(len(children), "child", "children")] if children else [])
        if clauses:
            sentences.append(f"This page lists {listed(clauses)}.")
        return f'<p class="lead intro">{" ".join(sentences)}</p>' if sentences else ""

    def latest_finding(pid: str) -> str:
        """The newest dated public finding about a person, and when research on them was last recorded."""
        newest = next((f for f in research_by_subject[pid] if f["id"] in finding_ids and f.get("recorded_on")), None)
        if not newest:
            return ""
        last = max([newest["recorded_on"]] + [s["updated_on"] for s in studies_by_subject[pid] if s.get("updated_on")])
        return ('<aside class="latest-finding" aria-labelledby="latest-finding-heading"><h2 id="latest-finding-heading">Latest finding</h2>'
                f'<p>{ref(newest["id"], "../", newest["conclusion"])}{metadata(newest, "../")}</p><p class="meta">Recorded {when(newest["recorded_on"])}</p>'
                f'<p class="meta research-date">Research last recorded {when(last)}</p></aside>')

    def vitals(pid: str) -> str:
        """Born and died, each with its recorded place linked; a baptism or burial stands in, named as such."""
        rows, recorded = [], False
        available = [e for e in events_by_person[pid] if e.get("date") or e.get("place_id") in places or e.get("place_wording")]
        labels = {"baptism": "Baptised", "christening": "Baptised", "burial": "Buried"}
        for kind, heading in (("birth", "Born"), ("death", "Died")):
            e = vital_event(available, kind)
            value = '<span class="meta">Not recorded</span>'
            if e:
                heading, recorded = labels.get(e["kind"].casefold(), heading), True
                date = when(e["date"], e.get("date_precision")) if e.get("date") else ""
                value = " · ".join(filter(None, (date, event_location(e, "../"))))
                if e.get("assessment_id"):
                    value += " · " + ref(e["assessment_id"], "../", e["vital_status"].replace("_", " "))
            rows.append(f"<div><dt>{heading}</dt><dd>{value}</dd></div>")
        return '<dl class="vitals">' + "".join(rows) + "</dl>" if recorded else ""

    def dna_line(pid: str) -> str:
        """The hero's line naming the person's DNA branch, its reported date and how they are attached to it."""
        bid = people[pid].get("haplogroup_id")
        if bid not in dna_branches:
            return ""
        details = ([str(people[pid]["haplogroup_note"])] if people[pid].get("haplogroup_note") else []) + ([f'branch dated {dna_branches[bid]["date"]}'] if dna_branches[bid].get("date") else [])
        return (f'<p class="dna-line"><span class="meta">{_text(config.dna_heading)}:</span> {ref(bid, "../", dna_branches[bid]["name"])}'
                + (f' <span class="meta">· {_text(" · ".join(details))}</span>' if details else "") + "</p>")

    parent_links = [r for r in project["relationships"] if str(r["kind"]).casefold() in PARENT_KINDS and r["subject_id"] in people and r["object_id"] in people]
    children_by_parent: dict[str, set[str]] = defaultdict(set)
    for r in parent_links:
        if not rejected(r):
            children_by_parent[r["object_id"]].add(r["subject_id"])
    has_parent = {child for children in children_by_parent.values() for child in children}

    @cache
    def descendants(pid: str) -> int:
        seen, todo = {pid}, [pid]
        while todo:  # a recorded loop is counted once, never followed forever
            for child in children_by_parent.get(todo.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    todo.append(child)
        return len(seen) - 1

    def profile_trees(pid: str) -> str:
        """Offer only populated views and count distinct, non-rejected descendants."""
        person = quote(pid, safe="")

        def tree_link(view, label, detail=""):
            count = f' <small>{detail}</small>' if detail else ""
            return f'<a href="../tree.html#view={view}&amp;person={person}">{label}{count}</a>'

        views = []
        count = descendants(pid)
        if count:
            views.append(tree_link("sun", "Family sun", f"{count:,} descendant" + ("s" if count != 1 else "")))
        if count or pid in has_parent:
            views.append(tree_link("hourglass", "Family tree"))
        views.append(tree_link("atlas", "Whole tree"))
        views.append(tree_link("lanes", "Timeline"))
        return '<nav id="profile-tree-links" aria-label="Tree views">' + "".join(views) + '</nav>'

    def outstanding_question(pid: str) -> str:
        rows = (r for r in research_by_subject[pid] if r.get("question")
                and str(r.get("status", "open")).casefold() in OUTSTANDING)
        row = min(rows, key=lambda r: (r["id"] != home["featured_question"],
                                       PRIORITY_ORDER.get(str(r.get("priority") or "normal").casefold(), 1), r["id"]),
                  default=None)
        if not row:
            return ""
        person = quote(pid, safe="")
        next_record = row.get("next_record")
        return ('<aside class="profile-question" aria-label="Open research question">'
                + f'<h2>{_text(row["question"])}</h2>'
                + (f'<p><strong>Next record to check</strong> · {_text(next_record)}</p>' if next_record else "")
                + '<p>' + ref(row["id"], "../", "Read the evidence") + " · "
                + f'<a href="../tree.html#view=branches&amp;person={person}">See the family tree</a> · '
                + f'<a href="../records.html?person={person}">Find records</a></p></aside>')

    def dossier_hero(pid: str, span: str, recorded_sex: str | None, explore: list[tuple[str, str]], opening: str) -> str:
        """The dossier's opening card: who, when, where, what to do next, and the latest finding beside it."""
        actions = '<p class="explore"><span class="meta">Explore:</span> ' + " ".join(f'<a href="../{_text(url)}">{_text(label)}</a>' for url, label in explore) + "</p>"
        if "corrections.html" in routes:
            actions += editorial.correction_link(routes, people_urls[pid], person=pid)
            actions += '<p class="suggest-correction">' + (f'<a href="{_text(correction_mailto(pid))}">Suggest a correction</a> · <a href="../corrections.html">What to include</a>'
                                                           if "email" in contact else '<a href="../corrections.html">Suggest a correction</a>') + "</p>"
        sex_line = f'<p class="meta recorded-sex">Recorded sex: {_text(recorded_sex)} {badge("Unassessed tree assertion", "status-asserted", "../")}</p>' if recorded_sex else ""
        sex_line += dna_line(pid)
        return ('<header class="dossier-hero"><div class="dossier-hero-main"><p class="eyebrow">Person dossier</p>'
                f'<h1>{_text(person_name(pid))}</h1>' + (f'<p class="lifespan">{_text(span)}</p>' if span else "") + f'<p class="record-id meta">Record ID: {_text(pid)}</p>'
                + opening + vitals(pid) + sex_line + f'<div class="dossier-actions">{actions}</div>'
                + profile_trees(pid) + "</div>" + latest_finding(pid) + "</header>" + outstanding_question(pid))

    def connected_pages(pid: str, personal_claims: list[dict[str, Any]]) -> str:
        """Every other page this person leads to, grouped, so a reader can move on without scrolling back up.
        Built from the public projection only, and capped per group so a busy person's page stays small."""
        prefix = "../"
        here: dict[str, list[str]] = {}
        for e in events_by_person[pid]:
            if e.get("place_id") in places:
                here.setdefault(e["place_id"], []).append(str(e["kind"]))
        cited: Counter[str] = Counter(citations[cid]["source_id"] for c in personal_claims
                                      for cid in dict.fromkeys([*c.get("citation_ids", []), *(e["citation_id"] for e in evidence_by_claim[c["id"]])]) if cid in citations)
        cited.update(citations[e["citation_id"]]["source_id"] for rel in relationships_by_person[pid]
                     for e in evidence_by_claim[rel["id"]] if e["citation_id"] in citations)
        all_parents, _, all_children = kin(pid)
        relatives = lambda ids: [ref(r, prefix) + (f' <span class="meta">{_text(lifespan(r))}</span>' if lifespan(r) else "") for r in dict.fromkeys(ids) if r in people]
        groups = [
            ("Places", "place", "places", [ref(p, prefix, places[p]["name"]) + f' <span class="meta">{_text(", ".join(dict.fromkeys(kinds)))}</span>' for p, kinds in here.items()]),
            ("Studies", "study", "studies", [f'<a href="{prefix}{study_urls[s["id"]]}">{_text(s["title"])}</a>' for s in studies_by_subject[pid]]),
            ("Sources cited", "source", "sources", [ref(sid, prefix, sources[sid].get("title", sid)) + f' <span class="meta">cited {n:,} time{"" if n == 1 else "s"}</span>'
                                                    for sid, n in sorted(cited.items(), key=lambda item: (-item[1], str(sources[item[0]].get("title", item[0])).casefold()))]),
            ("Surname", "page", "pages", [f'<a href="{prefix}catalogue.html?surname={_text(quote(canonical_surname(pid)))}">Everyone surnamed {_text(canonical_surname(pid))}</a>'] if canonical_surname(pid) else []),
            ("Parents", "dossier", "dossiers", relatives(r["object_id"] for r in all_parents if not rejected(r))),
            ("Children", "dossier", "dossiers", relatives(r["subject_id"] for r in all_children if not rejected(r))),
        ]
        cards = []
        for heading, one, many, items in groups:
            if items:
                more = len(items) - CONNECTED_LIMIT
                cards.append(f'<details class="connected-group"><summary>{heading} <span class="meta">{len(items):,} {one if len(items) == 1 else many}</span></summary><ul>'
                             + "".join(f"<li>{item}</li>" for item in items[:CONNECTED_LIMIT]) + "</ul>"
                             + (f'<p class="meta">and {more:,} more, listed in the sections above</p>' if more > 0 else "") + "</details>")
        if not cards:
            return ""
        return ('<h2 id="connected">Connected pages</h2><p class="meta">Other pages on this site for this person: places, studies, the sources cited, '
                'everyone of the same surname, and the dossiers of parents and children. Open a group to see its pages.</p>'
                '<div class="connected-pages">' + "".join(cards) + "</div>")

    def search_item(row: dict[str, Any], prefix: str = "", *, omit: str | None = None) -> str:
        """One search: when, where it looked, what it found (often nothing), what it could not cover and the records found."""
        found = [f"<li>{record_link(cid, prefix)}</li>" for cid in row.get("citation_ids", []) if cid in citations]
        others = [ref(rid, prefix, record_label(rid)) for rid in row.get("related_ids", []) if rid != omit]
        details = [("Searched", _text(row["search"])), ("Result", _text(row["result"]))]
        details += [("Limits", _text(row["limitation"]))] if row.get("limitation") else []
        details += [("Records found", '<ul class="finding-records">' + "".join(found) + "</ul>")] if found else []
        details += [("Also for" if omit else "For", ", ".join(others))] if others else []
        return (f'<li id="{_anchor(row["id"])}"><p class="search-date"><strong>{when(row.get("searched_on"), missing="Date not recorded")}</strong></p>'
                '<dl class="search-details">' + "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in details) + "</dl></li>")

    def research_log(pid: str) -> str:
        rows = searches_by_subject[pid]
        return ('<h2 id="research-log">Research log</h2>' + ('<p class="meta">Searches made for this person, newest first, including those that found nothing.</p>' if rows else "")
                + empty([search_item(r, "../", omit=pid) for r in rows], "No public searches recorded for this person.").replace('class="record-list"', 'class="record-list research-log"', 1))

    total_searches = len(searches_newest)
    search_chunks = [searches_newest[i:i + SEARCHES_PER_PAGE] for i in range(0, total_searches, SEARCHES_PER_PAGE)]
    def research_pager(prefix: str, current: int) -> str:
        links = []
        for p in range(1, len(search_chunks) + 1):
            href = f"{prefix}research.html#research-log" if p == 1 else f"{prefix}research-log/page-{p}.html"
            label = "Newest" if p == 1 else f"Page {p}"
            links.append(f'<li><a href="{href}"' + (' aria-current="page"' if p == current else '') + f'>{label}</a></li>')
        return '<nav class="research-log-pages" aria-label="Research log pages"><ol>' + "".join(links) + "</ol></nav>"
    # Paged log pages are deliberately simple lists: they work without the
    # browser script and keep old, unattached searches addressable forever.
    for n, chunk in enumerate(search_chunks[1:], 2):
        path = f"research-log/page-{n}.html"
        extra_titles[path] = ("research", f"Research log, page {n}")
        pager = research_pager("../", n)
        pages[path] = (f'<h1>Research log, page {n}</h1><p>Searches {((n - 1) * SEARCHES_PER_PAGE) + 1:,}–{min(n * SEARCHES_PER_PAGE, total_searches):,}, newest first. '
                       '<a href="../research.html">Open the newest searches</a>.</p>' + pager
                       + empty([search_item(r, "../") for r in chunk], "No public searches recorded.").replace('class="record-list"', 'class="record-list research-log"', 1) + pager)
    pager = research_pager("", 1) if len(search_chunks) > 1 else ""
    pages["research.html"] += ('<h2 id="research-log">Research log</h2><p>Where each search looked and what it found, including searches that found nothing, so that they need not be repeated.</p>'
                               + (f'<p class="result-count">The newest {LATEST_SEARCHES} of {total_searches:,} searches. Each person\'s page lists every search made for them.</p>' if total_searches > LATEST_SEARCHES
                                  else f'<p class="result-count">{total_searches} search{"" if total_searches == 1 else "es"}, newest first.</p>' if total_searches else "")
                               + pager + empty([search_item(r) for r in searches_newest[:LATEST_SEARCHES]], "No public searches recorded.").replace('class="record-list"', 'class="record-list research-log"', 1) + pager)

    biography_updates = profile_updates(studies, people, study_urls)

    def pending_updates_section(pid: str, person: dict[str, Any]) -> str:
        """The dossier's "Pending <tree> updates": each change still to make on the online tree, as the catalogue's tree
        menu counts it (catalogue_facets): a finding neither "reviewed" nor "applied" that changed a relationship of this
        person's. Only public findings, links and people reach here, so a withheld one is never listed."""
        tree = config.tree_name
        items = []
        for row in relationships_by_person[pid]:
            other = row["object_id"] if row["subject_id"] == pid else row["subject_id"]
            if other == pid or other not in people:
                continue
            kind = str(row["kind"]).casefold()
            # Worded from this person's side: the other end's role ("Father", "Daughter", "Spouse or partner").
            role = (child_role(row, sex.get(other)) if row["object_id"] == pid else parent_role(row, {"father": "m", "mother": "f"}.get(kind) or sex.get(other))
                    ) if kind in PARENT_KINDS else "Spouse or partner" if kind in PARTNER_KINDS else "Sibling" if kind in SIBLING_KINDS else str(row["kind"]).replace("_", " ").capitalize()
            for finding, change in changes_of.get(row["id"], []):
                if str(finding.get("status") or "").casefold() in ("reviewed", "applied"):
                    continue
                significance = change.get("significance")
                items.append(((-significance if isinstance(significance, int) else 1, str(finding.get("recorded_on") or "")),
                              f'<li data-relationship-id="{_text(row["id"])}"><p><span class="family-role">{_text(role)}</span> {ref(other, "../")} {change_chip(change, "../")}</p>'
                              + (f'<p class="meta">{_text(change["note"])}</p>' if change.get("note") else "")
                              + f'<p class="meta">Finding: {ref(finding["id"], "../", finding["conclusion"])}' + (f' · {when(finding["recorded_on"])}' if finding.get("recorded_on") else "") + "</p>"
                              + (f'<p class="meta pending-significance">Significance {significance} of 100</p>' if isinstance(significance, int) else "") + "</li>"))
        if not items:
            return ""
        # Most significant first, then the newest finding; a change with no significance follows those with one.
        items.sort(key=lambda item: item[0][1], reverse=True)
        items.sort(key=lambda item: item[0][0])
        more = len(items) - PENDING_LIMIT
        profile = _update_profile(person, config)
        link = (f'<p class="pending-profile"><a href="{_text(profile[1])}" rel="noreferrer">Open on {_text(profile[0])}<span aria-hidden="true"> ↗</span></a></p>' if profile else "")
        return (f'<h2 id="updates">Pending {_text(tree or "tree")} updates</h2><p class="meta">Changes the research supports making on {_text(tree or "the online tree")}, '
                'not yet marked reviewed or applied, each with the finding behind it.</p>' + empty([item for _, item in items[:PENDING_LIMIT]]).replace('class="record-list"', 'class="record-list pending-updates"', 1)
                + (f'<p class="meta">and {more:,} more, each noted beside its link under <a href="#relationships">All recorded relationships</a></p>' if more > 0 else "") + link)

    for pid, person in people.items():
        related_events = events_by_person[pid]
        subject_ids = {pid, *(e["id"] for e in related_events)}
        related_rels = relationships_by_person[pid]
        subject_ids.update(r["id"] for r in related_rels)
        personal_claims = [c for subject in sorted(subject_ids) for c in claims_by_subject[subject] if c.get("predicate") != "sex"]
        name_items = [f'<li>{_text(n["value"])} — {_text(n.get("kind", "unknown"))}{metadata(n, "../")}</li>' for n in person.get("names", [])]
        external = []
        shortcuts = public_profile_links(person.get("external_ids", []))
        for identifier in person.get("external_ids", []):
            label = _text(identifier["system"] + ": " + identifier["value"])
            known = public_profile_link(identifier)
            url = known[1] if known else _url(identifier.get("url"))
            provider = f' data-provider="{_text(known[0])}"' if known else ""
            if known and shortcuts.pop(known[0], None) == url:
                provider += " data-profile-shortcut"
            external.append("<li>" + (f'<a href="{_text(url)}"{provider} target="_blank" rel="noopener noreferrer">{label}</a>' if url else label) + "</li>")
        span = lifespan(pid)
        recorded_sex = sex.get(pid)
        content = f'<p class="eyebrow">Person dossier</p><h1>{_text(person_name(pid))}</h1>' + (f'<p class="lifespan">{_text(span)}</p>' if span else "") + f'<p class="record-id meta">Record ID: {_text(pid)}</p>'
        # Jump links are judged from the lists the sections below are built from, so a
        # section showing only its empty-state line is never linked.
        family_rows = parents_of[pid] or partners_of[pid] or children_of[pid] or [r for r, _ in siblings_of[pid] if r.get("confidence") != "disproved"]
        jumps = [("names", "Names", name_items), ("biography", "Biography", person.get("notes")), ("family-heading", "Family", family_rows),
                 ("events", "Events", related_events), ("claims", "Claims and evidence", personal_claims), ("studies", "Studies", studies_by_subject[pid]),
                 ("research", "Research", research_by_subject[pid]), ("research-log", "Research log", searches_by_subject[pid]), ("relationships", "All relationships", related_rels), ("external", "External identifiers", external)]
        linked_pages = connected_pages(pid, personal_claims)
        jumps.append(("connected", "Connected pages", linked_pages))
        updates = pending_updates_section(pid, person)
        update_link = "Pending updates" if updates else "Suggested biography"
        update_title = f'Pending {config.tree_name or "tree"} updates' if updates else update_link
        if pid in biography_updates:
            updates = (updates or '<h2 id="updates">Suggested biography</h2>') + biography_updates[pid]
        jumps.insert([key for key, _, _ in jumps].index("relationships"), ("updates", update_title, updates))
        explore = [(f"tree.html#view=branches&person={quote(pid)}", "Family tree"), (f"connections.html?a={quote(pid)}", "Find a connection"), (f"compare.html?a={quote(pid)}", "Compare")]
        explore.insert(1, (f"tree.html#view=atlas&person={quote(pid)}", "Atlas"))  # the whole-tree atlas, this person selected
        if canonical_surname(pid):
            explore.append((f"catalogue.html?surname={quote(canonical_surname(pid))}", f"Everyone surnamed {canonical_surname(pid)}"))
        if updates:
            explore.append((people_urls[pid] + "#updates", update_link))
        # The researcher's own notes, when there are any, open the page instead of generated sentences.
        content = dossier_hero(pid, span, recorded_sex, explore, "" if person.get("notes") else introduction(pid)) + '<div class="dossier-layout">'
        if any(filled for _, _, filled in jumps):
            content += '<nav class="page-sections" aria-label="On this page"><ol>' + "".join(f'<li><a href="#{key}">{label}</a></li>' for key, label, filled in jumps if filled) + "</ol></nav>"
        content += '<div class="dossier-body">'
        content += '<h2 id="names">Names</h2>' + empty(name_items)
        if person.get("notes"):
            content += '<h2 id="biography">Biography and notes</h2><p class="preserve-lines">' + _text(person["notes"]) + '</p>'
        if family_rows or not compact_people:
            content += family(pid)
        else:
            content += '<h2 id="family-heading">Family</h2><p class="empty-state">No public family links recorded.</p>'
        content += '<h2 id="events">Events</h2>' + empty([event(e, "../", dossier=True) for e in related_events])
        # Avoid repeating the same empty lists thousands of times. The menu and
        # linked sections still use the same tests for public content.
        if personal_claims or not compact_people:
            content += '<h2 id="claims">Claims, citations and evidence</h2>' + (
                "".join(claim(c, "../") for c in personal_claims) or '<p>No public claims recorded for this person.</p>')
        if studies_by_subject[pid] or not compact_people:
            content += '<h2 id="studies">Studies</h2>'
            if not research_by_subject[pid]:
                content += research_pages.topics(study_topics(pid))
            content += empty([
                f'<li id="{topic_anchor(s)}"><a href="../{study_urls[s["id"]]}">{_text(s["title"])}</a> {study_meta(s, "../")}</li>'
                for s in studies_by_subject[pid]], "No public studies mention this person.")
        if research_by_subject[pid] or not compact_people:
            content += '<h2 id="research">Research</h2>' + profile_research(pid)
        if searches_by_subject[pid] or not compact_people:
            content += research_log(pid)
        content += updates
        if related_rels or not compact_people:
            content += '<h2 id="relationships">All recorded relationships</h2>' + empty([relationship(r, "../") for r in related_rels])
        if external or not compact_people:
            content += '<h2 id="external">External identifiers</h2>' + empty(external)
        content += linked_pages + "</div></div>"
        pages[people_urls[pid]] = content

    # Place pages: where a place sits among the places recorded around it, and
    # who and what is recorded there. Every list is capped by count and by size,
    # so a busy town or a country of many parishes stays one small page.
    def place_chain(pid: str) -> list[str]:
        """The places containing this one, broadest first; a loop in ``parent_id`` stops the walk."""
        chain, seen, parent = [], {pid}, places[pid].get("parent_id")
        while parent in places and parent not in seen:
            chain.append(parent)
            seen.add(parent)
            parent = places[parent].get("parent_id")
        return chain[::-1]

    def place_list(items: list[str], noun: str, budget: int = PLACE_PEOPLE_BYTES // 3) -> str:
        kept, size = [], 0
        for item in items[:PLACE_LIST_LIMIT]:
            size += len(item)
            if kept and size > budget:
                break
            kept.append(item)
        more = len(items) - len(kept)
        return "<ul>" + "".join(kept) + "</ul>" + (f'<p class="meta">and {more:,} more {noun}</p>' if more > 0 else "")

    def place_locator(p: dict[str, Any], prefix: str) -> str:
        """The bundled basemap cropped around one supplied coordinate, with a marker."""
        if p.get("latitude") is None or p.get("longitude") is None:
            return ""
        x, y = map_xy(p["longitude"], p["latitude"])
        broad = p.get("precision") in BROAD_PRECISIONS
        shapes, credit = "", ""
        if boundary := p.get("public_boundary"):
            paths, points = boundary_paths(boundary)
            left, top, w, h = locator_box([(x, y), *points], 0.03)
            box = f"{left:.6f} {top:.6f} {w:.6f} {h:.6f}"
            shapes = "".join(f'<path class="place-boundary" fill-rule="evenodd" d="{path}"/>' for path in paths)
            credit = f'<span class="boundary-credit">{_text(boundary["credit"])}</span>'
            radius = f"{w * (0.022 if broad else 0.011):.6f}"
        else:
            w, h = 240, 120
            left, top = min(max(x - w / 2, 0), 960 - w), min(max(y - h / 2, 0), 480 - h)
            box = f"{left:.1f} {top:.1f} {w} {h}"
            radius = "5" if broad else "2.5"
        return (f'<figure class="place-locator"><svg class="place-map" viewBox="{box}" role="img" aria-label="{_text("Map marker for " + str(p["name"]))}">'
                f'<rect width="960" height="480" fill="#e8efec"/><image href="{prefix}assets/world.svg" width="960" height="480"/>'
                f'{shapes}<circle cx="{x:.6f}" cy="{y:.6f}" r="{radius}"' + (' class="broad"' if broad else "") + '/></svg>'
                '<figcaption>Supplied coordinates on a Natural Earth overview' + ("; the ring marks a place located only broadly" if broad else "")
                + f". Not a street map.{credit}</figcaption></figure>")

    def place_events(here: list[dict[str, Any]], prefix: str) -> str:
        """A place's events as a Year · Event · Person · Source table in date order, capped like its other lists.
        The source is what the event's own claims cite; nothing is matched by name or date."""
        rows, size = [], 0
        for e in here[:PLACE_LIST_LIMIT]:
            year = year_of(e.get("date"))
            qualifier = re.match(r"\s*(ABOUT|ABT|EST|CAL|CIRCA|CA|C|BEF|BEFORE|AFT|AFTER|BET|FROM|INT)\b\.?", str(e.get("date") or "").upper())
            shown = ({"BEF": "bef. ", "BEFORE": "bef. ", "AFT": "aft. ", "AFTER": "aft. "}.get(qualifier[1], "c. ") if qualifier else "") + str(year) if year else "—"
            who = sorted((set(e.get("participant_ids", [])) | event_owners[e["id"]]) & people.keys(), key=lambda i: (person_name(i).casefold(), i))
            cited = list(dict.fromkeys(citations[cid]["source_id"] for c in claims_by_subject.get(e["id"], [])
                                       for cid in [*c.get("citation_ids", []), *(ev["citation_id"] for ev in evidence_by_claim.get(c["id"], []))]
                                       if cid in citations and citations[cid]["source_id"] in sources))
            source = (", ".join(ref(sid, prefix, sources[sid]["title"]) for sid in cited[:2]) + (f' <span class="meta">and {len(cited) - 2:,} more</span>' if len(cited) > 2 else "")
                      if cited else '<span class="meta">None linked</span>')
            row = (f'<tr data-year="{year or ""}"><td>{_text(shown)}</td><td>{_text(str(e["kind"]).capitalize())}'
                   + (f'<span class="meta">{_text(e["description"])}</span>' if e.get("description") else "") + "</td>"
                   f'<td>{", ".join(ref(i, prefix) for i in who) or "—"}</td><td>{source}</td></tr>')
            size += len(row)
            if rows and size > PLACE_PEOPLE_BYTES:
                break
            rows.append(row)
        more = len(here) - len(rows)
        return ('<div class="table-wrap"><table class="place-events" data-place-events><thead><tr><th scope="col" aria-sort="ascending">Year</th>'
                '<th scope="col">Event</th><th scope="col">Person</th><th scope="col">Source</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
                + (f'<p class="meta">and {more:,} more events</p>' if more > 0 else ""))

    for pid, url in place_urls.items():
        prefix, p = "../", places[pid]
        content = f'<section class="place-hero"><div><p class="eyebrow">Place</p><h1>{_text(p["name"])}</h1>'
        chain = place_chain(pid)
        if chain:
            content += '<p class="place-chain"><span class="meta">Within</span> ' + " › ".join(ref(c, prefix, places[c]["name"]) for c in chain) + "</p>"
        provenance = f'<p class="record-id meta">Record ID: {_text(pid)}</p>'
        coords = p.get("latitude") is not None and p.get("longitude") is not None
        details = f'{p["latitude"]}, {p["longitude"]}' if coords else "Coordinates not supplied"
        if coords and p.get("precision"):
            details += f' · located to {p["precision"]} level' if p["precision"] != "exact" else " · exact location"
        provenance += f'<p>{_text(details)}</p>'
        here = events_by_place.get(pid, [])
        who: dict[str, list[dict[str, Any]]] = {}
        for e in here:  # already in date order
            for person_id in sorted((set(e.get("participant_ids", [])) | event_owners[e["id"]]) & people.keys(), key=lambda i: (person_name(i).casefold(), i)):
                who.setdefault(person_id, []).append(e)
        years = sorted(y for e in here if (y := year_of(e.get("date"))))
        span = (f"{years[0]}" if years[0] == years[-1] else f"{years[0]}–{years[-1]}") if years else None
        listing = (place_pages.get(pid) or "places.html") + "#" + _anchor(pid)
        content += (f'<p class="lead">{count(len(here), "public event is", "public events are").capitalize()} recorded here'
                    + (f', involving {count(len(who), "person", "people")}' if who else "") + (f'; recorded years {span}' if span else "; none has a recorded year" if here else "")
                    + f'. <a href="{prefix}{_text(listing)}">Listed with its region</a>.</p>')
        content += ('<details class="place-origin"><summary>Record and source detail</summary>'
                    + provenance + '</details></div><div class="place-stats">' + place_locator(p, prefix) + '</div></section>')
        content += '<h2>Places within it</h2>' + (place_list([
            f'<li>{ref(c["id"], prefix, c["name"])}' + (f' <span class="meta">{facts}</span>' if (facts := ", ".join(
                ([count(len(events_by_place[c["id"]]), "event", "events")] if events_by_place.get(c["id"]) else [])
                + ([count(len(sub_places[c["id"]]), "place", "places") + " within"] if sub_places.get(c["id"]) else []))) else "") + "</li>"
            for c in sub_places.get(pid, [])], "places") if sub_places.get(pid) else '<p class="empty-state">No public places are recorded within this one.</p>')
        content += '<h2 id="place-events">Events recorded here</h2>' + (place_events(here, prefix) if here else '<p class="empty-state">No public events are recorded at this place.</p>')
        names = Counter(canonical_surname(person_id) for person_id in who if canonical_surname(person_id))
        content += '<h2>Surnames recorded here</h2>' + (place_list([
            f'<li><a href="{prefix}catalogue.html?surname={_text(quote(name))}">{_text(name)}</a> <span class="meta">({n:,})</span></li>'
            for name, n in sorted(names.items(), key=lambda item: (-item[1], item[0].casefold()))], "surnames") if names else '<p class="empty-state">No surnames recorded here.</p>')
        content += '<h2>Studies</h2>' + (place_list([f'<li><a href="{prefix}{study_urls[s["id"]]}">{_text(s["title"])}</a> {study_meta(s, prefix)}</li>' for s in studies_by_subject[pid]], "studies")
                                         if studies_by_subject.get(pid) else '<p class="empty-state">No public studies mention this place.</p>')
        pages[url] = content
        extra_titles[url] = ("map", str(p["name"]))
    cohort_rows = []

    def statistics() -> str:
        """Counts of the public projection only: a withheld person or record is never counted, so a table
        describes what is published. A table with nothing to count is left out."""
        def table(key: str, heading: str, columns: tuple[str, ...], rows: list[tuple[tuple[str, ...], int]], note: str = "", once: int = 0) -> tuple[str, str]:
            """A chart card: ``rows`` are (escaped cells, count) in reading order; bars sit on a track scaled to the largest count.
            ``once`` counts the names left out because a single person bears them, so a long tail of ones does not fill the card."""
            if not rows and not once:
                return key, ""
            top = max((n for _, n in rows), default=0) or 1  # a table of zero counts still draws
            body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + '<td class="count"><div class="meter"><div class="bar-track" aria-hidden="true">'
                           f'<div class="bar" style="--w:{max(1, round(n * 100 / top))}%"></div></div><span>{n:,}</span></div></td></tr>' for cells, n in rows[:STATISTICS_ROWS])
            more = [f"{len(rows) - STATISTICS_ROWS:,} more not listed."] if len(rows) > STATISTICS_ROWS else []
            once_words = f"{once:,} {'name' if once == 1 else 'names'} recorded once"
            more += [once_words + "."] if once and rows else []
            return key, (f'<section class="chart-card"><h3 id="{key}">{_text(heading)}</h3>' + (f'<p class="meta">{note}</p>' if note else "")
                    + (f'<div class="table-wrap"><table class="statistics" aria-labelledby="{key}"><thead><tr>' + "".join(f'<th scope="col">{_text(c)}</th>' for c in columns)
                       + f"</tr></thead><tbody>{body}</tbody></table></div>" if rows else f'<p class="empty-state">{once_words}; none is shared by two or more people.</p>')
                    + (f'<p class="meta chart-more">{" ".join(more)}</p>' if more else "") + "</section>")

        ranked = lambda counts: sorted(counts.items(), key=lambda item: (-item[1], str(item[0]).casefold()))
        region_of = {p["id"]: region for region, members in regions.items() for p in members}
        region_link = lambda region: f'<a href="{region_pages[region][0] if compact_places else "places.html#" + _anchor("region:" + region)}">{_text(region)}</a>'
        # Keep the date and region on the same account as the profile, including reviewed alternatives.
        births = {pid: vital_event(events_by_person[pid], "birth") or {} for pid in people}
        centuries = Counter(year // 100 * 100 for e in births.values() if (year := year_of(e.get("date"))))
        undated = len(people) - sum(centuries.values())
        birth_region = {pid: region_of.get(event.get("place_id")) for pid, event in births.items()}
        death_region = {pid: region_of.get((vital_event(events_by_person[pid], "death") or {}).get("place_id")) for pid in people}
        born_in = Counter(region for region in birth_region.values() if region)
        if set(born_in) <= {UNPLACED_REGION}:  # no birthplace names a broader jurisdiction: nothing to group
            born_in.clear()

        def forename(pid: str) -> str:
            """The first forename of the name the site shows: its recorded given name, else the name without its surname."""
            n = next((n for n in people[pid].get("names", []) if n.get("value")), {})
            text = n.get("given") or re.sub(r"/[^/]*/", " ", str(n.get("value") or ""))
            if not n.get("given") and n.get("surname") and text.rstrip().endswith(n["surname"]):
                text = text.rstrip()[:-len(n["surname"])]
            word = next(iter(text.split()), "")
            return word if any(c.isalpha() for c in word) else ""
        for pid, person in people.items():
            born = birth_region[pid]
            died = death_region[pid]
            external = " ".join(i["value"] for i in person.get("external_ids", []) if i.get("value"))
            cohort_rows.append([pid, person_name(pid), people_urls[pid], vital_year(births[pid].get("date")),
                                forename(pid), canonical_surname(pid), cohorts.sex_label(sex.get(pid)),
                                "" if born == UNPLACED_REGION else born, "" if died == UNPLACED_REGION else died, external])
        given = Counter(name for pid in people if (name := forename(pid)))
        surnames = Counter(name for pid in people if (name := canonical_surname(pid)))
        families = Counter({pid: n for pid in people if (n := len({r["subject_id"] for r in children_of[pid] if not rejected(r)}))})
        place_events = Counter({plid: len(rows) for plid, rows in events_by_place.items() if plid in places})
        moves = Counter((birth_region[pid], death_region[pid]) for pid in people
                        if UNPLACED_REGION not in (birth_region[pid], death_region[pid]) and birth_region[pid] and death_region[pid])
        stayed = sum(n for (born, died), n in moves.items() if born == died)
        moves = Counter({pair: n for pair, n in moves.items() if pair[0] != pair[1]})
        kinds: Counter[str] = Counter()
        kind_label: dict[str, str] = {}
        for row in project["events"]:
            key = str(row["kind"]).casefold()
            kinds[key] += 1
            kind_label.setdefault(key, str(row["kind"])[:1].upper() + str(row["kind"])[1:])
        # Assessed: any family link with a grade or a stated confidence; an unassessed tree link is not.
        assessed = sum(1 for row in project["relationships"] if grade_label(row, config.grades) or str(row.get("confidence") or "unknown") != "unknown")
        questions = sum(1 for q in project["questions"] if str(q.get("status") or "open").casefold() in OUTSTANDING)
        people_tables = dict((
            table("birth-centuries", "Births by century", ("Century", "People"),
                  [((f"{c}–{c + 99}",), n) for c, n in sorted(centuries.items())],
                  "From each person's recorded birth year, or baptism year when no birth is dated."
                  + (f" {undated:,} {'person has' if undated == 1 else 'people have'} no recorded year." if centuries and undated else "")),
            table("birth-regions", "Births by country or region", ("Country or region", "People"),
                  [((region_link(r),), born_in[r]) for r in sorted(born_in, key=lambda r: (r == UNPLACED_REGION, -born_in[r], r.casefold()))],
                  "The last part of each birthplace name as recorded, as on the places page."),
            table("given-names", "Most common given names", ("Given name", "People"), [((_text(name),), n) for name, n in ranked(given) if n > 1],
                  "The first forename of each person's main recorded name, where two or more people share it.", once=sum(1 for n in given.values() if n == 1)),
            table("surnames", "Most common surnames", ("Surname", "People"),
                  [((f'<a href="catalogue.html?surname={_text(quote(name))}">{_text(name)}</a>',), n) for name, n in ranked(surnames) if n > 1],
                  "Each person's first recorded surname, where two or more people share it" + ("; spellings this project lists as variants of one surname are counted under it." if name_variants else "."),
                  once=sum(1 for n in surnames.values() if n == 1)),
            table("families", "Largest families", ("Parent", "Recorded children"),
                  [((ref(pid),), n) for pid, n in sorted(families.items(), key=lambda item: (-item[1], person_name(item[0]).casefold(), item[0]))],
                  "Parents with the most recorded children; links assessed as disproved are not counted."),
            table("places", "Most recorded places", ("Place", "Events"),
                  [((ref(plid, "", places[plid]["name"]),), n) for plid, n in sorted(place_events.items(), key=lambda item: (-item[1], str(places[item[0]]["name"]).casefold(), item[0]))]),
            table("migrations", "From birth to death", ("Born in", "Died in", "People"),
                  [((region_link(born), region_link(died)), n) for (born, died), n in ranked(moves)],
                  "People whose recorded birth (or baptism) and death (or burial) places are in different countries or regions."
                  + (f" {stayed:,} {'person was' if stayed == 1 else 'people were'} born and died in the same one." if stayed else "")),
            table("event-kinds", "Events by kind", ("Kind", "Events"), [((_text(kind_label[k]),), n) for k, n in ranked(kinds)]),
        ))
        share = f"{100 * assessed / len(project['relationships']):.0f}%" if project["relationships"] else "—"
        kpi = lambda value, words, url: f'<div><dt><a href="{url}">{_text(words)}</a></dt><dd>{value}</dd></div>'
        panel = ('<section class="stat-panel" aria-labelledby="at-a-glance"><h2 id="at-a-glance" class="sr-only">At a glance</h2>'
                 '<details><summary>All catalogue totals</summary>'
                 f'<p>{len(people):,} {"person" if len(people) == 1 else "people"}, {len(project["events"]):,} events and {len(project["places"]):,} places. '
                 'These figures cover public records only.</p><dl>'
                 + kpi(f"{len(people):,}", "people" if len(people) != 1 else "person", "catalogue.html")
                 + kpi(f"{len(project['events']):,}", "events" if len(project["events"]) != 1 else "event", "timeline.html")
                 + kpi(f"{len(project['places']):,}", "places" if len(project["places"]) != 1 else "place", "places.html")
                 + kpi(f"{len(project['sources']):,}", "sources" if len(project["sources"]) != 1 else "source", "sources.html")
                 + kpi(share, f"of {len(project['relationships']):,} family {'link' if len(project['relationships']) == 1 else 'links'} assessed", "progress.html")
                 + kpi(f"{questions:,}", "open questions" if questions != 1 else "open question", "research.html") + "</dl></details></section>")
        partners = ((pid, partner) for pid, links in partners_of.items() for r, partner in links
                    if pid < partner and not rejected(r))
        branches = [(person_name(earliest_of(group)), family_path(earliest_of(group)), len(group))
                    for group in connected[:12]]
        parent_pairs = ((pid, r["object_id"]) for pid, rows in parents_of.items() for r in rows
                        if r["object_id"] != pid and not rejected(r))
        footprint, anchors = stats.geography(places, region_of, place_events)
        mapped = sum(1 for pid, count in place_events.items() if count and places[pid].get("latitude") is not None
                     and places[pid].get("longitude") is not None)
        highlights = [
            ("People", len(people), "catalogue.html"),
            ("Recorded events", len(project["events"]), "events.html"),
            ("Mapped places with events", mapped, "map.html"),
            ("Birth and death in different regions", sum(moves.values()), "#statistics-view-journeys"),
        ]
        project_label = " ".join(config.brand) if (config.raw.get("site") or {}).get("brand_caption") else config.brand[0]
        return (f'<header class="statistics-head"><div><p class="eyebrow">{_text(project_label)}</p><h1>Statistics explorer</h1></div>'
                '<a href="about-data.html">About the collection <span aria-hidden="true">↗</span></a></header>'
                + stats.sections(panel, people_tables, cohort_rows, partners, branches, parent_pairs,
                                 project=config.brand[0], linked=sum(map(len, connected)), footprint=footprint, anchors=anchors,
                                 highlights=highlights)
                + '<p class="see-also">How far the research has got, from assessed family links to connected groups and open questions, is on '
                  '<a href="progress.html">Research progress</a>.</p>')
    pages["statistics.html"] = statistics()
    # Research progress: how far the research has got, not what the record
    # contains. Counted from the public projection only, like every other page.
    progress_order = list(dict.fromkeys(key for standard in ("documented", "probable", "possible", "unknown", "disproved")
                                        for key in [*(g for g, grade in config.grades.items() if grade["confidence"] == standard), standard]))
    progress_rank = {key: index for index, key in enumerate(progress_order)}  # strongest first

    def assessed_as(row: dict[str, Any]) -> str:
        return row["grade"] if row.get("grade") in config.grades else str(row.get("confidence") or "unknown")

    def assessed_words(key: str, prefix: str = "") -> str:
        """A link grade in the project's wording, linked to its guide entry."""
        words = str(config.grades[key]["label"]) if key in config.grades else confidence_label(key, relationship=True)
        anchor = f"grade-{key}" if key in config.grades else "confidence-tree-link" if key == "unknown" else f"confidence-{key}"
        return f'<a href="{prefix}evidence.html#{_text(anchor)}">{_text(words)}</a>'

    def progress_table(caption: str, head: tuple[str, ...], rows: list[str]) -> str:
        return (f'<div class="table-wrap"><table class="progress-table"><caption>{_text(caption)}</caption><thead><tr>'
                + "".join(f'<th scope="col">{_text(h)}</th>' for h in head) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    def progress_chart(snapshots: list[dict[str, Any]]) -> str:
        """A static line of the share of people with an assessed parent link, one point per snapshot, with the figures as a table."""
        share = lambda s: 100 * s["with_assessed_parent"] / s["people"] if s["people"] else 0.0
        rows = [f'<tr><th scope="row">{when(s["date"])}</th><td>{s["people"]:,}</td><td>{s["with_assessed_parent"]:,}</td><td>{share(s):.1f}%</td></tr>'
                for s in reversed(snapshots)]
        table = ('<details class="progress-history-text"><summary>Snapshots as a table</summary>'
                 + progress_table("Share of people with an assessed parent link, newest first", ("Newest finding", "People", "With an assessed parent", "Share"), rows) + "</details>")
        if len(snapshots) < 2:
            return '<p class="meta">One snapshot so far; a line is drawn once the newest finding date changes.</p>' + table
        width, left, right, top, bottom = 640, 44, 620, 12, 172
        x = lambda i: left + (right - left) * i / (len(snapshots) - 1)
        y = lambda value: bottom - (bottom - top) * value / 100
        grid = "".join(f'<path class="grid" d="M{left} {y(v):.1f}H{right}"/><text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v}%</text>' for v in (0, 25, 50, 75, 100))
        line = '<path class="share-line" d="' + "".join(f'{"M" if i == 0 else "L"}{x(i):.1f} {y(share(s)):.1f}' for i, s in enumerate(snapshots)) + '"/>'
        points = "".join(f'<circle cx="{x(i):.1f}" cy="{y(share(s)):.1f}" r="4.5"><title>{_text(display_date(s["date"]))}: {share(s):.1f}% of {plural(s["people"], "person")}</title></circle>'
                         for i, s in enumerate(snapshots))
        dates = (f'<text x="{left}" y="{bottom + 20}" text-anchor="start">{_text(display_date(snapshots[0]["date"]))}</text>'
                 f'<text x="{right}" y="{bottom + 20}" text-anchor="end">{_text(display_date(snapshots[-1]["date"]))}</text>')
        summary = (f"Share of people with an assessed parent link over {len(snapshots)} snapshots, from {share(snapshots[0]):.1f}% on {display_date(snapshots[0]['date'])}"
                   f" to {share(snapshots[-1]):.1f}% on {display_date(snapshots[-1]['date'])}")
        return (f'<figure class="progress-history"><svg class="progress-chart" viewBox="0 0 {width} {bottom + 28}" role="img" aria-label="{_text(summary)}">'
                f'{grid}{line}{points}{dates}</svg><figcaption>{_text(summary)}. Snapshots are evenly spaced, not drawn to scale in time.</figcaption></figure>' + table)

    progress_root = previous_output if previous_output is not None else directory
    progress_path = progress_root / "data" / "progress-history.json"
    loaded = {}
    snapshots: dict[str, dict[str, Any]] = {}
    if (not progress_path.parent.is_symlink() and not progress_path.is_symlink()
            and progress_path.is_file() and progress_path.stat().st_size <= 16 * 1024 * 1024):
        # Only well-formed counts carry forward: the file is generated, but it sits
        # in a directory anyone may have edited, and nothing else of it is printed.
        try:
            loaded = json.loads(progress_path.read_text(encoding="utf-8"))
        except (ValueError, OSError, RecursionError):
            loaded = {}
        if not isinstance(loaded, dict):
            loaded = {}
        saved_counts = loaded.get("snapshots")
        for row in saved_counts if isinstance(saved_counts, list) else []:
            if (isinstance(row, dict) and isinstance(row.get("date"), str) and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", row["date"])
                    and all(type(row.get(k)) is int and row[k] >= 0 for k in ("people", "with_assessed_parent"))):
                snapshots[row["date"]] = {k: row[k] for k in ("date", *PROGRESS_COUNTS) if k == "date" or (type(row.get(k)) is int and row[k] >= 0)}
    with_assessed_parent = {r["subject_id"] for r in parent_links if str(r.get("confidence") or "unknown") != "unknown"}
    by_assessment = Counter(assessed_as(r) for r in parent_links)
    group_links: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in project["relationships"]:  # the links that join the connected groups on the branches page
        if not rejected(row) and row["subject_id"] in people and row["object_id"] in people:
            group_links[find(row["subject_id"])].append(row)
    group_rows, weakest = [], Counter()
    for number, members in enumerate(connected, 1):
        link_grades = sorted((assessed_as(r) for r in group_links[find(members[0])]), key=progress_rank.__getitem__)
        weakest[link_grades[-1]] += 1
        if number <= 60:
            names = Counter(canonical_surname(pid) for pid in members if surname(pid))
            group_rows.append(f'<tr><th scope="row">{_text(group_name(members))}</th><td>{len(members)}</td><td>{len(link_grades)}</td><td>{_text(", ".join(n for n, _ in names.most_common(3)) or "—")}</td>'
                              f'<td>{assessed_words(link_grades[0])}</td><td>{assessed_words(link_grades[-1])}</td></tr>')
    heads = sorted(((descendants(pid), pid) for pid in people if pid not in has_parent and pid in children_by_parent),
                   key=lambda item: (-item[0], person_name(item[1]).casefold(), item[1]))
    alone = sum(1 for pid in people if pid not in has_parent and pid not in children_by_parent)
    open_questions = sum(1 for q in project["questions"] if str(q.get("status") or "open").casefold() in OUTSTANDING)
    draft_findings = sum(1 for f in project["findings"] if str(f.get("status") or "draft").casefold() == "draft")
    if dated:
        # Dated by the newest finding, never the clock: a rebuild of the same
        # research writes the same file, and a new finding date adds a snapshot.
        snapshots[dated[0]["recorded_on"]] = {"date": dated[0]["recorded_on"], "people": len(people), "with_assessed_parent": len(with_assessed_parent),
                                              "parent_links": len(parent_links), "assessed_parent_links": sum(n for k, n in by_assessment.items() if k != "unknown"),
                                              "connected_groups": len(connected), "family_heads": len(heads), "open_questions": open_questions, "draft_findings": draft_findings}
    history = [snapshots[d] for d in sorted(snapshots)][-60:]
    percent = lambda n, total: f"{100 * n / total:.1f}%" if total else "—"
    stat = lambda value, words: f'<div class="stat"><strong>{value}</strong><small>{_text(words)}</small></div>'
    changed = [f for f in dated if f.get("changes")][:20]
    recent = [f'<li><p class="meta">{when(f["recorded_on"])}</p><p>{ref(f["id"], "", f["conclusion"])}</p><ul class="finding-changes">'
              + "".join(f'<li>{ref(c["record_id"], "", changed_label(c["record_id"]))} {change_chip(c)}</li>' for c in f["changes"])
              + "</ul></li>" for f in changed]
    pages["progress.html"] = (
        '<h1>Research progress</h1><p>How far the research has got: which family links have been assessed against records, how well the connected groups hold together, '
        'and which families still have no recorded parents. Counts cover the public records on this site only.</p>'
        + '<div class="stats">' + stat(percent(len(with_assessed_parent), len(people)), "people with an assessed parent link")
        + stat(f"{len(parent_links):,}", "parent links") + stat(f"{len(connected):,}", "connected groups")
        + stat(f"{open_questions:,}", "open questions") + stat(f"{draft_findings:,}", "draft findings") + "</div>"
        + f'<p>{len(with_assessed_parent):,} of {len(people):,} people have at least one parent link that has been assessed, whatever the outcome; '
        'an unassessed tree link does not count. <a href="research.html">Open questions and draft findings</a> are on the research page.</p>'
        + '<div id="research-progress" data-cohorts="progress"></div>'
        + '<h2 id="parent-links">Parent links by grade</h2>'
        + (progress_table("Parent links by grade, strongest first", ("Grade", "Links", "Share"),
                          [f'<tr><th scope="row">{assessed_words(k)}</th><td>{by_assessment[k]:,}</td><td>{percent(by_assessment[k], len(parent_links))}</td></tr>'
                           for k in progress_order if by_assessment[k]]) if parent_links else '<p class="empty-state">No public parent links recorded yet.</p>')
        + '<h2 id="connected-groups">Connected groups by grade</h2>'
        + ('<p>A group holds together only as well as its weakest link. Groups are named, as on <a href="branches.html">Families and places</a>, after their earliest-born person; '
           'disproved links join nothing.</p>'
           + progress_table("Groups by their weakest link", ("Weakest link", "Groups"),
                            [f'<tr><th scope="row">{assessed_words(k)}</th><td>{weakest[k]:,}</td></tr>' for k in progress_order if weakest[k]])
           + progress_table("Each group's strongest and weakest link", ("Group", "People", "Links", "Main surnames", "Strongest link", "Weakest link"), group_rows)
           + (f'<p class="meta">{len(connected) - 60:,} smaller groups are not listed.</p>' if len(connected) > 60 else "")
           if connected else '<p class="empty-state">No recorded relationships connect public people yet.</p>')
        + '<h2 id="family-heads">Family heads</h2>'
        + ('<p>People with descendants but no recorded parent, most descendants first: each is where a line currently stops. '
           'A rejected parent link does not count as a recorded parent.</p>'
           + progress_table("Family heads, most descendants first", ("Person", "Children", "Descendants"),
                            [f'<tr><th scope="row">{ref(pid)}' + (f' <span class="meta">{_text(lifespan(pid))}</span>' if lifespan(pid) else "")
                             + f'</th><td>{len(children_by_parent[pid]):,}</td><td>{n:,}</td></tr>' for n, pid in heads[:50]])
           + (f'<p class="meta">{len(heads) - 50:,} more family heads are not listed.</p>' if len(heads) > 50 else "")
           if heads else '<p class="empty-state">No public parent links recorded yet.</p>')
        + (f'<p class="meta">{alone:,} {"person has" if alone == 1 else "people have"} neither a recorded parent nor recorded children.</p>' if alone else "")
        + '<h2 id="recently-assessed">Most recently assessed</h2>'
        + ('<p>The newest findings that changed how a link or claim is graded. <a href="findings.html">Latest findings</a> has every finding.</p>'
           '<ul class="record-list progress-recent">' + "".join(recent) + "</ul>" if recent else '<p class="empty-state">No public finding has recorded a change of grade yet.</p>')
        + ('<h2 id="history">Over time</h2><p>A snapshot of these counts is kept for each date of the newest finding, up to the latest 60; '
            'they are also in <a href="data/progress-history.json">data/progress-history.json</a>.</p>' + progress_chart(history) if history else ""))
    cohort_edges = cohorts.parent_edges(cohort_rows, parent_links, config.grades, rejected)
    networks = progress.series(cohort_rows, cohort_edges, [s["date"] for s in history],
                               dated[0]["recorded_on"] if dated else None, loaded.get("cohorts"))
    progress_history = json.dumps({"snapshots": history, "cohorts": networks},
                                  separators=(",", ":"), sort_keys=True) + "\n" if history else None
    similar = defaultdict(list)

    def duplicate_pages() -> str:
        """Possible duplicates: pairs listed as leads to check, never as a merge suggestion."""
        born: dict[str, int | None] = {}
        places_of: dict[str, set[str]] = {}
        for pid in people:
            born[pid] = vital_year(birth_dates[pid])
            places_of[pid] = {e["place_id"] for e in events_by_person[pid] if e.get("place_id") in places}
        related = {frozenset((r["subject_id"], r["object_id"])) for r in project["relationships"]}
        first_name = lambda pid: next((n for n in people[pid].get("names", []) if n.get("value")), {})
        found = duplicate_leads.possible_pairs(((pid, duplicate_leads.fold(canonical_surname(pid)), duplicate_leads.given_token(first_name(pid)),
                                                 born[pid], places_of[pid]) for pid in people), related)
        order = lambda pid: (person_name(pid).casefold(), born[pid] is None, born[pid] or 0, pid)
        pairs = sorted((tuple(sorted(pair, key=order)) for pair in found),
                       key=lambda ab: (duplicate_leads.fold(canonical_surname(ab[0])), order(ab[0]), order(ab[1])))
        shown = pairs[:duplicate_leads.LIMIT]
        chunks = [shown[i:i + duplicate_leads.PER_PAGE] for i in range(0, len(shown), duplicate_leads.PER_PAGE)] or [[]]
        page_url = lambda n: "duplicates.html" if n == 1 else f"duplicates/page-{n}.html"
        caution = ('<p>Each pair shares a surname and a first given name, and the two were born within two years of each other or, '
                   'where a birth year is missing, were recorded at the same place. Two records may describe one person, or two people who shared a name. '
                   'Nothing here is a conclusion.</p><p class="note">These are leads for a researcher to check against the records, not suggestions to merge anyone. '
                   'People already linked to each other by a recorded relationship are not paired.</p>')

        def cell(pid: str, prefix: str) -> str:
            return f'<td>{ref(pid, prefix)}<br><span class="meta">{_text(" · ".join(part for part in (lifespan(pid), pid) if part))}</span></td>'

        def row(a: str, b: str, prefix: str) -> str:
            shared = pills([_text(name) for name in sorted((str(places[pl]["name"]) for pl in places_of[a] & places_of[b]), key=str.casefold)]) or "None in common"
            label = f"Compare {person_name(a)} ({a}) with {person_name(b)} ({b})"
            return (f'<tr>{cell(a, prefix)}{cell(b, prefix)}<td>{shared}</td>'
                    f'<td><a href="{prefix}compare.html?a={_text(quote(a, safe=""))}&amp;b={_text(quote(b, safe=""))}" aria-label="{_text(label)}">Compare</a></td></tr>')

        def table(chunk: list[tuple[str, str]], prefix: str) -> str:
            if not chunk:
                return '<p class="empty-state">No possible duplicates were found among the public people.</p>'
            return ('<div class="table-wrap"><table class="duplicate-pairs"><thead><tr><th scope="col">Person</th><th scope="col">Possible match</th>'
                    '<th scope="col">Places in common</th><th scope="col">Check</th></tr></thead><tbody>'
                    + "".join(row(a, b, prefix) for a, b in chunk) + "</tbody></table></div>")

        def page_nav(prefix: str, current: int) -> str:
            if len(chunks) < 2:
                return ""
            step = duplicate_leads.PER_PAGE
            return ('<nav aria-label="Pages of possible duplicates"><h2>Pages</h2><ol>' + "".join(
                f'<li><a href="{prefix}{page_url(n)}"' + (' aria-current="page"' if n == current else "")
                + f'>Pairs {(n - 1) * step + 1:,}–{(n - 1) * step + len(chunk):,}</a></li>' for n, chunk in enumerate(chunks, 1)) + "</ol></nav>")

        count = (f'<p class="result-count">{len(pairs):,} pair{"" if len(pairs) == 1 else "s"}, in surname and name order.</p>' if pairs else "")
        if len(pairs) > duplicate_leads.LIMIT:
            count += f'<p class="note">{len(pairs):,} pairs were found; the first {duplicate_leads.LIMIT:,}, in surname and name order, are listed.</p>'
        for n, chunk in enumerate(chunks, 1):
            prefix = "" if n == 1 else "../"
            heading = "<h1>Possible duplicates</h1>" if n == 1 else f"<h1>Possible duplicates, page {n} of {len(chunks)}</h1>"
            pages[page_url(n)] = heading + caution + count + table(chunk, prefix) + page_nav(prefix, n)
            if n > 1:
                extra_titles[page_url(n)] = ("duplicates", f"Possible duplicates, page {n}")

        deaths = {pid: vital_year((vital_event(events_by_person[pid], "death", proxies=False) or {}).get("date")) for pid in people}
        ranked = duplicate_leads.rank(shown, born, deaths, places_of, project["relationships"],
                                      config.grades, PARENT_KINDS, PARTNER_KINDS)
        for match in ranked:
            similar[match.left].append((match.right, match))
            similar[match.right].append((match.left, match))

        def ranked_table(batch, start, prefix):
            if not batch:
                return table([], prefix)
            rows = []
            for position, match in enumerate(batch, start):
                a, b = match.left, match.right
                compare = f'{prefix}compare.html?a={quote(a, safe="")}&b={quote(b, safe="")}'
                reasons = "".join(f"<li>{_text(reason)}</li>" for reason in match.reasons)
                rows.append(
                    f'<tr><td>{position:,}</td>{cell(a, prefix)}{cell(b, prefix)}'
                    f'<td>{match.score}/100<br><span class="meta">{match.label}</span></td>'
                    f'<td><ul>{reasons}</ul></td><td>{_text(" ".join(match.cautions))} '
                    f'<a href="{_text(compare)}" aria-label="Compare {_text(person_name(a))} and {_text(person_name(b))}">Compare</a></td></tr>'
                )
            headings = ("Rank", "First profile", "Possible duplicate", "Score", "Strongest clues", "Main caution")
            return ('<div class="table-wrap"><table class="ranked-duplicates"><thead><tr>'
                    + "".join(f'<th scope="col">{name}</th>' for name in headings)
                    + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

        def rank_nav(index, prefix):
            if len(ranked) <= 60:
                return ""
            links = []
            for i in range(0, len(ranked), 60):
                path = f"duplicates/ranked-{i // 60 + 1}.html" if i else "candidate-matches.html#duplicate-matches"
                current = ' aria-current="page"' if i == index else ""
                links.append(f'<a href="{prefix}{path}"{current}>{i + 1}–{min(i + 60, len(ranked))}</a>')
            return '<nav class="reader-links" aria-label="Duplicate ranks">' + " · ".join(links) + "</nav>"

        method = ('<details><summary>How the comparisons are ranked</summary>'
                  '<p>The score adds clues shared by the two profiles and subtracts conflicts, up to a maximum of 100. '
                  'A possible duplicate needs at least 70 points, two strong clues and a shared place or family link '
                  'without a decisive conflict. Lower ranked similarities can still be worth checking.</p></details>')
        for i in range(60, len(ranked), 60):
            path = f"duplicates/ranked-{i // 60 + 1}.html"
            title = f"Possible duplicates by score, page {i // 60 + 1}"
            extra_titles[path] = ("duplicates", title)
            pages[path] = (f"<h1>{title}</h1>" + caution + method
                           + ranked_table(ranked[i:i + 60], i + 1, "../") + rank_nav(i, "../"))
        return ('<section id="duplicate-matches"><h2>Possible duplicates</h2>' + caution
                + (method if ranked else "") + ranked_table(ranked[:60], 1, "") + rank_nav(0, "")
                + f'<p><a href="duplicates.html">See all {len(shown):,} published pairs →</a></p></section>')

    duplicate_preview = duplicate_pages() if "duplicates.html" in routes else ""
    def search_index() -> list[dict[str, str]]:
        """The sidebar search's index: each public record with a page or anchor of its own, as a title and one short line.

        Never a body, note or summary, so the index stays small and says no more than a page heading.
        """
        def short(text: Any, limit: int) -> str:
            text = " ".join(str(text or "").split())
            if len(text) <= limit:
                return text
            cut = text[:limit - 1]
            # At a word break when one is near the end, so no word is cut in two.
            cut = cut[:cut.rindex(" ")] if " " in cut[limit // 2:] else cut
            return cut.rstrip(" ,;:") + "…"

        # A route lands only when its page carries the anchor; checked once per page, not per record.
        anchors: dict[str, set[str]] = {}
        def lands(route: str) -> bool:
            path, _, anchor = route.partition("#")
            if path not in anchors:
                anchors[path] = set(re.findall(r'id="(r-[0-9a-f]{64})"', pages.get(path, "")))
            return path in pages and (not anchor or anchor in anchors[path])

        source_labels = {slug: type_label(slug) for slug in by_type if slug != "unknown"}  # "Unknown" says nothing
        rows: list[tuple[str, Any, str, Any]] = [
            (pid, person_name(pid), "person", " · ".join(s for s in [lifespan(pid),
                *(i["value"] for i in person.get("external_ids", []))] if s)) for pid, person in people.items()]
        # A place's name as recorded already ends with its region ("Town, County, Country"),
        # so it has no line of its own; the script shows the jurisdictions under the town.
        rows += [(p["id"], p["name"], "place", "") for p in project["places"]]
        rows += [(sid, s["title"], "study", display_date(s.get("updated_on")) or status_label(s.get("status")) or "Draft") for sid, s in studies.items()]
        rows += [(sid, s["title"], "source", source_labels.get(_slug(str(s.get("source_type") or "")), "")) for sid, s in sources.items()]
        rows += [(f["id"], f["conclusion"], "finding", display_date(f.get("recorded_on")) or "Undated") for f in project["findings"]]
        rows += [(q["id"], q["question"], "question", status_label(q.get("status", "open"))) for q in project["questions"]]
        index = []
        for rid, title, kind, line in rows:
            if title and rid in record_routes and lands(record_routes[rid]):
                index.append({"t": short(title, 80), "k": kind, "u": record_routes[rid], **({"s": short(line, 40)} if line else {})})
        return index

    def search_form(prefix: str) -> str:
        # In the top bar. Without JavaScript the box searches the people catalogue; the script turns it
        # into a site-wide search whose results open over the page in the panel under the box.
        return (f'<form class="site-search" role="search" action="{prefix}catalogue.html" method="get">'
                '<label class="sr-only" for="site-search-input">Search the site</label>' + shell.icon("search")
                + '<input id="site-search-input" type="search" name="q" autocomplete="off" placeholder="Search the site"></form>')

    count_of = lambda n, one, many: f'<strong>{n:,}</strong> {one if n == 1 else many}'

    def home_preview() -> str:
        """A family sun for the person with the most recorded descendants, drawn here so the
        home page shows the tree without JavaScript; the caption is its text version."""
        if not heads:
            return ""
        _, pid = heads[0]
        born = lambda c: (birth_order[c], person_name(c).casefold(), c)
        rings = sun_rings(sun_tree(pid, children_by_parent, born))
        drawn, slices = [], 0
        for ring in rings:  # whole generations only, so a crowded ring is counted, not half drawn
            if slices + len(ring) > SUN_SLICES:
                break
            drawn.append(ring)
            slices += len(ring)
        nouns = (("child", "children"), ("grandchild", "grandchildren"), ("great-grandchild", "great-grandchildren"))
        found = [f'{len(ring):,} {nouns[g][len(ring) != 1]}' for g, ring in enumerate(rings)]
        listed = found[0] if len(found) == 1 else ", ".join(found[:-1]) + " and " + found[-1]
        span = lifespan(pid)
        sun_url = f'tree.html?person={quote(pid)}&amp;view=sun'
        return ('<figure class="home-preview"><div class="home-preview-head"><span>The family tree · '
                f'{len(people):,} {"person" if len(people) == 1 else "people"}</span><a href="tree.html">Open the tree →</a></div>'
                '<!--home:canopy-->'
                f'<a class="home-sun-link" href="{sun_url}" aria-label="Open the family sun for {_text(person_name(pid))} on the tree page">'
                + sun_svg(drawn, sum(len(ring) for ring in rings)) + '</a>'
                f'<figcaption>{ref(pid)}' + (f' ({_text(span)})' if span else "") + f' has the most recorded descendants: {listed}'
                + (f' in {len(rings)} generations' if len(rings) > 1 else "") + '. Each ring is a generation, and a slice\'s width is its share of the descendants'
                + (f'; the outer {len(rings) - len(drawn)} {"ring is" if len(rings) - len(drawn) == 1 else "rings are"} too crowded to draw here' if len(drawn) < len(rings) else "")
                + '. Recorded links, including uncertain ones, are not proof.</figcaption></figure>')

    kind_words = lambda row: str(row["kind"]).replace("-", " ").replace("_", " ").capitalize() if row.get("kind") else "Study"

    def home_priority() -> str:
        """Priority studies: the places the research concentrates on, by the studies and then the
        research notes (questions, findings, hypotheses) about the place, its events or its people."""
        ranked = []
        for pid in places:
            subjects = [pid, *(e["id"] for e in events_by_place.get(pid, [])), *sorted(place_people[pid])]
            here = list(dict.fromkeys(s["id"] for rid in subjects for s in studies_by_subject.get(rid, []) if s["id"] in studies))
            if here:
                notes = {r["id"] for rid in subjects for r in research_by_subject.get(rid, [])}
                ranked.append((-len(here), -len(notes), -len(place_people[pid]), str(places[pid]["name"]).casefold(), pid, here, len(notes)))
        top = sorted(ranked, key=lambda row: row[:5])[:HOME_PRIORITY_PLACES]
        if not top:
            return ""
        newest = {sid: n for n, sid in enumerate(studies_newest)}
        items = []
        for n, (*_, pid, here, notes) in enumerate(top, 1):
            shown = sorted(here, key=newest.__getitem__)[:HOME_PRIORITY_STUDIES]
            counts = [plural(len(here), "study", "studies"), *([plural(notes, "research note")] if notes else []), plural(len(place_people[pid]), "person", "people")]
            items.append(f'<li class="home-priority-place"><span class="home-priority-number">{n}</span><div><h3>{ref(pid)}</h3>'
                         f'<p class="meta">{" · ".join(counts)}</p><ul class="home-priority-studies">'
                         + "".join(f'<li><a href="{study_urls[sid]}">{_text(studies[sid]["title"])}</a> <span class="meta">{_text(kind_words(studies[sid]))}</span></li>' for sid in shown)
                         + (f'<li class="meta">and {plural(len(here) - len(shown), "more study", "more studies")}</li>' if len(here) > len(shown) else "") + '</ul></div></li>')
        located = [(n, places[pid]["name"], places[pid]["latitude"], places[pid]["longitude"], places[pid].get("precision") in BROAD_PRECISIONS)
                   for n, (*_, pid, _, _) in enumerate(top, 1) if places[pid].get("latitude") is not None and places[pid].get("longitude") is not None]
        drawn = (f'<figure class="home-priority-figure">{priority_map(located)}<figcaption>Each number marks a place at its supplied coordinates on a Natural Earth overview'
                 + (f'; {len(top) - len(located)} of the places have none and are listed only' if len(located) < len(top) else "") + '.</figcaption></figure>' if located else "")
        return ('<section class="home-priority" aria-labelledby="home-priority-heading"><p class="eyebrow">Priority studies</p><h2 id="home-priority-heading">Where the research is concentrated</h2>'
                '<p>The places with the most research, numbered by the studies that concern them, then by research notes: the questions, findings and hypotheses '
                'about the place, its events or the people recorded there. Each lists its studies. A shared place does not prove kinship.</p>'
                f'<div class="home-priority-body{" with-map" if located else ""}">{drawn}<ol class="home-priority-list" role="list">{"".join(items)}</ol></div></section>')

    def home_question() -> str:
        """A question we are investigating: ``[home] featured_question``, else the highest-priority open one."""
        chosen = next((q for q in project["questions"] if q["id"] == home["featured_question"]), None)
        if not chosen:
            waiting = [q for q in project["questions"] if str(q.get("status", "open")).casefold() in OUTSTANDING]
            chosen = min(waiting, key=lambda r: (PRIORITY_ORDER.get(str(r.get("priority") or "normal").casefold(), 1), r["id"]), default=None)
        if not chosen:
            return ""
        still_open = str(chosen.get("status", "open")).casefold() in OUTSTANDING
        who = [rid for rid in dict.fromkeys(chosen.get("related_ids", [])) if rid in people]
        facts = sorted((e for e in events_by_person[who[0]] if year_of(e.get("date"))), key=lambda e: (date_sort_key(e.get("date")), e["id"])) if who else []
        # From the first to the last: a long life keeps its end in view.
        facts = facts if len(facts) <= HOME_QUESTION_FACTS else facts[:HOME_QUESTION_FACTS - 1] + facts[-1:]
        steps = [f'<li><span class="home-fact-date">{when(e["date"], e.get("date_precision"))}</span> {_text(kind_words(e))}'
                 + (f' at {ref(e["place_id"], label=places[e["place_id"]]["name"])}' if e.get("place_id") in places else "") + '</li>' for e in facts]
        if still_open:
            steps.append('<li class="home-fact-open"><span class="home-fact-date">Still open</span> '
                         + _text(chosen.get("next_record") and f'Next record to check: {chosen["next_record"]}' or chosen.get("resolves") and f'What would answer it: {chosen["resolves"]}' or "Not yet answered") + '</li>')
        read = people_urls[who[0]] + "#research" if who else record_routes[chosen["id"]]
        return ('<section class="home-featured-question" id="research-example" aria-labelledby="home-question-heading">'
                f'<p class="eyebrow">{"A question we are investigating" if still_open else "A question we investigated"}</p><h2 id="home-question-heading">{_text(chosen["question"])}</h2>'
                + (f'<p>Concerns {listed([ref(pid) + (f" ({_text(lifespan(pid))})" if lifespan(pid) else "") for pid in who])}.{metadata(chosen)}</p>' if who else f'<p>{metadata(chosen).strip()}</p>')
                + (f'<ol class="home-question-facts" role="list" aria-label="{_text("Dated events for " + person_name(who[0]) if who else "What is still open")}">{"".join(steps)}</ol>' if steps else "")
                + f'<p class="home-question-links"><a href="{_text(read)}">Read the research →</a> <a href="research.html#open-questions">See all open questions →</a></p></section>')

    def home_studies() -> str:
        """Featured studies: ``[home] studies`` in its order, else the three most recently updated."""
        chosen = [sid for sid in home["studies"] if sid in studies] if home["studies"] else []
        newest = home["studies"] is None or bool(home["studies"]) and not chosen  # none public of those named: the newest stand in
        chosen = studies_newest[:3] if newest else chosen
        if not chosen:
            return ""
        cards = "".join(
            f'<article class="card home-study"><p class="home-study-kicker"><span class="home-study-number">{n:02d}</span> {_text(kind_words(studies[sid]))}</p>'
            f'<h3><a href="{study_urls[sid]}">{_text(studies[sid]["title"])}</a></h3>' + (f'<p>{_text(studies[sid]["summary"])}</p>' if studies[sid].get("summary") else "")
            + f'<p class="meta">{plural(len(study_people(studies[sid])), "person", "people")} · {study_meta(studies[sid])}</p></article>' for n, sid in enumerate(chosen, 1))
        lead = "The most recently updated written studies" if newest else "Written studies chosen for this page"
        return (f'<h2>Featured studies</h2><p>{lead}: why a question was investigated and what the records show. '
                + (f'<a href="studies.html">All {len(studies):,} studies →</a></p>' if len(studies) > len(chosen) else '<a href="studies.html">The studies page →</a></p>')
                + '<div class="card-grid home-studies">' + cards + '</div>')

    def home_leads() -> str:
        """Lead-ins to pages the site has; the DNA panel is filled in once every page is written."""
        resources = "".join(
            f'<li class="home-resource">' + (f'<p class="eyebrow">{_text(r["label"])}</p>' if r.get("label") else "")
            + f'<h3><a href="{_text(r["url"])}">{_text(r["title"])}'
            + ('<span class="external-mark" aria-hidden="true"> ↗</span><span class="sr-only"> (another website)</span>' if urlsplit(r["url"]).scheme else "")
            + '</a></h3>' + (f'<p>{_text(r["description"])}</p>' if r.get("description") else "") + '</li>' for r in home["resources"])
        return ('<div class="home-leads"><section class="home-lead" aria-labelledby="home-related-heading"><h2 id="home-related-heading">How are two people related?</h2>'
                '<p>Follow the recorded family links between two people a step at a time, with the evidence for each link, or set two people side by side.</p>'
                '<p class="home-lead-links"><a href="connections.html">Find a connection →</a> <a href="compare.html">Compare two people</a></p></section><!--home:dna--></div>'
                + (f'<section class="home-lead home-continue" aria-labelledby="home-continue-heading"><h2 id="home-continue-heading">Continue the research</h2><ul class="home-resources" role="list">{resources}</ul></section>' if resources else ""))

    def home_dna() -> str:
        heading = str((config.raw.get("site") or {}).get("dna_heading") or "DNA").strip() or "DNA"
        return (f'<section class="home-lead" aria-labelledby="home-dna-heading"><h2 id="home-dna-heading">What can {_text(heading)} tell us?</h2>'
                '<p>How the DNA branches line up with the family lines traced in the records, and where a common ancestor is still unknown. '
                'Only branch names, dates and notes are published, never test results.</p>'
                f'<p class="home-lead-links"><a href="dna.html">Read the {_text(heading)} page →</a></p></section>')

    priority_studies = home_priority()

    def home_page() -> str:
        """The home page, written in full here: a hero with a tree preview, questions to start
        from with their counts, how to read the site, then the project's own framing: priority
        studies, a featured question, featured studies, the newest findings and lead-in panels."""
        branding = config.raw.get("site", {})
        description = branding.get("description") if isinstance(branding, dict) else None
        family_links = sum(1 for r in project["relationships"] if not rejected(r))
        questions = (
            ("Who is in the tree?", "catalogue.html", count_of(len(people), "person", "people"), "Search by name, dates, place or relative."),
            ("How are they connected?", "tree.html", count_of(family_links, "family link", "family links"), "Follow parents, partners and children across the generations."),
            ("Where did they live?", "places.html", count_of(len(places), "place", "places"), "The places recorded in their lives, on a map and by region."),
            ("What do the records say?", "sources.html", count_of(len(sources), "source", "sources") + " · " + count_of(len(citations), "citation", "citations"),
             "The records cited, and what each one is cited for."),
            ("What has the research found?", "findings.html", count_of(len(project["findings"]), "finding", "findings"), "Dated conclusions, newest first, with their evidence."),
            ("What is still open?", "research.html", count_of(open_questions, "open question", "open questions"), "The questions still being worked on, and the records to check next."),
        )
        cards = "".join(f'<li class="home-question"><h3><a href="{href}">{_text(q)}</a></h3><p class="home-count">{n}</p><p class="meta">{_text(line)}</p></li>'
                        for q, href, n, line in questions)
        last_step = ('Have a record, a photograph or a correction? <a href="corrections.html">Send it →</a>' if "corrections.html" in routes else
                     'Wondering how two people are related? <a href="connections.html">Find a connection</a> or <a href="compare.html">compare them side by side</a>.')
        steps = ('<a href="catalogue.html">Search for a name</a>, or start from a <a href="branches.html">family</a> or <a href="places.html">place</a> you know.',
                 "On a person's page, read the summary first: dates, family and the label on each family link. Each fact lists the records behind it.",
                 'A label such as “Documented” or “Possible” says how well the records support a link or claim. <a href="evidence.html">Reading the evidence</a> explains every label; <a href="about-data.html">About the data</a> says where the records came from, and the <a href="changes.html">change log</a> what has changed since.',
                 last_step)
        newest = latest_first[:10]
        guide = ('<aside class="reader-start"><h2>Reading a biography</h2>'
                 '<p>Follow the citations to check a date or family link. An unassessed link still needs checking against a record. '
                 '<a href="evidence.html">How to read the evidence</a></p>'
                 + (f'<p>{last_step} · <a href="about.html">About the research</a></p>' if "corrections.html" in routes else
                    '<p><a href="about.html">About the research</a> · <a href="resources.html">Community and research resources</a></p>')
                 + '<details><summary>Step-by-step guide</summary><h2>How to read this site</h2><ol class="home-steps" role="list">'
                 + "".join(f'<li>{s}</li>' for s in steps) + '</ol></details></aside>')
        return ('<div class="home-hero"><div class="home-intro"><h1>' + _text(config.name) + '</h1>'
                + f'<p class="lead">{_text(description or "A public collection of people, records and research.")}</p>'
                + '<nav class="reader-ways" aria-label="Search and browse">'
                + f'<a href="catalogue.html"><strong>Find a person</strong><span>Search {len(people):,} public profiles by name, date, place or relative.</span></a>'
                + '<a href="branches.html"><strong>Browse families by place</strong><span>Explore family groups and the places they shared.</span></a>'
                + '<a href="records.html"><strong>Search records</strong><span>Look up a name, place or year in the cited records.</span></a></nav>'
                + '<p class="home-reliability"><strong>How reliable is it?</strong> Every link carries its evidence label. '
                'Imported links may still need checking. <a href="evidence.html">How to read the labels →</a></p>'
                + '<p class="reader-way-more"><a href="findings.html">Latest findings</a> · <a href="explore.html">Explore the site</a>'
                + (f' · <a href="dna.html">{_text(config.dna_heading)}</a>' if dna_branches else "") + '</p></div>'
                + home_preview() + '</div>' + guide + priority_studies + home_question()
                + '<nav class="home-routes" aria-label="Start with a question"><h2 class="sr-only">Start with a question</h2>'
                + '<ul class="home-questions" role="list">' + cards + '</ul></nav>' + home_studies()
                + '<h2>Latest findings</h2>' + empty([f'<li>{ref(f["id"], label=f["conclusion"])}{metadata(f)}</li>' for f in newest])
                + (f'<p><a href="findings.html">All {len(project["findings"]):,} findings</a></p>' if len(project["findings"]) > 10 else "")
                + home_leads())
    pages["index.html"] = home_page()
    pages["branches.html"] = pages["branches.html"].replace("</h1>", '</h1>'
        '<p class="lead">Choose a place or family to read its history, see the records and find the questions still open.</p>'
        '<form action="family-groups.html" role="search" aria-label="Find a family" class="reader-filters">'
        '<label>Search families<input type="search" name="q" placeholder="A person, family or place"></label>'
        '<button>Find a family</button></form>'
        '<p class="reader-links"><a href="places.html">Places A–Z</a> · <a href="advanced-map.html">Compare families on the map</a></p>' +
        priority_studies, 1)

    def way_in() -> str:
        """Numbered ways into the site, above the list of every page."""
        tiles = (("catalogue.html", "People", "Find the right person through names, dates, relatives and places."),
                 ("tree.html", "The family tree", "Move from the whole tree to one household, an hourglass or a family sun."),
                 ("branches.html", "Families & branches", "Read the story at the scale of a surname or a connected group."),
                 ("connections.html", "A connection between two people", "Follow the recorded links between two people, with the evidence on each."),
                 ("timeline.html", "The timeline", "Recorded life events, oldest first."),
                 ("places.html", "Places and the map", "The places recorded, grouped by region and drawn from their supplied coordinates."))
        return ('<h2>Choose a way in</h2><ol class="way-in" role="list">'
                + "".join(f'<li><a href="{href}"><span class="way-in-number" aria-hidden="true">{n:02d}</span><span class="way-in-arrow" aria-hidden="true">↗</span>'
                          f'<span class="way-in-title">{_text(title)}</span><span class="way-in-line">{_text(line)}</span></a></li>'
                          for n, (href, title, line) in enumerate(tiles, 1)) + '</ol>')

    # What each download holds; the size is filled in once the files exist.
    download_notes = {
        "data/site.json": ("JSON", "Every public record on this site with all its public fields: people, events, places, family links, claims, evidence, sources, citations, studies and research notes."),
        "data/site.csv": ("CSV", "The same records for a spreadsheet: one row per record, with its record type and a column per field."),
        "data/places.geojson": ("GeoJSON", "The places with supplied coordinates, as points for mapping software."),
        "data/public-tree.ged": ("GEDCOM 5.5.1", "The public people and family links, to import into family-tree software."),
        "data/dna-branches.csv": ("CSV", "Public DNA branch names, reported dates, parent branches and public people with attachment notes; no kits, markers, results or raw DNA."),
        "data/routes.json": ("JSON", "The address of every page on this site."),
        "data/progress-history.json": ("JSON", "The research progress counts, one snapshot per date of the newest finding."),
        "sitemap.xml": ("XML sitemap", "Every page's full address, for search engines."),
        "findings.xml": ("Atom feed", "The 50 newest dated findings, for a feed reader."),
    }

    def download_table(rows: list[tuple[str, str]]) -> str:
        return ('<div class="table-wrap"><table class="downloads"><caption>Downloads: format, size and what each file holds</caption><thead><tr><th scope="col">File</th>'
                '<th scope="col">Format</th><th scope="col">Size</th><th scope="col">What it holds</th></tr></thead><tbody>'
                + "".join(f'<tr><td data-label="File"><a href="{path}">{_text(label)}</a><br><span class="record-id">{_text(path)}</span></td><td data-label="Format">{_text(download_notes.get(path, ("", ""))[0])}</td>'
                          f'<td data-label="Size"><!--size:{path}--></td><td data-label="What it holds">{_text(download_notes.get(path, ("", ""))[1])}</td></tr>' for path, label in rows)
                + '</tbody></table></div>')
    def long_date(value: Any) -> str:
        """An ISO date as a reader writes it ("7 Oct 2026", "Oct 2026", "2026"); anything else as recorded."""
        match = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", str(value or ""))
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        if not match or (match[2] and not 1 <= int(match[2]) <= 12):
            return str(value or "")
        return " ".join(part for part in (str(int(match[3])) if match[3] else "", months[int(match[2]) - 1] if match[2] else "", match[1]) if part)

    def dated_tag(value: str) -> str:
        return f'<time datetime="{_text(value)}">{_text(long_date(value))}</time>'

    # The date the public research was last added to: the newest finding or study
    # update, never the clock, so a rebuild of the same research prints the same stamp.
    stamps = [d for d in [*(f["recorded_on"] for f in dated[:1]), *(s.get("updated_on") for s in studies.values())]
              if isinstance(d, str) and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", d)]
    research_stamp = max(stamps, default=None)

    def legend_badge(anchor: str) -> str:
        """The badge a guide entry describes, drawn by the same helpers as every page; "" for an entry that is not a badge."""
        family, _, key = anchor.partition("-")
        if anchor == "confidence-tree-link":
            return metadata({}, relationship=True)
        if anchor == "estimate":
            return metadata({"confidence": "probable", "estimate": 70}, relationship=True)
        if anchor == "tree-marked":
            return metadata({"tree_status": "uncertain"}, relationship=True)
        if family == "confidence":
            return metadata({"confidence": key})
        if family == "grade" and key in config.grades:
            return metadata({"grade": key, "confidence": config.grades[key]["confidence"]})
        if family == "status":
            return metadata({"status": key})
        if family in ("quality", "information"):
            return f' <span class="record-quality">{record_quality({family: key})}</span>'
        return ""

    def about_data(downloads: list[tuple[str, str]]) -> str:
        """What the site counts, why its pages count differently, what its labels and lines mean, and what it leaves out."""
        as_of = f'as of {dated_tag(research_stamp)}' if research_stamp else "Undated"
        stat = lambda n, words, href: (f'<div class="stat"><strong>{n:,}</strong><small><a href="{href}">{_text(words)}</a></small>'
                                        f'<small class="stat-date">{as_of}</small></div>')
        counts = ('<div class="stats about-counts">' + stat(len(people), "People in the catalogue", "catalogue.html")
                  + stat(len(project["events"]), "Events", "timeline.html") + stat(len(project["places"]), "Places", "places.html")
                  + stat(len(sources), "Sources", "sources.html") + "</div>"
                  + (f'<p class="meta">Counted at the date of the newest public finding or study update, {dated_tag(research_stamp)}, not the date the site was built.</p>'
                     if research_stamp else '<p class="meta">No public finding or study is dated yet, so these counts carry no date.</p>'))
        # The tree draws every link but a disproved one between two public people.
        in_tree = {pid for r in project["relationships"] if not rejected(r) and r["subject_id"] != r["object_id"]
                   and r["subject_id"] in people and r["object_id"] in people for pid in (r["subject_id"], r["object_id"])}
        def mapped(pid: str) -> bool:
            birth = next((e for e in events_by_person[pid] if str(e["kind"]).casefold() == "birth" and e.get("place_id")), None)
            place = places.get(birth["place_id"]) if birth else None
            return bool(place) and place.get("latitude") is not None and place.get("longitude") is not None
        with_finding = {rid for f in dated for rid in f.get("related_ids", []) if rid in people}
        total = len(people)
        share = lambda n: f"{100 * n / total:.0f}%" if total else "—"
        rows = [("catalogue.html", "In the catalogue", total, "Every public person. Search, the site index and Statistics count the same people."),
                ("tree.html", "In the family tree", len(in_tree), "People with at least one recorded relationship to another public person; a disproved link is not drawn."),
                ("places.html", "On the map", sum(1 for pid in people if mapped(pid)),
                 "People whose recorded birthplace has supplied coordinates. No pin is made from a place name alone."),
                ("findings.html", "With a dated finding", len(with_finding), "People a dated public finding names; most records have not yet been written up as a finding.")]
        table = ('<div class="table-wrap"><table class="about-totals"><caption>People counted by each view</caption><thead><tr>'
                 '<th scope="col">View</th><th scope="col">People</th><th scope="col">Share</th><th scope="col">Why the total differs</th></tr></thead><tbody>'
                 + "".join(f'<tr><th scope="row"><a href="{href}">{_text(label)}</a></th><td>{n:,}</td><td>{share(n)}</td><td>{_text(why)}</td></tr>'
                           for href, label, n, why in rows) + "</tbody></table></div>")
        # Record-quality terms appear only as public citations state them, as on every
        # other page: listing an unused one here could hint at a withheld record's.
        stated = {f"{name}-{c[name]}" for c in project["citations"] for name in ("quality", "information") if c.get(name)}
        families: dict[str, list[tuple[str, str, str]]] = {}
        for anchor, label, _meaning, group in guide_entries(config.grades):
            if anchor.startswith(("quality-", "information-")) and anchor not in stated:
                continue
            families.setdefault(group, []).append((anchor, label, legend_badge(anchor)))
        legend = "".join(
            f'<h3>{_text(group)}</h3>'
            + (f'<p class="legend-badges">{"".join(b for _, _, b in entries if b)}</p>' if any(b for _, _, b in entries) else "")
            # An entry whose badge links elsewhere (a percentage, a tree's own mark) is linked by name.
            + (f'<p class="meta">Also explained: ' + ", ".join(f'<a href="evidence.html#{_text(a)}">{_text(l)}</a>' for a, l, b in entries if f'#{a}"' not in b) + "</p>"
               if any(f'#{a}"' not in b for a, _, b in entries) else "")
            for group, entries in families.items())
        legend += ('<h3>Changes of grade</h3><p class="legend-badges">' + change_chip({"before": "possible", "after": "documented"})
                   + '</p><p class="meta">A finding that reassessed a family link or claim, '
                   'shown beside the record and in <a href="findings.html">Latest findings</a>.</p>')
        sample = lambda cls: (f'<svg class="line-sample" viewBox="0 0 48 12" width="48" height="12" aria-hidden="true" focusable="false">'
                              f'<path class="{cls}" d="M2 6H46"/></svg>')
        lines = ('<h3>Lines in the tree and study diagrams</h3><ul class="line-legend">'
                 f'<li>{sample("tree-edge")} <span>Solid: a link assessed as documented or probable.</span></li>'
                 f'<li>{sample("tree-edge uncertain")} <span>Dashed: a possible or unassessed link; a dashed card outline in the hourglass means the same.</span></li>'
                 f'<li>{sample("tree-edge uncertain candidate")} <span>Dashed and brown: a candidate parent, one of more parents than a person can have by birth, kept until research decides.</span></li>'
                 f'<li>{sample("tree-edge partner")} <span>Gold: a spouse or partner.</span></li>'
                 '</ul><p class="meta">A disproved link is never drawn as a line; it is listed under <strong>Rejected and superseded links</strong> on the dossier. '
                 'A line is a recorded connection, not proof of kinship.</p>')
        buttons = '<p class="about-downloads">' + "".join(f'<a class="button" href="{path}">{_text(label)}</a>' for path, label in downloads) + "</p>"
        return ('<p class="eyebrow">Coverage and method</p><h1>About the data</h1>'
                '<p class="lead">What this site counts, why its pages count differently, what its labels and lines mean, and what it leaves out.</p>'
                + counts + '<h2 id="totals">Why the page totals differ</h2><p>Each view counts the people it can show, so the totals differ. '
                'None of them is the size of the family: people withheld for privacy are counted nowhere.</p>' + table
                + '<h2 id="reviewed-research">Imported details and reviewed research</h2>'
                '<p>Biographies show both recorded links and their current assessments. '
                'Compare the <a href="relationship-audit.html">relationship audit</a> with the '
                '<a href="data.html">published claims and evidence</a> before relying on a link.</p>'
                '<h2 id="dates-and-places">Dates and map locations</h2>'
                '<p>Approximate dates retain their qualifiers. A place can have records without coordinates. '
                'The <a href="advanced-map.html">advanced map</a> can show several events for one person. '
                'The birthplace total above counts that person once.</p>'
                + editorial.coverage_people(people.keys() - in_tree, people, person_name, lifespan, ref)
                + editorial.coverage_places(places, searches_by_subject, ref)
                + '<h2 id="legend">Labels and lines</h2><p>Every badge on the site links to its entry in <a href="evidence.html">Reading the evidence</a>; '
                'evidence is always stated in words and line styles, never by colour alone.</p>' + legend + lines
                + '<h2 id="method">Method</h2><p>Every page and download is built from one privacy-filtered copy of the research. '
                'Living people, people whose status is unknown, and restricted, licensed or private material are withheld from every page, search index, map and download, '
                'and so is anything that depends on them; a missing person is not evidence that they did not exist. See <a href="evidence.html#privacy">Privacy</a>.</p>'
                '<p>Imported tree links are shown as unassessed until they are compared with records. Missing information stays missing: '
                'no date is filled in, no relationship is inferred and no coordinates are looked up. How each label is decided is set out in '
                '<a href="evidence.html">Reading the evidence</a>; what changed and when is in the <a href="changes.html">Change log</a>.</p>'
                + '<h2 id="downloads">Data downloads</h2><p>The same public records as data. The <a href="sitemap.html#downloads">site index</a> gives the format, contents and size of each file; <a href="about-data.html">About the data</a> explains how it was gathered and graded, and the <a href="changes.html">change log</a> what has changed.</p>'
                + buttons)

    def change_log() -> str:
        """Dated cards: a progress snapshot's counts and what changed since the one before, and each month's findings."""
        words = {"people": ("person", "people"), "with_assessed_parent": ("person with an assessed parent", "people with an assessed parent"),
                 "parent_links": ("parent link", "parent links"), "assessed_parent_links": ("assessed link", "assessed links"),
                 "connected_groups": ("connected group", "connected groups"), "family_heads": ("family head", "family heads"),
                 "open_questions": ("open question", "open questions"), "draft_findings": ("draft finding", "draft findings")}
        shown = ("people", "assessed_parent_links", "connected_groups", "open_questions")
        card = lambda date, title, rows, summary, href, link: (
            f'<li><article class="card change-card"><p class="eyebrow">{dated_tag(date)}</p><h2>{_text(title)}</h2>'
            '<dl class="change-rows">' + "".join(f"<dt>{_text(k)}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"
            + f'<p>{summary}</p><p class="change-link"><a href="{href}">{_text(link)} →</a></p></article></li>')
        month_names = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
        entries: list[tuple[str, int, str]] = []
        for index, snap in enumerate(history):
            before = history[index - 1] if index else None
            delta = lambda key: snap[key] - before[key] if before and key in snap and key in before else 0
            changes = [f'{"+" if delta(k) > 0 else "−"}{abs(delta(k)):,} {words[k][abs(delta(k)) != 1]}' for k in PROGRESS_COUNTS if delta(k)]
            rows = [(words[k][1].capitalize(), f"{snap[k]:,}" + (f' <span class="meta">({"+" if delta(k) > 0 else "−"}{abs(delta(k)):,})</span>' if delta(k) else ""))
                    for k in shown if k in snap]
            summary = (_text(", ".join(changes)) + " since " + dated_tag(before["date"]) + "." if changes else
                       "No counted figure changed since " + dated_tag(before["date"]) + "." if before else "The first snapshot kept.")
            entries.append((snap["date"], 1, card(snap["date"], "Catalogue snapshot", rows, summary, "progress.html#history", "Research progress")))
        months: dict[str, list[dict[str, Any]]] = {}
        for f in dated:  # newest first, so each month's first finding is its newest
            if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2]).*", f["recorded_on"]):
                months.setdefault(f["recorded_on"][:7], []).append(f)
        for month, rows_ in list(months.items())[:12]:
            named = list(dict.fromkeys(rid for f in rows_ for rid in f.get("related_ids", []) if rid in people))
            regraded = sum(len(f.get("changes", [])) for f in rows_)
            rows = [("Findings", f"{len(rows_):,}"),
                    ("People", (", ".join(ref(pid) for pid in named[:3]) + (f" and {len(named) - 3:,} more" if len(named) > 3 else "")) if named else "None named")]
            if regraded:
                rows.append(("Grades changed", f"{regraded:,}"))
            newest = rows_[0]
            conclusion = " ".join(str(newest["conclusion"]).split())
            conclusion = conclusion if len(conclusion) <= 160 else conclusion[:159].rsplit(" ", 1)[0] + "…"
            entries.append((newest["recorded_on"], 0, card(newest["recorded_on"], f"Research, {month_names[int(month[5:7]) - 1]} {month[:4]}", rows,
                                                           "Newest: " + _text(conclusion), record_routes[newest["id"]], "Read the finding")))
        entries.sort(key=lambda e: (e[0], e[1]), reverse=True)
        recent = editorial.recent_research(dated[:12], [studies[sid] for sid in studies_newest[:12]],
                                           people, places, finding_subjects, ref, person_name, lifespan, metadata)
        notes = "".join(
            f'<li><article class="card change-card"><p class="eyebrow">{dated_tag(day)}</p><h2>{_text(title)}</h2>'
            + '<ul>' + "".join(f'<li>{_text(item)}</li>' for item in changes) + '</ul></article></li>'
            for day, title, changes in config.site_releases
        )
        updates = ('<ol id="release-history" class="change-grid site-releases" aria-label="Release history">'
                   + notes + '</ol>' if notes else "")
        history_heading = ('<h2 id="research-history">Research history</h2>' if notes
                           else '<h2 id="release-history">Release history</h2>')
        return ('<p class="eyebrow">Release history</p><h1>Catalogue change log</h1>'
                '<p class="lead">Changes to the public catalogue and its interpretation.</p>'
                + updates + '<p class="change-findings">Looking for new facts? <a href="findings.html">Latest findings →</a></p>'
                + recent + history_heading
                + ('<p>The research counts update when the newest finding changes date. The monthly cards cover '
                   'the last twelve months with dated findings.</p>' if entries else "")
                + ('<p><a href="data/progress-history.json">Download the counts as JSON</a></p>' if history else "")
                + ('<ol class="change-grid">' + "".join(html for _, _, html in entries) + "</ol>" if entries
                   else '<p class="empty-state">No public finding is dated yet. The monthly summaries start with the first dated finding.</p>'))

    record_locations: dict[str, list[str]] = {}

    def records_pages() -> dict[str, Any]:
        """records.html: one row per public citation, with the year, people, record type, place and strongest assessment.

        Past RECORDS_PER_PAGE citations the table is paged in year order (records/page-<n>.html);
        the returned compact index lets the script search, filter and sort every row.
        """
        evidence_by_citation: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in project["evidence"]:
            evidence_by_citation[e["citation_id"]].append(e)
        # Strongest first: the standard grade a record counts as, then a supporting reading before a challenge.
        strength = lambda e: (progress_rank.get(assessed_as(e), len(progress_rank)), not e.get("supports", True), e["id"])

        def clip(text: Any) -> str:
            text = " ".join(str(text or "").split())
            if len(text) <= RECORDS_ABSTRACT:
                return text
            cut = text[:RECORDS_ABSTRACT - 1]
            cut = cut[:cut.rindex(" ")] if " " in cut[RECORDS_ABSTRACT // 2:] else cut
            return cut.rstrip(" ,;:") + "…"

        rows = []
        for c in project["citations"]:
            if c["source_id"] not in sources:
                continue
            named, dated = citation_subjects(c)
            written = RECORD_YEAR.search(str(c.get("locator") or "")) or RECORD_YEAR.search(str(c.get("abstract") or ""))
            year = int(written[1]) if written else next((year_of(e.get("date")) for e in dated if year_of(e.get("date"))), None)
            year = year_of(c.get("record_date")) or year
            # The record's own location takes precedence. Associations with
            # linked life events are a fallback, and several may be relevant.
            place_ids = ([c["place_id"]] if c.get("place_id") in places else
                         list(dict.fromkeys(e["place_id"] for e in dated if e.get("place_id") in places)))
            record_locations[c["id"]] = place_ids
            place = places[place_ids[0]] if place_ids else None
            assessed = sorted(evidence_by_citation[c["id"]], key=strength)
            rows.append({"c": c, "year": year, "people": named, "place": place, "best": assessed[0] if assessed else None,
                         "type": _slug(str(sources[c["source_id"]].get("source_type") or "")) or "unknown"})
        rows.sort(key=lambda r: (r["year"] is None, r["year"] or 0, person_name(r["people"][0]).casefold() if r["people"] else "￿",
                                 str(sources[r["c"]["source_id"]]["title"]).casefold(), r["c"]["id"]))

        def badge(e: dict[str, Any]) -> tuple[str, str]:
            graded = grade_label(e, config.grades)
            confidence = str(e.get("confidence") or "unknown")
            return (graded or confidence_label(confidence), f'grade-{e["grade"]}' if graded else f"confidence-{confidence}")

        def row_html(r: dict[str, Any], prefix: str) -> str:
            c, more = r["c"], len(r["people"]) - RECORDS_PEOPLE
            who = ", ".join(ref(pid, prefix) for pid in r["people"][:RECORDS_PEOPLE]) + (f' <span class="meta">+{more:,} more</span>' if more > 0 else "")
            if r["best"]:
                words, anchor = badge(r["best"])
                evidence = (f'<a class="badge evidence-badge" href="{prefix}evidence.html#{_text(anchor)}">{_text(words)}</a>'
                            + ("" if r["best"].get("supports", True) else ' <span class="meta">challenges the claim</span>'))
            else:
                evidence = '<span class="meta">Not yet assessed</span>'
            details = record_link(c["id"], prefix) + (f'<p class="records-abstract">{_text(clip(c["abstract"]))}</p>' if c.get("abstract") else "")
            if c.get("record_title"):
                details += f'<p>{_text(c["record_title"])}</p>'
            details += read_reference(c["id"], prefix)
            return (f'<tr><td data-label="Year">{r["year"] or "Undated"}</td><td data-label="People">{who or "—"}</td>'
                    f'<td data-label="Record type">{_text(type_label(r["type"]))}</td>'
                    f'<td data-label="Place">{ref(r["place"]["id"], prefix, r["place"]["name"]) if r["place"] else "—"}</td>'
                    f'<td data-label="Evidence">{evidence}</td><td data-label="Details">{details}</td></tr>')

        def table(chunk: list[dict[str, Any]], prefix: str) -> str:
            return ('<div class="table-wrap"><table class="records-table"><caption class="sr-only">Cited records</caption><thead><tr>'
                    + "".join(f'<th scope="col">{h}</th>' for h in ("Year", "People", "Record type", "Place", "Evidence", "Details"))
                    + "</tr></thead><tbody>" + "".join(row_html(r, prefix) for r in chunk) + "</tbody></table></div>")

        total = len(rows)
        counts = [(sum(1 for r in rows if r["best"]), "assessed", "assessed"), (sum(1 for r in rows if not r["best"]), "not yet assessed", "unassessed"),
                  (sum(1 for r in rows if r["c"].get("abstract")), "with an abstract", "abstract"),
                  (sum(1 for r in rows if r["c"].get("quality")), "with record quality stated", "quality")]
        strip = '<ul class="records-status">' + "".join(f'<li data-status="{key}"><strong>{n:,}</strong> {words}</li>' for n, words, key in counts) + "</ul>"
        type_counts = Counter(r["type"] for r in rows)
        types = sorted(type_counts, key=lambda t: type_label(t).casefold())
        number = lambda name, label: f'<label>{label} <input type="number" name="{name}" min="1" max="9999" placeholder="Any" inputmode="numeric"></label>'
        filters = ('<form class="records-filters" data-records-filters role="search" aria-label="Search and filter the records" hidden>'
                   '<label class="records-query">Search records <input type="search" name="q" autocomplete="off" placeholder="Name, place, source or locator"></label>'
                   '<p class="meta">Results update as you type.</p><div class="toolbar">'
                   '<label>Record type <select name="type"><option value="">All record types</option>'
                   + "".join(f'<option value="{_text(t)}">{_text(type_label(t))} ({type_counts[t]:,})</option>' for t in types) + '</select></label>'
                   + number("year_from", "From year") + number("year_to", "To year")
                   + '<label>Evidence <select name="evidence"><option value="">Assessed or not</option><option value="assessed">Assessed</option>'
                   '<option value="unassessed">Not yet assessed</option></select></label></div>'
                   '<div class="records-filters-foot"><p class="meta">Record dates and places take precedence. Missing years use the locator, abstract or a linked event. Missing places use linked events.</p>'
                   '<button type="button" data-records-clear>Clear filters</button></div></form>'
                   '<div class="records-bar" data-records-bar hidden><p class="result-count" role="status" data-records-count></p>'
                   '<label>Sort by <select name="sort" data-records-sort><option value="year">Oldest first</option><option value="year-desc">Newest first</option>'
                   '<option value="person">Person · A–Z</option><option value="type">Record type · A–Z</option></select></label></div>')
        intro = ('<div class="records-head"><div><p class="eyebrow">Historical records</p><h1>Search records and references</h1>'
                 '<p>Find people, places and events in the sources. Open a record to read its citation and evidence.</p></div>'
                 f'<p class="records-total"><strong>{total:,}</strong> cited record{"" if total == 1 else "s"}</p></div>' + strip)
        intro += uncited_link
        if not rows:
            pages["records.html"] = intro + '<p class="empty-state">No public citations recorded.</p>'
            return {"types": {}, "rows": []}
        chunks = [rows[i:i + RECORDS_PER_PAGE] for i in range(0, total, RECORDS_PER_PAGE)]
        page_url = lambda n: "records.html" if n == 1 else f"records/page-{n}.html"
        span = lambda chunk: " – ".join(dict.fromkeys(str(r["year"] or "Undated") for r in (chunk[0], chunk[-1])))

        def page_nav(prefix: str, current: int) -> str:
            if len(chunks) < 2:
                return ""
            return ('<nav class="catalogue-pages" aria-label="Records pages" data-records-pages><h2>Browse by year</h2><ol>' + "".join(
                f'<li><a href="{prefix}{page_url(n)}"' + (' aria-current="page"' if n == current else "")
                + f'>Records {(n - 1) * RECORDS_PER_PAGE + 1:,}–{(n - 1) * RECORDS_PER_PAGE + len(chunk):,} · {_text(span(chunk))}</a></li>'
                for n, chunk in enumerate(chunks, 1)) + "</ol></nav>")

        shown = f'the first {len(chunks[0]):,} ' if len(chunks) > 1 else ""
        pages["records.html"] = (intro + filters + f'<p class="result-count" data-records-static>{total:,} cited record{"" if total == 1 else "s"}, {shown}oldest first; undated records last.</p>'
                                 + f'<div data-records data-total="{total}">' + table(chunks[0], "") + "</div>" + page_nav("", 1))
        for n, chunk in enumerate(chunks[1:], 2):
            pages[page_url(n)] = (f'<h1>Records, page {n} of {len(chunks)}</h1><p>{total:,} cited records, oldest first. '
                                  '<a href="../records.html">Search and filter the records</a>.</p>' + table(chunk, "../") + page_nav("../", n))
            extra_titles[page_url(n)] = ("records", f"Records, page {n}")

        def entry(r: dict[str, Any]) -> dict[str, Any]:
            c, out = r["c"], {}
            if r["year"]:
                out["y"] = r["year"]
                # One citation keeps one position in the chronology. A search for
                # a particular year can also find its other written dates.
                extra = additional_years(c.get("record_date"), r["year"])
                if extra:
                    out["ys"] = extra
                    out["d"] = display_date(c["record_date"])
            if r["people"]:
                out["p"] = [[person_name(pid), people_urls[pid]] for pid in r["people"][:RECORDS_PEOPLE]]
                # Keep the compact display capped, while retaining every public
                # named subject for the records search index.
                out["q"] = " ".join(person_name(pid) for pid in r["people"])
                if len(r["people"]) > RECORDS_PEOPLE:
                    out["n"] = len(r["people"])
            out["k"] = r["type"]
            if r["place"]:
                out["l"] = [r["place"]["name"], record_routes[r["place"]["id"]]]
            if r["best"]:
                out["e"] = [*badge(r["best"]), *([] if r["best"].get("supports", True) else [1])]
            out["s"] = sources[c["source_id"]]["title"]
            if c.get("record_title"):
                out["title"] = c["record_title"]
            out["u"] = record_routes[c["id"]]
            out.update({key: value for key, value in (("c", c.get("locator")), ("a", clip(c.get("abstract")))) if value})
            return out
        return {"types": {t: type_label(t) for t in types}, "rows": [entry(r) for r in rows]}

    records_index = records_pages()
    def findings_index() -> list[dict[str, Any]]:
        """Every finding in brief, newest first, for a long log's filters: what its row is filtered on, and its badge as the row words it."""
        entries = []
        for f in latest_first:
            badge = re.search(r'href="evidence\.html#([^"]*)"[^>]*>(?:<span[^>]*>[^<]*</span>)?([^<]*)</a>', metadata(f))
            entry = {"i": f["id"], "d": f.get("recorded_on"), "c": f["conclusion"], "x": f.get("limitations"), "k": f.get("kind"), "s": f.get("status"),
                     "a": unescape(badge[1]) if badge else None, "b": unescape(badge[2]) if badge else None, "u": record_routes[f["id"]],
                     "p": [rid for rid in f.get("related_ids", []) if rid in people and rid in record_routes], "t": finding_subjects[f["id"]]["study"], "g": finding_subjects[f["id"]]["place"]}
            if f["id"] in changes_by_finding:
                entry["v"] = changes_by_finding[f["id"]]
            entries.append({key: value for key, value in entry.items() if value not in (None, "", [])})
        return entries

    # Compare and connections: one GET form per page (?a=&b=, as a dossier's explore links write them), so the
    # menus still name both people without JavaScript; the script draws the result and adds swap and type-to-find.
    def uncertain_link(row: dict[str, Any]) -> bool:
        """A link the connections search leaves out until "Include uncertain relationships" is ticked (site.js agrees)."""
        return row.get("confidence") == "possible" or bool(re.search(r"uncertain|challenged|disputed|proposed|doubt", str(row.get("tree_status") or ""), re.I))

    def connection_presets() -> list[tuple[str, str, str]]:
        """Up to three pairs joined by the longest recorded paths, found with the page's default settings.
        Two breadth-first sweeps per family group find its longest path without trying every pair."""
        adjacent: dict[str, list[str]] = defaultdict(list)
        for r in project["relationships"]:
            a, b = r["subject_id"], r["object_id"]
            if a != b and a in people and b in people and not rejected(r) and not uncertain_link(r):
                adjacent[a].append(b)
                adjacent[b].append(a)
        def sweep(start: str) -> dict[str, int]:
            seen, queue = {start: 0}, [start]
            for pid in queue:
                for other in adjacent[pid]:
                    if other not in seen:
                        seen[other] = seen[pid] + 1
                        queue.append(other)
            return seen
        groups, placed = [], set()
        for pid in sorted(adjacent):
            if pid not in placed:
                group = sweep(pid)
                placed.update(group)
                groups.append(group)
        groups.sort(key=lambda g: (-len(g), min(g)))
        farthest = lambda d: sorted(d, key=lambda k: (-d[k], k))
        candidates: list[tuple[str, str, int]] = []
        for group in groups[:3]:
            for start in farthest(group)[:2]:  # each end of a group's longest path, and the next farthest person
                reach = sweep(start)
                candidates += [(start, end, reach[end]) for end in farthest(reach)[:6] if reach[end] > 0]
        candidates.sort(key=lambda t: (-t[2], t[0], t[1]))
        pairs: list[tuple[str, str, int]] = []
        for fresh in (True, False):  # pairs with no person in common first, so the three questions differ
            for a, b, n in candidates:
                if len(pairs) < 3 and not any({a, b} == {x, y} for x, y, _ in pairs) and not (fresh and {a, b} & {pid for x, y, _ in pairs for pid in (x, y)}):
                    pairs.append((a, b, n))
        return [(a, b, f"{n} step{'s' if n != 1 else ''}") for a, b, n in pairs]

    def compare_presets() -> list[tuple[str, str, str]]:
        """Up to three pairs sharing a surname, a shared full name first: the comparisons a researcher makes most."""
        by_surname: dict[str, list[str]] = defaultdict(list)
        for pid in people:
            if canonical_surname(pid):
                by_surname[canonical_surname(pid)].append(pid)
        ordered = sorted(by_surname.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        pairs: list[tuple[str, str, str]] = []
        used: set[str] = set()
        covered: set[str] = set()
        def take(a: str, b: str, note: str, group: str) -> None:
            if len(pairs) < 3 and not {a, b} & used:
                pairs.append((a, b, note))
                used.update((a, b))
                covered.add(group)
        for group_name, ids in ordered:  # a full name recorded twice is the likeliest duplicate
            named: dict[str, list[str]] = defaultdict(list)
            for pid in ids:
                named[person_name(pid).casefold()].append(pid)
            twin = next((v for v in named.values() if len(v) > 1), None)
            if twin:
                take(twin[0], twin[1], f"both named {person_name(twin[0])}", group_name)
        for spread in (True, False):  # one pair per surname first, then more from the largest groups
            for group_name, ids in ordered:
                free = [pid for pid in ids if pid not in used]
                for i in range(0, len(free) - 1, 2):
                    if spread and group_name in covered:
                        break
                    take(free[i], free[i + 1], f"both {group_name}", group_name)
        return pairs[:3]

    def tool_page(route: str, heading: str, hook: str, eyebrow: str, intro: str, submit: str, presets: list[tuple[str, str, str]], extra: str = "") -> str:
        known = "".join(f'<li><a href="{route}?a={_text(quote(a, safe=""))}&amp;b={_text(quote(b, safe=""))}">{_text(person_name(a))} and {_text(person_name(b))}</a> <span class="meta">· {_text(note)}</span></li>'
                        for a, b, note in presets)
        guidance = ""
        if hook == "compare":
            report = '<a href="corrections.html">Report a correction</a> · ' if "corrections.html" in routes else ""
            guidance = (
                '<aside class="comparison-note" aria-label="Checking a comparison">'
                '<p>The family map and these profiles use the same records. Check the citations behind a date, '
                'name or proposed family before treating a match as evidence of identity.</p>'
                f'<p><a href="changes.html">Change log</a> · {report}<a href="status.html">Catalogue status</a></p></aside>'
            )
        examples = ((f'<h2>Start with a known question</h2><ul class="preset-pairs">{known}</ul>' if known else "")
                    + '<p class="tool-browse"><a href="catalogue.html">Browse the name index →</a></p>')
        if hook == "compare":
            examples = ('<details class="compare-examples"><summary>Example comparisons and name index</summary>'
                        + examples + '</details>')
        return (f'<p class="eyebrow">{eyebrow}</p><h1>{heading}</h1><p class="tool-intro">{intro}</p>'
                f'<form class="person-form" method="get" action="{route}" data-person-form><div class="person-form-pair">'
                f'<label>First person <select name="a" data-{hook}-a>{options}</select></label>'
                '<button type="button" class="person-swap" data-person-swap hidden aria-label="Swap the two people" title="Swap the two people">⇄</button>'
                f'<label>Second person <select name="b" data-{hook}-b>{options}</select></label>'
                f'<button type="submit" class="button">{submit}</button></div>{extra}</form>'
                f'<noscript><p class="note">The result is drawn in the browser and needs JavaScript; every person&#39;s own page lists the same details.</p></noscript>'
                f'<div id="{hook}-result" role="status"></div>{examples}{guidance}')

    pages["compare.html"] = tool_page(
        "compare.html", "Compare two people", "compare", "Test a possible connection",
        "Compare two people&#39;s recorded dates, names, places, relatives and claims side by side. Choose a name or enter a public identifier.",
        "Compare", compare_presets())
    pages["connections.html"] = tool_page(
        "connections.html", "How are they connected?", "connection", "Follow the links",
        "Choose two people to see the shortest route between them and the evidence for each family link.",
        "Find the connection →", connection_presets(),
        '<div class="person-form-options"><label>Evidence threshold <select name="evidence" data-connection-evidence>'
        '<option value="any">Any recorded link, including unassessed</option><option value="probable">Probable and above</option><option value="documented">Documented only</option></select></label>'
        '<label class="check"><input type="checkbox" name="partners" value="1" checked data-connection-partners> Allow connections through partnership</label>'
        '<label class="check"><input type="checkbox" name="uncertain" value="1" data-connection-uncertain> Include uncertain relationships</label></div>'
        '<p class="hint">A route follows recorded links; it is not a claim that the whole path is proved. Disproved links are never used, and possible links or links the source tree marks uncertain are left out until you include them.</p>')
    # The catalogue's "Find a person" header and its seven filter menus, written as a GET form whose parameters are
    # the ones site.js reads, so a reader without JavaScript has real controls. A static page cannot filter itself:
    # without the script the submitted address shows the same first page. Lists that grow with the case (regions,
    # studies, record types) are filled by the script from the shared data, keeping a large site's page small.
    catalogue_surname = config.catalogue_surname
    if not config.names.get("surname") and catalogue_surname not in set(name_variants.values()):
        catalogue_surname = None  # a variants group no public person is recorded under stays unpublished
    tree_name = config.tree_name
    RELATIVES = (("spouse", "Full name, including married name"), ("father", "Full name"), ("mother", "Full name, including married name"),
                 ("child", "Full name"), ("sibling", "Full name, including married name"))

    def catalogue_finder() -> str:
        attr = lambda name, value: f' {name}="{_text(value)}"' if value else ""
        def text_field(label: str, ident: str, name: str, placeholder: str = "", kind: str = "search", extra: str = "") -> str:
            return f'<label><span>{label}</span><input id="{ident}" name="{name}" type="{kind}"{attr("placeholder", placeholder)}{extra}></label>'
        def menu(label: str, ident: str, name: str, options: list[tuple[str, str]]) -> str:
            return (f'<label><span>{label}</span><select id="{ident}" name="{name}" aria-label="{_text(label)}">'
                    + "".join(f'<option value="{_text(v)}">{_text(t)}</option>' for v, t in options) + "</select></label>")
        def tick(ident: str, name: str, label: str, note: str = "") -> str:
            return (f'<label class="check"><input id="{ident}" name="{name}" type="checkbox" value="1"><span>{_text(label)}'
                    + (f'<small>{_text(note)}</small>' if note else "") + "</span></label>")
        def panel(key: str, title: str, body: str) -> str:
            return (f'<details class="filter-group" data-filter-panel="{key}"><summary>{_text(title)}</summary>'
                    f'<div class="filter-panel" id="catalogue-filter-{key}"><h3>{_text(title)}</h3>{body}</div></details>')
        # The examples come from the first public person, so a withheld record never appears in them.
        first = next(iter(people), None)
        examples: list[str] = []
        given = family = ""
        if first:
            person = people[first]
            name0 = next((n for n in person.get("names", []) if n.get("value")), {})
            given = next(iter((name0.get("given") or str(name0.get("value") or "").replace(str(name0.get("surname") or "\0"), "")).split()), "")
            family = surname(first)
            examples += [person_name(first), next((i["value"] for i in _tree_identifiers(person, config.tree_system)), first)]
            place = next((places[e["place_id"]]["name"] for e in [*events_by_person[first], *events_sorted] if e.get("place_id") in places), "")
            if place:
                examples.append(place.split(",")[0].strip())
            when = next((y for e in [*events_by_person[first], *events_sorted] if (y := year_of(e.get("date")))), None)
            if when:
                examples.append(str(when))
        placeholder = f"Name, {tree_name or 'record'} ID or any detail" + (f" (e.g. {', '.join(examples)})" if examples else "")
        lede = (f"Search {len(people):,} historical {'person' if len(people) == 1 else 'people'} connected with the {catalogue_surname} surname."
                if catalogue_surname else f"Search {len(people):,} {'person' if len(people) == 1 else 'people'} in this collection.")
        if people:
            lede += " Open a name for family details, sources and research notes."
        # Exact spelling: the first spelling grouped under a published [names.variants] surname.
        pair = next(((spelling, canonical) for canonical, spellings in (config.names.get("variants") or {}).items()
                     if canonical in set(name_variants.values()) for spelling in spellings[:1]), None)
        exact_note = (f"Applies to the main search box: {pair[0]} will not also match {pair[1]}." if pair
                      else "Applies to the main search box: other spellings will not also match.")
        name_panel = (text_field("First name(s)", "catalogue-first-name", "first", f"e.g. {given}" if given else "")
                      + text_field("Last name", "catalogue-last-name", "last", f"e.g. {catalogue_surname or family}" if catalogue_surname or family else "")
                      + menu("Last name matches", "catalogue-last-scope", "last_scope", [("", "Any recorded surname"), ("birth", "Surname at birth"), ("current", "Current/last surname")])
                      + text_field("Full name", "catalogue-name", "name", "First, last, or both")
                      + '<fieldset class="catalogue-gender"><legend>Gender</legend><label><input name="sex" type="radio" value="" checked><span>Any</span></label>'
                      '<label><input name="sex" type="radio" value="M"><span aria-hidden="true">♂</span><span class="sr-only">Male</span></label>'
                      '<label><input name="sex" type="radio" value="F"><span aria-hidden="true">♀</span><span class="sr-only">Female</span></label></fieldset>'
                      '<p class="hint">Male or Female excludes people with no recorded gender.</p>'
                      + tick("catalogue-exact-name", "exact", "Exact name spelling", exact_note))
        relatives_panel = ('<div class="relative-rows" data-relatives>' + "".join(
            f'<div class="relative-row" data-relation="{key}"><label for="catalogue-{key}-name">{key.capitalize()} name</label>'
            f'<input id="catalogue-{key}-name" name="{key}" type="search" placeholder="{hint}"></div>' for key, hint in RELATIVES)
            + '</div><p class="hint">Each relationship can be used once. People must match every relative entered.</p>')
        year = ' min="1000" max="2100"'
        dates_panel = (menu("Dates apply to", "catalogue-date-type", "date_type", [("", "Any record"), ("birth", "Birth"), ("death", "Death")])
                       + text_field("From year", "catalogue-date-from", "year_from", "From", "number", year)
                       + text_field("To year", "catalogue-date-to", "year_to", "To", "number", year)
                       + '<p class="hint">Either year may be left open. People without a year for the chosen event are excluded.</p>')
        places_panel = (menu("Location applies to", "catalogue-location-type", "place_type",
                             [("", "Any"), ("record", "Any record"), ("birth", "Birth"), ("marriage", "Marriage"), ("death", "Death"), ("bio", "Bio")])
                        + text_field("Location", "catalogue-location", "place", "Place name")
                        + menu("Country or region", "catalogue-region", "region", [("", "Any region")])
                        + text_field("Exclude location", "catalogue-exclude-location", "exclude_place", "e.g. USA")
                        + '<p class="hint">Any searches all recorded places and public biography text. Exclude location uses the same selection; separate places with commas.</p>')
        originals = any(c.get("quality") == "original" for c in project["citations"])
        evidence_panel = (menu("Possible group", "catalogue-cluster", "study", [("", "Any group")])
                          + menu("Record type", "catalogue-record-type", "record_type", [("", "Any record type")])
                          + menu("Source quality", "catalogue-source-quality", "quality",
                                 [("", "Any quality"), *((key, label) for key, (label, _) in SOURCE_QUALITY.items()), ("tree_only", "Tree/profile only"), ("unknown", "Unclassified")])
                          + menu("Claims", "catalogue-claims", "evidence", [("", "Any evidence"), ("supported", "Supported claim"),
                                                                            *([("original", "Backed by an original record")] if originals else []), ("unassessed", "Unassessed or imported")]))
        filters_panel = (("<h4>Surname and marriage</h4>" + tick("catalogue-surname-at-birth", "born_surname", f"{catalogue_surname} at birth")
                          + tick("catalogue-married-surname", "married_surname", f"Women who married a {catalogue_surname}")
                          + tick("catalogue-has-suffix", "suffix", "Has suffix")) if catalogue_surname else "") + (
            "<h4>Family</h4>" + tick("catalogue-missing-father", "missing_father", "Missing father") + tick("catalogue-missing-mother", "missing_mother", "Missing mother")
            + tick("catalogue-has-descendants", "has_children", "Has descendants") + tick("catalogue-no-spouse", "no_spouse", "No recorded spouse or partner")
            + tick("catalogue-unlinked", "unlinked", "Outside the family tree"))
        tree = tree_name or "the tree"
        confidences = [(key, str(grade["label"])) for key, grade in config.grades.items()] + [
            (key, confidence_label(key)) for key in ("documented", "probable", "possible", "disproved") if key not in config.grades]
        tree_panel = (tick("catalogue-missing-profile", "no_external", f"No confirmed {tree_name or 'tree'} link")
                      + tick("catalogue-needs-update", "needs_update", f"Needs updated on {tree}")
                      + '<p class="hint">Filter pending relationship amendments by their relationship, action or proposed confidence.</p>'
                      + menu("Changed relationship", "catalogue-change-relationship", "change_relationship",
                             [("", "Any relationship change"), ("father", "Father"), ("mother", "Mother"), ("spouse", "Spouse"), ("child", "Child"), ("sibling", "Sibling")])
                      + menu("Relationship change", "catalogue-change-action", "change_action",
                             [("", "Any change"), ("topology", "New / replaced relative"), ("add", "New relationship"), ("replace", "Replaced relationship"), ("regrade", "Confidence changed")])
                      + menu("New confidence", "catalogue-change-confidence", "change_confidence", [("", "Any confidence"), *confidences, ("unrated", "Unrated")]))
        panels = [("name", "Name", name_panel), ("relatives", "Relatives", relatives_panel), ("dates", "Dates", dates_panel), ("places", "Places", places_panel),
                  ("evidence", "Evidence", evidence_panel), ("filters", "Filters", filters_panel), ("tree", tree_name or "Tree", tree_panel)]
        return ('<header class="catalogue-intro"><h1>Find a person</h1>'
                f'<p class="lede">{_text(lede)}</p></header>'
                + '<form class="catalogue-finder" id="catalogue-filters" action="catalogue.html" method="get" role="search" aria-label="Find a person"'
                + f' data-catalogue-form{attr("data-surname", catalogue_surname)}{attr("data-default-view", config.catalogue_default_query)}>'
                + '<div class="catalogue-query"><label class="sr-only" for="catalogue-query">Search people</label>'
                + shell.icon("search")
                + f'<input id="catalogue-query" name="q" type="search" data-search placeholder="{_text(placeholder)}"><button type="submit">Search</button></div>'
                + '<div class="filter-pills" role="group" aria-label="Filter people">' + "".join(panel(*p) for p in panels) + "</div>"
                + '<noscript><p class="note">Searching and filtering happen in the browser: without JavaScript this page lists the people in name order, and the menus only record what you choose.</p></noscript>'
                + '</form><p id="site-status" role="status"></p>')

    # A large site's page carried the plain search line until now; the header replaces it here, once the case is read.
    pages["catalogue.html"] = catalogue_finder() + pages["catalogue.html"].removeprefix(catalogue_search)

    def catalogue_facets(shared: dict[str, Any]) -> None:
        """Per person in the shared data, what the catalogue's Evidence and tree menus filter on.

        ``study_ids``: the studies that name them (related, grouped or referenced, as on the dossier). ``record_types``
        and ``qualities``: the source types and record qualities ("unknown" when unstated) of the citations their claims
        cite, directly or through an assessment. ``changes``: their pending relationship changes, each
        [relationship, action, new value] from this person's side of the link. A change is pending while its finding's
        status is neither "reviewed" nor "applied". Its action is "regrade" when it has a before value; with none it is
        "replace" when its note says the link replaces another ("replaces", "replaced") or the same finding moves a link
        of the same relationship for the same person to disproved, and "add" otherwise.
        """
        # Each [relationship, action, new value], then the significance and link estimate where recorded.
        trim = lambda items: items[:max((i + 1 for i, v in enumerate(items) if v is not None), default=3)]
        pending = {pid: [trim([c["relation"], c["action"], c["after"], c["significance"], c["estimate"]]) for c in changes] for pid, changes in pending_updates().items()}
        if config.tree_name:
            shared["site"]["tree_name"] = config.tree_name
        if catalogue_surname:
            shared["site"]["catalogue_surname"] = catalogue_surname
        used: set[str] = set()
        open_people = {rid for q in project["questions"] if str(q.get("status", "open")).casefold() in OUTSTANDING
                       for rid in q.get("related_ids", []) if rid in people}
        group_studies = {sid for sid, row in studies.items() if str(row.get("kind") or "").casefold() == "group"}
        for row in shared["people"]:
            pid = row["id"]
            cited = {cid: citations[cid] for c in claims_by_subject.get(pid, []) for cid in [*c.get("citation_ids", []), *(e["citation_id"] for e in evidence_by_claim.get(c["id"], []))] if cid in citations}
            kinds = sorted({_slug(str(sources.get(c["source_id"], {}).get("source_type") or "")) or "unknown" for c in cited.values() if c["source_id"] in sources})
            used.update(kinds)
            # "Possible group": the project's group studies when it has any (Study.kind == "group"), else every study naming the person.
            facets = {"open_question": pid in open_people, "study_ids": [s["id"] for s in studies_by_subject.get(pid, []) if not group_studies or s["id"] in group_studies], "record_types": kinds,
                      "qualities": sorted({c["quality"] if c.get("quality") in SOURCE_QUALITY else "unknown" for c in cited.values()}), "changes": pending.get(pid, [])}
            row.update({key: value for key, value in facets.items() if value})
            # For competing accounts send the selected ID, not a second
            # implementation of the historical date ordering in JavaScript.
            for kind, priorities in VITAL_KINDS.items():
                records = [e for e in events_by_person[pid] if priorities.get(e["kind"].casefold()) == 0]
                if len(records) > 1:
                    row.setdefault("vital_events", {})[kind] = vital_event(records, kind)["id"]
        if used:
            shared["site"]["source_type_labels"] = {slug: type_label(slug) for slug in sorted(used)}

    def dna_pages() -> None:
        """dna.html and one page per branch under dna/: the genetic structure (the branch tree as nested
        lists and as a chain), the documentary lines (the public people placed on each branch, with how
        they are attached) and the interpretation (studies of kind "dna"). Lists stop at a size budget,
        and each branch's page lists its own people and child branches, so a large tree stays small."""
        heading = config.dna_heading
        below = haplogroups.children(dna_branches)
        order = haplogroups.reading_order(below)
        under: dict[str, int] = {}  # people on a branch or on any branch below it
        for bid, _ in reversed(order):
            under[bid] = len(dna_people[bid]) + sum(under[c] for c in below.get(bid, []))
        placed = {bid: len(dna_people[bid]) for bid in dna_branches}
        people_count = lambda n: f'{n:,} {"person" if n == 1 else "people"}'

        def branch_label(bid: str, prefix: str, counted: bool = True) -> str:
            row, own, n = dna_branches[bid], placed[bid], under[bid]
            count = people_count(n) if n == own else f"{people_count(n)} on the branches below" if not own else f"{people_count(own)} · {n:,} with the branches below"
            return (f'<a href="{prefix}{dna_urls[bid]}"><strong>{_text(row["name"])}</strong></a>'
                    + (f' <span class="meta">{_text(row["date"])}</span>' if row.get("date") else "")
                    + (f' <span class="meta">· {count}</span>' if n and counted else ""))

        def glance(counts: list[tuple[int, str, str]], label: str) -> str:
            return study_stats(counts).replace('aria-label="This study at a glance"', f'aria-label="{_text(label)}"', 1)

        def attached(pid: str) -> str:
            note = people[pid].get("haplogroup_note")
            return _text(note) if note else '<span class="meta">Not stated</span>'

        def person_cell(pid: str, prefix: str) -> str:
            return ref(pid, prefix) + (f' <span class="meta">{_text(lifespan(pid))}</span>' if lifespan(pid) else "")

        def lines_table(rows: list[str], head: tuple[str, ...]) -> str:
            return ('<div class="table-wrap"><table class="dna-lines"><thead><tr>' + "".join(f'<th scope="col">{h}</th>' for h in head)
                    + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

        def capped_rows(cells: list[str], noun: str, budget: int) -> tuple[list[str], str]:
            """Rows up to INLINE_LIMIT and ``budget`` bytes; the rest counted, with where to find them."""
            kept, size = [], 0
            for cell in cells:
                if len(kept) >= INLINE_LIMIT or size > budget:
                    break
                kept.append(cell)
                size += len(cell)
            more = len(cells) - len(kept)
            return kept, (f'<p class="meta">and {more:,} more {noun}: each person\'s page names their branch.</p>' if more > 0 else "")

        def kicker(row: dict[str, Any]) -> str:
            kind = str(row.get("kind") or "")
            return f"{heading} study" if kind.casefold() == "dna" else kind.replace("-", " ").replace("_", " ").capitalize() or "Study"

        def study_cards(sids: list[str], prefix: str) -> str:
            return '<div class="card-grid dna-studies">' + "".join(
                f'<article class="card dna-study"><p class="eyebrow">{_text(kicker(studies[sid]))}</p><h3><a href="{prefix}{study_urls[sid]}">{_text(studies[sid]["title"])}</a></h3>'
                f'<p>{study_meta(studies[sid], prefix)}</p>' + (f'<p>{_text(studies[sid]["summary"])}</p>' if studies[sid].get("summary") else "")
                + f'<p><a href="{prefix}{study_urls[sid]}">Read the study <span aria-hidden="true">→</span></a></p></article>' for sid in sids) + "</div>"

        # The nested list: every root, and below them branches in reading order until the budget is spent.
        tree, depth, size, hidden = [], -1, 0, 0
        for bid, level in order:
            if level and size > haplogroups.LIST_BYTES:
                hidden += 1
                continue
            item = f'<p class="dna-branch">{branch_label(bid, "")}</p>' + (f'<p class="dna-note">{_text(dna_branches[bid]["note"])}</p>' if dna_branches[bid].get("note") else "")
            tree.append(('<ul class="dna-tree">' if depth < 0 else "<ul>") + "<li>" + item if level > depth else "</li>" + "</ul></li>" * (depth - level) + "<li>" + item)
            depth, size = level, size + len(item)
        tree.append("</li>" + "</ul></li>" * depth + "</ul>")
        chain = haplogroups.chain_svg(order, dna_branches, {bid: dna_urls[bid] for bid in dna_branches}, placed, "Branch chain: each branch under the one it descends from")
        drawn_note = (f' The first {haplogroups.CHAIN_DRAWN} of {len(order):,} branches are drawn; the list names them all.' if len(order) > haplogroups.CHAIN_DRAWN else "")
        lines = [f'<tr><td>{person_cell(pid, "")}</td><td>{branch_label(bid, "", False)}</td><td>{attached(pid)}</td></tr>' for bid, _ in order for pid in dna_people[bid]]
        kept, more = capped_rows(lines, "people", haplogroups.LIST_BYTES)
        dna_studies = [sid for sid in studies_newest if paternal.chapter(studies[sid])]
        pages["dna.html"] = (
            '<p class="eyebrow">Genetic branches · documentary lines · interpretation</p>' f'<h1>{_text(heading)}</h1>'
            '<p class="lead">Three ways of reading the same line of descent: the branch tree gives the genetic structure, the records identify the people '
            'placed on each branch, and the studies interpret the two together.</p>'
            '<p class="note dna-limits">A shared branch shows a common line of descent; it does not by itself name the ancestor who links two families. '
            'Branch dates are given as reported, not calculated here, and no test results or raw DNA are published.</p>'
            + glance([(len(order), "branch", "branches"), (len(lines), "person placed", "people placed"), (len(dna_studies), "study", "studies")], f"{heading} at a glance")
            + '<nav class="page-sections" aria-label="On this page"><ol><li><a href="#dna-structure">The genetic structure</a></li>'
            '<li><a href="#dna-lines">Documentary lines</a></li><li><a href="#dna-interpretation">Interpretation</a></li></ol></nav>'
            '<h2 id="dna-structure">The genetic structure</h2><p>Each branch descends from the one above it. Open a branch for its people and the branches below it.</p>'
            f'<div class="dna-structure"><figure class="dna-chain-figure">{chain}<figcaption class="meta">A filled mark is a branch with people placed on it.{drawn_note}</figcaption></figure>'
            '<div class="dna-tree-list">' + "".join(tree) + (f'<p class="meta">and {hidden:,} more branches, listed on the pages of the branches above them.</p>' if hidden else "") + "</div></div>"
            '<h2 id="dna-lines">Documentary lines</h2><p>The people the records place on each branch, and how each is attached to it: a reported root, a tested descendant line.</p>'
            + (lines_table(kept, ("Person", "Branch", "How attached")) + more if kept else '<p class="empty-state">No public person is placed on a branch yet.</p>')
            + '<h2 id="dna-interpretation">Interpretation</h2><p>Written studies that read the branches and the records together.</p>'
            + (study_cards(dna_studies[:12], "") + (f'<p><a href="studies.html">All {len(studies):,} studies →</a></p>' if len(dna_studies) > 12 else "")
               if dna_studies else '<p class="empty-state">No interpretation has been published yet. A study with the kind “dna” appears here.</p>')
            + '<p class="dna-download"><a href="data/dna-branches.csv">Download the public branch model (CSV)</a> · branch structure and reviewed public placements only.</p>')
        for bid, row in dna_branches.items():
            url, prefix = dna_urls[bid], "../"
            lineage = haplogroups.ancestors(dna_branches, bid)
            path = [(a, n) for n, a in enumerate(lineage)] + [(bid, len(lineage))] + [(c, len(lineage) + 1) for c in below.get(bid, [])]
            chain = haplogroups.chain_svg(path, dna_branches, {b: "../" + dna_urls[b] for b in dna_branches}, placed, f"Line of descent of {row['name']}", current=bid)
            rows, more = capped_rows([f'<tr><td>{person_cell(pid, prefix)}</td><td>{attached(pid)}</td></tr>' for pid in dna_people[bid]], "people on this branch", PLACE_PEOPLE_BYTES)
            elsewhere = under[bid] - placed[bid]
            named = list(dict.fromkeys(s["id"] for rid in [bid, *dna_people[bid]] for s in studies_by_subject.get(rid, [])))
            pages[url] = (
                f'<p class="eyebrow">{_text(heading)} branch</p><h1>{_text(row["name"])}</h1>'
                '<p class="lead">Compare the reported branch with the family records. Sharing a branch alone does not establish a close relationship.</p>'
                '<section class="branch-identity"><p class="eyebrow">Reported branch</p>'
                + f'<h2>{_text(row["name"])}</h2>'
                + (f'<p class="dna-note">{_text(row["note"])}</p>' if row.get("note") else "")
                + (f'<p>Reported date: {_text(row["date"])}</p>' if row.get("date") else "")
                + '</section>'
                + f'<p class="reader-links"><a href="../dna.html">← {_text(heading)}</a>'
                + f'<a href="../ydna.html?clade={quote(bid, safe="")}#branch-evidence">Explore this branch and its evidence →</a>'
                + f'<a href="../paternal-timeline.html?branch={quote(bid, safe="")}">Trace this line</a></p>'
                + glance([(placed[bid], "person on this branch", "people on this branch"), (elsewhere, "person on the branches below", "people on the branches below"),
                          (len(below.get(bid, [])), "branch below", "branches below")], f"{row['name']} at a glance")
                + '<h2 id="lineage">Line of descent</h2>'
                + (f'<p>Descends from {" › ".join(branch_label(a, prefix, False) for a in lineage)}.</p>' if lineage else "<p>A root branch: no branch above it is recorded.</p>")
                + f'<figure class="dna-chain-figure">{chain}</figure>'
                + '<h2 id="people">People on this branch</h2>'
                + (lines_table(rows, ("Person", "How attached")) + more if rows else '<p class="empty-state">No public person is placed on this branch itself.</p>')
                + '<h2 id="below">Branches below</h2>'
                + empty([f'<li>{branch_label(c, prefix)}</li>' for c in below.get(bid, [])], "No branch below this one is recorded.")
                + '<h2 id="studies">Studies</h2>'
                + (study_cards(named[:12], prefix) + (f'<p class="meta">and {len(named) - 12:,} more, listed on each person\'s page.</p>' if len(named) > 12 else "") if named else '<p class="empty-state">No public study names this branch or the people on it.</p>'))
            extra_titles[url] = ("dna", f"{heading}: {row['name']}")

    if "dna.html" in routes:
        dna_pages()

    # The reading room registers itself with site.js, so it is a plain (not deferred) script: it runs while the page
    # is read, before the deferred site.js, and only the tree page carries it.
    pages["tree.html"] += '<script src="assets/reading_room.js"></script>'
    def atlas_forest() -> tuple[list[tuple[str, list[str], int]], dict[str, list[str]], dict[str, list[str]]]:
        """The atlas's families, as atlas.js lays them out and its readable list writes them: each connected
        group of branches.html, largest first, then the people with no recorded relatives. Within a group a
        person sits under one parent (a documented or probable link first, then the earliest-born), and a
        person without recorded parents sits beside a partner who has them, or an older one; that person's
        children are listed under the partner. Returns each group's title, roots and size, the children under each
        person and the partners beside each person."""
        born = lambda pid: (birth_order[pid], person_name(pid), pid)
        live = lambda r: not rejected(r) and r["subject_id"] != r["object_id"] and r["subject_id"] in people and r["object_id"] in people
        primary = {pid: min(links, key=lambda r: (r.get("confidence") not in ("documented", "probable"), born(r["object_id"])))["object_id"]
                   for pid in people if (links := [r for r in parents_of[pid] if live(r)])}
        host: dict[str, str] = {}
        for pid in sorted(people, key=born):
            if pid not in primary:
                mates = sorted({other for r, other in partners_of[pid] if live(r)}, key=born)
                mate = next((m for m in mates if m in primary or (born(m) < born(pid) and m not in host)), None)
                if mate:
                    host[pid] = mate
        kids: dict[str, list[str]] = defaultdict(list)
        beside: dict[str, list[str]] = defaultdict(list)
        for pid in sorted(people, key=born):
            if pid in primary:
                kids[host.get(primary[pid], primary[pid])].append(pid)
            elif pid in host:
                beside[host[pid]].append(pid)
        groups = [(group_name(members), sorted(members, key=born)) for members in connected]
        if singles:
            groups.append((f"No recorded relatives ({plural(singles, 'person')})", sorted((m[0] for m in components.values() if len(m) == 1), key=born)))
        out = []
        for title, members in groups:
            roots, seen = [], set()
            while rest := [pid for pid in members if pid not in seen and pid not in host]:
                # The people without a recorded parent; then, for a loop of parent links, its earliest-born person.
                start = [pid for pid in rest if pid not in primary] or rest[:1]
                roots += start
                stack = list(reversed(start))
                while stack:
                    pid = stack.pop()
                    seen.add(pid)
                    stack.extend(k for k in reversed(kids[pid]) if k not in seen)
            out.append((title, roots, len(members)))
        return out, kids, beside

    def atlas_families(groups: list[tuple[str, list[str], int]], kids: dict[str, list[str]], beside: dict[str, list[str]]) -> str:
        """The atlas's text version and its no-JavaScript fallback: the branches as nested lists, each person
        under their parent with partners named beside them. Nearer generations come first across every group,
        ATLAS_LIST_LIMIT people in all, and on a large site only each group's first ATLAS_GENERATIONS, so the
        page lists no more than its people menus do; a line with more below it says how many."""
        size: dict[str, int] = {}

        def count(pid: str, trail: frozenset[str]) -> int:
            if pid not in size:
                size[pid] = 1 + sum(count(k, trail | {pid}) for k in kids[pid] if k not in trail)
            return size[pid]
        shown: set[str] = set()
        depth = ATLAS_GENERATIONS if compact_people else len(people)
        queue = [(pid, 1) for _, roots, _ in groups for pid in roots]
        for pid, generation in queue:  # breadth first: the queue grows as it is read
            if len(shown) >= ATLAS_LIST_LIMIT:
                break
            if pid not in shown:
                shown.add(pid)
                queue.extend((k, generation + 1) for k in kids[pid] if generation < depth)
        years = lambda pid: f' <span class="meta">{_text(lifespan(pid))}</span>' if lifespan(pid) else ""

        def item(pid: str, trail: frozenset[str]) -> str:
            line = f'<li data-person-id="{_text(pid)}">{ref(pid)}{years(pid)}'
            if beside[pid]:
                line += ' <span class="meta">with</span> ' + ", ".join(ref(m) + years(m) for m in beside[pid])
            inner = [item(k, trail | {pid}) for k in kids[pid] if k in shown and k not in trail]
            hidden = sum(count(k, trail | {pid}) for k in kids[pid] if k not in shown and k not in trail)
            if hidden:
                inner.append(f'<li class="meta">{plural(hidden, "more descendant")} not listed here</li>')
            return line + (f'<ul>{"".join(inner)}</ul>' if inner else "") + "</li>"
        rows = []
        for index, (title, roots, _) in enumerate(groups):
            branches = "".join(item(pid, frozenset()) for pid in roots if pid in shown)
            if not branches:
                continue
            heading = _text(title)
            if index < len(atlas_anchors):
                heading = f'<a href="{family_path(atlas_anchors[index])}">{heading}</a>'
            rows.append(f'<li><h3>{heading}</h3><ul class="atlas-tree">{branches}</ul></li>')
        body = "".join(rows)
        total = len(shown) + sum(len(beside[pid]) for pid in shown)
        note = (f' This list names {total:,} of the {len(people):,} people, the nearer generations of each group first; '
                'everyone is in the <a href="catalogue.html">people catalogue</a>.' if total < len(people) else "")
        return ('<section class="atlas-families" id="atlas-families" aria-labelledby="atlas-families-heading" data-atlas-families>'
                '<h2 id="atlas-families-heading">Readable family list</h2><p>The families of the atlas, as on <a href="branches.html">Families &amp; branches</a>: '
                'each connected group of recorded relatives, its people under a parent, and a spouse or partner without recorded parents beside them.'
                + note + '</p>' + (f'<ol class="atlas-groups">{body}</ol>' if body else '<p class="empty-state">No public people are available.</p>') + '</section>')

    def atlas_data(shared: dict[str, Any], groups: list[tuple[str, list[str], int]], kids: dict[str, list[str]], beside: dict[str, list[str]]) -> None:
        """What atlas.js adds to the shared data: the layout of atlas_forest (each group's title, roots and size,
        the children under each person and the partners beside them), the tree's name, and each person's first
        external identifier with a web address, for the person panel's profile button."""
        profile = {}
        for pid, p in people.items():
            if found := _update_profile(p, config):
                profile[pid] = found
        research = {}
        for pid in people:
            rows = research_by_subject.get(pid, ())
            findings = [r for r in rows if r["id"] in finding_ids]
            states = {str(r.get("status") or "open").casefold() for r in rows}
            flags = {
                "researched": bool(findings or searches_by_subject.get(pid)),
                "latest": max((r.get("recorded_on") or "" for r in findings), default=""),
                "decision": bool(states & OUTSTANDING),
                "blocked": bool(states & {"blocked", "waiting", "on_hold", "on hold", "deferred", "parked"}),
            }
            if any(flags.values()):
                research[pid] = {key: value for key, value in flags.items() if value}
        recorded = defaultdict(set)
        for cid, ids in reader.record_people.items():
            for pid in ids:
                recorded[pid].update(reader.record_locations[cid])
        # Each connected group also carries its earliest-born person, whom the atlas names on the rim.
        shared["site"]["atlas"] = {"groups": [[*group, root] for group, root in zip(groups, atlas_anchors)] + [list(group) for group in groups[len(connected):]],
                                   "family_pages": {root: family_path(root) for root in atlas_anchors},
                                   "kids": {pid: row for pid, row in kids.items() if row}, "beside": {pid: row for pid, row in beside.items() if row},
                                   "research": research,
                                   "record_places": {pid: sorted(ids) for pid, ids in recorded.items() if ids},
                                   "profiles": profile, **({"tree_name": config.tree_name} if config.tree_name else {})}

    def tree_metrics() -> str:
        """The tree page's counts beside its title: the people, the connected family groups and, where the project
        records them, its DNA branches, else its recorded family links."""
        third = (len(dna_branches), "DNA branch", "DNA branches") if dna_branches else (len(project["relationships"]), "family link", "family links")
        rows = [(len(people), "public profile", "public profiles"), (len(connected), "family group", "family groups"), third]
        return '<dl class="tree-metrics">' + "".join(f'<div><dt>{one if n == 1 else many}</dt><dd>{n:,}</dd></div>' for n, one, many in rows) + "</dl>"

    atlas_layout = atlas_forest()
    atlas_anchors = [earliest_of(members) for members in connected]
    if heads:
        birth_regions, birth_years, links = {}, {}, defaultdict(list)
        for pid in people:
            ev = events_by_person[pid]
            vital = vital_event(ev, "birth") or {}
            first = next((places[e["place_id"]] for e in (vital, *ev) if e.get("place_id") in places), None)
            region = place_region_of(first) if first else ""
            birth_regions[pid] = (first["name"] if region == UNPLACED_REGION else region) or "Location unknown"
            birth_years[pid] = year_of(vital.get("date"))
            links[pid] = [(r["object_id"], assessed_as(r) in ("documented", "probable"))
                          for r in parents_of[pid] if not rejected(r)]
        preview = canopy(*atlas_layout, birth_regions, birth_years, links)
        pages["index.html"] = pages["index.html"].replace("<!--home:canopy-->", preview, 1)
    family_list = atlas_families(*atlas_layout)
    pages["family-list.html"] = ('<h1>Families and their starting points</h1>'
                                 '<p class="reader-links"><a href="tree.html">Open the family atlas</a> · '
                                 '<a href="catalogue.html">Find a person</a></p>' + family_list)
    pages["tree.html"] = pages["tree.html"].replace("<!--tree:families-->", family_list, 1).replace("<!--tree:metrics-->", tree_metrics(), 1)
    downloads = [("data/site.json", "Public research JSON"), ("data/site.csv", "Public research CSV"), ("data/places.geojson", "Place GeoJSON"),
                 ("data/public-tree.ged", "Public tree as GEDCOM 5.5.1"), ("data/routes.json", "Route index JSON")]
    if dna_branches:
        downloads.insert(2, ("data/dna-branches.csv", "Public DNA branch model CSV"))
    if base_url:
        downloads += [("sitemap.xml", "XML sitemap"), ("findings.xml", "Latest findings (Atom feed)")]
    if progress_history:
        downloads.append(("data/progress-history.json", "Research progress history"))
    pages["sitemap.html"] = ('<!--site-index-->'
                            + '<details class="index-ways"><summary>Where should I start?</summary>' + way_in()
                            + '</details><h2>Explore</h2>') + ('<h2>Studies</h2>' + (f'<p>All {len(studies):,} studies are listed on the <a href="studies.html">studies page</a>, newest first, and <a href="studies/page-1.html">by title</a>.</p>'
                                                  if compact_studies else empty([f'<li><a href="{study_urls[sid]}">{_text(row["title"])}</a></li>' for sid, row in studies.items()])) if studies else "") + '<h2 id="downloads">Machine-readable data</h2>' + download_table(downloads) + '<p>Downloads contain only the public records shown on this site.</p>' + '<h2 id="people">People</h2>' + browse_people
    pages["about-data.html"] = about_data(downloads)
    pages["changes.html"] = change_log()
    reader_files = _page_store(project)
    reader_files.update(study_histories)
    if cohort_rows:
        recorded = dated + [f for f in project["findings"] if not f.get("recorded_on") and f.get("changes")]
        reader_files["data/cohorts.js"] = cohorts.index(cohort_rows, cohort_edges, recorded, record_routes, history,
                                                      networks, parent_links, config.grades)
        pages["findings.html"] = "".join([log[0], '<div id="research-progress" data-cohorts="findings"></div>', *log[1:]])
    def notebook_locator(pid, linked):
        row = {"related_ids": linked}
        return study_locator(row, study_events(row, [pid]), [pid], "../", notebook=True)

    guides = study_page.notebook_guides(studies, people, study_urls, prose, notebook_locator) if directory_urls else {}
    reader = Reader(project, config, routes, record_routes, readable, place_region_of,
                    directories.Directories(pages, extra_titles, reader_files), similar=similar, area_members=area_members,
                    notebook_guides=guides, findings_by_date=latest_first,
                    atlas_path=portable.ALTERNATE if portable.STANDALONE in reserved else portable.STANDALONE)
    reader.finding_indexes(finding_groups, newest_finding, subject_paths)
    reader.families(connected, earliest_of, cohort_rows, events_by_person, studies_by_subject, group_name, PARENT_KINDS, rejected)
    profiles = PublicProfiles(reader, PARENT_KINDS, PARTNER_KINDS, SIBLING_KINDS, base_url, shared_parents) if directory_urls else None
    reader.build(records_index=records_index, parent_kinds=PARENT_KINDS, download_table=download_table(downloads),
                 dna_branches=dna_branches, dna_people=dna_people, published_files=published_files,
                 reference_pages=reference_pages, profiles=profiles, record_locations=record_locations,
                 collections=collection_pages)
    if dna_branches:
        paternal.build(reader, parent_links, sex, rejected)
    pages["candidate-matches.html"] += duplicate_preview
    source_links = [(url, type_label(slug)) for slug, url in source_sections.items() if url != "sources.html"]
    shortcuts = shell.reader_sections(routes, config.catalogue_views, source_links, pages, tree_name=config.tree_name)
    reader.navigation(shortcuts)
    pages["sitemap.html"] = pages["sitemap.html"].replace("<!--site-index-->",
        editorial.site_index(routes, shortcuts, extra_titles, downloads))
    shared = browser_data(project, people_urls, grades=config.grades, study_urls=study_urls if compact_studies else None,
                          name_variants=name_variants, tree_system=config.tree_system)
    catalogue_facets(shared)
    reader.catalogue(cohort_rows, shared["people"], published=directory_urls)
    pages["statistics.html"] = pages["statistics.html"].replace(
        "<!--statistics:regions-->", stats.people_by_region(reader.areas, reader.without_region, published=directory_urls), 1
    )
    atlas_data(shared, *atlas_layout)
    # The map lists the places in a cluster with links to where each one is shown.
    shared["site"]["place_urls"] = {p["id"]: record_routes[p["id"]] for p in project["places"] if p.get("latitude") is not None and p.get("longitude") is not None}
    # The places filter links every place it draws; the located ones are already listed for the map.
    shared["site"]["place_routes"] = {p["id"]: record_routes[p["id"]] for p in project["places"] if p["id"] not in shared["site"]["place_urls"]}
    # Store each bulk export before rendering the next one, without copying
    # all the individual dossiers into a second mapping.
    outputs = reader_files
    outputs["data/site.json"] = exports.to_json(project, compact=True)
    outputs["data/site.csv"] = exports.to_csv(project)
    outputs["data/places.geojson"] = json.dumps(geojson(project), ensure_ascii=False, indent=2) + "\n"
    outputs["data/public-tree.ged"] = exports.to_gedcom(project)
    # One cached script shared by every interactive page; works from file:// too.
    outputs["data/site-data.js"] = "window.GENEALOGY_SITE_DATA=" + _json(shared) + ";\n"
    if dna_branches:
        outputs["data/dna-branches.csv"] = haplogroups.public_branch_csv(dna_branches, people, dna_people)
    # The search index as data, and as a script the sidebar loads on first use (a fetch fails on file://).
    searchable = search_index()
    outputs["data/search-index.json"] = json.dumps(searchable, ensure_ascii=False, separators=(",", ":")) + "\n"
    outputs["data/search-index.js"] = "window.GENEALOGY_SEARCH_INDEX=" + outputs["data/search-index.json"].rstrip() + ";\n"
    if compact_sources:
        # Only the first bibliography page searches beyond the entries in its HTML.
        source_index = [
            {**{key: row[key] for key in SOURCE_INDEX_FIELDS if row.get(key)}, "url": record_routes[row["id"]]}
            for row in project["sources"]
        ]
        outputs["data/source-index.js"] = "window.GENEALOGY_SOURCE_INDEX=" + _json(source_index) + ";\n"
    outputs["data/records-index.js"] = "window.GENEALOGY_RECORDS_INDEX=" + json.dumps(records_index, ensure_ascii=False, separators=(",", ":")) + ";\n"
    outputs["data/routes.json"] = json.dumps(sorted(pages), indent=2) + "\n"
    if archive_page:
        outputs["data/findings-index.js"] = "window.GENEALOGY_FINDINGS=" + _json(findings_index()) + ";\n"
    if progress_history:
        outputs["data/progress-history.json"] = progress_history
    if base_url:
        outputs["sitemap.xml"] = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
            f"  <url><loc>{xml_escape(base_url + quote(path))}</loc></url>\n" for path in sorted(pages)) + "</urlset>\n"

        outputs["findings.xml"] = atom_feed(
            title=f"{config.name}: latest findings", feed_id=base_url + "findings.html", alternate=base_url + "findings.html",
            self_url=base_url + "findings.xml", author=config.name,
            updated=max((f["recorded_on"] for f in dated), default="1970-01-01"),
            entries=[FeedEntry(id=base_url + record_routes[f["id"]], title=f["conclusion"][:150], link=base_url + record_routes[f["id"]],
                               updated=f["recorded_on"], summary=f["conclusion"] + (f' Limits: {f["limitations"]}' if f.get("limitations") else "")
                               + (" Changed: " + "; ".join(f'{changed_label(c["record_id"])}: {shift(c)}' for c in f["changes"]) + "." if f.get("changes") else ""))
                     for f in dated[:50]])
    # The download sizes, now that the files exist.
    for route in ("sitemap.html", "data.html"):
        pages[route] = re.sub(r"<!--size:([^>]+)-->", lambda m: file_size(len(outputs[m[1]].encode("utf-8"))) if m[1] in outputs else "", pages[route])
    pages["index.html"] = pages["index.html"].replace("<!--home:dna-->", home_dna() if "dna.html" in routes else "")  # once every route is known
    branding = config.raw.get("site", {})
    description = branding.get("description", "A public collection of people, records and research.") if isinstance(branding, dict) else "A public collection of people, records and research."
    person_titles = {url: person_name(pid) for pid, url in people_urls.items()}
    person_ids_by_path = {url: pid for pid, url in people_urls.items()}
    study_titles = {url: studies[sid]["title"] for sid, url in study_urls.items()}
    stamp = shell.build_stamp(project["findings"], studies.values())
    catalogue_views = config.catalogue_views
    # Release the thousands of detail pages as each document is assembled.
    # The atlas and dashboard exports still use the top-level page bodies.
    for path in list(pages):
        content = pages.pop(path) if "/" in path else pages[path]
        prefix = "../" if "/" in path else ""
        view, title = routes[path] if path in routes else ("study", study_titles[path]) if path in study_titles else extra_titles[path] if path in extra_titles else ("person", person_titles[path])
        person_attribute = f' data-person-id="{_text(person_ids_by_path[path])}"' if path in person_ids_by_path else ""
        if path in area_members:
            person_attribute += ' data-study-group="' + Path(path).stem + '"'
        section = "branches" if path in area_members and view == "study" else view
        nav = shell.sidebar_nav(path, prefix, section, routes, catalogue_views)
        # Dossiers need only the menu enhancement. Interactive pages share one
        # data script rather than embedding the whole collection in each page.
        # The paged pages of a large site are plain lists and need no data.
        interactive = "/" not in path and view in {"people", "tree", "timeline", "map", "compare", "connections", "sources", "studies", "findings", "record-map", "advanced-map"}
        family_map = 'data-geography="families"' in content and "data/family-places.js" in reader_files
        family_page = 'data-geography="group"' in content
        data_script = f'<script defer src="{prefix}data/site-data.js"></script>' if interactive or family_map or family_page else ""
        if path == "places.html" and "data/place-records.js" in reader_files:
            data_script += '<script defer src="data/place-records.js"></script>'
        if compact_sources and path == "sources.html":
            data_script += '<script defer src="data/source-index.js"></script>'
        if family_page:
            data_script += (f'<script defer src="{prefix}data/map-families.js"></script>'
                            f'<script defer src="{prefix}assets/family.js"></script>')
        if family_map:
            data_script += (f'<script defer src="{prefix}data/family-places.js"></script>'
                            f'<script defer src="{prefix}assets/geography.js"></script>')
        if path in {"compare.html", "connections.html"}:
            data_script += '<script defer src="data/compare-index.js"></script>'
        if path == "catalogue.html":
            data_script += '<script defer src="assets/catalogue-tree.js"></script><script defer src="assets/catalogue-filters.js"></script>'
            data_script += '<script defer src="assets/catalogue-map.js"></script>'
            if reader.pending or reader.closed:
                data_script += '<script defer src="assets/directory.js"></script>'
        if reading := re.fullmatch(r"(?:references|readings)/(r-[0-9a-f]{64})(?:-[1-9][0-9]*)?\.html", path):
            transcript = f"data/readings/{reading[1]}.js"
            if transcript in reader_files:
                data_script += f'<script defer src="{prefix}{transcript}"></script>'
        if path.startswith(("studies/s-", "people/p-")) and 'class="place-locator study-locator"' in content:
            data_script += f'<script defer src="{prefix}assets/study-map.js"></script>'
        if path == "documents.html" or reading or path.startswith("collections/copies"):
            data_script += f'<script defer src="{prefix}assets/manuscript.js"></script>'
        if reading:
            data_script += f'<script defer src="{prefix}assets/annotations.js"></script>'
        if path == "profile-matches.html" and "data/queue-directory.js" in reader_files:
            data_script += '<script defer src="data/queue-directory.js"></script>'
        if f"data/{view}-directory.js" in reader_files and "/" not in path:
            data_script += f'<script defer src="data/{view}-directory.js"></script><script defer src="assets/directory.js"></script>'
        has_cohorts = path in {"statistics.html", "progress.html", "findings.html"} and bool(cohort_rows)
        if view in {"record-map", "advanced-map", "tree"} or has_cohorts:
            data_script += '<script defer src="assets/family-graph.js"></script>'
        if view == "advanced-map":
            data_script += '<script defer src="data/map-families.js"></script><script defer src="assets/map-table.js"></script>'
        if view == "record-map":
            data_script += '<script defer src="assets/street-map.js"></script><script defer src="assets/record-map.js"></script>'
        if view in {"record-map", "advanced-map"}:
            data_script += ('<script defer src="data/record-places.js"></script><script defer src="assets/map-navigation.js"></script>'
                            '<script defer src="assets/geography.js"></script>')
        if has_cohorts:
            data_script += '<script defer src="data/cohorts.js"></script>'
            if path == "statistics.html":
                data_script += '<script defer src="assets/statistics.js"></script>'
            else:
                data_script += '<script defer src="assets/coverage-history.js"></script>'
            data_script += '<script defer src="assets/cohorts.js"></script>'
        if path == "records.html":
            data_script += '<script defer src="data/record-facets.js"></script>'
        if "data-references=" in content:
            data_script += (f'<link rel="preload" as="script" href="{prefix}data/references-directory.js">'
                            f'<script defer src="{prefix}assets/references.js"></script>')
        narratives = {"ydna.html", "paternal-evidence.html"}
        timelines = {"paternal-timeline.html", "paternal-lineage.html"}
        branch_views = {"tree.html", "branch-comparison.html", "dna.html", *timelines, *narratives}
        if (path in branch_views or path == "advanced-map.html") and dna_branches:
            data_script += '<script defer src="data/branch-model.js"></script>'
        if path in timelines:
            data_script += '<script defer src="data/paternal.js"></script><script defer src="assets/branch-timeline.js"></script>'
        elif path in branch_views:
            data_script += '<script defer src="assets/branches.js"></script>'
        if path in narratives:
            data_script += '<script defer src="data/paternal.js"></script><script defer src="assets/reported-distances.js"></script><script defer src="assets/paternal.js"></script>'
        payload = {"site": {"root": prefix}}
        corrections_link = f' · <a href="{prefix}corrections.html">Corrections</a>' if "corrections.html" in routes else ""
        canonical = f'<link rel="canonical" href="{_text(base_url + quote(path))}">' if base_url else ""
        outputs[path] = f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="{_text(description)}"><title>{_text(title)} — {_text(config.name)}</title>{canonical}<link rel="icon" href="{prefix}assets/favicon.svg"><meta name="theme-color" content="#193f33"><link rel="stylesheet" href="{prefix}assets/site.css"><link rel="stylesheet" href="{prefix}assets/reader.css"><script defer src="{prefix}data/navigation.js"></script><script defer src="{prefix}assets/reader.js"></script>{data_script}<script defer src="{prefix}assets/site.js"></script></head><body data-view="{view}"{person_attribute}><a class="skip-link" href="#main-content">Skip to content</a><div class="site-shell"><aside class="site-sidebar" id="site-sidebar">{shell.brand(prefix, *config.brand, short=bool((config.raw.get("site") or {}).get("brand_name")))}<nav aria-label="Main navigation">{nav}</nav></aside><div class="site-content"><header class="site-header"><button id="menu-toggle" aria-controls="site-sidebar" aria-expanded="false">Menu</button>{shell.breadcrumb(path, prefix, section, title, routes)}{stamp}{search_form(prefix)}</header><main id="main-content">{content}</main><footer class="site-footer"><p>Public research edition · <a href="{prefix}sitemap.html">Site index and downloads</a> · <a href="{prefix}evidence.html">Reading the evidence</a> · <a href="{prefix}privacy.html">Privacy</a>{corrections_link}</p><p>Missing information is unknown; confidence and status remain attached to recorded claims.</p></footer></div></div><script type="application/json" id="site-data">{_json(payload)}</script></body></html>'
    # The atlas draws only on the tree page, and before site.js, which offers it as the first tree view.
    outputs["tree.html"] = outputs["tree.html"].replace('<script defer src="assets/site.js"></script>', '<script defer src="assets/atlas-research.js"></script><script defer src="assets/atlas.js"></script><script defer src="assets/site.js"></script>', 1)
    # A moved page is a stub, not a route: it stays out of routes.json and the
    # sitemap, and asks search engines to index the current page instead.
    for old, new in moved.items():
        target = _text(new.split("/")[1])
        canonical = f'<link rel="canonical" href="{_text(base_url + quote(new))}">' if base_url else ""
        outputs[old] = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                        f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={target}"><title>Page moved — {_text(config.name)}</title>{canonical}'
                        '<link rel="icon" href="../assets/favicon.svg"><link rel="stylesheet" href="../assets/site.css"></head><body><main id="main-content">'
                        f'<h1>This person\'s page has moved</h1><p>Their page is now <a href="{target}">{_text(person_titles[new])}</a>. Please update any link or bookmark.</p></main></body></html>')
    if moved:
        outputs["data/redirects.json"] = json.dumps(dict(sorted(moved.items())), indent=2) + "\n"
    if moved and base_url:
        # Hosts that read this file answer the old address with a real 301
        # (Netlify only with "301!", as the stub exists; see deployment.md).
        root = urlsplit(base_url).path
        outputs["_redirects"] = "".join(f"{root}{old} {root}{new} 301\n" for old, new in sorted(moved.items()))
    outputs["assets/crest.svg"] = shell.CREST_ASSET
    asset_root = Path(__file__).with_name("web")
    for filename in ASSETS:
        asset = asset_root / filename
        if asset.is_file():
            outputs["assets/" + filename] = asset.read_text(encoding="utf-8")
        else:
            raise FileNotFoundError(f"website asset missing: {asset}")
    if people:
        portable.publish_atlas(outputs, pages["tree.html"], config.name, standalone=reader.atlas_path if directory_urls else None)
    if directory_urls:
        if not (config.profile_bookmarks or config.tree_bookmarks) or (directory / "people").is_symlink():
            profile_bookmarks = None
        elif profile_bookmarks and (directory / "people").is_dir():
            # A direct rebuild can share an output folder with hand-written
            # profiles. A database build starts in an empty staging area.
            profile_bookmarks = {
                path: pid for path, pid in profile_bookmarks.items()
                if web_routes.profile_bookmark(path)
                and not (directory / path).is_symlink()
                and (not (directory / path).exists() or web_routes.generated_bookmark(directory / path))
            }
        web_routes.directory_routes(outputs, {**routes, **extra_titles}, base_url, source_sections, reader,
                                    reserved=reserved, profile_bookmarks=profile_bookmarks)
        public_index.discover(outputs, reader, cohort_rows, finding_subjects, base_url, build_date,
                              edges=cohort_edges, descendants=descendants)
    # Validate every destination before writing anything, including symlink escapes.
    destinations = {name: exports.safe_output_path(directory, name) for name in outputs}
    manifest_path = exports.safe_output_path(directory, MANIFEST)
    previous: list[str] = []
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            previous = loaded if isinstance(loaded, list) else []
        except (ValueError, OSError):
            previous = []
    stale = []
    for name in previous:
        if not isinstance(name, str) or name in outputs:
            continue
        if _owned(name):
            stale.append(exports.safe_output_path(directory, name))
        elif (web_routes.profile_bookmark(name) and not (directory / "people").is_symlink()
              and web_routes.generated_bookmark(directory / name)):
            stale.append(exports.safe_output_path(directory, name))
    for parent in dict.fromkeys(path.parent for path in destinations.values()):
        parent.mkdir(parents=True, exist_ok=True)
    for name, destination in destinations.items():
        destination.write_text(outputs[name], encoding="utf-8", newline="")
    for destination in stale:
        if destination.is_file():
            destination.unlink()
    manifest_path.write_text(json.dumps(sorted(outputs), indent=2) + "\n", encoding="utf-8")
    return destinations

<div align="center">

<img src="docs/images/banner.svg" alt="Genealogy Research Workbench — your tree, your sources, your own site" width="100%">

**Your family tree, the evidence behind it, and a website of your own.**

[![CI](https://github.com/glasgowm148/genealogy-research-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/glasgowm148/genealogy-research-workbench/actions/workflows/ci.yml) · [Releases](https://github.com/glasgowm148/genealogy-research-workbench/releases) · [MIT](LICENSE)

**[Explore the fictional Alderwick family](https://glasgowm148.github.io/genealogy-research-workbench/)** · [Get started](#get-started) · [Your first site](docs/first-site.md) · [Take a look](#what-you-can-build) · [Import formats](docs/imports.md) · [Privacy](docs/privacy.md) · [Developer guide](docs/development.md)

</div>

Genealogy Research Workbench turns a GEDCOM or WikiTree OneTree export into a searchable family-history website, with a workspace for developing the research behind the tree. It grew out of the [Glasgow One Name Study](https://glasgow.phenotype.dev/) and is reusable for your own family, surname or historical research project.

- **Explore your tree:** searchable people, linked households, family dossiers, interactive trees, branches, timelines and places.
- **Show your reasoning:** connect sources and citations to claims, competing hypotheses, open questions, written studies and dated findings. Keep imported assertions distinct from assessed conclusions.
- **Keep control:** work locally, review what becomes public, and host the generated static site wherever you choose.

### A companion to WikiTree

OneTree imports retain WikiTree identifiers, so your local research stays connected to the profiles it concerns. Use the workbench to investigate questions and prepare sourced updates to make manually on WikiTree. You can also link a published research study from a WikiTree profile. The toolkit does not automatically synchronize with or write back to WikiTree.

Imports and builds run on your computer with **no runtime dependencies or network requests**. Research is kept in one SQLite database per project (Python's standard library), with every change recorded: who made it, with which tool, and why. The output is ordinary HTML, CSS, JavaScript and data files; publishing is your choice.

## What you can build

Run `make demo` from a checkout, then open `output/alderwick-parity/index.html`. Search for `Iona Harrow`, follow the evidence for the proposed father and read the published payment entry. The [reader guide](docs/parity.md) maps the Glasgow site’s sections to the workbench and explains which features depend on extra research.

[Download Alderwick for offline use (ZIP)](https://github.com/glasgowm148/genealogy-research-workbench/releases/download/v0.11.0/alderwick.zip). Extract the whole ZIP and open `alderwick/index.html`. Keep its subfolders together so searches, source images and links work. To build your own copy from this checkout, run `PYTHONPATH=src python tools/build_demo.py --archive output/alderwick.zip`.

![Alderwick Family Study home page with a searchable tree, a radial diagram and a featured biography](docs/images/overview.webp)

| Find a person | Read a dossier |
| --- | --- |
| ![People catalogue with name fields, filters and a year range](docs/images/people.webp) | ![Iona Harrow’s biography with an illustrated newspaper notice and a proposed father](docs/images/dossier.webp) |
| Search names, relatives and places. Use **Group by** to compare branches or **Show profiles & updates** to see identifiers and proposed changes. | Read the reasoning behind Iona’s proposed parentage, open the source notebook and inspect the notice. |
| ![Hourglass family tree centred on Elara Cairn](docs/images/tree.webp) | ![Research notebook showing current questions, hypotheses and next steps](docs/images/research.webp) |
| Trace ancestors and descendants, switch to the family sun or explore the whole tree. | See which question is still open, what could answer it and what earlier searches found. |

<details>
<summary><b>Explore studies, findings, records, evidence, places and statistics</b></summary>

| Explore the research | Check the evidence |
| --- | --- |
| ![The Harrows of Thimble Cross, a county study with a locator map](docs/images/study.webp) | ![Latest findings with research progress and changes by date](docs/images/findings.webp) |
| Read the county study and locate the families on a map. | Track how a new finding changes an assessment, then compare earlier and later conclusions. |
| ![Cited records, uncited catalogue entries and record filters](docs/images/records.webp) | ![Reading guide to the evidence grades and confidence labels](docs/images/evidence.webp) |
| Filter cited records by type, place, year and evidence. Browse catalogue entries awaiting a citation separately. | Check what a badge means and how much weight to give a source. |
| ![Study areas shown on a map with the selected family group](docs/images/branches.webp) | ![Research places with name, region, year and record filters](docs/images/places.webp) |
| Select a region and follow its branches into individual families. | Look up a place and find the records, people and events associated with it. |
| ![Statistics with a world map, birth dates and family coverage](docs/images/statistics.webp) | ![About the data with coverage counts and a guide to what each page counts](docs/images/about-data.webp) |
| Explore births by century, family coverage and geographic patterns. | Check what each count includes and where the evidence runs out. |

</details>

These 1440 × 1000 screenshots show the [fictional Alderwick demo](examples/demo/README.md) on 28 December 2026. The browser checks capture all 15 images in one session. Search, maps and tree views work locally. The static reading pages also work with JavaScript disabled.

### What a site contains

Press **/** or **Ctrl/⌘ K** to search the site. Use the arrow keys to browse starting points or matches. **All** keeps places, records and research visible even when a surname matches hundreds of people. Choose a category to page through its results. Searching a former public ID opens the current profile and its family evidence.

On a biography, open **Life and records → Explore the dated records**. **Record detail** shows the document date separately from the event date. Open the original record page or follow **Source register** back to the numbered citation.

In the family atlas, open a saved link or use the browser’s Back button to restore the person, filters and view together. In a source notebook, **Clear notebook search** keeps your material filters and sort order. On the records map, press **Escape** in an open place to return to the map.

| Area | Pages |
| --- | --- |
| People | People search, statistics, dossiers, saved searches, pending tree updates, the research queue, notables, early records and optional duplicate review |
| Families & places | Surname and family groups, regional studies and an A–Z index of places |
| Family tree | Atlas, whole tree, family, branches, hourglass, sun, lanes, timeline, readable lists and maps of records and journeys. Country and year filters follow you between maps. |
| DNA | Choose a branch to read direct and downstream placements, linked studies and their limitations. Explore comparisons, the paternal timeline and research priorities when supplied. |
| Records & sources | Cited and uncited records, source collections, transcriptions, evidence assessments, approved copies and archive enquiries |
| Research | Open questions, connection paths, side-by-side comparisons, study collections, subjects, hypotheses, parent candidates, profile matching and review drafts |
| Latest findings | Browse findings by study or place, including places where the people concerned appear in public records. Track progress by birth date and evidence threshold. Same-day additions appear newest first on the home page, profiles, feed and DNA documentary register. |
| About | A reading guide, evidence notes, coverage, downloads with checksums, project status, dated release notes, research history, privacy and ways to contribute research |

**Download a profile** to see the published aliases, occupations, locations, dates and family assessments as JSON. Each provider with one unambiguous public WikiTree or FamilySearch ID has a direct profile link. When a single published assessment identifies a birth or death record, the profile and catalogue use its date and place together. The profile links to the assessment and keeps competing accounts visible. For a smaller file, download the immediate family network. Both downloads distinguish directly recorded siblings from people linked through a shared parent.

**Illustrate a biography** on the Notables page with a [supported portrait claim](docs/deployment.md#illustrated-biographies). Cite the approved image and include a caption and credit. Readers can open the image or follow **Image source** to the record.

**Download source material** from Published copies and readings. One JSON file pairs each reference with the original transcription, quotation or summary and its evidence assessments. A second index lists every reading attached to the same scan. When the queue includes new profile drafts, you can also download their sources and duplicate checks.

**Prepare a new profile** by opening **Held & pending research** under **People**. In Alderwick, choose Iona Harrow’s proposed profile and open **Complete sourced profile draft**. Review her recorded name and dates, then copy or download the WikiTree draft. Check again for an existing profile before making any edits on WikiTree.

## Get started

You need **Python 3.11 or later** and Git. No database server, account or API key is required: the research database is an ordinary SQLite file that Python already supports. Install the toolkit from GitHub:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install genealogy-research-workbench
```

To try unreleased changes, install from GitHub instead: `python -m pip install "git+https://github.com/glasgowm148/genealogy-research-workbench@main"`.

On Windows, activate with `.venv\Scripts\activate` instead. To work on the toolkit itself, or to run the fictional demo, clone this repository and see [installation](docs/development.md#install-and-test). New here? [Your first site](docs/first-site.md) walks through every step.

### Choose a file in your browser

```sh
genealogy --project my-workspace serve
```

Open the printed **http://127.0.0.1:8000/** URL. Choose your `.ged`, `.gedcom`, GEDCOM 7 `.gdz` or OneTree `.json` file, enter a public project title, and create a preview. The file is sent only to the local server on your computer.

![The local GEDCOM and OneTree upload screen](docs/images/upload.webp)

Publication controls are explicit: permit reviewed basic deceased-person facts, and optionally reviewed source bibliography and citation locators. Living, unknown-status, explicitly private, restricted, and licensed material stays protected. Imported notes, quotations, and transcriptions are retained privately. See [the exact publication rules](docs/privacy.md).

The upload screen saves each import as its own project under `my-workspace/private/previews/`. Its preview link works while that server runs. Keep the saved project to continue researching or build its `dist/` folder for hosting. This command is a local desktop tool, not a public upload service.

<details>
<summary>See the import report for the 42-person fictional GEDCOM</summary>

![Local import result with a preview link, the project location and a summary of imported records](docs/images/upload-result.webp)

</details>

### Or use the command line

```sh
genealogy init my-family --name "Our family history"
genealogy --project my-family import /path/to/family.ged \
  --publish-deceased --publish-reviewed-sources
genealogy --project my-family validate
genealogy --project my-family build
python -m http.server 8000 --bind 127.0.0.1 --directory my-family/dist
```

Open [localhost:8000](http://localhost:8000/). For OneTree, use the same command with a JSON export:

```sh
genealogy --project my-family import /path/to/one-tree.json --publish-deceased
```

Got a newer export of the same tree? `import FILE --update` refreshes the imported records and keeps everything you added: findings, questions, sources, notes and assessments. People are matched across exports by their durable identifiers (WikiTree ids, GEDCOM UIDs), and values that changed are listed for review rather than overwritten silently. Nothing is deleted, so there is no "replace" mode. An identical import with the same review options does nothing. Omitting publication options keeps the imported records private, so the public site can be empty. Your original file is kept privately, by hash, and never modified.

| Supported input | Details |
| --- | --- |
| GEDCOM 5.5, 5.5.1 and 7 (`.ged`, `.gedcom`) | Declared UTF-8, UTF-16, ANSI, ANSEL, ASCII and Mac encodings; names with surname parts; about 40 event types; parent roles (step, adopted, foster); identifiers; sources with author, publication and repository; citations with locators; supplied coordinates |
| GEDCOM 7 archive (`.gdz`) | The GEDCOM inside is imported as above; media files stay in the private copy and are not published |
| WikiTree OneTree JSON (`.json`) | Profiles, parents, spouses and marriages; WikiTree `1850-00-00` dates with guess/before/after qualifiers; the tree's own parent marks; privacy levels |

Everything the importer does not interpret is counted in the import report and kept in the private original. See [import formats](docs/imports.md).

### Try it before importing your family

[Open the research notebook](https://glasgowm148.github.io/genealogy-research-workbench/research.html). A register and a letter point to different households. Follow the links to the [findings](https://glasgowm148.github.io/genealogy-research-workbench/findings.html) and [sources](https://glasgowm148.github.io/genealogy-research-workbench/sources.html) to see why the question is still open.

From a checkout, run `make demo` for the extended **46-person** study. On a phone, open **Family tree**, search for Iona Harrow and choose **Read the household**. Follow a relative’s profile or choose **Trace a connection**. Select a family heading to open its full page. **Sort & download** changes the order or saves the current selection as JSON.

The [sample project instructions](examples/demo/README.md) also walk through the original **42-person** case, its four generations and three fictional DNA branches. Try the [matching GEDCOM and OneTree files](examples/demo/input/) to see what an import brings in. Both builds work on temporary copies.

## What comes from your export—and what you add

| From a GEDCOM or OneTree export | With additional research |
| --- | --- |
| People, recorded names, supported event fields, and family links | Evidence-based identity and relationship assessments, each with its reason and limits |
| Find a person, dossiers, interactive tree views, branch cards, surname groups and statistics | Written studies, a dated findings log with what each finding changed, and a research log of searches made |
| Timelines, place cards and pages; maps when coordinates are supplied | Reviewed coordinates with their precision, the regions you file places under, and archive research |
| Comparison and shortest recorded connection paths, with an evidence threshold | Resolution of namesakes and competing hypotheses, with the points for and against |
| GEDCOM bibliography and citation locators after explicit review | Record quality, abstracts, source transcriptions and record-by-record analysis |
| Step/adoptive roles and the tree's own uncertainty marks, shown as such | Assessed confidence for each relationship, in your own grades if you define them |
| Public JSON, CSV, GeoJSON and a filtered GEDCOM download; a change log and progress history | Open questions with what would answer them and the next record to check; corrections from readers |

An export supplies recorded tree assertions. It cannot manufacture missing sources, prove parentage, recover photographs, or infer DNA results. OneTree biography text is retained privately; arbitrary WikiTree markup is not converted into independently verified citations. [Supported formats and limitations](docs/imports.md) describe exactly what is imported.

The reusable package includes the research model, adapters, local upload workflow and general website. The Glasgow study’s historical research, surname rules, private records, custom editorial pages and DNA studies remain in that project.

Directory builds preserve the compact layout at `catalogue/` and the research edition at `assets/research/atlas-standalone.html`. Catalogue bookmarks open with your project's default filters unless the link specifies a search. Clearing the filters and reloading keeps the complete list visible.

If your project already publishes an original atlas through exact-file approvals, its bookmarks still open those approved files. The **Data** page links to the offline atlas built from your current public tree. A conflict with a primary page such as the catalogue stops the build and leaves the last successful site in place.

For a portable edition of an existing site, set `approved_files = "documents"` under `[site]` in `genealogy.toml`. The reader copies approved images, PDFs and plain text and supplies its own pages, scripts, data and shortcuts. The private build report lists the files left out. See [publishing approved files](docs/deployment.md#publishing-approved-files).

To show both surnames as in **Ada (Fable) Vale**, set `name_style = "birth-and-married"` under `[site]`. A person needs a recorded birth name and a single married name with the same given names. Both original spellings remain searchable.

Birth and death entries can show a place as it was written even when its modern location is unknown. The map uses only supplied coordinates.

To open the catalogue with a saved search, set `default_view` under `[catalogue]` to one of your [saved view labels](docs/deployment.md). An explicit search in a link takes precedence. Readers can clear the filters to see everyone.

## Continue the research

Research lives in one SQLite database per project (`private/research.sqlite`). Every command below writes through the same audited services; nothing edits JSON files.

You can catalogue a record before citing it. Search for `ferry` in the [Alderwick example](examples/demo/README.md) and follow the result to its entry in **Uncited records**. The record and source searches include public titles, locators, recorded places and dates. A place can be searchable before anyone has identified it on a map. Adding a citation replaces the uncited listing. The public catalogue excludes private copies, protected people and unreviewed notes.

```sh
genealogy --project my-family source add "Parish register of St Ann" --repository "County Record Office"
genealogy --project my-family record add baptism --title "Baptism of Ada, 1801" --source SOURCE-ID --date "3 May 1801"
genealogy --project my-family citation add --source SOURCE-ID --record RECORD-ID --locator "folio 12"
genealogy --project my-family mention add RECORD-ID "Ada" --role child
genealogy --project my-family identify MENTION-ID PERSON-ID --status possible     # candidates can compete
genealogy --project my-family relationship add CHILD-ID father FATHER-ID
genealogy --project my-family assess CLAIM-ID --status probable --estimate 70 --reasoning "Baptism names him."
genealogy --project my-family assess CLAIM-ID --expected-revision 1 --status proved   # later revisions keep history
genealogy --project my-family history CLAIM-ID
genealogy --project my-family question add "Who were Ada's parents?" --about PERSON-ID
genealogy --project my-family search add s-1 "St Ann burials 1820-1840" --result "nothing found" --for PERSON-ID
genealogy --project my-family review list          # conclusions whose premises changed
genealogy --project my-family publication          # what the public site includes and omits
genealogy --project my-family gedcom export family.ged --version 7.0     # or 5.5.1; with a loss report
genealogy --project my-family native export private/exports/full.json   # complete, versioned, private
genealogy --project my-family backup create
genealogy backup restore private/backups/<stamp> ~/restored-family
```

Changing an existing record or assessment needs the revision you read (`--expected-revision N`); if someone changed it since, the command refuses and shows the current version, so two people can't silently overwrite each other. Anything an import couldn't interpret, or two exports disagree on, is kept as an item for review: `genealogy legacy list` shows them and `genealogy legacy resolve ID --resolution "why" --expected-revision N` records the decision. Items are never deleted.

Any command that takes an id also accepts `SYSTEM:VALUE`, such as `wikitree:Ada-12`. Bulk or agent-written changes go through a reviewable [proposal](docs/database.md#writing-safely) that is re-checked against the current revisions before it is applied. [The research database](docs/database.md) explains the model; [backup and upgrades](docs/backup.md) covers restoration, upgrades and moving an earlier JSON-case project in with `genealogy upgrade`.

## A portable project

```text
my-family/
├── genealogy.toml          Project name, privacy, storage, views and presentation settings (yours)
├── genealogy.local.toml    Optional machine-specific file locations (keep out of version control)
├── private/research.sqlite The one authoritative research database (private)
├── private/assets/         Original imports, captures and prose, by content hash (private)
├── private/backups/        Verified backups (private)
├── private/exports/        Native exports and build reports (private)
└── dist/                   Generated, privacy-filtered website and downloads
```

Generated site links are relative, so the site works under a subdirectory and can be hosted on an ordinary static server. It needs no external scripts, maps, fonts or analytics.

The pages and downloads use the same privacy-filtered snapshot. For large collections, the builder compresses intermediate pages in memory and indexes family links and events before writing the GEDCOM. You still get ordinary files. Before replacing the previous build, the workbench checks the new site for withheld material, including the HTML inside the compressed atlas download. It leaves folders created by other tools alone.

Moving an existing site? After reviewing the registered profile addresses, set `profile_bookmarks = true` under `[site]` to keep links to public people working. Try [Iona’s former address](https://glasgowm148.github.io/genealogy-research-workbench/people/iona-harrow.html#family-heading) in the fictional demo. If the old site used current tree IDs as filenames, `tree_bookmarks = true` can also create those links. See [routes and hosting](docs/deployment.md#routes-and-hosting) for the publishing rules.

For a list of published people, use `dist/data/people-index.json`. Each entry points to the profile page, its JSON dossier and the family network through `html_url`, `json_url` and `network_url`. The `people/` directory also contains lookup pages and indexes.

When several records describe a birth or death, the catalogue and dossier take the date and place from the same event. They use chronological order, with undated entries last. This display choice leaves the evidence unchanged. Check the dossier’s `events`, `warnings` and `record_comparisons` for other accounts.

Use `dist/data/manifest.json` to discover available downloads. The research queue is included when the project has public work awaiting review. Reader previews stop at word boundaries to keep identifiers intact. A match for a withheld name, identifier or file still stops publication and leaves the previous site in place.

## Documentation and development

From a checkout, run `python tools/check_profiles.py output/alderwick-parity` after `make demo`, or replace the path with your own built site. It checks each profile against its HTML page, JSON dossier and immediate family download. After a merge, it also checks that each former address leads to the right person. The report contains counts only.

The [reader comparison](docs/parity.md) covers 102 Glasgow page groups and 46 downloads. Automated checks flag changes to Glasgow’s tracked routes, styles, scripts and page builders. The browser suite compares Alderwick’s navigation, title alignment, column widths, typography, introductions and comparable section headings at desktop and phone widths. Each full run saves 204 views in the `alderwick-layout` artifact. The [developer guide](docs/development.md#comparing-two-built-readers) explains how to compare two local builds by shared public identifiers without putting names or record paths in the results.

| Guide | Contents |
| --- | --- |
| [Your first site](docs/first-site.md) | Export → import → review → research → update → publish, step by step |
| [Import formats](docs/imports.md) | GEDCOM subset, OneTree shapes, warnings, encoding, and limitations |
| [Privacy and publication](docs/privacy.md) | Review options, withheld content, private bundles, and local uploads |
| [The research database](docs/database.md) | What is authoritative, the model, safe writing, publication, builds and every command |
| [Backup, restore and upgrades](docs/backup.md) | Backups, native exports, schema upgrades and moving JSON cases into the database |
| [GEDCOM](docs/gedcom.md) | GEDCOM 7 / 5.5.1 import and export mappings, the extension and the loss report |
| [Research recipes](docs/research.md) | Citations, confidence, studies, place precision and public review |
| [Glasgow reader comparison](docs/parity.md) | Page-by-page feature map, examples and project-specific research |
| [Build and deployment](docs/deployment.md) | Branding, generated routes, static hosting, and rebuilds |
| [Developer guide](docs/development.md) | Tests, package builds, adapters, and release checklist |
| [Changelog](CHANGELOG.md) | Changes in the reusable package |

To make the site read as your project's, set the surname, the online tree you work from, spelling variants, your own confidence grades, a contact address for corrections and a base address for feeds in `genealogy.toml`; [build and deployment](docs/deployment.md) lists every setting.

```sh
python -m pip install -e '.[dev]'
make check
python -m build
```

To run the interactive tests skipped by `make check`, install `.[browser]`, run `python -m playwright install chromium`, then `make browser-check`. The [developer guide](docs/development.md) explains how to compare a local public site with the fictional demo at desktop and phone widths and review the screenshots side by side. Keep comparison files outside the public site.

Install `.[browser,docs]` to refresh the fictional demo images with `python tools/readme_screenshots.py`. Add `--readme` to the browser test runner to capture the gallery in the same browser session.

Licensed under [MIT](LICENSE). The software license does not grant rights to records, photographs, or other material you import.

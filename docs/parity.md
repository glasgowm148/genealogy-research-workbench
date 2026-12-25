# Glasgow reader and workbench feature map

The [Glasgow Surname Project](https://glasgow.phenotype.dev/) is the reference for the workbench reader. This comparison uses the Glasgow site and its builders at revision `5244d4681544` on 25 December 2026. Glasgow’s people, research, site credentials and record copies stay in that project.

Run `make demo` from a checkout to build and check a [fictional example](../examples/demo/README.md). Open `output/alderwick-parity/index.html` to explore it. No account or remote service is needed.

## Where to find each feature

The first column uses the reference site's paths. The second names the portable documents in a workbench build. The build writes a machine-readable list of its working directory shortcuts to `data/entry-points.json`. An optional destination has no shortcut until that page is built.

| Glasgow section | Workbench pages | What readers can do |
| --- | --- | --- |
| Home, search and saved items | `index.html` and the shared header | Start with people, families by place or records. Use the sidebar or phone menu, follow a breadcrumb, search by public ID, spelling or title, and bookmark people and pages. Select two saved people to compare or export the notebook. |
| `/catalogue/`, `/people/` | `catalogue.html`, `people/p-*.html` | Search names, relatives, dates, places, sources, evidence, tree marks and pending updates. Save preset searches in the project configuration. Follow relatives, open source readings and download a dossier as JSON. |
| `/early-records/`, `/notables/` | `early-records.html`, `notables.html` | Explore dated mentions, biographies and recorded distinctions. Project authors supply these facts. |
| `/branches/`, `/branches/browse/` | `branches.html`, `family-groups.html`, `branches/g-*.html` | Find a family by place, member or surname. Follow connected groups, study links and the regional locator. |
| `/onetree/` | `tree.html`, `family-list.html` | Move between the atlas, whole tree, family, branches, hourglass, family sun, lanes and timeline. Inspect an individual, change the year and region, save profiles and export the tree. Optional branch markers use published placements. |
| `/compare/`, `/connections/` | `compare.html`, `connections.html` | Compare two dossiers or trace a shortest recorded relationship path at a selected evidence threshold. |
| `/places/`, `/map/`, `/map/advanced.html` | `places.html`, `places/pl-*.html`, `map.html`, `advanced-map.html` | Search places by surname and year, inspect events and source associations, group records, compare two lines and their descendants, and filter by relatives, study, date, branch or generation. Inspect unlocated and undated material. Download the full filtered table as CSV or the matching records as JSON. |
| `/statistics/`, `/onetree/progress/` | `statistics.html`, `progress.html` | Explore names, periods, regions and sex as recorded. Follow a bar to the underlying people. Compare the connected groups at different grades and inspect missing or uncertain parents. |
| `/records/`, `/events/` | `records.html`, `events.html`, `timeline.html`, `references/r-*.html` | Search life events and record mentions. Each citation has its own address with the locator, record date and place, reading, connected people, supporting and contrary evidence and stated limitations. |
| `/sources/`, `/sources/browse/` | `sources.html`, `collections.html`, source-type sections | Browse by record type and repository, open the original source when a URL is available and search the corresponding records. Site-specific category names follow each project's source types. |
| `/records/source-copies/`, `/research/transcriptions/` | `source-copies.html`, `transcriptions.html`, optional `documents.html` | Prepare an archive enquiry list, read approved text and preview or open approved documents. A copy links to its citation only through a public source-copy association. |
| `/research/`, `/free-space/` | `research.html`, `studies.html`, `library.html`, `subjects.html` | Read questions, hypotheses, studies, group comparisons and completed searches. Follow subjects in either direction. A reported negative search remains visible. |
| `/candidate-matches/`, `/research/profile-matches/` | `candidate-matches.html`, `profile-matches.html`, optional `duplicates.html` | Filter recorded parent candidates by role, assessment, supplied estimate, year or region. Check missing and shared public identifiers. Enable duplicate suggestions in the project settings. |
| `/research/queue/`, `/research/review/`, `/research/relationship-audit/` | `queue.html`, `review.html`, `relationship-audit.html` | Find pending work, inspect changes in public findings, and stage a sourced decision in the browser for JSON export. The researcher reviews it before any database or external change. |
| `/latest-findings/`, `/latest-findings/studies/`, `/latest-findings/places/`, `/changes/` | `findings.html`, `findings-by-study.html`, `findings-by-place.html`, `changes.html`, conditional `findings.xml` | Browse every study and place with findings. Read dated discoveries, inspect daily changes and research priorities, compare coverage, and subscribe to the Atom feed when a base URL is configured. |
| `/dna/`, `/ydna/`, `/timeline/` | `dna.html`, `dna/*.html`, `branch-comparison.html`, `paternal-timeline.html`, `branch-priorities.html` | Search a published branch model, inspect placed documentary lines, compare two placements and their nearest shared branch, and export CSV. With no published DNA tree, `/timeline/` goes to ordinary life events. |
| `/explore/`, `/evidence/`, `/coverage/`, `/status/` | `explore.html`, `evidence.html`, `about-data.html`, `status.html` | Find a starting point, interpret grades and check which people, records and assessments contribute to the public counts. |
| `/about/`, `/resources/`, `/privacy/`, `/feedback/` | `about.html`, `resources.html`, `privacy.html`, optional `corrections.html` | Learn about the project, follow configured resources and prepare a correction with a source and page address. The form copies text for the reader to send. |
| `/data/`, `/sitemap/` | `data.html`, `sitemap.html`, conditional `sitemap.xml` | Search the site index. Download public JSON, CSV, GEDCOM, GeoJSON, smaller collection files and individual dossiers. Verify the exports against `data/manifest.json` and check `health.json`. |

## Reading the results

- The family graph counts each reachable descendant once, even when recorded links overlap. The potential gain from confirming a link between two groups is the product of their sizes. A link inside one group adds no connected pairs. This ranks the effect of a proposed link on the graph. It cannot establish parentage.
- On the advanced map, all person filters apply to one participant. For example, to find people named Ada with a partner named Bram, enter Ada as the given name and Bram as the partner. Group rows by individual to export one line per matching person, including results beyond the first page.
- A map line joins supplied coordinates for records selected in the view. It does not establish the actual route travelled. The event date, a record’s own date and the date a researcher accessed it can differ.
- A project can supply a relationship estimate. A missing estimate stays missing. A recorded research status and a standard confidence grade are separate fields.
- Search and bookmarks use public identifiers. With JavaScript disabled, the catalogue, lists, record readings, sources and evidence remain readable. Browser storage is scoped to the site. On shared computers, export and remove any local notes before leaving.
- All published data come through the [public database projection](database.md). File publication also requires an active exact-file approval matching the current bytes. An archive enquiry means no public copy is linked here. It says nothing about private holdings.

## Boundaries of the comparison

The workbench reuses the reader workflows. It does not reproduce the Glasgow collection, historical gazetteer, handwritten branch histories, surname-specific inference rules, provider identifiers or prior publication history. An import alone cannot generate these. General maps use supplied coordinates and local map assets. Person and citation paths use stable project IDs rather than Glasgow-specific profile addresses.

Genetic features use the published branch model and documentary placements only. They do not process raw tests, calculate STR distances, infer new SNPs, disclose kit identities or run laboratory comparisons. Provider editing, WikiTree markup and publication approvals remain separate from the public reader. The local review export never publishes a decision. Styling follows the reference layout. A pixel-for-pixel match across devices has not been verified.

## Verification

Run `make check` in the development environment. The Python suite checks route and anchor integrity, public data, reproducibility, large pages and file approvals. With Node.js installed it also compares the two search implementations and checks family graph calculations against independent traversal. `make demo` validates every internal reference in the generated fictional site. See [development](development.md) for optional real-browser tests and [deployment](deployment.md) for publishing instructions.

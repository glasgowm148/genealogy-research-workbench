# Glasgow reader and workbench feature map

The [Glasgow Surname Project](https://glasgow.phenotype.dev/) is the reference for the workbench reader. The desktop and phone reference views were captured on 27 December 2026. On 29 December we reviewed the local dossier builder through revision `bc9f5cdff70b` and verified the published reader code at `69835865d346`. The workbench keeps a current profile’s assessed relationships when readers follow a former public ID. A shared name alone never transfers a parent assessment. Glasgow’s people, research, site credentials and record copies stay in that project.

Run `make demo` from a checkout to build and check a [fictional example](../examples/demo/README.md). Open `output/alderwick-parity/index.html` to explore it. No account or remote service is needed.

## Where to find each feature

The first column uses the reference site's paths. The second names the portable documents in a workbench build. The build writes a machine-readable list of its working directory shortcuts to `data/entry-points.json`. An optional destination has no shortcut until that page is built.

| Glasgow section | Workbench pages | What readers can do |
| --- | --- | --- |
| Home, search and saved items | `index.html` and the shared header | Start with people, families by place or records. Use the sidebar or phone menu, follow a breadcrumb, search by public ID, spelling or title, and bookmark people and pages. Select two saved people to compare or export the notebook. |
| `/catalogue/`, `/people/` | `catalogue.html?edition=directory`, `catalogue.html`, `people/p-*.html` | Search names, relatives, dates, places, sources, evidence, tree marks and pending updates. Save preset searches in the project configuration. Follow relatives, browse the numbered source register and read source notebooks. Register entries can open a public copy or transcription, the claim and its evidence, or the event it documents. Inspect original notes and download a profile or family network as JSON. |
| `/early-records/`, `/notables/` | `early-records.html`, `notables.html` | Filter dated mentions by period, follow sources or locate a single participant in the atlas. Explore biographies and distinctions supplied by the project. |
| `/branches/`, `/branches/browse/` | `branches.html`, `family-groups.html`, `branches/g-*.html` | Find a family by place, member or surname. Follow connected groups, ranked localities, study links and the regional locator. |
| `/onetree/` | `tree.html`, `family-list.html`, `assets/unified/atlas-standalone.html` | Move between the atlas, whole tree, family, branches, hourglass, family sun, lanes and timeline. Search by place or former ID, read a household in the phone directory, follow a relative or trace a connection. Open a family group from its heading or the text-only list and compare birth and death regions. Filter the year, save profiles and export the tree. Examine a sector, follow the weakest recorded step and download a self-contained atlas. Optional branch markers use published placements. |
| `/compare/`, `/connections/` | `compare.html`, `connections.html` | Compare current assessments, shared evidence or the published profiles. Swap the pair or trace a shortest recorded relationship path at a selected evidence threshold. |
| `/places/`, `/map/`, `/map/advanced.html` | `places.html`, `places/pl-*.html`, `map.html`, `advanced-map.html` | Search places by surname and year, including other recorded surnames. Where citations have a location, start with the places with the most records and follow a count to its records. Filter by a particular record or event year, inspect events and source associations, group records, compare two lines and their descendants, and filter by relatives, study, date, branch or generation. Map pins count record links at the places shown. Colours distinguish regions and dashed outlines flag broad locations. The country table counts each citation once per region. Study maps can shade [supplied public outlines](database.md) by profile count. Select an area or its marker to see who has events there. The families directory filters the same outlines with the place list. Individual place maps show the full district and its credit. Inspect unlocated and undated material. Download the full filtered table as CSV or the matching records as JSON. |
| `/statistics/`, `/onetree/progress/` | `statistics.html`, `findings.html#research-progress`, `progress.html` | Explore names, periods, regions and sex as recorded. Share a filtered chart, sort the family comparison or follow a bar to the underlying people. Compare the connected groups at different grades and inspect missing or uncertain parents. |
| `/records/`, `/events/` | `records.html`, `events.html`, `timeline.html`, `references/r-*.html` | Switch between personal events, record mentions, family evidence, dates needing review and later research or DNA. The event search understands the Glasgow links `?mode=life`, `mention`, `family`, `unresolved` and `research`. Each citation has its own address with the locator, record date and place, reading, connected people, supporting and contrary evidence and stated limitations. |
| `/sources/`, `/sources/browse/` | `sources.html`, `collections.html`, source-type sections, optional `source-records.html` | Browse by source type, named collection, repository, region, period, year or undated records. Select a bar in the date chart to inspect its records. Uncited descriptions have individual links and remain separate from evidence about people. |
| `/records/source-copies/`, `/research/transcriptions/` | `source-copies.html`, `transcriptions.html`, optional `documents.html` | Prepare an archive enquiry list. Find untranscribed records, compare wording with an approved copy, annotate passages locally and follow families back to their sources. |
| `/research/`, `/free-space/` | `research.html`, `studies.html`, `library.html`, `subjects.html` | Read questions, hypotheses, studies, group comparisons and completed searches. Explore dated records and locations, download study text as Markdown and compare a linked previous edition. |
| `/candidate-matches/`, `/research/profile-matches/` | `candidate-matches.html`, `profile-matches.html`, optional `duplicates.html` | Filter parent candidates by role, sex, assessment, estimate, year or region. Search a location in both profiles or select **Candidate location only**. Inspect the clues behind a calculated lead. Check shared public identifiers, sourced proposals and potential duplicates. |
| `/research/queue/`, `/research/review/`, `/research/relationship-audit/` | `queue.html`, `review.html`, `relationship-audit.html` | Check pending work, date and role conflicts and recorded changes. Stage a sourced correction in the browser. The researcher can turn confirmed edits into a [proposal](proposals.md) for review and approval. |
| `/latest-findings/`, `/latest-findings/studies/`, `/latest-findings/places/`, `/changes/` | `findings.html`, `findings-by-study.html`, `findings-by-place.html`, `changes.html`, conditional `findings.xml` | The **Dated archive** opens a numbered log without the charts. Browse every study and place with findings. In a directory build, each subject opens with a count, the latest entries and a link back to the study or place. Expand **Search, filter and export findings** to work with that page, or choose **Filter the complete log** for every match. Review the latest findings and study updates together on the change log. Follow a case to its evidence, inspect site releases and count changes, compare coverage and research priorities, and subscribe to the Atom feed when a base URL is configured. |
| `/dna/`, `/ydna/`, `/timeline/` | `dna.html`, `dna/*.html`, `ydna.html`, `paternal-evidence.html`, `branch-comparison.html`, `paternal-timeline.html`, `branch-priorities.html` | Follow the guided chapters or open the full evidence, which begins with people, comparisons and the branch tree. Read the four terms, then search **Documentary findings** for linked conclusions and their limits. Choose **Compare this line** on two placements. The first selection survives a search or a change of page, and the resulting comparison can be bookmarked. Explore dated branches and their sister lines, compare placements, inspect published distances and export matrices. With no published DNA tree, `/timeline/` goes to ordinary life events. |
| `/explore/`, `/evidence/`, `/coverage/`, `/status/` | `explore.html`, `evidence.html`, `about-data.html`, `status.html` | Find a starting point, interpret grades and check which people, records and assessments contribute to the public counts. Browse entries outside the tree and see the recent search coverage by place. |
| `/about/`, `/resources/`, `/privacy/`, `/feedback/` | `about.html`, `resources.html`, `privacy.html`, optional `corrections.html` | Learn about the project, follow configured resources and prepare a correction with a source and page address. The form copies text for the reader to send. |
| `/data/`, `/sitemap/` | `data.html`, `sitemap.html`, conditional `sitemap.xml` | Search the site index. Download public JSON, CSV, GEDCOM, GeoJSON, smaller collection files and individual dossiers. Verify the exports against `data/manifest.json` and check `health.json`. |

## Reading the results

- In **People**, open **People search**, **Statistics**, profiles without external links or pending tree updates. **Held & pending research** opens the queue. Under **Research**, follow **Open questions**, **Find a relationship**, **Compare two people** or the study collection. Candidate matches and profile reviews are also in this section.

- Older map links can combine several public regions. For example, `?country=oceania` selects Australia and New Zealand, and `?country=america` selects the United States, including entries filed under USA. The selection follows you between maps. On the advanced map, **Return to the records map** keeps your country and year filters even when the phone filter panel is open. Choose a single region for a narrower view or clear the filters to see everything.
- In a biography, **Explore the dated records** lists the event date first. Expand **Record detail** to see the document date and source reference. The event needs a public claim that cites the record directly or through an evidence assessment. Matching a year or a place is insufficient. **Source register** reopens a collapsed register and jumps to the numbered entry. **Open record** also works for records beyond the first 24 entries.
- On the record map, choose **Browse all matching records** to see the filtered table, including records without a pin. **Back to the record map** restores the same filters. A citation can be linked to more than one place. The country totals count it once per region.
- In **Sources**, collapse **Filters** to keep search, sort and reset on screen. The timeline shows individual recorded years for sparse series. Select a century to see decades and a decade to see years. An exact year search matches each year explicitly given in a record date. For example, a single citation dated “1841 and 1911” is available by either year. The chronology and period totals count it once under 1841. The surname sort uses the recorded surname of the first linked person where available.
- The family graph counts each reachable descendant once, even when recorded links overlap. The **working pairs** column counts pairs of people who would lose their connection if a named link were removed. If a second route exists, that count is zero. The potential gain from documenting a link between two groups is the product of their sizes. A link inside one group adds no connected pairs. This ranks the effect of a proposed link on the graph. It cannot establish parentage.
- **Findings by place** includes direct place links, linked events and public records of people named in a finding. A place can appear because someone lived there years earlier. Each finding counts once per place, even when several people share it. The reader uses public record links and never guesses from names.
- In **Latest findings**, the last finding added on a given day appears first. The biography, Atom feed and public index follow that order. Adding another finding for the latest date keeps existing archive entries on their numbered pages.
- In **Latest findings → Research progress**, choose **Changes per day** or select a bar to see the findings and the people involved. A replacement counts once when a single published finding rules out one birth parent and records a new one in the same role. Both assessments must pass the current filters. Separate findings and ambiguous alternatives stay separate.
- On the advanced map, all person filters apply to one participant. For example, to find people named Ada with a partner named Bram, enter Ada as the given name and Bram as the partner. Group rows by individual to export one line per matching person, including results beyond the first page.
- Under **Statistics explorer → Places & families**, **People by region** counts a person once per associated region. In builds with directory URLs, a regional page lists the places behind that total. In a file-only build, each region opens a filtered catalogue of life events. The birthplace table and the comparison of birth and death regions answer different questions.
- In **Y-DNA**, choose a branch in the diagram or selector. **Documentary lines** lists placements on that branch and those below it. Each person retains their recorded branch. **Historical interpretation** shows notes and studies explicitly linked to the selection or its direct placements. In large models, use the path and child buttons to move through the tree.
- The atlas distinguishes a missing death date from a recorded date. Witnesses remain linked to the records that mention them without acquiring someone else’s birth or death. Current assessed parents of historical relatives are available across surnames. A suggested parent still needs a recorded relationship before it can enter the tree.
- A map line joins supplied coordinates for records selected in the view. It does not establish the actual route travelled. The event date, a record’s own date and the date a researcher accessed it can differ.
- An authored estimate, a recorded confidence grade and a calculated search score answer different questions. A score of 70 out of 100 prioritises a lead for investigation. It gives no probability of kinship. [Deployment](deployment.md#research-leads) explains who qualifies and how to review the clues.
- Search and bookmarks use public identifiers. With JavaScript disabled, the catalogue, lists, record readings, sources and evidence remain readable. Browser storage is scoped to the site. On shared computers, export and remove any local notes before leaving.
- All published data come through the [public database projection](database.md). File publication also requires an active exact-file approval matching the current bytes. An archive enquiry means no public copy is linked here. It says nothing about private holdings.

## Trying the workbench offline

1. In the demo, open **Family tree** under **In the family tree** on a biography. Adjust ancestor and descendant depth independently, include siblings or switch to **Horizontal**. The address remembers those settings. Back on the biography, follow **Family**. Expand a relationship to see the original assessment, evidence and recorded objections. A sibling inferred through a shared parent has no separate assessment.
2. Open `transcriptions.html`. Choose a collection, inspect a reading and use **Compare families in the transcriptions** to follow the same record across family groups. The original source register lists each record once.
3. Open `assets/unified/atlas-standalone.html` from a directory-URL build. Enter a public Y-DNA branch in the atlas search to find people placed on that branch or its descendants. On desktop, the **Y-DNA list** shows public placements for the people in view. Filter it by person, branch, note or ID, then select a row to open that profile. **Browse all placements** opens the full searchable directory. On phones, use the diamond to toggle DNA pins and the date range to list early profiles. **Data & method** explains the hollow dots and estimated years. The tree tools and their data travel in one file. Keep the full site together for links out to dossiers and research pages.
4. Open `ydna.html` and choose **Full evidence**. Choose **Overview** to collapse the optional chapters or **Full evidence** to expand them. The address keeps the selected chapter and filters. A branch-step count comes from the recorded hierarchy. Reported marker distances come from studies.
5. From **Latest findings**, open **Research progress**. Select a day to open its findings and bookmark the chart. Switch between new or replacement parents, rating levels and all recorded changes. Choose **Search across dates** and search for Iona to see her father’s recorded assessment. You can also rank uncertain parent links by how many working pairs depend on them. Compare those counts with the potential gain in documented pairs.
6. On a biography with source readings, open **Read the complete source notebook**. The summary counts public studies and records. A single approved image directly linked by a notebook citation appears beside the biography and links back to the record. The **Explore this person and their family** menu opens the related views. A short notebook opens at the first available passage or copy. On Iona Harrow’s page, read the account, follow a footnote and select a place on the map. Choose **Read together** to compare both transcriptions or group the entries by source type. The advertisement and payment link to different sets of findings. Choose **Original notes and downloads** to inspect the earlier wording and public profile fields. From **Original research notes**, use **Family** to return to the person’s relatives or **Records** to search within the selection.
7. In **The Harrows of Thimble Cross**, open **How much can we say?** and follow the probable link to the finding about Otis. Under **What would settle it**, select **Have a record for this question?** The draft includes the question and a link back to its numbered entry. The draft stays on the device until you choose to send it yourself.
8. On Iona Harrow’s biography, open **Findings and studies**. For more than four entries, **Topics** links to individual findings, questions, hypothesis comparisons and studies. A bookmark opens the selected note even if you previously collapsed it.

## Reading the public profile downloads

The people index points to one dossier and one immediate family network per public person.
The dossier includes `wikitree_url` and `familysearch_url` when a single public ID identifies a profile on that service. The reader links to the service without contacting it during a build. Conflicting IDs remain visible in the identifier list.
The dossier's `identity` lists recorded names, occupations, locations and study groups.
`presentation` groups the public vital events, relationships and cited records.
The original events and evidence remain available for inspection. Date limits keep
their wording, and a baptism or burial alone cannot supply an exact birth or death.

When one published assessment identifies a birth or death event, the summary uses
that record's date, place and assessment label. Follow `assessment_url` for the claim.
If two assessments compete, the chronological display order applies and both
accounts remain in the event list.

Use `warnings` and `record_comparisons` to find conflicting dates or parental roles.
`similar_people` contains possible duplicates. In `potential_parentage.candidates`,
`recorded_estimate` is an authored assessment and `score` is a search priority.
The scores leave the recorded family links unchanged.

In the profile and immediate family JSON, a sibling with a direct assessment
keeps its `relationship_id` and assessment. Where only a shared parent connects
two people, `relationship_source` is `shared_parent` and `shared_parent_ids`
identifies the public parents. These links have status `unknown`. They have no
separate claim or assessment and do not establish full or half sibling status.
The lookup skips disproved parent links. Both downloads list a relationship’s
public claims in `claim_ids`. If there is exactly one, `claim_id` points to
that claim for readers that use the singular field.

## Comparing downloads

The inventory checks 42 files at the same paths and four with portable names. Each
file must be nonempty and inside the built reader. Check the contents before
using an export with software that expects a specific schema.

| Glasgow download in `data/` | Workbench download in `data/` |
| --- | --- |
| `wikitree-profile-evidence.json` | `profile-evidence.json` |
| `wikitree-new-profile-suggestions.json` | `profile-suggestions.json` |
| `glasgow-newspaper-review.json` | `published-readings.json` |
| `newspaper-targets.json` | `reading-targets.json` |

The extended Alderwick example exercises all four. Open Iona Harrow’s proposed profile and expand **Complete sourced profile draft**. **Download WikiTree draft** saves the authored biography as a text file. An inline source gets a reference where the author used it. Other sources follow the biography. The complete Markdown version retains research instructions and limitations. The export leaves the provider’s site unchanged. In a personal project, drafts
need a source and a negative search, and readings need an approved copy linked
to a citation. The check counts five Glasgow supplements separately. These are
three parish register extracts, the Irish civil death index and a set of recent
profile edits maintained outside the tree export.

## Boundaries of the comparison

The comparison covers navigation, presentation and available actions in a public project. It does not reproduce the Glasgow collection, historical gazetteer, handwritten branch histories, surname-specific inference rules, provider identifiers or prior publication history. An import alone cannot generate these. Maps start with supplied coordinates and local assets. Readers on HTTP or HTTPS can request online street detail. Person and citation paths use stable project IDs.

Genetic features use the published branch model, documentary placements and explicitly supplied study comparisons. They do not process raw tests, calculate STR distances, infer new SNPs, disclose kit identities or run laboratory comparisons. The WikiTree adapter prepares text for manual review. Editing a provider’s site and approving publication remain separate actions. The local review export never publishes a decision. Styling follows the reference layout. A pixel-for-pixel match across devices has not been verified.

## Verification

Run `make check` in the development environment. The Python suite checks route and anchor integrity, public data, reproducibility, large pages and file approvals. With Node.js installed it also compares the two search implementations and checks family graph calculations against independent traversal. `make demo` validates every internal reference in the generated fictional site. [Development](development.md#comparing-two-built-readers) describes the full route inventory and paired browser checks at 1440 × 960 and 390 × 844 pixels. The route inventory checks whether a page has a counterpart. It treats biographies with authored notebooks separately from ordinary biographies. The paired checks open one example per route group at each width. Open the local comparison report to filter by route, see the measurements and jump to the chosen example. Inspect the paired captures and test the controls to check how it behaves.

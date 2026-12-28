# Developer guide

The reusable core is platform-neutral. Adapters convert explicit provider inputs to typed records; research services manage cases; public projection applies privacy; website/export code consumes only that projection.

## Install and test

From a toolkit checkout, with Python 3.11+:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
make check
python -m build
```

Install a built wheel in a separate environment to test the actual distribution:

```sh
python3 -m venv /tmp/workbench-wheel
/tmp/workbench-wheel/bin/python -m pip install dist/genealogy_research_workbench-0.8.0-py3-none-any.whl
cd /tmp
/tmp/workbench-wheel/bin/genealogy init wheel-demo --name "Wheel demonstration"
/tmp/workbench-wheel/bin/genealogy --project wheel-demo build
```

Windows uses the environment’s `Scripts` directory instead of `bin`. Development installs need build/lint tooling; ordinary use has no runtime dependencies. The examples and documentation are included in the source distribution; the wheel includes the runtime, website assets, and project starter.

Browser tests are explicit:

```sh
python -m pip install -e '.[dev,browser]'
python -m playwright install chromium
make browser-check
```

The browser runner owns one Chromium process and keeps only one working tab open. It runs tests sequentially, preloads the local axe script once per context, and writes `output/browser-validation.json` with test results, browser/tab counts and resource inventories. It checks resources after at most ten page navigations. On macOS it stops when memory pressure is elevated. An independent supervisor stops a stalled worker and reclaims only its dedicated process group; it does not retry or touch personal browsers.

To run one contract with the same cleanup guarantees, use `python tools/browser_check.py test_browser_dna_page`. Browser CI uses Python 3.12; using that version in a separate validation environment also avoids mixing browser debugging with your normal development environment.


They exercise desktop/mobile routes, search and surname filters, tree views, family dossiers, the evidence guide, comparisons, connections, opening the built site directly from disk, and real GEDCOM/OneTree uploads through the local server. Set `GENEALOGY_BROWSER_EXECUTABLE` to use an installed Chromium or Chrome instead of Playwright's download. Set `GENEALOGY_AXE_PATH` to an [axe-core](https://github.com/dequelabs/axe-core) `axe.min.js` (for example from `npm install axe-core`) to also check every page type against WCAG 2.1 A/AA at desktop and mobile widths; CI does this. Standard unit tests do not require a browser. CI tests Python 3.11–3.14, builds distributions, smoke-tests an installed wheel outside the source checkout, and runs the separate browser job.

### Comparing two built readers

Each successful browser job saves three short-lived artifacts.
`browser-validation` records the test results and resource checks. `alderwick-gallery` holds
the 15 README images. `alderwick-layout` holds a desktop and phone JPEG
for each page group, with the corresponding measurements in `1440.json`
and `390.json`. Both use the fictional project only. To capture the latter
locally, set `GENEALOGY_LAYOUT_DIR` to an empty folder outside the published
site when running the browser suite.

The standard tests build Alderwick and resolve the routes and template variants in `tests/reader-layout.json`. The browser suite checks navigation, page titles, body type and horizontal overflow at both widths. A change of more than one CSS pixel in a title’s left edge or either edge of the reading column fails the comparison. For full-width maps and trees it measures the workspace. For full-screen presentations it measures the title block. It also checks introductions and first section headings where the templates use them for the same purpose. Run just those checks with `python tools/browser_check.py test_browser_reader_contract`.

CI compares the public Glasgow repository’s tracked HTML paths and checks for changes to the reader’s style sheets, scripts and Python builders. This includes the routing, profile redirects, map filters and study presentation code. It reads only Git tree metadata and leaves research files out of the checkout. The baseline stores three aggregate code checksums. A code change prompts a review even when all the routes still exist. Content edits and generated pages outside Git need a full local comparison.

The `alderwick-layout` artifact contains 204 fictional viewport captures and two sets of measurements. The complete measurements include control hints, navigation labels and variable profile sections even where these have no direct counterpart. Inspect those differences in the paired local review. The fixed checks use the reference CSS properties and ignore text length and the resulting line wrapping. For embedded dated records, findings, biography comparisons, archives, source notebooks and source registers, the checks use the open panel’s typography, background and horizontal boundaries. Map and atlas help text retains stronger contrast where the reference uses pale text.

For a quick local check run `python tools/reader_contract.py --glasgow ../wikitree-api-scrape --site output/alderwick-parity`. It checks the committed paths at `HEAD`, the rendered workbench routes and 46 nonempty downloads in the extended demo. A new, missing or unclassified page group needs review. This command does not build either site.

Use public builds from the same point in the investigation where possible. Generate the workbench site with `--directory-urls`, or use `make demo` for fictional data. Keep comparison output outside both web roots.

Run `python tools/check_profiles.py "$SITE"` to check every workbench profile, including people without a counterpart on the reference site. It reads one dossier and family network at a time and checks that each relative leads to the right public profile. It also checks that siblings linked through shared parents have the public parents in common and carry no invented claims. The totals count links from each person's perspective, so the same pair can contribute twice. Pass `--expected 46` for the extended Alderwick demo. The installed-wheel check uses `--expected 42` for the underlying GEDCOM alone.

```sh
python tools/compare_reader.py --reference "$REFERENCE" --site "$SITE" --output output/sections.json
python tools/browser_check.py --compare "$REFERENCE" "$SITE" output/layout.json \
  --screenshots output/local-views --receipt output/checked.json
python tools/compare_review.py --reference "$REFERENCE" --site "$SITE" --name Alderwick \
  --inventory output/sections.json --layout output/layout.json --receipt output/checked.json \
  --screenshots output/local-views --output output/parity-review.html
```

The first command inventories every public HTML document and checks for a matching page or template. The second runs the browser suite and opens a deterministic example of each page type at 1440 and 390 pixels. The same working tab visits both sites. It serves files from the two local roots and blocks external requests. Use `--comparison-only` to limit a run to the paired pages. Add `--collect-failures` to record more than the first problem in one session. Each failure triggers a resource check. Elevated memory pressure or a disconnected browser still stops the run.

The final command builds a searchable local index of the two viewport readings without opening a browser. Use it before either build changes, since the View links are calculated from the current files. The report links to individual workbench examples, including bookmarked profile sections. Keep it with the local measurements. Pass the same optional `--screenshots` directory to both commands to enable **Compare**. Use the desktop and phone buttons to check the two sizes, then switch between side-by-side and slider views. Only the active pair loads. Keep the directory and review local and outside both public builds. Omit the option to produce a measurements-only report. The optional `--archive` argument adds a link to an existing offline ZIP. Omit `--receipt` to review a complete set of viewport readings without a browser test count.

For large profile sections the comparison opens a linked disclosure inside its original profile whenever possible. The matching workbench profile must have the corresponding section. The report labels a fragment with no current link as a detached fragment. Its shape is useful for inspecting controls, but it lacks the surrounding page and styles.

The layout report flags differences in position, width, type and colour. The `main` measurement covers the page shell. The `content` measurement takes the reading area inside the main element’s padding and borders. Check the visible controls and viewport pairs too. The runner fails for page overflow, while differences in record counts and line wrapping need judgement. The optional `--screenshots` directory contains real page content, so keep it local. Omit this option to record only measurements. Use `--resume` with the same inputs and receipt after an interrupted run. Start a fresh receipt after changing either site.

For each shared profile, `profiles.bookmarks` counts addresses that work directly, redirect, have no registered shortcut, point to another dossier or lack the required file, link or navigation script. An unregistered address can reflect an intentional privacy decision. The counts contain no paths or names.

If both readers publish WikiTree IDs, the inventory also compares uniquely matched profiles. It counts matching display names, birth and death years and links to parents, children, spouses and siblings between people present on both sides. Each profile’s outgoing links count once per relative in each group. The comparison checks the reverse link separately and excludes links marked `contradicted` or `disproved`. A missing year is separate from a conflicting year. The `date_text` and `place_text` totals compare exact wording. A year can agree even when only one reader shows a full date. Profiles are never paired on a name alone. The browser comparison prefers the same person when both profiles use the same layout. Different publication rules can change the totals. Review the underlying data locally before drawing conclusions.

The layout check measures title position relative to the main content on fixed landing pages. A jump to an anchor can move both by the same amount. The check also covers column edges and title alignment with a one-pixel tolerance.

After reviewing a deliberate design change, use `python tools/reader_contract.py --glasgow ../wikitree-api-scrape --record output/sections.json output/layout.json` to propose an updated baseline. Compare the builds from the same revisions used to record the checksums. Inspect the diff in routes, code checksums and CSS measurements before committing. Keep the local reports and captures out of source control.

If the public Glasgow checkout is behind a reviewed local change, add `--also-reviewed /path/to/public-checkout` when recording. Compare both revisions first. Their tracked routes must agree, and each check must match one complete set of reader code checksums. Record again without this option when the two revisions converge.

## Layout

| Path | Purpose |
| --- | --- |
| `src/genealogy/models.py`, `case.py`, `research.py` | Typed records and durable research services |
| `src/genealogy/adapters/` | GEDCOM, OneTree, WikiTree and other explicit boundaries |
| `src/genealogy/importing.py`, `publication.py` | High-level import and deliberate publication review |
| `src/genealogy/server.py` | Loopback-only upload wizard and isolated previews |
| `src/genealogy/site.py`, `web/` | Public website renderer and offline assets |
| `src/genealogy/exports.py`, `privacy.py` | Shared public projection and exports |
| `src/genealogy/starter/` | Resources included in installed packages |
| `starter-project/` | Inspectable matching project template |
| `examples/` | Fictional research and import examples |
| `tests/` | Unit, integration, scale and opt-in browser checks |

Keep package starter and top-level starter changes aligned. Never add real people’s private records, source captures, raw DNA, credentials or browser state to fixtures.

## Extending an adapter

An adapter returns `AdapterBatch`: typed neutral entities, private audit observations and bounded warnings. Preserve stable external IDs, avoid dangling references, and never upgrade a tree assertion to documented evidence merely because it was imported. Raw provider material belongs in caller-owned private input storage, not public records.

`AdapterBatch.add_to_case` validates collisions before inserting the batch. `ResearchCase.add_many` makes large imports linear in record count. New formats need tests for malformed structures, missing relatives, repeated imports, living/restricted/licensed records, and Unicode. Offline core commands must not discover inputs or start provider requests implicitly.

## Release checklist

The CI browser job collects failures in one run. Check the `browser-validation`
artifact for the selected and completed tests, skipped cases and cleanup
inventory. CI requires the complete suite with accessibility checks, one
browser, one working tab and no remaining browser processes after cleanup.

1. Set the version in `pyproject.toml` and date its `CHANGELOG.md` entry.
2. Run the unit and browser checks (with `GENEALOGY_AXE_PATH`), then build the wheel and source distribution.
3. Install the wheel outside the checkout and check `init → import → build → check-links`.
4. Inspect the fictional demo and validate documentation links. Install `.[browser,docs]` and run `python tools/readme_screenshots.py` for the README images alone, or use `python tools/browser_check.py --readme` to capture them in the same browser as the tests. The CI browser job retains the fictional `alderwick-gallery` for five days.
5. Run `python tools/check_distribution.py dist` from a Git checkout to check the archives against tracked files. Check the release for real research, credentials, private captures and generated sites. The release job repeats the archive check before uploading anything.
6. Build the fictional offline demo with `python tools/build_demo.py --archive output/alderwick.zip`. Commit, tag `vX.Y.Z`, push `main` and the tag, then publish the GitHub release.

   ```sh
   gh release create vX.Y.Z --verify-tag output/alderwick.zip --title "Genealogy Research Workbench X.Y.Z" --notes-file release-notes.md
   ```

   Use the current version’s changelog entry for `release-notes.md`. Publishing the release runs `.github/workflows/release.yml`. That workflow rebuilds the distributions, checks that the version matches the tag, smoke-tests the wheel and uploads the packages to PyPI. Download its `dist` artifact, compare the checksums with PyPI and attach the same two files to the GitHub release.
7. Update downstream consumers to the released commit and rerun their integration checks. Push the toolkit before any consumer commit that pins it.

### Publishing to PyPI (one-time setup)

The release workflow uses [trusted publishing](https://docs.pypi.org/trusted-publishers/), so no API token is stored in the repository.

1. On [pypi.org](https://pypi.org), add a pending trusted publisher:
   - project: `genealogy-research-workbench`
   - owner: `glasgowm148`
   - repository: `genealogy-research-workbench`
   - workflow: `release.yml`
   - environment: `pypi`
2. In the GitHub repository settings, create an environment named `pypi`. Optionally require approval before publishing.
3. Publish a release. The workflow runs from the tagged commit, so the first release that can reach PyPI is 0.4.0; earlier tags do not contain it. Re-running a failed workflow run for a 0.4.0 or later release also works once the setup is complete.

Releases 0.4.0 to 0.6.0 and 0.10.3 onwards are on [PyPI](https://pypi.org/project/genealogy-research-workbench/); the versions in between were never published. The import package is called `genealogy`. An unrelated PyPI project named `genealogy` installs a module with the same name, so install only one of them in a given environment.

The Glasgow consumer uses a Git submodule pinned to a toolkit commit, with a compatible package-version declaration. Its source tree is not a separately maintained toolkit fork. For local development, install the standalone checkout in the consumer’s environment with `pip install -e /path/to/genealogy-research-workbench`; commit/review changes upstream before updating the consumer’s pin.

MIT applies to the software and fictional examples, not to data imported by users.

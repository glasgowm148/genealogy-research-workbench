# Alderwick, a fictional family study

[Explore the site](https://glasgowm148.github.io/genealogy-research-workbench/) · [Read the findings](https://glasgowm148.github.io/genealogy-research-workbench/findings.html) · [Check the sources](https://glasgowm148.github.io/genealogy-research-workbench/sources.html)

All people, records, research and branch labels in this example are invented. Coordinates illustrate how the maps work. The example includes no real family data, raw tests, licensed records or live provider connections.

## Explore the extended reader

Try **Records & sources → Uncited records**. Select **Notice** and enter
`1820` as the starting year. The ferry timetable remains, while the undated
warehouse sale drops out. Open the timetable to see the original newspaper
source and compare its other entries with the cited advertisement.


From a checkout with Python 3.11 or later, run `make demo`. On systems without Make, use `PYTHONPATH=src python tools/build_demo.py` in a POSIX shell, or `python tools/build_demo.py` with the workbench installed.

Open `output/alderwick-parity/index.html`. To choose a different destination, pass `--output PATH` to the script. The build works in a temporary project and checks the generated links before returning. It leaves these source fixtures untouched.

For a portable copy, add `--archive output/alderwick.zip` to the script command. Choose a new filename outside the generated site. The archive includes the checked reader, its public downloads and the approved fictional sources. Extract the whole folder and open `alderwick/index.html`.

1. Search for `Iona Harrow`. Follow her proposed father link to Otis (`Harrow-1767`). The 78% estimate and reasoning were entered by a fictional researcher. On Otis’s profile, compare the earlier text with the **Suggested biography** and download the proposed revision.
2. In Iona’s **Sources**, follow **Chronology · Occupation** from the payment entry to her 1822 work. Return to **Sources** and open **Evidence · Occupation** to read the assessment. Open **Records & sources** and look up `engraved plates`. Read the fictional payment, the interpretation and its limitation. Compare the record's place with Iona's birthplace. On her profile, open the **Source notebook** and compare the illustrated newspaper notice with its transcription. Select **Read together** to see both documents and use **Reading guide** to highlight the lines about Otis.
3. Open **Compare places and journeys**. Choose Iona and Otis, group the table by region and move the date range. For a direct link use `advanced-map.html?person=person%3Aiona&compare=person%3Aotis`.
4. On **Research places**, follow **3 records** for East Quay. Return to the list, set the years to 1821 and choose **Record in range** to find a dated entry even when nobody has been identified in it.
5. In **Candidate matches**, set the minimum estimate to 78, then 79. Iona’s proposed link drops out. People with no estimate are excluded when this filter is set.
6. Reset the filters and search for `Ren`. Inspect the reasons for the calculated parentage leads. Search priorities rank the comparisons, while the 78% on Iona’s link records a researcher’s judgment. Compare the two Ren entries under **Possible duplicates**.
7. Open **Study collections** and search for `two plates`. In Iona Harrow’s study, compare the payment with the advertisement and follow each link in the table to the source. Only the payment identifies who collected the fee.
8. Open **Review decisions**. Record a fictional conclusion, source and assessment. Export the staged decision and remove it from this browser. The public site cannot write to a research database.
9. Explore the invented branches. Open **Documentary findings**, search for `Jonas` and follow the household finding back to its evidence. Use **Research progress** to see how a stricter evidence threshold changes connectivity.
10. Open **About the data** and follow the entries outside the tree into the catalogue. Under **Which records have been checked?**, compare the East Quay payment search with the incomplete Thimble Cross index. Open each search to read its limits.
11. On a phone, open **Family tree**. Find Iona Harrow and choose **Read the household**. Follow a name, inspect a parent link or start **Trace a connection**. Clear the search and choose a family heading to open its full page.

The extended version adds four invented people, two public source copies and a few studies to the original 42-person case. A local build uses reserved `example.invalid` addresses for the contact, feed and canonical URLs. To prepare the GitHub Pages edition, run `PYTHONPATH=src python tools/build_demo.py --hosted --output output/hosted-alderwick`. This sets the public demo URL for the feed, sitemap and canonical links and writes `.nojekyll`. The contact remains fictional. The command only builds local files.

The demo builds two editions of the same fictional research. In **Latest findings → Research progress**, compare 30 and 31 October 2026. The second edition adds the assessment of Iona’s father. Both editions have 46 people. Rebuilding keeps one snapshot per finding date.

The newspaper illustration is a fictional teaching example. Its editable [vector artwork](input/fennwick-gazette.svg) and the [published image](input/fennwick-gazette.png) are included in this checkout. The demo registers the PNG as a source copy and approves its exact bytes. The SVG stays outside the public site.

## Original upgrade and import fixtures

The original case has 42 people, four generations, three place labels and competing parent hypotheses. The [GEDCOM and OneTree inputs](input/) reproduce the people and family outline. Importing them leaves relationship confidence unassessed. The curated case carries separate assessments and evidence.

From the repository root, use Python 3.11 or later. The example ships as a JSON case. Make a working copy and run `upgrade` once to create its SQLite database.

```sh
demo_dir="$(mktemp -d)"
cp -R examples/demo "$demo_dir/project"
PYTHONPATH=src python3 -m genealogy --project "$demo_dir/project" upgrade
PYTHONPATH=src python3 -m genealogy --project "$demo_dir/project" validate
PYTHONPATH=src python3 -m genealogy --project "$demo_dir/project" report --format markdown
PYTHONPATH=src python3 -m genealogy --project "$demo_dir/project" build --output "$demo_dir/site"
printf 'Open %s/site/index.html\n' "$demo_dir"
```

Open the printed file in your browser. The `site` directory contains the public views. Keep the separate `project` directory private.

## Regenerate the fixtures

The example files are already included. To recreate the JSON case and equivalent GEDCOM and OneTree inputs, run the generator before copying the project.

```sh
python3 examples/demo/create_demo.py
```

See the [reader feature map](../../docs/parity.md) for optional features and their data requirements.

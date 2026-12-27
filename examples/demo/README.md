# Alderwick, a fictional family study

All people, records, research and branch labels in this example are invented. Coordinates illustrate how the maps work. The example includes no real family data, raw tests, licensed records or live provider connections.

## Explore the extended reader

From a checkout with Python 3.11 or later, run `make demo`. On systems without Make, use `PYTHONPATH=src python tools/build_demo.py` in a POSIX shell, or `python tools/build_demo.py` with the workbench installed.

Open `output/alderwick-parity/index.html`. To choose a different destination, pass `--output PATH` to the script. The build works in a temporary project and checks the generated links before returning. It leaves these source fixtures untouched.

1. Search for `Iona Harrow`. Follow her proposed father link to Otis (`Harrow-1767`). The 78% estimate and reasoning were entered by a fictional researcher. On Otis’s profile, compare the earlier text with the **Suggested biography** and download the proposed revision.
2. In Iona’s **Sources**, follow **Chronology · Occupation** from the payment entry to her 1822 work. Return to **Sources** and open **Evidence · Occupation** to read the assessment. Open **Records & sources** and look up `engraved plates`. Read the fictional payment, the interpretation and its limitation. Compare the record's place with Iona's birthplace. On her profile, open the **Source notebook** and compare the illustrated newspaper notice with its transcription. Select **Read together** to see both documents and use **Reading guide** to highlight the lines about Otis.
3. Open **Compare places and journeys**. Choose Iona and Otis, group the table by region and move the date range. For a direct link use `advanced-map.html?person=person%3Aiona&compare=person%3Aotis`.
4. On **Research places**, follow **3 records** for East Quay. Return to the list, set the years to 1821 and choose **Record in range** to find a dated entry even when nobody has been identified in it.
5. In **Candidate matches**, set the minimum estimate to 78, then 79. Iona’s proposed link drops out. People with no estimate are excluded when this filter is set.
6. Reset the filters and search for `Ren`. Inspect the reasons for the calculated parentage leads. Search priorities rank the comparisons, while the 78% on Iona’s link records a researcher’s judgment. Compare the two Ren entries under **Possible duplicates**.
7. Open **Review decisions**. Record a fictional conclusion, source and assessment. Export the staged decision and remove it from this browser. The public site cannot write to a research database.
8. Explore the invented branches. Open **Documentary findings**, search for `Jonas` and follow the household finding back to its evidence. Use **Research progress** to see how a stricter evidence threshold changes connectivity.
9. Open **About the data** and follow the entries outside the tree into the catalogue. Under **Which records have been checked?**, compare the East Quay payment search with the incomplete Thimble Cross index. Open each search to read its limits.

The extended version adds four invented people, two public source copies and a few studies to the original 42-person case. It uses reserved `example.invalid` addresses for the example contact, feed and canonical URLs. No message is sent.

The demo builds two editions of the same fictional research. In **Latest findings → Research progress**, compare 30 and 31 October 2026. The second edition adds the assessment of Iona’s father. Both editions have 46 people. Rebuilding keeps one snapshot per finding date.

The newspaper illustration is a fictional teaching example. Its editable [vector artwork](input/fennwick-gazette.svg) and the [published image](input/fennwick-gazette.png) are included in this checkout. The demo registers the PNG as a source copy and approves its exact bytes. The SVG stays outside the public site.

## Original upgrade and import fixtures

The original case has 42 people, four generations, three place labels and competing parent hypotheses. The [GEDCOM and OneTree inputs](input/) reproduce the people and family outline. Importing them leaves relationship confidence unassessed. The curated case carries separate assessments and evidence.

To try the original upgrade in a fresh directory with the package installed, run the following in a POSIX shell.

```sh
demo=$(mktemp -d)
cp -R examples/demo/cases examples/demo/genealogy.toml "$demo/"
genealogy --project "$demo" upgrade
genealogy --project "$demo" validate
genealogy --project "$demo" build
```

The original site starts at `$demo/dist/index.html`. See the [reader feature map](../../docs/parity.md) for optional features and their data requirements.

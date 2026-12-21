# The Alderwick Family: fictional demo

[Explore the site](https://glasgowm148.github.io/genealogy-research-workbench/) · [Read the findings](https://glasgowm148.github.io/genealogy-research-workbench/findings.html) · [Check the sources](https://glasgowm148.github.io/genealogy-research-workbench/sources.html)

This is a wholly synthetic showcase with 42 invented, deceased people across four generations, three invented place labels, supplied illustrative coordinates, invented citations, research findings, questions and uncertain hypotheses. It contains no real family data, real records, provider identifiers, DNA, or network-dependent steps. Every case record is explicitly marked public so the people, tree, map, timeline, source and research views can be demonstrated safely.

The source titles and locators are fabricated teaching examples, not citations to actual archives. Coordinates are illustrative and do not identify the fictional places.

## Build the demo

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

The import fixtures in `input/` use the same fictional people and parent outline. Their imported relationship confidence is intentionally unknown; the curated demo case carries its separately assessed confidence and evidence.

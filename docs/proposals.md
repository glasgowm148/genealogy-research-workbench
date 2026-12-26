# Reviewing proposed changes

## From the public reader

Open **Research → Review decisions**. Check the recorded fields and the current
conclusion, then open **Stage a sourced decision**. Enter a summary, a source
and locator, and your confidence. A next check can help the next researcher.
The draft stays in this browser on this site. Queue entries use the same store.

For a field edit, choose **Edit** beside a field name, replace its value in
the JSON and add the reason or source passage. Include only changed fields.
For example, a question can carry this change.

```json
{"next_record": "Check the 1822 household roll for the collector of the payment."}
```

Select **Include this edit in the change proposal**, stage the decision, then
use **Export staged decisions** on the review page. The file includes the
recorded public values, proposal, reason and source. Keep it outside the
published directory. Notes without that selection stay in the export for
manual review. The queue exports only decisions for its own items.

| Review item | Editable fields |
| --- | --- |
| Question | `question`, `resolves`, `next_record` |
| Finding or amendment | `conclusion`, `limitations` |
| Hypothesis | `statement` |
| Profile proposal | `title`, `summary` |
| Parent relationship | `confidence` |
| Birth or death in a date conflict | `date`, `place_id` |

A relationship edit must agree with the decision's confidence. Use
`documented`, `probable`, `possible`, `disproved` or `unknown` (unassessed).
This creates a new assessment with the cited reason. Its former grade,
estimate and date remain on the historical assessment. A field edit cannot
change access or publish a document.

## Reviewing a date or role conflict

Select **Date and role conflicts** under **Type**. Use **Other record**
to compare the two entries. These checks cover incompatible birth or death
dates for the same principal, death before birth, and the same two people
linked explicitly as both father and mother. They exclude estimates,
witnesses and disproved roles. A year and a matching month within that
year can both be correct.

For an exact date enter `YYYY`, `YYYY-MM` or `YYYY-MM-DD`. The correction
updates the normalised date and records the reason and source. The original
wording stays in the database. Use a published place ID for `place_id`.
Review intervals, calendars and nonstandard precision in the research
project. If either side of the conflict changes before preparation, restage
the decision. Reassess a disputed role by its confidence. A new parent or
a change to participant identities needs separate research.

## Preparing and inspecting a proposal

Run the following in the project owner's environment. Choose a new output
file. Preparation checks the exported context against the current public
projection. If a record has changed, disappeared or occurs twice, the whole
preparation stops. Review the current edition and restage the affected item.

```sh
genealogy --project DIR proposal from-review staged-decisions.json --output proposed.json
genealogy --project DIR proposal check proposed.json
genealogy --project DIR proposal diff proposed.json
```

Read each replacement, inspect the source and make a backup. Confirm that
the public wording contains no private material. Preparation and inspection
leave the research records unchanged. A researcher who accepts every
operation can then apply the file and rebuild.

```sh
genealogy --project DIR proposal apply proposed.json --actor editor --approved-by reviewer
genealogy --project DIR build
```

Use the actual editor and reviewer identifiers. Applying the file records
the proposal and its approval in the project history. The transaction
rechecks revisions. A stale operation stops the whole batch.

## Native format

The converter writes the existing `genealogy-change-proposal` version 1
format. For example, a question at revision 3 can be updated as follows.

```json
{
  "format": "genealogy-change-proposal",
  "format_version": 1,
  "title": "Check the collector's household",
  "operations": [
    {
      "op": "update",
      "table": "question",
      "id": "question:collector",
      "expected_revision": 3,
      "set": {"next_action": "Check the 1822 household roll"}
    }
  ]
}
```

Native proposals also support `assess`, `withdraw_finding`, `add_finding`,
`add_question`, `add_search` and `add_hypothesis`. An assessment names
its claim and scope and uses the current assessment revision, or zero for
a first assessment. Updates and withdrawals use the record revision.
Additions use the corresponding research service's input fields in `set`.
Reader proposals keep the source and rationale in the operation's `review`
field so they travel with the diff and the recorded change.

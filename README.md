# supplement-label-check

This tool is for people who review US dietary supplement or Canadian natural health product labels.
It checks a draft transcript offline for required elements and shows what still needs review, with references to the matching lines and official sources.

## Install

Requires Python 3.9 or newer, Git, and an internet connection for installation. Use a virtual environment if your Python installation is managed by the operating system.

```sh
pip install git+https://github.com/ByronLi0207/supplement-label-check
```

## Check one label

Save the following example as `label.txt` in your current directory. Use UTF-8 plain text, up to 1 MiB per label.
Choose a fresh output directory for each run.

```text
Ternwick Magnesium

Supplement Facts
Amount Per Serving
Magnesium (as magnesium citrate)    120 mg

Other ingredients: Hypromellose (capsule).
Directions: Adults take 2 capsules with a meal.
Distributed by Ternwick Demo LLC
```

```sh
supplement-label-check us label.txt --output-dir report
```

```text
Checks with no matching text: 4. Checks with ambiguous matches: 0.
See report/report.md or report/report.pdf for findings and manual checks.
No matching text in the transcript:
  US-IDENTITY: Statement of identity
  US-NET-QUANTITY: Net quantity of contents
  US-SERVING-SIZE: Serving size
  US-ADVERSE-EVENT-CONTACT: Domestic serious adverse event contact
```

The two reports give the status of each check, the matching lines, and the source.
See the [Markdown report](examples/reports/us-gaps.md) or [PDF report](examples/reports/us-gaps.pdf) for this label.

More sample labels and their reports are in [examples/](examples/).

## More commands

Run these commands from the root of a clone after installation.

| Task | Command | Guide |
| --- | --- | --- |
| Check a Canadian label | `supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps` | [Canadian label](docs/guide.md#check-a-canadian-label) |
| Check a bilingual Canadian label | `supplement-label-check ca examples/inputs/ca-bilingual.txt --output-dir demo/ca-bilingual` | [Bilingual example](docs/guide.md#bilingual-canadian-walkthrough) |
| Check an unclear US serving size | `supplement-label-check us examples/inputs/us-ambiguous.txt --output-dir demo/us-ambiguous` | [Ambiguous serving size](docs/guide.md#ambiguous-us-serving-size) |
| Check a list of labels | `supplement-label-check batch examples/batch.csv --output-dir batch-report` | [Batch checks](docs/guide.md#check-a-list-of-labels) |
| Compare proof numbers with approved specs | `supplement-label-check compare-specs examples/spec-draft.csv examples/spec-approved.csv --output-dir spec-report` | [Compare with approved specs](docs/guide.md#compare-a-proof-with-approved-specs) |
| Check this week's expected proofs | `supplement-label-check compare-specs examples/spec-draft.csv examples/weekly-approved.csv --scope examples/weekly-scope.csv --output-dir demo/weekly-specs` | [Check a weekly proof list](docs/guide.md#check-a-weekly-proof-list) |
| Make a list of corrections for a supplier | `supplement-label-check batch examples/artwork-list.csv --output-dir correction-report --corrections` | [Make a correction list](docs/guide.md#make-a-correction-list) |
| Show a serving size and directions conflict | `supplement-label-check us examples/inputs/us-serving-dose-mismatch.txt --output-dir dose-report --details` | [Serving size and directions](docs/guide.md#compare-the-serving-size-with-the-directions) |
| Add a draft ID to reports | `supplement-label-check us examples/inputs/us-gaps.txt --output-dir review-report --review-id draft-04` | [Review ID](docs/guide.md#add-a-review-id) |

See the [case study using an NIH label record](docs/case-dsld.md).

## Input format

- Use UTF-8 plain text, up to 1 MiB per label.
- Put panel markers on their own lines and keep headings with their text.
- Canadian transcripts can use English, French or both.
- Use a UTF-8 CSV with `market` and `label` columns for a batch.
- In a batch, label paths start from the CSV's directory.

## Limits

- This is a self-checking aid. It gives no legal or regulatory advice and cannot show that a label complies.
- Matching is by wording. Unusual phrasing can be missed, and a phrase can match in the wrong place, so read the matched lines.
- A text file says nothing about type size, placement, legibility or the artwork.
- The rules are a selection of federal requirements for a typical retail package. Product-specific, state and provincial rules are not covered.

## Tests

See [Test and verify](docs/guide.md#test-and-verify).

## Sources and license

The US rules follow 21 CFR 101.36 and the FDA Dietary Supplement Labeling Guide. The Canadian rules follow the Natural Health Products Regulations and Health Canada's labelling guidance. Each report states the ruleset revision it used.

MIT license.

Developed with AI coding assistants under the author's direction.

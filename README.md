# supplement-label-check

This tool is for people who review US dietary supplement or Canadian natural health product labels. It checks for required elements in a draft transcript and shows what still needs review. It runs offline and points to the matching lines and official sources.

This is a self-checking aid. It gives no legal or regulatory advice and cannot show that a label complies.

## Install

Requires Python 3.9 or newer, Git, and an internet connection for installation. Use a virtual environment if your Python installation is managed by the operating system.

```sh
pip install git+https://github.com/ByronLi0207/supplement-label-check
```

## Use

Save the following example as `label.txt` in your current directory. Use UTF-8 plain text, up to 1 MiB per label.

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

Use `ca` instead of `us` for a Canadian label. English and French text can appear on the same label. Choose a fresh output directory for each run. The command exits with status `0` when both reports are written, even if there are missing cues.

The two reports give the status of each check, the matching lines, and the source. See the [Markdown report](examples/reports/us-gaps.md) or [PDF report](examples/reports/us-gaps.pdf) for this label.

More sample labels and their reports are in [examples/](examples/).

## Batch checks

List label transcripts in a UTF-8 CSV with `market` (`us` or `ca`) and `label` columns. Relative label paths start from the CSV's directory. Use optional `sku` and `revision` columns to identify each draft. A `version` column can also supply the revision.

Headers are case-insensitive. Blank rows are ignored. Quote fields containing commas. If you include extra columns, keep each row the same width as the header and leave unused cells empty.

Save this example as `labels.csv` next to `label.txt`.

```csv
market,label,sku,revision
us,label.txt,MAG-120,draft-04
```

```sh
supplement-label-check batch labels.csv --output-dir batch-report
```

```text
Labels checked: 1. Labels with missing text cues: 1. Labels with ambiguous matches: 0. Rows with errors: 0.
See batch-report/summary.csv or batch-report/summary.json.
```

Start with `summary.csv` to sort by SKU, revision or issue. Both summaries list the ruleset revision, cue counts, missing and ambiguous rule IDs, and transcript line numbers when there is evidence. The `review` count includes `ambiguous`.

Each row that fails validation or points to an unreadable transcript gets an error in both summaries. The other rows are still checked. An invalid header or CSV that cannot be parsed stops the batch.

Batch exit status is `0` when all labels are checked and have no missing or ambiguous cues, `1` when findings need follow-up for either reason, and `2` on an input or output error. A failed row gives status `2` even when summaries were written.

## Serving size and directions

The check flags different fixed counts of tablets or capsules in the declared serving and the directions for one dose. It reads English and French wording and skips ranges and unclear doses.

Run this synthetic example from the root of a cloned repository.

```sh
supplement-label-check us examples/inputs/us-serving-dose-mismatch.txt --output-dir dose-report --details
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 0. Serving size and directions conflicts: 1.
See dose-report/report.md or dose-report/report.pdf for findings and manual checks.
Serving size (line 6):
Serving Size 2 Capsules
Directions (line 12):
Directions: Adults take 3 capsules with a meal.
```

Both reports include the excerpts. Use `--details` to see them in the terminal. In a batch with a conflict, `issue_lines` lists `SERVING-DOSE-MISMATCH`, and `serving_dose_mismatch` gives both excerpts and their line numbers. The conflict is advisory.

## What is checked

| Market | Rules | Elements looked for in the text |
| --- | ---: | --- |
| United States | 17 | statement of identity, net quantity, Supplement Facts title, serving size, per-serving heading, adverse event contact |
| Canada | 22 | product number, net amount, lot number, expiry date, medicinal ingredient quantity, directions and dose, non-medicinal ingredients, contact details, English and French information, recommended use |

The remaining rules in each market are listed in the report as manual checks, because they cannot be decided from text: allergens, claims, Daily Values, risk information, placement on the package and similar.

The US rules follow 21 CFR 101.36 and the FDA Dietary Supplement Labeling Guide. The Canadian rules follow the Natural Health Products Regulations and Health Canada's labelling guidance. Each report states the ruleset revision it used.

## Limits

- Matching is by wording. Unusual phrasing can be missed, and a phrase can match in the wrong place, so read the matched lines.
- A text file says nothing about type size, placement, legibility or the artwork.
- The rules are a selection of federal requirements for a typical retail package. Product-specific, state and provincial rules are not covered.

## More

[docs/guide.md](docs/guide.md) has a bilingual Canadian example, an example of an ambiguous match, and notes on reading a report.

## Tests

Clone the repository and run the checks in an activated virtual environment.

```sh
git clone https://github.com/ByronLi0207/supplement-label-check
cd supplement-label-check
python -m pip install --upgrade pip
pip install -e '.[dev]'
python -m pytest -q
```

MIT license.

Developed with AI coding assistants under the author's direction.

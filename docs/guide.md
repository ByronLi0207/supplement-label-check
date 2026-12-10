# Supplement Label Check guide

Installation, single label and batch checks, serving size and directions, and how to read the reports.

## Overview

Supplement Label Check turns a plain-text Canadian natural health product or US dietary supplement label into a source-linked gap report in Markdown and PDF.

Use it to organize a draft label review before handing the label and product records to a qualified reviewer. Each finding shows what to check and the official source and date consulted. The report includes line ranges for the first qualifying evidence when available. The checker runs locally after installation and sends no label text across the network. When the serving size and directions conflict, the reports and batch summaries include both excerpts.

The fictional US report finds the Amount Per Serving heading at line 4. It flags the Serving Size cue as missing so a reviewer can compare the directions with the original label. [Markdown report](../examples/reports/us-gaps.md) · [Full PDF](../examples/reports/us-gaps.pdf)

## Installation

Requires Python 3.9 or later. From a checkout of this repository, install into an activated virtual environment:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

In Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Installation normally downloads dependencies from PyPI. Scanning and report generation run offline.

## Quick start

Transcribe the packaging into a UTF-8 text file of up to 1 MiB (1,048,576 bytes). Start with the front panel and put panel markers such as `Front panel`, `Back panel`, `Left panel`, `Right panel`, `Side panel`, `Top panel`, `Bottom panel` and `Information panel` on their own lines. Keep each section heading next to its text and keep wrapped ingredient or dose lines together. Include all applicable panels and keep the artwork and licence documents for the human review.

<details>
<summary>Example of a marked-up Canadian transcript</summary>

```text
Front panel:
Fictional Vitamin C
60 tablets

Back panel:
Medicinal ingredients:
Vitamin C (ascorbic acid)
100 mg per tablet

Left panel:
Directions:
Use 1 tablet daily.
Storage:
Store tightly closed.
```

</details>

Canadian transcripts may use English, French or both. The checker recognizes slash (`/`) and vertical bar (`|`) separators in supported English/French heading pairs, in either language order. It treats ordinary and narrow nonbreaking spaces as horizontal spaces and recognizes Unicode next-line, line and paragraph separators as line breaks. For US transcripts, the first recognizable `Supplement Facts` section supplies the serving-size and amount-heading checks. Review any additional facts sections against the artwork.

Run commands that use `examples/` from the root of a clone.

### Check a Canadian label

Use `ca` instead of `us` for a Canadian label. English and French text can appear on the same label. Choose a fresh output directory for each run. The command exits with status `0` when both reports are written, even if there are missing cues.

```sh
supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps
```

### Check a US sample label

```sh
supplement-label-check us examples/inputs/us-gaps.txt --output-dir demo/us-gaps
```

Each command writes `report.md` and `report.pdf` to its output directory. Use a separate output directory for each label. The CLI preserves any existing report files. A successful exit means that both reports were generated. Findings are in the reports.

### Add a review ID

Both formats show the installed tool version and the ruleset revision. To pair them with a transcript revision, add `--review-id draft-04` with a non-sensitive identifier. Use 1 to 32 ASCII letters, digits, hyphens or underscores, starting with a letter or digit.

Use the [README example](../README.md#check-one-label) to create `label.txt`.

```sh
supplement-label-check us label.txt --output-dir review-report --review-id draft-04
```

### Bilingual Canadian walkthrough

The fictional transcript uses English-first and French-first headings, both heading separators and wrapped declarations. Follow the ingredient evidence at lines 5–7 and the directions evidence at lines 9–11. [Transcript](../examples/inputs/ca-bilingual.txt), [Expected Markdown report](../examples/reports/ca-bilingual.md), [Expected PDF report](../examples/reports/ca-bilingual.pdf).

```sh
supplement-label-check ca examples/inputs/ca-bilingual.txt --output-dir demo/ca-bilingual
```

### Ambiguous US serving size

Line 6 of the fictional transcript gives the serving size as `1 g (500 mg)`. The report flags the conflicting quantities for manual review, points to line 6 and cites 21 CFR 101.36(b)(1)(i). [Transcript](../examples/inputs/us-ambiguous.txt), [Serving-size finding and sources](../examples/reports/us-ambiguous.md#rule-us-serving-size), [Full PDF](../examples/reports/us-ambiguous.pdf).

```sh
supplement-label-check us examples/inputs/us-ambiguous.txt --output-dir demo/us-ambiguous
```

## Check a list of labels

List label transcripts in a UTF-8 CSV with `market` (`us` or `ca`) and `label` columns. Relative label paths start from the CSV's directory. Quote paths with leading spaces to preserve them. Use optional `sku` and `revision` columns to identify each draft. A `version` column can also supply the revision. If both `revision` and `version` contain values, they must match. A field containing only whitespace counts as empty.

Headers are case-insensitive. Blank rows are ignored. Quote fields containing commas. If you include extra columns, keep each row the same width as the header and leave unused cells empty.

Create `label.txt` from the [README example](../README.md#check-one-label).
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

Batch exit status is `0` when all labels are checked and have no missing or ambiguous cues, `1` when findings need follow-up for either reason, and `2` on an input or output error. Status `0` also covers batches whose only findings are advisory serving size and directions conflicts. A failed row gives status `2` even when summaries were written.

## Compare the serving size with the directions

The check flags different fixed counts of tablets or capsules in the declared serving and the directions for one dose. It reads English and French wording and skips ranges and unclear doses. When it recognizes a divided daily total, the single-label terminal output and reports explain why the comparison was skipped.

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

Both reports include the excerpts. Use `--details` to see them in the terminal. In a batch with a conflict, `issue_lines` lists `SERVING-DOSE-MISMATCH`, and `serving_dose_mismatch` gives both excerpts and their line numbers.

## Example results

The examples in this table are fictional. The two cue-complete fixtures contain the cues checked in their respective lists. Their reports still require human review, including bilingual content for Canada. The Canadian sample NPN is a fictional placeholder. The gap fixtures omit selected cues on purpose. The US serving-size walkthrough has one ambiguous cue among its 12 manual-review items.

| Market and example | Cue found | Cue not found | Manual review | Input | Generated reports |
| --- | ---: | ---: | ---: | --- | --- |
| Canada, cue-complete | 9 | 0 | 13 | [Text](../examples/inputs/ca-complete.txt) | [Markdown](../examples/reports/ca-complete.md) · [PDF](../examples/reports/ca-complete.pdf) |
| Canada, with gaps | 0 | 9 | 13 | [Text](../examples/inputs/ca-gaps.txt) | [Markdown](../examples/reports/ca-gaps.md) · [PDF](../examples/reports/ca-gaps.pdf) |
| Canada, bilingual walkthrough | 3 | 6 | 13 | [Text](../examples/inputs/ca-bilingual.txt) | [Markdown](../examples/reports/ca-bilingual.md) · [PDF](../examples/reports/ca-bilingual.pdf) |
| United States, cue-complete | 6 | 0 | 11 | [Text](../examples/inputs/us-complete.txt) | [Markdown](../examples/reports/us-complete.md) · [PDF](../examples/reports/us-complete.pdf) |
| United States, with gaps | 2 | 4 | 11 | [Text](../examples/inputs/us-gaps.txt) | [Markdown](../examples/reports/us-gaps.md) · [PDF](../examples/reports/us-gaps.pdf) |
| United States, ambiguous serving size | 5 | 0 | 12 | [Text](../examples/inputs/us-ambiguous.txt) | [Markdown](../examples/reports/us-ambiguous.md) · [PDF](../examples/reports/us-ambiguous.pdf) |

## Reading a report

| Result | Interpretation |
| --- | --- |
| Cue found | A configured text cue matched. Inspect its first match in context. |
| Cue not found | No configured pattern met the cue's conditions. Check the artwork, alternate wording and applicability before editing the label. |
| Manual review | Context was ambiguous or the rule needs evidence from artwork, product records or market context. |

The report breaks the manual-review total into ambiguous transcript cues and routine checks. Start with the applicability links, then use the follow-up index for missing or ambiguous cues and the manual index for artwork and records checks. Both indexes link to individual findings.

These transcript lines are the source of the US example above. Line numbers are shown for reference.

```text
3  Supplement Facts
4  Amount Per Serving
5  Magnesium (as magnesium citrate)    120 mg
```

The reviewer can use the line 4 reference to locate the panel and compare the serving size and per-serving amounts with the original artwork and product directions. `First cue match` identifies qualifying evidence. `Partial cue evidence` identifies a matching part of a missing cue, and `Evidence for manual review` points to uncertain or conflicting context. In the complete Canadian example, the ingredient heading and its quantity span lines 10–11. Send the report, transcript and original artwork together to support that review. [US serving size finding](../examples/reports/us-gaps.md#rule-us-serving-size)

## What is checked

| Market | Rules | Elements looked for in the text |
| --- | ---: | --- |
| United States | 17 | statement of identity, net quantity, Supplement Facts title, serving size, per-serving heading, adverse event contact |
| Canada | 22 | product number, net amount, lot number, expiry date, medicinal ingredient quantity, directions and dose, non-medicinal ingredients, contact details, English and French information, recommended use |

The remaining rules in each market are listed in the report as manual checks, because they cannot be decided from text: allergens, claims, Daily Values, risk information, placement on the package and similar.

## Scope and limits

This tool supports self-checking and provides no legal or regulatory advice. A qualified person should review the product and original label before market launch. A report cannot establish compliance. Matching is heuristic and can miss alternate wording or match a cue in the wrong context. A text transcript cannot demonstrate artwork placement, formatting, legibility, factual accuracy or authorization. The checklist covers selected federal requirements and cannot assess every product-specific, state or provincial requirement.

- Canada uses selected checks from the amended Natural Health Products Regulations and Health Canada guidance. The report calls out transition arrangements, Product Facts Table applicability and bilingual presentation for manual review. Compare claims, directions and risk statements with the product licence. [Health Canada labelling guidance](https://www.canada.ca/en/health-canada/services/drugs-health-products/natural-non-prescription/legislation-guidelines/guidance-documents/labelling.html)
- United States uses selected Supplement Facts checks under 21 CFR 101.36 and selected adjacent label elements from FDA guidance. Ingredient classification, reference values, exemptions, claims and format require manual review. Consult the current regulation alongside the FDA guide. [21 CFR 101.36](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-C/section-101.36), [FDA Dietary Supplement Labeling Guide, Chapter IV](https://www.fda.gov/food/dietary-supplements-guidance-documents-regulatory-information/dietary-supplement-labeling-guide-chapter-iv-nutrition-labeling)

## Test and verify

Clone the repository and run the checks in an activated virtual environment.

```sh
git clone https://github.com/ByronLi0207/supplement-label-check
cd supplement-label-check
```

Follow the [virtual environment setup](#installation).

With the virtual environment active, upgrade pip before installing the development dependencies. Older pip versions bundled with Python 3.9 can fail to install this project in editable mode.

```sh
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m pytest -q
```

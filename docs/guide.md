# Supplement Label Check guide

Installation, single label and batch checks, serving size and directions, and how to read the reports.

## Overview

Supplement Label Check turns a plain-text Canadian natural health product or US dietary supplement label into a source-linked gap report in Markdown and PDF.

Use it to organize a draft label review before handing the label and product records to a qualified reviewer. Each finding shows what to check and the official source and date consulted. The report includes line ranges for the first qualifying evidence when available. The checker runs locally after installation and sends no label text across the network. When the serving size and directions conflict, the reports and batch summaries include both excerpts.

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

Run commands that use `examples/` from the root of a clone. Choose a fresh output directory for each run.

### Check a Canadian label

Use `ca` for a Canadian label. English and French text can appear on the same label. The command exits with status `0` when both reports are written, even if there are missing cues.

```sh
supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps
```

```text
Checks with no matching text: 9. Checks with ambiguous matches: 0.
See demo/ca-gaps/report.md or demo/ca-gaps/report.pdf for findings and manual checks.
```

### Check a US sample label

```sh
supplement-label-check us examples/inputs/us-gaps.txt --output-dir demo/us-gaps
```

```text
Checks with no matching text: 4. Checks with ambiguous matches: 0.
See demo/us-gaps/report.md or demo/us-gaps/report.pdf for findings and manual checks.
```

Each command writes `report.md` and `report.pdf` to its output directory. The CLI preserves any existing report files. A successful exit means that both reports were generated. Findings are in the reports.

### Add a review ID

Use the [US gap transcript](../examples/inputs/us-gaps.txt) from the root of a clone.
Both formats show the installed tool version and the ruleset revision. To pair them with a transcript revision, add `--review-id draft-04` with a non-sensitive identifier. Use 1 to 32 ASCII letters, digits, hyphens or underscores, starting with a letter or digit.

```sh
supplement-label-check us examples/inputs/us-gaps.txt --output-dir review-report --review-id draft-04
```

```text
Checks with no matching text: 4. Checks with ambiguous matches: 0.
See review-report/report.md or review-report/report.pdf for findings and manual checks.
```

The Markdown report shows `Review ID: draft-04`.

### Bilingual Canadian walkthrough

The fictional transcript uses English-first and French-first headings, both heading separators and wrapped declarations. Follow the ingredient evidence at lines 5–7 and the directions evidence at lines 9–11. [Transcript](../examples/inputs/ca-bilingual.txt), [Expected Markdown report](../examples/reports/ca-bilingual.md), [Expected PDF report](../examples/reports/ca-bilingual.pdf).

```sh
supplement-label-check ca examples/inputs/ca-bilingual.txt --output-dir demo/ca-bilingual
```

```text
Checks with no matching text: 6. Checks with ambiguous matches: 0.
See demo/ca-bilingual/report.md or demo/ca-bilingual/report.pdf for findings and manual checks.
```

### Ambiguous US serving size

Line 6 of the fictional transcript gives the serving size as `1 g (500 mg)`. The report flags the conflicting quantities for manual review, points to line 6 and cites 21 CFR 101.36(b)(1)(i). [Transcript](../examples/inputs/us-ambiguous.txt), [Serving-size finding and sources](../examples/reports/us-ambiguous.md#rule-us-serving-size), [Full PDF](../examples/reports/us-ambiguous.pdf).

```sh
supplement-label-check us examples/inputs/us-ambiguous.txt --output-dir demo/us-ambiguous
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 1.
See demo/us-ambiguous/report.md or demo/us-ambiguous/report.pdf for findings and manual checks.
```

## Check a list of labels

Use the [sample batch CSV](../examples/batch.csv) and its example transcripts from the root of a clone. Each sample row has a SKU and revision.
List label transcripts in a UTF-8 CSV with `market` (`us` or `ca`) and `label` columns. Relative label paths start from the CSV's directory. Quote paths with leading spaces to preserve them. Use optional `sku` and `revision` columns to identify each draft. A `version` column can also supply the revision. If both `revision` and `version` contain values, they must match. A field containing only whitespace counts as empty.

Headers are case-insensitive. Blank rows are ignored. Quote fields containing commas. If you include extra columns, keep each row the same width as the header and leave unused cells empty.

```sh
supplement-label-check batch examples/batch.csv --output-dir batch-report
```

```text
Labels checked: 4. Labels with missing text cues: 1. Labels with ambiguous matches: 1. Rows with errors: 0.
See batch-report/summary.csv or batch-report/summary.json.
```

Start with `summary.csv` to sort by SKU, revision or issue. Both summaries list the ruleset revision, cue counts, missing and ambiguous rule IDs, and transcript line numbers when there is evidence. The `review` count includes `ambiguous`.

Each row that fails validation or points to an unreadable transcript gets an error in both summaries. The other rows are still checked. An invalid header or CSV that cannot be parsed stops the batch.

Batch exit status is `0` when all labels are checked and have no missing or ambiguous cues, `1` when findings need follow-up for either reason, and `2` on an input or output error. Status `0` also covers batches whose only findings are advisory serving size and directions conflicts. A failed row gives status `2` even when summaries were written.

### Make a correction list

Use the [sample artwork list](../examples/artwork-list.csv) from the root of a clone.
Add `--corrections` to get one row per missing cue, ambiguous cue, or serving size and directions conflict. Include `SKU`, `Artwork Rev` (or `Revision`), `Supplier`, and `Artwork File` so the recipient can find the right proof. `Label` is the path to its text transcript.

```sh
supplement-label-check batch examples/artwork-list.csv --output-dir fixes --corrections
```

```text
Corrections found: 1. Labels checked: 1.
See fixes/corrections.csv.
```

The CSV identifies `DEMO-31`, revision `R03`, by its `Artwork File`, `DEMO-31_R03.pdf`, and quotes transcript lines `6, 12`. Check the approved dose before changing either line. A missing cue with no source line reads `No matching text`.

Use the default CSV to filter by supplier or rule. A correction row uses the transcript path in `Label` only when its `Artwork File` is blank. Fill in `Artwork File` for every proof and filter to the recipient's rows before sharing. Use `--format markdown` to write a shorter review table in `corrections.md`. For a Markdown handoff, run one list per supplier.

Populated CSV reports omit columns with no values. The command exits with `0` for an empty list, `1` when there are corrections, and `2` if an input or output fails. Fix any input errors and rerun to get the full list.

## Compare a proof with approved specs

Use the [sample proof](../examples/spec-draft.csv) and [approved specs](../examples/spec-approved.csv) from the root of a clone.
Use two UTF-8 CSVs for the same run. Both need `SKU`, `Ingredient ID`, `Amount per Serving`, `Unit`, and `Net Contents (capsules)`. Include `Ingredient` for the ingredient name. Each SKU and revision can have several ingredients. Enter the capsule count once or repeat the same number on its ingredient rows.

Put `Artwork Rev` in the proof, or use `--artwork-register` with the path to a CSV containing `SKU` and `Artwork Rev`. If the register lists more than one revision for a SKU, put the revision on the proof rows too. Including `Artwork Rev` in the approved table matches by revision. Without it, the same approved spec applies to every proof revision of that SKU. Add `Supplier`, `Artwork File`, and `Artwork Date` in the proof or register to carry them into the report. Dates are copied as text in the format you supplied.

Headers ignore case and extra spaces. Blank rows are skipped. Write decimals with a point and quote grouped numbers such as `"1,250.5"`. The comparison uses exact decimal values and unit text, ignoring case and extra spaces in units. It reports blank proof values and ingredients missing from either input. Use the same units in both inputs.

For an ingredient with an amount or unit difference, `%DV Change` shows the corresponding change when both inputs give a numeric `%DV`, such as `19` or `19%`. Add `--check-dv` to also report changes in %DV alone. The check uses the numbers supplied in the two files and skips the comparison if either value is blank or nonnumeric.

```sh
supplement-label-check compare-specs examples/spec-draft.csv examples/spec-approved.csv --output-dir spec-report
```

```text
Differences found: 2. SKU and revision pairs affected: 1.
See spec-report/spec-differences.csv.
```

**Revision** R03 · **Artwork File** DEMO-07_R03.pdf

| SKU | Item | Problem | Proof | Approved | %DV Change |
| --- | --- | --- | --- | --- | --- |
| DEMO-07 | CA-01 Calcium (Amount per Serving) | Amount differs | 250 mg | 200 mg | 19% to 15% |
| DEMO-07 | Net Contents | Count differs | 90 capsules | 60 capsules | |

The default CSV gives ingredient IDs, artwork details, match columns, and source CSV names and row numbers. It omits columns with no values when there are differences. Use `--format markdown` to write a shorter review table in `spec-differences.md`. To keep leading zeros in Excel, import the ID columns as Text. The command exits with `0` for an empty comparison table, `1` for differences, and `2` for input or output errors.

### Check a weekly proof list

Pass the proof export, the full approved master, and `--scope` with a UTF-8 CSV listing the proofs due that week. Use one row per `SKU` and `Artwork Rev`. Add `Supplier` and `Artwork File` to identify missing proofs in the report. The list defines the scope.

Proofs must match both keys in the list after trimming spaces. If the proof export has no revision, use `--artwork-register` with the register of proofs received. Approved specs match by SKU, or by SKU and artwork revision if the master has an `Artwork Rev` column. Add `Approved Spec ID` to the master to carry its spec number into the report. The proof and master may also use `Bottle Count` for the number of capsules.

The scope report includes only listed pairs. It gives one row for each missing proof and includes changes in supplied numeric `%DV`. The CSV gives units alongside the values. Use `--format markdown` to write the review in Markdown. The command writes one file. Status `1` covers differences and missing proofs.

Run this example from the root of a clone. All three inputs contain synthetic data. [Proof export](../examples/spec-draft.csv) · [Approved master](../examples/weekly-approved.csv) · [Expected proofs](../examples/weekly-scope.csv)

```sh
supplement-label-check compare-specs examples/spec-draft.csv examples/weekly-approved.csv --scope examples/weekly-scope.csv --output-dir demo/weekly-specs
```

```text
Differences found: 3. Expected proofs missing: 1. SKU and revision pairs affected: 3.
See demo/weekly-specs/spec-differences.csv.
```

For `DEMO-07/R03`, `AS-DEMO-07-02` lists 200 mg of calcium at 15% DV and 60 capsules per bottle. The proof shows 250 mg at 19% DV and 90 capsules per bottle. For `DEMO-12/R03`, only %DV changes, from 1042% to 1000%. The report lists `DEMO-18/R04` as `Proof not received`.

#### Prepare the three CSV exports

Rename the export headings to the CSV headings below, then save the proof export, approved master, and due list as UTF-8 CSV files. Export headings vary by system.

| Export | Common export heading | CSV heading |
| --- | --- | --- |
| All three | Item No | SKU |
| Proof export and due list | Proof Rev | Artwork Rev |
| Proof export and due list | Proof File | Artwork File |
| Proof export and due list | Supplier Name | Supplier |
| Proof export and approved master | Component Code | Ingredient ID |
| Proof export and approved master | Component Name | Ingredient |
| Proof export and approved master | Declared / Serving | Amount per Serving |
| Proof export and approved master | UoM | Unit |
| Proof export and approved master | Label %DV | %DV |
| Proof export and approved master | Pack Count | Bottle Count |
| Approved master | Spec No | Approved Spec ID |
| Approved master, if revision-specific | Approved Rev | Artwork Rev |
| Due list | Proof Due | Due Date |

Keep SKU and revision columns as text to preserve leading zeros. Use one due-list row per SKU and revision. Keep each amount separate from its unit, such as `400` and `mcg DFE`. Use the same units in the proof and approved master.

#### Report weekly proof status

Add `--proof-status` to the weekly comparison to get one row per expected SKU and revision. The comparison checks ingredients, amounts per serving and their units, capsules per bottle, and supplied numeric %DV. Include `Due Date` in the due list to carry the deadline into the report. Use `YYYY-MM-DD`, `YYYY/M/D`, or US month-first `M/D/YYYY` or `M-D-YYYY`. The report writes dates as `YYYY-MM-DD`.

The report uses the supplier and artwork file from the due list when supplied. For a received proof, blank values can come from the proof export or artwork register. For a missing proof, `Artwork File` is the expected file from the due list. Import identifier columns as Text in Excel to keep leading zeros.

Run this example from the root of a clone. The three inputs contain synthetic data. [Proof export](../examples/status-proof.csv) · [Approved master](../examples/weekly-approved.csv) · [Due list](../examples/status-scope.csv)

```sh
supplement-label-check compare-specs examples/status-proof.csv examples/weekly-approved.csv --scope examples/status-scope.csv --proof-status --output-dir demo/weekly-status
```

```text
Proofs due: 3. No differences in compared fields: 1. Differences found: 1. Proofs not received: 1.
See demo/weekly-status/proof-status.csv.
```

```csv
SKU,Revision,Supplier,Artwork File,Approved Spec ID,Due Date,Status
DEMO-07,R03,Sample Supplier A,DEMO-07_R03.pdf,AS-DEMO-07-02,2026-12-10,Differences found
DEMO-18,R04,Sample Supplier C,DEMO-18_R04.pdf,AS-DEMO-18-03,2026-12-10,Proof not received
DEMO-99,R02,Sample Supplier D,DEMO-99_R02.pdf,AS-DEMO-99-01,2026-12-11,No differences in compared fields
```

Use `--format markdown` to write `proof-status.md` with the input file names and comparison settings above the table. Each run writes one file. The report omits optional columns that are blank in every row.

A received proof without a matching approved spec shows `Differences found`. Use the weekly difference report to see the specific problem. The status command exits with `0` when all expected proofs match on the compared fields, `1` for differences or missing proofs, and `2` for input or output errors. Review the artwork before signing off.

## Compare the serving size with the directions

The check flags different fixed counts of tablets or capsules in the declared serving and the directions for one dose. It reads English and French wording and skips ranges and unclear doses. When it recognizes a divided daily total, the single-label terminal output and reports explain why the comparison was skipped.

Run this synthetic example from the root of a clone.

```sh
supplement-label-check us examples/inputs/us-serving-dose-mismatch.txt --output-dir dose
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 0. Serving size and directions conflicts: 1.
See dose/report.md or dose/report.pdf for findings and manual checks.
```

Use `--details` to show both excerpts in the terminal.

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

Both reports include the excerpts. In a batch with a conflict, `issue_lines` lists `SERVING-DOSE-MISMATCH`, and `serving_dose_mismatch` gives both excerpts and their line numbers.

## Check a label record from NIH

Follow the [NIH case study](case-dsld.md) to download a label record, prepare its transcript and check the report.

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

The US report finds the Amount Per Serving heading at line 4 and flags a missing Serving Size cue. Compare the serving size and per-serving amounts with the original artwork and product directions. `First cue match` identifies qualifying evidence. `Partial cue evidence` identifies a matching part of a missing cue, and `Evidence for manual review` points to uncertain or conflicting context. In the complete Canadian example, the ingredient heading and its quantity span lines 10–11. Send the report, transcript and original artwork together to support that review. [US serving size finding](../examples/reports/us-gaps.md#rule-us-serving-size)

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

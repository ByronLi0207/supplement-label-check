# Supplement Label Check guide

Installation, single label and batch checks, serving size and directions, and how to read the reports.

## Overview

Save the label text of a US dietary supplement or Canadian natural health product as a plain text file, called a transcript. The tool writes a report in Markdown and PDF. A cue is text the tool looks for, such as a `Serving Size` heading or a lot number.

Each finding shows what is missing or what you need to check. It links to the official source and gives the date it was consulted. When the tool finds matching text, the report shows the line numbers for the first match. Use the report to organize your review before handing the label and product records to a qualified reviewer. After installation, the checker runs offline on your computer. When the serving size and directions conflict, the reports and batch summaries quote both parts of the label.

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

Canadian transcripts may use English, French or both. The checker recognizes slash (`/`) and vertical bar (`|`) separators in supported English/French heading pairs, in either language order. For US transcripts, the first recognizable `Supplement Facts` section supplies the serving-size and amount-heading checks. Review any additional facts sections against the artwork.

If the US Supplement Facts panel is available only as an image, put `[Supplement Facts image]` on its own line. The report will ask you to check the panel by eye.

Run commands that use `examples/` from the root of a clone. Choose a fresh output directory for each run.

### Check a Canadian label

Use `ca` for a Canadian label. English and French text can appear on the same label.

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

Each command writes `report.md` and `report.pdf` to the output folder. If either file already exists, the command stops with an error and leaves the existing reports in place. Choose a different folder. The command can succeed even when the reports show missing or unclear text. See [Exit codes for scripts](#exit-codes-for-scripts) if you run the tool from a script.

### Check an artwork export

Pass a CSV (UTF-8 or UTF-16 with a byte-order mark) or an XLSX file with one label field per row. The checker reads the first worksheet of an XLSX file, ignores extra columns, and names the columns it used in the terminal and both reports. Exact `panel` and `text` headings take precedence over aliases such as `Panel Name` and `Artwork Text`.

Store panel names and label copy as text in XLSX files. Evidence line numbers refer to the assembled transcript, including any panel headings the checker adds.

For US labels, the report calls out missing warning text when it recognizes iron in a solid oral supplement, missing DSHEA disclaimer text when it recognizes a structure/function claim, and wording that may be a disease claim. Use the cited evidence lines to check the wording and the original artwork. [Iron warnings, 21 CFR 101.17(e)](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-A/section-101.17#p-101.17(e)), [Claims and disclaimers, 21 CFR 101.93](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-F/section-101.93).

```sh
supplement-label-check us examples/inputs/us-iron-artwork.csv --output-dir demo/us-iron-artwork --details
```

```text
Checks with no matching text: 2. Checks with ambiguous matches: 1. Serving size and directions conflicts: 1.
Artwork columns used were 'Panel Name' for panel and 'Artwork Text' for text.
See demo/us-iron-artwork/report.md or demo/us-iron-artwork/report.pdf for findings and manual checks.
Serving size (line 9):
Serving Size: 2 Capsules
Directions (line 16):
Directions: Take 3 capsules daily.
```

In `report.md`, `US-IRON-WARNING` points to line 12, `US-STRUCTURE-FUNCTION-DISCLAIMER` to line 5, and `US-DISEASE-CLAIM` to line 6.

For a single-label XLSX check, use `--worksheet` with the exact tab title when the label is on another tab. The selected title appears in the terminal and both reports.

```sh
supplement-label-check us examples/inputs/us-release-workbook.xlsx --worksheet "US Release" --review-id US-R07 --output-dir demo/us-release --details
```

```text
Checks with no matching text: 0. Checks with ambiguous matches: 0. Serving size and directions conflicts: 1.
Artwork worksheet used was 'US Release'. Artwork columns used were 'panel' for panel and 'text' for text.
See demo/us-release/report.md or demo/us-release/report.pdf for findings and manual checks.
Serving size (line 6):
Serving Size: 2 Capsules
Directions (line 12):
Directions: Adults take 3 capsules with a meal.
```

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

Add `--artwork-exports` to read `.csv` and `.xlsx` paths in `Label` using the [artwork export format](#check-an-artwork-export). The same list can include plain text transcripts, and exact `panel` and `text` headings still take precedence over aliases.

For scheduled reviews, add `--fail-on-dose-conflict` to return exit code `1` for a serving size and directions conflict. Input errors still return `2`. [Sample review queue](../examples/weekly-dose-queue.csv)

```sh
status=0
supplement-label-check batch examples/weekly-dose-queue.csv --output-dir dose-queue --fail-on-dose-conflict || status=$?
printf 'Batch exit: %s\n' "$status"
```

```text
Labels checked: 2. Labels with missing text cues: 0. Labels with ambiguous matches: 0. Rows with errors: 0. Labels with serving size and directions conflicts: 1.
See dose-queue/summary.csv or dose-queue/summary.json.
Batch exit: 1
```

See [Exit codes for scripts](#exit-codes-for-scripts) if you run the tool from a script.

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

When the CSV lists corrections, it leaves out columns with no values. Fix any input errors and rerun to get the full list. See [Exit codes for scripts](#exit-codes-for-scripts) if you run the tool from a script.

For a [sample print queue](../examples/print-queue/weekly-print-queue.csv) with two artwork exports, run this from the root of a clone.

```sh
supplement-label-check batch examples/print-queue/weekly-print-queue.csv --output-dir print-fixes --artwork-exports --corrections
```

```text
Corrections found: 1. Labels checked: 2.
See print-fixes/corrections.csv.
```

`Artwork Source` names the export and gives the first physical line of each CSV record or the XLSX worksheet row that contains matching copy. The correction for `004730_R06.pdf` shows `004730_R06_copy.csv (rows 5, 11)` in that column.

With `--artwork-exports`, put the exact XLSX tab name in the optional `Worksheet` column of the [batch list](../examples/carton-prepress/weekly-prepress.csv). Quote names with leading spaces. An empty worksheet field uses the first tab for XLSX or the usual reader for other file types. The correction for `008402_R08.pdf` shows `week-50-copy.xlsx, worksheet 'Carton A R08' (rows 5, 10)`.

```sh
supplement-label-check batch examples/carton-prepress/weekly-prepress.csv --output-dir carton-fixes --artwork-exports --corrections
```

```text
Corrections found: 1. Labels checked: 2.
See carton-fixes/corrections.csv.
```

For receiving inspection, include `Lot Number` in the batch list to identify the affected inventory lot in CSV and Markdown corrections. The legacy `Lot` heading is used only if the `Lot Number` heading is absent. [Sample receiving list](../examples/warehouse-receiving/weekly-receipts.csv)

```sh
supplement-label-check batch examples/warehouse-receiving/weekly-receipts.csv --corrections --output-dir receiving-fixes
```

```text
Corrections found: 1. Labels checked: 2.
See receiving-fixes/corrections.csv.
```

```csv
SKU,Revision,Lot Number,Supplier,Artwork File,Rule,Problem,Label Text
006204,R07,000742,Sample North Supply,006204_R07.pdf,CA-05,Missing text cue for Expiry date,No matching text
```

## Compare a proof with approved specs

Use the [sample proof](../examples/spec-draft.csv) and [approved specs](../examples/spec-approved.csv) from the root of a clone.
Use two UTF-8 CSVs for the same run. Both need `SKU`, `Ingredient ID`, `Amount per Serving`, `Unit`, and `Net Contents (capsules)`. Include `Ingredient` for the ingredient name. Each SKU and revision can have several ingredients. Enter the capsule count once or repeat the same number on its ingredient rows.

To check capsules per serving, add `Serving Size (capsules)` to both files. Use a positive whole number once per SKU and revision or repeat it on the ingredient rows. If either file has the column, a matched pair with a blank serving size is flagged. If both files omit the column, the comparison skips serving size.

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

The default CSV gives ingredient IDs, artwork details, match columns, and source CSV names and row numbers. It omits columns with no values when there are differences. Use `--format markdown` to write a shorter review table in `spec-differences.md`. To keep leading zeros in Excel, import the ID columns as Text. See [Exit codes for scripts](#exit-codes-for-scripts) if you run the tool from a script.

### Check a weekly proof list

Pass the proof export, the full approved master, and `--scope` with a UTF-8 CSV listing the proofs due that week. Use one row per `SKU` and `Artwork Rev`. Add `Supplier` and `Artwork File` to identify missing proofs in the report. The list defines the scope.

Proofs must match both keys in the list after trimming spaces. If the proof export has no revision, use `--artwork-register` with the register of proofs received. Approved specs match by SKU, or by SKU and artwork revision if the master has an `Artwork Rev` column. Add `Approved Spec ID` to the master to carry its spec number into the report. The proof and master may also use `Bottle Count` for the number of capsules.

`Artwork Rev` takes precedence over revision aliases, and `Net Contents (capsules)` takes precedence over `Bottle Count`, even if a cell in the preferred column is blank. This allows the [sample release exports](../examples/release-exports/) to carry legacy columns alongside the current revision and count.

```sh
supplement-label-check compare-specs examples/release-exports/proof.csv examples/release-exports/approved.csv --scope examples/release-exports/due.csv --weekly-handoff --output-dir demo/release-handoff
```

```text
Proofs due: 2. No differences in compared fields: 1. Differences found: 1. Proofs not received: 0. Approved specs missing: 0.
See demo/release-handoff/proof-status.csv and demo/release-handoff/spec-differences.csv.
```

The scope report includes only listed pairs. It gives one row for each missing proof and includes changes in supplied numeric `%DV`. The CSV gives units alongside the values. Use `--format markdown` to write the review in Markdown. The command writes one file.

Run this example from the root of a clone. All three inputs contain synthetic data. [Proof export](../examples/spec-draft.csv), [Approved master](../examples/weekly-approved.csv), [Expected proofs](../examples/weekly-scope.csv).

```sh
supplement-label-check compare-specs examples/spec-draft.csv examples/weekly-approved.csv --scope examples/weekly-scope.csv --output-dir demo/weekly-specs
```

```text
Differences found: 3. Expected proofs missing: 1. SKU and revision pairs affected: 3.
See demo/weekly-specs/spec-differences.csv.
```

For `DEMO-07/R03`, `AS-DEMO-07-02` lists 200 mg of calcium at 15% DV and 60 capsules per bottle. The proof shows 250 mg at 19% DV and 90 capsules per bottle. For `DEMO-12/R03`, only %DV changes, from 1042% to 1000%. The report lists `DEMO-18/R04` as `Proof not received`.

#### Prepare the three CSV exports

Export the proof, approved master, and due list as UTF-8 CSV files. Export headings vary by system. Use the table below to rename the headings or save a column map to reuse each week.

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
| Proof export and approved master | Capsules / Serving | Serving Size (capsules) |
| Approved master | Spec No | Approved Spec ID |
| Approved master, if revision-specific | Approved Rev | Artwork Rev |
| Due list | Proof Due | Due Date |

Keep SKU and revision columns as text to preserve leading zeros. Use one due-list row per SKU and revision. Keep each amount separate from its unit, such as `400` and `mcg DFE`. Use the same units in the proof and approved master.

Copy the [sample column map](../examples/weekly-column-map.csv) and set one row per heading you want to keep. Use `proof`, `approved`, or `scope` in `Export`. Copy the export heading and its punctuation into `Source Column` and use the comparison heading in `CSV Column`. The command matches headings regardless of case or extra spaces and skips unmapped columns. It keeps the ID text, removes thousands separators from numbers, and writes due dates as `YYYY-MM-DD`.

Run this from the root of a clone with the synthetic [proof export](../examples/weekly-raw-proof.csv), [approved master](../examples/weekly-raw-approved.csv), and [due list](../examples/weekly-raw-scope.csv).

```sh
supplement-label-check prepare-specs examples/weekly-raw-proof.csv examples/weekly-raw-approved.csv examples/weekly-raw-scope.csv --column-map examples/weekly-column-map.csv --output-dir demo/prepared
```

```text
Rows prepared. Proof: 4. Approved: 4. Due list: 4.
See demo/prepared/proof.csv, demo/prepared/approved.csv, demo/prepared/scope.csv.
```

In `proof.csv`, SKU `004226` keeps its leading zeros and the quoted `"1,250.5"` becomes `1250.5` in the amount column.

Add `--day-first-dates` for a [due list](../examples/weekly-day-first-scope.csv) that uses `D/M/YYYY` throughout, with optional year-first dates. In this example, `08/01/2027` becomes `2027-01-08` in the handoff. By default, dates with the year last are read month first.

```sh
supplement-label-check prepare-specs examples/weekly-raw-proof.csv examples/weekly-raw-approved.csv examples/weekly-day-first-scope.csv --column-map examples/weekly-column-map.csv --day-first-dates --output-dir demo/day-first-prepared
supplement-label-check compare-specs demo/day-first-prepared/proof.csv demo/day-first-prepared/approved.csv --scope demo/day-first-prepared/scope.csv --weekly-handoff --output-dir demo/day-first-handoff
```

```text
Rows prepared. Proof: 4. Approved: 4. Due list: 2.
See demo/day-first-prepared/proof.csv, demo/day-first-prepared/approved.csv, demo/day-first-prepared/scope.csv.
Proofs due: 2. No differences in compared fields: 1. Differences found: 0. Proofs not received: 1. Approved specs missing: 0.
See demo/day-first-handoff/proof-status.csv and demo/day-first-handoff/spec-differences.csv.
```

For comma-delimited exports that use a decimal comma in both the proof and approved files, add `--decimal-comma` and quote cells containing a comma. Space-grouped thousands are accepted, and the prepared CSVs use decimal points for amounts, counts, and numeric %DV.

```sh
supplement-label-check prepare-specs examples/french-formulation/proof.csv examples/french-formulation/approved.csv examples/french-formulation/due.csv --column-map examples/french-formulation/column-map.csv --decimal-comma --output-dir demo/french-prepared
```

```text
Rows prepared. Proof: 2. Approved: 2. Due list: 2.
See demo/french-prepared/proof.csv, demo/french-prepared/approved.csv, demo/french-prepared/scope.csv.
```

#### Report weekly proof status

Add `--proof-status` to the weekly comparison to get one row per expected SKU and revision. The comparison checks ingredients, amounts per serving and their units, capsules per bottle, supplied capsules per serving, and supplied numeric %DV. Include `Due Date` in the due list to carry the deadline into the report. Use `YYYY-MM-DD`, `YYYY/M/D`, or US month-first `M/D/YYYY` or `M-D-YYYY`. For day-first dates, use `prepare-specs --day-first-dates` to produce an ISO date. The report writes dates as `YYYY-MM-DD`.

The report uses the supplier and artwork file from the due list when supplied. For a received proof, blank values can come from the proof export or artwork register. For a missing proof, `Artwork File` is the expected file from the due list. Import identifier columns as Text in Excel to keep leading zeros.

Run this example from the root of a clone. The three inputs contain synthetic data. [Proof export](../examples/status-proof.csv), [Approved master](../examples/weekly-approved.csv), [Due list](../examples/status-scope.csv).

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

A received proof without a matching approved spec shows `Approved specs missing`. Use the weekly difference report to see what changed in received proofs with approved specs. Review the artwork before signing off. See [Exit codes for scripts](#exit-codes-for-scripts) if you run the tool from a script.

#### Write both weekly handoff tables

Use `--weekly-handoff` with `--scope` to write both reports in the same run. Join the tables on `SKU` and `Revision`. Filter the status table for `Proof not received` to follow up with suppliers and `Approved specs missing` to ask for the approved master record. Use the difference rows with proof and approved values to review corrections. Exit code `1` means both reports were written and contain items to follow up.

Run this after the [export preparation example](#prepare-the-three-csv-exports). The prepared files include `Serving Size (capsules)` on both sides.

```sh
supplement-label-check compare-specs demo/prepared/proof.csv demo/prepared/approved.csv --scope demo/prepared/scope.csv --weekly-handoff --output-dir demo/weekly-handoff
```

```text
Proofs due: 4. No differences in compared fields: 1. Differences found: 1. Proofs not received: 1. Approved specs missing: 1.
See demo/weekly-handoff/proof-status.csv and demo/weekly-handoff/spec-differences.csv.
```

`spec-differences.csv` lists three items to follow up. For `004226/R04`, the serving size differs, and the calcium amount and bottle count agree.

```csv
SKU,Revision,Supplier,Artwork File,Approved Spec ID,Item,Problem,Proof,Approved
004218,R01,Sample Supplier C,004218_R01.pdf,AS-004218-01,Artwork,Proof not received,,
004226,R04,Sample Supplier A,004226_R04.pdf,AS-004226-01,Capsules per Serving,Serving size differs,1 capsule,2 capsules
004244,R02,Sample Supplier D,004244_R02.pdf,,Artwork,Approved specs missing,,
```

In `proof-status.csv`, `004226/R04` shows `Differences found` and `004244/R02` shows `Approved specs missing`. Each CSV has a UTF-8 byte order mark for Excel. Import IDs as Text to keep leading zeros. Use `--format markdown` to write the two reports as Markdown with the sources, comparison settings, and version above each table. Pick a fresh output directory for each run.

## Compare the serving size with the directions

For US labels, a package count such as `60 Capsules` paired with `Serving Size 500 mg` triggers manual review. The report points to both lines. Check the directions for the amount taken on one occasion and state it in a unit that fits the product, such as `1 capsule (500 mg)`. The checker uses recognized package counts for this flag. Verify the serving unit against the artwork on every label. [21 CFR 101.36(b)(1)(i)](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-C/section-101.36)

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
Another worked case checks a [Canadian licence record from Health Canada](case-lnhpd.md). A third case checks a [US supplement listing from DailyMed](case-dailymed.md).

## Example results

All examples are fictional, including the Canadian product number (NPN). The complete examples have matching text for every check the tool runs automatically. A person still needs to do the other checks, including reviewing the required English and French information on Canadian labels. The examples with gaps leave out some text on purpose. The US serving-size walkthrough has one unclear match among its 12 manual checks.

| Market and example | Cue found | Cue not found | Manual review | Input | Generated reports |
| --- | ---: | ---: | ---: | --- | --- |
| Canada, complete | 9 | 0 | 13 | [Text](../examples/inputs/ca-complete.txt) | [Markdown](../examples/reports/ca-complete.md), [PDF](../examples/reports/ca-complete.pdf) |
| Canada, with gaps | 0 | 9 | 13 | [Text](../examples/inputs/ca-gaps.txt) | [Markdown](../examples/reports/ca-gaps.md), [PDF](../examples/reports/ca-gaps.pdf) |
| Canada, bilingual walkthrough | 3 | 6 | 13 | [Text](../examples/inputs/ca-bilingual.txt) | [Markdown](../examples/reports/ca-bilingual.md), [PDF](../examples/reports/ca-bilingual.pdf) |
| United States, complete | 6 | 0 | 11 | [Text](../examples/inputs/us-complete.txt) | [Markdown](../examples/reports/us-complete.md), [PDF](../examples/reports/us-complete.pdf) |
| United States, with gaps | 2 | 4 | 11 | [Text](../examples/inputs/us-gaps.txt) | [Markdown](../examples/reports/us-gaps.md), [PDF](../examples/reports/us-gaps.pdf) |
| United States, ambiguous serving size | 5 | 0 | 12 | [Text](../examples/inputs/us-ambiguous.txt) | [Markdown](../examples/reports/us-ambiguous.md), [PDF](../examples/reports/us-ambiguous.pdf) |

## Reading a report

| Result | Interpretation |
| --- | --- |
| Cue found | The tool found matching text. Check the first match in context. |
| Cue not found | The tool found no matching text for this check. Check the artwork, other wording, and whether the rule applies before editing the label. |
| Manual review | Check unclear text, potentially problematic claims, artwork, product records or details about where the product is sold. |

The manual-review count includes unclear matches and routine checks. Use the links in these sections to open individual findings.

1. Start with **Check applicability first** to work out which rules apply to this product.
2. Use **Follow-up at a glance** if the report flags missing or unclear text.
3. Use **Manual check index** for checks that need the artwork or product records.

When a finding points to lines in the transcript, it uses one of these labels.

- **First cue match** or **First cue matches** shows where the tool first found the text it was looking for.
- **Partial cue evidence** points to text that matches only part of what the tool was looking for.
- **Evidence for manual review** points to text that is unclear or conflicting.

These transcript lines are the source of the US example above. Line numbers are shown for reference.

```text
3  Supplement Facts
4  Amount Per Serving
5  Magnesium (as magnesium citrate)    120 mg
```

The US report finds the Amount Per Serving heading at line 4 and flags the missing Serving Size text. Compare the serving size and per-serving amounts with the original artwork and product directions. Send the report, transcript and original artwork together to support that review. [US serving size finding](../examples/reports/us-gaps.md#rule-us-serving-size)

## What is checked

| Market | Rules | Elements looked for in the text |
| --- | ---: | --- |
| United States | 17 plus conditional claim checks | statement of identity, net quantity, Supplement Facts title, serving size, per-serving heading, adverse event contact, iron warning and claim wording |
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

## For maintainers

### Exit codes for scripts

| Command | `0` | `1` | `2` |
| --- | --- | --- | --- |
| `us` or `ca` | Both reports were written, even if they list findings. | Unused. | Input or output error. |
| `batch` | All labels were checked without a finding that triggers review. | At least one label had missing or unclear text, or `--fail-on-dose-conflict` was set and a label had a serving size and directions conflict. | Input or output error, including a failed row even if the command wrote the summaries. |
| `batch --corrections` | The correction list is empty. | The list has at least one correction. | Input or output error. |
| `compare-specs` | The difference table is empty. | The table lists differences or, with `--scope`, missing proofs. | Input or output error. |
| `compare-specs --proof-status` or `--weekly-handoff` (with `--scope`) | All expected proofs match on the fields checked. | The status report lists differences, missing proofs, or missing approved specs. | Input or output error. |
| `prepare-specs` | All three prepared CSVs were written. | Unused. | Input or output error. |

# Supplement Label Check: Offline screening of draft supplement labels

<img src="docs/portfolio/cover.png" width="540" alt="Fictional US supplement label: 2 cues found, 4 cues not found, and 11 manual-review items">

<sub>Checklist results from the fictional US dietary supplement transcript.</sub>

Supplement Label Check screens draft Canadian natural health product and US dietary supplement label transcripts offline. It writes Markdown and PDF reports with source links and line references when a cue is found. The fictional US demo found **2 of 6 text cues**, flagged **4 as missing**, and listed **11 items for manual review**. [Markdown report](examples/reports/us-gaps.md) · [PDF report](examples/reports/us-gaps.pdf)

## Install and run the fictional US demo

Run these commands from the checkout on macOS or Linux with Python 3.9 or later and [uv](https://docs.astral.sh/uv/getting-started/installation/). See [Installation](#installation) for Windows setup.

```sh
uv venv
uv pip install --python .venv/bin/python .
.venv/bin/supplement-label-check us examples/inputs/us-gaps.txt --output-dir demo/portfolio-us
```

Open `demo/portfolio-us/report.md` or `demo/portfolio-us/report.pdf` to review the findings and sources. Use a fresh `--output-dir` for each run.

[Reading a report](#reading-a-report) · [Validation](#test-and-verify) · [Scope and limits](#scope-and-limits) · [Citation and license](#citation-and-license)

<details>
<summary>Reproduce the cover</summary>

Run from the repository root. The script reads the counts from the committed Markdown report.

```sh
uv run --no-project --python 3.9 --with 'matplotlib==3.9.4' --with 'Pillow==11.3.0' python docs/portfolio/make_cover.py
```

</details>

## Overview

Supplement Label Check turns a plain-text Canadian natural health product or US dietary supplement label into a source-linked gap report in Markdown and PDF.

Use it to organize a draft label review before handing the label and product records to a qualified reviewer. Each finding shows what to check and the official source and date consulted. The report includes line ranges for the first qualifying evidence when available. The checker runs locally after installation. It sends no label text across the network and does not copy label text into the reports.

The fictional US report finds the **Amount Per Serving** heading at **line 4**. It flags the **Serving Size** cue as missing so a reviewer can compare the directions with the original label. [Markdown report](examples/reports/us-gaps.md) · [Full PDF](examples/reports/us-gaps.pdf)

![Fictional US report excerpt with the missing serving size, matched amount heading at line 4, and its official sources](examples/reports/us-gaps-preview.svg)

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

```sh
supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps
supplement-label-check us examples/inputs/us-gaps.txt --output-dir demo/us-gaps
```

Each command writes `report.md` and `report.pdf` to its output directory. Use a separate output directory for each label. The CLI preserves any existing report files. A successful exit means that both reports were generated. Findings are in the reports.

Both formats show the installed tool version and the ruleset revision. To pair them with a transcript revision, add `--review-id draft-04` with a non-sensitive identifier. Use 1 to 32 ASCII letters, digits, hyphens or underscores, starting with a letter or digit.

Run the four base examples with one command from the repository root:

```sh
python examples/run_demo.py
```

To add the two walkthroughs below, use `python examples/run_demo.py --include-bilingual --include-ambiguous --output-dir demo/all-cases`. To rerun a demonstration, choose a fresh directory with `--output-dir` or pass `--overwrite` to replace the previous demo reports.

### Bilingual Canadian walkthrough

Generate a fictional transcript with English-first and French-first headings, both heading separators and wrapped declarations. Open `demo/ca-bilingual/label.txt` alongside the reports to follow the ingredient evidence at lines 5–7 and the directions evidence at lines 9–11. [Transcript generator](examples/bilingual_label.py), [Expected Markdown report](examples/reports/ca-bilingual.md), [Expected PDF report](examples/reports/ca-bilingual.pdf).

```sh
python examples/bilingual_label.py demo/ca-bilingual/label.txt
supplement-label-check ca demo/ca-bilingual/label.txt --output-dir demo/ca-bilingual
```

### Ambiguous US serving size

Line 6 of the fictional transcript gives the serving size as `1 g (500 mg)`. The report flags the conflicting quantities for manual review, points to line 6 and cites 21 CFR 101.36(b)(1)(i). [Transcript](examples/inputs/us-ambiguous.txt), [Serving-size finding and sources](examples/reports/us-ambiguous.md#rule-us-serving-size), [Full PDF](examples/reports/us-ambiguous.pdf).

```sh
supplement-label-check us examples/inputs/us-ambiguous.txt --output-dir demo/us-ambiguous
```

## Example results

All examples are fictional. The two cue-complete fixtures contain the cues checked in their respective lists. Their reports still require human review, including bilingual content for Canada. The Canadian sample NPN is a fictional placeholder. The gap fixtures omit selected cues on purpose. The US serving-size walkthrough has one ambiguous cue among its 12 manual-review items.

| Market and example | Cue found | Cue not found | Manual review | Input | Generated reports |
| --- | ---: | ---: | ---: | --- | --- |
| Canada, cue-complete | 9 | 0 | 13 | [Text](examples/inputs/ca-complete.txt) | [Markdown](examples/reports/ca-complete.md) · [PDF](examples/reports/ca-complete.pdf) |
| Canada, with gaps | 0 | 9 | 13 | [Text](examples/inputs/ca-gaps.txt) | [Markdown](examples/reports/ca-gaps.md) · [PDF](examples/reports/ca-gaps.pdf) |
| Canada, bilingual walkthrough | 3 | 6 | 13 | [Transcript generator](examples/bilingual_label.py) | [Markdown](examples/reports/ca-bilingual.md) · [PDF](examples/reports/ca-bilingual.pdf) |
| United States, cue-complete | 6 | 0 | 11 | [Text](examples/inputs/us-complete.txt) | [Markdown](examples/reports/us-complete.md) · [PDF](examples/reports/us-complete.pdf) |
| United States, with gaps | 2 | 4 | 11 | [Text](examples/inputs/us-gaps.txt) | [Markdown](examples/reports/us-gaps.md) · [PDF](examples/reports/us-gaps.pdf) |
| United States, ambiguous serving size | 5 | 0 | 12 | [Text](examples/inputs/us-ambiguous.txt) | [Markdown](examples/reports/us-ambiguous.md) · [PDF](examples/reports/us-ambiguous.pdf) |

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

The reviewer can use the line 4 reference to locate the panel and compare the serving size and per-serving amounts with the original artwork and product directions. `First cue match` identifies qualifying evidence. `Partial cue evidence` identifies a matching part of a missing cue, and `Evidence for manual review` points to uncertain or conflicting context. In the complete Canadian example, the ingredient heading and its quantity span lines 10–11. Send the report, transcript and original artwork together to support that review. [US serving size finding](examples/reports/us-gaps.md#rule-us-serving-size)

## Scope and limits

**This tool supports self-checking and provides no legal or regulatory advice. A qualified person should review the product and original label before market launch.** A report cannot establish compliance. Matching is heuristic and can miss alternate wording or match a cue in the wrong context. A text transcript cannot demonstrate artwork placement, formatting, legibility, factual accuracy or authorization. The checklist covers selected federal requirements and cannot assess every product-specific, state or provincial requirement.

- **Canada** uses selected checks from the amended Natural Health Products Regulations and Health Canada guidance. The report calls out transition arrangements, Product Facts Table applicability and bilingual presentation for manual review. Compare claims, directions and risk statements with the product licence. [Health Canada labelling guidance](https://www.canada.ca/en/health-canada/services/drugs-health-products/natural-non-prescription/legislation-guidelines/guidance-documents/labelling.html)
- **United States** uses selected Supplement Facts checks under 21 CFR 101.36 and selected adjacent label elements from FDA guidance. Ingredient classification, reference values, exemptions, claims and format require manual review. Consult the current regulation alongside the FDA guide. [21 CFR 101.36](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-C/section-101.36), [FDA Dietary Supplement Labeling Guide, Chapter IV](https://www.fda.gov/food/dietary-supplements-guidance-documents-regulatory-information/dietary-supplement-labeling-guide-chapter-iv-nutrition-labeling)

## Test and verify

With the virtual environment active, upgrade pip before installing the development dependencies. Older pip versions bundled with Python 3.9 can fail to install this project in editable mode.

```sh
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
sh scripts/check.sh
```

The check script uses a POSIX shell. In PowerShell, run its Python commands in order.

```powershell
python -m pytest -q
python examples/run_demo.py --check
python scripts/check_cjk.py
```

The demo check verifies the four base examples and both walkthroughs, including their Markdown, PDF text and PDF links. Run `python -m pytest -q tests/test_cli.py -k bilingual` to check heading whitespace variants.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the rule and fixture update workflow.

## Citation and license

Use [CITATION.cff](CITATION.cff) for the software citation. Cite the applicable government source independently for a regulatory statement. The source code, original documentation and fictional examples are released under the [MIT License](LICENSE). Linked government materials are referenced by URL.

## Development note

This project was developed with AI coding assistants under the author's direction; the author reviewed the code, tests and documentation.

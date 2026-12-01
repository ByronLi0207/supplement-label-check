# Supplement Label Check

Supplement Label Check turns a plain-text Canadian natural health product or US dietary supplement label into a source-linked gap report in Markdown and PDF.

Use it to organize a draft label review before handing the label and product records to a qualified reviewer. Each finding shows what to check, the official source and date consulted, and line ranges for the first matching text cues. The checker runs locally after installation. It sends no label text across the network and does not copy label text into the reports.

Open the fictional US gap report to see its first-page follow-up index and the source-linked findings. [Markdown report](examples/reports/us-gaps.md) · [PDF report](examples/reports/us-gaps.pdf)

## Installation

Requires Python 3.9 or later. From a checkout of this repository, install into an activated virtual environment:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

In Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Installation normally downloads dependencies from PyPI. Scanning and report generation run offline.

## Quick start

Transcribe the packaging into a UTF-8 text file, preserving headings and line breaks. Start with the front panel and place headings such as `Front panel` and `Directions` on separate lines to give the quantity cues context. Include the text from all applicable panels and keep any artwork and licence documents for the human review. Canadian text may include English, French or both.

```sh
supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps
supplement-label-check us examples/inputs/us-gaps.txt --output-dir demo/us-gaps
```

Each command writes `report.md` and `report.pdf` to its output directory. Use a separate output directory for each label. The CLI preserves any existing report files. A successful exit means that both reports were generated. Findings are in the reports.

Run all four examples with one command from the repository root:

```sh
python examples/run_demo.py
```

To rerun the demonstration, choose a fresh directory with `--output-dir` or pass `--overwrite` to replace the previous demo reports.

## Example results

All four label transcripts are fictional and in English. The two cue-complete fixtures contain the cues checked in their respective lists. Their reports still require human review, including bilingual content for Canada. The Canadian sample NPN is a fictional placeholder. The gap fixtures omit selected cues on purpose.

| Market and example | Cue found | Cue not found | Manual review | Input | Generated reports |
| --- | ---: | ---: | ---: | --- | --- |
| Canada, cue-complete | 9 | 0 | 13 | [Text](examples/inputs/ca-complete.txt) | [Markdown](examples/reports/ca-complete.md) · [PDF](examples/reports/ca-complete.pdf) |
| Canada, with gaps | 0 | 9 | 13 | [Text](examples/inputs/ca-gaps.txt) | [Markdown](examples/reports/ca-gaps.md) · [PDF](examples/reports/ca-gaps.pdf) |
| United States, cue-complete | 6 | 0 | 11 | [Text](examples/inputs/us-complete.txt) | [Markdown](examples/reports/us-complete.md) · [PDF](examples/reports/us-complete.pdf) |
| United States, with gaps | 2 | 4 | 11 | [Text](examples/inputs/us-gaps.txt) | [Markdown](examples/reports/us-gaps.md) · [PDF](examples/reports/us-gaps.pdf) |

## Reading a report

| Result | Interpretation |
| --- | --- |
| Cue found | A configured text cue matched. Inspect its first match in context. |
| Cue not found | The full text cue was missing from the transcript. Check the artwork, alternate wording and applicability before editing the label. |
| Manual review | Context was ambiguous or the rule needs evidence from artwork, product records or market context. |

The follow-up index lists missing and ambiguous cues before the full rule list. For example, the fictional US gap report directs the reviewer to the serving size declaration.

> **US-SERVING-SIZE | Serving size**
>
> **Cue not found.** Look for a Serving Size declaration that gives a quantity and a unit suited to the dosage form.

Use the rule ID to jump to the official source and follow-up details. Where text was found, the report gives the first matching line or span for each cue component. In the complete Canadian example, the ingredient heading and its quantity span lines 10–11. Send the report, transcript and original artwork together to support that review.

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

See [CONTRIBUTING.md](CONTRIBUTING.md) for the rule and fixture update workflow. See the [proposal kit](proposal-kit/profile.md) for the accompanying freelance portfolio materials.

## Citation and license

Use [CITATION.cff](CITATION.cff) for the software citation. Cite the applicable government source independently for a regulatory statement. The source code, original documentation and fictional examples are released under the [MIT License](LICENSE). Linked government materials are referenced by URL.

## Development note

This project was developed with AI coding assistants under the author's direction; the author reviewed the code, tests and documentation.

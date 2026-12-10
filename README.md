# supplement-label-check

Checks the text of a draft supplement label against a list of required label elements, for US dietary supplements or Canadian natural health products. For each element it reports whether matching text was found and on which lines, links the regulation or guidance it comes from, and lists what still has to be checked by eye. It runs offline.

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
Cue found: 2 | Cue not found: 4 | Manual review: 11
Not found on the label:
  US-IDENTITY: Statement of identity
  US-NET-QUANTITY: Net quantity of contents
  US-SERVING-SIZE: Serving size
  US-ADVERSE-EVENT-CONTACT: Domestic serious adverse event contact
Wrote report.md and report.pdf to report
```

Use `ca` instead of `us` for a Canadian label. English and French text can appear on the same label. Choose a fresh output directory for each run. The command exits with status `0` when both reports are written, even if there are missing cues.

The two report files have the same content. For every rule they give the status, the matching lines, what to look for, and the source. The first page of the report for the label above:

![First page of the PDF report: the four elements not found, each with a one-line description, followed by the index of manual checks.](examples/reports/us-gaps-preview.svg)

More sample labels and their reports are in [examples/](examples/).

## Batch checks

List label transcripts in a UTF-8 CSV with `market` (`us` or `ca`) and `label` columns. Relative label paths start from the CSV's directory.

Headers are case-insensitive. Blank rows are ignored. Quote fields containing commas. If you include extra columns, keep each row the same width as the header and leave unused cells empty.

Save this example as `labels.csv` next to `label.txt`.

```csv
market,label
us,label.txt
```

```sh
supplement-label-check batch labels.csv --output-dir audit
```

```text
Labels checked: 1. Labels with missing cues: 1.
Wrote summary.csv and summary.json to audit
```

Both summaries list one row per label with the ruleset revision, cue counts, and missing and ambiguous rule IDs. The `review` count includes `ambiguous`.

The exit status is `0` when all labels have zero missing cues, `1` when any label has missing cues, and `2` on an input or output error. The command writes both summaries before returning `1` and preserves existing output files.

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
sh scripts/check.sh
```

MIT license.

Developed with AI coding assistants under the author's direction.

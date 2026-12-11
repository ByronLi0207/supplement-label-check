# supplement-label-check

This tool is for people who review US dietary supplement or Canadian natural health product labels.
Save the draft label text as a plain text file, called a transcript. The tool checks it on your computer for required label elements. The report shows which checks have no matching text and what you still need to review. It points to matching lines and official sources.

## Install

Requires Python 3.9 or newer, Git, and an internet connection for installation. Use a virtual environment if your Python installation is managed by the operating system.

On macOS or Linux, run the commands below to create and activate a virtual environment before installing. If you already have an active virtual environment, run the last command by itself.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install git+https://github.com/ByronLi0207/supplement-label-check
```

If you have [uv](https://docs.astral.sh/uv/), you can run the command without a separate install. uv picks a suitable Python.

```sh
uvx --from git+https://github.com/ByronLi0207/supplement-label-check supplement-label-check --help
```

## Check one label

After installation, save this example as a UTF-8 file named `label.txt` in your current directory.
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
```

Both reports show findings, matching lines and sources: see the [Markdown](examples/reports/us-gaps.md) and [PDF](examples/reports/us-gaps.pdf) examples.

More sample labels and their reports are in [examples/](examples/).

## More commands

After installation, run the sample commands from the root of a clone.

| Task | Command |
| --- | --- |
| [Check a Canadian label](docs/guide.md#check-a-canadian-label) | `supplement-label-check ca examples/inputs/ca-gaps.txt --output-dir demo/ca-gaps` |
| [Check a list of labels](docs/guide.md#check-a-list-of-labels) | `supplement-label-check batch examples/batch.csv --output-dir batch-report` |
| [Compare a proof with approved specs](docs/guide.md#compare-a-proof-with-approved-specs) (or [a weekly proof list](docs/guide.md#check-a-weekly-proof-list)) | `supplement-label-check compare-specs examples/spec-draft.csv examples/spec-approved.csv --output-dir spec-report` |
| [Make a correction list](docs/guide.md#make-a-correction-list) | `supplement-label-check batch examples/artwork-list.csv --output-dir fixes --corrections` |
| [Check serving size and directions](docs/guide.md#compare-the-serving-size-with-the-directions) | `supplement-label-check us examples/inputs/us-serving-dose-mismatch.txt --output-dir dose` |
| [Check an NIH label record](docs/case-dsld.md) | Download one record from the NIH label database, lay it out as text with `jq`, then run `supplement-label-check us` (steps in the case page) |

The [usage guide](docs/guide.md) has full commands and example output, including a [weekly proof status table](docs/guide.md#report-weekly-proof-status) and [both weekly handoff tables in one run](docs/guide.md#write-both-weekly-handoff-tables).

## Input format

See the [transcript format](docs/guide.md#quick-start) and [batch CSV format](docs/guide.md#check-a-list-of-labels).

## Limits

This is a self-checking aid. See [Scope and limits](docs/guide.md#scope-and-limits).

## Tests

See [Test and verify](docs/guide.md#test-and-verify).

## Sources and license

The US rules follow 21 CFR 101.36 and the FDA Dietary Supplement Labeling Guide. The Canadian rules follow the Natural Health Products Regulations and Health Canada's labelling guidance. Each report states the ruleset revision it used.

MIT license.

Developed with AI coding assistants under the author's direction.

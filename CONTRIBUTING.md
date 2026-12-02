# Contributing

Use Python 3.9-compatible syntax and run the checks with an activated virtual environment. Upgrade pip so it can build the editable install from `pyproject.toml`.

```sh
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
sh scripts/check.sh
```

## Updating a rule

1. Read the current official text and its applicability provisions. Record the exact subsection or guidance section, permanent government URL and actual access date in the rule catalog. Paraphrase the check in plain English.
2. Use a text cue only where a transcript can provide useful evidence. Put conditional obligations, exemptions, exact meanings and layout in manual review when the transcript cannot establish them. Treat a match as a lead for a human reviewer.
3. Add a focused test for the change, including alternate wording or a likely false match when relevant. Keep fixtures fictional and keep private label or licence text out of the repository.
4. Bump `RULESET_REVISION` in `src/supplement_label_check/rules.py` when a change affects the rules or their findings.
5. Regenerate all six committed report pairs with `python examples/run_demo.py --include-bilingual --include-ambiguous --output-dir examples/reports --overwrite`. The bilingual transcript is generated during the run. Inspect both formats, including links, evidence line ranges and PDF metadata. Run `python examples/run_demo.py --check` to verify the four base examples, both walkthroughs, PDF navigation and the preview source. Describe user-visible changes in the changelog.

Refresh the README preview when regenerating the US gap report. The generator removes off-crop artwork before combining the gap overview and the cited per-serving amount finding. It fills the background for readability in light and dark themes. Install the preview dependency in the development environment and run the generator.

```sh
python -m pip install 'PyMuPDF==1.26.5'
python examples/render_preview.py
```

The example check compares the preview's recorded source hash with the committed US gap PDF. With PyMuPDF installed, `python examples/render_preview.py --check` also compares the committed artwork with a fresh render. CI runs both checks.

The publication scan checks UTF-8 text, PDF text, metadata and links in the working tree, staged blobs and reachable Git history. It also validates the 1600 × 1200 portfolio cover PNG and scans its text metadata. Review the visible text in the rendered cover. The source distribution includes the check scripts. Run `sh scripts/check.sh` from a full Git checkout so the scan can read the index and reachable history. It flags common local paths and credentials, email addresses, and labeled private phone and address fields. Use reserved example domains and fictional number ranges in test data. Inspect rendered assets and fixture contacts during review.

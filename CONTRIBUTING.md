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
4. Regenerate the committed examples with `python examples/run_demo.py --output-dir examples/reports --overwrite`. Inspect both formats, including links, evidence line ranges and PDF metadata. Run the checks and describe user-visible changes in the changelog.

If the first page of the US gap report changes, refresh the README preview. In an environment with PyMuPDF installed, render that page as SVG to keep it legible at different widths:

```sh
python - <<'PY'
from pathlib import Path
import pymupdf

reports = Path("examples/reports")
with pymupdf.open(reports / "us-gaps.pdf") as report:
    preview = report[0].get_svg_image()
(reports / "us-gaps-preview.svg").write_text(preview, encoding="utf-8")
PY
```

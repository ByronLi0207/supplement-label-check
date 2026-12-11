import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from pypdf import PdfReader


INPUTS = Path(__file__).resolve().parents[1] / "examples" / "inputs"
EXAMPLE = INPUTS / "us-serving-dose-mismatch.txt"
SERVING_TEXT = "Serving Size 2 Capsules"
DIRECTIONS_TEXT = "Directions: Adults take 3 capsules with a meal."


def run_cli(cwd, *args):
    return subprocess.run(
        [sys.executable, "-m", "supplement_label_check", *map(str, args)],
        cwd=cwd, capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_single_report_quotes_both_conflicting_lines(tmp_path):
    run = run_cli(tmp_path, "us", EXAMPLE, "--output-dir", "report")

    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines()[0] == (
        "Checks with no matching text: 0. Checks with ambiguous matches: 0. "
        "Serving size and directions conflicts: 1."
    )
    assert SERVING_TEXT not in run.stdout
    assert DIRECTIONS_TEXT not in run.stdout
    output = tmp_path / "report"
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(output / "report.pdf")
    pdf_text = " ".join(word for page in pdf.pages for word in page.extract_text().split())
    for report in (markdown, pdf_text):
        assert "Serving size and directions conflict" in report
        assert "Serving size (line 6):" in report and SERVING_TEXT in report
        assert "Directions (line 12):" in report and DIRECTIONS_TEXT in report


def test_details_puts_both_quoted_lines_in_stdout(tmp_path):
    run = run_cli(tmp_path, "us", EXAMPLE, "--output-dir", "report", "--details")

    assert run.returncode == 0, run.stderr
    assert "Serving size (line 6):" in run.stdout and SERVING_TEXT in run.stdout
    assert "Directions (line 12):" in run.stdout and DIRECTIONS_TEXT in run.stdout


@pytest.mark.parametrize("schedule", [
    " (one in the morning and one in the evening)",
    "; take one with breakfast and one with dinner",
    "; take 1 capsule with breakfast and 1 capsule with dinner",
    ", 1 in the morning and 1 in the evening",
    ", preferably 1 in the morning and 1 in the evening",
    ", 1 morning and 1 evening",
])
def test_split_daily_directions_explain_skipped_comparison(tmp_path, schedule):
    label = tmp_path / "label.txt"
    label.write_text(
        "Supplement Facts\nServing Size 1 Capsule\n"
        f"Directions: Adults take 2 capsules daily{schedule}.\n",
        encoding="utf-8",
    )

    run = run_cli(tmp_path, "us", label, "--output-dir", "report", "--details")

    assert run.returncode == 0, run.stderr
    output = tmp_path / "report"
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(output / "report.pdf").pages[0].extract_text()
    for result in (run.stdout, markdown, pdf):
        assert "Serving size and directions conflict" not in result
        assert "Serving size and directions not compared. Directions give a divided daily total." in result


@pytest.mark.parametrize("quantity", ["⅓", "⅐", "1↉", "1⁄3"])
def test_pdf_first_page_preserves_fraction_in_dose_evidence(tmp_path, quantity):
    directions = f"Directions: Adults take {quantity} tablets with dinner."
    (tmp_path / "fractions.txt").write_text(
        f"Supplement Facts\nServing Size 2 Tablets\n{directions}\n", encoding="utf-8",
    )

    run = run_cli(tmp_path, "us", "fractions.txt", "--output-dir", "report", "--details")

    assert run.returncode == 0, run.stderr
    markdown = (tmp_path / "report" / "report.md").read_text(encoding="utf-8")
    first_page = PdfReader(tmp_path / "report" / "report.pdf").pages[0].extract_text()
    assert directions in run.stdout and directions in markdown
    assert directions in first_page


def test_pdf_first_page_composes_french_accents_in_dose_evidence(tmp_path):
    directions = "Posologie : Adultes : Prendre 1 comprime\u0301 avec un repas."
    (tmp_path / "accent.txt").write_text(f"Portion : 2 comprimés\n{directions}\n", encoding="utf-8")

    run = run_cli(tmp_path, "ca", "accent.txt", "--output-dir", "report", "--details")

    assert run.returncode == 0, run.stderr
    output = tmp_path / "report"
    markdown = (output / "report.md").read_text(encoding="utf-8")
    first_page = PdfReader(output / "report.pdf").pages[0].extract_text()
    assert directions in run.stdout and directions in markdown
    assert "Posologie : Adultes : Prendre 1 comprimé avec un repas." in first_page


def test_batch_can_route_dose_conflicts_to_review_by_exit_code(tmp_path):
    manifest = INPUTS.parent / "weekly-dose-queue.csv"
    routine = run_cli(tmp_path, "batch", manifest, "--output-dir", "routine")
    review = run_cli(tmp_path, "batch", manifest, "--output-dir", "review", "--fail-on-dose-conflict")

    assert routine.returncode == 0, routine.stderr
    assert review.returncode == 1, review.stderr
    for name in ("summary.csv", "summary.json"):
        assert (tmp_path / "routine" / name).read_bytes() == (tmp_path / "review" / name).read_bytes()
    with (tmp_path / "review" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert [(row["revision"], row["issue_lines"]) for row in csv.DictReader(stream)] == [
            ("R04", ""), ("R05", "SERVING-DOSE-MISMATCH: 6, 12"),
        ]


def test_batch_dose_exit_accepts_single_matching_unicode_label(tmp_path):
    label = "Citrus, Québec.txt"
    transcript = (INPUTS / "us-complete.txt").read_text(encoding="utf-8").replace("\n", "\r\n")
    (tmp_path / label).write_bytes(transcript.encode("utf-8-sig"))
    manifest = f'Market,Label,SKU,Revision\r\nUS,"{label}",004812,R04\r\n'
    (tmp_path / "matching.csv").write_bytes(manifest.encode("utf-8-sig"))

    run = run_cli(tmp_path, "batch", "matching.csv", "--output-dir", "summary", "--fail-on-dose-conflict")

    assert run.returncode == 0, run.stderr
    with (tmp_path / "summary" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        [row] = csv.DictReader(stream)
    assert (row["sku"], row["label"], row["issue_lines"], row["error"]) == ("004812", label, "", "")


def test_batch_dose_exit_keeps_error_priority_and_conflict_evidence(tmp_path):
    transcript = EXAMPLE.read_text(encoding="utf-8").replace("\n", "\r\n")
    (tmp_path / "review.txt").write_bytes(transcript.encode("utf-8-sig"))
    manifest = "Market,Label,SKU,Revision\r\nUS,review.txt,004812,R05\r\nUS,,004812,R06\r\n"
    (tmp_path / "unreadable.csv").write_bytes(manifest.encode("utf-8-sig"))

    run = run_cli(tmp_path, "batch", "unreadable.csv", "--output-dir", "summary", "--fail-on-dose-conflict")

    assert run.returncode == 2, run.stderr
    assert "Rows with errors: 1. Labels with serving size and directions conflicts: 1." in run.stdout
    with (tmp_path / "summary" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        [conflict, invalid] = csv.DictReader(stream)
    assert (conflict["revision"], conflict["issue_lines"], conflict["error"]) == (
        "R05", "SERVING-DOSE-MISMATCH: 6, 12", "",
    )
    assert (invalid["revision"], invalid["issue_lines"], invalid["error"]) == (
        "R06", "", "column 'label': expected a nonempty file path on one line",
    )


@pytest.mark.parametrize("invalid_label", [False, True])
def test_batch_exports_conflict_from_spreadsheet_csv(tmp_path, invalid_label):
    example_text = EXAMPLE.read_text(encoding="utf-8").replace("\n", "\r\n")
    (tmp_path / "Citrus, C90.txt").write_bytes(example_text.encode("utf-8-sig"))
    (tmp_path / "matching.txt").write_bytes((INPUTS / "us-complete.txt").read_bytes())
    csv_text = (
        "\r\n LaBeL , MArKeT ,Quantity, SKU ,Version\r\n \t\r\n"
        '"Citrus, C90.txt", US ,"1,200",0012,draft-04\r\n'
        "matching.txt,us,60,0013,draft-02\r\n"
    )
    if invalid_label:
        (tmp_path / "invalid.txt").write_bytes(b"Serving Size 2 Capsules\r\n\r\nDirections: Take \xff")
        csv_text += "invalid.txt,us,60,0014,draft-02\r\n"
    (tmp_path / "labels.csv").write_bytes(csv_text.encode("utf-8-sig"))

    run = run_cli(tmp_path, "batch", "labels.csv", "--output-dir", "summary")

    assert run.returncode == (2 if invalid_label else 0), run.stderr
    assert run.stdout.splitlines()[0] == (
        "Labels checked: 2. Labels with missing text cues: 0. Labels with ambiguous matches: 0. "
        f"Rows with errors: {int(invalid_label)}. Labels with serving size and directions conflicts: 1."
    )
    output = tmp_path / "summary"
    rows = json.loads((output / "summary.json").read_text(encoding="utf-8"))["labels"]
    with (output / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert rows[0]["manifest_line"] == 4
    for row in (rows[0], csv_rows[0]):
        assert (row["label"], row["sku"], row["revision"]) == ("Citrus, C90.txt", "0012", "draft-04")
    assert rows[0]["issue_lines"] == {"SERVING-DOSE-MISMATCH": [[6, 6], [12, 12]]}
    assert rows[0]["serving_dose_mismatch"] == {
        "serving_size": {"lines": [6, 6], "text": SERVING_TEXT},
        "directions": {"lines": [12, 12], "text": DIRECTIONS_TEXT},
    }
    assert csv_rows[0]["issue_lines"] == "SERVING-DOSE-MISMATCH: 6, 12"
    evidence = csv_rows[0]["serving_dose_mismatch"]
    assert "Serving size (line 6):" in evidence and SERVING_TEXT in evidence
    assert "Directions (line 12):" in evidence and DIRECTIONS_TEXT in evidence
    assert "serving_dose_mismatch" not in rows[1]
    assert csv_rows[1]["serving_dose_mismatch"] == ""
    if invalid_label:
        error = "column 'label': 'invalid.txt': line 3, column 18: invalid UTF-8. Save the transcript as UTF-8 plain text."
        assert rows[2]["manifest_line"] == 6
        assert rows[2]["error"] == csv_rows[2]["error"] == error

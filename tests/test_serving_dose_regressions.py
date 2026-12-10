import pytest
from pypdf import PdfReader

from supplement_label_check.cli import check_label, main


@pytest.mark.parametrize("note", [
    "Multiply amounts by 3 for total daily amount",
    "Total daily amount: 3 caplets per day",
])
def test_us_directions_compare_the_serving_size_before_the_daily_note(tmp_path, note):
    label = tmp_path / "label.txt"
    serving = f"Serving Size 1 Caplet ({note})"
    label.write_text(
        f"Supplement Facts\n{serving}\n"
        "Directions: Adults take 2 caplets with a meal.\n",
        encoding="utf-8",
    )

    report = check_label("us", label)

    cue = next(finding for finding in report.findings if finding.rule.id == "US-SERVING-SIZE")
    assert cue.status == "present"
    assert report.serving_dose_mismatch is not None
    assert report.serving_dose_mismatch.serving_size.count == 1
    assert report.serving_dose_mismatch.serving_size.text == serving
    assert report.serving_dose_mismatch.directions.count == 2


@pytest.mark.parametrize("schedule", [
    "take one with breakfast and one with dinner",
    "take 1 capsule with breakfast and 1 capsule with dinner",
])
def test_split_daily_directions_explain_skipped_comparison(tmp_path, capsys, schedule):
    label = tmp_path / "label.txt"
    label.write_text(
        "Supplement Facts\nServing Size 1 Capsule\n"
        f"Directions: Adults take 2 capsules daily; {schedule}.\n",
        encoding="utf-8",
    )
    output = tmp_path / "report"

    assert main(["us", str(label), "--output-dir", str(output), "--details"]) == 0

    terminal = capsys.readouterr().out
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(output / "report.pdf").pages[0].extract_text()
    for result in (terminal, markdown, pdf):
        assert "Serving size and directions conflict" not in result
        assert "Serving size and directions not compared. Directions give a divided daily total." in result

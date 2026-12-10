from pathlib import Path

import pytest

from supplement_label_check import batch
from supplement_label_check.cli import check_label


INPUTS = Path(__file__).resolve().parents[1] / "examples" / "inputs"


def test_correction_rows_keep_artwork_ids_and_exact_cue_text(tmp_path):
    labels = tmp_path / "labels.csv"
    labels.write_bytes((
        "\r\n MaRKET ,Label, SKU , Artwork   REV , sUPPLIER , Artwork File \r\n"
        "\r\nus,ambiguous.txt,0012,R03,Supplier Demo,0012_R03.pdf\r\n"
    ).encode("utf-8-sig"))
    text = (INPUTS / "us-ambiguous.txt").read_text(encoding="utf-8")
    text = text.replace("\n", "\u2028").replace("Serving Size 1 g", "Serving\u00a0Size 1 g")
    path = tmp_path / "ambiguous.txt"
    path.write_text(text, encoding="utf-8")
    [label] = batch.read_manifest(labels, ("us",), corrections=True)
    report = check_label("us", path)

    [issue] = batch.correction_rows(label, report.findings, report.serving_dose_mismatch, text)

    assert issue == {
        "SKU": "0012", "Revision": "R03", "Supplier": "Supplier Demo",
        "Artwork File": "0012_R03.pdf", "Label": "ambiguous.txt", "List Row": 4,
        "Rule": "US-SERVING-SIZE", "Problem": "Ambiguous text cue for Serving size",
        "Label Lines": "6", "Label Text": "Serving\u00a0Size 1 g (500 mg)", "Status": "Open",
    }
    [ordinary_label] = batch.read_manifest(labels, ("us",))
    assert ordinary_label.revision == ""


def test_missing_cues_are_open_even_without_a_source_line():
    path = INPUTS / "us-gaps.txt"
    report = check_label("us", path)
    label = batch.LabelRow(2, "us", path.name, "0012", "R03", "")

    rows = batch.correction_rows(label, report.findings, report.serving_dose_mismatch,
                                 path.read_text(encoding="utf-8"))

    assert {row["Rule"] for row in rows} == {
        "US-IDENTITY", "US-NET-QUANTITY", "US-SERVING-SIZE", "US-ADVERSE-EVENT-CONTACT",
    }
    assert len(rows) == 4
    assert all(row["Status"] == "Open" for row in rows)
    serving_size = next(row for row in rows if row["Rule"] == "US-SERVING-SIZE")
    assert serving_size["Problem"] == "Missing text cue for Serving size"
    assert serving_size["Label Lines"] == ""
    assert serving_size["Label Text"] == "No matching text"


def test_serving_conflict_has_one_row_with_both_transcript_lines():
    path = INPUTS / "us-serving-dose-mismatch.txt"
    report = check_label("us", path)
    label = batch.LabelRow(2, "us", path.name, "0012", "R03", "")

    [issue] = batch.correction_rows(label, report.findings, report.serving_dose_mismatch,
                                    path.read_text(encoding="utf-8"))

    assert issue["Rule"] == "SERVING-DOSE-MISMATCH"
    assert issue["Problem"] == "Serving size and directions conflict"
    assert issue["Label Lines"] == "6, 12"
    assert issue["Label Text"] == "Serving Size 2 Capsules\nDirections: Adults take 3 capsules with a meal."


@pytest.mark.parametrize("other_column", ["Revision", "Version"])
def test_conflicting_artwork_revisions_name_the_source_columns(tmp_path, other_column):
    labels = tmp_path / "labels.csv"
    labels.write_text(f"Market,Label,Artwork Rev,{other_column}\nUS,draft.txt,R03,R04\n", encoding="utf-8")

    [label] = batch.read_manifest(labels, ("us",), corrections=True)

    assert label.revision == ""
    assert f"{labels}, line 2" in label.error
    assert f"'{other_column.lower()}' and 'artwork rev'" in label.error
    assert "Use the same value in both columns or leave one empty" in label.error

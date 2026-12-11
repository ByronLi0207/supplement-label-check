import csv
import os
from pathlib import Path
import subprocess
import sys

from openpyxl import load_workbook
import pytest

from supplement_label_check.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "inputs"
PRINT_QUEUE = EXAMPLES.parent / "print-queue" / "weekly-print-queue.csv"
PREPRESS_QUEUE = EXAMPLES.parent / "carton-prepress" / "weekly-prepress.csv"
RECEIVING_QUEUE = EXAMPLES.parent / "warehouse-receiving" / "weekly-receipts.csv"


@pytest.mark.parametrize("output_format", ["csv", "markdown"])
def test_batch_corrections_identify_the_affected_receiving_lot(tmp_path, capsys, output_format):
    assert main([
        "batch", str(RECEIVING_QUEUE), "--corrections", "--format", output_format,
        "--output-dir", str(tmp_path),
    ]) == 1
    assert "Corrections found: 1. Labels checked: 2." in capsys.readouterr().out

    if output_format == "csv":
        with (tmp_path / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
            [row] = list(csv.DictReader(file))
        assert (row["SKU"], row["Revision"], row["Lot Number"], row["Artwork File"], row["Rule"]) == (
            "006204", "R07", "000742", "006204_R07.pdf", "CA-05",
        )
    else:
        table = (tmp_path / "corrections.md").read_text(encoding="utf-8")
        assert "| SKU | Revision | Lot Number | Artwork File |" in table
        assert "| 006204 | R07 | 000742 | 006204&#95;R07.pdf | Missing text cue for Expiry date |" in table


@pytest.mark.parametrize(("headers", "values", "expected"), [
    pytest.param("Lot,Lot Number", "old,000742", "000742", id="preferred-heading"),
    pytest.param("Lot", "000742", "000742", id="legacy-heading"),
    pytest.param("Lot,Lot Number", "old,", None, id="blank-preferred-value"),
])
def test_batch_corrections_use_the_lot_alias_only_when_the_preferred_header_is_absent(
    tmp_path, headers, values, expected,
):
    transcript = RECEIVING_QUEUE.parent / "receipts" / "RCV-1042.txt"
    manifest = tmp_path / "receipts.csv"
    manifest.write_bytes((
        f"Market,Label,{headers}\r\n"
        f'CA,"{transcript}",{values}\r\n'
    ).encode("utf-8-sig"))

    assert main(["batch", str(manifest), "--corrections", "--output-dir", str(tmp_path)]) == 1

    with (tmp_path / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        [row] = list(csv.DictReader(file))
    assert row.get("Lot Number") == expected
    assert row["Rule"] == "CA-05"


def test_batch_corrections_checks_the_worksheet_for_each_proof(tmp_path, capsys):
    out = tmp_path / "out"

    result = main([
        "batch", str(PREPRESS_QUEUE), "--output-dir", str(out), "--artwork-exports", "--corrections",
    ])

    assert result == 1
    assert "Corrections found: 1. Labels checked: 2." in capsys.readouterr().out
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        [row] = list(csv.DictReader(file))
    assert (row["SKU"], row["Revision"], row["Artwork File"], row["Rule"]) == (
        "008402", "R08", "008402_R08.pdf", "SERVING-DOSE-MISMATCH",
    )
    assert row["Artwork Source"] == "week-50-copy.xlsx, worksheet 'Carton A R08' (rows 5, 10)"
    assert row["Label Text"] == "Serving Size: 2 Capsules\nDirections: Adults take 3 capsules with a meal."


@pytest.mark.parametrize("title", ["Café R08 ", " "])
def test_batch_uses_literal_worksheet_title_and_canonical_copy_columns(tmp_path, title):
    book = load_workbook(PREPRESS_QUEUE.with_name("week-50-copy.xlsx"))
    book["Carton B R03"].title = "Cafe R08"
    current = book["Carton A R08"]
    current.title = title
    current["C1"] = "Artwork Text"
    current["D1"] = "Panel Name"
    current["C5"] = "Serving Size: 19 Capsules"
    current["C10"] = "Directions: Adults take 19 capsules."
    current["D5"] = "Directions"
    current["B12"] = None
    current["B13"] = None
    book.save(tmp_path / "Café.XLSX")
    book.close()
    manifest = tmp_path / "queue.csv"
    manifest.write_bytes((
        'Market,Label,Worksheet,Sheet,SKU\r\n'
        f'US,Café.XLSX,"{title}",Cafe R08,000008\r\n'
    ).encode("utf-8-sig"))
    output = tmp_path / "out"

    assert main(["batch", str(manifest), "--artwork-exports", "--corrections", "--output-dir", str(output)]) == 1

    with (output / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        issues = {row["Rule"]: row for row in csv.DictReader(file)}
    assert set(issues) == {"SERVING-DOSE-MISMATCH", "US-ADVERSE-EVENT-CONTACT"}
    mismatch = issues["SERVING-DOSE-MISMATCH"]
    assert mismatch["SKU"] == "000008"
    assert mismatch["Artwork Source"] == f"Café.XLSX, worksheet {title!r} (rows 5, 10)"
    assert mismatch["Label Text"] == "Serving Size: 2 Capsules\nDirections: Adults take 3 capsules with a meal."
    assert issues["US-ADVERSE-EVENT-CONTACT"]["Artwork Source"] == f"Café.XLSX, worksheet {title!r}"


@pytest.mark.parametrize(
    "filename,title,exit_code,message",
    [
        ("book.XLSX", "", 0, "Corrections found: 0. Labels checked: 1."),
        ("book.XLSX", "carton A R08", 2, "worksheet 'carton A R08' not found."),
        ("copy.csv", "Carton A R08", 2, "the 'worksheet' column requires an XLSX artwork export."),
    ],
)
def test_batch_handles_blank_and_invalid_worksheet_selections(tmp_path, capsys, filename, title, exit_code, message):
    (tmp_path / "book.XLSX").write_bytes(PREPRESS_QUEUE.with_name("week-50-copy.xlsx").read_bytes())
    manifest = tmp_path / "queue.csv"
    manifest.write_bytes(f"Market,Label,Worksheet\r\nUS,{filename},{title}\r\n".encode("utf-8-sig"))
    output = tmp_path / "out"

    assert main(["batch", str(manifest), "--artwork-exports", "--corrections", "--output-dir", str(output)]) == exit_code

    terminal = capsys.readouterr()
    if exit_code:
        assert message in terminal.err
        assert "queue.csv, line 2, column 'label'" in terminal.err
        assert not output.exists()
    else:
        assert message in terminal.out
        assert (output / "corrections.csv").exists()


@pytest.mark.parametrize("flags,report,exit_code", [
    ([], "summary.csv", 0),
    (["--corrections"], "corrections.csv", 1),
])
def test_batch_worksheets_write_unicode_output_paths_on_ascii_console(tmp_path, flags, report, exit_code):
    run = subprocess.run(
        [sys.executable, "-m", "supplement_label_check", "batch", str(PREPRESS_QUEUE),
         "--artwork-exports", "--output-dir", "dépôt", *flags],
        cwd=tmp_path, capture_output=True, encoding="ascii",
        env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
    )

    assert run.returncode == exit_code
    assert run.stderr == ""
    assert f"d\\xe9p\\xf4t/{report}" in run.stdout
    assert (tmp_path / "dépôt" / report).is_file()


def test_batch_corrections_checks_artwork_exports(tmp_path, capsys):
    out = tmp_path / "out"
    assert main([
        "batch", str(PRINT_QUEUE), "--output-dir", str(out), "--artwork-exports", "--corrections",
    ]) == 1
    assert "Corrections found: 1. Labels checked: 2." in capsys.readouterr().out
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        [row] = list(csv.DictReader(file))
    assert (row["SKU"], row["Revision"], row["Artwork File"], row["Rule"]) == (
        "004730", "R06", "004730_R06.pdf", "SERVING-DOSE-MISMATCH",
    )
    assert row["Label Text"] == "Serving Size: 2 Capsules\nDirections: Adults take 3 capsules with a meal."


def test_batch_corrections_locates_evidence_in_the_artwork_export(tmp_path):
    out = tmp_path / "out"
    assert main([
        "batch", str(PRINT_QUEUE), "--output-dir", str(out), "--artwork-exports", "--corrections",
    ]) == 1
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        [row] = list(csv.DictReader(file))
    assert row["Label Lines"] == "7, 12"
    assert row.get("Artwork Source") == "004730_R06_copy.csv (rows 5, 11)"


def test_batch_corrections_writes_one_csv_with_artwork_and_source_text(tmp_path, capsys):
    label = tmp_path / "proof.txt"
    label.write_bytes((EXAMPLES / "us-serving-dose-mismatch.txt").read_bytes())
    label_list = tmp_path / "labels.csv"
    label_list.write_text(
        "market,label,SKU,Artwork Rev,Supplier,Artwork File\n"
        "us,proof.txt,0007,R03,=1+1,0007_R03.pdf\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections"]) == 1
    assert list(out.iterdir()) == [out / "corrections.csv"]
    assert capsys.readouterr().out.splitlines() == [
        "Corrections found: 1. Labels checked: 1.", f"See {out / 'corrections.csv'}.",
    ]
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        [row] = list(csv.DictReader(file))
    assert row == {
        "SKU": "0007", "Revision": "R03", "Supplier": "'=1+1",
        "Artwork File": "0007_R03.pdf",
        "Rule": "SERVING-DOSE-MISMATCH", "Problem": "Serving size and directions conflict",
        "Label Lines": "6, 12",
        "Label Text": "Serving Size 2 Capsules\nDirections: Adults take 3 capsules with a meal.",
    }


def test_batch_corrections_writes_markdown(tmp_path, capsys):
    label_list = tmp_path / "labels.csv"
    transcript = EXAMPLES / "us-serving-dose-mismatch.txt"
    label_list.write_text(
        f"market,label,SKU,Artwork Rev,Supplier,Artwork File\nus,{transcript},MAG-01,R03,Supplier A,proof.pdf\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections", "--format", "markdown"]) == 1
    assert list(out.iterdir()) == [out / "corrections.md"]
    first, _, row = (out / "corrections.md").read_text(encoding="utf-8").splitlines()
    assert first == "| SKU | Revision | Artwork File | Problem | Label Lines | Label Text |"
    assert row == (
        "| MAG-01 | R03 | proof.pdf | Serving size and directions conflict | 6, 12 | "
        "Serving Size 2 Capsules<br>Directions: Adults take 3 capsules with a meal. |"
    )
    assert "Corrections found: 1." in capsys.readouterr().out


def test_batch_corrections_writes_header_for_clean_list(tmp_path, capsys):
    label_list = tmp_path / "labels.csv"
    label_list.write_text(f"market,label\nus,{EXAMPLES / 'us-complete.txt'}\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections"]) == 0
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames[-1] == "Label Text"
        assert list(reader) == []
    assert "Corrections found: 0. Labels checked: 1." in capsys.readouterr().out


def test_batch_corrections_omits_empty_columns_but_keeps_transcript_path(tmp_path):
    (tmp_path / "proof.txt").write_bytes((EXAMPLES / "us-gaps.txt").read_bytes())
    label_list = tmp_path / "labels.csv"
    label_list.write_text("market,label,supplier\nus,proof.txt,   \n", encoding="utf-8-sig")

    for output_format in ("csv", "markdown"):
        out = tmp_path / output_format
        assert main([
            "batch", str(label_list), "--output-dir", str(out), "--corrections", "--format", output_format,
        ]) == 1

    with (tmp_path / "csv" / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames == ["Label", "Rule", "Problem", "Label Text"]
        assert [row["Label"] for row in reader] == ["proof.txt"] * 4
    markdown = (tmp_path / "markdown" / "corrections.md").read_text(encoding="utf-8").splitlines()
    assert markdown[0] == "**Label** proof.txt"
    assert markdown[2] == "| Problem | Label Text |"
    assert len(markdown[4:]) == 4


def test_batch_corrections_csv_uses_transcript_only_for_missing_artwork(tmp_path):
    transcript = (EXAMPLES / "us-serving-dose-mismatch.txt").read_bytes()
    (tmp_path / "draft-a.txt").write_bytes(transcript)
    (tmp_path / "draft-b.txt").write_bytes(transcript)
    label_list = tmp_path / "labels.csv"
    label_list.write_text(
        'Market,Label,Artwork File\nUS,draft-a.txt,A_R01.pdf\nUS,draft-b.txt," "\n',
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections"]) == 1
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["Label"] for row in rows] == ["", "draft-b.txt"]


def test_batch_corrections_does_not_write_an_incomplete_table(tmp_path, capsys):
    label_list = tmp_path / "labels.csv"
    label_list.write_text(
        f"market,label\nus,{EXAMPLES / 'us-gaps.txt'}\nus,missing.txt\n", encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections"]) == 2
    assert not out.exists()
    error = capsys.readouterr().err
    assert "labels.csv, line 3, column 'label'" in error
    assert "missing.txt" in error


def test_batch_format_requires_corrections(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main(["batch", "labels.csv", "--output-dir", str(tmp_path / "out"), "--format", "markdown"])
    assert error.value.code == 2
    assert "--format requires --corrections" in capsys.readouterr().err

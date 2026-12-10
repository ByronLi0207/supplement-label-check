import csv
from pathlib import Path

import pytest

from supplement_label_check.cli import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "inputs"


def test_batch_corrections_writes_one_csv_with_open_issues(tmp_path, capsys):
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
        rows = list(csv.DictReader(file))
    assert len(rows) == 1
    row = rows[0]
    assert (row["SKU"], row["Revision"], row["Artwork File"], row["Supplier"], row["Status"]) == (
        "0007", "R03", "0007_R03.pdf", "'=1+1", "Open",
    )
    assert row["Rule"] == "SERVING-DOSE-MISMATCH"
    assert row["List Row"] == "2"
    assert "Serving Size" in row["Label Text"]
    assert "Directions:" in row["Label Text"]


def test_batch_corrections_writes_markdown(tmp_path, capsys):
    label_list = tmp_path / "labels.csv"
    label_list.write_text(f"market,label,sku\nus,{EXAMPLES / 'us-gaps.txt'},MAG-01\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections", "--format", "markdown"]) == 1
    assert list(out.iterdir()) == [out / "corrections.md"]
    assert "US-IDENTITY" in (out / "corrections.md").read_text(encoding="utf-8")
    assert "Corrections found: 4." in capsys.readouterr().out


def test_batch_corrections_writes_header_for_clean_list(tmp_path, capsys):
    label_list = tmp_path / "labels.csv"
    label_list.write_text(f"market,label\nus,{EXAMPLES / 'us-complete.txt'}\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["batch", str(label_list), "--output-dir", str(out), "--corrections"]) == 0
    with (out / "corrections.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames[-1] == "Status"
        assert list(reader) == []
    assert "Corrections found: 0. Labels checked: 1." in capsys.readouterr().out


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

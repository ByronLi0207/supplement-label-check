from collections import Counter
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
COUNTS = ("present", "missing", "review", "ambiguous")
RULE_LISTS = ("missing_rule_ids", "ambiguous_rule_ids")


def run_batch(cwd, manifest):
    return subprocess.run(
        [sys.executable, "-m", "supplement_label_check", "batch", str(manifest), "--output-dir", "audit"],
        cwd=cwd, capture_output=True, text=True,
    )


def snapshot_counts(name):
    report = (EXAMPLES / "reports" / f"{name}.md").read_text(encoding="utf-8")
    parts = re.split(r"(?m)^### ([A-Z]{2}-[A-Z0-9-]+) \| [^\n]+\n", report)
    statuses = {"Cue found": "present", "Cue not found": "missing", "Manual review": "review"}
    counts = Counter()
    missing, ambiguous = [], []
    for rule_id, body in zip(parts[1::2], parts[2::2]):
        status = statuses[re.match(r"\n\*\*(.+)\*\*\n", body)[1]]
        counts[status] += 1
        if status == "missing":
            missing.append(rule_id)
        if status == "review" and re.search(r"(?m)^Evidence for manual review at line", body):
            ambiguous.append(rule_id)
    revision = re.search(r"Ruleset revision (\S+)", report)[1]
    return revision, {
        "present": counts["present"], "missing": counts["missing"], "review": counts["review"],
        "ambiguous": len(ambiguous), "missing_rule_ids": missing, "ambiguous_rule_ids": ambiguous,
    }


def test_example_batch_matches_independent_single_label_reports(tmp_path):
    run = run_batch(tmp_path, EXAMPLES / "batch.csv")

    assert run.returncode == 1, run.stderr
    assert run.stderr == ""
    output = tmp_path / "audit"
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    with (output / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))

    names = ("us-complete", "ca-complete", "us-ambiguous", "us-gaps")
    assert len(summary["labels"]) == len(csv_rows) == len(names)
    for line, (name, json_row, csv_row) in enumerate(zip(names, summary["labels"], csv_rows), start=2):
        revision, counts = snapshot_counts(name)
        expected = {"manifest_line": line, "market": name[:2], "label": f"inputs/{name}.txt", **counts}
        assert summary["ruleset_revision"] == revision
        assert json_row == expected
        assert csv_row.pop("ruleset_revision") == revision
        for key in ("manifest_line", *COUNTS):
            csv_row[key] = int(csv_row[key])
        for key in RULE_LISTS:
            csv_row[key] = csv_row[key].split(";") if csv_row[key] else []
        assert csv_row == expected


def test_spreadsheet_manifest_and_grouped_quantity(tmp_path):
    folder = tmp_path / "labels"
    folder.mkdir()
    name = "-Café, Citrus.txt"
    text = (EXAMPLES / "inputs" / "us-complete.txt").read_text(encoding="utf-8")
    text = text.replace("60 Capsules", "1,200 Capsules").replace("\n", "\r\n")
    (folder / name).write_bytes(text.encode("utf-8-sig"))
    manifest = folder / "labels.csv"
    manifest.write_bytes(
        f'\r\n LaBeL , MArKeT ,Quantity\r\n \t\r\n"{name}", US ,"1,200"\r\n'.encode("utf-8-sig")
    )

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 0, run.stderr
    summary = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))
    _, counts = snapshot_counts("us-complete")
    assert summary["labels"] == [{"manifest_line": 4, "market": "us", "label": name, **counts}]
    with (tmp_path / "audit" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert next(csv.DictReader(stream))["label"] == f"./{name}"


@pytest.mark.parametrize(
    "csv_data,line",
    [
        (' US , "{path}",note\r\n', 2),
        (' , , \r\nUS,"{path}",note\r\n', 3),
    ],
)
def test_batch_accepts_spreadsheet_spaces_and_empty_rows(tmp_path, csv_data, line):
    manifest = tmp_path / "spreadsheet.csv"
    label = tmp_path / "Magnesium, Citrus.txt"
    label.write_bytes((EXAMPLES / "inputs" / "us-complete.txt").read_bytes())
    manifest.write_bytes(("Market,Label,Notes\r\n" + csv_data.format(path=label.name)).encode("utf-8"))

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 0, run.stderr
    rows = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))["labels"]
    assert [(row["manifest_line"], row["label"]) for row in rows] == [(line, label.name)]


def test_ambiguous_cue_alone_keeps_success_status(tmp_path):
    manifest = tmp_path / "labels.csv"
    manifest.write_text(f'market,label\nus,"{EXAMPLES / "inputs" / "us-ambiguous.txt"}"\n', encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 0, run.stderr
    row = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))["labels"][0]
    assert row["missing"] == 0
    assert row["ambiguous_rule_ids"] == ["US-SERVING-SIZE"]


@pytest.mark.parametrize(
    "content,line,column",
    [
        ("\nmarket\nus\n", 2, "column 'label'"),
        ("market,label\n\nus\n", 3, "column 'label'"),
        ("market,label\n\nus,\n", 3, "column 'label'"),
        ("market,label,notes\n\n,,waiting for a transcript\n", 3, "column 'market'"),
        ("market,label\n\nuk,draft.txt\n", 3, "column 'market'"),
        ("market,label\n\nus,draft, 1,200.txt\n", 3, "column 3"),
        ("market,label\nus,draft.txt\nus,absent.txt\n", 3, "column 'label'"),
    ],
)
def test_manifest_error_names_physical_line_and_column(tmp_path, content, line, column):
    (tmp_path / "draft.txt").write_text("Supplement Facts\n", encoding="utf-8")
    manifest = tmp_path / "labels.csv"
    manifest.write_text(content, encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2
    assert run.stderr.startswith("Error:")
    assert manifest.name in run.stderr and f"line {line}" in run.stderr and column in run.stderr
    assert not (tmp_path / "audit").exists()


@pytest.mark.parametrize("invalid", [b"\x00", b"\xe9"])
def test_invalid_manifest_character_names_position(tmp_path, invalid):
    manifest = tmp_path / "bad-export.csv"
    manifest.write_bytes(b'market,label,notes\r\nus,draft.txt,"Checked\r\nby ' + invalid + b'"\r\n')

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2
    assert f"{manifest.name}, line 3, character column 4" in run.stderr
    assert "Re-export as UTF-8 CSV" in run.stderr
    assert not (tmp_path / "audit").exists()


@pytest.mark.parametrize(
    "content,location,hint",
    [
        ('market,label\n\nus,"draft.txt\n', "line 3", "Check for matching double quotes"),
        ("market;label\nus;draft.txt\n", "line 1, column 'market'", "comma-separated CSV"),
        ("market,label,notes\nus,draft.txt\n", "line 2, column 'notes'", "Add an empty field if unused"),
    ],
)
def test_malformed_manifest_error_explains_how_to_fix_it(tmp_path, content, location, hint):
    manifest = tmp_path / "bad-export.csv"
    manifest.write_text(content, encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2
    assert f"{manifest.name}, {location}" in run.stderr
    assert hint in run.stderr
    assert not (tmp_path / "audit").exists()


def test_oversized_manifest_field_error_explains_how_to_fix_it(tmp_path):
    manifest = tmp_path / "bad-export.csv"
    notes = "A" * (csv.field_size_limit() + 1)
    manifest.write_text(f"market,label,notes\nus,draft.txt,{notes}\n", encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2
    assert f"{manifest.name}, line 2" in run.stderr
    assert "Shorten the field or remove its column" in run.stderr
    assert not (tmp_path / "audit").exists()


def test_batch_preserves_existing_summary_and_avoids_mixed_pair(tmp_path):
    output = tmp_path / "audit"
    output.mkdir()
    previous = output / "summary.json"
    previous.write_bytes(b"previous summary\n")

    run = run_batch(tmp_path, EXAMPLES / "batch.csv")

    assert run.returncode == 2
    assert str(previous.relative_to(tmp_path)) in run.stderr
    assert "Choose a different output directory" in run.stderr
    assert previous.read_bytes() == b"previous summary\n"
    assert not (output / "summary.csv").exists()

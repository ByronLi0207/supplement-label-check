from collections import Counter
import csv
import json
import os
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
        cwd=cwd, capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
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

    examples = (
        ("us-complete", "DEMO-21", "R01"), ("ca-complete", "DEMO-22", "R02"),
        ("us-ambiguous", "DEMO-23", "R01"), ("us-gaps", "DEMO-24", "R03"),
    )
    assert len(summary["labels"]) == len(csv_rows) == len(examples)
    for line, ((name, sku, artwork_rev), json_row, csv_row) in enumerate(
        zip(examples, summary["labels"], csv_rows), start=2,
    ):
        revision, counts = snapshot_counts(name)
        expected = {
            "manifest_line": line, "market": name[:2], "label": f"inputs/{name}.txt",
            "sku": sku, "revision": artwork_rev, **counts,
        }
        assert summary["ruleset_revision"] == revision
        assert {key: json_row[key] for key in expected} == expected
        assert csv_row.pop("ruleset_revision") == revision
        for key in ("manifest_line", *COUNTS):
            csv_row[key] = int(csv_row[key])
        for key in RULE_LISTS:
            csv_row[key] = csv_row[key].split(";") if csv_row[key] else []
        assert {key: csv_row[key] for key in expected} == expected


def test_spreadsheet_manifest_and_grouped_quantity(tmp_path):
    folder = tmp_path / "labels"
    folder.mkdir()
    name = "-Café, Citrus.txt"
    text = (EXAMPLES / "inputs" / "us-complete.txt").read_text(encoding="utf-8")
    text = text.replace("60 Capsules", "1,200 Capsules").replace("\n", "\r\n")
    (folder / name).write_bytes(text.encode("utf-8-sig"))
    manifest = folder / "labels.csv"
    manifest.write_bytes(
        (f'\r\n LaBeL , MArKeT ,Quantity, SKU ,Version\r\n \t\r\n'
         f'"{name}", US ,"1,200",0012,=draft\r\n').encode("utf-8-sig")
    )

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 0, run.stderr
    summary = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))
    _, counts = snapshot_counts("us-complete")
    assert summary["labels"] == [{
        "manifest_line": 4, "market": "us", "label": name, "sku": "0012", "revision": "=draft",
        **counts, "issue_lines": {}, "error": "",
    }]
    with (tmp_path / "audit" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["label"] == f"./{name}"
    assert row["sku"] == "0012"
    assert row["revision"] == "'=draft"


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


@pytest.mark.parametrize(
    "name,csv_name",
    [("label.txt ", "label.txt "), (" label.txt", " label.txt"), (" =label.txt", "./ =label.txt")],
)
def test_batch_preserves_spaces_in_quoted_label_path(tmp_path, name, csv_name):
    (tmp_path / name.strip()).write_bytes((EXAMPLES / "inputs" / "us-complete.txt").read_bytes())
    (tmp_path / name).write_bytes((EXAMPLES / "inputs" / "us-gaps.txt").read_bytes())
    manifest = tmp_path / "labels.csv"
    manifest.write_text(f'market,label\nus,"{name}"\n', encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 1, run.stdout + run.stderr
    output = tmp_path / "audit"
    row = json.loads((output / "summary.json").read_text(encoding="utf-8"))["labels"][0]
    assert row["label"] == name and row["missing"] == 4 and row["error"] == ""
    with (output / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert next(csv.DictReader(stream))["label"] == csv_name


def test_batch_rejects_conflicting_revision_aliases_and_uses_nonblank_alias(tmp_path):
    (tmp_path / "label.txt").write_bytes((EXAMPLES / "inputs" / "us-complete.txt").read_bytes())
    manifest = tmp_path / "aliases.csv"
    manifest.write_text(
        "market,label,sku,revision,version\n"
        "us,label.txt,MAG-120,draft-04,draft-05\n"
        'us,label.txt,MAG-120," ",draft-05\n'
        'us,label.txt,MAG-120,draft-04," "\n'
        "us,label.txt,MAG-120,draft-05,draft-05\n",
        encoding="utf-8",
    )

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2, run.stdout + run.stderr
    assert "Labels checked: 3." in run.stdout and "Rows with errors: 1." in run.stdout
    output = tmp_path / "audit"
    rows = json.loads((output / "summary.json").read_text(encoding="utf-8"))["labels"]
    assert [(row["manifest_line"], row["revision"], row["present"]) for row in rows] == [
        (2, "", None), (3, "draft-05", 6), (4, "draft-04", 6), (5, "draft-05", 6),
    ]
    assert f"{manifest}, line 2, columns 'revision' and 'version'" in rows[0]["error"]
    assert "leave one empty" in rows[0]["error"]
    assert all(row["error"] == "" for row in rows[1:])
    with (output / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert [row["error"] for row in csv.DictReader(stream)] == [row["error"] for row in rows]


def test_ambiguous_cue_alone_returns_follow_up_status(tmp_path):
    manifest = tmp_path / "labels.csv"
    manifest.write_text(f'market,label\nus,"{EXAMPLES / "inputs" / "us-ambiguous.txt"}"\n', encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 1, run.stderr
    assert "Labels with missing text cues: 0. Labels with ambiguous matches: 1." in run.stdout
    row = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))["labels"][0]
    assert row["missing"] == 0
    assert row["ambiguous_rule_ids"] == ["US-SERVING-SIZE"]
    assert row["issue_lines"] == {"US-SERVING-SIZE": [[6, 6]]}
    with (tmp_path / "audit" / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert next(csv.DictReader(stream))["issue_lines"] == "US-SERVING-SIZE: 6"


def test_transcript_read_failures_keep_results_before_and_after_failed_rows(tmp_path):
    complete = (EXAMPLES / "inputs" / "us-complete.txt").read_bytes()
    (tmp_path / "complete.txt").write_bytes(complete)
    (tmp_path / "invalid.txt").write_bytes(b"Supplement Facts\n\xff")
    manifest = tmp_path / "labels.csv"
    manifest.write_text(
        "market,label,sku,revision\n"
        "us,complete.txt,001,first\n"
        "us,missing.txt,002,second\n"
        "us,invalid.txt,003,third\n"
        "us,complete.txt,004,fourth\n",
        encoding="utf-8",
    )

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2, run.stderr
    assert "Labels checked: 2." in run.stdout
    assert "Rows with errors: 2." in run.stdout
    output = tmp_path / "audit"
    rows = json.loads((output / "summary.json").read_text(encoding="utf-8"))["labels"]
    with (output / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))

    assert [(row["manifest_line"], row["sku"], row["revision"]) for row in rows] == [
        (2, "001", "first"), (3, "002", "second"), (4, "003", "third"), (5, "004", "fourth"),
    ]
    assert [(row["sku"], row["revision"]) for row in csv_rows] == [
        (row["sku"], row["revision"]) for row in rows
    ]
    assert [row["present"] for row in rows] == [6, None, None, 6]
    assert [row["present"] for row in csv_rows] == ["6", "", "", "6"]
    assert "column 'label': 'missing.txt'" in rows[1]["error"]
    assert "line 2, column 1: invalid UTF-8" in rows[2]["error"]
    assert [row["error"] for row in csv_rows] == [row["error"] for row in rows]


@pytest.mark.parametrize(
    "content,line,column",
    [
        ("market,label\n\nus\n", 3, "column 'label'"),
        ("market,label\n\nus,\n", 3, "column 'label'"),
        ("market,label,notes\n\n,,waiting for a transcript\n", 3, "column 'market'"),
        ("market,label\n\nuk,draft.txt\n", 3, "column 'market'"),
        ("market,label\n\nus,draft, 1,200.txt\n", 3, "column 3"),
        ("market,label,notes\n\nus,draft.txt\n", 3, "Add an empty field if unused"),
    ],
)
def test_invalid_rows_name_physical_line_and_column_without_stopping_batch(tmp_path, content, line, column):
    (tmp_path / "draft.txt").write_text("Supplement Facts\n", encoding="utf-8")
    manifest = tmp_path / "labels.csv"
    valid = "us,draft.txt,ready\n" if "label,notes" in content else "us,draft.txt\n"
    manifest.write_text(content + valid, encoding="utf-8")

    run = run_batch(tmp_path, manifest)

    assert run.returncode == 2
    rows = json.loads((tmp_path / "audit" / "summary.json").read_text(encoding="utf-8"))["labels"]
    assert len(rows) == 2
    assert rows[0]["manifest_line"] == line and column in rows[0]["error"]
    assert rows[1]["manifest_line"] == line + 1 and rows[1]["error"] == ""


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
        ("\nmarket\nus\n", "line 2, column 'label'", "missing required header"),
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

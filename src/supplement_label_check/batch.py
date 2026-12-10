"""Read batch manifests and render their label summaries."""

from collections import Counter
import csv
from io import StringIO
import json
from pathlib import Path
import re
from typing import Collection, Iterator, TextIO

from .rules import Finding, RULESET_REVISION


_INVALID_MANIFEST_CHARACTER = re.compile(r"[\x00\udc80-\udcff]")


def _manifest_lines(file: TextIO, manifest: Path) -> Iterator[str]:
    for number, line in enumerate(file, start=1):
        invalid = _INVALID_MANIFEST_CHARACTER.search(line)
        if invalid:
            reason = "NUL character" if invalid[0] == "\x00" else "invalid UTF-8 byte"
            raise ValueError(
                f"{manifest}, line {number}, character column {invalid.start() + 1}: {reason}. "
                "Re-export as UTF-8 CSV."
            )
        yield line


def _records(file: TextIO, manifest: Path) -> Iterator[tuple[int, list[str]]]:
    reader = csv.reader(_manifest_lines(file, manifest), skipinitialspace=True, strict=True)
    while True:
        line = reader.line_num + 1
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            detail = str(error)
            if detail.startswith("field larger than field limit"):
                detail = (
                    f"A field exceeds {csv.field_size_limit():,} characters. "
                    "Shorten the field or remove its column."
                )
            else:
                detail = f"{detail}. Check for matching double quotes and remove spaces after a closing quote."
            raise ValueError(f"{manifest}, line {line}: invalid CSV record starts here. {detail}") from error
        if any(field.strip() for field in row):
            yield line, row


def read_manifest(manifest: Path, markets: Collection[str]) -> Iterator[tuple[int, str, str]]:
    # Locate invalid bytes on physical lines, including inside a quoted multiline field.
    with manifest.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as file:
        records = _records(file, manifest)
        header_line, header = next(records, (1, []))
        columns = [name.strip().casefold() for name in header]
        for index, name in enumerate(columns, start=1):
            if not name:
                raise ValueError(f"{manifest}, line {header_line}, column {index}: empty header")
            if name in columns[:index - 1]:
                raise ValueError(f"{manifest}, line {header_line}, column {index}: duplicate header {name!r}")
        for name in ("market", "label"):
            if name not in columns:
                raise ValueError(
                    f"{manifest}, line {header_line}, column {name!r}: missing required header. "
                    "Use a comma-separated CSV with market and label headers."
                )
        market_column, label_column = columns.index("market"), columns.index("label")
        for line, row in records:
            location = f"{manifest}, line {line}"
            if len(row) < len(columns):
                name = columns[len(row)]
                hint = "Fill in this required field." if name in ("market", "label") else "Add an empty field if unused."
                raise ValueError(f"{location}, column {name!r}: missing field. {hint}")
            if len(row) > len(columns):
                raise ValueError(f"{location}, column {len(columns) + 1}: unexpected field. Quote values containing commas.")
            market, label = row[market_column].strip().casefold(), row[label_column].strip()
            if market not in markets:
                raise ValueError(f"{location}, column 'market': expected one of {', '.join(markets)}")
            if not label or any(ord(character) < 32 for character in label):
                raise ValueError(f"{location}, column 'label': expected a nonempty file path on one line")
            yield line, market, label


def summary_row(line: int, market: str, label: str, findings: tuple[Finding, ...]) -> dict:
    counts = Counter(finding.status for finding in findings)
    missing = [finding.rule.id for finding in findings if finding.status == "missing"]
    ambiguous = [
        finding.rule.id for finding in findings if finding.status == "review" and finding.line_ranges
    ]
    return {
        "manifest_line": line,
        "market": market,
        "label": label,
        "present": counts["present"],
        "missing": counts["missing"],
        "review": counts["review"],
        "ambiguous": len(ambiguous),
        "missing_rule_ids": missing,
        "ambiguous_rule_ids": ambiguous,
    }


def summary_files(rows: list[dict]) -> tuple[tuple[str, bytes], ...]:
    csv_file = StringIO(newline="")
    writer = csv.DictWriter(csv_file, fieldnames=(
        "ruleset_revision", "manifest_line", "market", "label", "present", "missing",
        "review", "ambiguous", "missing_rule_ids", "ambiguous_rule_ids",
    ))
    writer.writeheader()
    for row in rows:
        csv_row = {"ruleset_revision": RULESET_REVISION, **row}
        # An explicit relative path prevents spreadsheet programs reading a filename as a formula.
        if row["label"].startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            csv_row["label"] = "./" + row["label"]
        for key in ("missing_rule_ids", "ambiguous_rule_ids"):
            csv_row[key] = ";".join(row[key])
        writer.writerow(csv_row)
    payload = {"ruleset_revision": RULESET_REVISION, "labels": rows}
    return (
        ("summary.csv", csv_file.getvalue().encode("utf-8-sig")),
        ("summary.json", (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")),
    )

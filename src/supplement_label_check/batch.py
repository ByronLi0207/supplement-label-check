"""Read CSV label lists and render their summaries."""

from collections import Counter
import csv
from dataclasses import dataclass
from io import StringIO
import json
from pathlib import Path
import re
from typing import Collection, Iterator, Optional, TextIO

from .rules import Finding, RULESET_REVISION, Span
from .serving_dose import EVIDENCE_LABELS, MISMATCH_ID, MISMATCH_TITLE, ServingDoseMismatch, evidence_heading


_INVALID_MANIFEST_CHARACTER = re.compile(r"[\x00\udc80-\udcff]")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
CORRECTION_FIELDS = (
    "SKU", "Revision", "Lot Number", "Supplier", "Artwork File", "Label",
    "Rule", "Problem", "Label Lines", "Artwork Source", "Label Text",
)


@dataclass(frozen=True)
class LabelRow:
    line: int
    market: str
    label: str
    sku: str
    revision: str
    error: str
    supplier: str = ""
    artwork_file: str = ""
    worksheet: Optional[str] = None
    lot_number: str = ""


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


def _row_error(columns: list[str], row: list[str], market: str, label: str, markets: Collection[str]) -> str:
    if len(row) < len(columns):
        name = columns[len(row)]
        hint = "Fill in this required field." if name in ("market", "label") else "Add an empty field if unused."
        return f"column {name!r}: missing field. {hint}"
    if len(row) > len(columns):
        return f"column {len(columns) + 1}: unexpected field. Quote values containing commas."
    if market not in markets:
        return f"column 'market': expected one of {', '.join(markets)}"
    if not label or any(ord(character) < 32 for character in label):
        return "column 'label': expected a nonempty file path on one line"
    return ""


def read_manifest(manifest: Path, markets: Collection[str], *, corrections: bool = False) -> Iterator[LabelRow]:
    # Locate invalid bytes on physical lines, including inside a quoted multiline field.
    with manifest.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as file:
        records = _records(file, manifest)
        header_line, header = next(records, (1, []))
        columns = [name.strip().casefold() for name in header]
        if corrections:
            columns = [" ".join(name.split()) for name in columns]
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
        lot_column = "lot number" if "lot number" in columns else "lot"
        for line, row in records:
            values = dict(zip(columns, row))
            market = values.get("market", "").strip().casefold()
            label = values.get("label", "")
            revision = values.get("revision", "")
            version = values.get("version", "")
            revision = revision if revision.strip() else ""
            version = version if version.strip() else ""
            draft = revision or version
            error = _row_error(columns, row, market, label, markets)
            if not error and revision and version and revision != version:
                draft = ""
                error = (
                    f"CSV {manifest}, line {line}, columns 'revision' and 'version': conflicting values. "
                    "Use the same value in both columns or leave one empty."
                )
            supplier = artwork_file = lot_number = ""
            if corrections:
                supplier = values.get("supplier", "")
                artwork_file = values.get("artwork file", "")
                lot_number = values.get(lot_column, "")
                artwork_rev = values.get("artwork rev", "")
                if not error and artwork_rev.strip():
                    if draft and draft != artwork_rev:
                        column = "revision" if revision else "version"
                        draft = ""
                        error = (
                            f"CSV {manifest}, line {line}, columns {column!r} and 'artwork rev': conflicting values. "
                            "Use the same value in both columns or leave one empty."
                        )
                    else:
                        draft = artwork_rev
            yield LabelRow(line, market, label, values.get("sku", ""), draft, error, supplier, artwork_file,
                           worksheet=values.get("worksheet") or None, lot_number=lot_number)


def correction_rows(
    row: LabelRow, findings: tuple[Finding, ...], serving_dose_mismatch: Optional[ServingDoseMismatch],
    transcript_text: str, *, source_rows: Optional[list[Optional[int]]] = None,
) -> list[dict]:
    """Return one correction per missing cue, ambiguous cue or dose conflict."""
    transcript_lines = transcript_text.splitlines()
    issues: list[dict] = []

    def add(rule: str, problem: str, ranges: tuple[Span, ...]) -> None:
        locations = ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in ranges)
        excerpts = ["\n".join(transcript_lines[first - 1:last]) for first, last in ranges]
        issue = {
            "SKU": row.sku, "Revision": row.revision, "Supplier": row.supplier,
            "Artwork File": row.artwork_file, "Label": "" if row.artwork_file.strip() else row.label,
            "Rule": rule, "Problem": problem, "Label Lines": locations,
            "Label Text": "\n".join(excerpts) if excerpts else "No matching text",
        }
        if row.lot_number.strip():
            issue["Lot Number"] = row.lot_number
        if source_rows:
            export_rows = sorted({
                source_row
                for first, last in ranges
                for source_row in source_rows[first - 1:last]
                if source_row is not None
            })
            source = Path(row.label).name
            if row.worksheet is not None:
                source += f", worksheet {row.worksheet!r}"
            if export_rows:
                noun = "row" if len(export_rows) == 1 else "rows"
                numbers = ", ".join(map(str, export_rows))
                source += f" ({noun} {numbers})"
            if export_rows or row.worksheet is not None:
                issue["Artwork Source"] = source
        issues.append(issue)

    for finding in findings:
        if finding.status == "missing":
            add(finding.rule.id, f"Missing text cue for {finding.rule.title}", finding.line_ranges)
        elif finding.status == "review" and finding.line_ranges:
            add(finding.rule.id, f"Ambiguous text cue for {finding.rule.title}", finding.line_ranges)
    if serving_dose_mismatch:
        ranges = tuple(sorted({item.lines for _, item in serving_dose_mismatch.entries()}))
        add(MISMATCH_ID, MISMATCH_TITLE, ranges)
    return issues


def correction_markdown_fields(rows: list[dict]) -> tuple[str, ...]:
    """Keep the transcript path visible when the artwork file is missing."""
    fields = ("SKU", "Revision", "Lot Number", "Artwork File")
    if any(not row["Artwork File"].strip() for row in rows):
        fields += ("Label",)
    fields += ("Problem", "Label Lines", "Artwork Source", "Label Text")
    if rows:
        fields = tuple(field for field in fields if any(row.get(field, "").strip() for row in rows))
    else:
        fields = tuple(field for field in fields if field not in ("Lot Number", "Artwork Source"))
    return fields


def summary_row(
    row: LabelRow, findings: tuple[Finding, ...] = (), *,
    error: str = "", serving_dose_mismatch: Optional[ServingDoseMismatch] = None,
) -> dict:
    error = error or row.error
    counts = Counter(finding.status for finding in findings)
    missing = [finding.rule.id for finding in findings if finding.status == "missing"]
    ambiguous = [
        finding.rule.id for finding in findings if finding.status == "review" and finding.line_ranges
    ]
    result = {
        "manifest_line": row.line,
        "market": row.market,
        "label": row.label,
        "sku": row.sku,
        "revision": row.revision,
        "present": None if error else counts["present"],
        "missing": None if error else counts["missing"],
        "review": None if error else counts["review"],
        "ambiguous": None if error else len(ambiguous),
        "missing_rule_ids": missing,
        "ambiguous_rule_ids": ambiguous,
        "issue_lines": {
            finding.rule.id: finding.line_ranges for finding in findings
            if finding.status in ("missing", "review") and finding.line_ranges
        },
        "error": error,
    }
    if serving_dose_mismatch:
        entries = serving_dose_mismatch.entries()
        result["issue_lines"][MISMATCH_ID] = tuple(sorted({item.lines for _, item in entries}))
        result["serving_dose_mismatch"] = {
            field: {"lines": item.lines, "text": item.text} for field, item in entries
        }
    return result


def summary_files(rows: list[dict]) -> tuple[tuple[str, bytes], ...]:
    csv_file = StringIO(newline="")
    fields = (
        "ruleset_revision", "manifest_line", "market", "label", "sku", "revision", "present", "missing",
        "review", "ambiguous", "missing_rule_ids", "ambiguous_rule_ids", "issue_lines", "error",
    )
    if any("serving_dose_mismatch" in row for row in rows):
        fields += ("serving_dose_mismatch",)
    writer = csv.DictWriter(csv_file, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        csv_row = {"ruleset_revision": RULESET_REVISION, **row}
        # An explicit relative path prevents spreadsheet programs reading a filename as a formula.
        if row["label"].lstrip().startswith(_FORMULA_PREFIXES):
            csv_row["label"] = "./" + row["label"]
        # Keep text that looks like a formula literal when a spreadsheet opens the CSV.
        for key in ("market", "sku", "revision"):
            if row[key].lstrip().startswith(_FORMULA_PREFIXES):
                csv_row[key] = "'" + row[key]
        for key in ("missing_rule_ids", "ambiguous_rule_ids"):
            csv_row[key] = ";".join(row[key])
        csv_issues = []
        for rule_id, ranges in row["issue_lines"].items():
            lines = ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in ranges)
            csv_issues.append(f"{rule_id}: {lines}")
        csv_row["issue_lines"] = ";".join(csv_issues)
        if "serving_dose_mismatch" in row:
            csv_row["serving_dose_mismatch"] = "\n".join(
                f"{evidence_heading(EVIDENCE_LABELS[field], item['lines'])} {item['text']}"
                for field, item in row["serving_dose_mismatch"].items()
            )
        writer.writerow(csv_row)
    payload = {"ruleset_revision": RULESET_REVISION, "labels": rows}
    return (
        ("summary.csv", csv_file.getvalue().encode("utf-8-sig")),
        ("summary.json", (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")),
    )

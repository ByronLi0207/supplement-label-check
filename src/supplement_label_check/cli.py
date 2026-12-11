"""Command line entry point for the two label checklists."""

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
import re
import sys
from typing import Optional, TextIO

from . import artwork, batch, canada, specs, us
from .reports import Report, markdown_report, pdf_report
from .rules import evaluate
from .serving_dose import DIVIDED_DAILY_NOTICE, EVIDENCE_LABELS, compare_serving_dose, evidence_heading
from .table_output import table_file
from .transcript import UNEXPECTED_CONTROL


MARKETS = {
    "ca": (
        "Canada | Natural health products",
        "Comparison basis: selected amended federal label requirements. "
        "Review the transition, exemptions and product licence before interpreting text gaps.",
        canada.RULES,
    ),
    "us": (
        "United States | Dietary supplements",
        "Comparison basis: selected federal requirements for a typical retail package. "
        "Review product-specific rules, any exemptions and the artwork before interpreting text gaps.",
        us.RULES,
    ),
}
MAX_LABEL_BYTES = 1024 * 1024
_REVIEW_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")


class TranscriptError(ValueError):
    """A transcript file cannot be read as label text."""


def _transcript_position(prefix: str) -> str:
    lines = re.split(r"\r\n|[\r\n\u0085\u2028\u2029]", prefix)
    return f"line {len(lines)}, column {len(lines[-1]) + 1}"


def _read_transcript(path: Path) -> str:
    with path.open("rb") as file:
        data = file.read(MAX_LABEL_BYTES + 1)
    if len(data) > MAX_LABEL_BYTES:
        raise TranscriptError("label transcript exceeds the 1 MiB limit. Save only the label text in the file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].decode("utf-8")
        position = _transcript_position(prefix)
        raise TranscriptError(f"{position}: invalid UTF-8. Save the transcript as UTF-8 plain text.") from error
    return _validate_transcript(text)


def _validate_transcript(text: str) -> str:
    control = UNEXPECTED_CONTROL.search(text)
    if control:
        position = _transcript_position(text[:control.start()])
        code = ord(control[0])
        raise TranscriptError(f"{position}: unexpected control character U+{code:04X}. "
                              "Remove it and save the transcript as UTF-8 plain text.")
    if not text.strip():
        raise TranscriptError("label transcript is empty. Add the label text and save the file.")
    return text


def _read_label(
    path: Path, *, artwork_exports: bool = True, source_rows: Optional[list[Optional[int]]] = None,
    worksheet: Optional[str] = None,
) -> tuple[str, Optional[str]]:
    if artwork_exports and (path.suffix.lower() in artwork.EXTENSIONS or worksheet is not None):
        transcript, source = artwork.read_artwork(path, MAX_LABEL_BYTES, source_rows=source_rows, worksheet=worksheet)
        return _validate_transcript(transcript), source
    return _read_transcript(path), None


def _check_text(
    market: str, text: str, review_id: Optional[str] = None, *, artwork_source: Optional[str] = None,
) -> Report:
    market_name, scope, rules = MARKETS[market]
    mismatch, divided_daily = compare_serving_dose(text, market)
    findings = us.evaluate_transcript(text) if market == "us" else evaluate(text, rules)
    return Report(
        market_name, scope, findings, review_id=review_id,
        serving_dose_mismatch=mismatch, serving_dose_divided_daily=divided_daily,
        artwork_source=artwork_source,
    )


def check_label(
    market: str, path: Path, *, review_id: Optional[str] = None, worksheet: Optional[str] = None,
) -> Report:
    if review_id is not None and not _REVIEW_ID.fullmatch(review_id):
        raise ValueError("--review-id must be 1 to 32 ASCII letters, digits, hyphens or underscores, "
                         "starting with a letter or digit")
    text, source = _read_label(path, worksheet=worksheet)
    return _check_text(market, text, review_id, artwork_source=source)


def _write_reports(report: Report, output_dir: Path) -> None:
    _write_outputs(output_dir, (
        ("report.md", markdown_report(report).encode("utf-8")),
        ("report.pdf", pdf_report(report)),
    ))


def _write_outputs(output_dir: Path, outputs: tuple[tuple[str, bytes], ...]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        with ExitStack() as stack:
            files = []
            for name, _ in outputs:
                path = output_dir / name
                files.append(stack.enter_context(path.open("xb")))
                created.append(path)
            for file, (_, contents) in zip(files, outputs):
                file.write(contents)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def _batch_main(argv) -> int:
    parser = argparse.ArgumentParser(
        prog=f"{Path(sys.argv[0]).name} batch",
        description="Check labels from a label list CSV.",
    )
    parser.add_argument("label_list", metavar="label-list.csv", type=Path,
                        help="UTF-8 CSV with market and label columns and optional sku and revision columns")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for new output files")
    parser.add_argument("--artwork-exports", action="store_true",
                        help="read .csv and .xlsx label files as artwork exports")
    parser.add_argument("--fail-on-dose-conflict", action="store_true",
                        help="return exit code 1 for serving size and directions conflicts in batch summaries")
    parser.add_argument("--corrections", action="store_true", help="write one table with a row per issue")
    parser.add_argument("--format", choices=("csv", "markdown"), help="format for the corrections table (default: csv)")
    args = parser.parse_args(argv)
    if args.format and not args.corrections:
        parser.error("--format requires --corrections")

    rows = []
    corrections = []
    try:
        for row in batch.read_manifest(args.label_list, MARKETS, corrections=args.corrections):
            if row.error:
                if args.corrections:
                    location = f"{args.label_list}, line {row.line}"
                    raise ValueError(row.error if row.error.startswith("CSV ") else f"{location}, {row.error}")
                rows.append(batch.summary_row(row))
                continue
            try:
                source_rows = [] if args.artwork_exports and args.corrections else None
                path = args.label_list.parent / row.label
                worksheet = row.worksheet if args.artwork_exports else None
                if worksheet is not None and path.suffix.lower() != ".xlsx":
                    raise artwork.ArtworkError("the 'worksheet' column requires an XLSX artwork export.")
                text, _ = _read_label(
                    path, artwork_exports=args.artwork_exports, source_rows=source_rows, worksheet=worksheet,
                )
                report = _check_text(row.market, text)
            except (OSError, TranscriptError, artwork.ArtworkError) as error:
                detail = error.strerror if isinstance(error, OSError) else str(error)
                problem = f"column 'label': {row.label!r}: {detail}"
                if args.corrections:
                    hint = " Check the transcript path or file permissions." if isinstance(error, OSError) else ""
                    raise ValueError(f"{args.label_list}, line {row.line}, {problem}{hint}") from error
                rows.append(batch.summary_row(row, error=problem))
            else:
                rows.append(batch.summary_row(row, report.findings, serving_dose_mismatch=report.serving_dose_mismatch))
                if args.corrections:
                    corrections.extend(batch.correction_rows(
                        row, report.findings, report.serving_dose_mismatch, text, source_rows=source_rows,
                    ))
        if not rows:
            raise ValueError(f"{args.label_list}: label list contains no labels")
        if args.corrections:
            output_format = args.format or "csv"
            fields = batch.CORRECTION_FIELDS
            if output_format == "markdown":
                fields = batch.correction_markdown_fields(corrections)
            elif not corrections:
                fields = tuple(field for field in fields if field not in ("Lot Number", "Artwork Source"))
            output = table_file(
                "corrections", fields, corrections, output_format, once=("Revision", "Artwork File", "Label"),
            )
            _write_outputs(args.output_dir, (output,))
            print(f"Corrections found: {len(corrections)}. Labels checked: {len(rows)}.")
            _print_terminal(f"See {args.output_dir / output[0]}.")
            return int(bool(corrections))
        _write_outputs(args.output_dir, batch.summary_files(rows))
    except FileExistsError as error:
        print(f"Error: output already exists at {error.filename}. Choose a different output directory.",
              file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    checked = [row for row in rows if not row["error"]]
    row_errors = len(rows) - len(checked)
    with_missing = sum(row["missing"] > 0 for row in checked)
    with_ambiguity = sum(row["ambiguous"] > 0 for row in checked)
    with_dose_conflict = sum("serving_dose_mismatch" in row for row in checked)
    dose_summary = f" Labels with serving size and directions conflicts: {with_dose_conflict}." if with_dose_conflict else ""
    print(f"Labels checked: {len(checked)}. Labels with missing text cues: {with_missing}. "
          f"Labels with ambiguous matches: {with_ambiguity}. Rows with errors: {row_errors}.{dose_summary}")
    _print_terminal(f"See {args.output_dir / 'summary.csv'} or {args.output_dir / 'summary.json'}.")
    needs_review = bool(with_missing or with_ambiguity or (args.fail_on_dose_conflict and with_dose_conflict))
    return 2 if row_errors else int(needs_review)


def _compare_specs_main(argv) -> int:
    parser = argparse.ArgumentParser(
        prog=f"{Path(sys.argv[0]).name} compare-specs",
        description="Compare proof amounts, serving sizes and bottle counts with approved specs.",
    )
    parser.add_argument("proof", metavar="draft-facts.csv", type=Path)
    parser.add_argument("approved", metavar="approved-specs.csv", type=Path)
    parser.add_argument("--artwork-register", type=Path, help="CSV with SKU and artwork revision for the proof")
    parser.add_argument("--scope", type=Path, help="CSV with the SKU and artwork revision of each expected proof")
    report_mode = parser.add_mutually_exclusive_group()
    report_mode.add_argument("--proof-status", action="store_true",
                             help="write one status row per expected proof (requires --scope)")
    report_mode.add_argument("--weekly-handoff", action="store_true",
                             help="write the proof status and differences tables together (requires --scope)")
    parser.add_argument("--check-dv", action="store_true", help="check supplied numeric %%DV (included with --scope)")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for new comparison files")
    parser.add_argument("--format", choices=("csv", "markdown"), default="csv", help="table format (default: csv)")
    args = parser.parse_args(argv)
    if args.proof_status and not args.scope:
        parser.error("--proof-status requires --scope")
    if args.weekly_handoff and not args.scope:
        parser.error("--weekly-handoff requires --scope")
    show_status = args.proof_status or args.weekly_handoff
    try:
        comparison = specs.compare_spec_tables(
            args.proof, args.approved, args.artwork_register, scope_csv=args.scope, check_dv=args.check_dv,
            include_status=show_status, include_differences=not args.proof_status,
        )
        sources = (args.proof, args.approved, args.scope) if args.scope else None
        outputs = []
        if show_status:
            outputs.append(specs.proof_status_file(
                comparison.statuses, args.format, sources, artwork_register=args.artwork_register,
                check_serving_size=comparison.check_serving_size,
            ))
        if not args.proof_status:
            serving_sources = (args.proof, args.approved) if comparison.check_serving_size else None
            outputs.append(specs.difference_file(
                comparison.differences, args.format, scope_sources=sources, serving_sources=serving_sources,
                artwork_register=args.artwork_register if args.weekly_handoff or serving_sources else None,
                check_dv=args.check_dv, weekly_handoff=args.weekly_handoff,
            ))
        _write_outputs(args.output_dir, tuple(outputs))
    except FileExistsError as error:
        print(f"Error: output already exists at {error.filename}. Choose a different output directory.",
              file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    if show_status:
        counts = Counter(row["Status"] for row in comparison.statuses)
        missing_specs = counts[specs.APPROVED_SPECS_MISSING]
        spec_summary = f" Approved specs missing: {missing_specs}." if args.weekly_handoff or missing_specs else ""
        print(f"Proofs due: {len(comparison.statuses)}. No differences in compared fields: {counts[specs.PROOF_MATCHES]}. "
              f"Differences found: {counts[specs.PROOF_DIFFERS]}. "
              f"Proofs not received: {counts[specs.PROOF_NOT_RECEIVED]}.{spec_summary}")
    else:
        rows = comparison.differences
        missing = sum(row["Problem"] == specs.PROOF_NOT_RECEIVED for row in rows)
        missing_summary = f" Expected proofs missing: {missing}." if args.scope else ""
        print(f"Differences found: {len(rows) - missing}.{missing_summary} "
              f"SKU and revision pairs affected: {comparison.affected}.")
    _print_terminal(f"See {' and '.join(str(args.output_dir / name) for name, _ in outputs)}.")
    return int(bool(comparison.affected))


def _prepare_specs_main(argv) -> int:
    from .spec_exports import prepare_spec_exports

    parser = argparse.ArgumentParser(
        prog=f"{Path(sys.argv[0]).name} prepare-specs",
        description="Use a column map to prepare three CSV exports for the weekly proof check.",
    )
    parser.add_argument("proof", metavar="raw-proof.csv", type=Path)
    parser.add_argument("approved", metavar="raw-approved.csv", type=Path)
    parser.add_argument("scope", metavar="raw-due-list.csv", type=Path)
    parser.add_argument("--column-map", required=True, type=Path, help="CSV with Export, Source Column and CSV Column")
    parser.add_argument("--decimal-comma", action="store_true",
                        help="read decimal commas and space-grouped thousands in the proof and approved exports")
    parser.add_argument("--day-first-dates", action="store_true",
                        help="read D/M/YYYY due dates in the due-list export")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for the three prepared CSVs")
    args = parser.parse_args(argv)
    try:
        counts, outputs = prepare_spec_exports(
            args.proof, args.approved, args.scope, args.column_map, decimal_comma=args.decimal_comma,
            day_first_dates=args.day_first_dates,
        )
        _write_outputs(args.output_dir, outputs)
    except FileExistsError as error:
        print(f"Error: output already exists at {error.filename}. Choose a different output directory.",
              file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(f"Rows prepared. Proof: {counts[0]}. Approved: {counts[1]}. Due list: {counts[2]}.")
    _print_terminal(f"See {', '.join(str(args.output_dir / name) for name, _ in outputs)}.")
    return 0


def _print_terminal(message: str, *, file: Optional[TextIO] = None) -> None:
    stream = sys.stdout if file is None else file
    try:
        print(message, file=stream)
    except UnicodeEncodeError:
        encoding = stream.encoding
        print(message.encode(encoding, errors="backslashreplace").decode(encoding), file=stream)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "batch":
        return _batch_main(argv[1:])
    if argv and argv[0] == "compare-specs":
        return _compare_specs_main(argv[1:])
    if argv and argv[0] == "prepare-specs":
        return _prepare_specs_main(argv[1:])
    parser = argparse.ArgumentParser(
        description="Check a supplement label transcript or artwork export against selected official rules.",
        epilog="Use %(prog)s batch --help for label lists, %(prog)s compare-specs --help for approved specs, "
               "or %(prog)s prepare-specs --help to map weekly exports.",
    )
    parser.add_argument("market", choices=MARKETS, help="ca for Canada or us for the United States")
    parser.add_argument("label", type=Path, help="UTF-8 plain text or an artwork CSV/XLSX with panel and text columns")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for both new reports")
    parser.add_argument("--review-id", help="optional non-sensitive identifier for both reports")
    parser.add_argument("--worksheet", help="exact worksheet title for XLSX artwork (default: first worksheet)")
    parser.add_argument("--details", action="store_true", help="show serving size and directions evidence in the terminal")
    args = parser.parse_args(argv)

    try:
        report = check_label(args.market, args.label, review_id=args.review_id, worksheet=args.worksheet)
        _write_reports(report, args.output_dir)
    except FileExistsError as error:
        _print_terminal(f"Error: output already exists at {error.filename}. Choose a different output directory.",
                        file=sys.stderr)
        return 2
    except (TranscriptError, artwork.ArtworkError) as error:
        _print_terminal(f"Error: {args.label}: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        _print_terminal(f"Error: {error}", file=sys.stderr)
        return 2
    missing = sum(finding.status == "missing" for finding in report.findings)
    ambiguous = sum(finding.status == "review" and bool(finding.line_ranges) for finding in report.findings)
    mismatch = report.serving_dose_mismatch
    dose_summary = " Serving size and directions conflicts: 1." if mismatch else ""
    if report.serving_dose_divided_daily:
        dose_summary = f" {DIVIDED_DAILY_NOTICE}"
    _print_terminal(f"Checks with no matching text: {missing}. Checks with ambiguous matches: {ambiguous}.{dose_summary}")
    if report.artwork_source:
        _print_terminal(report.artwork_source)
    _print_terminal(f"See {args.output_dir / 'report.md'} or {args.output_dir / 'report.pdf'} for findings and manual checks.")
    if args.details and mismatch:
        for field, evidence in mismatch.entries():
            _print_terminal(evidence_heading(EVIDENCE_LABELS[field], evidence.lines))
            _print_terminal(evidence.text)
    return 0

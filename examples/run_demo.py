"""Regenerate or verify fictional label report pairs from the installed package."""

import argparse
import re
from hashlib import sha256
from io import BytesIO
from itertools import groupby
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from bilingual_label import transcript
from supplement_label_check.cli import check_label
from supplement_label_check.reports import markdown_report, pdf_report


HERE = Path(__file__).resolve().parent
CASES = (
    ("ca", "ca-complete"),
    ("ca", "ca-gaps"),
    ("us", "us-complete"),
    ("us", "us-gaps"),
)
BILINGUAL_CASE = ("ca", "ca-bilingual")
AMBIGUOUS_CASE = ("us", "us-ambiguous")
FINDING_HEADING = re.compile(r"^([A-Z]{2}-[A-Z0-9-]+) \| ")
INDEX_LINK = re.compile(r"\]\(#rule-([a-z0-9-]+)\)")


def _report_for_case(market, name):
    if (market, name) != BILINGUAL_CASE:
        return check_label(market, HERE / "inputs" / f"{name}.txt")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "label.txt"
        path.write_text(transcript(), encoding="utf-8")
        return check_label(market, path)


def _destination_finding(position, headings):
    if len(position) != 4 or position[0] != "/XYZ":
        raise ValueError("A PDF index link has an unsupported destination.")
    _, x, y, _ = position
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        raise ValueError("A PDF index link is missing destination coordinates.")
    matches = [
        rule for rule, left, baseline, size in headings
        if isclose(left, x, abs_tol=0.1) and size <= y - baseline <= 2 * size
    ]
    if len(matches) != 1:
        raise ValueError("A PDF index link does not land above a finding heading.")
    return matches[0]


def _pdf_signature(contents: bytes, expected_index):
    from pypdf import PdfReader, mult

    reader = PdfReader(BytesIO(contents))
    page_numbers = {page.indirect_reference.idnum: index for index, page in enumerate(reader.pages)}
    page_text = []
    headings_by_page = []
    for page in reader.pages:
        headings = []

        def heading_visitor(text, cm, tm, font, size):
            match = FINDING_HEADING.match(text.lstrip())
            if match and font and font.get("/BaseFont") == "/Helvetica-Bold":
                x, y = mult(tm, cm)[4:]
                headings.append((match[1].lower(), x, y, size))

        page_text.append(page.extract_text(visitor_text=heading_visitor))
        headings_by_page.append(headings)

    signature = []
    index_rules = []
    for page, text in zip(reader.pages, page_text):
        links = []
        index_rects = []
        box = page.cropbox
        for reference in page.get("/Annots", []):
            annotation = reference.get_object()
            rect = tuple(float(value) for value in annotation["/Rect"])
            left, bottom, right, top = rect
            if not (box.left <= left < right <= box.right and box.bottom <= bottom < top <= box.top):
                raise ValueError("A PDF link rectangle is empty or extends off the page.")
            if "/Dest" in annotation:
                target_page, *position = annotation["/Dest"]
                number = page_numbers[target_page.idnum]
                rule = _destination_finding(position, headings_by_page[number])
                index_rects.append((-top, left, rule))
                target = ("page", number, *position)
            else:
                target = ("url", annotation["/A"]["/URI"])
            links.append((rect, target))
        index_rules.extend(rule for _, _, rule in sorted(index_rects))
        signature.append((text, links))

    # A wrapped label can yield several adjacent clickable rectangles for one link.
    if [rule for rule, _ in groupby(index_rules)] != expected_index:
        raise ValueError("PDF index links do not land on their named findings.")
    return signature


def _preview_matches(reports: Path) -> bool:
    try:
        preview = ElementTree.parse(reports / "us-gaps-preview.svg").getroot()
    except (OSError, ElementTree.ParseError):
        return False
    pdf_digest = sha256((reports / "us-gaps.pdf").read_bytes()).hexdigest()
    return preview.get("data-source-sha256") == pdf_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output-dir", default=Path("demo"), type=Path)
    mode.add_argument("--check", action="store_true", help="verify the committed reports without writing")
    parser.add_argument(
        "--include-bilingual", action="store_true", help="also generate the bilingual Canadian report pair",
    )
    parser.add_argument(
        "--include-ambiguous", action="store_true", help="also generate the ambiguous US serving-size report pair",
    )
    parser.add_argument("--overwrite", action="store_true", help="allow replacement of existing demo reports")
    args = parser.parse_args()
    if args.check and args.overwrite:
        parser.error("--overwrite cannot be used with --check")

    destination = HERE / "reports" if args.check else args.output_dir
    cases = CASES
    if args.check or args.include_bilingual:
        cases += (BILINGUAL_CASE,)
    if args.check or args.include_ambiguous:
        cases += (AMBIGUOUS_CASE,)
    if not args.check:
        destination.mkdir(parents=True, exist_ok=True)
        for _, name in cases:
            for suffix in (".md", ".pdf"):
                path = destination / (name + suffix)
                if path.is_symlink() or (path.exists() and not path.is_file()):
                    parser.exit(1, f"Report path {path} is not a regular file.\n")
                if path.exists() and not args.overwrite:
                    parser.exit(1, f"Report {path} already exists. Use --overwrite or choose another directory.\n")
    for market, name in cases:
        report = _report_for_case(market, name)
        markdown = markdown_report(report).encode("utf-8")
        pdf = pdf_report(report)
        markdown_path = destination / f"{name}.md"
        pdf_path = destination / f"{name}.pdf"
        if args.check:
            if not markdown_path.is_file() or not pdf_path.is_file():
                parser.exit(1, f"Missing committed reports for {name}.\n")
            if markdown_path.read_bytes() != markdown:
                parser.exit(1, f"Regenerate {markdown_path.name}. Its Markdown changed.\n")
            expected_index = INDEX_LINK.findall(markdown.decode("utf-8"))
            try:
                committed = _pdf_signature(pdf_path.read_bytes(), expected_index)
                fresh = _pdf_signature(pdf, expected_index)
            except ValueError as error:
                parser.exit(1, f"Regenerate {pdf_path.name}. {error}\n")
            if committed != fresh:
                parser.exit(1, f"Regenerate {pdf_path.name}. Its PDF text, links or link rectangles changed.\n")
        else:
            mode = "wb" if args.overwrite else "xb"
            for path, contents in ((markdown_path, markdown), (pdf_path, pdf)):
                with path.open(mode) as report_file:
                    report_file.write(contents)
        print(f"{name}: " + " | ".join(report.summary()))

    if args.check:
        print("All 4 example report pairs match.")
        print("Bilingual Canadian report pair matches.")
        print("Ambiguous US report pair matches.")
        print("PDF link rectangles and named finding destinations match.")
        if not _preview_matches(destination):
            parser.exit(1, "Refresh the US gap preview with python examples/render_preview.py.\n")
        print("US gap preview matches the committed PDF source.")
    else:
        print(f"Wrote {len(cases)} report pairs to {destination}.")


if __name__ == "__main__":
    main()

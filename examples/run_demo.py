"""Regenerate the four fictional label reports from the installed package."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from supplement_label_check.cli import check_label
from supplement_label_check.reports import markdown_report, pdf_report


HERE = Path(__file__).resolve().parent
CASES = (
    ("ca", "ca-complete"),
    ("ca", "ca-gaps"),
    ("us", "us-complete"),
    ("us", "us-gaps"),
)


def _pdf_signature(contents: bytes):
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(contents))
    page_numbers = {page.indirect_reference.idnum: index for index, page in enumerate(reader.pages)}

    def link_target(reference):
        annotation = reference.get_object()
        if "/Dest" in annotation:
            page, *position = annotation["/Dest"]
            return ("page", page_numbers[page.idnum], *position)
        return ("url", annotation["/A"]["/URI"])

    return [
        (
            page.extract_text(),
            [link_target(ref) for ref in page.get("/Annots", [])],
        )
        for page in reader.pages
    ]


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
    parser.add_argument("--overwrite", action="store_true", help="allow replacement of existing demo reports")
    args = parser.parse_args()
    if args.check and args.overwrite:
        parser.error("--overwrite cannot be used with --check")

    destination = HERE / "reports" if args.check else args.output_dir
    if not args.check:
        destination.mkdir(parents=True, exist_ok=True)
        for _, name in CASES:
            for suffix in (".md", ".pdf"):
                path = destination / (name + suffix)
                if path.is_symlink() or (path.exists() and not path.is_file()):
                    parser.exit(1, f"Report path {path} is not a regular file.\n")
                if path.exists() and not args.overwrite:
                    parser.exit(1, f"Report {path} already exists. Use --overwrite or choose another directory.\n")
    for market, name in CASES:
        report = check_label(market, HERE / "inputs" / f"{name}.txt")
        markdown = markdown_report(report).encode("utf-8")
        pdf = pdf_report(report)
        markdown_path = destination / f"{name}.md"
        pdf_path = destination / f"{name}.pdf"
        if args.check:
            if not markdown_path.is_file() or not pdf_path.is_file():
                parser.exit(1, f"Missing committed reports for {name}.\n")
            if markdown_path.read_bytes() != markdown:
                parser.exit(1, f"Regenerate {markdown_path.name}. Its Markdown changed.\n")
            if _pdf_signature(pdf_path.read_bytes()) != _pdf_signature(pdf):
                parser.exit(1, f"Regenerate {pdf_path.name}. Its PDF text or links changed.\n")
        else:
            mode = "wb" if args.overwrite else "xb"
            for path, contents in ((markdown_path, markdown), (pdf_path, pdf)):
                with path.open(mode) as report_file:
                    report_file.write(contents)
        print(f"{name}: " + " | ".join(report.summary()))

    if args.check:
        print("All 4 example report pairs match.")
        if not _preview_matches(destination):
            parser.exit(1, "Refresh the US gap preview with python examples/render_preview.py.\n")
        print("US gap preview matches the committed PDF source.")
    else:
        print(f"Wrote 4 report pairs to {destination}.")


if __name__ == "__main__":
    main()

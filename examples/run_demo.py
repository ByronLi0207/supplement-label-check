"""Regenerate the four fictional label reports from the installed package."""

import argparse
from io import BytesIO
from pathlib import Path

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
    return [
        (
            page.extract_text(),
            [
                ref.get_object()["/A"]["/URI"]
                for ref in page.get("/Annots", [])
            ],
        )
        for page in reader.pages
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output-dir", default=Path("demo"), type=Path)
    mode.add_argument("--check", action="store_true", help="verify the committed reports without writing")
    args = parser.parse_args()

    destination = HERE / "reports" if args.check else args.output_dir
    if not args.check:
        destination.mkdir(parents=True, exist_ok=True)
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
            markdown_path.write_bytes(markdown)
            pdf_path.write_bytes(pdf)
        print(f"{name}: " + " | ".join(report.summary()))

    if args.check:
        print("All 4 example report pairs match.")
    else:
        print(f"Wrote 4 report pairs to {destination}.")


if __name__ == "__main__":
    main()

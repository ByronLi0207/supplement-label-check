"""Render or verify the README preview from the committed US gap report."""

import argparse
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pymupdf


REPORTS = Path(__file__).resolve().parent / "reports"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def _amount_finding(document):
    for page in document:
        rows = sorted(
            (
                (
                    pymupdf.Rect(line["bbox"]),
                    "".join(span["text"] for span in line["spans"]),
                )
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
            ),
            key=lambda row: row[0].y0,
        )
        for index, (box, text) in enumerate(rows):
            if not text.startswith("US-AMOUNT-HEADING | "):
                continue
            bottom = box.y1
            for later_box, later_text in rows[index + 1:]:
                if later_box.y0 > page.rect.height - 48 or (
                    later_text.startswith("US-") and " | " in later_text
                ):
                    break
                bottom = max(bottom, later_box.y1)
            return page, pymupdf.Rect(36, box.y0 - 5, page.rect.width - 36, bottom + 6)
    raise SystemExit("The US gap report needs a per-serving amount finding for the preview.")


def render_preview(pdf: bytes) -> str:
    with pymupdf.open("pdf", pdf) as document, pymupdf.open() as cropped, pymupdf.open() as excerpt:
        overview = document[0]
        index = overview.search_for("Manual check index")
        if not index:
            raise SystemExit("The first page must contain the manual check index to set the overview crop.")
        overview_clip = pymupdf.Rect(36, 36, overview.rect.width - 36, index[0].y0 - 2)
        finding, finding_clip = _amount_finding(document)
        for source, rectangle in ((overview, overview_clip), (finding, finding_clip)):
            cropped.insert_pdf(document, from_page=source.number, to_page=source.number, links=False, annots=False)
            cropped[-1].clip_to_rect(rectangle)
        separator = 13
        finding_top = overview_clip.height + separator
        page = excerpt.new_page(width=overview_clip.width, height=finding_top + finding_clip.height)
        page.show_pdf_page(
            pymupdf.Rect(0, 0, page.rect.width, overview_clip.height), cropped, 0, clip=overview_clip,
        )
        page.draw_line(
            (16, overview_clip.height + separator / 2),
            (page.rect.width - 16, overview_clip.height + separator / 2),
            color=(0.82, 0.86, 0.90),
            width=0.7,
        )
        page.show_pdf_page(
            pymupdf.Rect(0, finding_top, page.rect.width, page.rect.height), cropped, 1, clip=finding_clip,
        )
        preview = ElementTree.fromstring(page.get_svg_image())
        description = overview.get_text(clip=overview_clip) + "\n" + finding.get_text(clip=finding_clip)

    preview.set("data-source-sha256", sha256(pdf).hexdigest())
    preview.set("role", "img")
    title = ElementTree.Element(f"{{{SVG_NAMESPACE}}}title")
    title.text = "US supplement label gap overview and per-serving amount evidence"
    preview.insert(0, title)
    x, y, width, height = preview.attrib["viewBox"].split()
    preview.insert(1, ElementTree.Element(
        f"{{{SVG_NAMESPACE}}}rect",
        {"x": x, "y": y, "width": width, "height": height, "fill": "#ffffff"},
    ))
    description_node = ElementTree.Element(f"{{{SVG_NAMESPACE}}}desc")
    description_node.text = description.strip()
    preview.insert(2, description_node)
    ElementTree.register_namespace("", SVG_NAMESPACE)
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    ElementTree.indent(preview)
    return ElementTree.tostring(preview, encoding="unicode") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the preview without writing")
    args = parser.parse_args()
    pdf = (REPORTS / "us-gaps.pdf").read_bytes()
    expected = render_preview(pdf)
    path = REPORTS / "us-gaps-preview.svg"
    if args.check:
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            parser.exit(1, "The US gap preview artwork differs. Run python examples/render_preview.py.\n")
        print("US gap preview artwork matches a fresh render.")
    else:
        path.write_text(expected, encoding="utf-8")


if __name__ == "__main__":
    main()

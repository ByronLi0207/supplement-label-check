"""Render or verify the README preview from the committed US gap report."""

import argparse
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pymupdf


REPORTS = Path(__file__).resolve().parent / "reports"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def render_preview(pdf: bytes) -> str:
    with pymupdf.open("pdf", pdf) as document:
        page = document[0]
        result_guide = page.search_for("Result guide")
        if not result_guide:
            raise SystemExit("The first page must contain the result guide to set the preview crop.")
        page.set_cropbox(pymupdf.Rect(36, 36, page.rect.width - 36, result_guide[0].y0 - 2))
        preview = ElementTree.fromstring(page.get_svg_image())

    preview.set("data-source-sha256", sha256(pdf).hexdigest())
    preview.set("role", "img")
    title = ElementTree.Element(f"{{{SVG_NAMESPACE}}}title")
    title.text = "US supplement label gap report excerpt"
    preview.insert(0, title)
    x, y, width, height = preview.attrib["viewBox"].split()
    preview.insert(1, ElementTree.Element(
        f"{{{SVG_NAMESPACE}}}rect",
        {"x": x, "y": y, "width": width, "height": height, "fill": "#ffffff"},
    ))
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

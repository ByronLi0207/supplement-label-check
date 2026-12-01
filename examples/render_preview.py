"""Render the tracked README preview from the committed US gap report."""

from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pymupdf


REPORTS = Path(__file__).resolve().parent / "reports"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def main():
    pdf = (REPORTS / "us-gaps.pdf").read_bytes()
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
    preview.insert(1, ElementTree.Element(
        f"{{{SVG_NAMESPACE}}}rect",
        {"width": "100%", "height": "100%", "fill": "#ffffff"},
    ))
    ElementTree.register_namespace("", SVG_NAMESPACE)
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    ElementTree.indent(preview)
    path = REPORTS / "us-gaps-preview.svg"
    path.write_text(ElementTree.tostring(preview, encoding="unicode") + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

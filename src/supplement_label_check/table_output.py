"""Write tables for spreadsheet import or Markdown review."""

import csv
from html import escape
from io import StringIO

from .batch import _FORMULA_PREFIXES


_MARKDOWN_PUNCTUATION = str.maketrans({
    char: f"&#{ord(char)};" for char in r"\|`*_~[]!"
})


def _spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _markdown_cell(value) -> str:
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return escape(text, quote=False).translate(_MARKDOWN_PUNCTUATION).replace("\n", "<br>")


def table_file(stem: str, fields: tuple[str, ...], rows: list[dict], output_format: str) -> tuple[str, bytes]:
    if output_format == "markdown":
        lines = [
            "| " + " | ".join(fields) + " |",
            "| " + " | ".join("---" for _ in fields) + " |",
        ]
        for row in rows:
            lines.append("| " + " | ".join(_markdown_cell(row.get(field, "")) for field in fields) + " |")
        return f"{stem}.md", ("\n".join(lines) + "\n").encode("utf-8")

    csv_file = StringIO(newline="")
    writer = csv.writer(csv_file)
    writer.writerow(fields)
    writer.writerows([_spreadsheet_cell(row.get(field, "")) for field in fields] for row in rows)
    return f"{stem}.csv", csv_file.getvalue().encode("utf-8-sig")

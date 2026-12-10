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


def _has_value(value) -> bool:
    return value is not None and bool(str(value).strip())


def table_file(
    stem: str, fields: tuple[str, ...], rows: list[dict], output_format: str,
    *, once: tuple[str, ...] = (),
) -> tuple[str, bytes]:
    if output_format == "markdown":
        context = {}
        if len(rows) > 1:
            for field in once:
                value = rows[0].get(field)
                if field in fields and _has_value(value) and all(row.get(field) == value for row in rows):
                    context[field] = value
        fields = tuple(field for field in fields if field not in context)
        lines = []
        if context:
            lines.extend([" · ".join(f"**{field}** {_markdown_cell(value)}" for field, value in context.items()), ""])
        lines.extend([
            "| " + " | ".join(fields) + " |",
            "| " + " | ".join("---" for _ in fields) + " |",
        ])
        for row in rows:
            lines.append("| " + " | ".join(_markdown_cell(row.get(field, "")) for field in fields) + " |")
        return f"{stem}.md", ("\n".join(lines) + "\n").encode("utf-8")

    if rows:
        fields = tuple(
            field for field in fields if any(_has_value(row.get(field)) for row in rows)
        )
    csv_file = StringIO(newline="")
    writer = csv.writer(csv_file)
    writer.writerow(fields)
    writer.writerows([_spreadsheet_cell(row.get(field, "")) for field in fields] for row in rows)
    return f"{stem}.csv", csv_file.getvalue().encode("utf-8-sig")

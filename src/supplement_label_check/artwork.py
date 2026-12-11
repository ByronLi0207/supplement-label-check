"""Read one label's panel and text fields from an artwork export."""

from codecs import BOM_UTF16_BE, BOM_UTF16_LE
import csv
from io import TextIOWrapper
from pathlib import Path
import re
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from .transcript import FRONT_PANEL, OTHER_PANELS


EXTENSIONS = {".csv", ".xlsx"}
_HEADER_ALIASES = {
    "panel": ("panel name", "panel title", "label panel"),
    "text": ("artwork text", "label text", "copy", "copy text"),
}
_PANEL_ALIASES = {
    "back": "back panel", "rear": "rear panel", "left": "left panel", "right": "right panel",
    "side": "side panel", "top": "top panel", "bottom": "bottom panel", "info": "information panel",
}
_PANEL_MARKER = re.compile(rf"{FRONT_PANEL}|{OTHER_PANELS}|supplement facts|directions|suggested use")


class ArtworkError(ValueError):
    """An artwork export cannot be converted into a label transcript."""


def _name(value) -> str:
    return re.sub(r"[ \t_-]+", " ", value).strip(" ").casefold() if isinstance(value, str) else ""


def _column(headers, field: str) -> int:
    exact = [index for index, header in enumerate(headers) if header == field]
    normalized = [_name(header) for header in headers]
    canonical = [index for index, name in enumerate(normalized) if name == field]
    aliases = [index for index, name in enumerate(normalized) if name in _HEADER_ALIASES[field]]
    choices = exact or canonical or aliases
    if not choices:
        raise ArtworkError(f"artwork export is missing the '{field}' column")
    if len(choices) > 1:
        names = ", ".join(repr(headers[index]) for index in choices)
        raise ArtworkError(f"artwork export has ambiguous columns for '{field}': {names}")
    return choices[0]


def _transcript(rows, max_bytes: int) -> tuple[str, str]:
    headers = next(rows, ())
    panel_column = _column(headers, "panel")
    text_column = _column(headers, "text")
    columns = f"Artwork columns used were {headers[panel_column]!r} for panel and {headers[text_column]!r} for text."
    lines = []
    panel = None
    size = 0
    for row_number, row in enumerate(rows, 2):
        value = row[text_column] if text_column < len(row) else None
        if value is None or isinstance(value, str) and not value.strip(" \t\r\n"):
            continue
        if not isinstance(value, str):
            raise ArtworkError(f"row {row_number}: the artwork text must be stored as text")
        label = row[panel_column] if panel_column < len(row) else None
        if not isinstance(label, str) or not label.strip(" \t"):
            raise ArtworkError(f"row {row_number}: expected a panel name for the artwork text")
        copy = value.replace("\r\n", "\n").replace("\r", "\n").strip(" \t\n")
        name = _name(label.strip(" \t[]:"))
        name = _PANEL_ALIASES.get(name, name)
        if name != panel:
            panel = name
            heading = name if _PANEL_MARKER.fullmatch(name) else "information panel"
            first_line = re.split(r"[\n:;|]", copy, maxsplit=1)[0]
            if _name(first_line) != heading:
                copy = f"{heading.title()}\n{copy}"
        size += len(copy.encode("utf-8")) + 1
        if size > max_bytes:
            raise ArtworkError("artwork label text exceeds the 1 MiB limit")
        lines.append(copy)
    if not lines:
        raise ArtworkError("artwork export contains no label text")
    return "\n".join(lines) + "\n", columns


def read_artwork(path: Path, max_bytes: int) -> tuple[str, str]:
    if path.suffix.lower() == ".csv":
        try:
            with path.open("rb") as data:
                bom = data.peek(2)[:2]
                encoding = "utf-16" if bom in (BOM_UTF16_LE, BOM_UTF16_BE) else "utf-8-sig"
                with TextIOWrapper(data, encoding=encoding, newline="") as stream:
                    return _transcript(csv.reader(stream, strict=True), max_bytes)
        except UnicodeDecodeError as error:
            raise ArtworkError("invalid CSV encoding. Save as UTF-8 or UTF-16 with a BOM.") from error
        except csv.Error as error:
            raise ArtworkError(f"invalid artwork CSV: {error}") from error

    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        try:
            if not workbook.worksheets:
                raise ArtworkError("artwork workbook contains no worksheets")
            sheet = workbook.worksheets[0]
            sheet.reset_dimensions()
            return _transcript(sheet.iter_rows(values_only=True), max_bytes)
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, KeyError, ParseError) as error:
        raise ArtworkError("invalid artwork workbook. Save the export as an XLSX file.") from error

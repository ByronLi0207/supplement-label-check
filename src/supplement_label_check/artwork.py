"""Read one label's panel and text fields from an artwork export."""

from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from collections.abc import Iterator, Sequence
from contextlib import ExitStack
import csv
from io import TextIOWrapper
from pathlib import Path
import re
from typing import Optional
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from .transcript import FRONT_PANEL, OTHER_PANELS, UNEXPECTED_CONTROL


EXTENSIONS = {".csv", ".xlsx"}
_HEADER_ALIASES = {
    "panel": ("panel name", "panel title", "label panel"),
    "text": ("artwork text", "label text", "copy", "copy text"),
}
_PANEL_ALIASES = {
    "back": "back panel", "rear": "rear panel", "left": "left panel", "right": "right panel",
    "side": "side panel", "top": "top panel", "bottom": "bottom panel", "info": "information panel",
    "supplement facts panel": "supplement facts",
}
_PANEL_MARKER = re.compile(rf"{FRONT_PANEL}|{OTHER_PANELS}|supplement facts|directions|suggested use")
_INVALID_CSV_BYTE = re.compile(r"[\udc80-\udcff]")
_CSV_ENCODING_HINT = "Save as UTF-8 or UTF-16 with a BOM."


class ArtworkError(ValueError):
    """An artwork export cannot be converted into a label transcript."""


def _name(value) -> str:
    return re.sub(r"[ \t_-]+", " ", value).strip(" ").casefold() if isinstance(value, str) else ""


def _column_label(headers: Sequence[object], index: int) -> str:
    return f"{index + 1} ({headers[index]!r})"


def _column(headers: Sequence[object], field: str, row_number: int) -> int:
    exact = [index for index, header in enumerate(headers) if header == field]
    normalized = [re.sub(r"[\s_-]+", " ", header).strip().casefold() if isinstance(header, str) else ""
                  for header in headers]
    canonical = [index for index, name in enumerate(normalized) if name == field]
    aliases = [index for index, name in enumerate(normalized) if name in _HEADER_ALIASES[field]]
    choices = exact or canonical or aliases
    if not choices:
        raise ArtworkError(
            f"row {row_number}, column {field!r}: missing required header. "
            f"Name the intended column {field!r}. For CSV, use commas between fields."
        )
    if len(choices) > 1:
        labels = [_column_label(headers, index) for index in choices]
        locations = f"{', '.join(labels[:-1])} and {labels[-1]}"
        raise ArtworkError(
            f"row {row_number}, columns {locations}: ambiguous headers for {field!r}. "
            f"Rename the intended column to {field!r} and give the other columns different headings."
        )
    return choices[0]


def _blank(value: object) -> bool:
    return value is None or isinstance(value, str) and not value.strip()


def _cell(row: Sequence[object], index: int, location: str) -> object:
    value = row[index] if index < len(row) else None
    if isinstance(value, ArtworkError):
        raise ArtworkError(f"{location}: {value}")
    if isinstance(value, str):
        control = UNEXPECTED_CONTROL.search(value)
        if control:
            raise ArtworkError(
                f"{location}: unexpected control character U+{ord(control[0]):04X}. "
                "Remove it from the cell and save the export again."
            )
    return value


def _transcript(
    rows: Iterator[tuple[int, Sequence[object]]], max_bytes: int, *, is_csv: bool = False,
    source_rows: Optional[list[Optional[int]]] = None,
) -> tuple[str, str]:
    header_row, headers = next(((number, row) for number, row in rows if not all(map(_blank, row))), (1, ()))
    panel_column = _column(headers, "panel", header_row)
    text_column = _column(headers, "text", header_row)
    columns = f"Artwork columns used were {headers[panel_column]!r} for panel and {headers[text_column]!r} for text."
    panel_label = _column_label(headers, panel_column)
    text_label = _column_label(headers, text_column)
    lines = []
    line_sources: list[Optional[int]] = []
    panel = None
    size = 0
    for row_number, row in rows:
        text_location = f"row {row_number}, column {text_label}"
        if is_csv:
            if len(row) > len(headers) and not all(map(_blank, row)):
                raise ArtworkError(
                    f"row {row_number}, column {len(headers) + 1}: unexpected field beyond the header. "
                    "Quote values containing commas. Add a header for any extra column."
                )
            if text_column >= len(row) and not all(map(_blank, row)):
                raise ArtworkError(
                    f"{text_location}: missing artwork text field. Add the text or an empty field to keep the columns aligned."
                )
        value = _cell(row, text_column, text_location)
        if _blank(value):
            continue
        if not isinstance(value, str):
            raise ArtworkError(f"{text_location}: expected text. Format the cell as Text and re-enter the label copy.")
        panel_location = f"row {row_number}, column {panel_label}"
        label = _cell(row, panel_column, panel_location)
        if not isinstance(label, str) or _blank(label):
            hint = "Fill in the panel name for this row."
            if not is_csv:
                hint += " Unmerge the cells first if needed."
            raise ArtworkError(f"{panel_location}: expected a panel name. {hint}")
        copy = value.replace("\r\n", "\n").replace("\r", "\n").strip(" \t\n")
        name = _name(label.strip(" \t[]:"))
        name = _PANEL_ALIASES.get(name, name)
        inserted_heading = False
        if name != panel:
            panel = name
            heading = name if _PANEL_MARKER.fullmatch(name) else "information panel"
            first_line = re.split(r"[\n:;|]", copy, maxsplit=1)[0]
            if _name(first_line) != heading:
                copy = f"{heading.title()}\n{copy}"
                inserted_heading = True
        size += len(copy.encode("utf-8")) + 1
        if size > max_bytes:
            raise ArtworkError(f"{text_location}: artwork label text exceeds the 1 MiB limit. Keep only the label copy.")
        lines.append(copy)
        if source_rows is not None:
            count = len(f"{copy}\n".splitlines())
            if inserted_heading:
                line_sources.append(None)
                count -= 1
            line_sources.extend([row_number] * count)
    if not lines:
        raise ArtworkError(
            f"row {header_row}, column {text_label}: no label text below this header. Add the label copy."
        )
    if source_rows is not None:
        source_rows[:] = line_sources
    return "\n".join(lines) + "\n", columns


def _csv_lines(stream: TextIOWrapper) -> Iterator[str]:
    for number, line in enumerate(stream, start=1):
        invalid = _INVALID_CSV_BYTE.search(line)
        if invalid:
            raise ArtworkError(
                f"row {number}, character column {invalid.start() + 1}: invalid CSV encoding. {_CSV_ENCODING_HINT}"
            )
        yield line


def _csv_rows(stream: TextIOWrapper) -> Iterator[tuple[int, list[str]]]:
    reader = csv.reader(_csv_lines(stream), strict=True)
    while True:
        number = reader.line_num + 1
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            hint = "Enclose the entire field in matching double quotes and double any quotes inside the field."
            if str(error).startswith("field larger than field limit"):
                hint = f"Keep each field within {csv.field_size_limit():,} characters."
            raise ArtworkError(
                f"row {number}, character column 1: invalid CSV record starts here ({error}). {hint}"
            ) from error
        yield number, row


def _xlsx_rows(data, sheet, stack: ExitStack) -> Iterator[tuple[int, tuple[object, ...]]]:
    from openpyxl import load_workbook

    sheet.reset_dimensions()
    cached_rows = None
    for number, cells in enumerate(sheet.iter_rows(), start=1):
        # Inspect cell types and open the saved-values view only if a formula occurs.
        if cached_rows is None and any(cell.data_type == "f" for cell in cells):
            cached_book = load_workbook(data, read_only=True, data_only=True, keep_links=False)
            stack.callback(cached_book.close)
            cached_sheet = cached_book[sheet.title]
            cached_sheet.reset_dimensions()
            cached_rows = cached_sheet.iter_rows(min_row=number)
        cached = next(cached_rows) if cached_rows is not None else ()
        values = []
        for index, cell in enumerate(cells):
            if cell.data_type == "f":
                cell = cached[index]
                if cell.value is None:
                    values.append(ArtworkError("formula has no saved value. Paste the displayed value as text."))
                    continue
            if cell.data_type == "e":
                values.append(ArtworkError(
                    f"spreadsheet error {cell.value!r}. Fix the spreadsheet error and paste the displayed value as text."
                ))
            else:
                values.append(cell.value)
        yield number, tuple(values)


def read_artwork(
    path: Path, max_bytes: int, *, source_rows: Optional[list[Optional[int]]] = None,
    worksheet: Optional[str] = None,
) -> tuple[str, str]:
    """Read label text and column names, optionally recording the source of each line.

    XLSX uses the first worksheet unless an exact title is supplied.
    Source locations use CSV record starts or worksheet row numbers. Added headings have no source row.
    """
    if worksheet is not None and path.suffix.lower() != ".xlsx":
        raise ArtworkError("--worksheet requires an XLSX artwork export.")
    if path.suffix.lower() == ".csv":
        try:
            with path.open("rb") as data:
                bom = data.peek(2)[:2]
                encoding = "utf-16" if bom in (BOM_UTF16_LE, BOM_UTF16_BE) else "utf-8-sig"
                with TextIOWrapper(data, encoding=encoding, errors="surrogateescape", newline="") as stream:
                    return _transcript(_csv_rows(stream), max_bytes, is_csv=True, source_rows=source_rows)
        except UnicodeDecodeError as error:
            raise ArtworkError(f"invalid CSV encoding. {_CSV_ENCODING_HINT}") from error

    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        with path.open("rb") as data, ExitStack() as stack:
            workbook = load_workbook(data, read_only=True, keep_links=False)
            stack.callback(workbook.close)
            sheets = workbook.worksheets
            if not sheets:
                raise ArtworkError("artwork workbook contains no worksheets. Put the export in the first worksheet.")
            sheet = sheets[0]
            if worksheet is not None:
                sheet = next((candidate for candidate in sheets if candidate.title == worksheet), None)
                if sheet is None:
                    titles = ", ".join(repr(candidate.title) for candidate in sheets)
                    raise ArtworkError(f"worksheet {worksheet!r} not found. Available worksheets: {titles}.")
            text, source = _transcript(_xlsx_rows(data, sheet, stack), max_bytes, source_rows=source_rows)
            if worksheet is not None:
                source = f"Artwork worksheet used was {sheet.title!r}. {source}"
            return text, source
    except (BadZipFile, InvalidFileException, KeyError, ParseError) as error:
        raise ArtworkError("invalid artwork workbook. Save the export as an XLSX file.") from error

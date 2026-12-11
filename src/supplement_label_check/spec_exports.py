"""Prepare weekly review CSVs using a saved column map."""

import csv
import re
from collections.abc import Iterator
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from typing import Optional

from .batch import _records
from .specs import _Row, _daily_value, _due_date, _normalized, _number, _required_value, _spec_csv_header


_PRODUCT_COLUMNS = (
    "Ingredient ID", "Ingredient", "Amount per Serving", "Unit", "%DV",
    "Net Contents (capsules)", "Serving Size (capsules)",
)
_ARTWORK_COLUMNS = ("Supplier", "Artwork File", "Artwork Date")
_COLUMNS = {
    "proof": ("SKU", "Artwork Rev", *_ARTWORK_COLUMNS, *_PRODUCT_COLUMNS),
    "approved": ("SKU", "Artwork Rev", "Approved Spec ID", *_ARTWORK_COLUMNS, *_PRODUCT_COLUMNS),
    "scope": ("SKU", "Artwork Rev", "Supplier", "Artwork File", "Due Date"),
}
_PRODUCT_REQUIRED = ("Ingredient ID", "Amount per Serving", "Unit", "Net Contents (capsules)")
_REQUIRED = {
    "proof": ("SKU", "Artwork Rev", *_PRODUCT_REQUIRED),
    "approved": ("SKU", *_PRODUCT_REQUIRED),
    "scope": ("SKU", "Artwork Rev"),
}
_ALIASES = {
    "revision": "artwork rev",
    "artwork revision": "artwork rev",
    "version": "artwork rev",
    "bottle count": "net contents (capsules)",
}
_MAP_COLUMNS = ("export", "source column", "csv column")
_NUMERIC_COLUMNS = ("amount per serving", "net contents (capsules)", "serving size (capsules)")
_DECIMAL_COMMA = re.compile(r"(?:[0-9]+|[0-9]{1,3}([ \u00a0\u202f])[0-9]{3}(?:\1[0-9]{3})*)(?:,[0-9]+)?|,[0-9]+")
_DECIMAL_COMMA_TRANSLATION = str.maketrans(",", ".", " \u00a0\u202f")


def _data_row(
    path: Path, line: int, cells: list[str], headers: dict[str, str], columns: list[tuple[str, str]],
) -> _Row:
    values = {name: value for (name, _), value in zip(columns, cells) if name in headers}
    row = _Row(path, line, values, headers)
    if len(cells) < len(columns):
        missing = columns[len(cells)][1].strip() or str(len(cells) + 1)
        raise row.error(missing, "missing field. Add an empty field if unused.")
    if len(cells) > len(columns):
        raise row.error(str(len(columns) + 1), "unexpected field. Quote values that contain commas.")
    return row


@contextmanager
def _open_csv(
    path: Path, *, mapped: Optional[set[str]] = None,
) -> Iterator[tuple[_Row, list[str], Iterator[_Row]]]:
    with path.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as file:
        if mapped is None:
            line, cells, records = _spec_csv_header(file, path)
        else:
            records = _records(file, path)
            line, cells = next(records, (1, []))
        columns = [(_normalized(cell), cell) for cell in cells]
        headers = {}
        header = _Row(path, line, {}, headers)
        for index, (name, cell) in enumerate(columns, start=1):
            if mapped is not None and name not in mapped:
                continue
            if not name:
                raise header.error(str(index), "empty header. Add a column name.")
            if name in headers:
                raise header.error(str(index), f"duplicate header {cell!r}. Keep one column.")
            headers[name] = cell.strip()
        yield header, cells, (_data_row(path, line, cells, headers, columns) for line, cells in records)


def _column_map(path: Path) -> dict[str, dict[str, _Row]]:
    mapping: dict[str, dict[str, _Row]] = {export: {} for export in _COLUMNS}
    used: dict[str, set[str]] = {export: set() for export in _COLUMNS}
    allowed = {export: {_normalized(column) for column in columns} for export, columns in _COLUMNS.items()}
    with _open_csv(path) as (header, _, rows):
        for column in _MAP_COLUMNS:
            if column not in header.headers:
                raise header.error(column, "missing heading. Use Export, Source Column, and CSV Column.")
        for row in rows:
            export = _normalized(_required_value(row, "export"))
            if export not in mapping:
                raise row.error("export", "unknown export. Enter proof, approved, or scope.")
            source = _normalized(_required_value(row, "source column"))
            target_name = _required_value(row, "csv column")
            target = _normalized(target_name)
            target = _ALIASES.get(target, target)
            if target not in allowed[export]:
                raise row.error(
                    "csv column",
                    f"unknown heading {target_name!r} for {export}. Use one of {', '.join(_COLUMNS[export])}.",
                )
            if target in mapping[export]:
                first = mapping[export][target].line
                raise row.error("csv column", f"heading is already mapped at line {first}. Keep one mapping.")
            if source in used[export]:
                raise row.error("source column", "heading is already mapped for this export. Keep one mapping.")
            mapping[export][target] = row
            used[export].add(source)
        for export, required in _REQUIRED.items():
            for column in required:
                if _normalized(column) not in mapping[export]:
                    raise header.error("csv column", f"missing mapping for {export}. Add a row for {column!r}.")
    return mapping


def _normalize_decimal_commas(row: _Row) -> None:
    for column in (*_NUMERIC_COLUMNS, "%dv"):
        value = row.get(column).strip()
        if column == "%dv":
            value = value.removesuffix("%").rstrip()
            if value and not (value[0].isnumeric() or value[0] in ",.+-\u2212"):
                continue
        if not value:
            continue
        if not _DECIMAL_COMMA.fullmatch(value):
            raise row.error(
                column,
                'expected a nonnegative number with a decimal comma. Quote values such as "1 250,5".',
            )
        row.values[column] = value.translate(_DECIMAL_COMMA_TRANSLATION)


def _normalize_values(row: _Row, *, decimal_comma: bool, day_first_dates: bool) -> None:
    for column in ("sku", "artwork rev", "ingredient id"):
        if column in row.headers:
            row.values[column] = _required_value(row, column)
    if decimal_comma:
        _normalize_decimal_commas(row)
    for column in _NUMERIC_COLUMNS:
        value = _number(row, column)
        if value is not None:
            row.values[column] = format(value, "f")
    daily_value = _daily_value(row)
    if daily_value is not None:
        row.values["%dv"] = format(daily_value, "f")
    if "due date" in row.headers:
        row.values["due date"] = _due_date(row, day_first=day_first_dates)


def _prepare_export(
    path: Path, export: str, mapping: dict[str, _Row], *, decimal_comma: bool, day_first_dates: bool,
) -> tuple[int, tuple[str, bytes]]:
    columns = [name for name in _COLUMNS[export] if _normalized(name) in mapping]
    sources = {target: _normalized(row.get("source column")) for target, row in mapping.items()}
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(columns)
    count = 0
    with _open_csv(path, mapped=set(sources.values())) as (header, headings, rows):
        for target, source in sources.items():
            if source not in header.headers:
                map_row = mapping[target]
                available = ", ".join(repr(heading.strip()) for heading in headings if heading.strip())
                raise header.error(
                    map_row.get("source column"),
                    f"source heading not found. Fix the map at {map_row.path}, line {map_row.line}. "
                    f"Set Source Column to a heading in the export ({available or 'no headings found'}).",
                )
        mapped_headers = {target: header.headers[source] for target, source in sources.items()}
        names = [_normalized(column) for column in columns]
        for count, row in enumerate(rows, start=1):
            values = {target: row.get(source) for target, source in sources.items()}
            mapped = _Row(path, row.line, values, mapped_headers)
            _normalize_values(mapped, decimal_comma=decimal_comma, day_first_dates=day_first_dates)
            writer.writerow(mapped.get(name) for name in names)
    return count, (f"{export}.csv", output.getvalue().encode("utf-8-sig"))


def prepare_spec_exports(
    proof_path: Path, approved_path: Path, scope_path: Path, column_map: Path,
    *, decimal_comma: bool = False, day_first_dates: bool = False,
) -> tuple[tuple[int, ...], tuple[tuple[str, bytes], ...]]:
    """Read the three exports and return row counts and normalized CSV contents."""
    mapping = _column_map(column_map)
    exports = {"proof": proof_path, "approved": approved_path, "scope": scope_path}
    counts, outputs = zip(*(
        _prepare_export(path, export, mapping[export], decimal_comma=decimal_comma, day_first_dates=day_first_dates)
        for export, path in exports.items()
    ))
    return counts, outputs

"""Compare the numbers in a label proof with approved specs."""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
import re
from typing import Iterator, Optional

from .batch import _records
from .table_output import _markdown_cell, table_file


SPEC_FIELDS = (
    "SKU", "Revision", "Supplier", "Artwork File", "Artwork Date", "Ingredient ID", "Ingredient",
    "Check", "Problem", "Proof Value", "Proof Unit", "Approved Value", "Approved Unit",
    "Proof CSV", "Proof Row", "Approved CSV", "Approved Row", "Match By",
)
_MARKDOWN_FIELDS = ("SKU", "Revision", "Artwork File", "Item", "Problem", "Proof", "Approved")
_AMOUNT = "amount per serving"
_COUNT = "net contents (capsules)"
_DAILY_VALUE = "%dv"
_INGREDIENT_ID = "ingredient id"
_SPEC_HEADERS = ("sku", _INGREDIENT_ID, _AMOUNT, "unit", _COUNT)
_ARTWORK_FIELDS = ("supplier", "artwork file", "artwork date")
_NUMBER = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?|\.[0-9]+")


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


@dataclass(frozen=True)
class _Row:
    path: Path
    line: int
    values: dict[str, str]
    headers: dict[str, str]

    def get(self, name: str) -> str:
        return self.values.get(name, "")

    def error(self, name: str, message: str) -> ValueError:
        column = self.headers.get(name, name)
        return ValueError(f"{self.path}, line {self.line}, column {column!r}: {message}")


def _read_csv(path: Path, required: tuple[str, ...]) -> Iterator[_Row]:
    with path.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as file:
        records = _records(file, path)
        line, header = next(records, (1, []))
        headers = {}
        for index, cell in enumerate(header, start=1):
            name = _normalized(cell)
            if name in ("artwork rev", "artwork revision", "version"):
                name = "revision"
            if not name:
                raise ValueError(f"{path}, line {line}, column {index}: empty header. Add a column name.")
            if name in headers:
                raise ValueError(f"{path}, line {line}, column {index}: duplicate header {cell!r}. Keep one column.")
            headers[name] = cell.strip()
        for name in required:
            if name not in headers:
                raise ValueError(f"{path}, line {line}, column {name!r}: missing header. Add this column.")
        for row_line, cells in records:
            row = _Row(path, row_line, dict(zip(headers, cells)), headers)
            if len(cells) < len(headers):
                column = next(name for name in headers if name not in row.values)
                raise row.error(column, "missing field. Add an empty field if unused.")
            if len(cells) > len(headers):
                raise row.error(str(len(headers) + 1), "unexpected field. Quote values that contain commas.")
            yield row


def _required_value(row: _Row, name: str) -> str:
    value = row.get(name).strip()
    if not value:
        raise row.error(name, "blank value. Fill in this field.")
    return value


def _number(row: _Row, name: str) -> Optional[Decimal]:
    value = row.get(name).strip()
    if not value:
        return None
    if not _NUMBER.fullmatch(value):
        raise row.error(name, 'expected a nonnegative number. Use a decimal point and quote thousands, as in "1,250".')
    return Decimal(value.replace(",", ""))


def _daily_value(row: Optional[_Row]) -> Optional[Decimal]:
    if row is None:
        return None
    value = row.get(_DAILY_VALUE).strip().removesuffix("%").rstrip()
    if _NUMBER.fullmatch(value):
        return Decimal(value.replace(",", ""))
    return None


def _read_artwork(path: Path) -> dict[str, dict[str, _Row]]:
    register = defaultdict(dict)
    for row in _read_csv(path, ("sku", "revision")):
        sku = _required_value(row, "sku")
        revision = _required_value(row, "revision")
        if revision in register[sku]:
            raise row.error("revision", f"duplicate SKU and revision. Keep the row at line {register[sku][revision].line}.")
        register[sku][revision] = row
    return register


def _proof_revision(row: _Row, sku: str, register: Optional[dict[str, dict[str, _Row]]]) -> tuple[str, Optional[_Row]]:
    revision = row.get("revision")
    if register is None:
        if not revision.strip():
            raise row.error("revision", "Add an Artwork Rev column and fill in the value, or pass --artwork-register.")
        return revision, None

    entries = register.get(sku, {})
    if not revision.strip() and len(entries) == 1:
        artwork = next(iter(entries.values()))
        return artwork.get("revision"), artwork
    artwork = entries.get(revision.strip())
    if artwork is None:
        if len(entries) > 1 and not revision.strip():
            raise row.error("revision", "more than one register entry for this SKU. Add an Artwork Rev column and fill it in.")
        raise row.error("revision", "no matching artwork register entry. Check the SKU and artwork revision in both files.")
    return revision, artwork


@dataclass
class _Product:
    row: _Row
    revision: str
    ingredients: dict[str, tuple[_Row, Optional[Decimal]]] = field(default_factory=dict)
    artwork: dict[str, str] = field(default_factory=dict)
    net_count: Optional[Decimal] = None
    net_row: Optional[_Row] = None


def _products(path: Path, *, approved: bool, register: Optional[dict[str, dict[str, _Row]]] = None
              ) -> tuple[dict[tuple[str, str], _Product], bool]:
    products: dict[tuple[str, str], _Product] = {}
    versioned = False
    for row in _read_csv(path, _SPEC_HEADERS):
        sku = _required_value(row, "sku")
        if approved:
            versioned = "revision" in row.headers
            revision = row.get("revision")
            if versioned:
                _required_value(row, "revision")
            register_row = None
        else:
            revision, register_row = _proof_revision(row, sku, register)
        key = (sku, revision.strip())
        if key not in products:
            products[key] = _Product(row, revision)
        product = products[key]
        for name in _ARTWORK_FIELDS:
            value = (register_row.get(name) if register_row else "") or row.get(name)
            if value.strip():
                product.artwork.setdefault(name, value)

        ingredient_id = _required_value(row, _INGREDIENT_ID)
        if ingredient_id in product.ingredients:
            first, _ = product.ingredients[ingredient_id]
            raise row.error(_INGREDIENT_ID, f"duplicate ingredient ID for this SKU and revision. Keep the row at line {first.line}.")
        amount = _number(row, _AMOUNT)
        if approved:
            if amount is None:
                raise row.error(_AMOUNT, "blank approved amount. Fill in the approved value.")
            _required_value(row, "unit")
        product.ingredients[ingredient_id] = (row, amount)

        count = _number(row, _COUNT)
        if count is not None:
            if count != count.to_integral_value():
                raise row.error(_COUNT, "expected a whole capsule count. Enter a whole number.")
            if product.net_row is None:
                product.net_count = count.to_integral_value()
                product.net_row = row
            elif count != product.net_count:
                raise row.error(_COUNT, f"conflicting capsule count. Check this value against line {product.net_row.line}.")
    if not products:
        raise ValueError(f"{path}, line 2, column 'SKU': no data rows. Add at least one ingredient row.")
    if approved:
        for product in products.values():
            if product.net_row is None:
                raise product.row.error(_COUNT, "blank approved capsule count. Enter a count for this SKU and revision.")
    return products, versioned


def _display(value: Optional[Decimal]) -> str:
    return "" if value is None else format(value, "f")


def _ingredient_differences(proof: Optional[_Product], approved: Optional[_Product]) -> Iterator[dict]:
    before = proof.ingredients if proof else {}
    after = approved.ingredients if approved else {}
    for key in sorted(before.keys() | after.keys()):
        draft_row, draft_amount = before.get(key, (None, None))
        spec_row, spec_amount = after.get(key, (None, None))
        draft_unit = draft_row.get("unit") if draft_row else ""
        spec_unit = spec_row.get("unit") if spec_row else ""
        amount_differs = draft_amount != spec_amount
        unit_differs = _normalized(draft_unit) != _normalized(spec_unit)
        if draft_row is None:
            problem = "Missing from proof"
        elif spec_row is None:
            problem = "Missing from approved specs"
        elif draft_amount is None:
            problem = "Proof amount is blank"
        elif not draft_unit.strip():
            problem = "Proof unit is blank"
        elif amount_differs and unit_differs:
            problem = "Amount and unit differ"
        elif amount_differs:
            problem = "Amount differs"
        elif unit_differs:
            problem = "Unit differs"
        else:
            continue

        dv_change = ""
        draft_dv = _daily_value(draft_row)
        spec_dv = _daily_value(spec_row)
        if draft_dv is not None and spec_dv is not None and draft_dv != spec_dv:
            dv_change = f"{_display(draft_dv)}% to {_display(spec_dv)}%"

        source = draft_row or spec_row
        yield {
            "Ingredient ID": source.get(_INGREDIENT_ID),
            "Ingredient": (draft_row.get("ingredient") if draft_row else "") or
                          (spec_row.get("ingredient") if spec_row else ""),
            "Check": "Amount per Serving",
            "Problem": problem,
            "Proof Value": _display(draft_amount),
            "Proof Unit": draft_unit,
            "Approved Value": _display(spec_amount),
            "Approved Unit": spec_unit,
            "%DV Change": dv_change,
            "Proof Row": draft_row.line if draft_row else "",
            "Approved Row": spec_row.line if spec_row else "",
        }


def _package_difference(proof: Optional[_Product], approved: Optional[_Product]) -> Iterator[dict]:
    before = proof.net_count if proof else None
    after = approved.net_count if approved else None
    if proof is None:
        problem = "Missing from proof"
    elif approved is None:
        problem = "Missing from approved specs"
    elif before == after:
        return
    elif before is None:
        problem = "Proof count is blank"
    else:
        problem = "Count differs"
    yield {
        "Check": "Net Contents",
        "Problem": problem,
        "Proof Value": _display(before),
        "Proof Unit": "capsules" if proof else "",
        "Approved Value": _display(after),
        "Approved Unit": "capsules" if approved else "",
        "Proof Row": (proof.net_row or proof.row).line if proof else "",
        "Approved Row": approved.net_row.line if approved else "",
    }


def compare_specs(proof_csv: Path, approved_csv: Path, artwork_register: Optional[Path]) -> tuple[list[dict], int]:
    register = _read_artwork(artwork_register) if artwork_register else None
    proofs, _ = _products(proof_csv, approved=False, register=register)
    specs, versioned = _products(approved_csv, approved=True)

    approved_keys = {key: key if versioned else (key[0], "") for key in proofs}
    approved_only = specs.keys() - set(approved_keys.values())
    rows = []
    affected = 0
    match_by = "SKU and revision" if versioned else "SKU"
    ingredient_match = "SKU, revision and ingredient ID" if versioned else "SKU and ingredient ID"
    for key in sorted(proofs.keys() | approved_only):
        proof = proofs.get(key)
        approved = specs.get(approved_keys.get(key, key))
        product = proof or approved
        common = {
            "SKU": product.row.get("sku"),
            "Revision": product.revision,
            "Supplier": product.artwork.get("supplier", ""),
            "Artwork File": product.artwork.get("artwork file", ""),
            "Artwork Date": product.artwork.get("artwork date", ""),
            "Proof CSV": proof_csv.name,
            "Approved CSV": approved_csv.name,
        }
        first = len(rows)
        rows.extend({**common, **row, "Match By": ingredient_match} for row in _ingredient_differences(proof, approved))
        rows.extend({**common, **row, "Match By": match_by} for row in _package_difference(proof, approved))
        affected += int(len(rows) > first)
    return rows, affected


def _markdown_value(row: dict, side: str, common_unit: str) -> str:
    value = row[f"{side} Value"]
    unit = row[f"{side} Unit"].strip()
    if not value or not unit or common_unit:
        return value
    return f"{value}%" if unit == "%" else f"{value} {unit}"


def difference_file(rows: list[dict], output_format: str) -> tuple[str, bytes]:
    optional_fields = ("%DV Change",) if any(row.get("%DV Change") for row in rows) else ()
    if output_format != "markdown":
        return table_file("spec-differences", SPEC_FIELDS + optional_fields, rows, output_format)

    units = {
        row[f"{side} Unit"].strip()
        for row in rows
        for side in ("Proof", "Approved")
        if row[f"{side} Value"]
    }
    common_unit = units.pop() if len(units) == 1 else ""
    markdown_rows = []
    for row in rows:
        ingredient = " ".join(part for part in (row.get("Ingredient ID"), row.get("Ingredient")) if part)
        item = f"{ingredient} ({row['Check']})" if ingredient else row["Check"]
        markdown_rows.append({
            **row,
            "Item": item,
            "Proof": _markdown_value(row, "Proof", common_unit),
            "Approved": _markdown_value(row, "Approved", common_unit),
        })
    name, content = table_file(
        "spec-differences", _MARKDOWN_FIELDS + optional_fields, markdown_rows, output_format,
        once=("Revision", "Artwork File"),
    )
    if common_unit:
        unit_text = "percent" if common_unit == "%" else _markdown_cell(common_unit)
        content = f"Proof and approved values are in {unit_text}.\n\n".encode("utf-8") + content
    return name, content

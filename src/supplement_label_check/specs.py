"""Compare the numbers in a label proof with approved specs."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re
from typing import Iterator, Optional, TextIO

from .batch import _records
from .reports import _PACKAGE_VERSION
from .table_output import _markdown_cell, table_file


SPEC_FIELDS = (
    "SKU", "Revision", "Supplier", "Artwork File", "Artwork Date", "Ingredient ID", "Ingredient",
    "Check", "Problem", "Proof Value", "Proof Unit", "Approved Value", "Approved Unit",
    "Proof CSV", "Proof Row", "Approved CSV", "Approved Row", "Match By",
)
_MARKDOWN_FIELDS = ("SKU", "Revision", "Artwork File", "Item", "Problem", "Proof", "Approved")
_WEEKLY_FIELDS = (
    "SKU", "Revision", "Supplier", "Artwork File", "Approved Spec ID",
    "Ingredient ID", "Item", "Problem", "Proof", "Approved",
)
_PROOF_STATUS_FIELDS = ("SKU", "Revision", "Supplier", "Artwork File", "Approved Spec ID", "Due Date", "Status")
PROOF_NOT_RECEIVED = "Proof not received"
PROOF_DIFFERS = "Differences found"
PROOF_MATCHES = "No differences in compared fields"
APPROVED_SPECS_MISSING = "Approved specs missing"
_AMOUNT = "amount per serving"
_COUNT = "net contents (capsules)"
_SERVING_SIZE = "serving size (capsules)"
_SERVING_CHECK = "Capsules per Serving"
_DAILY_VALUE = "%dv"
_INGREDIENT_ID = "ingredient id"
_APPROVED_SPEC_ID = "approved spec id"
_SPEC_HEADERS = ("SKU", "Ingredient ID", "Amount per Serving", "Unit", "Net Contents (capsules)")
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


def _spec_csv_header(
    file: TextIO, path: Path,
) -> tuple[int, list[str], Iterator[tuple[int, list[str]]]]:
    records = _records(file, path)
    line, header = next(records, (1, []))
    original_width = len(header)
    while header and not header[-1].strip():
        header.pop()
    named_width = len(header)
    if named_width == original_width:
        return line, header, records

    def data_rows() -> Iterator[tuple[int, list[str]]]:
        for row_line, cells in records:
            row = _Row(path, row_line, {}, {})
            if len(cells) > original_width:
                raise row.error(str(original_width + 1), "unexpected field. Quote values that contain commas.")
            for index, value in enumerate(cells[named_width:], start=named_width + 1):
                if value.strip():
                    raise row.error(str(index), "value in an unnamed column. Add a header or clear this cell.")
            yield row_line, cells[:named_width]

    return line, header, data_rows()


def _spec_header_name(cell: str, *, weekly: bool) -> str:
    name = _normalized(cell)
    if name in ("artwork rev", "artwork revision", "version"):
        return "revision"
    if weekly and name == "bottle count":
        return _COUNT
    return name


def _read_csv(path: Path, required: tuple[str, ...], *, weekly: bool = False) -> Iterator[_Row]:
    with path.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as file:
        line, header, records = _spec_csv_header(file, path)
        headings = {_normalized(cell) for cell in header}
        headers = {}
        selected = {}
        for index, cell in enumerate(header, start=1):
            name = _spec_header_name(cell, weekly=weekly)
            if not name:
                raise ValueError(f"{path}, line {line}, column {index}: empty header. Add a column name.")
            canonical = "artwork rev" if name == "revision" else name
            if canonical in headings and _normalized(cell) != canonical:
                continue
            if name in headers:
                raise ValueError(f"{path}, line {line}, column {index}: duplicate header {cell!r}. Keep one column.")
            headers[name] = cell.strip()
            selected[name] = index - 1
        missing = [column for column in required if _spec_header_name(column, weekly=weekly) not in headers]
        if missing:
            raise ValueError(
                f"{path}, line {line}. Missing required headings {', '.join(missing)}. "
                "Rename the CSV headings or use prepare-specs for proof, approved, and due-list exports."
            )
        for row_line, cells in records:
            if len(cells) < len(header):
                row = _Row(path, row_line, {}, {})
                raise row.error(header[len(cells)].strip(), "missing field. Add an empty field if unused.")
            if len(cells) > len(header):
                row = _Row(path, row_line, {}, {})
                raise row.error(str(len(header) + 1), "unexpected field. Quote values that contain commas.")
            yield _Row(path, row_line, {name: cells[index] for name, index in selected.items()}, headers)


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


def _due_date(row: _Row, *, day_first: bool = False) -> str:
    value = row.get("due date").strip()
    if not value:
        return ""
    year_first_formats = ("%Y-%m-%d", "%Y/%m/%d")
    year_last_formats = ("%d/%m/%Y",) if day_first else ("%m/%d/%Y", "%m-%d-%Y")
    for date_format in (*year_first_formats, *year_last_formats):
        try:
            return datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue
    hint = (
        "Use D/M/YYYY, YYYY-MM-DD, or YYYY/M/D for day-first exports."
        if day_first else
        "Format day-first dates as YYYY-MM-DD before exporting. Month-first dates use M/D/YYYY or M-D-YYYY."
    )
    raise row.error(
        "due date",
        f"invalid date {value!r}. Enter a calendar date with a four-digit year. {hint}",
    )


def _daily_value(row: Optional[_Row]) -> Optional[Decimal]:
    if row is None:
        return None
    value = row.get(_DAILY_VALUE).strip().removesuffix("%").rstrip()
    if _NUMBER.fullmatch(value):
        return Decimal(value.replace(",", ""))
    return None


def _read_artwork(path: Path) -> dict[str, dict[str, _Row]]:
    register = defaultdict(dict)
    for row in _read_csv(path, ("SKU", "Artwork Rev")):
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
    serving_size: Optional[Decimal] = None
    serving_row: Optional[_Row] = None
    spec_id: str = ""


def _products(
    path: Path, *, approved: bool, register: Optional[dict[str, dict[str, _Row]]] = None,
    scope: Optional[dict[str, dict[str, _Row]]] = None,
) -> tuple[dict[tuple[str, str], _Product], bool, bool]:
    products: dict[tuple[str, str], _Product] = {}
    versioned = False
    has_serving_size = False
    for row in _read_csv(path, _SPEC_HEADERS, weekly=scope is not None):
        has_serving_size = _SERVING_SIZE in row.headers
        sku = _required_value(row, "sku")
        if scope is not None:
            if sku not in scope:
                continue
            stated_revision = row.get("revision").strip()
            if stated_revision and stated_revision not in scope[sku]:
                continue
        if approved:
            versioned = "revision" in row.headers
            revision = row.get("revision")
            if versioned:
                _required_value(row, "revision")
            register_row = None
        else:
            revision, register_row = _proof_revision(row, sku, register)
            if scope is not None and revision.strip() not in scope[sku]:
                continue
        key = (sku, revision.strip())
        if key not in products:
            products[key] = _Product(row, revision)
        product = products[key]
        if approved and scope is not None:
            spec_id = row.get(_APPROVED_SPEC_ID).strip()
            if spec_id and product.spec_id and spec_id != product.spec_id:
                raise row.error(_APPROVED_SPEC_ID, "conflicting approved spec ID. Use one ID for this SKU and revision.")
            product.spec_id = product.spec_id or spec_id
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

        serving_size = _number(row, _SERVING_SIZE)
        if serving_size is not None:
            if serving_size <= 0 or serving_size != serving_size.to_integral_value():
                raise row.error(_SERVING_SIZE, "expected a positive whole count. Enter a number such as 2.")
            if product.serving_row is None:
                product.serving_size = serving_size.to_integral_value()
                product.serving_row = row
            elif serving_size != product.serving_size:
                raise row.error(
                    _SERVING_SIZE,
                    f"conflicting serving size. Check the capsules per serving against line {product.serving_row.line}.",
                )
    if not products and scope is None:
        raise ValueError(f"{path}, line 2, column 'SKU': no data rows. Add at least one ingredient row.")
    if approved:
        for product in products.values():
            if product.net_row is None:
                raise product.row.error(_COUNT, "blank approved capsule count. Enter a count for this SKU and revision.")
    return products, versioned, has_serving_size


def _display(value: Optional[Decimal]) -> str:
    return "" if value is None else format(value, "f")


def _ingredient_differences(
    proof: Optional[_Product], approved: Optional[_Product], *, check_dv: bool = False,
) -> Iterator[dict]:
    before = proof.ingredients if proof else {}
    after = approved.ingredients if approved else {}
    for key in sorted(before.keys() | after.keys()):
        draft_row, draft_amount = before.get(key, (None, None))
        spec_row, spec_amount = after.get(key, (None, None))
        draft_unit = draft_row.get("unit") if draft_row else ""
        spec_unit = spec_row.get("unit") if spec_row else ""
        amount_differs = draft_amount != spec_amount
        unit_differs = _normalized(draft_unit) != _normalized(spec_unit)
        draft_dv = _daily_value(draft_row)
        spec_dv = _daily_value(spec_row)
        dv_differs = draft_dv is not None and spec_dv is not None and draft_dv != spec_dv
        check = "Amount per Serving"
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
        elif check_dv and dv_differs:
            check = "%DV"
            problem = "%DV differs"
            draft_amount, spec_amount = draft_dv, spec_dv
            draft_unit = spec_unit = "%"
        else:
            continue

        draft_percent = spec_percent = ""
        if dv_differs and check != "%DV":
            draft_percent, spec_percent = f"{_display(draft_dv)}%", f"{_display(spec_dv)}%"

        source = draft_row or spec_row
        difference = {
            "Ingredient ID": source.get(_INGREDIENT_ID),
            "Ingredient": (draft_row.get("ingredient") if draft_row else "") or
                          (spec_row.get("ingredient") if spec_row else ""),
            "Check": check,
            "Problem": problem,
            "Proof Value": _display(draft_amount),
            "Proof Unit": draft_unit,
            "Approved Value": _display(spec_amount),
            "Approved Unit": spec_unit,
            "%DV Change": f"{draft_percent} to {spec_percent}" if draft_percent else "",
            "Proof Row": draft_row.line if draft_row else "",
            "Approved Row": spec_row.line if spec_row else "",
        }
        if check_dv and draft_percent:
            difference["Proof %DV"] = draft_percent
            difference["Approved %DV"] = spec_percent
        yield difference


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


def _serving_difference(proof: Optional[_Product], approved: Optional[_Product]) -> Iterator[dict]:
    before = proof.serving_size if proof else None
    after = approved.serving_size if approved else None
    if proof is None:
        if after is None:
            return
        problem = "Missing from proof"
    elif approved is None:
        if before is None:
            return
        problem = "Missing from approved specs"
    elif before is None and after is None:
        problem = "Both serving sizes are blank"
    elif before is None:
        problem = "Proof serving size is blank"
    elif after is None:
        problem = "Approved serving size is blank"
    elif before == after:
        return
    else:
        problem = "Serving size differs"
    yield {
        "Check": _SERVING_CHECK,
        "Problem": problem,
        "Proof Value": _display(before),
        "Proof Unit": "capsules" if before is not None else "",
        "Approved Value": _display(after),
        "Approved Unit": "capsules" if after is not None else "",
        "Proof Row": (proof.serving_row or proof.row).line if proof else "",
        "Approved Row": (approved.serving_row or approved.row).line if approved else "",
    }


@dataclass
class SpecComparison:
    differences: list[dict] = field(default_factory=list)
    statuses: list[dict] = field(default_factory=list)
    affected: int = 0
    check_serving_size: bool = False


def compare_spec_tables(
    proof_csv: Path, approved_csv: Path, artwork_register: Optional[Path],
    *, scope_csv: Optional[Path] = None, check_dv: bool = False,
    include_status: bool = False, include_differences: bool = True,
) -> SpecComparison:
    if include_status and scope_csv is None:
        raise ValueError("--proof-status requires --scope.")
    register = _read_artwork(artwork_register) if artwork_register else None
    scope = _read_artwork(scope_csv) if scope_csv else None
    if scope is not None and not scope:
        raise ValueError(f"{scope_csv}, line 2, column 'SKU': no data rows. Add at least one SKU and artwork revision.")
    proofs, _, proof_serving = _products(proof_csv, approved=False, register=register, scope=scope)
    specs, versioned, approved_serving = _products(approved_csv, approved=True, scope=scope)
    comparison = SpecComparison(check_serving_size=proof_serving or approved_serving)

    if scope is not None:
        keys = {(sku, revision) for sku, revisions in scope.items() for revision in revisions}
    else:
        matched = {key if versioned else (key[0], "") for key in proofs}
        keys = proofs.keys() | (specs.keys() - matched)
    match_by = "SKU and revision" if versioned else "SKU"
    ingredient_match = "SKU, revision and ingredient ID" if versioned else "SKU and ingredient ID"
    for key in sorted(keys):
        proof = proofs.get(key)
        approved = specs.get(key if versioned else (key[0], ""))
        product = proof or approved
        due = scope[key[0]][key[1]] if scope is not None else None
        artwork = product.artwork if product else {}
        common = {
            "SKU": due.get("sku") if due else product.row.get("sku"),
            "Revision": due.get("revision") if due else product.revision,
            "Supplier": (due.get("supplier").strip() if due else "") or artwork.get("supplier", ""),
            "Artwork File": (due.get("artwork file").strip() if due else "") or artwork.get("artwork file", ""),
            "Artwork Date": artwork.get("artwork date", ""),
            "Proof CSV": proof_csv.name,
            "Approved CSV": approved_csv.name,
        }
        if due:
            common["Approved Spec ID"] = approved.spec_id if approved else ""
        if due and (not proof or not approved):
            status = PROOF_NOT_RECEIVED if not proof else APPROVED_SPECS_MISSING
            if not proof and include_status:
                common["Artwork File"] = due.get("artwork file").strip()
            differences = [{**common, "Check": "Artwork", "Problem": status}]
        else:
            ingredient_rows = _ingredient_differences(proof, approved, check_dv=check_dv or due is not None)
            differences = [{**common, **row, "Match By": ingredient_match} for row in ingredient_rows]
            differences.extend({**common, **row, "Match By": match_by} for row in _package_difference(proof, approved))
            if comparison.check_serving_size:
                differences.extend({
                    **common, **row, "Match By": match_by,
                } for row in _serving_difference(proof, approved))
            status = PROOF_DIFFERS if differences else PROOF_MATCHES
        comparison.affected += int(bool(differences))
        if include_status and due:
            comparison.statuses.append({
                **common,
                "Due Date": _due_date(due),
                "Status": status,
            })
        if include_differences:
            comparison.differences.extend(differences)
    return comparison


def compare_specs(
    proof_csv: Path, approved_csv: Path, artwork_register: Optional[Path],
    *, scope_csv: Optional[Path] = None, check_dv: bool = False, proof_status: bool = False,
) -> tuple[list[dict], int]:
    comparison = compare_spec_tables(
        proof_csv, approved_csv, artwork_register, scope_csv=scope_csv, check_dv=check_dv,
        include_status=proof_status, include_differences=not proof_status,
    )
    rows = comparison.statuses if proof_status else comparison.differences
    return rows, comparison.affected


def proof_status_file(
    rows: list[dict], output_format: str, scope_sources: tuple[Path, Path, Path],
    *, artwork_register: Optional[Path] = None, check_serving_size: bool = False,
) -> tuple[str, bytes]:
    fields = _PROOF_STATUS_FIELDS
    if output_format == "markdown":
        fields = tuple(field for field in fields if any(row.get(field, "").strip() for row in rows))
    name, content = table_file("proof-status", fields, rows, output_format)
    if output_format == "markdown":
        proof_file, approved_file, scope_file = (_markdown_cell(path.name) for path in scope_sources)
        sources = f"**Proofs** {proof_file} · **Approved specs** {approved_file} · **Review list** {scope_file}"
        if artwork_register:
            sources += f" · **Artwork register** {_markdown_cell(artwork_register.name)}"
        serving = "capsules per serving, " if check_serving_size else ""
        context = (
            f"{sources}\n\nSupplement Label Check {_PACKAGE_VERSION}.\n\n"
            f"Compare amounts per serving in the units supplied, {serving}capsules per bottle, and supplied numeric %DV. "
            "Due dates use YYYY-MM-DD.\n\n"
        )
        content = context.encode("utf-8") + content
    return name, content


def _value_with_unit(row: dict, side: str, common_unit: str) -> str:
    value = row.get(f"{side} Value", "")
    unit = row.get(f"{side} Unit", "").strip()
    if not value or not unit or common_unit:
        return value
    if row["Check"] == _SERVING_CHECK and value == "1":
        return "1 capsule"
    return f"{value}%" if unit == "%" else f"{value} {unit}"


def difference_file(
    rows: list[dict], output_format: str, *, scope_sources: Optional[tuple[Path, Path, Path]] = None,
    serving_sources: Optional[tuple[Path, Path]] = None, artwork_register: Optional[Path] = None,
    check_dv: bool = False, weekly_handoff: bool = False,
) -> tuple[str, bytes]:
    weekly = scope_sources is not None
    optional_fields = ("%DV Change",) if any(row.get("%DV Change") for row in rows) else ()
    if output_format != "markdown" and not weekly:
        return table_file("spec-differences", SPEC_FIELDS + optional_fields, rows, output_format)

    units = {
        row[f"{side} Unit"].strip()
        for row in rows
        for side in ("Proof", "Approved")
        if row.get(f"{side} Value")
    }
    common_unit = ""
    if output_format == "markdown" and len(units) == 1 and not (weekly and optional_fields):
        common_unit = units.pop()
    display_rows = []
    for row in rows:
        ingredient_id = row.get("Ingredient ID") if output_format == "markdown" else ""
        ingredient = " ".join(part for part in (ingredient_id, row.get("Ingredient")) if part)
        item = f"{ingredient} ({row['Check']})" if ingredient else row["Check"]
        proof = _value_with_unit(row, "Proof", common_unit)
        approved = _value_with_unit(row, "Approved", common_unit)
        problem = row["Problem"]
        if weekly and row.get("%DV Change"):
            proof = f"{proof} ({row['Proof %DV']} DV)" if proof else row["Proof %DV"]
            approved = f"{approved} ({row['Approved %DV']} DV)" if approved else row["Approved %DV"]
            problem += ". %DV differs"
        display_rows.append({
            **row,
            "Item": item,
            "Problem": problem,
            "Proof": proof,
            "Approved": approved,
        })
    fields = _WEEKLY_FIELDS if weekly else _MARKDOWN_FIELDS + optional_fields
    if weekly_handoff and not display_rows:
        fields = ("SKU", "Revision", "Item", "Problem", "Proof", "Approved")
    once = ("Revision", "Artwork File")
    if weekly and output_format == "markdown":
        fields = tuple(field for field in fields if field != "Ingredient ID" and
                       (not display_rows or any(row.get(field) for row in display_rows)))
        once += ("Supplier", "Approved Spec ID")
    name, content = table_file("spec-differences", fields, display_rows, output_format, once=once)
    if common_unit:
        unit_text = "percent" if common_unit == "%" else _markdown_cell(common_unit)
        content = f"Proof and approved values are in {unit_text}.\n\n".encode("utf-8") + content
    if output_format == "markdown" and (scope_sources or serving_sources):
        sources = scope_sources or serving_sources
        proof_file, approved_file = (_markdown_cell(path.name) for path in sources[:2])
        source_text = f"**Proofs** {proof_file} · **Approved specs** {approved_file}"
        if scope_sources:
            source_text += f" · **Review list** {_markdown_cell(scope_sources[2].name)}"
        if artwork_register:
            source_text += f" · **Artwork register** {_markdown_cell(artwork_register.name)}"
        serving = ", capsules per serving" if serving_sources else ""
        bottle = "capsules per bottle" if serving_sources else "capsule counts"
        daily_value = ", and supplied numeric %DV" if weekly or check_dv else ""
        context = (
            f"{source_text}\n\n"
            f"Supplement Label Check {_PACKAGE_VERSION}.\n\n"
            f"Compare amounts per serving{serving}, {bottle}{daily_value}.\n\n"
        )
        content = context.encode("utf-8") + content
    return name, content

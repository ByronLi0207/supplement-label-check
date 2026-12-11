import codecs
import csv
from pathlib import Path

import pytest

from supplement_label_check.cli import main
from supplement_label_check.spec_exports import prepare_spec_exports


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def weekly_exports(tmp_path):
    names = ["weekly-raw-proof.csv", "weekly-raw-approved.csv", "weekly-raw-scope.csv", "weekly-column-map.csv"]
    paths = [tmp_path / name for name in names]
    for path in paths:
        path.write_bytes((EXAMPLES / path.name).read_bytes())
    return paths


def test_prepare_export_handles_bom_and_reuses_map_with_changed_header_case(weekly_exports):
    proof, _, _, column_map = weekly_exports
    source = proof.read_text(encoding="utf-8")
    source = source.replace("Item No", "  ITEM   NO ").replace("UoM", "uom")
    source = source.replace("Sample Supplier A", "Sample Supplier Á")
    proof.write_text("\n" + source.replace("\n", "\n\n"), encoding="utf-8-sig")
    mapping = column_map.read_text(encoding="utf-8").replace("Net Contents (capsules)", "Bottle Count").splitlines()
    mapping[0] = " EXPORT ,Source   Column,CSV column"
    column_map.write_text("\n".join([mapping[0], *reversed(mapping[1:])]), encoding="utf-8-sig")

    counts, files = prepare_spec_exports(*weekly_exports)

    assert counts == (4, 4, 4)
    assert [name for name, _ in files] == ["proof.csv", "approved.csv", "scope.csv"]
    assert all(data.startswith(codecs.BOM_UTF8) for _, data in files)
    readers = [csv.DictReader(data.decode("utf-8-sig").splitlines()) for _, data in files]
    proofs, approved, due = [list(reader) for reader in readers]
    assert readers[0].fieldnames == [
        "SKU", "Artwork Rev", "Supplier", "Artwork File", "Ingredient ID", "Ingredient",
        "Amount per Serving", "Unit", "%DV", "Net Contents (capsules)", "Serving Size (capsules)",
    ]
    assert proofs[0]["SKU"] == "004226"
    assert proofs[0]["Artwork Rev"] == "R04"
    assert proofs[0]["Supplier"] == "Sample Supplier Á"
    assert proofs[0]["%DV"] == "19"
    assert proofs[1]["Amount per Serving"] == "1250.5"
    assert proofs[1]["Serving Size (capsules)"] == ""
    assert approved[-1]["Approved Spec ID"] == "AS-004218-01"
    assert approved[-1]["Unit"] == "mcg DFE"
    assert [row["Due Date"] for row in due] == ["2026-12-11"] * 4


def test_prepare_export_can_map_header_only_proofs(weekly_exports):
    path = weekly_exports[0]
    header = path.read_text(encoding="utf-8").splitlines()[0]
    path.write_text(header + "\n", encoding="utf-8")
    counts, files = prepare_spec_exports(*weekly_exports)
    assert counts == (0, 4, 4)
    data = files[0][1].decode("utf-8-sig").splitlines()
    assert len(data) == 1
    assert data[0].startswith("SKU,Artwork Rev,")


@pytest.mark.parametrize(("extra_headers", "extra_values", "insert_at"), [
    pytest.param(["Notes", "Notes"], ["review", "print"], 2, id="duplicate-notes"),
    pytest.param([""], [""], None, id="blank-trailing-header"),
])
def test_prepare_specs_skips_unmapped_headers(
    weekly_exports, tmp_path, extra_headers, extra_values, insert_at,
):
    proof, approved, scope, column_map = weekly_exports
    _, expected_files = prepare_spec_exports(*weekly_exports)
    with proof.open(encoding="utf-8-sig", newline="") as file:
        header, *rows = csv.reader(file)
    index = len(header) if insert_at is None else insert_at
    header[index:index] = extra_headers
    for row in rows:
        row[index:index] = extra_values
    with proof.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)

    output_dir = tmp_path / "prepared"
    assert main([
        "prepare-specs", str(proof), str(approved), str(scope),
        "--column-map", str(column_map), "--output-dir", str(output_dir),
    ]) == 0
    for name, data in expected_files:
        assert (output_dir / name).read_bytes() == data


@pytest.mark.parametrize(("file_index", "old", "new", "location", "hint"), [
    (0, '"1,250.5"', '"1,25.05"', "line 3, column 'Declared / Serving'", "Use a decimal point"),
    (0, '"1,250.5"', "1,250.5", "line 3, column '13'", "Quote values"),
    (0, ",90,1,Review\n", ",90,1\n", "line 2, column 'Work Queue'", "Add an empty field"),
    (0, "Work Queue", " item no ", "line 1, column '12'", "Keep one column"),
    (1, "Capsules / Serving", "Capsules / Pack", "line 1, column 'Capsules / Serving'", "Fix the map"),
    (2, "12/11/2026", "02/29/2026", "line 3, column 'Proof Due'", "Enter a calendar date"),
    (3, "proof,Proof Rev,Artwork Rev", "proof,Proof Rev,SKU", "line 3, column 'CSV Column'", "already mapped"),
    (3, "proof,Proof Rev,Artwork Rev\n", "", "line 1, column 'CSV Column'", "Add a row for 'Artwork Rev'"),
    (3, "Export,Source Column,CSV Column", "Export,,CSV Column", "line 1, column '2'", "Add a column name"),
])
def test_prepare_export_locates_corrections(weekly_exports, file_index, old, new, location, hint):
    path = weekly_exports[file_index]
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    with pytest.raises(ValueError) as caught:
        prepare_spec_exports(*weekly_exports)

    assert f"{path}, {location}" in str(caught.value)
    assert hint in str(caught.value)


@pytest.mark.parametrize("extra_value", ["", "review"])
def test_prepare_specs_checks_unnamed_trailing_map_columns(weekly_exports, extra_value):
    column_map = weekly_exports[-1]
    expected = prepare_spec_exports(*weekly_exports)
    header, first, *rows = column_map.read_text(encoding="utf-8").splitlines()
    column_map.write_bytes(
        ("\r\n".join([header + ",,", first + f",,{extra_value}", *(row + ",," for row in rows)]) + "\r\n")
        .encode("utf-8-sig")
    )

    if extra_value:
        with pytest.raises(ValueError, match=r"line 2, column '5'.*Add a header or clear this cell"):
            prepare_spec_exports(*weekly_exports)
    else:
        assert prepare_spec_exports(*weekly_exports) == expected


@pytest.mark.parametrize(("old", "new", "location", "hint"), [
    ("proof,Item No,SKU", "proof,Item Number,SKU", "line 1, column 'Item Number'",
     "Set Source Column to a heading in the export"),
    ("proof,Item No,SKU", "proof,Item No,Item No.", "line 2, column 'CSV Column'",
     "Use one of SKU, Artwork Rev, Supplier, Artwork File"),
])
def test_prepare_specs_lists_headings_to_repair_a_map(weekly_exports, old, new, location, hint):
    column_map = weekly_exports[-1]
    source = column_map.read_text(encoding="utf-8")
    assert old in source
    column_map.write_text(source.replace(old, new), encoding="utf-8")

    with pytest.raises(ValueError) as caught:
        prepare_spec_exports(*weekly_exports)

    message = str(caught.value)
    assert location in message
    assert hint in message
    if new.startswith("proof,Item Number"):
        assert "'Item No'" in message
        assert "'Proof Rev'" in message


@pytest.mark.parametrize("date", ["11/12/26", "14/12/2026"])
def test_prepare_specs_explains_how_to_export_day_first_dates(weekly_exports, date):
    scope = weekly_exports[2]
    source = scope.read_text(encoding="utf-8")
    scope.write_text(source.replace("12/11/2026", date), encoding="utf-8")

    with pytest.raises(ValueError) as caught:
        prepare_spec_exports(*weekly_exports)

    assert "line 3, column 'Proof Due'" in str(caught.value)
    assert date in str(caught.value)
    assert "Format day-first dates as YYYY-MM-DD before exporting" in str(caught.value)

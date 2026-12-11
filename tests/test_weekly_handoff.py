import csv
from collections import Counter
from pathlib import Path

import pytest

from supplement_label_check.cli import main


KEY = (("Item No", "SKU"),)
ARTWORK = (
    ("Proof Rev", "Artwork Rev"), ("Supplier Name", "Supplier"), ("Proof File", "Artwork File"),
)
FACTS = (
    ("Component Code", "Ingredient ID"), ("Component Name", "Ingredient"),
    ("Declared / Serving", "Amount per Serving"), ("UoM", "Unit"), ("Label %DV", "%DV"),
    ("Pack Count", "Net Contents (capsules)"), ("Capsules / Serving", "Serving Size (capsules)"),
)
EXPORT_COLUMNS = {
    "proof": KEY + ARTWORK + FACTS,
    "approved": KEY + (("Approved Rev", "Artwork Rev"), ("Spec No", "Approved Spec ID")) + FACTS,
    "scope": KEY + ARTWORK + (("Proof Due", "Due Date"),),
}
INGREDIENTS = (
    ("001", "Calcium", "250", "mg", "19"),
    ("002", "Vitamin C", "60", "mg", "67%"),
    ("003", "Folate", "400", "mcg DFE", "100"),
    ("004", "Vitamin B12", "25", "mcg", "1042"),
    ("005", "Vitamin A", "1250", "mcg", "139"),
)


def _write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerow([])
        writer.writerows(rows)


def _read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def _run_handoff(source, output):
    return main([
        "compare-specs", str(source / "proof.csv"), str(source / "approved.csv"),
        "--scope", str(source / "due.csv"), "--weekly-handoff", "--output-dir", str(output),
    ])


def test_handoff_prefers_canonical_headers_to_legacy_export_columns(tmp_path):
    source = Path(__file__).resolve().parents[1] / "examples" / "release-exports"
    assert _run_handoff(source, tmp_path) == 1

    difference, = _read_csv(tmp_path / "spec-differences.csv")
    assert (difference["SKU"], difference["Revision"], difference["Proof"], difference["Approved"]) == (
        "007318", "R05", "72 capsules", "60 capsules",
    )
    assert [row["Status"] for row in _read_csv(tmp_path / "proof-status.csv")] == [
        "Differences found", "No differences in compared fields",
    ]


def test_handoff_normalizes_canonical_headers_in_single_record_release_exports(tmp_path):
    # Excel-style UTF-8 BOM and CRLF, with the conflicting legacy columns before the current columns.
    (tmp_path / "proof.csv").write_bytes((
        "SKU,Version,Ingredient ID,Amount per Serving,Unit,Bottle Count,"
        " ARTWORK  REV , NET   CONTENTS (CAPSULES) ,Supplier\r\n"
        '000051,R02,VC-01,"1,250.0",mg,"72,0",R03,72,Sample Qu\u00e9bec\r\n'
    ).encode("utf-8-sig"))
    _write_csv(tmp_path / "approved.csv", (
        "SKU", "Ingredient ID", "Amount per Serving", "Unit", "Net Contents (capsules)", "Bottle Count",
    ), (("000051", "VC-01", "1250.00", "mg", "60", "72"),))
    _write_csv(tmp_path / "due.csv", ("SKU", "Artwork Revision", " artwork rev "), (("000051", "R01", "R03"),))
    output = tmp_path / "handoff"

    assert _run_handoff(tmp_path, output) == 1
    difference, = _read_csv(output / "spec-differences.csv")
    assert (difference["Problem"], difference["Proof"], difference["Approved"]) == (
        "Count differs", "72 capsules", "60 capsules",
    )
    status, = _read_csv(output / "proof-status.csv")
    assert (status["SKU"], status["Revision"], status["Supplier"], status["Status"]) == (
        "000051", "R03", "Sample Qu\u00e9bec", "Differences found",
    )


def test_handoff_keeps_blank_canonical_count_when_alias_matches_approved(tmp_path):
    _write_csv(tmp_path / "proof.csv", (
        "SKU", "Artwork Rev", "Ingredient ID", "Amount per Serving", "Unit", "Bottle Count", "Net Contents (capsules)",
    ), (("000051", "R03", "VC-01", "25", "mg", "60", ""),))
    _write_csv(tmp_path / "approved.csv", (
        "SKU", "Ingredient ID", "Amount per Serving", "Unit", "Net Contents (capsules)",
    ), (("000051", "VC-01", "25", "mg", "60"),))
    _write_csv(tmp_path / "due.csv", ("SKU", "Artwork Rev"), (("000051", "R03"),))
    output = tmp_path / "handoff"

    assert _run_handoff(tmp_path, output) == 1
    difference, = _read_csv(output / "spec-differences.csv")
    assert (difference["Problem"], difference.get("Proof", ""), difference["Approved"]) == (
        "Proof count is blank", "", "60 capsules",
    )


@pytest.mark.parametrize(("header", "row", "error"), [
    pytest.param(
        "SKU,Version,Ingredient ID,Amount per Serving,Unit,Net Contents (capsules),Artwork Revision\r\n",
        "000051,R01,VC-01,25,mg,60,R03\r\n",
        "line 1, column 7: duplicate header 'Artwork Revision'",
        id="ambiguous-revision-aliases",
    ),
    pytest.param(
        "SKU,Version,Ingredient ID,Amount per Serving,Unit,Net Contents (capsules),Artwork Rev\r\n",
        "000051,R01,VC-01,25,mg,60\r\n",
        "line 2, column 'Artwork Rev': missing field",
        id="short-row-after-ignored-alias",
    ),
])
def test_handoff_rejects_ambiguous_or_misaligned_release_exports(tmp_path, capsys, header, row, error):
    (tmp_path / "proof.csv").write_bytes((header + row).encode("utf-8-sig"))
    _write_csv(tmp_path / "approved.csv", (
        "SKU", "Ingredient ID", "Amount per Serving", "Unit", "Net Contents (capsules)",
    ), (("000051", "VC-01", "25", "mg", "60"),))
    _write_csv(tmp_path / "due.csv", ("SKU", "Artwork Rev"), (("000051", "R03"),))
    output = tmp_path / "handoff"

    assert _run_handoff(tmp_path, output) == 2
    assert f"proof.csv, {error}" in capsys.readouterr().err
    assert not output.exists()


def make_weekly_exports(directory):
    """Build a synthetic weekly export from four suppliers and a versioned master."""
    rows = {export: [] for export in EXPORT_COLUMNS}
    for number in range(4201, 4249):
        sku = f"{number:06d}"
        revision = {4207: "R05", 4226: "R04", 4244: "R02"}.get(number, "R03")
        supplier = ("Sample North", "Sample East", "Sample Côté", "Sample West")[number % 4]
        date = ("2026-12-11", "12/11/2026", "2026/12/11", "12-11-2026")[number % 4]
        artwork = f"{sku}_{revision}.pdf"
        rows["scope"].append((sku, revision, supplier, artwork, date))

        for index, (ingredient_id, ingredient, amount, unit, dv) in enumerate(INGREDIENTS):
            if number != 4244:
                rows["approved"].append((
                    sku, revision, f"AS-{sku}-{revision}", ingredient_id, ingredient, amount, unit, dv,
                    "60" if index == 0 else "", "2" if index == 0 else "",
                ))
            if number in (4211, 4236, 4248):
                continue
            if number == 4207 and ingredient_id == "002":
                amount, dv = "120", "133%"
            if number == 4213 and ingredient_id == "003":
                dv = "110"
            if number == 4240 and ingredient_id == "004":
                # A different ingredient replaces the expected one on the proof.
                ingredient_id, ingredient, amount, unit, dv = "006", "Zinc", "10", "mg", "91"
            count = ("90" if number == 4231 else "60") if index == 0 else ""
            serving = ("1" if number == 4226 else "2.0") if index == 0 else ""
            rows["proof"].append((
                sku, revision, supplier, artwork, ingredient_id, ingredient,
                "1,250.00" if amount == "1250" else amount, unit, dv, count, serving,
            ))

    for offset in range(6):
        sku = f"{4301 + offset:06d}"
        for index, ingredient in enumerate(INGREDIENTS[:3 if offset == 0 else 2]):
            rows["approved"].append((sku, "R01", f"AS-{sku}-R01", *ingredient, "60", "2"))
            if index == 0 or (index == 1 and offset < 4):
                rows["proof"].append((sku, "R01", "Sample West", f"{sku}_R01.pdf", *ingredient, "60", "2"))
    for ingredient in INGREDIENTS[:2]:
        rows["proof"].append(("004211", "R02", "Sample West", "004211_R02.pdf", *ingredient, "60", "2"))

    for export, columns in EXPORT_COLUMNS.items():
        _write_csv(directory / f"raw-{export}.csv", [f" {raw.upper()} " for raw, _ in columns], rows[export])
    _write_csv(directory / "column-map.csv", ("Export", "Source Column", "CSV Column"), (
        (export, raw, canonical) for export, columns in EXPORT_COLUMNS.items() for raw, canonical in columns
    ))


def test_handoff_for_a_week_of_capsule_proofs(tmp_path, capsys):
    make_weekly_exports(tmp_path)
    prepared = tmp_path / "prepared"
    assert main([
        "prepare-specs", str(tmp_path / "raw-proof.csv"), str(tmp_path / "raw-approved.csv"),
        str(tmp_path / "raw-scope.csv"), "--column-map", str(tmp_path / "column-map.csv"),
        "--output-dir", str(prepared),
    ]) == 0
    assert sorted(path.name for path in prepared.iterdir()) == ["approved.csv", "proof.csv", "scope.csv"]
    proofs = _read_csv(prepared / "proof.csv")
    approved = _read_csv(prepared / "approved.csv")
    assert (len(proofs), len(approved), len(_read_csv(prepared / "scope.csv"))) == (237, 248, 48)
    capsys.readouterr()

    handoff = tmp_path / "handoff"
    assert main([
        "compare-specs", str(prepared / "proof.csv"), str(prepared / "approved.csv"),
        "--scope", str(prepared / "scope.csv"), "--weekly-handoff", "--output-dir", str(handoff),
    ]) == 1
    assert capsys.readouterr().out.replace("\\", "/").splitlines() == [
        "Proofs due: 48. No differences in compared fields: 39. Differences found: 5. "
        "Proofs not received: 3. Approved specs missing: 1.",
        f"See {(handoff / 'proof-status.csv').as_posix()} and {(handoff / 'spec-differences.csv').as_posix()}.",
    ]
    assert sorted(path.name for path in handoff.iterdir()) == ["proof-status.csv", "spec-differences.csv"]
    status_rows = _read_csv(handoff / "proof-status.csv")
    differences = _read_csv(handoff / "spec-differences.csv")
    by_sku = {row["SKU"]: row for row in status_rows}
    assert len(status_rows) == len(by_sku) == 48

    # Five received proofs have changes, three are absent, and one has no approved spec.
    expected_status = {
        "Differences found": {"004207", "004213", "004226", "004231", "004240"},
        "Proof not received": {"004211", "004236", "004248"},
        "Approved specs missing": {"004244"},
    }
    for status, skus in expected_status.items():
        assert {row["SKU"] for row in status_rows if row["Status"] == status} == skus
    assert Counter(row["Status"] for row in status_rows)["No differences in compared fields"] == 48 - 5 - 3 - 1
    assert by_sku["004211"]["Artwork File"] == "004211_R03.pdf"
    assert by_sku["004244"]["Revision"] == "R02"
    assert {row["Due Date"] for row in status_rows} == {"2026-12-11"}
    assert {row["Supplier"] for row in status_rows} == {"Sample North", "Sample East", "Sample Côté", "Sample West"}

    assert {(row["SKU"], row["Revision"]) for row in differences} == {
        (row["SKU"], row["Revision"]) for row in status_rows if row["Status"] != "No differences in compared fields"
    }
    assert len(differences) == 5 + 1 + 3 + 1  # The replaced ingredient yields a missing row on each side.
    serving, = [row for row in differences if row["SKU"] == "004226"]
    assert (serving["Revision"], serving["Problem"], serving["Approved Spec ID"]) == (
        "R04", "Serving size differs", "AS-004226-R04",
    )
    assert (serving["Item"], serving["Proof"], serving["Approved"]) == (
        "Capsules per Serving", "1 capsule", "2 capsules",
    )
    # Calcium is 250 mg per serving on both inputs. The capsule contents implied by the labels differ by 125 mg.
    proof_ca, approved_ca = (
        next(row for row in rows if (row["SKU"], row["Ingredient ID"]) == ("004226", "001"))
        for rows in (proofs, approved)
    )
    assert (proof_ca["Unit"], approved_ca["Unit"]) == ("mg", "mg")
    assert (proof_ca["Amount per Serving"], approved_ca["Amount per Serving"]) == ("250", "250")
    proof_capsules, approved_capsules = (int(serving[side].split()[0]) for side in ("Proof", "Approved"))
    assert 250 / proof_capsules - 250 / approved_capsules == 125
    vitamin_c, = [row for row in differences if row["SKU"] == "004207"]
    assert vitamin_c["Revision"] == "R05"
    assert (vitamin_c["Proof"], vitamin_c["Approved"]) == ("120 mg (133% DV)", "60 mg (67% DV)")
    assert all(row["Artwork File"] == by_sku[row["SKU"]]["Artwork File"] for row in differences)

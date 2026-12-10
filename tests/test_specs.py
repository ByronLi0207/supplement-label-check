import csv

import pytest

from supplement_label_check.cli import main


HEADER = "SKU,Ingredient ID,Ingredient,Amount per Serving,Unit,%DV,Net Contents (capsules)"


def check_specs(tmp_path, proof, approved, *options):
    (tmp_path / "proof.csv").write_text(proof, encoding="utf-8")
    (tmp_path / "approved.csv").write_text(approved, encoding="utf-8")
    return main([
        "compare-specs", str(tmp_path / "proof.csv"), str(tmp_path / "approved.csv"),
        "--output-dir", str(tmp_path / "out"), *options,
    ])


def read_differences(tmp_path):
    with (tmp_path / "out" / "spec-differences.csv").open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_compare_specs_reads_supplier_exports(tmp_path, capsys):
    register = tmp_path / "artwork.csv"
    register.write_text(
        "SKU,Artwork Rev,Supplier,Artwork File,Artwork Date\n"
        "007,R03,Sample Pack,007_R03.pdf,2026-12-10\n"
        "008,R03,Sample Pack,008_R03.pdf,12/10/2026\n",
        encoding="utf-8",
    )
    result = check_specs(
        tmp_path,
        '  sku , INGREDIENT ID ,Ingredient, amount  per serving ,Unit,%DV,Net Contents (capsules)\n'
        '\n007,CA,Calcium,"1,250.0",mg,20,120\n'
        '007,FO,Folate,400,mcg DFE,100,\n'
        '008,B12,Vítamin B12,10,mcg,100,\n',
        HEADER + '\n007,CA,Calcium,1000,mg,20,60\n'
        '007,FO,Folate,400.00,MCG DFE,100,60\n'
        '008,B12,Vítamin B12,25,mcg,100,90\n',
        "--artwork-register", str(register),
    )
    assert result == 1
    assert capsys.readouterr().out.replace("\\", "/").splitlines() == [
        "Differences found: 4. SKU and revision pairs affected: 2.",
        f"See {(tmp_path / 'out' / 'spec-differences.csv').as_posix()}.",
    ]
    assert list((tmp_path / "out").iterdir()) == [tmp_path / "out" / "spec-differences.csv"]
    assert (tmp_path / "out" / "spec-differences.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    rows = {(row["SKU"], row["Check"]): row for row in read_differences(tmp_path)}
    calcium = rows["007", "Amount per Serving"]
    assert calcium["Ingredient ID"] == "CA"
    # An extra 250 mg in the proof is the difference between 1,250 mg and 1,000 mg.
    assert int(float(calcium["Proof Value"]) - float(calcium["Approved Value"])) == 250
    assert calcium["Proof Unit"] == calcium["Approved Unit"] == "mg"
    assert (calcium["Proof CSV"], calcium["Proof Row"], calcium["Approved CSV"], calcium["Approved Row"]) == (
        "proof.csv", "3", "approved.csv", "2",
    )
    assert (calcium["Revision"], calcium["Supplier"], calcium["Artwork File"], calcium["Artwork Date"]) == (
        "R03", "Sample Pack", "007_R03.pdf", "2026-12-10",
    )
    assert rows["007", "Net Contents"]["Proof Value"] == "120"
    assert rows["007", "Net Contents"]["Approved Value"] == "60"
    assert rows["007", "Net Contents"]["Approved Unit"] == "capsules"
    assert rows["008", "Net Contents"]["Proof Value"] == ""
    assert rows["008", "Net Contents"]["Approved Value"] == "90"
    assert rows["008", "Amount per Serving"]["Artwork Date"] == "12/10/2026"
    assert rows["008", "Amount per Serving"]["Ingredient"] == "Vítamin B12"


def test_compare_specs_matches_approved_revision_and_reports_unmatched_ingredients(tmp_path):
    header = HEADER + ",Artwork Rev\n"
    assert check_specs(
        tmp_path,
        header + "A,01,Folate,400,mcg DFE,100,60,R03\n"
        "A,02,Calcium,200,mg,20,60,R03\n"
        "A,01,Folate,500,mcg,100,60,R04\n",
        header + "A,01,Folate,400,mcg,100,60,R03\n"
        "A,03,Iron,5,mg,10,60,R03\n"
        "A,01,Folate,500,mcg,100,60,R04\n",
    ) == 1
    rows = read_differences(tmp_path)
    assert [(row["Revision"], row["Ingredient ID"], row["Problem"]) for row in rows] == [
        ("R03", "01", "Unit differs"),
        ("R03", "02", "Missing from approved specs"),
        ("R03", "03", "Missing from proof"),
    ]
    assert rows[0]["Match By"] == "SKU, revision and ingredient ID"
    assert rows[0]["Proof Unit"] == "mcg DFE"
    assert rows[2]["Proof Row"] == ""
    assert "%DV Change" not in rows[0]


def test_compare_specs_shows_daily_value_changes_on_existing_findings(tmp_path):
    assert check_specs(
        tmp_path,
        "\ufeff" + HEADER + ",Artwork Rev\nA,01,Iron,5,mg,260%,60,R03\n"
        "A,02,Zinc,10,mg,80,60,R03\n"
        "A,03,Folate,400,mcg DFE,100.0%,60,R03\n"
        "A,04,Boron,3,mg,†,60,R03\n",
        "\ufeff" + HEADER + "\nA,01,Iron,5,mg,250,60\n"
        "A,02,Zinc,12,mg,100 %,60\n"
        "A,03,Folate,350,mcg DFE,100,60\n"
        "A,04,Boron,2,mg,30,60\n",
    ) == 1
    assert [(row["Ingredient ID"], row["Problem"], row["%DV Change"]) for row in read_differences(tmp_path)] == [
        ("02", "Amount differs", "80% to 100%"),
        ("03", "Amount differs", ""),
        ("04", "Amount differs", ""),
    ]


def test_compare_specs_writes_header_for_clean_run(tmp_path, capsys):
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\nA,01,Folate,400.0,mcg DFE,100,60,R03\n",
        HEADER + '\nA,01,Folate,400,MCG  DFE,100,"00060"\n',
    ) == 0
    assert read_differences(tmp_path) == []
    assert "Differences found: 0. SKU and revision pairs affected: 0." in capsys.readouterr().out


def test_compare_specs_reports_whole_unmatched_skus(tmp_path, capsys):
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\n001,01,Zinc,12,mg,100,,R03\n",
        HEADER + "\n002,01,Zinc,12,mg,100,60\n",
    ) == 1
    assert "Differences found: 4. SKU and revision pairs affected: 2." in capsys.readouterr().out
    rows = read_differences(tmp_path)
    assert [(row["SKU"], row["Revision"], row["Problem"]) for row in rows] == [
        ("001", "R03", "Missing from approved specs"),
        ("001", "R03", "Missing from approved specs"),
        ("002", "", "Missing from proof"),
        ("002", "", "Missing from proof"),
    ]
    assert rows[-1]["Approved Value"] == "60"
    assert rows[-1]["Approved Unit"] == "capsules"


def test_compare_specs_writes_only_markdown_and_escapes_text(tmp_path):
    assert check_specs(
        tmp_path,
        HEADER + ',Artwork Rev,Supplier\nA,01,Vitamin | <B>,,mg,100,60,R03,=1+1\n',
        HEADER + '\nA,01,Vitamin B,5,mg,100,60\n',
        "--format", "markdown",
    ) == 1
    out = tmp_path / "out"
    assert list(out.iterdir()) == [out / "spec-differences.md"]
    markdown = (out / "spec-differences.md").read_text(encoding="utf-8")
    assert "Proof and approved values are in mg.\n\n" in markdown
    assert "| SKU | Revision | Artwork File | Item | Problem | Proof | Approved |" in markdown
    assert "Match By" not in markdown
    assert "Vitamin &#124; &lt;B&gt;" in markdown
    assert "| Proof amount is blank |  | 5 |" in markdown


@pytest.mark.parametrize(
    ("proof", "error"),
    [
        ('A,01,Iron,"12,50",mg,20,60,R03\n', "Amount per Serving"),
        ('A,01,Iron,5,mg,20,60.5,R03\n', "Net Contents (capsules)"),
        ("A,01,Iron,5,mg,20,60,\n", "Artwork Rev"),
        ("A,01,Iron,5,mg,20,60,R03\nA,02,Zinc,5,mg,20,90,R03\n", "conflicting capsule count"),
        ("A,01,Iron,5,mg,20,60,R03\nA,01,Iron,5,mg,20,60,R03\n", "duplicate ingredient ID"),
        ("A,01,Iron,5,mg,20,60\n", "missing field"),
    ],
)
def test_compare_specs_rejects_invalid_proof_rows(tmp_path, capsys, proof, error):
    assert check_specs(
        tmp_path, HEADER + ",Artwork Rev\n" + proof, HEADER + "\nA,01,Iron,5,mg,20,60\n",
    ) == 2
    message = capsys.readouterr().err
    assert "proof.csv, line " in message
    assert "column " in message
    assert error in message
    assert not (tmp_path / "out").exists()


def test_compare_specs_rejects_unspecified_revision_when_register_has_two(tmp_path, capsys):
    register = tmp_path / "artwork.csv"
    register.write_text("SKU,Artwork Rev\nA,R03\nA,R04\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + "\nA,01,Iron,5,mg,20,60\n",
        HEADER + "\nA,01,Iron,5,mg,20,60\n",
        "--artwork-register", str(register),
    ) == 2
    error = capsys.readouterr().err
    assert "proof.csv, line 2, column 'revision'" in error
    assert "Add an Artwork Rev column" in error

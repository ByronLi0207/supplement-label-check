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


def test_weekly_scope_reports_due_pairs_and_supplied_daily_values(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text(
        "  sku  , ArtWork   Rev ,Supplier,Artwork File,Artwork Date\n\n"
        "007,R03,Sample Pack,007_R03.pdf,2026-12-10\n"
        "008,R01,Sample Pack,008_R01.pdf,12/10/2026\n",
        encoding="utf-8-sig",
    )
    header = HEADER.replace("Net Contents (capsules)", "Bottle Count")
    assert check_specs(
        tmp_path,
        "\ufeff" + header + ",Artwork Rev\n\n"
        '007,CA,Calcium,"1,250.0",mg,100%,90,R03\n'
        "007,FO,Folate,400,mcg DFE,260%,90,R03\n"
        "008,FO,Folate,400,mcg DFE,100,60,R00\n",
        "\ufeff" + header + ",Approved Spec ID\n"
        "007,CA,Calcium,1000,mg,80,60,S-007\n"
        "007,FO,Folate,400.0,mcg DFE,250,60,\n"
        "008,FO,Folate,400,mcg DFE,100,60,S-008\n"
        "009,FO,Folate,400,mcg DFE,100,60,S-009\n",
        "--scope", str(scope),
    ) == 1
    assert capsys.readouterr().out.replace("\\", "/").splitlines() == [
        "Differences found: 3. Expected proofs missing: 1. SKU and revision pairs affected: 2.",
        f"See {(tmp_path / 'out' / 'spec-differences.csv').as_posix()}.",
    ]
    out = tmp_path / "out" / "spec-differences.csv"
    assert list(out.parent.iterdir()) == [out]
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")
    calcium, folate, count, missing = read_differences(tmp_path)
    assert list(calcium) == [
        "SKU", "Revision", "Supplier", "Artwork File", "Approved Spec ID",
        "Ingredient ID", "Item", "Problem", "Proof", "Approved",
    ]
    assert (calcium["SKU"], calcium["Revision"], calcium["Artwork File"], calcium["Approved Spec ID"]) == (
        "007", "R03", "007_R03.pdf", "S-007",
    )
    # 1,250 mg minus 1,000 mg is 250 mg. 100% minus 80% is 20 percentage points.
    proof_amount, proof_dv = calcium["Proof"].split(" mg (")
    approved_amount, approved_dv = calcium["Approved"].split(" mg (")
    assert float(proof_amount) - float(approved_amount) == 250
    assert int(proof_dv.split("%")[0]) - int(approved_dv.split("%")[0]) == 20
    assert (folate["Ingredient ID"], folate["Problem"], folate["Proof"], folate["Approved"]) == (
        "FO", "%DV differs", "260%", "250%",
    )
    assert (count["Problem"], count["Proof"], count["Approved"]) == ("Count differs", "90 capsules", "60 capsules")
    assert (missing["SKU"], missing["Revision"], missing["Supplier"], missing["Approved Spec ID"]) == (
        "008", "R01", "Sample Pack", "S-008",
    )
    assert missing["Problem"] == "Proof not received"


def test_weekly_scope_matches_versioned_specs_and_writes_only_markdown(tmp_path):
    scope = tmp_path / "week.csv"
    scope.write_text("SKU,Revision\nA,R03\nA,R04\n", encoding="utf-8")
    header = HEADER + ",Artwork Rev\n"
    assert check_specs(
        tmp_path,
        header + "A,01,Iron,5,mg,30%,60,R03\n"
        "A,01,Iron,5,mg,30,60,R04\n",
        header + "A,01,Iron,5,mg,20,60,R03\n"
        "A,01,Iron,5,mg,30.0%,60,R04\n",
        "--scope", str(scope), "--format", "markdown",
    ) == 1
    out = tmp_path / "out" / "spec-differences.md"
    assert list(out.parent.iterdir()) == [out]
    report = out.read_text(encoding="utf-8")
    assert all(name in report.split("|")[0] for name in ("proof.csv", "approved.csv", "week.csv"))
    assert "Supplement Label Check " in report.split("|")[0]
    assert "\n\nCompare amounts per serving, capsule counts, and supplied numeric %DV.\n\n" in report
    assert "Proof and approved values are in percent." in report
    assert "| Supplier |" not in report and "Match By" not in report
    assert "01 Iron (%DV) | %DV differs | 30 | 20 |" in report
    assert "R04" not in report


@pytest.mark.parametrize(
    ("scope_text", "column", "hint"),
    [
        ("SKU,Revision\n", "SKU", "Add at least one SKU and artwork revision."),
        ("SKU,Revision\nA,R03\nA,R03\n", "Revision", "Keep the row at line 2."),
        ("SKU,Revision\nA,\n", "Revision", "Fill in this field."),
    ],
)
def test_weekly_scope_rejects_invalid_due_rows(tmp_path, capsys, scope_text, column, hint):
    scope = tmp_path / "due.csv"
    scope.write_text(scope_text, encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\nA,01,Iron,5,mg,20,60,R03\n",
        HEADER + "\nA,01,Iron,5,mg,20,60\n",
        "--scope", str(scope),
    ) == 2
    message = capsys.readouterr().err
    assert "due.csv, line " in message and f"column {column!r}" in message and hint in message
    assert not (tmp_path / "out").exists()


def test_weekly_scope_accepts_an_empty_proof_export(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision\nA,R03\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\n",
        HEADER + "\nA,01,Iron,5,mg,20,60\n",
        "--scope", str(scope),
    ) == 1
    assert "Differences found: 0. Expected proofs missing: 1." in capsys.readouterr().out
    assert read_differences(tmp_path) == [
        {"SKU": "A", "Revision": "R03", "Item": "Artwork", "Problem": "Proof not received"},
    ]


def test_weekly_scope_reports_an_arrived_proof_without_approved_specs(tmp_path):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision\nA,R03\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\nA,01,Iron,5,mg,20,60,R03\n",
        HEADER + "\nB,01,Iron,5,mg,20,60\n",
        "--scope", str(scope),
    ) == 1
    assert read_differences(tmp_path) == [
        {"SKU": "A", "Revision": "R03", "Item": "Artwork", "Problem": "Approved specs missing"},
    ]


def test_weekly_scope_can_use_a_register_of_proofs_received(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Artwork Rev\nA,R03\n", encoding="utf-8")
    register = tmp_path / "received.csv"
    register.write_text("SKU,Artwork Rev\nA,R03\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + "\nA,01,Iron,5.0,mg,20%,60\n",
        HEADER + ",Artwork Rev\nA,01,Iron,5,mg,20,60,R03\nA,01,Iron,6,mg,25,60,R02\n",
        "--scope", str(scope), "--artwork-register", str(register),
    ) == 0
    assert "Differences found: 0. Expected proofs missing: 0." in capsys.readouterr().out
    assert read_differences(tmp_path) == []


def test_weekly_scope_rejects_conflicting_approved_spec_ids(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Artwork Rev\nA,R03\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\nA,01,Iron,5,mg,20,60,R03\n",
        HEADER + ",Approved Spec ID\nA,01,Iron,5,mg,20,60,S-01\nA,02,Zinc,5,mg,20,60,S-02\n",
        "--scope", str(scope),
    ) == 2
    assert "approved.csv, line 3, column 'Approved Spec ID'" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_weekly_proof_status_covers_every_due_pair(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text(
        "  SKU , ArtWork  Rev ,Supplier,Artwork File, Due  Date \n\n"
        "0007,R03,Draft Group 1,0007_R03.pdf,1/9/2026\n"
        "0007,R04,,,2026-01-10\n"
        "0008,R03,Draft Group 2,0008_R03.pdf,2026/1/11\n"
        "0009,R02,Draft Group 3,0009_R02.pdf,1-12-2026\n"
        "0010,R05,Draft Group 4,0010_R05.pdf,\n",
        encoding="utf-8-sig",
    )
    header = HEADER.replace("Net Contents (capsules)", "Bottle Count")
    assert check_specs(
        tmp_path,
        "\ufeff" + header + ",Artwork Rev,Supplier,Artwork File\n\n"
        '0007,CA,Calcium,"1,250.0",mg,100%,60,R03,Old Vendor,old_name.pdf\n'
        '0007,FO,Folate,400.0,mcg DFE,104%,60,R04,Démo Pack,0007_R04.pdf\n'
        "0008,FO,Folate,400,mcg DFE,100,60,R02,,\n"
        "0009,CA,Calcium,1250,mg,100,60,R02,,\n"
        "0010,CA,Calcium,1000,mg,100,90,R05,,\n"
        "0100,CA,Calcium,1250,mg,100,60,R01,,\n",
        "\ufeff" + header + ",Artwork Rev,Approved Spec ID\n"
        "0007,CA,Calcium,1250,MG,100,60,R03,S-007-3\n"
        "0007,FO,Folate,400,mcg DFE,100%,60,R04,S-007-4\n"
        "0008,FO,Folate,400,mcg DFE,100,60,R03,S-008-3\n"
        "0010,CA,Calcium,1250,mg,100,60,R05,S-010-5\n",
        "--scope", str(scope), "--proof-status",
    ) == 1
    out = tmp_path / "out" / "proof-status.csv"
    assert list(out.parent.iterdir()) == [out]
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")
    # By hand, R03's 1,250 mg equals 1250 mg and R04's 104% differs from 100%.
    # 0008 only has an old proof, 0009 lacks a spec, and 0010 differs in both amount and count.
    assert capsys.readouterr().out.replace("\\", "/").splitlines() == [
        "Proofs due: 5. No differences in compared fields: 1. Differences found: 2. Proofs not received: 1. "
        "Approved specs missing: 1.",
        f"See {out.as_posix()}.",
    ]
    with out.open(encoding="utf-8-sig", newline="") as file:
        header, *rows = csv.reader(file)
    assert header == ["SKU", "Revision", "Supplier", "Artwork File", "Approved Spec ID", "Due Date", "Status"]
    assert rows == [
        ["0007", "R03", "Draft Group 1", "0007_R03.pdf", "S-007-3", "2026-01-09", "No differences in compared fields"],
        ["0007", "R04", "Démo Pack", "0007_R04.pdf", "S-007-4", "2026-01-10", "Differences found"],
        ["0008", "R03", "Draft Group 2", "0008_R03.pdf", "S-008-3", "2026-01-11", "Proof not received"],
        ["0009", "R02", "Draft Group 3", "0009_R02.pdf", "", "2026-01-12", "Approved specs missing"],
        ["0010", "R05", "Draft Group 4", "0010_R05.pdf", "S-010-5", "", "Differences found"],
    ]


def test_missing_proof_status_uses_the_approved_spec_id_but_never_its_artwork_file(tmp_path):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision\n001,R03\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\n",
        HEADER + ",Approved Spec ID,Artwork File\n001,01,Iron,5,mg,20,60,S-001,approved_master.pdf\n",
        "--scope", str(scope), "--proof-status",
    ) == 1
    report = tmp_path / "out" / "proof-status.csv"
    assert report.read_text(encoding="utf-8-sig").splitlines() == [
        "SKU,Revision,Approved Spec ID,Status", "001,R03,S-001,Proof not received",
    ]


@pytest.mark.parametrize("output_format", ["csv", "markdown"])
def test_clean_proof_status_omits_empty_columns(tmp_path, output_format):
    scope = tmp_path / "list.csv"
    scope.write_text("SKU,Revision,Supplier,Artwork File,Due Date\n001,R03,,,\n", encoding="utf-8")
    proof = HEADER + ",Artwork Rev\n001,01,Folate,400.00,mcg DFE,100%,60,R03\n"
    options = ["--scope", str(scope), "--proof-status", "--format", output_format]
    if output_format == "markdown":
        register = tmp_path / "received.csv"
        register.write_text("SKU,Revision\n001,R03\n", encoding="utf-8")
        proof = HEADER + "\n001,01,Folate,400.00,mcg DFE,100%,60\n"
        options.extend(["--artwork-register", str(register)])
    assert check_specs(
        tmp_path,
        proof,
        HEADER + "\n001,01,Folate,400,MCG DFE,100,60\n",
        *options,
    ) == 0
    out = tmp_path / "out"
    if output_format == "csv":
        report = out / "proof-status.csv"
        assert report.read_text(encoding="utf-8-sig").splitlines() == [
            "SKU,Revision,Status", "001,R03,No differences in compared fields",
        ]
    else:
        report = out / "proof-status.md"
        context, table = report.read_text(encoding="utf-8").split("| SKU |", 1)
        assert all(source in context for source in ("proof.csv", "approved.csv", "list.csv", "received.csv"))
        assert "Supplement Label Check " in context
        assert "per serving" in context and "capsules per bottle" in context and "numeric %DV" in context
        assert "YYYY-MM-DD" in context
        assert table.splitlines()[0] == " Revision | Status |"
        assert "| 001 | R03 | No differences in compared fields |" in table
    assert list(out.iterdir()) == [report]


def test_proof_status_rejects_invalid_dates_without_changing_the_difference_report(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision,Due Date\n\n001,R03,2026-02-29\n", encoding="utf-8")
    proof = HEADER + ",Artwork Rev\n001,01,Iron,5,mg,20,60,R03\n"
    approved = HEADER + "\n001,01,Iron,5,mg,20,60\n"
    assert check_specs(tmp_path, proof, approved, "--scope", str(scope), "--proof-status") == 2
    error = capsys.readouterr().err
    assert "due.csv, line 3, column 'Due Date'" in error and "YYYY-MM-DD" in error
    assert not (tmp_path / "out").exists()

    assert check_specs(tmp_path, proof, approved, "--scope", str(scope)) == 0
    assert read_differences(tmp_path) == []


@pytest.mark.parametrize("extra_value", ["", "unexpected note"])
def test_weekly_handoff_checks_unnamed_trailing_columns(tmp_path, capsys, extra_value):
    scope = tmp_path / "due.csv"
    scope.write_bytes(
        ("SKU,Artwork Rev,Due Date,,\r\n" f"001,R03,2026-12-10,,{extra_value}\r\n").encode("utf-8-sig")
    )
    proof = "\ufeff" + HEADER + ",Artwork Rev,\r\n001,01,Iron,18,mg,100,60,R03,\r\n"
    approved = "\ufeff" + HEADER + ",\r\n001,01,Iron,24,mg,133,60,\r\n"
    result = check_specs(tmp_path, proof, approved, "--scope", str(scope), "--weekly-handoff")

    if extra_value:
        assert result == 2
        error = capsys.readouterr().err
        assert "due.csv, line 2, column '5'" in error
        assert "Add a header or clear this cell" in error
        assert not (tmp_path / "out").exists()
    else:
        assert result == 1
        status = (tmp_path / "out" / "proof-status.csv").read_text(encoding="utf-8-sig")
        assert "001,R03,2026-12-10,Differences found" in status
        difference, = read_differences(tmp_path)
        assert (difference["Proof"], difference["Approved"]) == ("18 mg (100% DV)", "24 mg (133% DV)")


@pytest.mark.parametrize(("scope_header", "expected_file", "missing"), [
    ("Item No.,Artwork Revision", "due.csv", "SKU"),
    ("SKU,Artwork Revision", "proof.csv", "SKU, Ingredient ID, Amount per Serving, Unit, Net Contents (capsules)"),
])
def test_compare_specs_lists_expected_headers_for_raw_exports(tmp_path, capsys, scope_header, expected_file, missing):
    scope = tmp_path / "due.csv"
    scope.write_text(scope_header + "\n001,R03\n", encoding="utf-8-sig")
    proof = "Item No.,Component Code,Declared / Serving,UoM,Pack Count,Artwork Revision\n001,01,18,mg,60,R03\n"
    approved = HEADER + "\n001,01,Iron,24,mg,133,60\n"

    assert check_specs(tmp_path, proof, approved, "--scope", str(scope), "--weekly-handoff") == 2
    error = capsys.readouterr().err
    assert f"{expected_file}, line 1" in error
    assert f"Missing required headings {missing}." in error
    assert "prepare-specs" in error


def test_proof_status_requires_scope(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        check_specs(tmp_path, HEADER + "\n", HEADER + "\n", "--proof-status")
    assert error.value.code == 2
    assert "--proof-status requires --scope" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_check_dv_adds_only_numeric_percentage_changes_without_scope(tmp_path):
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev\nA,01,Iron,5,mg,260%,60,R03\n"
        "A,02,Zinc,10,mg,100.0%,60,R03\n"
        "A,03,Boron,3,mg,†,60,R03\n",
        HEADER + '\nA,01,Iron,5,mg,250,60\n'
        "A,02,Zinc,10,mg,100,60\n"
        "A,03,Boron,3,mg,30,60\n",
        "--check-dv",
    ) == 1
    rows = read_differences(tmp_path)
    assert [(row["Ingredient ID"], row["Check"], row["Proof Value"], row["Approved Value"]) for row in rows] == [
        ("01", "%DV", "260", "250"),
    ]


def test_serving_size_compares_once_per_proof_with_source_rows(tmp_path):
    assert check_specs(
        tmp_path,
        "\ufeff" + HEADER + ",Artwork Rev, Serving   Size (CAPSULES) \n"
        "004226,CA-01,Calcium,250,mg,19,90,R04,\n"
        "\n004226,FO-01,Folate,400,mcg DFE,100,,R04,1.0\n",
        HEADER + ",Serving Size (capsules)\n"
        "004226,CA-01,Calcium,250,mg,19,90,2\n"
        "004226,FO-01,Folate,400,mcg DFE,100,,2.00\n",
    ) == 1
    row, = read_differences(tmp_path)
    assert (row["SKU"], row["Revision"], row["Check"], row["Problem"]) == (
        "004226", "R04", "Capsules per Serving", "Serving size differs",
    )
    assert (row["Proof Value"], row["Proof Unit"], row["Proof Row"]) == ("1", "capsules", "4")
    assert (row["Approved Value"], row["Approved Unit"], row["Approved Row"]) == ("2", "capsules", "2")
    # With 90 capsules in both bottles, the declared counts give 90 and 45 servings.
    assert 90 // int(row["Proof Value"]) - 90 // int(row["Approved Value"]) == 45


@pytest.mark.parametrize(("proof_size", "approved_size", "problem"), [
    (None, "2", "Proof serving size is blank"),
    ("2", None, "Approved serving size is blank"),
    ("", "", "Both serving sizes are blank"),
    ("2.0", "2", None),
])
def test_serving_size_reports_missing_values_when_column_is_used(tmp_path, proof_size, approved_size, problem):
    def export(header, row, serving_size):
        if serving_size is None:
            return f"{header}\n{row}\n"
        return f"{header},Serving Size (capsules)\n{row},{serving_size}\n"

    assert check_specs(
        tmp_path,
        export(HEADER + ",Artwork Rev", "001,01,Iron,5,mg,20,60,R03", proof_size),
        export(HEADER, "001,01,Iron,5,mg,20,60", approved_size),
    ) == int(problem is not None)
    assert [row["Problem"] for row in read_differences(tmp_path)] == ([problem] if problem else [])


@pytest.mark.parametrize(("second_size", "hint"), [
    ("0", "positive whole count"),
    ("1.5", "positive whole count"),
    ("two", "Use a decimal point"),
    ("3", "against line 2"),
])
def test_serving_size_rejects_invalid_or_conflicting_values(tmp_path, capsys, second_size, hint):
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev,Serving Size (capsules)\n"
        "001,01,Iron,5,mg,20,60,R03,2\n"
        f"001,02,Zinc,10,mg,100,,R03,{second_size}\n",
        HEADER + "\n001,01,Iron,5,mg,20,60\n",
    ) == 2
    error = capsys.readouterr().err
    assert "proof.csv, line 3, column 'Serving Size (capsules)'" in error
    assert hint in error
    assert not (tmp_path / "out").exists()


def test_weekly_handoff_writes_only_two_markdown_tables_with_context(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision,Due Date\n001,R03,12/11/2026\n", encoding="utf-8")
    assert check_specs(
        tmp_path,
        HEADER + ",Artwork Rev,Serving Size (capsules)\n001,01,Iron,5,mg,20,60,R03,1\n",
        HEADER + ",Serving Size (capsules)\n001,01,Iron,5,mg,20,60,2\n",
        "--scope", str(scope), "--weekly-handoff", "--format", "markdown",
    ) == 1
    out = tmp_path / "out"
    status = out / "proof-status.md"
    detail = out / "spec-differences.md"
    assert capsys.readouterr().out.replace("\\", "/").splitlines() == [
        "Proofs due: 1. No differences in compared fields: 0. Differences found: 1. Proofs not received: 0. "
        "Approved specs missing: 0.",
        f"See {status.as_posix()} and {detail.as_posix()}.",
    ]
    assert set(out.iterdir()) == {status, detail}
    for file in (status, detail):
        context, table = file.read_text(encoding="utf-8").split("| SKU |", 1)
        assert all(context.count(name) == 1 for name in ("proof.csv", "approved.csv", "due.csv"))
        assert "Supplement Label Check" in context and "capsules per serving" in context
        assert "Supplier" not in table
    assert "| 001 | R03 | 2026-12-11 | Differences found |" in status.read_text(encoding="utf-8")
    detail_text = detail.read_text(encoding="utf-8")
    assert "Proof and approved values are in capsules." in detail_text
    assert "| 001 | R03 | Capsules per Serving | Serving size differs | 1 | 2 |" in detail_text


def test_weekly_handoff_requires_scope(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        check_specs(tmp_path, HEADER + "\n", HEADER + "\n", "--weekly-handoff")
    assert error.value.code == 2
    assert "--weekly-handoff requires --scope" in capsys.readouterr().err


def test_weekly_handoff_clean_run_and_output_conflict(tmp_path, capsys):
    scope = tmp_path / "due.csv"
    scope.write_text("SKU,Revision\n001,R03\n", encoding="utf-8")
    output = tmp_path / "out"
    output.mkdir()
    detail = output / "spec-differences.csv"
    detail.write_bytes(b"prior handoff")
    proof = HEADER + ",Artwork Rev,Serving Size (capsules)\n001,01,Iron,5,mg,20,60,R03,2\n"
    approved = HEADER + ",Serving Size (capsules)\n001,01,Iron,5,mg,20,60,2\n"
    flags = ("--scope", str(scope), "--weekly-handoff")
    assert check_specs(tmp_path, proof, approved, *flags) == 2
    assert "output already exists" in capsys.readouterr().err
    assert list(output.iterdir()) == [detail]
    assert detail.read_bytes() == b"prior handoff"

    detail.unlink()
    assert check_specs(tmp_path, proof, approved, *flags) == 0
    assert detail.read_text(encoding="utf-8-sig").splitlines() == ["SKU,Revision,Item,Problem,Proof,Approved"]
    status = output / "proof-status.csv"
    assert status.read_text(encoding="utf-8-sig").splitlines()[-1] == "001,R03,No differences in compared fields"

from datetime import date
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import Workbook
from pypdf import PdfReader
import pytest

from supplement_label_check.cli import main


def test_xlsx_checks_named_release_worksheet_and_identifies_it_in_reports(tmp_path, capsys):
    path = Path(__file__).resolve().parents[1] / "examples" / "inputs" / "us-release-workbook.xlsx"
    args = ["us", str(path), "--review-id", "US-R07", "--details"]
    assert main([*args, "--output-dir", str(tmp_path / "default")]) == 0
    assert "Serving size and directions conflicts" not in capsys.readouterr().out

    output = tmp_path / "release"
    assert main([*args, "--worksheet", "US Release", "--output-dir", str(output)]) == 0
    terminal = capsys.readouterr().out
    assert "Serving size and directions conflicts: 1." in terminal
    assert "Directions: Adults take 3 capsules with a meal." in terminal
    provenance = "Artwork worksheet used was 'US Release'."
    assert provenance in terminal
    assert provenance in (output / "report.md").read_text(encoding="utf-8")
    assert provenance in PdfReader(output / "report.pdf").pages[0].extract_text()


def artwork_workbook():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Current Artwork"
    for row in (
        ("  PANEL-Title ", " Copy_Text ", "Revision Date"),
        ("Front Panel", "Citrus softgels", date(2025, 10, 8)),
        ("Front Panel", "Dietary Supplement", None),
        ("Front Panel", "60 Softgels", None),
        ("Supplement Facts", "Serving Size: 1 Softgel\r\nServings Per Container 60", None),
        ("Supplement Facts", "Amount Per Serving", "=1+1"),
        ("Directions", "Take 2 softgels daily.", None),
    ):
        sheet.append(row)
    workbook.create_sheet("Archived Notes").append(("Not the check sheet",))
    return workbook


def test_xlsx_uncached_formula_in_label_copy_reports_cell(tmp_path, capsys):
    workbook = artwork_workbook()
    workbook.active["B7"] = '="Take "&D7&" softgels daily."'
    workbook.active["D7"] = 2
    path = tmp_path / "linked-directions.xlsx"
    workbook.save(path)
    output = tmp_path / "reports"

    exit_code = main(["us", str(path), "--output-dir", str(output)])
    result = capsys.readouterr()

    assert exit_code == 2, result.out
    assert "row 7, column 2 (' Copy_Text '):" in result.err
    assert "Paste the displayed value as text." in result.err
    assert not output.exists()


def test_xlsx_merged_panel_reports_blank_panel_cell(tmp_path, capsys):
    workbook = artwork_workbook()
    workbook.active.merge_cells("A2:A4")
    path = tmp_path / "merged-panels.xlsx"
    workbook.save(path)

    exit_code = main(["us", str(path), "--output-dir", str(tmp_path / "reports")])
    result = capsys.readouterr()

    assert exit_code == 2
    assert "row 3, column 1 ('  PANEL-Title '):" in result.err
    assert "Fill in the panel name for this row." in result.err
    assert "Unmerge the cells first if needed." in result.err


def test_xlsx_date_in_label_copy_reports_cell(tmp_path, capsys):
    workbook = artwork_workbook()
    workbook.active["B3"] = date(2025, 10, 8)
    path = tmp_path / "autoconverted-copy.xlsx"
    workbook.save(path)

    exit_code = main(["us", str(path), "--output-dir", str(tmp_path / "reports")])
    result = capsys.readouterr()

    assert exit_code == 2
    assert "row 3, column 2 (' Copy_Text '):" in result.err
    assert "Format the cell as Text and re-enter the label copy." in result.err


def save_formula_result(workbook, path, *, result, cell_type, sheet_number=1, cell="B7"):
    uncached = path.with_name("uncached.xlsx")
    workbook.save(uncached)
    # openpyxl writes formulas without cached results. Add the result Excel would save.
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(uncached) as source, ZipFile(path, "w") as target:
        for member in source.namelist():
            data = source.read(member)
            if member == f"xl/worksheets/sheet{sheet_number}.xml":
                sheet = ElementTree.fromstring(data)
                formula_cell = sheet.find(f".//{namespace}c[@r='{cell}']")
                formula_cell.set("t", cell_type)
                formula_cell.find(f"{namespace}v").text = result
                data = ElementTree.tostring(sheet, encoding="utf-8")
            target.writestr(member, data)


def test_named_worksheet_uses_its_own_cached_copy_and_exact_columns(tmp_path, capsys):
    workbook = Workbook()
    archive = workbook.active
    archive.title = "Quebec Release"
    release = workbook.create_sheet("Québec Release")
    for sheet in (archive, release):
        sheet.append(("Panel Name", "text", "panel", "Artwork Text"))
    archive.append(("Back Panel", "Directions: Adults take 99 capsules.", "Supplement Facts", None))
    copy = "Serving Size: 2 Capsules\r\nSample Café\r\nDirections: Adults take 3 capsules with a meal."
    formula = '="' + '"&CHAR(10)&"'.join(copy.splitlines()) + '"'
    release.append(("Back Panel", formula, "Supplement Facts", None))
    path = tmp_path / "regional.XLSX"
    save_formula_result(workbook, path, result=copy, cell_type="str", sheet_number=2, cell="B2")
    output = tmp_path / "release"

    assert main(["us", str(path), "--worksheet", "Québec Release", "--output-dir", str(output), "--details"]) == 0
    terminal = capsys.readouterr().out
    assert "Artwork worksheet used was 'Québec Release'." in terminal
    assert "Serving size and directions conflicts: 1." in terminal

    report = (output / "report.md").read_text(encoding="utf-8")
    assert "Artwork columns used were 'panel' for panel and 'text' for text." in report
    assert "Directions: Adults take 3 capsules with a meal." in report
    assert "99 capsules" not in report


def test_named_worksheet_rejects_close_title_without_writing_reports(tmp_path, capsys):
    workbook = Workbook()
    workbook.active.title = "Québec Release"
    workbook.active.append(("panel", "text"))
    workbook.active.append(("Front Panel", "60 capsules"))
    path = tmp_path / "release.xlsx"
    workbook.save(path)
    output = tmp_path / "reports"

    assert main(["ca", str(path), "--worksheet", "québec release", "--output-dir", str(output)]) == 2
    error = capsys.readouterr().err
    assert "worksheet 'québec release' not found. Available worksheets: 'Québec Release'." in error
    assert not output.exists()


@pytest.mark.parametrize("extension", ["csv", "txt"])
def test_worksheet_requires_xlsx_input(tmp_path, capsys, extension):
    path = tmp_path / f"copy.{extension}"
    path.write_text("panel,text\nFront Panel,60 capsules\n", encoding="utf-8")
    output = tmp_path / "reports"

    assert main(["ca", str(path), "--worksheet", "Release", "--output-dir", str(output)]) == 2
    assert "--worksheet requires an XLSX artwork export." in capsys.readouterr().err
    assert not output.exists()


def test_xlsx_reads_cached_text_and_ignores_formula_metadata(tmp_path, capsys):
    workbook = artwork_workbook()
    workbook.active["B7"] = '="Take "&D7&" softgels daily."'
    workbook.active["D7"] = 2
    path = tmp_path / "cached.xlsx"
    save_formula_result(workbook, path, result="Take 2 softgels daily.", cell_type="str")

    output = tmp_path / "reports"
    exit_code = main(["us", str(path), "--output-dir", str(output), "--details"])
    result = capsys.readouterr()

    assert exit_code == 0, result.err
    assert "Serving size and directions conflicts: 1." in result.out
    assert "Take 2 softgels daily." in result.out
    assert (output / "report.pdf").is_file()


def test_xlsx_formula_error_in_label_copy_reports_cell(tmp_path, capsys):
    workbook = artwork_workbook()
    workbook.active["B7"] = "=#REF!"
    path = tmp_path / "broken-link.xlsx"
    save_formula_result(workbook, path, result="#REF!", cell_type="e")
    output = tmp_path / "reports"

    exit_code = main(["us", str(path), "--output-dir", str(output)])
    result = capsys.readouterr()

    assert exit_code == 2, result.out
    assert "row 7, column 2 (' Copy_Text '):" in result.err
    assert "#REF!" in result.err
    assert "Fix the spreadsheet error and paste the displayed value as text." in result.err
    assert not output.exists()

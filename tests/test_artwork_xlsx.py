from datetime import date
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import Workbook

from supplement_label_check.cli import main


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


def save_formula_result(workbook, path, *, result, cell_type):
    uncached = path.with_name("uncached.xlsx")
    workbook.save(uncached)
    # openpyxl writes formulas without cached results. Add the result Excel would save.
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(uncached) as source, ZipFile(path, "w") as target:
        for member in source.namelist():
            data = source.read(member)
            if member == "xl/worksheets/sheet1.xml":
                sheet = ElementTree.fromstring(data)
                formula_cell = sheet.find(f".//{namespace}c[@r='B7']")
                formula_cell.set("t", cell_type)
                formula_cell.find(f"{namespace}v").text = result
                data = ElementTree.tostring(sheet, encoding="utf-8")
            target.writestr(member, data)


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

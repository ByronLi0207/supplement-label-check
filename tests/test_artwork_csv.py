import pytest

from supplement_label_check.cli import main


def test_accepts_utf16_artwork_with_wrapped_and_escaped_fields(tmp_path, capsys):
    label = tmp_path / "bilingual-proof.csv"
    label.write_bytes((
        '" PANEL_Title "," COPY-text ","Content status"\r\n'
        '"Front","Cr\u00e8me de citron ""Original""",Draft\r\n'
        '"Front","Dietary Supplement",Draft\r\n'
        '"Front","30 Softgels",Draft\r\n'
        '\r\n'
        '"Supplement Facts","Serving Size: 1 Softgel\r\nServings Per Container: 30",Approved\r\n'
        '"Supplement Facts","Amount Per Serving  % Daily Value",Approved\r\n'
        '"Directions","Take 2 softgels daily.",Draft\r\n'
    ).encode("utf-16"))

    result = main(["us", str(label), "--output-dir", str(tmp_path / "reports"), "--details"])

    assert result == 0
    output = capsys.readouterr().out
    assert "Serving size and directions conflicts: 1." in output
    assert "Artwork columns used were ' PANEL_Title ' for panel and ' COPY-text ' for text." in output
    assert "Serving size (line 6):\nServing Size: 1 Softgel\n" in output
    assert "Directions (lines 9-10):\nDirections\nTake 2 softgels daily.\n" in output


def test_csv_missing_panel_reports_physical_row_after_wrapped_field(tmp_path, capsys):
    label = tmp_path / "lost-panel-after-wrap.csv"
    label.write_bytes(
        b'Panel Name,Artwork Text\r\n'
        b'Supplement Facts,"Serving Size: 1 Softgel\r\nServings Per Container: 30"\r\n'
        b',Take 2 softgels daily.\r\n'
    )

    result = main(["us", str(label), "--output-dir", str(tmp_path / "reports")])

    assert result == 2
    error = capsys.readouterr().err
    assert "row 4, column 1 ('Panel Name')" in error
    assert "Fill in the panel name for this row." in error


def test_csv_invalid_closing_quote_reports_record_start_and_how_to_fix_it(tmp_path, capsys):
    label = tmp_path / "damaged-quote.csv"
    label.write_bytes(
        b'Panel Name,Artwork Text\r\n'
        b'Supplement Facts,"Serving Size: 1 Softgel\r\nServings Per Container: 30"\r\n'
        b'Directions,"Take 2 softgels daily." FINAL\r\n'
    )

    result = main(["us", str(label), "--output-dir", str(tmp_path / "reports")])

    assert result == 2
    error = capsys.readouterr().err
    assert "row 4, character column 1" in error
    assert "double quotes" in error


@pytest.mark.parametrize(("fixture", "serving", "directions", "metadata", "summary"), [
    pytest.param("decimal", "1.5 tablets", "Take 1,25 tablets daily.", False,
                 "Serving size and directions conflicts: 1.", id="decimal"),
    pytest.param("decimal-with-status", "1.5 tablets", "Take 1,25 tablets daily.", True,
                 "Serving size and directions conflicts: 1.", id="decimal-with-status"),
    pytest.param("schedule", "1 Softgel", "Take 2 softgels daily, 1 in the morning and 1 in the evening.", False,
                 "Serving size and directions not compared. Directions give a divided daily total.", id="schedule"),
])
def test_csv_rejects_unquoted_commas_that_truncate_directions(
    tmp_path, capsys, fixture, serving, directions, metadata, summary,
):
    label = tmp_path / f"unquoted-{fixture}.csv"
    report_dir = tmp_path / "reports"
    header_suffix, row_suffix = (",Status", ",") if metadata else ("", "")
    preamble = f"Panel Name,Artwork Text{header_suffix}\nSupplement Facts,Serving Size: {serving}{row_suffix}\n"
    label.write_text(f"{preamble}Directions,{directions}{row_suffix}\n", encoding="utf-8")

    result = main(["us", str(label), "--output-dir", str(report_dir)])

    assert result == 2
    assert not report_dir.exists()
    error = capsys.readouterr().err
    column = 4 if metadata else 3
    assert f"row 3, column {column}" in error
    assert "Quote values containing commas." in error

    corrected = tmp_path / f"quoted-{fixture}.csv"
    corrected.write_text(f'{preamble}Directions,"{directions}"{row_suffix}\n', encoding="utf-8")
    assert main(["us", str(corrected), "--output-dir", str(report_dir)]) == 0
    assert summary in capsys.readouterr().out


def test_csv_unsupported_encoding_reports_first_invalid_character(tmp_path, capsys):
    label = tmp_path / "windows-1252.csv"
    label.write_bytes((
        'Panel Name,Artwork Text\r\n'
        'Supplement Facts,"Serving Size: 1 Softgel\r\nServings Per Container: 30"\r\n'
        'Front Panel,Cr\u00e8me \u2013 Lemon\r\n'
    ).encode("cp1252"))

    result = main(["us", str(label), "--output-dir", str(tmp_path / "reports")])

    assert result == 2
    error = capsys.readouterr().err
    assert "row 4, character column 15" in error
    assert "Save as UTF-8 or UTF-16 with a BOM." in error


def test_csv_supplement_facts_panel_name_preserves_the_facts_section(tmp_path):
    label = tmp_path / "titled-facts-panel.csv"
    label.write_text(
        "Panel Name,Artwork Text,Field ID\n"
        "Front Panel,Dietary Supplement,title\n"
        "Front Panel,30 Tablets,net-count\n"
        "Supplement Facts Panel,Serving Size: 1 Tablet,serving\n"
        "Supplement Facts Panel,Amount Per Serving  % Daily Value,heading\n"
        "Supplement Facts Panel,Iron 18 mg 100%,active\n"
        "Directions,Take 2 tablets daily.,usage\n",
        encoding="utf-8",
    )
    report_dir = tmp_path / "reports"

    result = main(["us", str(label), "--output-dir", str(report_dir)])

    assert result == 0
    report = (report_dir / "report.md").read_text(encoding="utf-8")
    assert "### US-SERVING-SIZE | Serving size\n\n**Cue found**" in report
    assert "### US-AMOUNT-HEADING | Per-serving amount heading\n\n**Cue found**" in report
    assert "### US-IRON-WARNING | Iron warning for applicable products\n\n**Cue not found**" in report

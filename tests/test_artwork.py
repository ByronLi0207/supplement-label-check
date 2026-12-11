from pathlib import Path

import pytest

from supplement_label_check.cli import main


def check_csv(tmp_path: Path, contents: str):
    label = tmp_path / "artwork.csv"
    label.write_bytes(contents.encode("utf-8"))
    output = tmp_path / "reports"
    return main(["us", str(label), "--output-dir", str(output)])


def test_artwork_skips_blank_rows_before_the_header(tmp_path, capsys):
    result = check_csv(tmp_path, '\r\n, ,\r\n" PANEL "," TEXT ",Revision\r\nFront,60 Tablets,2\r\n')

    captured = capsys.readouterr()
    assert result == 0, captured.err
    assert "Artwork columns used were ' PANEL ' for panel and ' TEXT ' for text." in captured.out


def test_artwork_normalizes_nonbreaking_spaces_in_headers(tmp_path, capsys):
    result = check_csv(
        tmp_path, '"Panel\u00a0Name","Artwork\u202fText",Revision\r\nFront,60 Tablets,2\r\n',
    )

    captured = capsys.readouterr()
    assert result == 0, captured.err
    assert r"Artwork columns used were 'Panel\xa0Name' for panel and 'Artwork\u202fText' for text." in captured.out


@pytest.mark.parametrize(
    ("headings", "columns"),
    [
        ("Panel Name,Artwork Text,Copy", "2 ('Artwork Text') and 3 ('Copy')"),
        ("panel,text,text", "2 ('text') and 3 ('text')"),
    ],
)
def test_artwork_ambiguous_headers_identify_source_columns(tmp_path, capsys, headings, columns):
    result = check_csv(tmp_path, f"{headings}\r\nDirections,Take 2 tablets daily.,Take 1 tablet daily.\r\n")

    error = capsys.readouterr().err
    assert result == 2
    assert f"row 1, columns {columns}: ambiguous headers for 'text'." in error
    assert "Rename the intended column to 'text' and give the other columns different headings." in error
    assert not (tmp_path / "reports").exists()


def test_artwork_reports_a_truncated_text_column(tmp_path, capsys):
    result = check_csv(tmp_path, "panel,Revision,text\r\nFront,1,60 Tablets\r\nDirections,2\r\n")

    error = capsys.readouterr().err
    assert result == 2
    assert "row 3, column 3 ('text'): missing artwork text field." in error
    assert "Add the text or an empty field to keep the columns aligned." in error


def test_artwork_reports_a_control_character_in_its_source_cell(tmp_path, capsys):
    result = check_csv(tmp_path, "panel,text\r\nFront,60 Tablets\r\nDirections,Take\x0b2 tablets daily.\r\n")

    error = capsys.readouterr().err
    assert result == 2
    assert "row 3, column 2 ('text'): unexpected control character U+000B." in error
    assert "Remove it from the cell and save the export again." in error

from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree

import pytest
from pypdf import PdfWriter
from pypdf.generic import FloatObject, NameObject


DEMO = Path(__file__).resolve().parents[1] / "examples" / "run_demo.py"
ALL_CASES = ("--include-bilingual", "--include-ambiguous")


def run_demo(destination, *flags):
    return subprocess.run(
        [sys.executable, str(DEMO), "--output-dir", str(destination), *flags],
        capture_output=True, text=True,
    )


def test_demo_requires_permission_to_replace_any_existing_report(tmp_path):
    existing = tmp_path / "us-gaps.pdf"
    existing.write_bytes(b"keep this report")

    run = run_demo(tmp_path)

    assert run.returncode != 0
    assert "--overwrite" in run.stderr
    assert existing.read_bytes() == b"keep this report"
    assert list(tmp_path.iterdir()) == [existing]


def test_demo_can_explicitly_regenerate_existing_reports(tmp_path):
    assert run_demo(tmp_path).returncode == 0
    existing = tmp_path / "ca-complete.md"
    existing.write_text("previous report", encoding="utf-8")

    run = run_demo(tmp_path, "--overwrite")

    assert run.returncode == 0, run.stderr
    assert existing.read_text(encoding="utf-8").startswith("# Supplement label gap report")
    assert len(list(tmp_path.glob("*.md"))) == len(list(tmp_path.glob("*.pdf"))) == 4


@pytest.mark.parametrize(("flags", "extras"), [
    (("--include-bilingual",), ("ca-bilingual",)),
    (("--include-ambiguous",), ("us-ambiguous",)),
    (ALL_CASES, ("ca-bilingual", "us-ambiguous")),
])
def test_demo_can_include_either_or_both_optional_pairs(tmp_path, flags, extras):
    run = run_demo(tmp_path, *flags)

    assert run.returncode == 0, run.stderr
    size = 4 + len(extras)
    assert f"Wrote {size} report pairs" in run.stdout
    assert len(list(tmp_path.iterdir())) == 2 * size
    for name in extras:
        assert (tmp_path / f"{name}.md").is_file()
        assert (tmp_path / f"{name}.pdf").read_bytes().startswith(b"%PDF-")


def test_ambiguous_fixture_cites_the_conflicting_serving_size(tmp_path):
    run = run_demo(tmp_path, "--include-ambiguous")
    assert run.returncode == 0, run.stderr

    report = (tmp_path / "us-ambiguous.md").read_text(encoding="utf-8")
    serving = report.split("### US-SERVING-SIZE | Serving size", 1)[1].split("\n### ", 1)[0]
    assert "Ambiguous cues: 1 | Routine checks: 11" in report
    assert "**Manual review**" in serving
    assert "Evidence for manual review at line 6" in serving
    assert "21 CFR 101.36(b)(1)(i)" in serving


@pytest.mark.parametrize("suffix", ["md", "pdf"])
@pytest.mark.parametrize("name", ["ca-bilingual", "us-ambiguous"])
def test_demo_check_detects_a_changed_optional_report(tmp_path, suffix, name):
    copy = tmp_path / "examples"
    shutil.copytree(DEMO.parent, copy)
    reports = copy / "reports"
    generated = run_demo(reports, *ALL_CASES, "--overwrite")
    assert generated.returncode == 0, generated.stderr

    filename = f"{name}.{suffix}"
    shutil.copyfile(reports / f"us-gaps.{suffix}", reports / filename)
    run = subprocess.run(
        [sys.executable, str(copy / DEMO.name), "--check"], capture_output=True, text=True,
    )

    assert run.returncode == 1
    assert f"Regenerate {filename}" in run.stderr


@pytest.mark.parametrize(("change", "error"), [
    ("rectangle", "Its PDF text, links or link rectangles changed."),
    ("destination", "PDF index links do not land on their named findings."),
])
def test_demo_check_detects_changed_pdf_navigation(tmp_path, change, error):
    copy = tmp_path / "examples"
    shutil.copytree(DEMO.parent, copy)
    reports = copy / "reports"
    generated = run_demo(reports, *ALL_CASES, "--overwrite")
    assert generated.returncode == 0, generated.stderr

    source = reports / "ca-complete.pdf"
    writer = PdfWriter(clone_from=source)
    details = [ref.get_object() for ref in writer.pages[0]["/Annots"] if "/Dest" in ref.get_object()]
    first, second = details[:2]
    if change == "rectangle":
        first["/Rect"][2] = FloatObject(first["/Rect"][2] - 1)
    else:
        first[NameObject("/Dest")] = second["/Dest"]
    with source.open("wb") as output:
        writer.write(output)

    run = subprocess.run(
        [sys.executable, str(copy / DEMO.name), "--check"], capture_output=True, text=True,
    )

    assert run.returncode == 1
    assert f"Regenerate ca-complete.pdf. {error}" in run.stderr


def test_demo_check_detects_preview_stale_for_a_pdf_byte_change(tmp_path):
    copy = tmp_path / "examples"
    shutil.copytree(DEMO.parent, copy)
    source = copy / "reports" / "us-gaps.pdf"
    with source.open("ab") as pdf:
        pdf.write(b"\n% An added PDF comment does not change the extracted text.\n")

    run = subprocess.run(
        [sys.executable, str(copy / DEMO.name), "--check"], capture_output=True, text=True,
    )

    assert run.returncode == 1
    assert "Refresh the US gap preview" in run.stderr


def test_preview_description_includes_gap_and_sourced_line_four_evidence():
    svg = DEMO.parent / "reports" / "us-gaps-preview.svg"
    description = ElementTree.parse(svg).getroot().findtext("{http://www.w3.org/2000/svg}desc") or ""
    text = " ".join(description.split())

    assert "US-SERVING-SIZE | Serving size Cue not found" in text
    assert "US-AMOUNT-HEADING | Per-serving amount heading Cue found" in text
    assert "First cue match at line 4" in text
    assert "21 CFR 101.36" in text

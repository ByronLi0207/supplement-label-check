from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree

import pytest


DEMO = Path(__file__).resolve().parents[1] / "examples" / "run_demo.py"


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


def test_demo_can_include_the_generated_bilingual_label(tmp_path):
    run = run_demo(tmp_path, "--include-bilingual")

    assert run.returncode == 0, run.stderr
    assert "Wrote 5 report pairs" in run.stdout
    assert (tmp_path / "ca-bilingual.md").is_file()
    assert (tmp_path / "ca-bilingual.pdf").read_bytes().startswith(b"%PDF-")
    assert len(list(tmp_path.iterdir())) == 10


@pytest.mark.parametrize("suffix", ["md", "pdf"])
def test_demo_check_detects_a_changed_bilingual_report(tmp_path, suffix):
    copy = tmp_path / "examples"
    shutil.copytree(DEMO.parent, copy)
    reports = copy / "reports"
    generated = run_demo(reports, "--include-bilingual", "--overwrite")
    assert generated.returncode == 0, generated.stderr

    name = f"ca-bilingual.{suffix}"
    shutil.copyfile(reports / f"us-gaps.{suffix}", reports / name)
    run = subprocess.run(
        [sys.executable, str(copy / DEMO.name), "--check"], capture_output=True, text=True,
    )

    assert run.returncode == 1
    assert f"Regenerate {name}" in run.stderr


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

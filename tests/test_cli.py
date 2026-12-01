from io import BytesIO
from pathlib import Path
import runpy
import subprocess
import sys

import pytest
from pypdf import PdfReader

from supplement_label_check import canada, us
from supplement_label_check.reports import Report, markdown_report, pdf_report
from supplement_label_check.rules import Finding, Rule, Source


ROOT = Path(__file__).resolve().parents[1]
BILINGUAL_EXAMPLE = ROOT / "examples" / "bilingual_label.py"


def run_cli(market, label, output):
    return subprocess.run(
        [sys.executable, "-m", "supplement_label_check", market, str(label), "--output-dir", str(output)],
        capture_output=True, text=True,
    )


@pytest.mark.parametrize(("market", "rules"), [("ca", canada.RULES), ("us", us.RULES)])
def test_cli_writes_both_formats_with_an_official_source_for_each_rule(tmp_path, market, rules):
    label = ROOT / "examples" / "inputs" / f"{market}-gaps.txt"
    output = tmp_path / "my reports"

    run = run_cli(market, label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(output / "report.pdf")
    pdf_text = "\n".join(page.extract_text() for page in pdf.pages)
    urls = {
        reference.get_object()["/A"]["/URI"]
        for page in pdf.pages
        for reference in page.get("/Annots", [])
        if "/URI" in reference.get_object().get("/A", {})
    }
    assert "qualified" in markdown.lower() and "qualified" in pdf_text.lower()
    assert "Cue not found" in markdown and "Cue not found" in pdf_text
    for rule in rules:
        assert rule.id in markdown and rule.id in pdf_text
        for source in rule.sources:
            assert source.url in markdown and source.url in urls
            assert source.accessed in markdown and source.accessed in pdf_text


def test_cli_accepts_utf8_bom_and_does_not_echo_label_text(tmp_path):
    label = tmp_path / "input.txt"
    label.write_text("Sensitive draft <b>name</b> & format\nSupplement Facts\n", encoding="utf-8-sig")
    output = tmp_path / "output"

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "Sensitive draft" not in run.stdout + markdown
    assert "First cue match at line 2" in markdown


@pytest.mark.parametrize(
    ("content", "message"),
    [(b"\xff", "UTF-8"), (b" \n\t", "empty"), (b"PDF\x00fake", "plain text")],
)
def test_cli_rejects_invalid_transcripts_without_creating_an_output(tmp_path, content, message):
    label = tmp_path / "input.txt"
    label.write_bytes(content)
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 2
    assert message in run.stderr
    assert not output.exists()


def test_cli_preserves_existing_report_and_avoids_a_mixed_pair(tmp_path):
    label = tmp_path / "draft.txt"
    label.write_text("Supplement Facts\n", encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()
    previous = output / "report.pdf"
    previous.write_bytes(b"previous PDF")

    run = run_cli("us", label, output)

    assert run.returncode == 2
    assert previous.read_bytes() == b"previous PDF"
    assert not (output / "report.md").exists()


def test_cli_checks_a_french_only_canadian_transcript(tmp_path):
    label = tmp_path / "label.txt"
    label.write_text(
        "Produits de d\u00e9monstration\n"
        "Quantit\u00e9 nette : 30 g\u00e9lules\n"
        "Ingr\u00e9dients m\u00e9dicinaux : Vitamine C 100 mg\n",
        encoding="utf-8",
    )
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "### CA-03 | Net amount\n\n**Cue found**" in markdown
    assert "### CA-06 | Medicinal ingredient quantity\n\n**Cue found**" in markdown
    assert "### CA-10 | Required English and French information\n\n**Manual review**" in markdown


def test_cli_rejects_an_oversize_transcript(tmp_path):
    label = tmp_path / "label.txt"
    label.write_bytes(b"a" * (1024 * 1024 + 1))
    output = tmp_path / "output"

    run = run_cli("us", label, output)

    assert run.returncode == 2
    assert "1 MiB" in run.stderr
    assert not output.exists()


@pytest.mark.parametrize(("market", "gap"), [("ca", "CA-02"), ("us", "US-IDENTITY")])
def test_report_links_first_page_gap_index_to_details(tmp_path, market, gap):
    label = ROOT / "examples" / "inputs" / f"{market}-gaps.txt"
    output = tmp_path / "reports"

    run = run_cli(market, label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    index = markdown.split("## Follow-up at a glance", 1)[1].split("## Result guide", 1)[0]
    assert f"](#rule-{gap.lower()})" in index
    assert "Cue not found." in index
    assert f'<a name="rule-{gap.lower()}"></a>' in markdown

    pdf = PdfReader(output / "report.pdf")
    first_page = pdf.pages[0]
    page_text = first_page.extract_text()
    assert gap in page_text.split("Result guide", 1)[0]
    assert any("/Dest" in ref.get_object() for ref in first_page["/Annots"])


def test_report_shows_multiline_evidence_in_both_formats(tmp_path):
    label = tmp_path / "label.txt"
    label.write_text("Medicinal ingredients\nVitamin C 100 mg\n", encoding="utf-8")
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(output / "report.pdf")
    pdf_text = "\n".join(page.extract_text() for page in pdf.pages)
    assert "First cue match at lines 1-2" in markdown and "First cue match at lines 1-2" in pdf_text


@pytest.mark.parametrize(
    ("market", "priority", "manual"),
    [
        ("ca", ("CA-01", "CA-11"), ("CA-10", "CA-19")),
        ("us", ("US-FACTS-EXEMPTIONS",), ("US-BUSINESS", "US-PACKAGE-LAYOUT")),
    ],
)
@pytest.mark.parametrize("fixture", ["complete", "gaps"])
def test_report_prioritizes_applicability_and_links_other_manual_checks(
    tmp_path, market, priority, manual, fixture,
):
    label = ROOT / "examples" / "inputs" / f"{market}-{fixture}.txt"
    output = tmp_path / "reports"

    run = run_cli(market, label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    intro = markdown.split("## Findings", 1)[0]
    applicability = intro.split("## Check applicability first", 1)[1].split("## ", 1)[0]
    if fixture == "gaps":
        assert intro.index("## Check applicability first") < intro.index("## Follow-up at a glance")
    manual_index = intro.split("## Manual check index", 1)[1]
    categories = ("Label and packaging", "Product composition", "Claims and records")
    assert all(category in manual_index for category in categories)
    for rule_id in priority:
        assert f"](#rule-{rule_id.lower()})" in applicability
    for rule_id in manual:
        assert f"](#rule-{rule_id.lower()})" in manual_index

    first_page = PdfReader(output / "report.pdf").pages[0]
    page_text = first_page.extract_text()
    assert "Check applicability first" in page_text and "Manual check index" in page_text
    assert all(category in page_text for category in categories)
    assert all(rule_id in page_text for rule_id in priority + manual)
    assert sum("/Dest" in ref.get_object() for ref in first_page["/Annots"]) >= len(priority + manual)


@pytest.mark.parametrize("space", ["", "\u00a0", "\u202f"])
def test_cli_keeps_wrapped_bilingual_cues_with_their_panel_markers(tmp_path, space):
    label = tmp_path / "label.txt"
    transcript = runpy.run_path(str(BILINGUAL_EXAMPLE))["transcript"]
    label.write_text(transcript(space), encoding="utf-8")
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    ingredient = markdown.split("### CA-06 |", 1)[1].split("### CA-07 |", 1)[0]
    directions = markdown.split("### CA-07 |", 1)[1].split("### CA-08 |", 1)[0]
    assert "First cue match at lines 5-7" in ingredient
    assert "First cue match at lines 9-11" in directions


def test_bilingual_walkthrough_matches_the_committed_report(tmp_path):
    label = tmp_path / "label.txt"
    generator = [sys.executable, str(BILINGUAL_EXAMPLE), str(label)]
    subprocess.run(generator, check=True)
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 0, run.stderr
    committed = ROOT / "examples" / "reports" / "ca-bilingual.md"
    assert (output / "report.md").read_bytes() == committed.read_bytes()
    pdf_text = "\n".join(page.extract_text() for page in PdfReader(output / "report.pdf").pages)
    assert "First cue match at lines 5-7" in pdf_text
    assert "First cue match at lines 9-11" in pdf_text
    original = label.read_bytes()
    assert subprocess.run(generator, capture_output=True).returncode == 2
    assert label.read_bytes() == original


@pytest.mark.parametrize(
    ("status", "label"),
    [("missing", "Partial cue evidence"), ("review", "Evidence for manual review")],
)
def test_report_labels_non_positive_evidence_in_both_formats(status, label):
    source = Source("Example section", "https://example.org", "2026-12-01")
    rule = Rule("US-TEST", "Example cue", "Check the label.", (source,))
    report = Report("United States", "Example scope", (Finding(rule, status, ((2, 4),)),))

    markdown = markdown_report(report)
    pdf = PdfReader(BytesIO(pdf_report(report)))
    pdf_text = "\n".join(page.extract_text() for page in pdf.pages)
    expected = f"{label} at lines 2-4"
    assert expected in markdown and expected in pdf_text
    assert "First cue match" not in markdown and "First cue match" not in pdf_text

import csv
from io import BytesIO
from importlib.metadata import version
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest
from pypdf import PdfReader, mult

from supplement_label_check import canada, us
from supplement_label_check.reports import Report, markdown_report, pdf_report
from supplement_label_check.rules import Finding, Rule, Source


ROOT = Path(__file__).resolve().parents[1]
BILINGUAL_EXAMPLE = ROOT / "examples" / "inputs" / "ca-bilingual.txt"


def run_cli(market, label, output, *options):
    return subprocess.run(
        [sys.executable, "-m", "supplement_label_check", market, str(label), "--output-dir", str(output), *options],
        capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


@pytest.mark.parametrize(("example", "missing", "ambiguous"), [
    ("us-gaps", 4, 0),
    ("us-ambiguous", 0, 1),
])
def test_cli_summarizes_transcript_findings_and_points_to_reports(tmp_path, example, missing, ambiguous):
    label = ROOT / "examples" / "inputs" / f"{example}.txt"
    output = tmp_path / "reports"

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines() == [
        f"Checks with no matching text: {missing}. Checks with ambiguous matches: {ambiguous}.",
        f"See {output / 'report.md'} or {output / 'report.pdf'} for findings and manual checks.",
    ]


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_cli_checks_artwork_export_using_selected_columns(tmp_path, extension):
    label = tmp_path / f"artwork.{extension}"
    output = tmp_path / "reports"
    fields = [
        ("Front Panel", "Iron + Ashwagandha"),
        ("Front Panel", "Dietary Supplement"),
        ("Front Panel", "60 Capsules"),
        ("Supplement Facts", "Serving Size: 2 Capsules\nServings Per Container 30"),
        ("Supplement Facts", "Amount Per Serving     % Daily Value"),
        ("Supplement Facts", "Iron (as ferrous bisglycinate) 18 mg 100%"),
        ("Directions", "Take 3 capsules daily."),
    ]
    irrelevant = ("Back Panel", "Take 2 capsules daily.", "DRAFT")
    if extension == "csv":
        panel, copy = "Panel Name", "Artwork Text"
        with label.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow((panel, copy, "Revision"))
            writer.writerows((area, words, irrelevant[2]) for area, words in fields)
    else:
        from openpyxl import Workbook

        panel, copy = "panel", "text"
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(("Panel Name", "Artwork Text", "Revision", panel, copy))
        fields.insert(3, ("Supplement Facts", "Supplement Facts"))
        for field in fields:
            worksheet.append(irrelevant + field)
        workbook.save(label)

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    columns = f"Artwork columns used were '{panel}' for panel and '{copy}' for text."
    assert columns in run.stdout
    assert "Serving size and directions conflicts: 1." in run.stdout
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf_text = "\n".join(page.extract_text() for page in PdfReader(output / "report.pdf").pages)
    for report in (markdown, pdf_text):
        assert columns in report
        assert "Serving Size: 2 Capsules" in report
        assert "Take 3 capsules daily." in report
        assert "Take 2 capsules daily." not in report


def test_cli_prints_artwork_details_on_a_legacy_console(tmp_path):
    directions = "Adults take ⅓ tablet with dinner."
    (tmp_path / "dose.csv").write_bytes((
        "Panel Name,Artwork Text\r\n"
        "Supplement Facts,Serving Size 2 Tablets\r\n"
        f"Directions,{directions}\r\n"
    ).encode("utf-8-sig"))
    output = "proof-Č"

    run = subprocess.run(
        [sys.executable, "-m", "supplement_label_check", "us", "dose.csv", "--output-dir", output, "--details"],
        cwd=tmp_path, capture_output=True, encoding="cp1252",
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
    )

    assert run.returncode == 0, run.stderr
    assert run.stderr == ""
    assert "Serving size and directions conflicts: 1." in run.stdout
    assert r"proof-\u010c" in run.stdout
    assert r"Adults take \u2153 tablet with dinner." in run.stdout
    markdown = (tmp_path / output / "report.md").read_text(encoding="utf-8")
    pdf = PdfReader(tmp_path / output / "report.pdf")
    assert directions in markdown and directions in pdf.pages[0].extract_text()


@pytest.mark.parametrize("command", ["prepare-specs", "compare-specs"])
def test_spec_commands_report_unicode_output_paths_on_an_ascii_console(tmp_path, command):
    output = "specs-é"
    if command == "prepare-specs":
        source = ROOT / "examples" / "french-formulation"
        options = [
            str(source / "due.csv"), "--column-map", str(source / "column-map.csv"), "--decimal-comma",
        ]
        expected_status, expected_file = 0, "proof.csv"
    else:
        source = ROOT / "examples" / "release-exports"
        options = ["--scope", str(source / "due.csv"), "--weekly-handoff"]
        expected_status, expected_file = 1, "proof-status.csv"
    run = subprocess.run(
        [sys.executable, "-m", "supplement_label_check", command, str(source / "proof.csv"),
         str(source / "approved.csv"), *options, "--output-dir", output],
        cwd=tmp_path, capture_output=True, encoding="ascii",
        env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
    )

    assert run.returncode == expected_status, run.stderr
    assert run.stderr == ""
    assert rf"See specs-\xe9/{expected_file}" in run.stdout
    assert (tmp_path / output / expected_file).is_file()


@pytest.mark.parametrize("caption", ["Supplement Facts", "Supplement Facts-Vitamin D3 Softgels"])
def test_cli_reports_one_manual_check_for_a_supplement_facts_image(tmp_path, caption):
    label = tmp_path / "label.txt"
    label.write_text(
        "Dietary Supplement\n100 Softgels\n"
        f"{caption}\n[Supplement Facts image]\n"
        "Other Ingredients: Gelatin.\nQuestions or Comments? Call 1-844-555-0147\n",
        encoding="utf-8",
    )
    output = tmp_path / "reports"

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    assert "Checks with no matching text: 0. Checks with ambiguous matches: 1." in run.stdout
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf_text = "\n".join(page.extract_text() for page in PdfReader(output / "report.pdf").pages)
    for report in (markdown, pdf_text):
        assert report.count("The Supplement Facts panel is an image. Check it by eye") == 1
        assert "Cue found: 2 | Cue not found: 0 | Manual review: 13" in report
        assert "Ambiguous cues: 1 | Routine checks: 12" in report
        for rule_id in ("US-FACTS-TITLE", "US-SERVING-SIZE", "US-AMOUNT-HEADING"):
            assert rule_id not in report


def test_cli_keeps_text_checks_when_the_facts_panel_is_also_transcribed(tmp_path):
    label = tmp_path / "label.txt"
    label.write_text(
        "[Supplement Facts image]\nSupplement Facts\nServing Size 1 softgel\nAmount Per Serving\n",
        encoding="utf-8",
    )
    output = tmp_path / "reports"

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "### US-SERVING-SIZE | Serving size\n\n**Cue found**" in markdown
    assert "### US-AMOUNT-HEADING | Per-serving amount heading\n\n**Cue found**" in markdown
    assert "The Supplement Facts panel is an image" not in markdown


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
    ("content", "message", "fix"),
    [
        (b" \n\t", "empty", "Add the label text"),
        ("Supplement Facts\r\n\r\nAmount\u00a0".encode("utf-8-sig") + b"\x96",
         "line 3, column 8: invalid UTF-8", "Save the transcript as UTF-8 plain text"),
        ("Supplement Facts\u2028\r\nAmount".encode() + b"\x00 Per Serving",
         "line 3, column 7: unexpected control character U+0000", "Remove it"),
    ],
)
def test_cli_rejects_invalid_transcripts_without_creating_an_output(tmp_path, content, message, fix):
    label = tmp_path / "input.txt"
    label.write_bytes(content)
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 2
    assert str(label) in run.stderr
    assert message in run.stderr
    assert fix in run.stderr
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
    assert str(previous) in run.stderr
    assert "Choose a different output directory" in run.stderr
    assert previous.read_bytes() == b"previous PDF"
    assert not (output / "report.md").exists()


def test_cli_identifies_file_used_as_output_directory(tmp_path):
    label = tmp_path / "draft.txt"
    label.write_text("Supplement Facts\n", encoding="utf-8")
    output = tmp_path / "existing file"
    output.write_bytes(b"previous contents")

    run = run_cli("us", label, output)

    assert run.returncode == 2
    assert str(output) in run.stderr
    assert "Choose a different output directory" in run.stderr
    assert output.read_bytes() == b"previous contents"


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
    assert str(label) in run.stderr
    assert "1 MiB" in run.stderr
    assert "Save only the label text" in run.stderr
    assert not output.exists()


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
@pytest.mark.parametrize(
    "market,lines,rule_heading,evidence",
    [
        ("ca", ["Back panel:", "Medicinal ingredients:", "Vitamin C", "100 mg"],
         "CA-06 | Medicinal ingredient quantity", "First cue match at lines 2-4"),
        ("us", ["Front panel:", "Supplement Facts", "Serving Size 1 capsule", "Amount Per Serving"],
         "US-SERVING-SIZE | Serving size", "First cue match at line 3"),
    ],
)
def test_cli_recognizes_unicode_line_separators(tmp_path, separator, market, lines, rule_heading, evidence):
    label = tmp_path / "label.txt"
    label.write_text(separator.join(lines), encoding="utf-8")
    output = tmp_path / "output"

    run = run_cli(market, label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    finding = markdown.split(f"### {rule_heading}\n", 1)[1].split("\n### ", 1)[0]
    assert "**Cue found**" in finding
    assert evidence in finding


@pytest.mark.parametrize("review_id", [None, "draft_04-A"])
def test_cli_reports_identify_package_ruleset_and_optional_review(tmp_path, review_id):
    label = tmp_path / "label.txt"
    label.write_text("Supplement Facts\n", encoding="utf-8")
    output = tmp_path / "output"
    options = ("--review-id", review_id) if review_id else ()

    run = run_cli("us", label, output, *options)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf_text = PdfReader(output / "report.pdf").pages[0].extract_text()
    version_line = f"Supplement Label Check {version('supplement-label-check')}"
    assert version_line in markdown and version_line in pdf_text
    revision = re.search(r"Ruleset revision \d{4}-\d{2}-\d{2}\.\d+", markdown)
    assert revision and revision[0] in pdf_text
    if review_id:
        assert f"Review ID: `{review_id}`" in markdown
        assert f"Review ID: {review_id}" in pdf_text
    else:
        assert "Review ID:" not in markdown + pdf_text


@pytest.mark.parametrize("review_id", ["draft 04", "Rev/04", "x" * 33, "", "_internal"])
def test_cli_rejects_invalid_review_identifiers_without_writing(tmp_path, review_id):
    label = tmp_path / "label.txt"
    label.write_text("Supplement Facts\n", encoding="utf-8")
    output = tmp_path / "output"

    run = run_cli("us", label, output, "--review-id", review_id)

    assert run.returncode == 2
    assert run.stderr.startswith("Error: --review-id must be")
    assert not output.exists()


def test_report_index_links_to_the_serving_size_finding(tmp_path):
    label = ROOT / "examples" / "inputs" / "us-gaps.txt"
    output = tmp_path / "reports"

    run = run_cli("us", label, output)

    assert run.returncode == 0, run.stderr
    heading = "US-SERVING-SIZE | Serving size"
    markdown = (output / "report.md").read_text(encoding="utf-8")
    index = markdown.split("## Follow-up at a glance", 1)[1].split("\n## ", 1)[0]
    assert f"[{heading}](#rule-us-serving-size)" in index
    assert f'<a name="rule-us-serving-size"></a>\n\n### {heading}\n' in markdown

    pdf = PdfReader(output / "report.pdf")

    def heading_positions(page):
        positions = []

        def visit(text, cm, tm, font, size):
            if text.strip() == heading:
                x, y = mult(tm, cm)[4:]
                positions.append((x, y, size))

        page.extract_text(visitor_text=visit)
        return positions

    first_page = pdf.pages[0]
    x, y, _ = heading_positions(first_page)[0]
    links = []
    for reference in first_page["/Annots"]:
        link = reference.get_object()
        left, bottom, right, top = link["/Rect"]
        if "/Dest" in link and left <= x < right and bottom <= y < top:
            links.append(link["/Dest"])
    assert len(links) == 1
    page_reference, _, _, top, _ = links[0]
    page = next(page for page in pdf.pages if page.indirect_reference == page_reference)
    assert any(y <= top <= y + 2 * size for _, y, size in heading_positions(page))


@pytest.mark.parametrize(
    ("market", "priority", "manual"),
    [
        ("ca", ("CA-01", "CA-11"), ("CA-10", "CA-19")),
        ("us", ("US-FACTS-EXEMPTIONS",), ("US-BUSINESS", "US-PACKAGE-LAYOUT")),
    ],
)
@pytest.mark.parametrize("fixture", ["complete", "gaps"])
def test_report_prioritizes_applicability_and_groups_other_manual_checks(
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
        assert rule_id in applicability
    for rule_id in manual:
        assert rule_id in manual_index

    first_page = PdfReader(output / "report.pdf").pages[0]
    page_text = first_page.extract_text()
    assert "Check applicability first" in page_text and "Manual check index" in page_text
    assert all(category in page_text for category in categories)
    assert all(rule_id in page_text for rule_id in priority + manual)


@pytest.mark.parametrize("space", ["", "\u00a0"])
def test_cli_keeps_wrapped_bilingual_cues_with_their_panel_markers(tmp_path, space):
    label = tmp_path / "label.txt"
    transcript = BILINGUAL_EXAMPLE.read_text(encoding="utf-8")
    label.write_text(transcript.replace("\u202f", space), encoding="utf-8")
    output = tmp_path / "output"

    run = run_cli("ca", label, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    ingredient = markdown.split("### CA-06 |", 1)[1].split("### CA-07 |", 1)[0]
    directions = markdown.split("### CA-07 |", 1)[1].split("### CA-08 |", 1)[0]
    assert "First cue match at lines 5-7" in ingredient
    assert "First cue match at lines 9-11" in directions


def test_bilingual_walkthrough_reports_evidence_and_preserves_the_transcript(tmp_path):
    original = BILINGUAL_EXAMPLE.read_bytes()
    assert original.count("\u202f:".encode("utf-8")) == 2
    output = tmp_path / "output"

    run = run_cli("ca", BILINGUAL_EXAMPLE, output)

    assert run.returncode == 0, run.stderr
    markdown = (output / "report.md").read_text(encoding="utf-8")
    pdf_text = "\n".join(page.extract_text() for page in PdfReader(output / "report.pdf").pages)
    for evidence in ("First cue match at lines 5-7", "First cue match at lines 9-11"):
        assert evidence in markdown and evidence in pdf_text
    assert BILINGUAL_EXAMPLE.read_bytes() == original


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


def test_report_summary_distinguishes_ambiguous_cues_and_routine_checks():
    source = Source("Example section", "https://example.org", "2026-12-01")
    ambiguous = Rule("US-AMBIGUOUS", "Ambiguous cue", "Review the two values.", (source,))
    routine = Rule("US-ROUTINE", "Routine check", "Check artwork placement.", (source,))
    report = Report("United States", "Example scope", (
        Finding(ambiguous, "review", ((2, 4),)),
        Finding(routine, "review", ()),
    ))

    markdown = markdown_report(report)
    page_one = PdfReader(BytesIO(pdf_report(report))).pages[0].extract_text()

    for heading in ("Manual review: 2", "Ambiguous cues: 1 | Routine checks: 1"):
        assert heading in markdown and heading in page_one
    assert report.summary()[-1] == "Manual review: 2"

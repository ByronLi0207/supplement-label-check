"""Render the same checklist content as Markdown and PDF."""

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from io import BytesIO
import re
from typing import Optional
from unicodedata import normalize
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

from .rules import RULESET_REVISION, Finding
from .serving_dose import DIVIDED_DAILY_NOTICE, EVIDENCE_LABELS, MISMATCH_TITLE, ServingDoseMismatch, evidence_heading


DISCLAIMER = (
    "Self-checking aid only. This report provides no legal or regulatory advice. "
    "Have a qualified person review the product and original label before market launch."
)
APPLICABILITY_HEADING = "Check applicability first"
MANUAL_HEADING = "Manual check index"
try:
    _PACKAGE_VERSION = version("supplement-label-check")
except PackageNotFoundError:
    _PACKAGE_VERSION = "uninstalled"
_VERSION_LINE = f"Supplement Label Check {_PACKAGE_VERSION} | Ruleset revision {RULESET_REVISION}"
# Helvetica covers ¼, ½ and ¾. Embed the other fraction glyphs used by the parser.
_PDF_FRACTION = re.compile(r"([⁄⅐-⅞↉])")
_PDF_FRACTION_FONT = "LabelCheckFractions"

STATUS = {
    "present": ("Cue found", "Inspect the match in context."),
    "missing": ("Cue not found", "Check wording, artwork and applicability."),
    "review": ("Manual review", "Resolve ambiguous cues or perform routine checks."),
}


@dataclass(frozen=True)
class Report:
    market: str
    scope: str
    findings: tuple[Finding, ...]
    review_id: Optional[str] = None
    serving_dose_mismatch: Optional[ServingDoseMismatch] = None
    serving_dose_divided_daily: bool = False
    artwork_source: Optional[str] = None

    def summary(self) -> tuple[str, ...]:
        return tuple(
            f"{label}: {sum(finding.status == key for finding in self.findings)}"
            for key, (label, _) in STATUS.items()
        )

    def review_breakdown(self) -> str:
        reviewed = [finding for finding in self.findings if finding.status == "review"]
        ambiguous = sum(bool(finding.line_ranges) for finding in reviewed)
        return f"Ambiguous cues: {ambiguous} | Routine checks: {len(reviewed) - ambiguous}"


def _heading(finding: Finding) -> str:
    return f"{finding.rule.id} | {finding.rule.title}"


def _anchor(finding: Finding) -> str:
    return f"rule-{finding.rule.id.lower()}"


def _markdown_link(finding: Finding) -> str:
    return f"[{_heading(finding)}](#{_anchor(finding)})"


def _manual_checks(report: Report, *, priority: bool) -> tuple[Finding, ...]:
    return tuple(
        finding for finding in report.findings
        if finding.status == "review" and not finding.line_ranges
        and finding.rule.priority_manual == priority
    )


def _manual_groups(report: Report) -> dict[str, list[Finding]]:
    groups: dict[str, list[Finding]] = {}
    for finding in _manual_checks(report, priority=False):
        title = finding.rule.manual_group or "Other manual checks"
        groups.setdefault(title, []).append(finding)
    return groups


def _follow_up(report: Report) -> tuple[Finding, ...]:
    return tuple(
        finding for finding in report.findings
        if finding.status == "missing" or (finding.status == "review" and finding.line_ranges)
    )


def _evidence(finding: Finding) -> str:
    if not finding.line_ranges:
        return ""
    ranges = finding.line_ranges
    numbers = ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in ranges)
    if finding.status == "present":
        match_word = "match" if len(ranges) == 1 else "matches"
        heading = f"First cue {match_word}"
    elif finding.status == "missing":
        heading = "Partial cue evidence"
    else:
        heading = "Evidence for manual review"
    line_word = "line" if len(ranges) == 1 and ranges[0][0] == ranges[0][1] else "lines"
    return f"{heading} at {line_word} {numbers}"


def markdown_report(report: Report) -> str:
    lines = [
        "# Supplement label gap report", "", f"**{report.market}**", "", DISCLAIMER, "",
        report.scope, "", _VERSION_LINE, "",
    ]
    if report.review_id is not None:
        lines.extend((f"Review ID: `{report.review_id}`", ""))
    if report.artwork_source:
        lines.extend((report.artwork_source.replace("_", r"\_"), ""))
    lines.extend((" | ".join(report.summary()), "", report.review_breakdown(), ""))
    if report.serving_dose_mismatch:
        lines.extend((f"## {MISMATCH_TITLE}", ""))
        for field, evidence in report.serving_dose_mismatch.entries():
            lines.extend((evidence_heading(EVIDENCE_LABELS[field], evidence.lines), ""))
            lines.extend(f"    {line}" for line in evidence.text.split("\n"))
            lines.append("")
    if report.serving_dose_divided_daily:
        lines.extend((DIVIDED_DAILY_NOTICE, ""))
    lines.extend((
        "## Result guide", "",
        *(f"- **{label}**. {guide}" for label, guide in STATUS.values()), "",
    ))
    applicability = _manual_checks(report, priority=True)
    if applicability:
        lines.extend((f"## {APPLICABILITY_HEADING}", ""))
        lines.extend(f"- {_markdown_link(finding)}" for finding in applicability)
        lines.append("")

    follow_up = _follow_up(report)
    if follow_up:
        lines.extend(("## Follow-up at a glance", ""))
        lines.extend(
            f"- {_markdown_link(finding)} "
            f"**{STATUS[finding.status][0]}.** {finding.rule.detail}"
            for finding in follow_up
        )
        lines.append("")
    manual = _manual_groups(report)
    if manual:
        lines.extend((f"## {MANUAL_HEADING}", ""))
        for title, checks in manual.items():
            lines.extend((f"### {title}", "", *(f"- {_markdown_link(check)}" for check in checks), ""))
    lines.extend(("## Findings", ""))
    for finding in report.findings:
        rule = finding.rule
        lines.extend((f'<a name="{_anchor(finding)}"></a>', ""))
        lines.extend((f"### {_heading(finding)}", "", f"**{STATUS[finding.status][0]}**", "", rule.detail, ""))
        if rule.context:
            lines.extend((rule.context, ""))
        evidence = _evidence(finding)
        if evidence:
            lines.extend((evidence, ""))
        lines.extend(
            f"- [{source.section}]({source.url}) (accessed {source.accessed})"
            for source in rule.sources
        )
        lines.append("")
    return "\n".join(lines)


def _page_footer(page, document):
    page.saveState()
    page.setStrokeColor(colors.HexColor("#CFD8E1"))
    page.line(46, 42, 566, 42)
    page.setFillColor(colors.HexColor("#33465B"))
    page.setFont("Helvetica", 8)
    page.drawString(46, 27, "Supplement Label Check")
    page.drawRightString(566, 27, f"Page {document.page}")
    page.restoreState()


def _deterministic_canvas(*args, **kwargs):
    return canvas.Canvas(*args, **{**kwargs, "invariant": True})


def _pdf_link(finding: Finding, color: str) -> str:
    return f'<link href="#{_anchor(finding)}" color="{color}"><u>{escape(_heading(finding))}</u></link>'


def _pdf_quote(text: str) -> str:
    quote = escape(normalize("NFC", text)).replace("\n", "<br/>")
    if _PDF_FRACTION.search(quote):
        if _PDF_FRACTION_FONT not in pdfmetrics.getRegisteredFontNames():
            with files(__package__).joinpath("fractions.ttf").open("rb") as font:
                pdfmetrics.registerFont(TTFont(_PDF_FRACTION_FONT, font))
        quote = _PDF_FRACTION.sub(rf'<font name="{_PDF_FRACTION_FONT}">\1</font>', quote)
    return quote


def pdf_report(report: Report) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=letter, leftMargin=46, rightMargin=46, topMargin=40, bottomMargin=52,
        title="Supplement label gap report", author="Supplement Label Check",
    )
    navy = colors.HexColor("#17334B")
    muted = colors.HexColor("#33465B")
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=24, leading=28,
                           textColor=navy, spaceAfter=5)
    subtitle = ParagraphStyle("subtitle", fontName="Helvetica-Bold", fontSize=13, leading=17,
                              textColor=navy, spaceAfter=10)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5,
                          textColor=muted, spaceAfter=5)
    heading = ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=11,
                             leading=15, textColor=navy, spaceBefore=8, spaceAfter=2)
    source_style = ParagraphStyle("source", parent=body, fontSize=8.5, leading=12, spaceAfter=1)
    index_style = ParagraphStyle("index", parent=body, fontSize=9, leading=12)
    follow_up_style = ParagraphStyle("follow_up", parent=body, leading=12, spaceAfter=3)
    link_color = "#145889"

    story = [
        Paragraph("Supplement label gap report", title),
        Paragraph(escape(report.market), subtitle),
        Paragraph(escape(DISCLAIMER), body),
        Paragraph(escape(report.scope), body),
        Paragraph(escape(_VERSION_LINE), source_style),
    ]
    if report.review_id is not None:
        story.append(Paragraph(f"Review ID: {escape(report.review_id)}", source_style))
    if report.artwork_source:
        story.append(Paragraph(escape(report.artwork_source), source_style))
    guide = " &middot; ".join(f"<b>{escape(label)}</b>. {escape(detail)}" for label, detail in STATUS.values())
    story.extend((
        Paragraph("<b>" + escape(" | ".join(report.summary())) + "</b>", source_style),
        Paragraph(escape(report.review_breakdown()), source_style),
    ))
    if report.serving_dose_mismatch:
        story.append(Paragraph(MISMATCH_TITLE, heading))
        for field, evidence in report.serving_dose_mismatch.entries():
            location = evidence_heading(EVIDENCE_LABELS[field], evidence.lines)
            quote = _pdf_quote(evidence.text)
            story.append(Paragraph(f"<b>{location}</b><br/>{quote}", body))
    if report.serving_dose_divided_daily:
        story.append(Paragraph(DIVIDED_DAILY_NOTICE, body))
    story.append(Paragraph(f"<b>Result guide.</b> {guide}", index_style))
    applicability = _manual_checks(report, priority=True)
    if applicability:
        story.extend((
            Paragraph(APPLICABILITY_HEADING, heading),
            Paragraph("<br/>".join(_pdf_link(finding, link_color) for finding in applicability), index_style),
        ))
    follow_up = _follow_up(report)
    if follow_up:
        story.append(Paragraph("Follow-up at a glance", heading))
        for finding in follow_up:
            link = _pdf_link(finding, link_color)
            status = escape(STATUS[finding.status][0])
            story.append(Paragraph(f"{link}<br/><b>{status}.</b> {escape(finding.rule.detail)}", follow_up_style))
    manual = _manual_groups(report)
    if manual:
        story.append(Paragraph(MANUAL_HEADING, heading))
        for group, checks in manual.items():
            links = " &middot; ".join(_pdf_link(check, link_color) for check in checks)
            story.append(
                KeepTogether([
                    Paragraph(f"<b>{escape(group)}</b>", source_style),
                    Paragraph(links, index_style),
                ])
            )
    for finding in report.findings:
        rule = finding.rule
        items = [
            Paragraph(f'<a name="{_anchor(finding)}"/>{escape(_heading(finding))}', heading),
            Paragraph(f"<b>{escape(STATUS[finding.status][0])}</b>", body),
            Paragraph(escape(rule.detail), body),
        ]
        if rule.context:
            items.append(Paragraph(escape(rule.context), body))
        evidence = _evidence(finding)
        if evidence:
            items.append(Paragraph(escape(evidence), body))
        for source in rule.sources:
            link = (
                f'<link href={quoteattr(source.url)} color="{link_color}"><u>'
                f"{escape(source.section)}</u></link> (accessed {escape(source.accessed)})"
            )
            items.append(Paragraph(link, source_style))
        story.append(KeepTogether(items))

    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer,
                   canvasmaker=_deterministic_canvas)
    return output.getvalue()

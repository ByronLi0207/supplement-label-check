"""Render the same checklist content as Markdown and PDF."""

from dataclasses import dataclass
from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

from .rules import Finding


DISCLAIMER = (
    "Self-checking aid only. This report provides no legal or regulatory advice. "
    "Have a qualified person review the product and original label before market launch."
)

STATUS = {
    "present": ("Cue found", "Inspect the matched lines in context."),
    "missing": ("Cue not found", "Check the original label, alternate wording and applicability."),
    "review": ("Manual review", "Check the relevant artwork, product records and context."),
}


@dataclass(frozen=True)
class Report:
    market: str
    scope: str
    findings: tuple[Finding, ...]

    def summary(self) -> tuple[str, ...]:
        return tuple(
            f"{label}: {sum(finding.status == key for finding in self.findings)}"
            for key, (label, _) in STATUS.items()
        )


def _heading(finding: Finding) -> str:
    return f"{finding.rule.id} | {finding.rule.title}"


def _evidence(finding: Finding) -> str:
    if not finding.lines:
        return ""
    line_numbers = ", ".join(str(line) for line in finding.lines)
    title = "Matched line" if len(finding.lines) == 1 else "Matched lines"
    return f"{title}: {line_numbers}"


def markdown_report(report: Report) -> str:
    lines = [
        "# Supplement label gap report", "", f"**{report.market}**", "", DISCLAIMER, "",
        report.scope, "", " | ".join(report.summary()), "",
        "## Result guide", "",
        *(f"- **{label}**. {guide}" for label, guide in STATUS.values()),
        "", "## Findings", "",
    ]
    for finding in report.findings:
        rule = finding.rule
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

    story = [
        Paragraph("Supplement label gap report", title),
        Paragraph(escape(report.market), subtitle),
        Paragraph(escape(DISCLAIMER), body),
        Paragraph(escape(report.scope), body),
        Paragraph("<b>" + escape(" | ".join(report.summary())) + "</b>", body),
        Paragraph("Result guide", heading),
        *(Paragraph(f"<b>{escape(label)}</b>. {escape(guide)}", body)
          for label, guide in STATUS.values()),
    ]
    for finding in report.findings:
        rule = finding.rule
        items = [
            Paragraph(escape(_heading(finding)), heading),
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
                f'<link href={quoteattr(source.url)} color="#145889"><u>'
                f"{escape(source.section)}</u></link> (accessed {escape(source.accessed)})"
            )
            items.append(Paragraph(link, source_style))
        story.append(KeepTogether(items))

    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer,
                   canvasmaker=_deterministic_canvas)
    return output.getvalue()

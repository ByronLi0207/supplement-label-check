"""Rule and evidence model shared by both jurisdiction catalogs."""

from dataclasses import dataclass
import re
from typing import Callable, Optional
import unicodedata


Span = tuple[int, int]
ContextMatcher = Callable[[str], tuple[str, tuple[Span, ...]]]
RULESET_REVISION = "2026-12-01.3"
_TRANSCRIPT_CHARACTERS = str.maketrans({
    "\r": "\n", "\u0085": "\n", "\u2028": "\n", "\u2029": "\n",
    "\u00a0": " ", "\u202f": " ",
})


@dataclass(frozen=True)
class Source:
    section: str
    url: str
    accessed: str


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    detail: str
    sources: tuple[Source, ...]
    groups: tuple[tuple[str, ...], ...] = ()
    context: str = ""
    matcher: Optional[ContextMatcher] = None
    priority_manual: bool = False
    manual_group: str = ""


@dataclass(frozen=True)
class Finding:
    rule: Rule
    status: str
    line_ranges: tuple[Span, ...]


def _first_match(text: str, patterns: tuple[str, ...]) -> Optional[Span]:
    matches = (re.search(pattern, text, re.IGNORECASE | re.MULTILINE) for pattern in patterns)
    return min((match.span() for match in matches if match is not None), default=None)


def _match(text: str, rule: Rule) -> tuple[str, tuple[Span, ...]]:
    if rule.matcher is not None:
        return rule.matcher(text)
    if not rule.groups:
        return "review", ()
    matches = tuple(_first_match(text, group) for group in rule.groups)
    status = "missing" if None in matches else "present"
    return status, tuple(match for match in matches if match is not None)


def _line_range(text: str, span: Span) -> Span:
    first, end = span
    # Regex spans are end-exclusive. A trailing newline belongs to the previous line.
    last = max(first, end - 1)
    return text.count("\n", 0, first) + 1, text.count("\n", 0, last) + 1


def evaluate(text: str, rules: tuple[Rule, ...]) -> tuple[Finding, ...]:
    """Return findings with one-based, inclusive evidence ranges in transcript order."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n")).translate(_TRANSCRIPT_CHARACTERS)
    findings = []
    for rule in rules:
        status, spans = _match(text, rule)
        ranges = {_line_range(text, span) for span in spans}
        findings.append(Finding(rule, status, tuple(sorted(ranges))))
    return tuple(findings)

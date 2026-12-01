"""Rule and evidence model shared by both jurisdiction catalogs."""

from dataclasses import dataclass
import re
import unicodedata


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


@dataclass(frozen=True)
class Finding:
    rule: Rule
    status: str
    lines: tuple[int, ...]


def _first_match(text: str, patterns: tuple[str, ...]):
    matches = (re.search(pattern, text, re.IGNORECASE | re.MULTILINE) for pattern in patterns)
    return min((match.start() for match in matches if match is not None), default=None)


def evaluate(text: str, rules: tuple[Rule, ...]) -> tuple[Finding, ...]:
    """Match any alternative within a group and require every group for a full cue."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    findings = []
    for rule in rules:
        if not rule.groups:
            findings.append(Finding(rule, "review", ()))
            continue
        matches = tuple(_first_match(text, group) for group in rule.groups)
        lines = {text.count("\n", 0, start) + 1 for start in matches if start is not None}
        status = "missing" if None in matches else "present"
        findings.append(Finding(rule, status, tuple(sorted(lines))))
    return tuple(findings)

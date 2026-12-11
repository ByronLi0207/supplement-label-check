"""Find explicit differences between the declared serving and one dose."""

from dataclasses import dataclass
from fractions import Fraction
import re
from typing import Optional
import unicodedata

from .rules import Span
from .transcript import SPACE_GROUPED_INTEGER, quantity_value
from .us import VEGETABLE_CAPSULE, serving_size_cue


MISMATCH_ID = "SERVING-DOSE-MISMATCH"
MISMATCH_TITLE = "Serving size and directions conflict"
DIVIDED_DAILY_NOTICE = "Serving size and directions not compared. Directions give a divided daily total."
EVIDENCE_LABELS = {"serving_size": "Serving size", "directions": "Directions"}

_LINE_BREAK = re.compile(r"\r\n|[\r\n\u0085\u2028\u2029]")
_FLAGS = re.IGNORECASE | re.MULTILINE
_SERVING = (
    r"serv(?:ing|\.)?[ \t]+size|(?:taille|format)[ \t]+(?:de[ \t]+(?:la[ \t]+)?|d['’]une[ \t]+)portion|"
    r"quantit[ée][ \t]+par[ \t]+portion|portion(?:[ \t]+individuelle)?"
)
_DIRECTIONS = (
    r"(?:suggested[ \t]+|recommended[ \t]+)?directions?(?:[ \t]+for[ \t]+use)?|"
    r"suggested[ \t]+use|dose[ \t]+recommand[ée]e|(?:recommended[ \t]+)?(?:adult[ \t]+)?dose|dosage|"
    r"posologie(?:[ \t]+recommand[ée]e)?|mode[ \t]+d['’](?:emploi|utilisation)|"
    r"utilisation[ \t]+(?:sugg[ée]r[ée]e|recommand[ée]e)"
)


def _paired_heading(heading: str) -> str:
    label = rf"(?:{heading})"
    return rf"{label}(?:[ \t]*(?:[/|][ \t]*{label}|\([ \t]*{label}[ \t]*\)))?"


_FIELD = re.compile(
    rf"(?:^|(?<=[;|]))[ \t]*(?:(?:supplement|product)[ \t]+facts[ \t]+)?"
    rf"(?:(?P<serving_size>{_paired_heading(_SERVING)})|(?P<directions>{_paired_heading(_DIRECTIONS)}))"
    r"(?=[ \t:–—-]|$)[ \t]*(?:[:–—-][ \t]*)?",
    _FLAGS,
)
_FIELD_END = re.compile(
    r"(?:^|(?<=[;|]))[ \t]*(?:\[|"
    r"(?:(?:supplement|product)[ \t]+facts|warnings?|cautions?|precautions?|mises?[ \t]+en[ \t]+garde|"
    r"pr[ée]cautions?|(?:non-medicinal|medicinal|other)[ \t]+ingredients|"
    r"ingr[ée]dients[ \t]+(?:non[ \t-]+)?m[ée]dicinaux|storage|entreposage|conservation|"
    r"(?:distributed|manufactured|packed|imported)[ \t]+(?:by|for)|"
    r"(?:distribu[ée]|fabriqu[ée]|import[ée])(?:e|s|es)?[ \t]+par|"
    r"recommended[ \t]+uses?|uses?(?=[ \t]*:)|other[ \t]+information|autres[ \t]+renseignements)\b)",
    _FLAGS,
)

_WORD_COUNTS = {
    **dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11))),
    **dict(zip("un deux trois quatre cinq six sept huit neuf dix".split(), range(1, 11))),
    "une": 1,
}
_NUMBER = (
    rf"(?:[0-9]*[¼½¾⅐-⅞↉]|[0-9]+(?:[ \t]+[0-9]+)?[/⁄][0-9]+|{SPACE_GROUPED_INTEGER}|"
    r"[0-9]+(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]*[.,][0-9]+|[0-9]+)"
)
_TABLET = r"(?:tablets?|tabs?\.?|caplets?|comprim[ée]s?|tablettes?)"
_CAPSULE = r"(?:capsules?(?:[ \t]+molles?)?|caps?\.?|g[ée]lules?|soft[ -]?gels?|(?:soft[ -]?)?gelcaps?)"
_WORD_NUMBER = rf"(?:{'|'.join(_WORD_COUNTS)})\b"
_COUNT = re.compile(
    rf"(?<![\w.,/⁄+\-−])(?P<quantity>{_NUMBER}|{_WORD_NUMBER})[ \t\n]*"
    rf"(?:(?P<tablet>{_TABLET})|{_CAPSULE})(?!\w)",
    _FLAGS,
)
_SERVING_SUFFIX = re.compile(
    rf"(?:[ \t]*\([ \t]*{_NUMBER}[ \t]*(?:mcg|[µμ]g|mg|g|kg)[ \t]*\))?"
    rf"(?:[ \t]*(?:/[ \t]*(?:{_TABLET}|{_CAPSULE})|\([ \t]*(?:{_TABLET}|{_CAPSULE})[ \t]*\)))?"
    r"(?:[ \t]+(?:per[ \t]+serving|par[ \t]+portion))?[ \t]*\.?[ \t]*",
    _FLAGS,
)
_SERVING_TRANSLATION = re.compile(r"[ \t]*(?:\(([^(\n)]+)\)|/[ \t]*([^\n]+?))[ \t]*\.?[ \t]*")
_NEXT_SERVING_ROW = re.compile(r"[\n;|]|\b(?:servings[ \t]+per[ \t]+container|amount[ \t]+per)\b", _FLAGS)

_SPACE = r"[ \t\n]"
_AUDIENCE = (
    rf"(?:(?:(?:for|pour){_SPACE}+)?(?:les{_SPACE}+)?"
    rf"(?:adults?|adultes?|children|enfants?|adolescents?)(?:{_SPACE}*\([^()\n]*\))?"
    rf"(?:{_SPACE}*[:,]{_SPACE}*|{_SPACE}+))?"
)
_DOSE_PREFIX = re.compile(
    rf"\A{_SPACE}*(?:[-•*]{_SPACE}+)?(?:as[ \t]+a[ \t]+dietary[ \t]+supplement,{_SPACE}*)?"
    rf"{_AUDIENCE}(?:(?:should|must|doit|doivent){_SPACE}+)?"
    rf"(?:(?:take|use|swallow|chew|consume|prendre|prenez|avaler|avalez|m[âa]cher|m[âa]chez|"
    rf"consommer|consommez){_SPACE}+)?",
    _FLAGS,
)
_CAUTION_START = r"(?:do[ \t]+not|never|don['’]t|ne(?:[ \t]+|['’])|sans[ \t]+d[ée]passer)\b"
_DOSE_CLAUSE_END = re.compile(rf"[;!?]|\.(?![0-9])|[ \t]+/[ \t]+|\n(?=[ \t]*{_CAUTION_START})", _FLAGS)
_CAUTION = re.compile(rf"\s*{_CAUTION_START}", _FLAGS)
_TIMED_AMOUNT = (
    rf"(?:[0-9]+|{_WORD_NUMBER})(?:[ \t]+(?:{_TABLET}|{_CAPSULE}))?"
    r"\s+(?:in|at|with|before|after|le|au|à|morning|evening)\b"
)
_SCHEDULE_VERB = r"(?:(?:take|prendre|prenez)\s+)?"
_DIVIDED_DAILY = re.compile(
    rf"\b(?:daily|per day|par jour)\s*(?:\(\s*|[,;]\s*(?:preferably\s+)?{_SCHEDULE_VERB})"
    rf"{_TIMED_AMOUNT}[^();.!?]*?(?:[,;]|\b(?:and|et)\b)\s*{_SCHEDULE_VERB}{_TIMED_AMOUNT}",
    _FLAGS,
)
_NON_FIXED = re.compile(
    rf"(?:^\s*[-–—]\s*[0-9]|\b(?:or|ou)\s+(?:[0-9]|{_WORD_NUMBER}|more\b|less\b)|"
    rf"\b(?:in|en)\s+(?:[0-9]+|{_WORD_NUMBER})\s+(?:equal\s+)?(?:doses|prises)\b|"
    rf"\b(?:daily|per day|par jour)\s*[:,]\s*(?:[0-9]|{_WORD_NUMBER})|"
    rf"\b(?:daily|per day|par jour)\s*\(\s*{_TIMED_AMOUNT}[^()]*(?:,|\b(?:and|et)\b)\s*{_TIMED_AMOUNT}|"
    r"\b(?:divided|split|fractionn[ée]es?|r[ée]parti(?:e|es|s)?|throughout|total|maximum)\b)",
    _FLAGS,
)


def evidence_heading(label: str, lines: Span) -> str:
    first, last = lines
    return f"{label} (line {first}):" if first == last else f"{label} (lines {first}-{last}):"


@dataclass(frozen=True)
class CountEvidence:
    count: Fraction
    form: str
    lines: Span
    text: str

    @property
    def amount(self) -> tuple[Fraction, str]:
        return self.count, self.form


@dataclass(frozen=True)
class ServingDoseMismatch:
    serving_size: CountEvidence
    directions: CountEvidence

    def entries(self) -> tuple[tuple[str, CountEvidence], ...]:
        return (("serving_size", self.serving_size), ("directions", self.directions))


def _count_value(match: re.Match, market: str) -> Optional[Fraction]:
    quantity = match["quantity"].casefold()
    if quantity in _WORD_COUNTS:
        return Fraction(_WORD_COUNTS[quantity])
    if market == "us" and re.fullmatch(r"[0-9]+(?:,[0-9]{3})+(?:\.[0-9]+)?", quantity):
        quantity = quantity.replace(",", "")
    return quantity_value(quantity)


def _same_amount(first: re.Match, second: re.Match, market: str) -> bool:
    return bool(first["tablet"]) == bool(second["tablet"]) and _count_value(first, market) == _count_value(second, market)


def _serving_count(body: str, market: str) -> Optional[re.Match]:
    count = _COUNT.match(body, len(body) - len(body.lstrip()))
    if count:
        suffix = body[count.end():]
        end = _NEXT_SERVING_ROW.search(suffix)
        if end and re.match(r"\n[ \t]*[/()]", suffix[end.start():]):
            return None
        suffix = suffix[:end.start()] if end else suffix
        if _SERVING_SUFFIX.fullmatch(suffix):
            return count
        translation = _SERVING_TRANSLATION.fullmatch(suffix)
        if translation:
            other = _COUNT.fullmatch((translation[1] or translation[2]).strip())
            if other and _same_amount(count, other, market):
                return count
    return None


def _direction_count(body: str, market: str) -> tuple[Optional[re.Match], bool]:
    prefix = _DOSE_PREFIX.match(body)
    count = _COUNT.match(body, prefix.end())
    if count:
        suffix = body[count.end():]
        if _DIVIDED_DAILY.search(suffix):
            return count, True
        clauses = _DOSE_CLAUSE_END.split(suffix)
        for index, clause in enumerate(clauses):
            if index:
                if _CAUTION.match(clause):
                    continue
                other = _COUNT.match(clause, _DOSE_PREFIX.match(clause).end())
                if other and _same_amount(count, other, market):
                    clause = clause[other.end():]
            if _COUNT.search(clause) or _NON_FIXED.search(clause):
                return None, False
        return count, False
    return None, False


def compare_serving_dose(text: str, market: str) -> tuple[Optional[ServingDoseMismatch], bool]:
    original = _LINE_BREAK.split(text)
    normalized = unicodedata.normalize("NFC", "\n".join(original)).replace("\u00a0", " ").replace("\u202f", " ")

    def evidence(value: Fraction, form: str, start: int, end: int) -> CountEvidence:
        first_line = normalized.count("\n", 0, start) + 1
        last_line = normalized.count("\n", 0, end) + 1
        return CountEvidence(value, form, (first_line, last_line), "\n".join(original[first_line - 1:last_line]))

    headings = list(_FIELD.finditer(normalized))
    fields: dict[str, CountEvidence] = {}
    serving_span = None
    divided_daily = False
    if market == "us":
        status, spans, amount = serving_size_cue(normalized)
        if status == "review":
            return None, False
        if amount:
            quantity, unit = amount
            value = quantity_value(quantity.replace(",", ""))
            if value is None:
                return None, False
            if re.fullmatch(_TABLET, unit, _FLAGS):
                form = "tablet"
            elif re.fullmatch(rf"(?:{_CAPSULE}|{VEGETABLE_CAPSULE})", unit, _FLAGS):
                form = "capsule"
            else:
                return None, False
            serving_span = spans[0]
            fields["serving_size"] = evidence(value, form, *serving_span)

    for index, heading in enumerate(headings):
        start = heading.end()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(normalized)
        boundary = _FIELD_END.search(normalized, start, end)
        if boundary:
            end = boundary.start()
        body = normalized[start:end]
        field = heading.lastgroup
        if field == "serving_size":
            if serving_span and serving_span[0] <= start < serving_span[1]:
                continue
            count = _serving_count(body, market)
        else:
            count, divided = _direction_count(body, market)
            divided_daily |= divided
        value = _count_value(count, market) if count else None
        if value is None or value <= 0:
            return None, False
        form = "tablet" if count["tablet"] else "capsule"
        if field in fields:
            if fields[field].amount != (value, form):
                return None, False
            continue
        fields[field] = evidence(value, form, heading.start(), start + count.end())

    serving = fields.get("serving_size")
    directions = fields.get("directions")
    if serving and directions and serving.form == directions.form:
        if divided_daily:
            return None, True
        if serving.count != directions.count:
            return ServingDoseMismatch(serving, directions), False
    return None, False

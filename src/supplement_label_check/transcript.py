"""Shared panel vocabulary and numeric validation for label transcripts."""

from fractions import Fraction
import re
from typing import Optional
import unicodedata


FRONT_PANEL = r"(?:front(?:[ \t]+panel)?|principal[ \t]+display[ \t]+panel|pdp)"
OTHER_PANELS = (
    r"(?:back|rear|side|top|bottom|(?:left|right)(?:[ \t-]+(?:hand|side))?|info(?:rmation)?)[ \t]+panel"
)
UNEXPECTED_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
SPACE_GROUPED_INTEGER = r"[0-9]{1,3}(?:[ \t]+[0-9]{3})+"
_GROUPED_QUANTITY = re.compile(rf"{SPACE_GROUPED_INTEGER}(?:[.,][0-9]+)?")
_COMPACT_MIXED = re.compile(r"(?<=[0-9])(?=[¼½¾⅐-⅞↉])")
_QUANTITY_PART = re.compile(r"(?:[0-9]+(?:[.,][0-9]+)*|[.,][0-9]+)(?:/[0-9]+)?")
_AMBIGUOUS_COMMA = re.compile(r"[1-9][0-9]{0,2},[0-9]{3}")
_FLUID_OUNCE = r"fl(?:uid)?\.?[ \t]*oz\.?|fluid[ \t]+ounces?|oz[ \t]+liq\.?|onces?[ \t]+fluides?"
# Convert to grams or millilitres. Customary units use NIST SP 811 Appendix B.8.
# https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication811e2008.pdf
# US labeling spoon values follow 21 CFR 101.9(b)(5)(viii).
_MEASUREMENT_SCALES = (
    ("mass", r"g|gram(?:me)?s?", Fraction(1)),
    ("mass", r"mg|milligram(?:me)?s?", Fraction("0.001")),
    ("mass", r"mcg|[µμ]g|microgram(?:me)?s?", Fraction("0.000001")),
    ("mass", r"kg|kilogram(?:me)?s?", Fraction(1000)),
    ("mass", r"oz\.?|ounces?|onces?", Fraction("28.34952")),
    ("mass", r"lb\.?|pounds?|livres?", Fraction("453.5924")),
    ("volume", r"mL|millilit(?:re|er)s?", Fraction(1)),
    ("volume", r"cL|centilit(?:re|er)s?", Fraction(10)),
    ("volume", r"L|lit(?:re|er)s?", Fraction(1000)),
    ("volume", r"tsp\.?|teaspoons?(?:fuls?)?", Fraction(5)),
    ("volume", r"tbsp\.?|tablespoons?(?:fuls?)?", Fraction(15)),
    ("volume", _FLUID_OUNCE, Fraction("29.57353")),
    ("volume", r"pt\.?|pints?", Fraction("473.1765")),
    ("volume", r"qt\.?|quarts?", Fraction("946.3529")),
    ("volume", r"gal\.?|gallons?", Fraction("3785.412")),
)
# Measurement Canada GEN-50 gives the Canadian (imperial) fluid ounce scale.
# https://www.ised-isde.canada.ca/site/measurement-canada/en/laws-and-requirements/gen-50-use-trade-units-measurement-defined-weights-and-measures-act
_IMPERIAL_FLUID_OUNCE_ML = Fraction("28.4130625")


def _quantity_parts(quantity: str) -> Optional[list[tuple[str, str]]]:
    normalized = unicodedata.normalize("NFKC", _COMPACT_MIXED.sub(" ", quantity)).replace("⁄", "/")
    if _GROUPED_QUANTITY.fullmatch(normalized):
        normalized = re.sub(r"[ \t]+", "", normalized)
    parts = []
    for part in normalized.split():
        if not _QUANTITY_PART.fullmatch(part):
            return None
        numerator, slash, denominator = part.partition("/")
        if slash and not denominator.strip("0"):
            return None
        parts.append((numerator, denominator or "1"))
    return parts or None


def is_positive_quantity(quantity: str) -> bool:
    """Check positivity and denominators after the market-specific number match."""
    parts = _quantity_parts(quantity)
    return parts is not None and any(
        "1" <= digit <= "9" for numerator, _ in parts for digit in numerator
    )


def quantity_value(quantity: str) -> Optional[Fraction]:
    """Read an exact magnitude when a decimal or fraction has one interpretation."""
    parts = _quantity_parts(quantity)
    if parts is None or any(_AMBIGUOUS_COMMA.fullmatch(numerator) for numerator, _ in parts):
        return None
    total = Fraction(0)
    try:
        for numerator, denominator in parts:
            total += Fraction(numerator.replace(",", ".")) / int(denominator)
    except ValueError:
        return None
    return total


def _measurement_scales(unit: str, allow_imperial_fl_oz: bool) -> tuple[str, tuple[Fraction, ...]]:
    for dimension, aliases, scale in _MEASUREMENT_SCALES:
        if re.fullmatch(aliases, unit, re.IGNORECASE):
            if allow_imperial_fl_oz and aliases == _FLUID_OUNCE:
                return dimension, (scale, _IMPERIAL_FLUID_OUNCE_ML)
            return dimension, (scale,)
    return "", ()


def measurements_conflict(
    first_quantity: str, first_unit: str, second_quantity: str, second_unit: str,
    *, allow_imperial_fl_oz: bool = False,
) -> Optional[bool]:
    """Flag disagreeing or unresolved values. Return None for unsupported or unlike units."""
    first_dimension, first_scales = _measurement_scales(first_unit, allow_imperial_fl_oz)
    second_dimension, second_scales = _measurement_scales(second_unit, allow_imperial_fl_oz)
    if not first_dimension or first_dimension != second_dimension:
        return None
    first = quantity_value(first_quantity)
    second = quantity_value(second_quantity)
    if first is None or second is None or min(first, second) <= 0:
        return True
    if first_scales == second_scales:
        return first != second
    # This screening heuristic allows 5% of the larger converted amount for rounding.
    for first_scale in first_scales:
        for second_scale in second_scales:
            left = first * first_scale
            right = second * second_scale
            if abs(left - right) * 20 <= max(left, right):
                return False
    return True

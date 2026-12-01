"""Shared panel vocabulary and numeric validation for label transcripts."""

from fractions import Fraction
import re
from typing import Optional
import unicodedata


FRONT_PANEL = r"(?:front(?:[ \t]+panel)?|principal[ \t]+display[ \t]+panel|pdp)"
OTHER_PANELS = (
    r"(?:back|rear|side|top|bottom|(?:left|right)(?:[ \t-]+(?:hand|side))?|info(?:rmation)?)[ \t]+panel"
)
SPACE_GROUPED_INTEGER = r"[0-9]{1,3}(?:[ \t]+[0-9]{3})+"
_GROUPED_QUANTITY = re.compile(rf"{SPACE_GROUPED_INTEGER}(?:[.,][0-9]+)?")
_COMPACT_MIXED = re.compile(r"(?<=[0-9])(?=[¼½¾⅐-⅞↉])")
_QUANTITY_PART = re.compile(r"(?:[0-9]+(?:[.,][0-9]+)*|[.,][0-9]+)(?:/[0-9]+)?")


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
    """Read an exact magnitude for matched decimal or fractional range endpoints."""
    parts = _quantity_parts(quantity)
    if parts is None:
        return None
    try:
        return sum((Fraction(num.replace(",", ".")) / int(den) for num, den in parts), Fraction(0))
    except ValueError:
        return None

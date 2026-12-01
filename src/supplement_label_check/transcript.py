"""Shared panel vocabulary and numeric validation for label transcripts."""

import re
import unicodedata


FRONT_PANEL = r"(?:front(?:[ \t]+panel)?|principal[ \t]+display[ \t]+panel|pdp)"
OTHER_PANELS = (
    r"(?:back|rear|side|(?:left|right)(?:[ \t-]+(?:hand|side))?|info(?:rmation)?)[ \t]+panel"
)
_QUANTITY_PART = re.compile(r"(?:[0-9]+(?:[.,][0-9]+)*|[.,][0-9]+)(?:/[0-9]+)?")


def is_positive_quantity(quantity: str) -> bool:
    """Check positivity and denominators after the market-specific number match."""
    normalized = unicodedata.normalize("NFKC", quantity).replace("⁄", "/")
    positive = False
    for part in normalized.split():
        if not _QUANTITY_PART.fullmatch(part):
            return False
        numerator, slash, denominator = part.partition("/")
        if slash and not denominator.strip("0"):
            return False
        positive = positive or any("1" <= digit <= "9" for digit in numerator)
    return positive

from fractions import Fraction

import pytest

from supplement_label_check import transcript
from supplement_label_check.transcript import is_positive_quantity, quantity_value


@pytest.mark.parametrize("quantity", ["2", "0,5", ".5", "1,000", "1 1/2", "1/12", "½", "2¼"])
def test_positive_label_quantities(quantity):
    assert is_positive_quantity(quantity)


@pytest.mark.parametrize("quantity", ["0", "0.0", "0,000", "00/7", "1/0", "1 0/0", "2/", "-2"])
def test_zeros_and_invalid_quantities_are_rejected(quantity):
    assert not is_positive_quantity(quantity)


@pytest.mark.parametrize("quantity", ["1,100", "12,500", "100,001", "1,100/2"])
def test_comma_grouping_ambiguity_preserves_positivity_but_has_no_unique_magnitude(quantity):
    assert is_positive_quantity(quantity)
    assert quantity_value(quantity) is None


@pytest.mark.parametrize("quantity,value", [("0,500", Fraction(1, 2)), ("1,5", Fraction(3, 2)),
                                            ("1 100", Fraction(1100)), ("2¼", Fraction(9, 4))])
def test_unambiguous_magnitudes_remain_exact(quantity, value):
    assert quantity_value(quantity) == value


@pytest.mark.parametrize(
    "first,first_unit,second,second_unit,expected",
    [
        ("5", "mL", "5", "millilitres", False),
        ("1", "gram", "1.04", "g", True),
        ("1", "g", "950", "mg", False),
        ("1", "g", "949", "mg", True),
        ("1", "cL", "10", "mL", False),
        ("1", "g", "1", "mL", None),
        ("2", "capsules", "1", "packet", None),
        ("1,000", "g", "1", "kg", True),
    ],
)
def test_measure_comparison_has_exact_and_rounded_cases(first, first_unit, second, second_unit, expected):
    assert transcript.measurements_conflict(first, first_unit, second, second_unit) is expected


def test_canadian_fluid_ounce_ambiguity_preserves_possible_equivalence():
    compare = transcript.measurements_conflict
    assert compare("28.4", "mL", "1", "oz liq", allow_imperial_fl_oz=True) is False
    assert compare("27.5", "mL", "1", "fl oz") is True
    assert compare("27.5", "mL", "1", "fl oz", allow_imperial_fl_oz=True) is False
    assert compare("100", "mL", "20", "fl oz", allow_imperial_fl_oz=True) is True
    assert compare("1", "fl oz", "1.01", "oz liq", allow_imperial_fl_oz=True) is True

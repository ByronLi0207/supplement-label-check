import pytest

from supplement_label_check.transcript import is_positive_quantity


@pytest.mark.parametrize("quantity", ["2", "0,5", ".5", "1,000", "1 1/2", "1/12", "½", "2¼"])
def test_positive_label_quantities(quantity):
    assert is_positive_quantity(quantity)


@pytest.mark.parametrize("quantity", ["0", "0.0", "0,000", "00/7", "1/0", "1 0/0", "2/", "-2"])
def test_zeros_and_invalid_quantities_are_rejected(quantity):
    assert not is_positive_quantity(quantity)

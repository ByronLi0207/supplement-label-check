from pathlib import Path

import pytest

from supplement_label_check.rules import evaluate
from supplement_label_check.us import RULES


INPUT_DIR = Path(__file__).resolve().parents[1] / "examples" / "inputs"


def statuses(text):
    return {finding.rule.id: finding.status for finding in evaluate(text, RULES)}


def test_complete_us_example_has_all_screened_cues_and_open_review_items():
    text = (INPUT_DIR / "us-complete.txt").read_text(encoding="utf-8")
    results = statuses(text)
    assert list(results.values()).count("present") == 6
    assert "missing" not in results.values()
    assert results["US-SERVINGS-PER-CONTAINER"] == "review"
    assert results["US-DAILY-VALUES"] == "review"
    assert results["US-PACKAGE-LAYOUT"] == "review"


def test_us_example_flags_missing_baseline_cues():
    text = (INPUT_DIR / "us-gaps.txt").read_text(encoding="utf-8")
    results = statuses(text)
    assert {key for key, value in results.items() if value == "missing"} == {
        "US-IDENTITY",
        "US-NET-QUANTITY",
        "US-SERVING-SIZE",
        "US-ADVERSE-EVENT-CONTACT",
    }
    assert results["US-FACTS-TITLE"] == "present"
    assert results["US-FACTS-EXEMPTIONS"] == "review"


def test_directions_and_empty_headings_do_not_supply_quantities():
    results = statuses(
        "Supplement Facts\n"
        "Serving Size:\n"
        "Servings Per Container 30\n"
        "Take 2 tablets daily.\n"
        "Net Wt:\n"
        "Magnesium 120 mg\n"
    )
    assert results["US-SERVING-SIZE"] == "missing"
    assert results["US-NET-QUANTITY"] == "missing"


@pytest.mark.parametrize(
    "text,rule_id",
    [
        ("Vitamin C Supplement", "US-IDENTITY"),
        ("60 Capsules", "US-NET-QUANTITY"),
        ("Net wt. 5.2 oz (147 g)", "US-NET-QUANTITY"),
        ("Net wt:\n0.75 lb (340 g)", "US-NET-QUANTITY"),
        ("Net 32 fl oz (1 qt)", "US-NET-QUANTITY"),
        ("6 oz Net wt. (170 g)", "US-NET-QUANTITY"),
        ("Supplement Facts; Serv size 2 tablets", "US-SERVING-SIZE"),
        ("Each Tablet Contains", "US-AMOUNT-HEADING"),
        ("Amount per 2 Tablets", "US-AMOUNT-HEADING"),
        ("+1 (202) 555-0147", "US-ADVERSE-EVENT-CONTACT"),
        ("PO Box 101, Example Cove, OR 97000", "US-ADVERSE-EVENT-CONTACT"),
    ],
)
def test_common_alternative_forms_are_recognized(text, rule_id):
    assert statuses(text)[rule_id] == "present"


def test_marketing_sentence_is_not_a_supplement_facts_heading():
    assert statuses("Read the Supplement Facts before use.")["US-FACTS-TITLE"] == "missing"

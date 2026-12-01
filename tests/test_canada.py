from pathlib import Path

import pytest

from supplement_label_check.canada import RULES
from supplement_label_check.rules import evaluate


INPUTS = Path(__file__).resolve().parents[1] / "examples" / "inputs"


def statuses(text):
    return {finding.rule.id: finding.status for finding in evaluate(text, RULES)}


def test_complete_sample_has_all_detectable_cues_and_requires_human_review():
    findings = statuses((INPUTS / "ca-complete.txt").read_text(encoding="utf-8"))
    assert "missing" not in findings.values()
    assert findings["CA-02"] == "present"
    assert findings["CA-10"] == "review"
    assert findings["CA-11"] == "review"
    assert findings["CA-13"] == "review"


def test_gap_sample_has_missing_identity_traceability_and_quantitative_cues():
    findings = statuses((INPUTS / "ca-gaps.txt").read_text(encoding="utf-8"))
    missing = {rule_id for rule_id, status in findings.items() if status == "missing"}
    assert {"CA-02", "CA-03", "CA-04", "CA-05", "CA-06", "CA-07", "CA-08", "CA-09", "CA-22"} == missing
    assert findings["CA-10"] == "review"


def test_french_headings_and_comma_decimal_are_detected():
    text = (
        "60 comprim\u00e9s\n"
        "NPN : 00000000\n"
        "Lot N42\n"
        "Date de p\u00e9remption : 2029-SE\n"
        "Info-produit\n"
        "Ingr\u00e9dients m\u00e9dicinaux\n"
        "Vitamine C (acide ascorbique) 100,5 mg par comprim\u00e9\n"
        "Usages : Aide au maintien d'une bonne sant\u00e9.\n"
        "Mode d\u2019emploi : Adultes, prendre 1 comprim\u00e9 par jour.\n"
        "Ingr\u00e9dients non m\u00e9dicinaux : Cellulose.\n"
        "Questions? https://sample.example\n"
    )
    findings = statuses(text)
    assert all(findings[f"CA-{number:02}"] == "present" for number in range(2, 10))
    assert findings["CA-22"] == "present"
    assert findings["CA-10"] == "review"


@pytest.mark.parametrize(
    "text,rule_id",
    [
        ("NPN\nExpiry 2029-09", "CA-02"),
        ("NPN: 000000000", "CA-02"),
        ("NPN: 00000000-12", "CA-02"),
        ("Lot\nExpiry 2029-09", "CA-04"),
        ("Lot No.", "CA-04"),
        ("Expiry: unknown", "CA-05"),
        ("Expiry: 2029-09-39", "CA-05"),
        ("Medicinal ingredients:\nDirections: Take 1 capsule.\nNet amount: 50 g", "CA-06"),
        ("Non-medicinal ingredients: Cellulose 5 mg", "CA-06"),
        ("Directions:\nUses: Helps maintain good health.\nNet amount: 50 g", "CA-07"),
        ("Directions:\n  Uses: A source of 50 g", "CA-07"),
        ("Questions?\nExpiry 2029-09", "CA-09"),
        ("Uses:\nWarnings: Keep out of reach.", "CA-22"),
    ],
)
def test_empty_headings_and_unrelated_values_are_missing(text, rule_id):
    assert statuses(text)[rule_id] == "missing"


@pytest.mark.parametrize("expiry", ["2029-09", "09/2029", "30-SE-2029", "2029 September"])
def test_recognized_expiry_date_forms(expiry):
    assert statuses(f"Expiry: {expiry}")["CA-05"] == "present"


def test_bilingual_ingredients_heading_with_amount_on_next_line():
    text = "Ingr\u00e9dients m\u00e9dicinaux / Medicinal ingredients\nVitamin C 100 mg"
    findings = statuses(text)
    assert findings["CA-06"] == "present"
    assert findings["CA-10"] == "review"


def test_homeopathic_product_number_is_a_cue_only():
    findings = statuses("DIN-HM 00000000")
    assert findings["CA-02"] == "present"
    assert findings["CA-13"] == "review"

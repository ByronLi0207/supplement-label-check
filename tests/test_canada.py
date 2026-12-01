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


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Directions:\n2 capsules daily", "missing"),
        ("Directions:\n2 capsules.", "missing"),
        ("Mode d\u2019emploi :\n\n2 comprim\u00e9s par jour", "missing"),
        ("Posologie\n2 comprim\u00e9s", "missing"),
        ("Medicinal ingredients:\nVitamin C\n100 mg per tablet", "missing"),
        ("2 capsules", "review"),
        ("60 mL", "review"),
        ("North Arc Vitamins\n60 capsules\nNPN 00000000", "present"),
        ("60 tablets / comprim\u00e9s\nNPN 00000000", "present"),
        ("Principal display panel:\n60 capsules", "present"),
        ("Directions:\n2 capsules.\nFront panel:\n60 capsules", "present"),
        ("Directions: Take 2 capsules.\nNet wt.: 50 g", "present"),
        ("Quantit\u00e9 nette / Net amount:\n45,5 g", "present"),
    ],
)
def test_net_amount_requires_package_context(text, expected):
    assert statuses(text)["CA-03"] == expected


@pytest.mark.parametrize(
    "ingredient_block",
    [
        "Medicinal ingredients\nVitamin C (ascorbic acid)\n100 mg per tablet",
        "Medicinal ingredients: Vitamin C\n100 mg per tablet",
        "Ingr\u00e9dients m\u00e9dicinaux\nVitamine C (acide ascorbique)\n100,5 mg par comprim\u00e9",
    ],
)
def test_medicinal_ingredient_quantity_can_be_wrapped(ingredient_block):
    assert statuses(ingredient_block)["CA-06"] == "present"


@pytest.mark.parametrize(
    "following_text",
    [
        "\n\n100 mg",
        "\n  Directions:\n  100 mg daily",
        "\nMode d\u2019emploi : 100 mg par jour",
        "\nNet weight: 100 mg",
        "\nOther information\n100 mg",
    ],
)
def test_ingredient_amount_stays_within_section_and_paragraph(following_text):
    assert statuses("Medicinal ingredients:\nVitamin C" + following_text)["CA-06"] == "missing"


def test_net_amount_and_ingredient_evidence_ranges_use_text_lines():
    text = "Net weight:\r\n50 g\r\nMedicinal ingredients\r\nVitamin C\r\n100 mg per tablet"
    by_id = {finding.rule.id: finding for finding in evaluate(text, RULES)}
    assert by_id["CA-03"].line_ranges == ((1, 2),)
    assert by_id["CA-06"].line_ranges == ((3, 5),)


@pytest.mark.parametrize(
    "panel_heading",
    ["Back panel:", "Side panel", "Information panel:", "Panneau arri\u00e8re:",
     "Panneau lat\u00e9ral", "Panneau d\u2019information", "Back panel / Panneau arri\u00e8re:"],
)
def test_non_front_panel_ends_implicit_net_and_ingredient_context(panel_heading):
    net_text = f"Front panel:\nNPN 00000000\n{panel_heading}\n2 capsules"
    ingredient_text = f"Medicinal ingredients\nVitamin C\n{panel_heading}\n100 mg"
    assert statuses(net_text)["CA-03"] == "missing"
    assert statuses(ingredient_text)["CA-06"] == "missing"


def test_explicit_net_declaration_on_back_does_not_supply_ingredient_amount():
    findings = statuses("Medicinal ingredients\nVitamin C\nBack panel:\nNet 100 mg")
    assert findings["CA-03"] == "present"
    assert findings["CA-06"] == "missing"
    assert findings["CA-12"] == "review"


def test_net_evidence_uses_earliest_eligible_declaration():
    text = "Face avant / Front panel:\n60 capsules\nBack panel:\nNet amount: 90 g"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-03")
    assert finding.status == "present"
    assert finding.line_ranges == ((2, 2),)


@pytest.mark.parametrize("contact", ["help.example@", "https://help.example@", "help.example-", "help.example.."])
def test_contact_rejects_incomplete_tokens(contact):
    assert statuses(f"Questions? {contact}")["CA-09"] == "missing"


@pytest.mark.parametrize(
    "contact", ["help.example.", "help@sample.example", "https://help.example/support", "T\u00e9l\u00e9phone : 613-555-0102"]
)
def test_contact_accepts_complete_tokens(contact):
    assert statuses(f"Questions?\n{contact}")["CA-09"] == "present"


@pytest.mark.parametrize(
    "text",
    [
        "Directions / Mode d'emploi\nAdults: take\n2 capsules daily.",
        "Posologie / Recommended dose: Adultes, prendre 2\ncomprim\u00e9s par jour.",
        "Directions: Adults: take\n2 capsules.",
    ],
)
def test_directions_support_wrapped_instructions(text):
    assert statuses(text)["CA-07"] == "present"


@pytest.mark.parametrize(
    "text",
    [
        "Directions: Bottle contains 60 capsules.",
        "Directions:\n60 capsules per bottle.",
        "Directions:\nTake as directed.\nEach bottle contains\n60 capsules.",
        "Posologie : 60 comprim\u00e9s par flacon.",
        "Directions: Adults take\nInformation panel:\n60 capsules daily.",
        "Mode d'emploi : Adultes, prendre 2\nPanneau lat\u00e9ral:\ncomprim\u00e9s par jour.",
    ],
)
def test_directions_stop_at_panel_or_package_counts(text):
    assert statuses(text)["CA-07"] == "missing"


@pytest.mark.parametrize(
    "heading", ["Recommended use / Utilisation recommand\u00e9e", "Utilisation | Uses", "Purpose / Usage recommand\u00e9"]
)
def test_common_bilingual_use_headings(heading):
    assert statuses(f"{heading}: Maintenance of good health.")["CA-22"] == "present"


def test_homeopathic_product_number_is_a_cue_only():
    findings = statuses("DIN-HM 00000000")
    assert findings["CA-02"] == "present"
    assert findings["CA-13"] == "review"

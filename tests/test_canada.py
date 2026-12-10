from pathlib import Path
from time import perf_counter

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


@pytest.mark.parametrize(
    "expiry",
    ["2029 January/ janvier", "January 2029 / janvier 2029", "août 2029 / August 2029"],
)
def test_bilingual_full_month_expiry_preserves_evidence(expiry):
    finding = next(finding for finding in evaluate(f"EXP {expiry}", RULES) if finding.rule.id == "CA-05")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 1),))


@pytest.mark.parametrize(
    "expiry",
    ["2029 January / février", "January 2029 / janvier 2028", "0000 January / janvier", "2029 January / January"],
)
def test_bilingual_full_month_expiry_requires_matching_dates(expiry):
    assert statuses(f"EXP {expiry}")["CA-05"] == "missing"


@pytest.mark.parametrize(
    "lot_heading", ["Lot No.:", "Lot", "N\u00b0 de lot :", "Lot Number / Num\u00e9ro de lot:"]
)
def test_wrapped_lot_codes_preserve_both_evidence_lines(lot_heading):
    text = f"{lot_heading}\n  QA-7"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-04")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 2),))


@pytest.mark.parametrize("date", ["2029-02-30", "2029-02-29", "30-FE-2029", "02-30-2029", "2029-02-300", "2029-02.30"])
def test_expiry_rejects_invalid_calendar_dates_and_incomplete_tokens(date):
    assert statuses(f"Expiry: {date}")["CA-05"] == "missing"


def test_wrapped_expiry_leap_day_preserves_evidence_lines():
    text = "Date de p\u00e9remption :\n2028-02-29"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-05")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 2),))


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
        "Medicinal ingredients\nVitamin C\n(100 mg per tablet)",
        "Ingr\u00e9dients m\u00e9dicinaux\nVitamine C (acide ascorbique)\n100,5 mg par comprim\u00e9",
    ],
)
def test_medicinal_ingredient_quantity_can_be_wrapped(ingredient_block):
    assert statuses(ingredient_block)["CA-06"] == "present"


@pytest.mark.parametrize(
    "quantity",
    ["0", "0.00", "0,00", "-10", "\u221210", "\u201110", "+10", "\u2212 10", "1/0", "1 / 0",
     "1 1/0", "0/2", "1 / 1 / 2", "1.5 / 0.5"],
)
def test_ingredient_and_dose_reject_invalid_full_quantity_tokens(quantity):
    ingredient = statuses(f"Medicinal ingredients:\nVitamin C {quantity} mg")
    dose = statuses(f"Directions: Take {quantity} capsules daily.")
    assert ingredient["CA-06"] == dose["CA-07"] == "missing"


@pytest.mark.parametrize(
    "text,rule_id,lines",
    [
        ("Medicinal ingredients\nVitamin C\n1/2\nmg per tablet", "CA-06", ((1, 4),)),
        ("Ingr\u00e9dients m\u00e9dicinaux / Medicinal ingredients\nVitamine C 0,5 mg", "CA-06", ((1, 2),)),
        ("Medicinal ingredients: Vitamin C 1 / 2 mg per tablet", "CA-06", ((1, 1),)),
        ("Directions: Use \u00bd teaspoon daily.", "CA-07", ((1, 1),)),
        ("Mode d'emploi / Directions\nAdultes : prendre\n1 1/2\ncuill\u00e8res par jour.", "CA-07", ((1, 4),)),
        ("Directions: Take 1/\n2 tablets daily.", "CA-07", ((1, 2),)),
        ("Directions: Take 0.5 mL daily.", "CA-07", ((1, 1),)),
    ],
)
def test_positive_amounts_preserve_the_complete_evidence_range(text, rule_id, lines):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == rule_id)
    assert (finding.status, finding.line_ranges) == ("present", lines)


@pytest.mark.parametrize("quantity", ["1 000", "1\u202f000", "1\u00a0000", "1 000,5"])
def test_positive_grouped_ingredient_quantities_are_detectable(quantity):
    assert statuses(f"Medicinal ingredients\nVitamin C {quantity} mg")["CA-06"] == "present"


@pytest.mark.parametrize(
    ("prefix", "suffix", "rule_id", "expected"),
    [
        ("Directions: Use", "", "CA-07", "missing"),
        ("Medicinal ingredients: Vitamin C", "", "CA-06", "missing"),
        ("Directions: Use", " and take 1 capsule.", "CA-07", "review"),
    ],
)
def test_grouped_numbers_without_a_unit_are_checked_promptly(prefix, suffix, rule_id, expected):
    text = prefix + " 120" * 3000 + suffix
    started = perf_counter()
    assert statuses(text)[rule_id] == expected
    assert perf_counter() - started < 3


@pytest.mark.parametrize("quantity", ["\u22121 500", "\u22121\u202f500", "-1\u00a0500", "0 000"])
def test_grouped_quantities_cannot_contribute_unsigned_or_positive_tails(quantity):
    ingredient = statuses(f"Medicinal ingredients\nVitamin C {quantity} mg")
    dose = statuses(f"Directions: Take {quantity} mg daily.")
    assert ingredient["CA-06"] == dose["CA-07"] == "missing"


@pytest.mark.parametrize(
    "heading", ["Other ingredients:", "Autres ingr\u00e9dients", "Autres ingr\u00e9dients / Other ingredients:",
                "Other non-medicinal ingredients:", "Autres ingr\u00e9dients non m\u00e9dicinaux:"]
)
def test_other_ingredients_heading_ends_medicinal_context(heading):
    text = f"Medicinal ingredients\nVitamin C\n{heading}\nCellulose 100 mg"
    assert statuses(text)["CA-06"] == "missing"


@pytest.mark.parametrize(
    "body", ["100 mg", "100 mg\n200 mg", "Vitamin C\nTotal per bottle: 100 mg", "Vitamin C\nTotal per bottle:\n100 mg",
             "Vitamine C\nTotal par flacon : 100 mg", "Vitamin C 100 mg per bottle"]
)
def test_ingredient_quantity_cues_need_a_specific_ingredient_amount(body):
    assert statuses(f"Medicinal ingredients\n{body}")["CA-06"] == "missing"


def test_named_medicinal_block_retains_qualified_quantity_before_other_ingredients():
    text = "Medicinal ingredients\nVitamin C 10 mg\nOther ingredients:\nCellulose 100 mg"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-06")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 2),))


@pytest.mark.parametrize("note", ["See reverse panel", "Refer to the back of the package", "Voir le panneau arri\u00e8re"])
def test_navigation_cannot_supply_an_ingredient_name(note):
    assert statuses(f"Medicinal ingredients\n{note}\n100 mg")["CA-06"] == "missing"


@pytest.mark.parametrize(
    "entry,last_line",
    [("Vitamin C 100 mg per kg of product", 2), ("Vitamin C 100 mg/kg", 2),
     ("Vitamin C 100 mg per 100 mL", 2), ("Vitamin C 100 mg\nper 100 mL", 3),
     ("Vitamine C 100 mg par kg de produit", 2), ("Vitamin C 10% w/w", 2),
     ("Vitamin C 100 mg per kilogram of product", 2), ("Vitamin C 20 mg in each 1 mL", 2),
     ("Vitamin C 20 mg\nin each 1 mL", 3), ("Vitamine C 20 mg dans chaque 1 mL", 2)],
)
def test_concentration_only_ingredient_amount_needs_review(entry, last_line):
    text = f"Medicinal ingredients\n{entry}"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-06")
    assert (finding.status, finding.line_ranges) == ("review", ((1, last_line),))


def test_per_capsule_ingredient_amount_can_follow_concentration():
    text = "Medicinal ingredients\nVitamin C 100 mg/kg\nVitamin D 10 mcg per capsule"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-06")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 3),))


@pytest.mark.parametrize("heading", ["Nutrition information:", "Nutrition Facts", "Renseignements nutritionnels :",
                                     "Tableau de la valeur nutritive"])
def test_nutrition_information_ends_medicinal_ingredient_context(heading):
    text = f"Medicinal ingredients\nVitamin C\n{heading}\n50 mg"
    assert statuses(text)["CA-06"] == "missing"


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


@pytest.mark.parametrize(
    "panel", ["Left panel:", "Right panel", "[Right panel]", "Panneau gauche:", "Face droite", "Panneau de droite"],
)
def test_left_and_right_panels_end_inherited_context(panel):
    inputs = {
        "CA-03": f"Front panel:\nNPN 00000000\n{panel}\n60 capsules",
        "CA-06": f"Medicinal ingredients\nVitamin C\n{panel}\n100 mg",
        "CA-07": f"Directions: Adults take\n{panel}\n2 capsules daily",
        "CA-22": f"Uses:\n{panel}\nGeneral information.",
    }
    assert {rule: statuses(text)[rule] for rule, text in inputs.items()} == dict.fromkeys(inputs, "missing")


@pytest.mark.parametrize("panel", ["Top panel:", "[Bottom panel]", "Panneau du dessus :", "Face inf\u00e9rieure :"])
def test_top_and_bottom_markers_bound_front_panel_and_ingredient_cues(panel):
    assert statuses(f"Front panel:\nNPN 00000000\n{panel}\n60 capsules")["CA-03"] == "missing"
    assert statuses(f"Medicinal ingredients\nVitamin C\n{panel}\n50 mg")["CA-06"] == "missing"


@pytest.mark.parametrize(
    "heading", ["Contraindications:", "Adverse reactions", "Precautions:", "Contre-indications:", "Effets ind\u00e9sirables"],
)
def test_risk_headings_bound_ingredient_and_use_sections(heading):
    ingredient = statuses(f"Medicinal ingredients\nVitamin C\n{heading}\nAvoid taking 100 mg.")
    use = statuses(f"Uses:\n{heading}\nDiscuss allergies before use.")
    assert ingredient["CA-06"] == use["CA-22"] == "missing"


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


@pytest.mark.parametrize(
    "text",
    [
        "Net quantity: 2 capsules per dose",
        "Net weight: 10 g per serving",
        "Net quantity: 2 capsules / serving",
        "Net weight: 10 g (per serving)",
        "Quantit\u00e9 nette : 2 comprim\u00e9s par dose",
        "Poids net / Net weight : 10 g pour chaque portion",
        "Net amount: 2 capsules\nper dosage unit",
        "Front panel:\n2 capsules\nper daily serving",
        "Net amount: 2 capsules\nper recommended daily dose",
        "Net amount: 2 capsules\nper daily\nserving",
        "Quantit\u00e9 nette : 2 comprim\u00e9s\npour chaque portion quotidienne",
    ],
)
def test_net_amount_rejects_per_dose_and_per_serving_declarations(text):
    assert statuses(text)["CA-03"] == "missing"


@pytest.mark.parametrize(
    "text",
    ["Net quantity: 0 capsules", "Front panel:\n0,00 mL",
     "Net volume: 0 mL (4 fl oz)", "Net volume: 0 mL / 0 fl oz"],
)
def test_net_amount_requires_primary_quantity_to_be_positive(text):
    assert statuses(text)["CA-03"] == "missing"


@pytest.mark.parametrize(
    "text,expected,lines",
    [
        ("Front panel:\n120 mL (4 fl oz)", "present", ((2, 2),)),
        ("Face avant / Front panel:\n120 mL (4 fl. oz.)", "present", ((2, 2),)),
        ("120 mL (4 fl oz)", "review", ((1, 1),)),
        ("Net volume:\n120 mL (4 fl oz)", "present", ((1, 2),)),
        ("Net volume: 120 mL per bottle", "present", ((1, 1),)),
        ("Volume net : 120 mL par flacon", "present", ((1, 1),)),
        ("Net amount: 2 capsules per dose\nNet amount: 60 capsules", "present", ((2, 2),)),
    ],
)
def test_net_amount_uses_complete_quantity_and_preserves_evidence(text, expected, lines):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-03")
    assert (finding.status, finding.line_ranges) == (expected, lines)


@pytest.mark.parametrize(
    "text,lines",
    [
        ("Net volume: 120 mL (0 fl oz)", ((1, 1),)),
        ("Front panel:\n120 mL\n(0 fl oz)", ((2, 3),)),
        ("Net volume: 120 mL\n(-4 fl oz)", ((1, 2),)),
        ("Net volume: 120 mL\n(\u22124 fl oz)", ((1, 2),)),
        ("Net volume: 120 mL\n(0 fl oz", ((1, 2),)),
        ("Net volume: 120 mL\n(1/0 fl oz)", ((1, 2),)),
    ],
)
def test_invalid_net_equivalents_need_review_with_their_primary_quantity(text, lines):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-03")
    assert (finding.status, finding.line_ranges) == ("review", lines)


def test_valid_wrapped_net_equivalent_preserves_the_complete_evidence_range():
    text = "Face avant / Front panel:\n120 mL\n(4 fl oz)"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-03")
    assert (finding.status, finding.line_ranges) == ("present", ((2, 3),))


@pytest.mark.parametrize(
    "text,expected,lines",
    [
        ("Net volume: 100 mL (20 fl oz)", "review", ((1, 1),)),
        ("Front panel:\n100 mL\n(20 fl oz)", "review", ((2, 3),)),
        ("Net volume: 100 mL\n/ 20 fl oz", "review", ((1, 2),)),
        ("Net volume: 100 mL /\n20 fl oz", "review", ((1, 2),)),
        ("Net volume: 100 mL (\n20 fl oz)", "review", ((1, 2),)),
        ("Net weight: 1 g (500 mg)", "review", ((1, 1),)),
        ("Net amount: 100 mL (100 g)", "review", ((1, 1),)),
        ("Net amount: 60 capsules / 30 g\u00e9lules", "review", ((1, 1),)),
        ("Net amount: 60 capsules / 60 g\u00e9lules", "present", ((1, 1),)),
        ("Net amount: 60 tablets / comprim\u00e9s", "present", ((1, 1),)),
        ("Net amount: 60 tablets / capsules", "review", ((1, 1),)),
        ("Net volume: 100 mL\n(20 fl oz", "review", ((1, 2),)),
        ("Net volume: 100 mL\n(20 fl oz\n)", "review", ((1, 3),)),
        ("Net volume: 100 mL\n/ 20 unknown units", "review", ((1, 2),)),
        ("Net volume: 100 mL\n/ 20", "review", ((1, 2),)),
        ("Net volume: 100 mL\n/", "review", ((1, 2),)),
        ("Net volume: 100 mL (", "review", ((1, 1),)),
        ("Volume net : 100 mL\n/ 3,5 oz liq", "present", ((1, 2),)),
        ("Volume net : 100 millilitres (3,5 onces fluides)", "present", ((1, 1),)),
        ("Net volume:\n120 mL\n/ 4 fl oz", "present", ((1, 3),)),
        ("Net volume: 120 mL / bottle", "present", ((1, 1),)),
        ("Front panel:\n100 mL\n/ 0 fl oz", "review", ((2, 3),)),
        ("Front panel:\n120 mL\n/ 4 fl oz per serving", "missing", ()),
        ("Front panel:\n100 mL (20 fl oz)\nBack panel:\nNet volume: 100 mL", "review", ((2, 2),)),
    ],
)
def test_net_amount_assesses_both_measurements_with_complete_evidence(text, expected, lines):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-03")
    assert (finding.status, finding.line_ranges) == (expected, lines)


@pytest.mark.parametrize(
    "text",
    [
        "Lot No. available on request",
        "Lot: pending",
        "N\u00b0 de lot : disponible sur demande",
        "Lot TBD",
        "Lot: see bottom of bottle",
        "Lot : voir sous le flacon",
        "Lot: code to be printed",
        "Lot: PLACEHOLDER",
        "Lot Number / Num\u00e9ro de lot: PLACEHOLDER",
    ],
)
def test_lot_placeholders_need_manual_review(text):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-04")
    assert (finding.status, finding.line_ranges) == ("review", ((1, 1),))


@pytest.mark.parametrize(
    "text", ["Lot number QA-7", "(L) 8089A", "N\u00b0 de lot ABC", "Lot TBD-42",
             "Lot Number / Num\u00e9ro de lot: QA-7", "Num\u00e9ro de lot | Lot Number : A17"]
)
def test_lot_code_remains_detectable(text):
    assert statuses(text)["CA-04"] == "present"


def test_bilingual_lot_heading_without_a_value_is_missing():
    assert statuses("Lot Number / Num\u00e9ro de lot:\nExpiry: 2029-09")["CA-04"] == "missing"


def test_lot_code_takes_precedence_over_placeholder():
    text = "Lot No. available on request\nBack panel:\nLot DEMO-C104"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-04")
    assert (finding.status, finding.line_ranges) == ("present", ((3, 3),))


@pytest.mark.parametrize("contact", ["help.example@", "https://help.example@", "help.example-", "help.example.."])
def test_contact_rejects_incomplete_tokens(contact):
    assert statuses(f"Questions? {contact}")["CA-09"] == "missing"


@pytest.mark.parametrize("text", ["Contactless.example", "Contactinformation.example", "Coordonn\u00e9esweb.example"])
def test_contact_heading_requires_a_delimiter(text):
    assert statuses(text)["CA-09"] == "missing"


@pytest.mark.parametrize(
    "heading", ["Contact information / Coordonn\u00e9es:", "Coordonn\u00e9es | Contact:", "Questions? / Coordonn\u00e9es:"]
)
def test_contact_accepts_delimited_bilingual_headings(heading):
    assert statuses(f"{heading}\nhelp.example")["CA-09"] == "present"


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
    ["Directions: Do not take 2 capsules.", "Directions:\nDo not exceed\n2 capsules daily.",
     "Directions: Never use 2 teaspoons or 5 mL.", "Mode d'emploi : Ne prenez pas 2 comprim\u00e9s.",
     "Directions: No more than 2 capsules.", "Mode d'emploi : Pas plus de 2 comprim\u00e9s."],
)
def test_negated_only_dose_needs_manual_review(text):
    assert statuses(text)["CA-07"] == "review"


def test_affirmative_dose_remains_detectable_after_a_negated_dose():
    text = "Directions:\nDo not exceed 4 capsules.\nTake 2 capsules daily."
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-07")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 3),))


@pytest.mark.parametrize(
    "text",
    ["Directions: Stop taking 2 capsules daily.", "Directions: Avoid taking 2 capsules daily.",
     "Directions: Contains 25 mg vitamin C.", "Directions: Take as directed. This bottle contains 60 capsules.",
     "Directions: Take as directed.\n60 capsules", "Mode d'emploi : Cessez de prendre 2 g\u00e9lules.",
     "Mode d'emploi : \u00c9vitez de prendre 2 g\u00e9lules."],
)
def test_dose_amount_without_affirmative_instructions_needs_manual_review(text):
    assert statuses(text)["CA-07"] == "review"


@pytest.mark.parametrize("text", ["Recommended dose: 2 capsules daily.", "Posologie :\n2 g\u00e9lules par jour.",
                                 "Directions: Adultes :\n2 g\u00e9lules par jour.",
                                 "Directions: To avoid stomach upset, take 2 capsules with food."])
def test_direct_bare_dose_remains_detectable(text):
    assert statuses(text)["CA-07"] == "present"


def test_dose_evidence_selects_the_affirmative_clause():
    text = "Directions:\nAvoid taking 2 capsules daily.\nAdults take a dose of 1 capsule daily."
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-07")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 3),))


@pytest.mark.parametrize(
    "text",
    ["Directions: Children should not take 2 capsules daily.", "Directions: Adults mustn't take 2 capsules daily.",
     "Directions: Adults cannot take 2 capsules daily.", "Directions: Most people use 2 tablets daily.",
     "Directions: Adults usually take 2 capsules daily.", "Directions: In trials, participants take 2 capsules daily.",
     "Mode d'emploi : Les enfants ne devraient pas prendre 2 g\u00e9lules.",
     "Mode d'emploi : Certains adultes prennent 2 g\u00e9lules."],
)
def test_modal_negation_and_descriptive_doses_need_manual_review(text):
    assert statuses(text)["CA-07"] == "review"


def test_affirmative_recommendation_wins_after_modal_negation():
    text = "Directions:\nChildren should not take 2 capsules daily.\nAdults should take 1 capsule daily."
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-07")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 3),))


@pytest.mark.parametrize(
    "directions",
    ["Mix 250 mL water with product before consumption.", "Mix 250 mL of cold water with the powder.",
     "Use 1 cup of juice to mix the powder.", "M\u00e9langez 250 mL d'eau avec le produit.",
     "Dissolvez le produit dans 250 mL de lait.", "Mix 250 mL of room-temperature water with the powder.",
     "Mix 250 mL of sparkling water with the powder.", "Mix 250 mL with the powder.",
     "M\u00e9langez 2 cuill\u00e8res \u00e0 th\u00e9 d'eau avec le produit.",
     "M\u00e9langez 2 cuill\u00e8res \u00e0 soupe de lait avec la poudre."],
)
def test_vehicle_amounts_cannot_supply_a_product_dose(directions):
    assert statuses(f"Directions: {directions}")["CA-07"] == "review"


@pytest.mark.parametrize(
    "text,last_line",
    [("Directions:\nMix 1 scoop of this product\nwith 250 mL water.", 2),
     ("Directions:\nMix 250 mL water with\n5 mL of product.", 3),
     ("Directions:\nTake 2 capsules\nwith 250 mL of water.", 2),
     ("Directions:\nMix 1 scoop of the powder\nwith 250 mL of sparkling water.", 2),
     ("Mode d'emploi :\nM\u00e9langez 1 cuill\u00e8re \u00e0 th\u00e9 de ce produit\navec de l'eau.", 2),
     ("Directions: Take 5 mL of milk thistle tincture.", 1),
     ("Directions: Take 5 mL water-soluble extract.", 1)],
)
def test_product_amount_owns_the_dose_in_dilution_directions(text, last_line):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-07")
    assert (finding.status, finding.line_ranges) == ("present", ((1, last_line),))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Directions: Take 1\u20132 capsules daily.", "present"),
        ("Directions: Take 1-2 capsules daily.", "present"),
        ("Directions: Adults should take 1 to 2 capsules daily.", "present"),
        ("Mode d'emploi : Adultes, prendre 0,5 \u00e0 1,5 mL par jour.", "present"),
        ("Directions: Take 2\u20131 capsules daily.", "missing"),
        ("Directions: Take 2 to 1 capsules daily.", "missing"),
        ("Directions: Take 1 100 to 900 mg daily.", "missing"),
        ("Directions: Take 1,100 to 900 mg daily.", "review"),
        ("Directions: Take 900 to 1,100 mg daily.", "review"),
        ("Directions: Take 1,100 to 2,200 mg daily.", "review"),
        ("Mode d'emploi : Prendre 0,500 \u00e0 1,5 mL par jour.", "present"),
        ("Directions: Take 0 to 2 capsules daily.", "missing"),
        ("Directions: Take 1 to -2 capsules daily.", "missing"),
        ("Directions: Children should not take 1\u20132 capsules daily.", "review"),
    ],
)
def test_direction_ranges_need_positive_ordered_endpoints_and_affirmative_context(text, expected):
    assert statuses(text)["CA-07"] == expected


def test_wrapped_dose_range_preserves_both_evidence_lines():
    text = "Directions: Take\n1\u2013\n2 capsules daily."
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-07")
    assert (finding.status, finding.line_ranges) == ("present", ((1, 3),))


@pytest.mark.parametrize(
    "text",
    [
        "Directions: Use 2 teaspoons daily.",
        "Directions:\nUse 2 teaspoons daily.",
        "Directions / Mode d'emploi: Use 2 teaspoons daily.",
        "Mode d'emploi : Utilisez 2 cuill\u00e8res \u00e0 th\u00e9 par jour.",
    ],
)
def test_direction_imperative_is_prose_not_a_use_heading(text):
    assert statuses(text)["CA-07"] == "present"


@pytest.mark.parametrize(
    "storage_heading",
    ["Storage:", "Storage instructions", "Conservation :", "Conditions d'entreposage / Storage conditions:"],
)
def test_storage_ends_ingredient_section(storage_heading):
    text = f"Medicinal ingredients\nVitamin C\n{storage_heading}\nStore samples with 100 mg desiccant."
    assert statuses(text)["CA-06"] == "missing"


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


@pytest.mark.parametrize(
    "text",
    [
        "Recommended use: Do not use if pregnant.",
        "Recommended use: Do not use in pregnancy or during breastfeeding.",
        "Uses: None. Do not use if pregnant.",
        "Uses: Warnings: Keep out of reach of children.",
        "Uses: Consult a health care practitioner before use if pregnant.",
        "Uses: See back panel for use.",
        "Uses: - Please see the package insert.",
        "Uses: For adults only.",
        "Uses: Children should not use this product.",
        "Purpose: No recommended use.",
        "Uses: This product is not intended to diagnose any disease.",
        "Uses: Helps no one.",
        "Supports nothing.",
        "Uses:\nSee the back panel.\nUse only as directed.",
        "Recommended use / Utilisation recommand\u00e9e: Voir le panneau arri\u00e8re.",
        "Utilisation recommand\u00e9e : Ne pas utiliser pendant la grossesse.",
        "Utilisation recommand\u00e9e : Les enfants ne doivent pas utiliser ce produit.",
        "Usages : Ce produit n\u2019est pas destin\u00e9 \u00e0 traiter une maladie.",
        "Usages : Aucune utilisation recommand\u00e9e.",
    ],
)
def test_use_cue_requires_indication_beyond_warning_or_navigation(text):
    assert statuses(text)["CA-22"] == "missing"


@pytest.mark.parametrize(
    "text,lines",
    [
        ("Uses: Helps maintain good health. Do not use if pregnant.", ((1, 1),)),
        ("Uses: Do not use if pregnant. Helps maintain good health.", ((1, 1),)),
        ("Uses: Warning: Keep out of reach of children. Helps maintain good health.", ((1, 1),)),
        ("Uses:\nDo not use if pregnant.\nHelps maintain good health.", ((1, 3),)),
        ("Uses: For relief of occasional discomfort; do not use if pregnant.", ((1, 1),)),
        ("Usage recommand\u00e9 : Ne pas utiliser pendant la grossesse. Aide \u00e0 maintenir la sant\u00e9.", ((1, 1),)),
    ],
)
def test_genuine_use_remains_a_cue_when_a_warning_is_also_listed(text, lines):
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "CA-22")
    assert (finding.status, finding.line_ranges) == ("present", lines)


def test_homeopathic_product_number_is_a_cue_only():
    findings = statuses("DIN-HM 00000000")
    assert findings["CA-02"] == "present"
    assert findings["CA-13"] == "review"

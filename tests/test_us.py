from pathlib import Path
from time import perf_counter

import pytest

from supplement_label_check.rules import evaluate
from supplement_label_check.us import RULES, evaluate_transcript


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


def test_us_screens_iron_warning_and_claim_text():
    text = (
        "Iron and Ashwagandha Dietary Supplement\n"
        "60 Capsules\n"
        "Clinically proven to cure anxiety and insomnia.\n"
        "Supports normal energy metabolism.\n"
        "Supplement Facts\n"
        "Serving Size: 2 Capsules\n"
        "Amount Per Serving\n"
        "Iron (as ferrous bisglycinate) 18 mg 100%\n"
        "Ashwagandha root extract 300 mg\n"
        "Directions: Take 3 capsules daily\n"
        "Keep out of reach of children.\n"
    )
    findings = {finding.rule.id: (finding.status, finding.line_ranges) for finding in evaluate_transcript(text)}
    assert {key: findings.get(key) for key in (
        "US-IRON-WARNING", "US-STRUCTURE-FUNCTION-DISCLAIMER", "US-DISEASE-CLAIM",
    )} == {
        "US-IRON-WARNING": ("missing", ((8, 8),)),
        "US-STRUCTURE-FUNCTION-DISCLAIMER": ("missing", ((4, 4),)),
        "US-DISEASE-CLAIM": ("review", ((3, 3),)),
    }

    complete = text.replace("Clinically proven to cure anxiety and insomnia.\n", "").replace(
        "energy metabolism.\n",
        "energy metabolism. This statement has not been evaluated by the Food and Drug Administration.\n"
        "This product is not intended to diagnose, treat, cure, or prevent any disease.\n",
    ).replace(
        "Keep out of reach of children.",
        "WARNING: Accidental overdose of iron-containing products is a leading cause of fatal poisoning "
        "in children under 6. Keep this product out of reach of children.\n"
        "In case of accidental overdose, call a doctor or poison control center immediately.",
    )
    findings = {finding.rule.id: finding.status for finding in evaluate_transcript(complete)}
    assert findings["US-IRON-WARNING"] == "present"
    assert "US-STRUCTURE-FUNCTION-DISCLAIMER" not in findings
    assert "US-DISEASE-CLAIM" not in findings

    claims = "Do not use if seal is broken\nTreats diabetes.\nMay help maintain healthy energy."
    findings = {finding.rule.id: finding.line_ranges for finding in evaluate_transcript(claims)}
    assert findings["US-DISEASE-CLAIM"] == ((2, 2),)
    assert findings["US-STRUCTURE-FUNCTION-DISCLAIMER"] == ((3, 3),)


def test_dsld_vegetable_capsule_net_quantity():
    assert statuses("120 Vegetable Capsule(s)")["US-NET-QUANTITY"] == "present"


def test_dsld_vegetable_capsule_serving_size():
    text = "Supplement Facts\nServing Size: 2 Vegetable Capsule(s)\nServings per Container: 60"
    assert statuses(text)["US-SERVING-SIZE"] == "present"


@pytest.mark.parametrize(("package", "serving", "status", "lines"), [
    ("60 Capsules", "500 mg", "review", ((2, 2), (4, 4))),
    ("120 Vegetarian Capsules", "1000 mg", "review", ((2, 2), (4, 4))),
    ("Net Contents 120 Vegan Capsules", "1000 mg", "review", ((2, 2), (4, 4))),
    ("Net Contents 60 Tablets", "5 mL", "review", ((2, 2), (4, 4))),
    ("60 Capsules", "1 capsule (500 mg)", "present", ((4, 4),)),
    ("60 Capsules", "500 mg (1 capsule)", "present", ((4, 4),)),
    ("Net Weight 30 g", "500 mg", "present", ((4, 4),)),
    ("30 Packets", "5 g", "present", ((4, 4),)),
])
def test_serving_size_reviews_measurement_only_for_counted_forms(package, serving, status, lines):
    text = (
        f"Dietary Supplement\n{package}\nSupplement Facts\nServing Size {serving}\n"
        "Amount Per Serving\nDirections: Take 2 capsules with a meal.\n"
    )
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-SERVING-SIZE")
    assert finding.status == status
    assert finding.line_ranges == lines


@pytest.mark.parametrize("preamble", ["", "Other Ingredients: Gelatin.\nSuggested Use: Take 1 softgel daily.\n"])
@pytest.mark.parametrize("separator", [", ", "; ", "\n"])
def test_paired_identity_and_net_quantity_keep_their_own_evidence(preamble, separator):
    text = f"{preamble}Dietary Supplement{separator}100 Softgels\nProduct code 12345"
    findings = {finding.rule.id: finding for finding in evaluate(text, RULES)}
    identity_line = preamble.count("\n") + 1
    quantity_line = identity_line + separator.count("\n")
    for rule_id, line in (("US-IDENTITY", identity_line), ("US-NET-QUANTITY", quantity_line)):
        assert findings[rule_id].status == "present"
        assert findings[rule_id].line_ranges == ((line, line),)


@pytest.mark.parametrize("wording", [
    "[Back Panel]\nDietary Supplement, 100 Softgels",
    "[Back Panel]\nDietary Supplement\n100 Softgels",
    "As a dietary supplement, 2 softgels",
    "Dietary Supplement, 2 softgels per dose",
    "Dietary Supplement, 2 softgels\nper dose",
])
def test_late_paired_declarations_exclude_nonfront_panels_and_doses(wording):
    results = statuses(f"Directions: Take one softgel daily.\n{wording}")
    assert results["US-IDENTITY"] == results["US-NET-QUANTITY"] == "missing"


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
        ("Bee pollen supplement", "US-IDENTITY"),
        ("Fable Ridge Vitamin C Dietary Supplement", "US-IDENTITY"),
        ("60 Capsules", "US-NET-QUANTITY"),
        ("Directions:\nTake one.\n\nFront Panel:\n60 Capsules", "US-NET-QUANTITY"),
        ("Net wt. 5.2 oz (147 g)", "US-NET-QUANTITY"),
        ("Net wt:\n0.75 lb (340 g)", "US-NET-QUANTITY"),
        ("Net 32 fl oz (1 qt)", "US-NET-QUANTITY"),
        ("6 oz Net wt. (170 g)", "US-NET-QUANTITY"),
        ("Front Panel:\n120 mL (4 fl oz)", "US-NET-QUANTITY"),
        ("Front Panel:\n120 mL\n/ 4 fl oz", "US-NET-QUANTITY"),
        ("Net Contents: 120 mL /\n4 fl oz", "US-NET-QUANTITY"),
        ("Net Wt. 100 g (5 g each)", "US-NET-QUANTITY"),
        ("60 capsules per bottle", "US-NET-QUANTITY"),
        ("Net Contents: 20 capsules per box", "US-NET-QUANTITY"),
        ("Net Contents: 2 packets (10 g each)", "US-NET-QUANTITY"),
        ("Net wt. 5.2 oz\n(147 g)", "US-NET-QUANTITY"),
        ("Net wt. 1 1/2 oz (42.5 g)", "US-NET-QUANTITY"),
        ("Supplement Facts; Serv size 2 tablets", "US-SERVING-SIZE"),
        ("Supplement Facts\nEach Tablet Contains", "US-AMOUNT-HEADING"),
        ("Supplement Facts\nAmount per 2 Tablets", "US-AMOUNT-HEADING"),
        ("Supplement Facts: Serving Size 2 Capsules", "US-SERVING-SIZE"),
        ("Supplement Facts Serving Size: 1 level scoop (5 g)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size:\n1 rounded scoop (5 g)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 0.5 mL", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size ½ teaspoonful", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 tsp.", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 packet (5 g) per serving", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 capsule (about 500 mg)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 tsp. (10 mL)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 gram (1000 mg)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 gram (950 mg)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 fl oz (30 mL)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 oz (28 g)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 tbsp (30 mL)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1 scoop\n(5 g)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 capsules / 1 packet", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 capsules / 2 capsule", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1/2 tablet (0.5 tablets)", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 1,000 drops / 1000 drops", "US-SERVING-SIZE"),
        ("Supplement Facts\nServing Size 2 capsules Servings Per Container: 30", "US-SERVING-SIZE"),
        ("[Front panel]\nVitamin C Supplement", "US-IDENTITY"),
        ("[Front panel]\n120 mL (4 fl oz)", "US-NET-QUANTITY"),
        ("Supplement Facts | Amount per 2 Capsules", "US-AMOUNT-HEADING"),
        ("Supplement Facts:\nAmount Per Serving     % DV", "US-AMOUNT-HEADING"),
        ("Supplement Facts:\nDietary Ingredient | Amount per 2 capsules | % Daily Value", "US-AMOUNT-HEADING"),
        ("Supplement Facts:\nIngredients  Amount Per Serving    % DV", "US-AMOUNT-HEADING"),
        ("Supplement Facts:\nEach Tablet Contains:     Percent Daily Value", "US-AMOUNT-HEADING"),
        ("To report a serious adverse event, call +1 (202) 555-0147", "US-ADVERSE-EVENT-CONTACT"),
        ("Adverse event reporting:\nPhone: (202) 555-0147", "US-ADVERSE-EVENT-CONTACT"),
        ("Adverse event reporting:\nTelephone: (202) 555-0147", "US-ADVERSE-EVENT-CONTACT"),
        ("Report adverse events to:\nPO Box 101, Example Cove, OR 97000", "US-ADVERSE-EVENT-CONTACT"),
        (
            "Report adverse events to:\n"
            "PO Box 101\nExample Cove, OR 97000",
            "US-ADVERSE-EVENT-CONTACT",
        ),
        (
            "Report adverse events by mail to:\n"
            "101 Example Orchard Way\nSuite 2B\nExample Cove, OR 97000",
            "US-ADVERSE-EVENT-CONTACT",
        ),
        ("To report side effects, call (202) 555-0147.", "US-ADVERSE-EVENT-CONTACT"),
        (
            "To report adverse events, call (202) 555-0147. "
            "Do not take this product if you are unsure; ask a doctor about adverse events.",
            "US-ADVERSE-EVENT-CONTACT",
        ),
    ],
)
def test_common_alternative_forms_are_recognized(text, rule_id):
    assert statuses(text)[rule_id] == "present"


def test_marketing_sentence_is_not_a_supplement_facts_heading():
    assert statuses("Read the Supplement Facts before use.")["US-FACTS-TITLE"] == "missing"


@pytest.mark.parametrize(
    "text",
    [
        "Do not use this supplement.",
        "Ask a doctor before taking this dietary supplement.",
        "Directions:\nAdults should take this supplement.",
        "Directions:\nNever take a dietary supplement.",
        "Not A Dietary Supplement",
        "Fable Ridge is not a dietary supplement.",
        "Back Panel:\nA dietary supplement",
        "Left Panel:\nA dietary supplement",
        "Right Panel:\nA dietary supplement",
    ],
)
def test_usage_statements_are_not_identity_cues(text):
    assert statuses(text)["US-IDENTITY"] == "missing"


def test_long_indentation_keeps_identity_rejection_and_line_evidence():
    text = f"{' ' * 32768}No identity here.\n{' ' * 32768}Vitamin C Supplement"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-IDENTITY")
    assert finding.status == "present"
    assert finding.line_ranges == ((2, 2),)


@pytest.mark.parametrize("heading", ["Directions:", "Suggested Use", "Recommended dosage:", "Warning:"])
def test_bare_dosage_in_the_body_is_not_package_quantity(heading):
    text = f"Vitamin C Supplement\n{heading}\nFor adults, take\n2 capsules."
    assert statuses(text)["US-NET-QUANTITY"] == "missing"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("+1 (202) 555-0147", "review"),
        ("PO Box 101, Example Cove, OR 97000", "review"),
        ("Wholesale orders only, call (202) 555-0147.", "missing"),
        ("Wholesale orders:\nPhone: (202) 555-0147", "missing"),
        ("Adverse events will be reviewed. Wholesale orders: (202) 555-0147", "missing"),
        ("Call your doctor at (202) 555-0147 for side-effect advice.", "review"),
        ("Call (202) 555-0147 for advice about side effects.", "review"),
        ("For adverse events, call (202) 555-0147.", "review"),
        ("Adverse events: (202) 555-0147.", "review"),
        ("To report adverse events, call your doctor at (202) 555-0147.", "review"),
        ("To report adverse events, phone clinician at (202) 555-0147.", "review"),
        ("Report adverse events to your health-care provider at (202) 555-0147.", "review"),
        ("Report adverse events to FDA MedWatch at (202) 555-0147.", "review"),
        ("Report adverse events to the health department at (202) 555-0147.", "review"),
        ("To report adverse events, call your local hospital at (202) 555-0147.", "review"),
        ("Report adverse events to Example Harbor Hospital at (202) 555-0147.", "review"),
        ("For adverse event reporting, call (202) 555-0147 (registered nurse).", "review"),
        ("For adverse event reporting, call a registered nurse at (202) 555-0147.", "review"),
        ("To report adverse events, do not call (202) 555-0147.", "review"),
        ("To report adverse events, don't dial our number at (202) 555-0147.", "review"),
        ("To report adverse events, never call:\n(202) 555-0147.", "review"),
        (
            "To report adverse events, call (202) 555-0147. "
            "For product questions, do not call (202) 555-0148.",
            "present",
        ),
        ("To report adverse events, call (202) 555-0147. Do not call this number.", "review"),
        ("Do not use this phone to report adverse events: (202) 555-0147.", "review"),
        # Ofcom reserves London 020 7946 0000-0999 for drama.
        ("To report adverse events, telephone +44 20 7946 0123.", "review"),
        ("To report adverse events, call +1 (604) 555-0147.", "review"),
        # Somos lists the 888-555 block as closed.
        ("To report adverse events, call (888) 555-0147.", "review"),
        ("To report adverse events outside the U.S. only, call (604) 555-0147.", "review"),
        ("To report adverse events, call (604) 555-0147 (Canada only).", "review"),
        (
            "Report adverse events to:\nPO Box 101\nExample Cove, BC V0V 0V0\n"
            "Manufactured in Example Cove, OR 97000",
            "missing",
        ),
        (
            "Report adverse events to:\nPO Box 101, Example Cove, BC V0V 0V0\n"
            "Manufactured by Fable Ridge Demo LLC\n101 Example Orchard Way, Example Cove, OR 97000",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147. Canadian customers only.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "This number is for Canadian customers only.",
            "review",
        ),
        (
            "To report adverse events, call +1 (202) 555-0147.\n"
            "Canadian customers only: 202-555-0147.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "Canadian customers only: (604) 555-0147.",
            "present",
        ),
        ("For adverse events, write to the UK office.", "review"),
        ("Do not report adverse events to this distributor.", "review"),
        ("Adverse event reporting (sales only): (202) 555-0147.", "review"),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "Do not use (202) 555-0147 to report adverse events.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "Do not report adverse events to this number.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147. "
            "Do not report adverse events to this number.",
            "review",
        ),
        (
            "To report adverse events, call +1 (202) 555-0147. "
            "For wholesale orders only, call 202-555-0147.",
            "review",
        ),
        (
            "Report adverse events to 101 Example Orchard Way, Example Cove, OR 97000.\n"
            "Wholesale orders only: 101 Example Orchard Way\nExample Cove OR 97000",
            "review",
        ),
        (
            "Report adverse events to P.O. Box 101, Example Cove, OR 97000.\n"
            "Wholesale orders only: PO Box 101\nExample Cove OR 97000",
            "review",
        ),
        (
            "Report adverse events to 101 Example Orchard Way, Example Cove, OR 97000.\n"
            "Wholesale orders only: 102 Example Orchard Way\nExample Cove OR 97000",
            "present",
        ),
        (
            "Wholesale orders only:\nTelephone: 202-555-0147\n"
            "To report adverse events, call (202) 555-0147.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "This number is for wholesale orders only.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147; "
            "the same telephone number is restricted to wholesale orders.",
            "review",
        ),
        (
            "To report adverse events, call (202) 555-0147. "
            "For wholesale orders only, call (202) 555-0148. "
            "This number is intended for wholesale orders only.",
            "present",
        ),
        (
            "To report adverse events, call (202) 555-0147.\n"
            "For wholesale orders only, call (202) 555-0148.",
            "present",
        ),
        (
            "To report adverse events, call (202) 555-0147. "
            "The same phone number may also be used for wholesale orders.",
            "present",
        ),
    ],
)
def test_adverse_event_contact_checks_the_report_purpose(text, expected):
    assert statuses(text)["US-ADVERSE-EVENT-CONTACT"] == expected


def test_contextual_cue_ranges_point_to_the_actual_evidence():
    text = (
        "Directions:\n2 capsules.\n\n"
        "Front Panel:\n60 Capsules\n\n"
        "Adverse-event reporting:\nCall (202) 555-0147\n"
    )
    findings = {finding.rule.id: finding for finding in evaluate(text, RULES)}
    assert findings["US-NET-QUANTITY"].line_ranges == ((5, 5),)
    assert findings["US-ADVERSE-EVENT-CONTACT"].line_ranges == ((7, 8),)


@pytest.mark.parametrize(
    "heading",
    [
        "Directions:", "Back Panel", "Side Panel", "Information Panel:", "Left Panel:", "Right Panel:",
        "[Back Panel]", "[Left Panel]:", "[Right Panel:]", "[Front Panel]", "Top Panel:", "[Bottom Panel]",
    ],
)
def test_facts_cues_do_not_cross_panel_or_section_boundaries(heading):
    results = statuses(f"Supplement Facts\n{heading}\nServing Size 2 Capsules\nAmount Per Serving")
    assert results["US-FACTS-TITLE"] == "present"
    assert results["US-SERVING-SIZE"] == results["US-AMOUNT-HEADING"] == "missing"


def test_first_facts_section_cannot_borrow_from_a_second_section():
    results = statuses(
        "Supplement Facts: Serving Size 2 Capsules; Directions: Take one.\n"
        "Back Panel:\nSupplement Facts\nAmount Per Serving"
    )
    assert results["US-SERVING-SIZE"] == "present"
    assert results["US-AMOUNT-HEADING"] == "missing"


def test_facts_prose_does_not_close_the_first_section():
    text = "Supplement Facts\nSupplement Facts are printed below\nServing Size 2 Capsules\nAmount Per Serving"
    results = statuses(text)
    assert results["US-SERVING-SIZE"] == results["US-AMOUNT-HEADING"] == "present"


@pytest.mark.parametrize(
    "daily_note",
    ["Multiply amounts by 3 for total daily amount", "Total daily amount: 3 caplets per day"],
    ids=["multiply-amounts", "total-daily-amount"],
)
def test_serving_size_accepts_cfr_daily_amount_notes(daily_note):
    text = (
        f"Supplement Facts\nServing Size: 1 Caplet ({daily_note})\n"
        "Amount Per Serving\nDirections: Take 1 caplet three times daily."
    )
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-SERVING-SIZE")
    assert finding.status == "present"
    assert finding.line_ranges == ((2, 2),)


@pytest.mark.parametrize(
    "first,second,expected",
    [
        ("2 capsules", "6 capsules", "review"),
        ("1 capsule", "1 tablet", "review"),
        ("2 tsp.", "10 mL", "present"),
        ("2 capsules", "2 capsules", "present"),
        ("5 mL", "10 mL", "review"),
        ("1/2 tablet", "0.5 tablets", "present"),
        ("1 capsule (500 mg)", "1 capsule (1 g)", "review"),
        ("1 capsule (500 mg)", "0.5 grams", "present"),
        ("0.5 grams", "1 capsule (500 mg)", "present"),
        ("1 capsule (500 mg)", "2 capsules (500 mg)", "review"),
    ],
)
def test_duplicate_serving_sizes_compare_within_first_section(first, second, expected):
    text = f"Supplement Facts\nServing Size {first}\nServing Size {second}\n[Back Panel]\nServing Size 12 Capsules"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-SERVING-SIZE")
    assert finding.status == expected
    assert finding.line_ranges == (((2, 2), (3, 3)) if expected == "review" else ((2, 2),))


def test_duplicate_serving_sizes_check_conflict_between_later_units():
    text = "Supplement Facts\nServing Size 1000 mg\nServing Size 0.96 g\nServing Size 0.00103 kg"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-SERVING-SIZE")
    assert finding.status == "review"
    assert finding.line_ranges == ((3, 3), (4, 4))


def test_standalone_nutrition_rows_do_not_supply_facts_cues():
    results = statuses("Serving Size 2 Capsules\nAmount Per Serving")
    assert results["US-SERVING-SIZE"] == results["US-AMOUNT-HEADING"] == "missing"


@pytest.mark.parametrize("pointer", ["Supplement Facts: see back panel", "Supplement Facts:\nSee the back panel"])
def test_first_facts_section_skips_a_panel_pointer(pointer):
    text = f"{pointer}\n[Back Panel]\nSupplement Facts: Serving Size 2 Capsules\nAmount Per Serving"
    findings = {finding.rule.id: finding for finding in evaluate(text, RULES)}
    title_line = pointer.count("\n") + 3
    assert findings["US-FACTS-TITLE"].line_ranges == ((title_line, title_line),)
    assert findings["US-SERVING-SIZE"].line_ranges == ((title_line, title_line),)
    assert findings["US-AMOUNT-HEADING"].line_ranges == ((title_line + 1, title_line + 1),)


def test_facts_pointer_alone_does_not_supply_the_title():
    assert statuses("Supplement Facts: see back panel")["US-FACTS-TITLE"] == "missing"


@pytest.mark.parametrize(
    "heading",
    [
        "Ingredients", "Ingredients:", "Ingredients:\nVitamin C 90 mg",
        "Ingredients:\nVitamin C\n90 mg", "Ingredients:\nVitamin C 100%", "Ingredients:\n% Daily Value",
    ],
)
def test_standalone_ingredient_column_keeps_facts_section_open(heading):
    text = f"Supplement Facts\nServing Size 2 Capsules\n{heading}\nAmount Per Serving"
    assert statuses(text)["US-AMOUNT-HEADING"] == "present"


def test_padded_blank_ingredient_line_keeps_facts_section_open():
    text = f"Supplement Facts\nServing Size 2 Capsules\nIngredients:\n{' ' * 1024}\nAmount Per Serving"
    started = perf_counter()
    assert statuses(text)["US-AMOUNT-HEADING"] == "present"
    assert perf_counter() - started < 3


@pytest.mark.parametrize(
    "heading",
    [
        "Other ingredients:", "Ingredients: Microcrystalline cellulose",
        "Ingredients:\nMicrocrystalline cellulose, vegetable cellulose.",
        "Ingredients:\n\nMicrocrystalline cellulose",
    ],
)
def test_actual_ingredient_list_ends_facts_section(heading):
    text = f"Supplement Facts\n{heading}\nAmount Per Serving"
    assert statuses(text)["US-AMOUNT-HEADING"] == "missing"


def test_net_quantity_uses_earliest_sufficient_front_panel_evidence():
    text = "Front Panel:\n60 Capsules\nNet Wt. 5.2 oz (147 g)"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-NET-QUANTITY")
    assert finding.status == "present"
    assert finding.line_ranges == ((2, 2),)


def test_unqualified_front_panel_weight_needs_review():
    assert statuses("Front Panel:\n12 oz (340 g)")["US-NET-QUANTITY"] == "review"
    assert statuses("Front Panel:\n12 oz (340 g)\nNet Wt. 5.2 oz (147 g)")["US-NET-QUANTITY"] == "present"


@pytest.mark.parametrize(
    "wording",
    [
        "Net quantity: 2 capsules per dose",
        "Net Wt. 10 g per serving",
        "Net Wt. 10 g (0.35 oz) per serving",
        "Net Wt. 10 g\nper serving",
        "120 mL (4 fl oz) per dose",
        "4 fl oz per serving",
        "2 capsules\nper daily serving",
        "Net Wt. 10 g\n(0.35 oz)\nper daily serving",
        "Net quantity: 2 capsules; per dose",
    ],
)
def test_per_dose_amounts_do_not_supply_net_quantity(wording):
    assert statuses(f"Front Panel:\n{wording}")["US-NET-QUANTITY"] == "missing"


@pytest.mark.parametrize(
    "wording",
    [
        "0 capsules", "0.0 mL", "0/2 tablets", "1/0 tablets", "2 capsules per container",
        "2 capsules / bottle", "2 capsules\nper bottle", "2 capsules (5 g)\nper bottle",
        "2 capsules;\nper bottle",
        "2 tsp. per container", "2 tbsp.\nper bottle", "2 tsp. (10 mL) per package",
        "20 capsules per box", "20 capsules per boxes", "60 capsules per jar", "30 capsules / pouch",
        "20 capsules (5 g) per packet", "2 tsp.\nper pouch",
        "1 capsule (0 g)", "1 capsule (-2 g)", "1 capsule (−2 g)", "1 capsule (1/0 g)",
        "1 capsule (two g)", "1 capsule (5.0.1 g)", "1 capsule (2)", "1 capsule (2 g",
        "1 capsule\n(−2 g)", "1 capsule / 0 g", "1 capsule\n(0 g)",
    ],
)
def test_invalid_serving_amounts_do_not_supply_serving_size(wording):
    assert statuses(f"Supplement Facts\nServing Size {wording}")["US-SERVING-SIZE"] == "missing"


@pytest.mark.parametrize(
    "wording",
    [
        "2 tablets (3 capsules)", "1 capsule / 2 capsules", "1.5 scoops\n(2 scoops)", "1 soft gelcap / 2 softgels",
        "1 gram (2 g)", "5 mL (10 mL)", "1 gram (500 mg)", "1 gram (949 mg)",
        "1 gram (0.99 g)", "2 teaspoons (20 mL)", "1 fl oz (60 mL)",
    ],
)
def test_conflicting_serving_equivalents_need_review(wording):
    text = f"Supplement Facts\nServing Size {wording}"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-SERVING-SIZE")
    assert finding.status == "review"
    assert finding.line_ranges == ((2, text.count("\n") + 1),)


@pytest.mark.parametrize(
    "wording",
    [
        "0 capsules", "1/0 fl oz", "0 g (0 oz)", "Net: 0 g (0 oz)", "Net Wt. −10 g", "Net Wt. 1/0 g",
    ],
)
def test_invalid_declared_measures_do_not_supply_a_net_cue(wording):
    assert statuses(f"Front Panel:\n{wording}")["US-NET-QUANTITY"] == "missing"


@pytest.mark.parametrize(
    "wording",
    [
        "100 mL (20 fl oz)", "100 mL\n(20 fl oz)", "100 mL\n/ 20 fl oz",
        "Net Contents: 100 mL (20 fl oz)", "Net Contents: 100 mL /\n20 fl oz",
        "Net Wt. 100 g (0.5 oz)", "4 fl oz (12 mL)",
        "Net Contents: 100 mL (28 g)", "Net Wt. 100 g\n/ 50 mL",
        "Net: 10 g (0 oz)", "120 mL (1/0 fl oz)", "Net Wt. 10 g\n(-2 oz)",
        "Net Wt. 10 g\n(−2 oz)", "Net Wt. 10 g\n(0 oz)", "Net Wt. 10 g\n(2.1.2 oz)",
        "Net Wt. 10 g\n(two oz)", "60 capsules\n(-1 g)", "Net Wt. 10 g\n/ -2 oz",
        "Net Wt. 10 g\n/ 2.1.2 oz", "Net Wt. 10 g\n/ 0 oz",
    ],
)
def test_conflicting_net_equivalents_keep_complete_review_evidence(wording):
    text = f"Front Panel:\n{wording}"
    finding = next(finding for finding in evaluate(text, RULES) if finding.rule.id == "US-NET-QUANTITY")
    assert finding.status == "review"
    assert finding.line_ranges == ((2, text.count("\n") + 1),)


@pytest.mark.parametrize(
    "panel",
    ["Left Panel", "Right Panel", "[Back Panel]", "[Left Panel:]", "[Right Panel]", "Top Panel", "[Bottom Panel]"],
)
@pytest.mark.parametrize("wording", ["60 Capsules", "Net Wt. 5.2 oz (147 g)"])
def test_net_quantity_does_not_borrow_from_later_panels(panel, wording):
    text = f"Front Panel:\nVitamin C Supplement\n{panel}:\n{wording}"
    assert statuses(text)["US-NET-QUANTITY"] == "missing"


def test_bracketed_nonfront_marker_closes_identity_scope():
    text = "[Back Panel]\nVitamin C Supplement"
    assert statuses(text)["US-IDENTITY"] == "missing"


@pytest.mark.parametrize(
    "wording",
    [
        "Amount per serving changes when diluted.",
        "Amount per serving appears on the side of the box.",
        "Amount Per 0 Capsules",
        "Amount Per 1/0 Capsules",
        "Each Tablet Contains Several Natural Ingredients",
    ],
)
def test_unqualified_amount_prose_or_invalid_measure_is_missing(wording):
    assert statuses(f"Supplement Facts\n{wording}")["US-AMOUNT-HEADING"] == "missing"

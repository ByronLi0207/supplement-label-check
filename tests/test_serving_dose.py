from fractions import Fraction

import pytest

from supplement_label_check.cli import check_label


@pytest.mark.parametrize(
    "market,serving,directions",
    [
        ("us", "Serving Size 2 Capsules", "Directions: Adults take 3 capsules with a meal."),
        ("us", "Serving Size: 2 tablets", "Suggested Use: As a dietary supplement, take one tablet twice daily."),
        ("us", "Serving Size: 2 capsules", "Directions: Take 3 capsules with 6 to 8 ounces of water."),
        ("us", "Serving Size: 1 capsule", "Directions: Take 2 capsules daily (500 mg magnesium)."),
        ("us", "Serving Size: 2 Vegetable Capsule(s)", "Suggested Use: Adults take 3 capsules per day."),
        ("ca", "Serving Size: 2 tablets", "Recommended dose: Adults: 1 tablet, 3 times daily."),
        ("ca", "Serving Size (Portion): 2 capsules", "Recommended adult dose: Take 3 capsules twice daily."),
        ("ca", "Taille de la portion : 2 comprimés", "Posologie : Adultes : prendre 1 comprimé deux fois par jour."),
        ("ca", "Portion : 2 gélules", "Mode d’emploi : Prendre trois capsules au repas."),
        ("ca", "Serving Size / Portion: 2 softgels", "Dose recommandée : Prendre 3 capsules molles par prise."),
    ],
)
def test_fixed_serving_and_single_dose_conflicts(tmp_path, market, serving, directions):
    path = tmp_path / "label.txt"
    path.write_text(f"Supplement Facts\n{serving}\n\n{directions}\n", encoding="utf-8")

    mismatch = check_label(market, path).serving_dose_mismatch

    assert mismatch.serving_size.lines == (2, 2)
    assert mismatch.serving_size.text == serving
    assert mismatch.directions.lines == (4, 4)
    assert mismatch.directions.text == directions


def test_vegetable_capsule_serving_matches_plain_capsule_equivalent(tmp_path):
    path = tmp_path / "label.txt"
    path.write_text(
        "Supplement Facts\nServing Size: 2 Vegetable Capsule(s) (2 capsules)\n"
        "Suggested Use: Adults take 3 capsules per day.\n",
        encoding="utf-8",
    )

    mismatch = check_label("us", path).serving_dose_mismatch

    assert mismatch.serving_size.count == 2
    assert mismatch.directions.count == 3


@pytest.mark.parametrize("note", [
    "Multiply amounts by 3 for total daily amount",
    "Total daily amount: 3 caplets per day",
])
def test_us_directions_compare_the_serving_size_before_the_daily_note(tmp_path, note):
    label = tmp_path / "label.txt"
    serving = f"Serving Size 1 Caplet ({note})"
    label.write_text(
        f"Supplement Facts\n{serving}\n"
        "Directions: Adults take 2 caplets with a meal.\n",
        encoding="utf-8",
    )

    report = check_label("us", label)

    cue = next(finding for finding in report.findings if finding.rule.id == "US-SERVING-SIZE")
    assert cue.status == "present"
    assert report.serving_dose_mismatch is not None
    assert report.serving_dose_mismatch.serving_size.count == 1
    assert report.serving_dose_mismatch.serving_size.text == serving
    assert report.serving_dose_mismatch.directions.count == 2


def test_exact_fraction_against_independent_half_tablet_count(tmp_path):
    path = tmp_path / "label.txt"
    path.write_text(
        "Portion : 1,5 comprimé\nMode d’emploi : Prendre ½ comprimé, trois fois par jour.\n",
        encoding="utf-8",
    )

    mismatch = check_label("ca", path).serving_dose_mismatch

    # The serving contains three half-tablets and each dose contains one.
    assert mismatch.serving_size.count * 2 == 3
    assert mismatch.directions.count * 2 == 1
    assert mismatch.serving_size.count - mismatch.directions.count == Fraction(1)


def test_bom_crlf_wrapping_case_and_original_bilingual_text(tmp_path):
    path = tmp_path / "label.txt"
    lines = [
        "", "  SERVING SIZE / TAILLE DE LA PORTION :  ", "  1½  comprimé  ", "",
        "\tSUGGESTED USE / MODE D’EMPLOI : ", "Adultes : Prendre", "1\u202fcomprime\u0301 une fois par jour.",
    ]
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8-sig"))

    mismatch = check_label("ca", path).serving_dose_mismatch

    assert mismatch.serving_size.lines == (2, 3)
    assert mismatch.serving_size.text == "\n".join(lines[1:3])
    assert mismatch.directions.lines == (5, 7)
    assert mismatch.directions.text == "\n".join(lines[4:7])


@pytest.mark.parametrize(
    "serving,directions",
    [
        ("2 capsules", "Take 2 capsules twice daily."),
        ("2 capsules", "Take two capsules twice a day. Do not exceed 4 capsules daily."),
        ("2 capsules", "Adults: Take 1–3 capsules with breakfast."),
        ("2 capsules", "Take 3 capsules or 2 as needed."),
        ("2 capsules", "Take 3 capsules, or as few as 1 capsule, with food."),
        ("2 capsules", "Take 3 capsules daily in divided doses."),
        ("2 capsules", "Take 3 capsules per day, one in the morning and two at night."),
        ("2 capsules", "Take 3 capsules in two doses each day."),
        ("2 capsules", "Do not take more than 3 capsules."),
        ("2 capsules", "Ne prenez pas plus de 3 capsules."),
        ("2 capsules", "Take 3 capsules in the morning and 1 capsule at night."),
        ("2 capsules", "Take one capsule at breakfast. Take 3 capsules at dinner."),
        ("2 capsules", "Adults: Take 3 capsules.\n\nChildren: Take 2 capsules."),
        ("2 capsules", "Take 3 capsules.\nPosologie : Prendre 2 gélules."),
        ("2 capsules", "See the side panel.\nWarnings: Do not exceed 3 capsules."),
        ("2 capsules", "\n[Back Panel]\nTake 3 capsules."),
        ("2 capsules", "Take 3 tbsp."),
        ("2 capsules", "Take 3 tablets."),
        ("2 capsules", "Take 0 capsules."),
        ("2 capsules", "Take 1/0 capsules."),
        ("2 capsules", ""),
        ("", "Take 3 capsules."),
        ("about 2 capsules", "Take 3 capsules."),
        ("2 capsules (3 capsules)", "Take 3 capsules."),
        ("2 capsules\nPortion: 3 gélules", "Take 3 capsules."),
        ("120 mg", "Take 3 capsules."),
    ],
)
def test_agreement_or_unresolved_amount_is_silent(tmp_path, serving, directions):
    path = tmp_path / "label.txt"
    path.write_text(f"Serving Size: {serving}\nDirections: {directions}\n", encoding="utf-8")

    assert check_label("ca", path).serving_dose_mismatch is None


def test_bilingual_repetitions_and_weight_equivalent_are_unambiguous(tmp_path):
    path = tmp_path / "label.txt"
    path.write_text(
        "Serving Size: 2 capsules (1,200 mg)\nPortion : 2 gélules\n"
        "Directions: Adults take 3 capsules with water.\nPosologie : Adultes, prendre 3 gélules.\n",
        encoding="utf-8",
    )

    mismatch = check_label("ca", path).serving_dose_mismatch

    assert mismatch.serving_size.lines == (1, 1)
    assert mismatch.directions.lines == (3, 3)


def test_bilingual_inline_amounts_and_wrapped_caution(tmp_path):
    path = tmp_path / "label.txt"
    path.write_text(
        "Serving Size / Portion : 2 capsules / 2 gélules\n"
        "Suggested Use (Mode d’emploi) :\n"
        "Take 3 capsules with a meal. / Prendre 3 gélules avec un repas.\n"
        "Do not exceed 6 capsules daily.\n",
        encoding="utf-8",
    )

    mismatch = check_label("ca", path).serving_dose_mismatch

    assert mismatch.serving_size.lines == (1, 1)
    assert mismatch.directions.lines == (2, 3)

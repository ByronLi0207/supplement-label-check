"""Selected text checks and review items for U.S. retail dietary supplements."""

import re

from .rules import Rule, Source


_REVIEWED = "2026-12-01"
_CFR = "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101"
_FDA = "https://www.fda.gov/food/dietary-supplements-guidance-documents-regulatory-information"
_GUIDE = f"{_FDA}/dietary-supplement-labeling-guide"
_FACTS = f"{_CFR}/subpart-C/section-101.36"
_ACT = "https://uscode.house.gov/us/usc/t21/s343/"
_FDA_GUIDANCE = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents"
_NUTRITION_GUIDE = "https://www.fda.gov/media/134505/download"
_ADVERSE_EVENT_GUIDE = (
    f"{_FDA_GUIDANCE}/guidance-industry-questions-and-answers-regarding-labeling-"
    "dietary-supplements-required-dietary"
)
_ALLERGEN_GUIDE = (
    f"{_FDA_GUIDANCE}/guidance-industry-questions-and-answers-regarding-food-allergen-"
    "labeling-edition-5"
)

_FORM = (
    r"(?:tablets?|capsules?|caplets?|(?:soft[ -]?)?gelcaps?|soft[ -]?gels?|"
    r"gumm(?:y|ies)|packets?|sachets?|chews?|lozenges?)"
)
_FLUID_OUNCE = r"(?:fl(?:uid)?\.?[ \t]*oz\.?|fluid[ \t]+ounces?)"
_SERVING_UNIT = (
    rf"(?:{_FORM}|scoops?|drops?|(?:tea|table)spoons?(?:fuls?)?|tsp\.?|tbsp\.?|mL|grams?|g|{_FLUID_OUNCE})"
)
_WEIGHT_UNIT = r"(?:oz\.?|ounces?|lb\.?|pounds?|g|kg|grams?|kilograms?)"
_VOLUME_UNIT = rf"(?:{_FLUID_OUNCE}|mL|L|milliliters?|liters?|qt\.?|quarts?|pt\.?|pints?|gal\.?|gallons?)"
_COUNT_UNIT = rf"(?:{_FORM}|counts?|ct\.?)"
_NET_WEIGHT = r"net[ \t]+(?:wt\.?|weight)"
_NET_PREFIX = rf"(?:{_NET_WEIGHT}|net(?:[ \t]+(?:contents?|quantity(?:[ \t]+of[ \t]+contents)?))?)"
_NUMBER = (
    r"(?:[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?(?:[ \t]+[0-9]+[/⁄][0-9]+)?|"
    r"\.[0-9]+|[0-9]+[/⁄][0-9]+|[0-9]*[¼½¾⅓⅔⅛⅜⅝⅞])"
)
_EXPLICIT_NET = re.compile(
    rf"^[ \t]*(?:{_NET_PREFIX}\b[.: \t]*(?:\n[ \t]*)?"
    rf"{_NUMBER}[ \t]*(?:{_COUNT_UNIT}|{_WEIGHT_UNIT}|{_VOLUME_UNIT})\b"
    rf"|{_NUMBER}[ \t]*{_WEIGHT_UNIT}\b[. \t]+{_NET_WEIGHT}\b)",
    re.IGNORECASE | re.MULTILINE,
)
_BARE_NET = re.compile(
    rf"^[ \t]*{_NUMBER}[ \t]*(?:{_COUNT_UNIT}\b[ \t]*(?:[.;|]|$)|{_FLUID_OUNCE}\b)",
    re.IGNORECASE,
)
_FRONT_HEADING = re.compile(
    r"[ \t]*(?:front(?:[ \t]+panel)?|principal[ \t]+display[ \t]+panel|pdp)[ \t]*:?[ \t]*",
    re.IGNORECASE,
)
_BODY_HEADING = re.compile(
    r"^[ \t]*(?:supplement[ \t]+facts|nutrition[ \t]+facts|"
    r"(?:(?:suggested|recommended)[ \t]+)?(?:directions?|use|usage|dosage)|"
    r"warnings?|cautions?|precautions?|storage|(?:other[ \t]+)?ingredients|"
    r"(?:information|back|rear|side)[ \t]+panel|"
    r"(?:distributed|packed|manufactured)[ \t]+(?:by|for)|"
    r"(?:(?:for[ \t]+)?adults[:,]?[ \t]+)?(?:take|chew|swallow|mix))\b",
    re.IGNORECASE,
)
_STATE = (
    r"(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|"
    r"MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|"
    r"VT|VA|WA|WV|WI|WY|AS|GU|MP|PR|VI|AA|AE|AP)"
)
_PHONE = r"(?<![\w+])(?:\+?1[ .-]?)?(?:\([2-9]\d{2}\)|[2-9]\d{2})[ .-]?[2-9]\d{2}[ .-]?\d{4}(?!\w)"
_MAILING_ADDRESS = (
    r"\b(?:[0-9]+[ \t]+[a-z0-9][^\n,;|]{0,75}?[ \t]+"
    r"(?:st(?:reet)?|ave(?:nue)?|way|dr(?:ive)?|rd|road|ln|lane|blvd|boulevard|ct|court|"
    r"pl|place|pkwy|parkway|cir(?:cle)?|hwy|highway|trl|trail)\.?\b"
    r"|p\.?[ \t]*o\.?[ \t]+box[ \t]+[0-9]+)"
    rf"[^\n;|]*(?:\n[ \t]*[^\n;|]+){{0,2}}[ \t,]+{_STATE}[ \t]+\d{{5}}(?:-\d{{4}})?\b"
)
_CONTACT = re.compile(rf"{_PHONE}|{_MAILING_ADDRESS}", re.IGNORECASE)
_CONTACT_BREAK = re.compile(r"[;|!?]|\.(?=[ \t]+[A-Za-z])")
_CONTACT_LABEL = re.compile(r"[ \t]*(?:(?:phone|tel\.?|call|address)[ \t]*:?)?[ \t]*", re.IGNORECASE)
_ADVERSE_TERM = r"(?:adverse[ \t-]+(?:events?|reactions?)|side[ \t-]+effects?)"
_REPORTING_PURPOSE = re.compile(
    rf"\b(?:report(?:ing)?|for|about|regarding)[ \t]+"
    rf"(?:(?:a|an|any|suspected|serious)[ \t]+)*{_ADVERSE_TERM}\b"
    rf"|\b{_ADVERSE_TERM}(?:[ \t]+(?:reports?|reporting|hotline|contact|line)\b|[ \t]*:)",
    re.IGNORECASE,
)
_OTHER_CONTACT_PURPOSE = re.compile(
    r"\b(?:wholesale|sales|orders?|ordering|fax|nutrition[ \t]+information)\b",
    re.IGNORECASE,
)


def _match_net_quantity(text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    explicit = _EXPLICIT_NET.search(text)
    if explicit:
        return "present", (explicit.span(),)

    # The preamble stands in for the front panel until a body heading appears.
    in_front = True
    offset = 0
    for line in text.split("\n"):
        if _FRONT_HEADING.fullmatch(line):
            in_front = True
        elif _BODY_HEADING.match(line):
            in_front = False
        elif in_front:
            bare = _BARE_NET.match(line)
            if bare:
                return "present", ((offset + bare.start(), offset + bare.end()),)
        offset += len(line) + 1
    return "missing", ()


def _match_adverse_contact(text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    ambiguous = ()
    for match in _CONTACT.finditer(text):
        start, end = match.span()
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        if line_end == -1:
            line_end = len(text)
        prefix = _CONTACT_BREAK.split(text[line_start:start])[-1]
        suffix = _CONTACT_BREAK.split(text[end:line_end])[0]
        purpose = prefix + " " + suffix
        if _REPORTING_PURPOSE.search(purpose):
            return "present", ((line_start, line_end),)
        if _OTHER_CONTACT_PURPOSE.search(purpose):
            continue

        # A bare contact or a contact label can continue the preceding heading.
        previous_start = text.rfind("\n", 0, line_start - 1) + 1 if line_start else 0
        if line_start and _CONTACT_LABEL.fullmatch(prefix):
            heading = text[previous_start:line_start - 1]
            if _REPORTING_PURPOSE.search(heading):
                return "present", ((previous_start, end),)
            if _OTHER_CONTACT_PURPOSE.search(heading):
                continue
        if not ambiguous:
            ambiguous = (match.span(),)

    return ("review", ambiguous) if ambiguous else ("missing", ())


def _cfr(section, clause=""):
    subpart = "F" if section == "101.93" else "A"
    return Source(f"21 CFR {section}{clause}", f"{_CFR}/subpart-{subpart}/section-{section}", _REVIEWED)


def _facts(clause):
    return Source(f"21 CFR 101.36{clause}", _FACTS, _REVIEWED)


def _guide(chapter, slug, topic):
    return Source(
        f"FDA Dietary Supplement Labeling Guide, Chapter {chapter.upper()}, {topic}",
        f"{_GUIDE}-chapter-{chapter}-{slug}",
        _REVIEWED,
    )


RULES = (
    Rule(
        "US-IDENTITY",
        "Statement of identity",
        "Look for a label line identifying the product as a dietary supplement or using a description "
        "of its dietary ingredient type or name with the word supplement.",
        (_cfr("101.3", "(d), (g)"), _guide("ii", "identity-statement", "questions 1-5")),
        groups=((
            r"^[ \t]*(?!(?:supplement|do|take|use|ask|consult|avoid|keep|stop|read|before|"
            r"after|warning|caution|directions?)\b)"
            r"(?![^;\n|]*\b(?:this|that|your|our|the)[ \t]+(?:[a-z0-9-]+[ \t]+)*supplement\b)"
            r"[a-z0-9][a-z0-9 '&(),+./-]{0,79}[ \t]+supplement"
            r"(?:[ \t]+with[ \t]+[^;\n|]+)?[ \t]*(?:[.;|]|$)",
        ),),
        context="The match is a wording cue. Check that the descriptor is appropriate and appears "
        "prominently on each principal display panel.",
    ),
    Rule(
        "US-NET-QUANTITY",
        "Net quantity of contents",
        "Look for a count, weight, or volume declaration for the whole package.",
        (_cfr("101.7", "(a), (f)-(j)"), _guide("iii", "net-quantity-contents", "questions 1-3, 9")),
        matcher=_match_net_quantity,
        context="Place an unqualified count or fluid-ounce declaration in the transcript preamble or "
        "under a front-panel heading. Check the actual package quantity, location and type size. For weight or measure, "
        "check both U.S. customary and metric declarations as applicable. The older FDA guide cites "
        "former 21 CFR 101.105, now 21 CFR 101.7.",
    ),
    Rule(
        "US-FACTS-TITLE",
        "Supplement Facts title",
        "Look for the Supplement Facts title in the label transcript.",
        (_facts("(a), (e)(1), (h), and (i)(2)"), _guide("iv", "nutrition-labeling", "questions 1, 35, 44-46")),
        groups=((
            r"^[ \t]*supplement[ \t]+facts\b(?:[ \t]*(?:[:;|]|$)|[ \t]+serv(?:ing|\.)?[ \t]+size\b)",
        ),),
        context="The baseline assumes ordinary nonexempt retail packaging. Confirm the actual panel, "
        "its prominence and any exemption or small-package alternative.",
    ),
    Rule(
        "US-SERVING-SIZE",
        "Serving size",
        "Look for a Serving Size declaration that gives a quantity and a unit suited to the dosage form.",
        (
            _facts("(b)(1)(i), (i)(2)"),
            _cfr("101.12", "(b), Table 2 (Miscellaneous category)"),
            _guide("iv", "nutrition-labeling", "questions 4-5, 52"),
        ),
        groups=((
            rf"(?:^|[;|]|supplement[ \t]+facts[ \t]+)[ \t]*serv(?:ing|\.)?[ \t]+size[ \t]*:?[ \t]*"
            rf"(?:\n[ \t]*)?{_NUMBER}[ \t]*{_SERVING_UNIT}\b",
        ),),
        context="Compare the amount against directions per eating occasion. Verify placement and whether "
        "any abbreviation is permitted for the specific package.",
    ),
    Rule(
        "US-AMOUNT-HEADING",
        "Per-serving amount heading",
        "Look for Amount Per Serving or a heading that identifies the serving in terms of the product's form.",
        (_facts("(b)(2)(i)(A), (b)(3)(i), and (e)(7)"), _guide("iv", "nutrition-labeling", "questions 16-18, 29-30")),
        groups=((
            r"(?:^|[;|])[ \t]*amount[ \t]+per[ \t]+serving\b",
            rf"(?:^|[;|])[ \t]*amount[ \t]+per[ \t]+(?:{_NUMBER}[ \t]*)?{_SERVING_UNIT}\b",
            rf"(?:^|[;|])[ \t]*each[ \t]+{_SERVING_UNIT}[ \t]+contains\b",
        ),),
        context="Check that the heading matches the actual serving and that the label gives the required "
        "amounts per serving. Product-specific and package exceptions require review.",
    ),
    Rule(
        "US-ADVERSE-EVENT-CONTACT",
        "Domestic serious adverse event contact",
        "Look for a domestic phone or mailing address associated with adverse event reporting.",
        (
            Source("21 U.S.C. 343(y)", _ACT, _REVIEWED),
            Source("FDA adverse event labeling guidance, section III, questions 1-2", _ADVERSE_EVENT_GUIDE, _REVIEWED),
        ),
        matcher=_match_adverse_contact,
        context="FDA recommends stating the reporting purpose. A general contact needs review. "
        "Confirm that the number or full address is domestic, belongs to the responsible person "
        "and can receive serious adverse event reports.",
    ),
    Rule(
        "US-BUSINESS",
        "Name and place of business",
        "Check the responsible manufacturer's, packer's, or distributor's name and place of business, "
        "including any qualifying relationship statement and any applicable address exception.",
        (
            Source("21 U.S.C. 343(e)(1)", _ACT, _REVIEWED),
            _cfr("101.5", "(a)-(e)"),
            _guide("i", "general-dietary-supplement-labeling", "questions 6, 8"),
        ),
        context="Review the business identity and address independently of the adverse event contact.",
    ),
    Rule(
        "US-SERVINGS-PER-CONTAINER",
        "Servings per container",
        "Compare the servings count to the package quantity and declared serving size. Determine whether "
        "the net quantity declaration already states the same information.",
        (_facts("(b)(1)(ii)"), _guide("iv", "nutrition-labeling", "question 3")),
        context="The separate subheading can be omitted in that case. Review its placement when included.",
    ),
    Rule(
        "US-DECLARATIONS",
        "Dietary ingredients and amounts",
        "Compare the panel to the formulation. Check which nutrients and other dietary ingredients must be "
        "declared, along with their names, order, amounts per serving and required units.",
        (
            _facts("(b)(2)(i)-(ii) and (b)(3)(i)-(iii)"),
            _cfr("101.9", "(c)"),
            Source("FDA Nutrition and Supplement Facts Small Entity Compliance Guide", _NUTRITION_GUIDE, _REVIEWED),
        ),
        context="Apply the current regulation's thresholds and units. The tool has no formulation, "
        "analytical data or nutrient database.",
    ),
    Rule(
        "US-DAILY-VALUES",
        "Daily Values and footnotes",
        "Check required percent Daily Values, population-specific reference values, rounding and footnotes. "
        "Where applicable, verify the footnote and matching symbol for ingredients with no established Daily Value.",
        (
            _facts("(b)(2)(iii), (b)(3)(iv), and (i)(1)"),
            _cfr("101.9", "(c)(8)-(9)"),
            Source("FDA Nutrition and Supplement Facts Small Entity Compliance Guide", _NUTRITION_GUIDE, _REVIEWED),
        ),
        context="The checker does not calculate Daily Values or infer which footnotes are required.",
    ),
    Rule(
        "US-BLENDS-BOTANICALS",
        "Proprietary blends and botanical declarations",
        "When relevant, verify blend weight and ingredient order, and check botanical names, plant parts "
        "and the treatment of extracts and solvents.",
        (
            _facts("(b)(3)(ii) and (c)"),
            _cfr("101.4", "(h)"),
            _guide("iv", "nutrition-labeling", "questions 31-34"),
        ),
        context="Determine whether these declarations apply using formulation and supplier records.",
    ),
    Rule(
        "US-OTHER-INGREDIENTS",
        "Ingredient statement",
        "Reconcile the full formulation with the nutrition panel and ingredient list. Check the correct "
        "heading, common names, order by weight and required placement when a separate list is needed.",
        (_cfr("101.4", "(a)(1), (g)"), _facts("(d)"), _guide("v", "ingredient-labeling", "questions 2-7")),
        context="A separate list may be unnecessary when all ingredients are declared in Supplement Facts.",
    ),
    Rule(
        "US-ALLERGENS",
        "Major food allergen declarations",
        "Check ingredient and supplier records for major food allergens, including sesame, and review "
        "the required source declaration and any applicable exemption.",
        (
            Source("21 U.S.C. 343(w)", _ACT, _REVIEWED),
            Source("FDA Food Allergen Labeling guidance, edition 5", _ALLERGEN_GUIDE, _REVIEWED),
        ),
        context="Absence of an allergen statement in the transcript does not establish that an allergen is absent.",
    ),
    Rule(
        "US-IRON-WARNING",
        "Iron warning for applicable products",
        "If the supplement is a solid oral dosage form containing iron or iron salts as an iron source, "
        "check the required warning wording and placement on the applicable packaging.",
        (_cfr("101.17", "(e)"),),
    ),
    Rule(
        "US-CLAIMS",
        "Claims and associated disclosures",
        "Classify each claim and check its evidence, permitted wording and any required disclosure. "
        "For applicable section 403(r)(6) claims, check the disclaimer and FDA notification.",
        (
            Source("21 U.S.C. 343(r), including 343(r)(6)", _ACT, _REVIEWED),
            _cfr("101.93", "(a)-(g)"),
            _guide("vi", "claims", "Structure/Function Claims and other claim categories"),
        ),
        context="Review the actual wording, images and surrounding context, including potential disease claims.",
    ),
    Rule(
        "US-PACKAGE-LAYOUT",
        "Package presentation and language",
        "Inspect final artwork for required panel placement, readability, type size, visual separators, "
        "contrast and required labeling languages.",
        (
            _facts("(e), (g), and (i)"),
            _cfr("101.2", "(b)-(d)"),
            _cfr("101.15", "(a)-(c)"),
        ),
        context="Plain text cannot establish layout. Check rules for other languages if the label uses them.",
    ),
    Rule(
        "US-FACTS-EXEMPTIONS",
        "Nutrition exemptions and special formats",
        "Consider any documented nutrition labeling exemption or special format before acting on a missing "
        "nutrition cue. Check package size, distribution, claims and business facts as applicable.",
        (_facts("(f)(2), (h)-(i)"), _guide("iv", "nutrition-labeling", "questions 44-58")),
        context="This checklist uses the standard retail baseline and does not determine exemption eligibility.",
    ),
)

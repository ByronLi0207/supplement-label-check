"""Selected text checks and review items for U.S. retail dietary supplements."""

import re
from typing import Iterator, Optional

from .rules import Finding, Rule, Source, Span, evaluate
from .transcript import FRONT_PANEL, OTHER_PANELS, is_positive_quantity, measurements_conflict, quantity_value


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
_NPA_REPORTS = "https://www.nanpa.com/reports/npa-reports"

# From the NANPA NPA database dated 2026-12-01, keep NPA_ID where USE=G,
# COUNTRY=US, and IN_SERVICE=Y. The report source links to the public CSV.
# Geographic assignments are a cue. Shared toll-free codes need review.
_US_AREA_CODES = frozenset("""
    201 202 203 205 206 207 208 209 210 212 213 214 215 216 217 218 219 220
    223 224 225 227 228 229 231 234 235 239 240 248 251 252 253 254 256 260
    262 267 269 270 272 274 276 279 281 283 301 302 303 304 305 307 308 309
    310 312 313 314 315 316 317 318 319 320 321 323 324 325 326 327 329 330
    331 332 334 336 337 339 340 341 346 347 350 351 352 353 357 360 361 363
    364 369 380 385 386 401 402 404 405 406 407 408 409 410 412 413 414 415
    417 419 423 424 425 430 432 434 435 436 440 442 443 445 447 448 457 458
    463 464 465 469 470 471 472 475 478 479 480 483 484 501 502 503 504 505
    507 508 509 510 512 513 515 516 517 518 520 530 531 534 539 540 541 551
    557 559 561 562 563 564 567 570 571 572 573 574 575 580 582 585 586 601
    602 603 605 606 607 608 609 610 612 614 615 616 617 618 619 620 621 623
    624 626 628 629 630 631 636 640 641 645 646 650 651 656 657 659 660 661
    662 667 669 670 671 678 679 680 681 682 684 686 689 701 702 703 704 706
    707 708 712 713 714 715 716 717 718 719 720 724 725 726 727 728 729 730
    731 732 734 737 738 740 743 747 748 754 757 760 762 763 765 769 770 771
    772 773 774 775 779 781 785 786 787 801 802 803 804 805 806 808 810 812
    813 814 815 816 817 818 820 821 826 828 830 831 832 835 837 838 839 840
    843 845 847 848 850 854 856 857 858 859 860 861 862 863 864 865 870 872
    878 901 903 904 906 907 908 909 910 912 913 914 915 916 917 918 919 920
    924 925 928 929 930 931 934 936 937 938 939 940 941 943 945 947 948 949
    951 952 954 956 959 970 971 972 973 975 978 979 980 983 984 985 986 989
""".split())

VEGETABLE_CAPSULE = r"(?:vegetable|vegetarian|vegan)[ \t]+capsule(?:s|\(s\))?"
_FORM = (
    rf"(?:tablets?|capsules?|{VEGETABLE_CAPSULE}|caplets?|(?:soft[ -]?)?gelcaps?|soft[ -]?gels?|"
    r"gumm(?:y|ies)|packets?|sachets?|chews?|lozenges?)"
)
_SCOOP = r"(?:(?:level|rounded|heaped|heaping)[ \t]+)?scoops?"
_COUNT_SERVING_UNIT = re.compile(rf"(?:{_FORM}|{_SCOOP}|drops?)", re.IGNORECASE)
_FLUID_OUNCE = r"(?:fl(?:uid)?\.?[ \t]*oz\.?|fluid[ \t]+ounces?)"
_WEIGHT_UNIT = r"(?:oz\.?|ounces?|lb\.?|pounds?|g|kg|grams?|kilograms?)"
_METRIC_VOLUME = r"(?:mL|L|milliliters?|liters?)"
_CUSTOMARY_VOLUME = rf"(?:{_FLUID_OUNCE}|qt\.?|quarts?|pt\.?|pints?|gal\.?|gallons?)"
_VOLUME_UNIT = rf"(?:{_METRIC_VOLUME}|{_CUSTOMARY_VOLUME})"
_TEASPOON = r"(?:tsp\.?|teaspoons?(?:fuls?)?)"
_TABLESPOON = r"(?:tbsp\.?|tablespoons?(?:fuls?)?)"
_SMALL_WEIGHT = r"(?:mg|milligrams?|mcg|[µμ]g|micrograms?)"
_SERVING_UNIT = rf"(?:{_FORM}|{_SCOOP}|drops?|{_TEASPOON}|{_TABLESPOON}|{_WEIGHT_UNIT}|{_SMALL_WEIGHT}|{_VOLUME_UNIT})"
_COUNT_UNIT = rf"(?:{_FORM}|counts?|ct\.?)"
_NET_WEIGHT = r"net[ \t]+(?:wt\.?|weight)"
_NET_PREFIX = rf"(?:{_NET_WEIGHT}|net(?:[ \t]+(?:contents?|quantity(?:[ \t]+of[ \t]+contents)?))?)"
_NUMBER = (
    r"(?:[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?(?:[ \t]+[0-9]+[/⁄][0-9]+)?|"
    r"\.[0-9]+|[0-9]+[/⁄][0-9]+|[0-9]*[¼½¾⅓⅔⅛⅜⅝⅞])"
)
_QUANTITY = rf"(?P<quantity>{_NUMBER})"
_SECOND_UNIT = rf"(?:{_WEIGHT_UNIT}|{_VOLUME_UNIT}|mg|milligrams?)"
_SECOND_OPEN = r"[ \t]*(?:\n[ \t]*)?(?:(?P<paren>\()|/)[ \t]*(?:\n[ \t]*)?"
_SECOND_MEASURE = (
    rf"{_SECOND_OPEN}(?P<secondary>{_NUMBER})[ \t]*(?P<secondary_unit>{_SECOND_UNIT})\b"
    rf"(?(paren)\.?(?:[ \t]+(?P<per_unit>each|per[ \t]+{_FORM})\b)?[ \t]*\))"
)
_PER_DOSE = r"(?:per\b|/)[ \t]*(?:(?:daily|recommended|single|individual)[ \t]+)*(?:dose|serving)\b"
_PACKAGE_WORDING = (
    r"(?:(?:per|in)\b|/)[ \t]*(?:\n[ \t]*)?(?:(?:this|the|each)[ \t]+)?"
    r"(?:bottles?|containers?|packages?|packets?|pouch(?:es)?|box(?:es)?|jars?)\b"
)
_PACKAGE_QUALIFIER = rf"(?:[ \t]*\n[ \t]*|[ \t]+){_PACKAGE_WORDING}"
_NET_MEASURE_CUE = (
    rf"(?:[+\-−]?[ \t]*[0-9.¼½¾⅓⅔⅛⅜⅝⅞]|(?=[^\n);|]*\b{_SECOND_UNIT}\b))"
)
_WRAPPED_NET_MEASURE = rf"\n[ \t]*(?:\(|/)[ \t]*(?:\n[ \t]*)?{_NET_MEASURE_CUE}"
_NET_END = (
    rf"(?:{_PACKAGE_QUALIFIER})?[ \t]*\.?[ \t]*(?=$|[;|])"
    rf"(?!(?:[;|\n][ \t]*)+(?:\([ \t\n]*)?{_PER_DOSE})"
    rf"(?!{_WRAPPED_NET_MEASURE})"
)
_LINE_FLAGS = re.IGNORECASE | re.MULTILINE
_EXPLICIT_NET_START = (
    rf"[ \t]*{_NET_PREFIX}\b[.: \t]*(?:\n[ \t]*)?"
    rf"{_QUANTITY}[ \t]*(?P<primary_unit>{_COUNT_UNIT}|{_WEIGHT_UNIT}|{_VOLUME_UNIT})(?!\w)"
)
_SUFFIX_NET_START = (
    rf"[ \t]*{_QUANTITY}[ \t]*(?P<primary_unit>{_WEIGHT_UNIT})\b[. \t]+{_NET_WEIGHT}\b\.?"
)
_BARE_NET_START = rf"[ \t]*{_QUANTITY}[ \t]*(?P<primary_unit>{_COUNT_UNIT}|{_FLUID_OUNCE})(?!\w)"
_BARE_WEIGHT_START = rf"^[ \t]*{_QUANTITY}[ \t]*(?P<primary_unit>{_WEIGHT_UNIT})\b"
_PAIRED_VOLUME_START = rf"^[ \t]*{_QUANTITY}[ \t]*(?P<primary_unit>{_METRIC_VOLUME})\b"
_EXPLICIT_NET, _SUFFIX_NET, _BARE_NET, _BARE_WEIGHT = (
    re.compile(rf"{start}(?:{_SECOND_MEASURE})?{_NET_END}", _LINE_FLAGS)
    for start in (_EXPLICIT_NET_START, _SUFFIX_NET_START, _BARE_NET_START, _BARE_WEIGHT_START)
)
_PAIRED_VOLUME = re.compile(
    rf"{_PAIRED_VOLUME_START}"
    rf"{_SECOND_OPEN}(?P<secondary>{_NUMBER})[ \t]*(?P<secondary_unit>{_CUSTOMARY_VOLUME})\b"
    rf"(?(paren)\.?[ \t]*\)){_NET_END}",
    _LINE_FLAGS,
)
_MALFORMED_NET_PAIRS = tuple(
    re.compile(
        rf"{start}{_SECOND_OPEN}(?![^\n;|]*\b{_PER_DOSE}){_NET_MEASURE_CUE}[^\n;|]*{_NET_END}",
        _LINE_FLAGS,
    )
    for start in (_EXPLICIT_NET_START, _SUFFIX_NET_START, _BARE_NET_START, _BARE_WEIGHT_START, _PAIRED_VOLUME_START)
)
_FRONT_MARKER = rf"(?:{FRONT_PANEL}\b|\[[ \t]*{FRONT_PANEL}[ \t]*:?[ \t]*\](?=[ \t:;|]|$))"
_OTHER_MARKER = rf"(?:{OTHER_PANELS}\b|\[[ \t]*{OTHER_PANELS}[ \t]*:?[ \t]*\](?=[ \t:;|]|$))"
_FRONT_HEADING = re.compile(rf"[ \t]*{_FRONT_MARKER}[ \t]*:?[ \t]*", re.IGNORECASE)
_OTHER_HEADING = re.compile(rf"[ \t]*{_OTHER_MARKER}", re.IGNORECASE)
_FACTS_IMAGE_MARKER = r"\[[ \t]*supplement[ \t]+facts[ \t]+image[ \t]*\]"
_FACTS_IMAGE_HEADING = re.compile(rf"[ \t]*{_FACTS_IMAGE_MARKER}[ \t]*", re.IGNORECASE)
_FACTS_POINTER = r"[ \t]*(?:[:;|][ \t]*)?(?:\n[ \t]*)?(?:please[ \t]+)?(?:see|refer[ \t]+to|turn[ \t]+to)\b"
_BODY_SECTION = (
    r"(?:nutrition[ \t]+facts|"
    r"(?:(?:suggested|recommended)[ \t]+)?(?:directions?|use|usage|dosage)|"
    r"warnings?|cautions?|precautions?|storage|other[ \t]+information|other[ \t]+ingredients|"
    r"(?:distributed|packed|manufactured)[ \t]+(?:by|for)|"
    r"(?:(?:for[ \t]+)?adults[:,]?[ \t]+)?(?:take|chew|swallow|mix))"
)
_INGREDIENT_SECTION = r"ingredients\b(?![ \t]*(?:[|;][ \t]*)?(?:amount[ \t]+per|each[ \t]+))"
_INGREDIENTS_WITH_TEXT = rf"{_INGREDIENT_SECTION}(?=[ \t]*:?[ \t]*[^\s:;|])"
_BODY_BOUNDARY = rf"(?:{_BODY_SECTION}\b|{_OTHER_MARKER})"
_IDENTITY_DECLARATION = (
    r"(?!(?:supplement|not|do|never|take|use|ask|consult|avoid|keep|stop|read|before|"
    r"after|warning|caution|directions?)\b)"
    r"(?![^;\n|]{0,80}\bnot[ \t]+(?:an?[ \t]+)?(?:dietary[ \t]+)?supplement\b)"
    r"(?![^;\n|]*\b(?:this|that|your|our|the)[ \t]+(?:[a-z0-9-]+[ \t]+)*supplement\b)"
    r"[a-z0-9][a-z0-9 '&(),+./-]{0,79}[ \t]+supplement"
    r"(?:[ \t]+with[ \t]+[^;\n|]+)?"
)
_IDENTITY = re.compile(rf"^{_IDENTITY_DECLARATION}[ \t]*(?:[.;|]|$)", re.IGNORECASE)
_PAIRED_IDENTITY = re.compile(
    rf"^[ \t]*(?!(?:as|for|if)\b)(?P<identity>{_IDENTITY_DECLARATION})"
    r"[ \t]*(?:[,;|][ \t]*|\.?[ \t]*\n[ \t]*)",
    _LINE_FLAGS,
)
_SERVING_LABEL = r"serv(?:ing|\.)?[ \t]+size"
_AMOUNT_LABEL = (
    rf"(?:amount[ \t]+per[ \t]+(?:serving|(?:{_QUANTITY}[ \t]*)?{_SERVING_UNIT})"
    rf"|each[ \t]+{_SERVING_UNIT}[ \t]+contains)"
)
_FACTS_HEADING = (
    rf"supplement[ \t]+facts\b(?!{_FACTS_POINTER})"
    rf"(?=[ \t]*(?:[:;|]|$)|[ \t]+(?:{_SERVING_LABEL}|{_AMOUNT_LABEL})\b)"
)
_FACTS_TITLE = re.compile(rf"^[ \t]*{_FACTS_HEADING}", _LINE_FLAGS)
_BODY_HEADING = re.compile(
    rf"^[ \t]*(?:{_BODY_BOUNDARY}|{_FACTS_HEADING}|{_FACTS_IMAGE_MARKER}|{_INGREDIENT_SECTION})",
    re.IGNORECASE,
)
_ROW_START = r"(?:^|[:;|])[ \t]*"
_APPROXIMATE = r"(?:(?:about|approx(?:imately)?\.?)[ \t]+)?"
_SERVING_EQUIVALENT = (
    rf"(?:[ \t]*(?:\n[ \t]*)?(?P<parenthesis>\()[ \t]*|[ \t]*/[ \t]*)"
    rf"{_APPROXIMATE}(?P<secondary>{_NUMBER})[ \t]*"
    rf"(?P<secondary_unit>{_SERVING_UNIT})(?!\w)\.?"
    r"(?(parenthesis)[ \t]*\))"
)
# The two daily amount notes in 21 CFR 101.36(e)(9)(ii) are separate from the serving amount.
_DAILY_AMOUNT_NOTE = (
    r"[ \t]*(?:\n[ \t]*)?\([ \t]*(?:"
    r"multiply[ \t]+amounts[ \t]+by[ \t]+[1-9][0-9]*[ \t]+for[ \t]+total[ \t]+daily[ \t]+amount|"
    rf"total[ \t]+daily[ \t]+amount[ \t]*:[ \t]*(?P<daily_amount>{_NUMBER})[ \t]*"
    rf"{_SERVING_UNIT}\b\.?[ \t]+per[ \t]+day)[ \t]*\)"
)
_NEXT_FACTS_ROW = r"(?:(?:servings|servs\.?)[ \t]+per[ \t]+container|amount[ \t]+per)\b"
_SERVING_SIZE = re.compile(
    rf"{_ROW_START}{_SERVING_LABEL}[ \t]*:?[ \t]*(?:\n[ \t]*)?"
    rf"{_QUANTITY}[ \t]*(?P<serving_unit>{_SERVING_UNIT})(?!\w)\.?(?:{_SERVING_EQUIVALENT})?"
    rf"(?:{_DAILY_AMOUNT_NOTE})?"
    r"(?:[ \t]+per[ \t]+serving\b)?[ \t]*\.?[ \t]*"
    rf"(?=$|[;|]|{_NEXT_FACTS_ROW})"
    rf"(?!(?:[;|\n][ \t]*)+(?:\([ \t]*)?{_PACKAGE_WORDING})"
    r"(?!\n[ \t]*(?:\(|/))",
    _LINE_FLAGS,
)
_INGREDIENT_COLUMN = r"(?:dietary[ \t]+)?(?:ingredients?|nutrients?)"
_DV_COLUMN = r"(?:%|percent)[ \t]*(?:of[ \t]+)?(?:daily[ \t]+value|dv)(?:[ \t]*\([ \t]*dv[ \t]*\))?"
_COLUMN_SEPARATOR = r"(?:[ \t]+|[ \t]*[|;][ \t]*)"
_FACTS_NUTRIENT_ROW = (
    rf"[^,\n;|]+(?:\n[ \t]*)?\b{_NUMBER}[ \t]*(?:(?:{_SECOND_UNIT}|{_SMALL_WEIGHT}|IU)\b|%(?=[\s;|]|$))"
)
_FACTS_COLUMN_START = (
    rf"(?:{_SERVING_LABEL}|{_NEXT_FACTS_ROW}|each[ \t]+|{_INGREDIENT_COLUMN}\b|"
    rf"{_DV_COLUMN}|{_FACTS_NUTRIENT_ROW})"
)
_WRAPPED_INGREDIENTS_LIST = (
    rf"{_INGREDIENT_SECTION}[ \t]*:[ \t]*(?:\n[ \t]*)+"
    rf"(?=[^\s:;|])(?!{_FACTS_COLUMN_START})."
)
_FACTS_END = re.compile(
    rf"{_ROW_START}(?:{_BODY_BOUNDARY}|{_FACTS_HEADING}|{_FACTS_IMAGE_MARKER}|{_FRONT_MARKER}|{_INGREDIENTS_WITH_TEXT}|"
    rf"{_WRAPPED_INGREDIENTS_LIST})",
    _LINE_FLAGS,
)
_AMOUNT_HEADING = re.compile(
    rf"{_ROW_START}(?:{_INGREDIENT_COLUMN}{_COLUMN_SEPARATOR})?{_AMOUNT_LABEL}\b[ \t]*:?"
    rf"(?:{_COLUMN_SEPARATOR}{_DV_COLUMN}[ \t]*[*†‡]?)?[ \t]*(?=$|[;|])",
    _LINE_FLAGS,
)
_IRON_ROW = re.compile(
    rf"{_ROW_START}iron\b(?:[ \t]*\([^\n;|]*\))?[ \t]*[:|;]?[ \t]*(?:\n[ \t]*)?"
    rf"{_QUANTITY}[ \t]*(?:{_SMALL_WEIGHT}|g|grams?)\b",
    _LINE_FLAGS,
)
_SOLID_ORAL_FORMS = frozenset({"tablet", "capsule", "caplet", "softgel", "gummy", "chew", "lozenge"})
_IRON_WARNING = re.compile(
    r"\bwarning\s*:?\s*accidental\s+overdose\s+of\s+iron[-\s]+containing\s+products\b"
    r"[^.!?;|]*\bfatal\s+poisoning\s+in\s+children\s+under\s+(?:6|six)\.?\s+"
    r"keep\s+this\s+product\s+out\s+of\s+(?:the\s+)?reach\s+of\s+children\.?\s+"
    r"in\s+case\s+of\s+accidental\s+overdose,?\s+call\s+a\s+doctor\s+or\s+"
    r"poison\s+control\s+center\s+immediately\b",
    re.IGNORECASE,
)
_CLAIM_MODIFIERS = r"(?:\s+[^\W\d_]+(?:[-'’][^\W\d_]+)*)"
_STRUCTURE_FUNCTION_CLAIM = re.compile(
    r"\b(?:helps?\s+)?(?:supports?|maintains?|promotes?|enhances?|builds?)\b"
    rf"{_CLAIM_MODIFIERS}{{0,5}}?\s+"
    r"(?:bones?|joints?|skin|hair|nails|sleep|relaxation|mood|memory|focus|digestion|immunity|"
    r"bowel\s+regularity|cell\s+integrity|immune\s+(?:health|system|function)|"
    r"(?:heart|bone|joint|muscle|digestive|cognitive|gut)\s+(?:health|function)|"
    r"energy(?:\s+(?:levels|metabolism|production))?|stress\s+response|blood\s+sugar|cholesterol|well[-\s]being)\b",
    re.IGNORECASE,
)
_STRUCTURE_FUNCTION_DISCLAIMER = re.compile(
    r"\b(?:this\s+statement\s+has|these\s+statements\s+have)\s+not\s+been\s+evaluated\s+"
    r"by\s+the\s+food\s+and\s+drug\s+administration\s*\.\s*"
    r"this\s+product\s+is\s+not\s+intended\s+to\s+diagnose\s*,\s*treat\s*,\s*cure\s*,?\s+"
    r"or\s+prevent\s+any\s+disease\b",
    re.IGNORECASE,
)
_DISEASE_CLAIM = re.compile(
    r"\b(?:diagnos(?:e|es|ing)|mitigat(?:e|es|ing)|treat(?:s|ing)?|cur(?:e|es|ing)|prevent(?:s|ing)?)\b"
    rf"{_CLAIM_MODIFIERS}{{0,6}}?\s+"
    r"(?:diseases?|anxiety|insomnia|depression|arthritis|diabetes|asthma|hypertension|high\s+blood\s+pressure|"
    r"cancers?|migraines?|influenza|flu|common\s+colds?|infections?|osteoporosis|eczema)\b",
    re.IGNORECASE,
)
_NEGATED_CLAIM = re.compile(
    r"\b(?:not|never|cannot|(?:don|doesn|can|won)['’]t)\s+"
    r"(?:(?:intended\s+(?:to|for)|(?:clinically\s+)?(?:proven|shown)\s+to|to|for)\s+)?"
    r"(?:(?:diagnose|mitigate|treat|cure|prevent)\s*(?:,|\bor\b|\band\b)\s*)*"
    r"(?:(?:and|or)\s+)?$",
    re.IGNORECASE,
)
_STATE = (
    r"(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|"
    r"MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|"
    r"VT|VA|WA|WV|WI|WY|AS|GU|MP|PR|VI|AA|AE|AP)"
)
_PHONE = (
    r"(?<![\w+])(?:\+?1[ .-]?)?(?=\(?(?P<area>[2-9][0-9]{2}))"
    r"(?:\([2-9][0-9]{2}\)|[2-9][0-9]{2})[ .-]?[2-9][0-9]{2}[ .-]?[0-9]{4}(?!\w)"
)
_INTERNATIONAL_PHONE = r"(?<![\w+])(?:\+|00)[2-9]\d{0,2}[0-9 .()-]{5,19}[0-9](?!\w)"
_STREET_OR_BOX = (
    r"\b(?:[0-9]+[ \t]+[a-z0-9][^\n,;|]{0,75}?[ \t]+"
    r"(?:st(?:reet)?|ave(?:nue)?|way|dr(?:ive)?|rd|road|ln|lane|blvd|boulevard|ct|court|"
    r"pl|place|pkwy|parkway|cir(?:cle)?|hwy|highway|trl|trail)\b\.?"
    r"(?:[ \t]+(?:N|NE|E|SE|S|SW|W|NW)\b)?"
    r"|p\.?[ \t]*o\.?[ \t]+box[ \t]+[0-9]+[a-z]?\b)"
)
_ADDRESS_SEPARATOR = r"(?:[ \t]*(?:,[ \t]*(?:\n[ \t]*)?|\n[ \t]*)|[ \t]+)"
_ADDRESS_UNIT = r"(?:(?:suite|ste\.?|apt\.?|unit|floor|fl\.?)\b\.?[ \t]+|#[ \t]*)[a-z0-9-]{1,12}\b"
_CITY_WORD = r"[^\W\d_][^\W\d_.'’-]*(?:[.'’-][^\W\d_]+)*\.?"
_CITY = (
    r"(?!(?:made|manufactured|packed|distributed|imported|printed|warehouse|"
    r"telephone|phone|directions|contact|warning)\b)"
    rf"{_CITY_WORD}(?:[ \t]+{_CITY_WORD}){{0,8}}"
)
_MAILING_ADDRESS = (
    rf"{_STREET_OR_BOX}(?:{_ADDRESS_SEPARATOR}{_ADDRESS_UNIT})?"
    rf"{_ADDRESS_SEPARATOR}{_CITY}{_ADDRESS_SEPARATOR}{_STATE}\b"
    r"(?:[ \t]+|[ \t]*\n[ \t]*)[0-9]{5}(?:-[0-9]{4})?\b"
)
_CONTACT = re.compile(rf"(?P<international>{_INTERNATIONAL_PHONE})|{_PHONE}|{_MAILING_ADDRESS}", re.IGNORECASE)
_CONTACT_BREAK = re.compile(r"([;|!?]|(?<!\b[A-Z])(?<!\btel)\.(?=[ \t]+[A-Z]))", re.IGNORECASE)
_CONTACT_LABEL = re.compile(r"[ \t]*(?:(?:phone|telephone|tel\.?|call|address)[ \t]*:?)?[ \t]*", re.IGNORECASE)
_ADVERSE_TERM = r"(?:adverse[ \t-]+(?:events?|reactions?)|side[ \t-]+effects?)"
_REPORTING_PURPOSE = re.compile(
    rf"\breport(?:ing)?[ \t]+"
    rf"(?:(?:a|an|any|suspected|serious)[ \t]+)*{_ADVERSE_TERM}\b"
    rf"|\b{_ADVERSE_TERM}[ \t]+(?:reports?|reporting)\b",
    re.IGNORECASE,
)
_ADVERSE_TOPIC = re.compile(rf"\b(?:for|about|regarding)[ \t]+(?:serious[ \t]+)?{_ADVERSE_TERM}\b", re.IGNORECASE)
_THIRD_PARTY_CONTACT = re.compile(
    r"\b(?:a|the|your|call|phone|contact|to)[ \t]+(?:doctor|physician|clinician|pharmacist|nurse|hospital|"
    r"health[ \t-]*care[ \t]+(?:provider|professional))\b"
    r"|\b(?:local|nearest)[ \t]+hospital\b|\b(?:registered|licensed|triage|on[ -]call)[ \t]+nurse\b"
    r"|\b(?:call|phone|contact|to)[ \t]+(?:[a-z][a-z'-]*[ \t]+){1,5}hospital\b"
    r"|\b(?:to|call|contact|at|with)[ \t]+(?:the[ \t]+)?"
    r"(?:fda|food[ \t]+and[ \t]+drug[ \t]+administration|cdc|health[ \t]+department)\b"
    r"|\b(?:medwatch|poison[ \t]+control(?:[ \t]+center)?)\b",
    re.IGNORECASE,
)
_OTHER_PURPOSE = r"(?:wholesale(?:[ \t]+orders?)?|sales(?:[ \t]+orders?)?|orders?|ordering|fax|nutrition[ \t]+information)"
_OTHER_CONTACT_PURPOSE = re.compile(rf"\b{_OTHER_PURPOSE}\b", re.IGNORECASE)
_CANADIAN_AUDIENCE = (
    r"(?:canadian[ \t]+(?:customers?|consumers?|residents?)|"
    r"(?:customers?|consumers?|residents?)[ \t]+in[ \t]+canada|canada)"
)
_EXCLUSIVE = r"(?:only|solely|exclusively)"
_CANADA_ONLY = (
    rf"(?:{_CANADIAN_AUDIENCE}[ \t]+{_EXCLUSIVE}|{_EXCLUSIVE}[ \t]+(?:for|to)[ \t]+{_CANADIAN_AUDIENCE})"
)
_CANADA_ONLY_LABEL = re.compile(rf"[ \t]*(?:\([ \t]*)?(?:for[ \t]+)?{_CANADA_ONLY}[ \t.)]*", re.IGNORECASE)
_RESTRICTED_CONTACT_PURPOSE = re.compile(
    rf"\b(?:{_EXCLUSIVE}[ \t]+(?:be[ \t]+used[ \t]+)?(?:for[ \t]+)?{_OTHER_PURPOSE}"
    rf"|{_OTHER_PURPOSE}(?:[ \t]+use)?[ \t]+{_EXCLUSIVE}"
    rf"|(?:restricted|reserved)[ \t]+(?:to|for)[ \t]+(?:{_OTHER_PURPOSE}|{_CANADIAN_AUDIENCE})"
    rf"|{_CANADA_ONLY})\b",
    re.IGNORECASE,
)
_SAME_CONTACT = re.compile(
    r"\b(?:this|that|same|the[ \t]+(?:same|above|reporting))[ \t]+"
    r"(?:(?:phone|telephone|contact|reporting|mailing)[ \t]+)?"
    r"(?P<kind>number|phone|telephone|address|contact|line)\b",
    re.IGNORECASE,
)
_NEGATION = (
    r"(?:never|cannot|(?:do|does|should|will|must)[ \t]+not|don['’]t|doesn['’]t|can['’]t|won['’]t)"
)
_NEGATED_CONTACT_ACTION = re.compile(
    rf"\b{_NEGATION}[ \t]+(?:(?:ever|directly)[ \t]+)?"
    r"(?:call|dial|phone|telephone|write|mail|text|contact|use)\b"
    r"(?:[ \t]+(?:(?:the|this|that|our)[ \t]+)?(?:following[ \t]+)?"
    r"(?:(?:phone|telephone|mailing)[ \t]+)?(?:number|address|line|hotline|office|phone|telephone))?"
    r"(?:[ \t]+(?:at|on|to))?[ \t:.,–-]*$",
    re.IGNORECASE,
)
_NEGATED_REPORTING = re.compile(
    rf"\b{_NEGATION}[ \t]+(?:report|accept|receive|submit|send|handle)\b[^.!?;|\n]{{0,90}}?\b{_ADVERSE_TERM}\b"
    rf"|\b{_NEGATION}[ \t]+(?:use|be[ \t]+used|call|dial|telephone|contact|write)\b[^.!?;|\n]{{0,90}}?"
    rf"\b(?:to[ \t]+report|for[ \t]+reporting)[ \t]+(?:(?:a|an|any|suspected|serious)[ \t]+)*{_ADVERSE_TERM}\b"
    rf"|\b(?:not[ \t]+(?:intended[ \t]+)?for|no)[ \t]+(?:(?:serious|suspected)[ \t]+)*{_ADVERSE_TERM}"
    r"[ \t]+(?:reports?|reporting)\b",
    re.IGNORECASE,
)
_EXPLICIT_FOREIGN = re.compile(
    r"\b(?:foreign|international|canada|canadian|mexico|mexican|u\.?k\.?|united[ \t]+kingdom|"
    r"non[- \t]?(?:u\.?s\.?(?:a\.?)?|united[ \t]+states)|"
    r"outside[ \t]+(?:of[ \t]+)?(?:the[ \t]+)?(?:u\.?s\.?(?:a\.?)?|united[ \t]+states))\b",
    re.IGNORECASE,
)


def _front_lines(text: str) -> Iterator[tuple[str, int, bool]]:
    # The preamble stands in for the front panel until a body heading appears.
    in_front = True
    marked_front = False
    offset = 0
    for line in text.split("\n"):
        if _FRONT_HEADING.fullmatch(line):
            in_front = True
            marked_front = True
        elif _BODY_HEADING.match(line):
            in_front = False
        elif in_front:
            yield line, offset, marked_front
        offset += len(line) + 1


def _paired_declaration(text: str) -> Optional[tuple[Span, re.Match]]:
    # A paired declaration can identify the front panel in an unmarked transcript.
    in_other_panel = False
    offset = 0
    for line in text.split("\n"):
        if _FRONT_HEADING.fullmatch(line):
            in_other_panel = False
        elif _OTHER_HEADING.match(line):
            in_other_panel = True
        elif not in_other_panel and not _BODY_HEADING.match(line):
            identity = _PAIRED_IDENTITY.match(text, offset)
            if identity:
                for pattern in (_EXPLICIT_NET, _SUFFIX_NET, _BARE_NET):
                    quantity = pattern.match(text, identity.end())
                    if quantity and is_positive_quantity(quantity["quantity"]):
                        return identity.span("identity"), quantity
        offset += len(line) + 1
    return None


def _match_identity(text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    for line, offset, _ in _front_lines(text):
        stripped = line.lstrip(" \t")
        match = _IDENTITY.match(stripped)
        if match:
            offset += len(line) - len(stripped)
            return "present", ((offset + match.start(), offset + match.end()),)
    paired = _paired_declaration(text)
    if paired:
        return "present", (paired[0],)
    return "missing", ()


def _net_pair_conflicts(match: re.Match) -> bool:
    secondary = match["secondary"]
    if secondary is None:
        return False
    if not is_positive_quantity(secondary):
        return True
    primary_unit = match["primary_unit"]
    if match.groupdict().get("per_unit") or re.fullmatch(_COUNT_UNIT, primary_unit, re.IGNORECASE):
        return False
    return measurements_conflict(
        match["quantity"].replace(",", ""), primary_unit,
        secondary.replace(",", ""), match["secondary_unit"],
    ) is not False


def _net_quantity_cue(text: str) -> tuple[str, Optional[re.Match]]:
    ambiguous = None
    for _, offset, marked_front in _front_lines(text):
        patterns = (_EXPLICIT_NET, _SUFFIX_NET, _BARE_NET)
        if marked_front:
            patterns += (_PAIRED_VOLUME,)
        for pattern in patterns:
            match = pattern.match(text, offset)
            if match and is_positive_quantity(match["quantity"]):
                return ("review" if _net_pair_conflicts(match) else "present"), match
        weight = _BARE_WEIGHT.match(text, offset)
        if weight and is_positive_quantity(weight["quantity"]):
            if _net_pair_conflicts(weight):
                return "review", weight
            if not ambiguous:
                ambiguous = weight
            continue
        malformed_patterns = _MALFORMED_NET_PAIRS if marked_front else _MALFORMED_NET_PAIRS[:-1]
        for pattern in malformed_patterns:
            match = pattern.match(text, offset)
            if match and is_positive_quantity(match["quantity"]):
                return "review", match
    paired = _paired_declaration(text)
    if paired:
        _, match = paired
        return ("review" if _net_pair_conflicts(match) else "present"), match
    return ("review", ambiguous) if ambiguous else ("missing", None)


def _match_net_quantity(text: str) -> tuple[str, tuple[Span, ...]]:
    status, match = _net_quantity_cue(text)
    return status, (match.span(),) if match else ()


def _count_serving_unit(unit: str) -> str:
    if not _COUNT_SERVING_UNIT.fullmatch(unit):
        return ""
    if re.fullmatch(VEGETABLE_CAPSULE, unit, re.IGNORECASE):
        return "capsule"
    name = re.sub(r"[ \t-]+", "", unit.casefold())
    if name.endswith(("scoop", "scoops")):
        return "scoop"
    aliases = {"gummie": "gummy", "softgelcap": "softgel", "gelcap": "softgel", "sachet": "packet"}
    name = name.rstrip("s")
    return aliases.get(name, name)


def _serving_amounts_conflict(
    primary_quantity: str, primary_label_unit: str, secondary_quantity: str, secondary_label_unit: str,
) -> Optional[bool]:
    primary_unit = _count_serving_unit(primary_label_unit)
    secondary_unit = _count_serving_unit(secondary_label_unit)
    primary_quantity = primary_quantity.replace(",", "")
    secondary_quantity = secondary_quantity.replace(",", "")
    if primary_unit and secondary_unit:
        if primary_unit != secondary_unit:
            return None if "packet" in (primary_unit, secondary_unit) else True
        primary = quantity_value(primary_quantity)
        secondary = quantity_value(secondary_quantity)
        return primary is None or secondary is None or primary != secondary
    return measurements_conflict(primary_quantity, primary_label_unit, secondary_quantity, secondary_label_unit)


def _facts_matches(text: str, cue: re.Pattern) -> Iterator[tuple[re.Match, tuple[int, int]]]:
    title = _FACTS_TITLE.search(text)
    if not title:
        return
    start = title.end()
    boundary = _FACTS_END.search(text, start)
    end = boundary.start() if boundary else len(text)
    for match in cue.finditer(text[start:end]):
        fields = match.groupdict()
        quantities = (fields.get("quantity"), fields.get("secondary"), fields.get("daily_amount"))
        if all(quantity is None or is_positive_quantity(quantity) for quantity in quantities):
            yield match, (start + match.start(), start + match.end())


def serving_size_cue(text: str) -> tuple[str, tuple[Span, ...], Optional[tuple[str, str]]]:
    previous_rows = {}
    for match, span in _facts_matches(text, _SERVING_SIZE):
        quantity, unit = match["quantity"], match["serving_unit"]
        amounts = [(quantity, unit)]
        secondary = match["secondary"]
        if secondary is not None:
            secondary_unit = match["secondary_unit"]
            if _serving_amounts_conflict(quantity, unit, secondary, secondary_unit):
                return "review", (span,), None
            amounts.append((secondary, secondary_unit))
        for previous, previous_span in previous_rows.values():
            comparisons = [
                _serving_amounts_conflict(previous_quantity, previous_unit, amount, amount_unit)
                for previous_quantity, previous_unit in previous
                for amount, amount_unit in amounts
            ]
            if True in comparisons or False not in comparisons:
                return "review", (previous_span, span), None
        # Identical units agree exactly, so retain one row per set of spellings.
        key = tuple("".join(amount_unit.casefold().split()).rstrip(".") for _, amount_unit in amounts)
        previous_rows.setdefault(key, (amounts, span))
    if previous_rows:
        for amounts, span in previous_rows.values():
            if not any(_count_serving_unit(amount_unit) for _, amount_unit in amounts):
                status, package = _net_quantity_cue(text)
                # A packet count can describe packaging for a powder or liquid.
                if status == "present" and _count_serving_unit(package["primary_unit"]) not in ("", "packet"):
                    return "review", (package.span(), span), None
                break
        amounts, span = next(iter(previous_rows.values()))
        return "present", (span,), amounts[0]
    return "missing", (), None


def _match_serving_size(text: str) -> tuple[str, tuple[Span, ...]]:
    status, spans, _ = serving_size_cue(text)
    return status, spans


def _match_amount_heading(text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    for _, span in _facts_matches(text, _AMOUNT_HEADING):
        return "present", (span,)
    return "missing", ()


def _match_iron_warning(text: str) -> tuple[str, tuple[Span, ...]]:
    iron = next((span for _, span in _facts_matches(text, _IRON_ROW)), None)
    if iron is None:
        return "review", ()

    forms = {
        _count_serving_unit(unit)
        for match, _ in _facts_matches(text, _SERVING_SIZE)
        for unit in (match["serving_unit"], match["secondary_unit"])
        if unit
    }
    if forms.isdisjoint(_SOLID_ORAL_FORMS):
        status, package = _net_quantity_cue(text)
        if status != "present" or _count_serving_unit(package["primary_unit"]) not in _SOLID_ORAL_FORMS:
            return "review", ()

    warning = _IRON_WARNING.search(text)
    return ("present", (warning.span(),)) if warning else ("missing", (iron,))


def _match_structure_function_disclaimer(text: str) -> tuple[str, tuple[Span, ...]]:
    if _STRUCTURE_FUNCTION_DISCLAIMER.search(text):
        return "review", ()
    claims = _claim_spans(text, _STRUCTURE_FUNCTION_CLAIM)
    return ("missing", claims) if claims else ("review", ())


def _match_disease_claim(text: str) -> tuple[str, tuple[Span, ...]]:
    return "review", _claim_spans(text, _DISEASE_CLAIM)


def _claim_spans(text: str, pattern: re.Pattern) -> tuple[Span, ...]:
    return tuple(
        match.span() for match in pattern.finditer(text)
        if not _NEGATED_CLAIM.search(text[max(0, match.start() - 120):match.start()])
    )


def _contact_key(match: re.Match) -> tuple[str, str]:
    if match["area"]:
        return "phone", re.sub(r"\D", "", match.group())[-10:]
    if match["international"]:
        return "phone", re.sub(r"\D", "", match.group())
    address = match.group().casefold()
    address = re.sub(r"\bp\.?[ \t]*o\.?(?=[ \t]+box\b)", "po", address)
    address = re.sub(r"[.,]", " ", address)
    return "address", " ".join(address.split())


def _referenced_contact(clause: str, preceding: str) -> tuple[str, str]:
    reference = _SAME_CONTACT.search(clause)
    if not (reference or _CANADA_ONLY_LABEL.fullmatch(clause)):
        return "", ""
    restricted = _RESTRICTED_CONTACT_PURPOSE.search(clause) or _NEGATED_CONTACT_ACTION.search(clause)
    if not restricted or _CONTACT.search(clause):
        return "", ""

    # Resolve the reference against the nearest contact within two line breaks.
    preceding = "\n".join(preceding.split("\n")[-3:])
    last = None
    for candidate in _CONTACT.finditer(preceding):
        last = candidate
    if last is None:
        return "", ""
    key = _contact_key(last)
    if reference is None:
        return key
    kind = reference["kind"].casefold()
    expected_kind = "address" if kind == "address" else "phone"
    if kind == "contact" or key[0] == expected_kind:
        return key
    return "", ""


def _match_adverse_contact(text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    ambiguous = ()
    confirmed = ()
    reporting_contacts = {}
    restricted_contacts = {}
    for match in _CONTACT.finditer(text):
        start, end = match.span()
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        if line_end == -1:
            line_end = len(text)
        prefix = _CONTACT_BREAK.split(text[line_start:start])[-1]
        suffix = _CONTACT_BREAK.split(text[end:line_end])[0]
        purpose = prefix + " " + suffix
        purpose_start = line_start

        # A bare contact or a contact label can continue the preceding heading.
        if line_start and _CONTACT_LABEL.fullmatch(prefix) and not _REPORTING_PURPOSE.search(purpose):
            previous_start = text.rfind("\n", 0, line_start - 1) + 1
            heading = text[previous_start:line_start - 1]
            prefix = heading + " " + prefix
            purpose = heading + " " + purpose
            purpose_start = previous_start

        unrelated = _OTHER_CONTACT_PURPOSE.search(purpose)
        area = match.group("area")
        uncertain = area is not None and area not in _US_AREA_CODES
        foreign = match.group("international") or _EXPLICIT_FOREIGN.search(purpose)
        evidence = ((purpose_start, line_end),)
        key = _contact_key(match)
        blocked_action = _NEGATED_CONTACT_ACTION.search(prefix)
        if blocked_action or _RESTRICTED_CONTACT_PURPOSE.search(purpose):
            restricted_contacts.setdefault(key, evidence)
        if _REPORTING_PURPOSE.search(purpose):
            if unrelated or foreign or blocked_action or _NEGATED_REPORTING.search(purpose):
                return "review", confirmed + evidence
            if uncertain or _THIRD_PARTY_CONTACT.search(purpose):
                if not ambiguous:
                    ambiguous = evidence
                continue
            reporting_contacts.setdefault(key, evidence)
            if not confirmed:
                confirmed = evidence
        elif not (unrelated or foreign or ambiguous):
            ambiguous = (match.span(),)

    # Inspect separate clauses before accepting a contact as a positive cue.
    for key, evidence in restricted_contacts.items():
        if key in reporting_contacts:
            return "review", reporting_contacts[key] + evidence
    for line in re.finditer(r"[^\n]+", text):
        clause_start = line.start()
        for clause in _CONTACT_BREAK.split(line.group()):
            if _NEGATED_REPORTING.search(clause) or (
                _EXPLICIT_FOREIGN.search(clause)
                and (_REPORTING_PURPOSE.search(clause) or _ADVERSE_TOPIC.search(clause))
            ):
                return "review", confirmed + (line.span(),)
            preceding = text[max(0, clause_start - 240):clause_start]
            referenced = _referenced_contact(clause, preceding)
            if referenced in reporting_contacts:
                return "review", reporting_contacts[referenced] + (line.span(),)
            clause_start += len(clause)
    if confirmed:
        return "present", confirmed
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
        matcher=_match_identity,
        context="The checker looks for an identity before the first body section, under a front-panel heading, "
        "or next to a package quantity in an unmarked transcript. Check that the descriptor is appropriate "
        "and appears prominently on each principal display panel.",
    ),
    Rule(
        "US-NET-QUANTITY",
        "Net quantity of contents",
        "Look for a count, weight, or volume declaration for the whole package.",
        (_cfr("101.7", "(a), (f)-(j)"), _guide("iii", "net-quantity-contents", "questions 1-3, 9")),
        matcher=_match_net_quantity,
        context="Transcribe the declaration before the first body section, under a front-panel marker, "
        "or next to the statement of identity in an unmarked transcript. "
        "Mark the front panel for metric-first paired volume. Weight without a net declaration needs "
        "review. Check the actual amount, placement, type size and required units. The older FDA guide cites "
        "former 21 CFR 101.105, now 21 CFR 101.7.",
    ),
    Rule(
        "US-FACTS-TITLE",
        "Supplement Facts title",
        "Look for the Supplement Facts title in the label transcript.",
        (_facts("(a), (e)(1), (h), and (i)(2)"), _guide("iv", "nutrition-labeling", "questions 1, 35, 44-46")),
        groups=((_FACTS_TITLE.pattern,),),
        context="The baseline assumes ordinary nonexempt retail packaging. Confirm the actual panel, "
        "its prominence and any exemption or small-package alternative.",
    ),
    Rule(
        "US-SERVING-SIZE",
        "Serving size",
        "Look for a Serving Size declaration with a quantity and a unit.",
        (
            _facts("(b)(1)(i), (i)(2)"),
            _cfr("101.12", "(b), Table 2 (Miscellaneous category)"),
            _guide("iv", "nutrition-labeling", "questions 4-5, 52"),
        ),
        matcher=_match_serving_size,
        context="The checker screens the first recognizable Supplement Facts section. When the package count names "
        "a form such as capsules or tablets, it flags a serving stated only by weight or volume. State how many "
        "units of the product make up a serving, for example 1 capsule (500 mg). Check that the unit suits the "
        "form and that the amount matches the directions per eating occasion. Verify placement and permitted "
        "abbreviations. For supported cross-unit comparisons, the checker flags differences greater than 5% of "
        "the larger converted amount.",
    ),
    Rule(
        "US-AMOUNT-HEADING",
        "Per-serving amount heading",
        "Look for Amount Per Serving or a heading that identifies the serving in terms of the product's form.",
        (
            _facts("(b)(2)(i)(A), (b)(2)(iii)(A), (b)(3)(i), and (e)(7)"),
            _guide("iv", "nutrition-labeling", "questions 16-18, 29-30"),
        ),
        matcher=_match_amount_heading,
        context="The checker screens the first recognizable Supplement Facts section. Check that the "
        "heading matches the actual serving and that the label gives the required "
        "amounts per serving. Product-specific and package exceptions require review.",
    ),
    Rule(
        "US-ADVERSE-EVENT-CONTACT",
        "Domestic serious adverse event contact",
        "Look for a domestic phone or mailing address associated with adverse event reporting.",
        (
            Source("21 U.S.C. 343(y)", _ACT, _REVIEWED),
            Source("FDA adverse event labeling guidance, section III, questions 1-2", _ADVERSE_EVENT_GUIDE, _REVIEWED),
            Source("NANPA NPA database, in-service US geographic assignments", _NPA_REPORTS, _REVIEWED),
        ),
        matcher=_match_adverse_contact,
        context="FDA recommends stating the reporting purpose. General, clinician and agency contacts, "
        "uncertain phone origins and contradictory or foreign reporting instructions need review. "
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
        manual_group="Label and packaging",
    ),
    Rule(
        "US-SERVINGS-PER-CONTAINER",
        "Servings per container",
        "Compare the servings count to the package quantity and declared serving size. Determine whether "
        "the net quantity declaration already states the same information.",
        (_facts("(b)(1)(ii)"), _guide("iv", "nutrition-labeling", "question 3")),
        context="The separate subheading can be omitted in that case. Review its placement when included.",
        manual_group="Label and packaging",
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
        manual_group="Product composition",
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
        manual_group="Product composition",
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
        manual_group="Product composition",
    ),
    Rule(
        "US-OTHER-INGREDIENTS",
        "Ingredient statement",
        "Reconcile the full formulation with the nutrition panel and ingredient list. Check the correct "
        "heading, common names, order by weight and required placement when a separate list is needed.",
        (_cfr("101.4", "(a)(1), (g)"), _facts("(d)"), _guide("v", "ingredient-labeling", "questions 2-7")),
        context="A separate list may be unnecessary when all ingredients are declared in Supplement Facts.",
        manual_group="Product composition",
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
        manual_group="Product composition",
    ),
    Rule(
        "US-IRON-WARNING",
        "Iron warning for applicable products",
        "If the supplement is a solid oral dosage form containing iron or iron salts as an iron source, "
        "check the required warning wording and placement on the applicable packaging.",
        (_cfr("101.17", "(e)"),),
        matcher=_match_iron_warning,
        context="The text check uses a quantified iron row in Supplement Facts and a recognized solid oral form. "
        "Check the wording, prominence and box on the applicable packaging and labeling.",
        manual_group="Claims and records",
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
        manual_group="Claims and records",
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
        manual_group="Label and packaging",
    ),
    Rule(
        "US-FACTS-EXEMPTIONS",
        "Nutrition exemptions and special formats",
        "Consider any documented nutrition labeling exemption or special format before acting on a missing "
        "nutrition cue. Check package size, distribution, claims and business facts as applicable.",
        (_facts("(f)(2), (h)-(i)"), _guide("iv", "nutrition-labeling", "questions 44-58")),
        context="This checklist uses the standard retail baseline and does not determine exemption eligibility.",
        priority_manual=True,
    ),
)


_CLAIM_CUE_RULES = (
    Rule(
        "US-STRUCTURE-FUNCTION-DISCLAIMER",
        "Structure/function disclaimer text",
        "The transcript has possible structure/function wording without the full FDA disclaimer text.",
        (_cfr("101.93", "(b)-(f)"),),
        matcher=_match_structure_function_disclaimer,
        context="Confirm claim classification and check disclaimer placement, linkage and type size on the artwork.",
    ),
    Rule(
        "US-DISEASE-CLAIM",
        "Possible disease claim",
        "Review wording that pairs an action such as treat, cure, or prevent with a disease or condition term.",
        (_cfr("101.93", "(f)-(g)"),),
        matcher=_match_disease_claim,
        context="Confirm the wording in context and check whether the product qualifies for any authorized health claim.",
    ),
)


_FACTS_ROW_RULES = frozenset({"US-SERVING-SIZE", "US-AMOUNT-HEADING"})
_FACTS_IMAGE_RULE = Rule(
    "US-FACTS-IMAGE",
    "Supplement Facts image",
    "The Supplement Facts panel is an image. Check it by eye for the title, serving size and per-serving amount heading.",
    (_facts("(a), (b)(1)-(3), and (e)(1)"), _guide("iv", "nutrition-labeling", "questions 1, 4-5, 16-18, 35")),
    manual_group="Label and packaging",
)


def evaluate_transcript(text: str) -> tuple[Finding, ...]:
    findings = evaluate(text, RULES)
    findings += tuple(finding for finding in evaluate(text, _CLAIM_CUE_RULES) if finding.line_ranges)
    if any(finding.rule.id in _FACTS_ROW_RULES and finding.status != "missing" for finding in findings):
        return findings
    if not any(_FACTS_IMAGE_HEADING.fullmatch(line) for line in text.splitlines()):
        return findings
    image = Finding(_FACTS_IMAGE_RULE, "review", ())
    return tuple(
        image if finding.rule.id == "US-FACTS-TITLE" else finding
        for finding in findings if finding.rule.id not in _FACTS_ROW_RULES
    )

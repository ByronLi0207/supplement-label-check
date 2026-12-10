"""English and French text cues for Canada's amended NHP labelling rules."""

from datetime import date
import re
from typing import Iterator, Optional

from .rules import Rule, Source, Span
from .transcript import (
    FRONT_PANEL, OTHER_PANELS, SPACE_GROUPED_INTEGER, is_positive_quantity, measurements_conflict, quantity_value,
)


_ACCESSED = "2026-12-01"
_REGULATIONS = "https://laws-lois.justice.gc.ca/eng/regulations/SOR-2003-196/FullText.html"
_GUIDE = (
    "https://www.canada.ca/en/health-canada/services/drugs-health-products/"
    "natural-non-prescription/legislation-guidelines/guidance-documents/labelling.html"
)
_AMENDING_REGULATIONS = "https://gazette.gc.ca/rp-pr/p2/2022/2022-07-06/html/sor-dors146-eng.html"
_EXEMPTION_ORDER = "https://gazette.gc.ca/rp-pr/p2/2025/2025-03-26/html/sor-dors94-eng.html"
_FORMER_SECTION_93 = (
    "https://laws-lois.justice.gc.ca/eng/regulations/sor-2003-196/section-93-20210331.html"
)
_BULLETIN_BASE = (
    "https://www.canada.ca/en/health-canada/services/licences-authorizations-registrations-drug-health-products/"
    "licence-authorization-registration-forms-drug-health-products/natural-health-product-licensing/"
    "bulletin/"
)
_LICENCE_DATABASE = (
    "https://www.canada.ca/en/health-canada/services/drugs-health-products/natural-non-prescription/"
    "applications-submissions/product-licensing/licensed-natural-health-products-database.html"
)


def _reg(section: str, description: str = "") -> Source:
    return Source(
        f"Natural Health Products Regulations, {description or 'section ' + section}",
        f"{_REGULATIONS}#s-{section}",
        _ACCESSED,
    )


def _guide(anchor: str, description: str) -> Source:
    return Source(f"Health Canada labelling guidance, {description}", f"{_GUIDE}#{anchor}", _ACCESSED)


def _bulletin(article: str, description: str) -> Source:
    return Source(f"Health Canada licensing bulletin {description}", f"{_BULLETIN_BASE}{article}.html", _ACCESSED)


_COUNT_FORMS = (
    r"tablets?|comprim[ée]s?",
    r"capsules?|g[ée]lules?",
    r"soft[ -]?gels?",
    r"caplets?",
    r"gumm(?:y|ies)|gommes?",
    r"lozenges?|pastilles?",
    r"sachets?|packets?",
    r"vials?|fioles?",
    r"ampoules?",
    r"doses?",
    r"drops?|gouttes?",
)
_COUNT_UNIT = "(?:" + "|".join(_COUNT_FORMS) + ")"
_WEIGHT_OR_VOLUME = r"(?:kg|g|mg|mcg|[µμ]g|l|ml|cl|fl\.?[ \t]*oz|oz[ \t]+liq|oz|lb)"
_NUMBER = rf"(?:{SPACE_GROUPED_INTEGER}|[0-9]+)(?:[.,][0-9]+)?"
_DECIMAL = rf"(?:{_NUMBER}|[.,][0-9]+)"
_QUANTITY_SIGNS = r"+\-−‐‑–—±＋﹢﹣－"
_QUANTITY_SPACE = r"[ \t]*(?:\n[ \t]*)?"
_QUANTITY_SIGN = rf"(?:[{_QUANTITY_SIGNS}]{_QUANTITY_SPACE})*"
_FRACTION = (
    rf"(?:[0-9]+[ \t]+)?{_DECIMAL}"
    rf"(?:{_QUANTITY_SPACE}[/⁄]{_QUANTITY_SPACE}{_QUANTITY_SIGN}{_DECIMAL})+"
)
_VULGAR_DIGIT = r"[¼½¾⅐-⅞↉]"
_VULGAR_FRACTION = rf"(?:[0-9]+[ \t]*)?{_VULGAR_DIGIT}"
_QUANTITY_VALUE = rf"{_QUANTITY_SIGN}(?:{_FRACTION}|{_VULGAR_FRACTION}|{_DECIMAL})"
_QUANTITY_START = rf"(?<![\w.,/⁄{_QUANTITY_SIGNS}])"
_QUANTITY_TOKEN = rf"{_QUANTITY_START}(?P<quantity>{_QUANTITY_VALUE})"
_DOSE_RANGE = (
    rf"(?:{_QUANTITY_SPACE}(?:[-‐‑–—]|\b(?:to|[àa])\b){_QUANTITY_SPACE}"
    rf"(?P<upper>{_QUANTITY_VALUE}))?"
)
_DOSE_UNIT = (
    rf"(?:{_COUNT_UNIT}|{_WEIGHT_OR_VOLUME}|tsp|tbsp|teaspoons?|tablespoons?|"
    r"cuill[èe]res?(?:[ \t]+[àa][ \t]+(?:th[ée]|caf[ée]|soupe))?|"
    r"cups?|tasses?|scoops?|mesurettes?)"
)
_AMOUNT_UNIT = rf"(?:{_WEIGHT_OR_VOLUME}|i\.?u\.?|u\.?i\.?|cfu|ufc|ppm|ppb|%)"
_EXPIRY_HEADING = (
    r"(?:exp\.?|expir(?:y(?:[ \t]+date)?|ation(?:[ \t]+date)?|es)|"
    r"date[ \t]+(?:de[ \t]+p[ée]remption|d['’]expiration)|p[ée]remption)"
)
_LOT = (
    r"lot(?:[ \t]+(?:number|no\.?|n[°º]))?|\(L\)",
    r"(?:n[°ºo]\.?|num[ée]ro)[ \t]+de[ \t]+lot",
)
_LOT_VALUE = r"[A-Z0-9]+(?:[-._/]+[A-Z0-9]+)*"
_LOT_PLACEHOLDER = r"(?:pending|placeholder|tbd|n/a|unknown|unassigned|inconnue?)"
_LOT_LABEL_FRAGMENT = r"(?:number|no|n[°º])"
_MONTH_NAMES = (
    r"ja|jan(?:uary|vier)?",
    r"fe|f[ée]v(?:rier)?|feb(?:ruary)?",
    r"mr|mar(?:ch|s)?",
    r"al|apr(?:il)?|avr(?:il)?",
    r"ma|may|mai",
    r"jn|jun(?:e)?|juin",
    r"jl|jul(?:y)?|juil(?:let)?",
    r"au|aug(?:ust)?|ao[uû]t",
    r"se|sep(?:t(?:ember|embre)?)?",
    r"oc|oct(?:ober|obre)?",
    r"no|nov(?:ember|embre)?",
    r"de|d[ée]c(?:ember|embre)?",
)
_MONTH = r"(?:0?[1-9]|1[0-2]|" + "|".join(_MONTH_NAMES) + ")"
_DATE_SEPARATOR = r"(?:[ \t]*[-/][ \t]*|[ \t]+)"
_YEAR = r"[0-9]{4}"
_DAY = r"(?:0?[1-9]|[12][0-9]|3[01])"
_FULL_MONTH = (
    r"(?:january|janvier|february|février|march|mars|april|avril|may|mai|june|juin|"
    r"july|juillet|august|août|september|septembre|october|octobre|november|novembre|december|décembre)"
)
_FULL_MONTH_YEAR = rf"{_FULL_MONTH}{_DATE_SEPARATOR}{_YEAR}"
_BILINGUAL_EXPIRY_VALUE = (
    rf"{_YEAR}{_DATE_SEPARATOR}{_FULL_MONTH}[ \t]*/[ \t]*{_FULL_MONTH}|"
    rf"{_FULL_MONTH_YEAR}[ \t]*/[ \t]*{_FULL_MONTH_YEAR}"
)
_EXPIRY_VALUE = (
    rf"(?:{_BILINGUAL_EXPIRY_VALUE}|{_YEAR}{_DATE_SEPARATOR}{_MONTH}(?:{_DATE_SEPARATOR}{_DAY})?|"
    rf"{_DAY}{_DATE_SEPARATOR}{_MONTH}{_DATE_SEPARATOR}{_YEAR}|"
    rf"{_MONTH}{_DATE_SEPARATOR}(?:{_DAY}{_DATE_SEPARATOR})?{_YEAR})"
)

_MEDICINAL = (r"medicinal[ \t]+ingredients?", r"ingr[ée]dients?[ \t]+m[ée]dicin(?:al|aux)")
_NON_MEDICINAL = (
    r"(?:other[ \t]+)?non[- \t]medicinal[ \t]+ingredients?",
    r"(?:autres?[ \t]+)?ingr[ée]dients?[ \t]+non[- \t]m[ée]dicin(?:al|aux)",
)
_OTHER_INGREDIENTS = (r"other[ \t]+ingredients?", r"autres[ \t]+ingr[ée]dients?")
_NUTRITION = (
    r"nutrition(?:al)?[ \t]+(?:information|facts?)",
    r"(?:renseignements?[ \t]+nutritionnels?|informations?[ \t]+nutritionnelles?|"
    r"(?:tableau[ \t]+de[ \t]+la[ \t]+)?valeur[ \t]+nutritive)",
)
_USES = (
    r"use(?:s|\(s\))?|purpose|(?:recommended|suggested)[ \t]+uses?(?:[ \t]+or[ \t]+purpose)?",
    r"usages?(?:[ \t]+recommand[ée]s?)?|emplois?[ \t]+recommand[ée]s?|"
    r"utilisations?(?:[ \t]+recommand[ée]es?)?",
)
_STORAGE = (
    r"storage(?:[ \t]+(?:conditions?|instructions?))?",
    r"(?:conditions?[ \t]+(?:de[ \t]+(?:conservation|stockage)|d['’]entreposage)|"
    r"conservation|entreposage|stockage)",
)
_DIRECTIONS = (r"directions?|(?:recommended[ \t]+)?dose|dosage", r"mode[ \t]+d['’]emploi|posologie")
_CONTACT = (
    r"questions(?:[ \t]*\?)?|contact(?:[ \t]+information)?",
    r"questions(?:[ \t]*\?)?|(?:coordonn[ée]es|renseignements)(?:[ \t]+de[ \t]+contact)?|"
    r"informations?[ \t]+de[ \t]+contact|contactez[- \t]+nous",
)
_RISK = (
    r"warnings?|cautions?|precautions?|contra[-‑ \t]?indications?|allergens?|risks?|"
    r"adverse[ \t]+(?:effects?|reactions?)|side[ \t]+effects?|mises?[ \t]+en[ \t]+garde|"
    r"pr[ée]cautions?|contre[-‑ \t]?indications?|allerg[èe]nes?|risques?|"
    r"(?:effets?|r[ée]actions?)[ \t]+ind[ée]sirables?"
)
_NET_HEADING = (
    r"net(?:[ \t]+(?:amount|contents?|quantity|weight|wt\.?|volume))?",
    r"quantit[ée][ \t]+nette|contenu[ \t]+net|poids[ \t]+net|volume[ \t]+net",
)
_FRONT_PANEL = (
    FRONT_PANEL,
    r"espace[ \t]+principal|panneau[ \t]+(?:principal|avant)|face[ \t]+avant",
)
_NON_FRONT_PANEL = (
    OTHER_PANELS,
    r"(?:panneau|face)[ \t]+(?:arri[èe]re|lat[ée]rale?|d['’]informations?|de[ \t]+renseignements|"
    r"(?:de[ \t]+)?(?:gauche|droite)|lat[ée]rale?[ \t]+(?:gauche|droite)|"
    r"(?:du[ \t]+)?(?:dessus|dessous)|sup[ée]rieure?|inf[ée]rieure?)|dessus|dessous",
)
_PACKAGE = r"(?:bottles?|containers?|packages?|flacons?|bouteilles?|bo[îi]tes?|emballages?)"
_PACKAGE_REFERENCE = (
    rf"(?:per|par|/|in(?:[ \t]+(?:a|the|each))?|"
    rf"dans(?:[ \t]+(?:le|la|un|une|chaque))?)[ \t]*{_PACKAGE}\b"
)
_PACKAGE_COUNT_HEADING = (
    rf"(?:(?:(?:the|each|le|la|chaque)[ \t]+)?{_PACKAGE}[ \t]+(?:contains?|contient|count|contents?|size|de)|"
    rf"(?:contents?|count|size)[ \t]+(?:of|per)[ \t]+(?:the[ \t]+)?{_PACKAGE})"
)
_PRODUCT_NUMBER = r"\b(?:NPN|DIN[-\u2011]HM)[ \t]*(?::|#|[-–])?[ \t]*[0-9]{8}(?![\w-])"
_FLAGS = re.IGNORECASE | re.MULTILINE


def _section_items(*headings: tuple[str, str]) -> str:
    return "|".join(f"(?:{english}|{french})" for english, french in headings)


def _bilingual_heading(heading: tuple[str, str]) -> str:
    english, french = (f"(?:{label})" for label in heading)
    separator = r"[ \t]*[/|][ \t]*"
    return rf"(?:{english}(?:{separator}{french})?|{french}(?:{separator}{english})?)"


def _panel_heading(heading: tuple[str, str]) -> str:
    label = _bilingual_heading(heading)
    return rf"(?:{label}|\[[ \t]*{label}[ \t]*\])"


_FRONT_HEADING = _panel_heading(_FRONT_PANEL)
_NON_FRONT_HEADING = _panel_heading(_NON_FRONT_PANEL)
_CONTACT_HEADING = _bilingual_heading(_CONTACT)
_LOT_HEADING = _bilingual_heading(_LOT)
_USES_BOUNDARY = rf"{_bilingual_heading(_USES)}(?=[ \t]*(?:\([^\n)]*\)[ \t]*)?(?:[:/|–—-]|$))"
_BODY_HEADING = (
    rf"(?:{_section_items(_MEDICINAL, _NON_MEDICINAL, _OTHER_INGREDIENTS, _NUTRITION, _DIRECTIONS, _STORAGE)}|"
    rf"{_USES_BOUNDARY}|"
    rf"{_CONTACT_HEADING}|{_RISK}|"
    r"other[ \t]+information|autres[ \t]+renseignements|product[ \t]+facts|info[- ]produit|"
    r"drug[ \t]+facts|info[- ]m[ée]dicament)"
)
_NEXT_HEADING = (
    rf"(?:{_BODY_HEADING}|{_FRONT_HEADING}|{_NON_FRONT_HEADING}|{_EXPIRY_HEADING}|{_LOT_HEADING}|"
    rf"{_section_items(_NET_HEADING)}|{_PACKAGE_COUNT_HEADING}|NPN|DIN[- ]HM|product[ \t]+licen[cs]e[ \t]+holder)"
)
_HEADING_END = r"(?=[ \t:/|?(–—-]|$)"
_PANEL_END = r"(?=[ \t]*(?:$|[:–—-]))"
_PANEL_BOUNDARY = re.compile(
    rf"^[ \t]*(?:(?P<front>{_FRONT_HEADING}){_PANEL_END}|{_NON_FRONT_HEADING}{_PANEL_END}|"
    rf"{_BODY_HEADING}(?=[ \t:/|?(]|$))",
    _FLAGS,
)
_NET_MEASURE = (
    rf"(?:{_COUNT_UNIT}|{_WEIGHT_OR_VOLUME}|(?:kilo|milli|micro)?gram(?:me)?s?|"
    r"(?:milli|centi)?lit(?:re|er)s?|fluid[ \t]+ounces?|onces?[ \t]+fluides?|ounces?|onces?|pounds?|livres?)\b"
)
_NET_DELIMITER = rf"{_QUANTITY_SPACE}(?P<delimiter>\(|/){_QUANTITY_SPACE}"
_INCOMPLETE_NET_UNIT = rf"(?![0-9.,/⁄{_QUANTITY_SIGNS}]|{_QUANTITY_SPACE}{_NET_MEASURE})[^\n)]*?"
_NET_ALTERNATE = (
    rf"{_NET_DELIMITER}(?:(?P<alternate>{_QUANTITY_VALUE})"
    rf"(?:{_QUANTITY_SPACE}(?P<alternate_unit>{_NET_MEASURE})|{_INCOMPLETE_NET_UNIT})|"
    rf"(?P<translation>{_COUNT_UNIT})\b)?"
    rf"(?:[ \t]*\.?{_QUANTITY_SPACE}(?P<closing>\)))?"
)
_WRAPPED_NET_ALTERNATE = rf"\n[ \t]*[(\/]{_QUANTITY_SPACE}(?:{_QUANTITY_VALUE}|{_COUNT_UNIT}\b)"
_CONTINUATION_SPACE = r"(?:[ \t]+|[ \t]*\n[ \t]*)"
_PER_UNIT_CONTINUATION = (
    rf"\n[ \t]*(?:\([ \t]*)?(?:/|(?:per|par|for[ \t]+each|pour[ \t]+chaque)\b)"
    rf"{_CONTINUATION_SPACE}?(?:[^\W\d_]+{_CONTINUATION_SPACE}){{0,3}}(?:{_NUMBER}[ \t]+)?"
    rf"(?:dosage[ \t]+units?|servings?|portions?|unit[ée]s?|days?|jours?|{_COUNT_UNIT}|{_WEIGHT_OR_VOLUME})\b"
)
_NET_DECLARATION = (
    rf"(?P<quantity>{_NUMBER})[ \t]*(?P<unit>{_NET_MEASURE})(?:{_NET_ALTERNATE})?"
    rf"(?:[ \t]*{_PACKAGE_REFERENCE})?[ \t]*\.?[ \t]*$(?!{_PER_UNIT_CONTINUATION}|{_WRAPPED_NET_ALTERNATE})"
)
_EXPLICIT_NET_AMOUNT = re.compile(
    rf"^[ \t]*{_bilingual_heading(_NET_HEADING)}"
    rf"(?:[ \t]*:[ \t]*(?:\n[ \t]*)?|[ \t]*\n[ \t]*|[ \t]+){_NET_DECLARATION}",
    _FLAGS,
)
_STANDALONE_NET_AMOUNT = re.compile(rf"^[ \t]*{_NET_DECLARATION}", _FLAGS)
_FIELD_BREAK = rf"\n(?![ \t]*{_NEXT_HEADING}{_HEADING_END})[ \t]*"
_LOT_DECLARATION = re.compile(
    rf"^[ \t]*{_LOT_HEADING}(?:[ \t]*[:.\-–][ \t]*(?:{_FIELD_BREAK})?|[ \t]*{_FIELD_BREAK}|[ \t]+)"
    rf"(?P<value>[^ \t\n][^\n]*)$",
    _FLAGS,
)
_LOT_WITHOUT_VALUE = re.compile(rf"^[ \t]*{_LOT_HEADING}[ \t.:]*$", _FLAGS)
_EXPIRY_DECLARATION = re.compile(
    rf"(?<!\w){_EXPIRY_HEADING}[ \t]*:?[- \t]*(?:{_FIELD_BREAK})?"
    rf"(?P<value>{_EXPIRY_VALUE})(?=[ \t]*(?:[.,;)](?=[ \t]|$)|$))",
    _FLAGS,
)
_PACKAGE_QUALIFIER = rf"[ \t]*(?:\n[ \t]*)?{_PACKAGE_REFERENCE}"
_QUANTITY_UNIT_GAP = rf"[ \t]*(?:\n[ \t]*(?!{_NEXT_HEADING}{_HEADING_END}))?"
# Skip the whole digit run after a failed amount match if its ending cannot
# continue into a quantity or unit. Otherwise retry at the next digit group.
_GROUPED_NUMBER_WITHOUT_UNIT = (
    rf"{_QUANTITY_START}{SPACE_GROUPED_INTEGER}"
    rf"(?={_QUANTITY_SPACE}(?:\Z|[;|:)]|[.,](?![0-9])|"
    rf"(?!(?:{_DOSE_UNIT}|{_AMOUNT_UNIT}|to|[àa])\b|{_VULGAR_DIGIT})[^\W\d_]))"
)
_DOSE_AMOUNT = re.compile(
    rf"{_QUANTITY_TOKEN}{_DOSE_RANGE}{_QUANTITY_UNIT_GAP}{_DOSE_UNIT}\b(?!{_PACKAGE_QUALIFIER})"
    rf"|{_GROUPED_NUMBER_WITHOUT_UNIT}",
    _FLAGS,
)
_CONCENTRATION_MEASURE = (
    rf"(?:{_WEIGHT_OR_VOLUME}|(?:kilo|milli|micro)?gram(?:me)?s?|(?:milli|centi)?lit(?:re|er)s?)"
)
_CONCENTRATION_BASIS = (
    rf"{_QUANTITY_SPACE}(?:\([ \t]*)?(?:(?:/|(?:per|par|in|dans)\b)[ \t]*"
    rf"(?:(?:each|every|chaque)[ \t]+)?(?:{_NUMBER}[ \t]*)?{_CONCENTRATION_MEASURE}\b|"
    rf"[wmv][ \t]*/[ \t]*[wmv]\b)"
)
_INGREDIENT_AMOUNT = re.compile(
    rf"{_QUANTITY_TOKEN}{_QUANTITY_UNIT_GAP}(?P<ingredient_unit>{_AMOUNT_UNIT})(?!\w|{_PACKAGE_QUALIFIER})"
    rf"(?P<basis>{_CONCENTRATION_BASIS})?",
    _FLAGS,
)
_INGREDIENT_AMOUNT_SEARCH = re.compile(rf"{_INGREDIENT_AMOUNT.pattern}|{_GROUPED_NUMBER_WITHOUT_UNIT}", _FLAGS)
_INGREDIENT_AGGREGATE = re.compile(
    r"^(?:(?:total(?:e|es|s)?|totaux|(?:total[ \t]+)?(?:amount|quantity)|quantit[ée]s?)\b|"
    r"(?:each|per|par|pour[ \t]+chaque)\b|serving[ \t]+size\b|contains?\b|contient\b)",
    _FLAGS,
)
_INGREDIENT_NAVIGATION = re.compile(
    r"\b(?:see|refer[ \t]+to|consult|voir|consulte[rz]|reportez[- \t]+vous)\b[^\n]*"
    r"\b(?:panel|label|side|packages?|packets?|cartons?|bottles?|above|below|"
    r"panneau|face|[ée]tiquette|emballage|flacon|ci[- \t]dessus|ci[- \t]dessous)\b",
    _FLAGS,
)
_DOSE_VEHICLE = re.compile(
    rf"{_QUANTITY_SPACE}(?:(?:of|de|du|des)[ \t]+)?(?:[dl]['’])?"
    r"(?:(?:cold|warm|hot|plain|fresh|sparkling|still|carbonated|distilled|filtered|lukewarm|"
    r"room[-‑ \t]+temperature|froide?|chaude?|ti[èe]de)[ \t]+){0,2}"
    r"(?:water(?![-‑])|milk(?![ \t-]+thistle\b)|juice|broth|yogurt|diluent|solvent|carrier|"
    r"eau|lait|jus|bouillon|yogourt|diluant|solvant)\b",
    _FLAGS,
)
_DOSE_PRODUCT = re.compile(
    rf"{_QUANTITY_SPACE}(?:(?:of|de|du)[ \t]+)?(?:(?:this|the|ce|cette|le|la)[ \t]+)?"
    r"(?:product|supplement|produit|suppl[ée]ment|powder|poudre|tincture|teinture|extract|extrait)\b",
    _FLAGS,
)
_DOSE_NEGATION = re.compile(
    r"\b(?:do[ \t\n]+not|don['’]t|never|no[ \t\n]+more[ \t\n]+than|"
    r"(?:should|must|may|can|could|will|would|shall)[ \t\n]+not|cannot|"
    r"(?:shouldn|mustn|can|couldn|won|wouldn|shan)['’]t|"
    r"(?:ne[ \t\n]+|n['’])(?:[^\W\d_]+[ \t\n]+){0,4}(?:pas|jamais)|"
    r"pas[ \t\n]+plus[ \t\n]+de|sans[ \t\n]+d[ée]passer|"
    r"(?:stop|avoid|discontinue)[ \t\n]+(?:taking|using|giving|consuming)|"
    r"(?:cesser|cessez|[ée]viter|[ée]vitez)[ \t\n]+de[ \t\n]+(?:prendre|utiliser|donner|consommer))\b",
    _FLAGS,
)
_MIXING_VERBS = r"(?:mix|dissolve|dilute|reconstitute|m[ée]langer|m[ée]langez|dissoudre|dissolvez|diluer|diluez)"
_DOSE_ACTION = re.compile(
    r"\A[ \t\n]*(?:(?:if|when|to|si|lorsque|pour|afin[ \t]+de)\b[^,\n]*,[ \t\n]*)?"
    r"(?:(?:for[ \t]+|pour[ \t]+)?(?:les[ \t]+)?(?:adults?|adultes?|children|enfants?|adolescents?)"
    r"(?:[ \t]*[:,][ \t\n]*|[ \t\n]+))?"
    r"(?:(?:should|must|may|can|doit|doivent|devrait|devraient|peut|peuvent)[ \t\n]+)?"
    r"(?P<verb>take|use|swallow|chew|drink|apply|administer|give|consume|"
    r"prendre|prenez|utiliser|utilisez|avaler|avalez|m[âa]cher|m[âa]chez|boire|buvez|"
    r"appliquer|appliquez|administrer|administrez|consommer|consommez|"
    rf"{_MIXING_VERBS})\b"
    r"(?:[ \t\n]+(?:about|approximately|environ|orally|by mouth|par voie orale|a dose of|une dose de))?"
    r"[ \t\n]*\Z",
    _FLAGS,
)
_BARE_DOSE_PREFIX = re.compile(r"[ \t\n]*(?:(?:adults?|adultes?|children|enfants?)[ \t]*:[ \t\n]*)?", _FLAGS)
_CLAUSE_END = re.compile(r"(?<![0-9])\.|\.(?![0-9])|[!?;]|\b(?:but|mais)\b", _FLAGS)
_SECTION_CONTENT = rf"(?![ \t]*(?:$|{_NEXT_HEADING}{_HEADING_END}))"
_WRAPPED_START = r"(?::[ \t]*(?:\n[ \t]*)?|\n[ \t]*)"
_USE_BENEFIT = r"(?:helps?|supports?|aide(?:nt)?|contribue(?:nt)?)"
_BENEFIT_START = re.compile(rf"{_USE_BENEFIT}[ \t]+[^\n]*[^\W\d_]", _FLAGS)
_NON_INDICATION = re.compile(
    r"(?:(?:please|veuillez)[ \t]+)?"
    rf"(?:(?:{_RISK}|none|no|not|never|n/?a|unknown|pending|tbd|see|refer|consult|"
    r"read|follow|check|avoid|do[ \t]+not|don['’]t|keep[ \t]+out|use[ \t]+with[ \t]+caution|"
    r"use[ \t]+only|for[ \t]+(?:external[ \t]+use|.{1,50}\bonly)|"
    r"aucun[e]?|sans[ \t]+objet|ne[ \t]+pas|n['’]utilisez[ \t]+pas|"
    r"voir|lire|consulter|consultez|se[ \t]+reporter|reportez[- \t]+vous|"
    r"[ée]viter|[ée]vitez|tenir[ \t]+hors|hors[ \t]+de[ \t]+port[ée]e|r[ée]serv[ée]e?)\b|"
    r"(?:(?:this|the)[ \t]+product[ \t]+|(?:children|adults?|pregnant[ \t]+women)[ \t]+)?"
    r"(?:is|are|should|must|may|can|do)[ \t]+not\b|"
    r"(?:ce[ \t]+produit[ \t]+|les[ \t]+(?:enfants?|adultes?)[ \t]+)?"
    r"(?:n['’]est|ne[ \t]+(?:doit|doivent|devrait|devraient|peut|peuvent))[ \t]+pas\b|"
    rf"{_USE_BENEFIT}[ \t]+(?:no|nothing|not(?![ \t]+only\b)|aucun[e]?|pas)\b)",
    _FLAGS,
)


def _front_segments(text: str) -> Iterator[tuple[int, int, bool]]:
    start: Optional[int] = 0
    labelled = False
    for boundary in _PANEL_BOUNDARY.finditer(text):
        if start is not None:
            yield start, boundary.start(), labelled
        labelled = bool(boundary["front"])
        start = boundary.end() if labelled else None
    if start is not None:
        yield start, len(text), labelled


def _normalize_fraction_spacing(quantity: str) -> str:
    return re.sub(r"[ \t\n]*([/⁄])[ \t\n]*", r"\1", quantity)


def _first_positive_amount(matches: Iterator[re.Match[str]]) -> Optional[re.Match[str]]:
    for match in matches:
        if is_positive_quantity(match["quantity"]):
            return match
    return None


def _same_count_form(first: str, second: str) -> bool:
    return any(re.fullmatch(form, first, _FLAGS) and re.fullmatch(form, second, _FLAGS) for form in _COUNT_FORMS)


def _net_declaration_status(declaration: re.Match[str]) -> str:
    alternate, translation = declaration["alternate"], declaration["translation"]
    delimiter = declaration["delimiter"]
    if delimiter is None:
        return "present"
    if alternate is None and translation is None:
        return "review"
    if (delimiter == "(") != bool(declaration["closing"]):
        return "review"
    unit = declaration["unit"]
    if translation is not None:
        return "present" if _same_count_form(unit, translation) else "review"
    alternate_unit = declaration["alternate_unit"]
    if alternate_unit is None:
        return "review"
    alternate = _normalize_fraction_spacing(alternate)
    if not is_positive_quantity(alternate):
        return "review"
    # The shared conversion compares mass and volume; count-form synonyms compare exactly.
    if _same_count_form(unit, alternate_unit):
        first_count = quantity_value(declaration["quantity"])
        return "present" if first_count is not None and first_count == quantity_value(alternate) else "review"
    conflict = measurements_conflict(
        declaration["quantity"], unit, alternate, alternate_unit, allow_imperial_fl_oz=True,
    )
    return "present" if conflict is False else "review"


def _net_amount_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    explicit = _first_positive_amount(_EXPLICIT_NET_AMOUNT.finditer(text))
    ambiguous = None
    for start, end, labelled in _front_segments(text):
        amount = _first_positive_amount(_STANDALONE_NET_AMOUNT.finditer(text, start, end))
        if amount is None:
            continue
        if labelled or re.search(_PRODUCT_NUMBER, text[start:end], _FLAGS):
            earliest = explicit if explicit and explicit.start() < amount.start() else amount
            return _net_declaration_status(earliest), (earliest.span(),)
        if ambiguous is None:
            ambiguous = amount.span()

    if explicit:
        return _net_declaration_status(explicit), (explicit.span(),)
    return ("review", (ambiguous,)) if ambiguous else ("missing", ())


def _lot_number_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    ambiguous = None
    for declaration in _LOT_DECLARATION.finditer(text):
        value = declaration["value"].strip().removesuffix(".")
        if (_LOT_WITHOUT_VALUE.fullmatch(declaration.group()) or not value.strip(" \t.:-–")
                or re.fullmatch(_LOT_LABEL_FRAGMENT, value, _FLAGS)):
            continue
        if re.fullmatch(_LOT_VALUE, value, _FLAGS) and not re.fullmatch(_LOT_PLACEHOLDER, value, _FLAGS):
            return "present", (declaration.span(),)
        if ambiguous is None:
            ambiguous = declaration.span()
    return ("review", (ambiguous,)) if ambiguous else ("missing", ())


def _month_number(value: str) -> Optional[int]:
    if value.isdigit():
        return int(value)
    return next(
        (number for number, pattern in enumerate(_MONTH_NAMES, 1) if re.fullmatch(pattern, value, _FLAGS)),
        None,
    )


def _valid_bilingual_expiry_month(year: str, month: str, translation: str) -> bool:
    return (
        int(year) > 0
        and month.casefold() != translation.casefold()
        and _month_number(month) == _month_number(translation)
    )


def _valid_expiry_date(value: str) -> bool:
    parts = re.split(_DATE_SEPARATOR, value)
    if len(parts) == 4:
        month, year, translation, translated_year = parts
        return year == translated_year and _valid_bilingual_expiry_month(year, month, translation)
    if len(parts) == 3 and not parts[2].isdigit():
        year, month, translation = parts
        return _valid_bilingual_expiry_month(year, month, translation)
    if len(parts[0]) == 4 and parts[0].isdigit():
        year, month, *days = parts
        candidates = ((month, days[0] if days else "1"),)
    elif len(parts) == 2:
        month, year = parts
        candidates = ((month, "1"),)
    else:
        first, second, year = parts
        candidates = ((first, second), (second, first))
    for month, day in candidates:
        month_number = _month_number(month)
        if month_number is None or not day.isdigit():
            continue
        try:
            date(int(year), month_number, int(day))
        except ValueError:
            continue
        return True
    return False


def _expiry_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    for declaration in _EXPIRY_DECLARATION.finditer(text):
        if _valid_expiry_date(declaration["value"]):
            return "present", (declaration.span(),)
    return "missing", ()


def _section_prefix(heading: tuple[str, str]) -> str:
    return rf"^[ \t]*{_bilingual_heading(heading)}(?:[ \t]+\([^\n]*\))?[ \t]*"


def _section_value(heading: tuple[str, str], value: str) -> str:
    prefix = _section_prefix(heading)
    return rf"{prefix}(?::[ \t]*|\n)[ \t]*(?:\n[ \t]*)?{_SECTION_CONTENT}[^\n]*{value}"


def _wrapped_block(heading: tuple[str, str]) -> re.Pattern[str]:
    return re.compile(
        rf"{_section_prefix(heading)}{_WRAPPED_START}(?P<body>(?:{_SECTION_CONTENT}[^\n]+(?:\n|$))+)",
        _FLAGS,
    )


_DIRECTION_BLOCK = _wrapped_block(_DIRECTIONS)
_INGREDIENT_BLOCK = _wrapped_block(_MEDICINAL)
_USE_BLOCK = re.compile(
    rf"{_section_prefix(_USES)}(?:{_WRAPPED_START}(?={_SECTION_CONTENT})|:[ \t]*(?={_RISK}\b))"
    rf"(?P<body>[^\n]+(?:\n|$)(?:{_SECTION_CONTENT}[^\n]+(?:\n|$))*)",
    _FLAGS,
)


def _contains_indication(line: str, *, require_benefit: bool) -> bool:
    for clause in _CLAUSE_END.split(line):
        clause = clause.strip(" \t•–—-")
        if _NON_INDICATION.match(clause):
            continue
        if require_benefit and _BENEFIT_START.match(clause):
            return True
        if not require_benefit and re.search(r"[^\W\d_]", clause):
            return True
    return False


def _recommended_use_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    for block in _USE_BLOCK.finditer(text):
        for line in re.finditer(r"[^\n]+", block["body"]):
            if _contains_indication(line.group(), require_benefit=line.start() != 0):
                return "present", ((block.start(), block.start("body") + line.end()),)
    for line in re.finditer(r"^[ \t]*[^\n]+", text, _FLAGS):
        content = line.group().strip()
        if _BENEFIT_START.match(content) and _contains_indication(content, require_benefit=True):
            return "present", (line.span(),)
    return "missing", ()


def _validated_amounts(matches: Iterator[re.Match[str]]) -> Iterator[tuple[re.Match[str], bool]]:
    """Yield positive amount matches and whether a range needs interpretation."""
    for amount in matches:
        if amount["quantity"] is None:
            continue
        quantity = _normalize_fraction_spacing(amount["quantity"])
        if not is_positive_quantity(quantity):
            continue
        upper = amount["upper"] if "upper" in amount.re.groupindex else None
        if upper is not None:
            upper = _normalize_fraction_spacing(upper)
            if not is_positive_quantity(upper):
                continue
            low, high = quantity_value(quantity), quantity_value(upper)
            if low is None or high is None:
                yield amount, True
                continue
            if low > high:
                continue
        yield amount, False


def _ingredient_row_prefix(text: str, body_start: int, amount_start: int) -> str:
    line_break = text.rfind("\n", body_start, amount_start)
    prefix = text[max(body_start, line_break + 1):amount_start].strip()
    if prefix.strip(" \t([:=)") or line_break == -1:
        return prefix
    previous_break = text.rfind("\n", body_start, line_break)
    return text[max(body_start, previous_break + 1):line_break].strip()


def _ingredient_quantity_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    ambiguous = None
    for block in _INGREDIENT_BLOCK.finditer(text):
        body_start, body_end = block.span("body")
        for amount, _ in _validated_amounts(_INGREDIENT_AMOUNT_SEARCH.finditer(text, body_start, body_end)):
            name = _ingredient_row_prefix(text, body_start, amount.start())
            if _INGREDIENT_AGGREGATE.match(name) or _INGREDIENT_AMOUNT.match(name) or _INGREDIENT_NAVIGATION.search(name):
                continue
            if not re.search(r"[^\W\d_]", name):
                continue
            span = (block.start(), amount.end())
            if not amount["basis"] and amount["ingredient_unit"].lower() not in {"%", "ppm", "ppb"}:
                return "present", (span,)
            if ambiguous is None:
                ambiguous = span
    return ("review", (ambiguous,)) if ambiguous else ("missing", ())


def _direction_cue(text: str) -> tuple[str, tuple[Span, ...]]:
    ambiguous = None
    for block in _DIRECTION_BLOCK.finditer(text):
        body_start, body_end = block.span("body")
        previous_end = body_start
        negated = False
        action_seen = False
        mixing = False
        for amount, unresolved_range in _validated_amounts(_DOSE_AMOUNT.finditer(text, body_start, body_end)):
            clauses = _CLAUSE_END.split(text[previous_end:amount.start()])
            owner = clauses[-1]
            negated = (negated and len(clauses) == 1) or bool(_DOSE_NEGATION.search(owner))
            direct_amount = previous_end == body_start and len(clauses) == 1 and _BARE_DOSE_PREFIX.fullmatch(owner)
            action = _DOSE_ACTION.search(owner)
            action_seen = (action_seen and len(clauses) == 1) or bool(action)
            if action:
                mixing = bool(re.fullmatch(_MIXING_VERBS, action["verb"], _FLAGS))
            elif len(clauses) > 1:
                mixing = False
            vehicle = _DOSE_VEHICLE.match(text, amount.end(), body_end)
            product = _DOSE_PRODUCT.match(text, amount.end(), body_end)
            followup_product = action_seen and product
            span = (block.start(), vehicle.end() if vehicle else amount.end())
            if not (negated or unresolved_range or vehicle or (mixing and not product)) and (
                direct_amount or action or followup_product
            ):
                return "present", (span,)
            if ambiguous is None:
                ambiguous = span
            previous_end = amount.end()
    return ("review", (ambiguous,)) if ambiguous else ("missing", ())


_DOMAIN_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_DOMAIN = rf"{_DOMAIN_LABEL}(?:\.{_DOMAIN_LABEL})*\.[a-z]{{2,}}"
_EMAIL = rf"[a-z0-9._%+-]+@{_DOMAIN}"
_PHONE = r"(?:\+?1[ .-]?)?(?:\([0-9]{3}\)|[0-9]{3})[ .-]?[0-9]{3}[ .-]?[0-9]{4}(?![0-9])"
_WEBSITE = rf"(?:https?://)?{_DOMAIN}(?::[0-9]+)?(?:[/?#][^\s<>]*)?"
_CONTACT_LABEL = r"(?:phone|t[ée]l[ée]phone|telephone|e-?mail|courriel|website|site[ \t]+web)"
_CONTACT_SEPARATOR = r"(?:[ \t]*[?:][ \t]*(?:\n[ \t]*)?|[ \t]*\n[ \t]*|[ \t]+)"
_CONTACT_END = r"(?=$|[ \t,;)\]]|\.(?=[ \t]|$))"


RULES = (
    Rule(
        id="CA-01",
        title="Applicable labelling version and transition",
        detail=(
            "This checklist uses the amended labelling rules that took effect on June 21, 2025. "
            "Products licensed before that date may use labels that follow the former rules during "
            "the transition. The 2025 Order extends that option to newer licences if the product "
            "follows the former rules when sold. "
            "The Order waives that condition for sales to a manufacturer or distributor. Section 3 of the "
            "Order specifies June 21, 2028 as the repeal date. The Gazette's accompanying analysis "
            "identifies June 21 as the final exemption day and June 22, 2028 as the first day amended "
            "labelling is required, consistent with Health Canada's guidance."
        ),
        sources=(
            _guide("a6", "section 6.0"),
            Source("SOR/2022-146, sections 24 and 25(2)", _AMENDING_REGULATIONS, _ACCESSED),
            Source("Exemption Order SOR/2025-94, sections 2 to 4 and accompanying analysis", _EXEMPTION_ORDER, _ACCESSED),
            _bulletin("labelling-requirements-compliance-extension", "no. 10, May 11, 2026"),
        ),
        context=(
            "Health Canada's May 2026 bulletin calls June 21 the compliance date and describes a future "
            "proposal for an extension beyond June 2028, with draft regulations targeted for spring 2027. "
            "The dates above come from the published transition and Order. Confirm the current rules, "
            "licence date and sale context before relying on a missing cue."
        ),
        priority_manual=True,
    ),
    Rule(
        id="CA-02",
        title="Product number",
        detail="Look for an NPN or a DIN-HM prefix followed by an eight-digit identifier.",
        sources=(
            _reg("91", "sections 91 and 93(b)"),
            _guide("a2.1", "section 2.1"),
            Source("Health Canada Licensed Natural Health Products Database", _LICENCE_DATABASE, _ACCESSED),
        ),
        groups=((_PRODUCT_NUMBER,),),
        context="Verify the identifier and its correspondence to the product in the official licence database.",
    ),
    Rule(
        id="CA-03",
        title="Net amount",
        detail="Look for a count or a weight or volume declaration for the immediate container.",
        sources=(_reg("93", "section 93(e)"), _guide("a2.1", "section 2.1, Tables 2 and 3")),
        matcher=_net_amount_cue,
        context=(
            "The earliest qualifying positive whole-container declaration is shown. A standalone "
            "quantity needs evidence of front-panel context. A named net declaration is detectable "
            "on any panel. Unclear or conflicting paired measurements need review. "
            "Verify placement and quantities on the package."
        ),
    ),
    Rule(
        id="CA-04",
        title="Lot number",
        detail="Look for a lot designation and its associated code.",
        sources=(
            _reg("90", "sections 90, 93.1(1)(d), 93.4(l) and 93.6(1)(l)"),
            _guide("a2.2", "section 2.2"),
        ),
        matcher=_lot_number_cue,
        context=(
            "Placeholder wording or an ambiguous code needs manual review. Confirm that the code "
            "identifies the batch and appears on the required labels."
        ),
    ),
    Rule(
        id="CA-05",
        title="Expiry date",
        detail="Look for expiry wording and a four-digit year with a recognizable month.",
        sources=(
            _reg("93.1", "sections 93.1(1)(e), 93.4(m) and 93.6(1)(m)"),
            _guide("a2.2", "section 2.2, Tables 4 and 5"),
        ),
        matcher=_expiry_cue,
        context="Confirm the actual date, any full-month translations and the date printed on the packaging.",
    ),
    Rule(
        id="CA-06",
        title="Medicinal ingredient quantity",
        detail="Look for a medicinal-ingredient heading and a quantitative entry.",
        sources=(
            _reg("93.1", "sections 93.1(7), 93.4(c) and 93.6(1)(c)"),
            _guide("a2.4", "section 2.4, Table 6.b"),
        ),
        matcher=_ingredient_quantity_cue,
        context=(
            "The search looks for a positive quantity attached to an ingredient on the same or previous line "
            "and ends at the next recognized heading or blank line. Concentration-only evidence needs review "
            "to establish the amount per dosage unit."
        ),
    ),
    Rule(
        id="CA-07",
        title="Directions and dose amount",
        detail="Look for a directions or dose block with a positive amount or ordered range and a dosage unit.",
        sources=(
            _reg("93.1", "sections 93.1(14), 93.4(f) and 93.6(1)(f)"),
            _guide("a2.4", "section 2.4, Table 6.e"),
        ),
        matcher=_direction_cue,
        context=(
            "An affirmative or direct opening dose can supply a cue. Mixing-vehicle amounts, ambiguous ranges "
            "and other quantities in the block need manual review. Compare the dose, frequency, "
            "target population and any duration with the licence."
        ),
    ),
    Rule(
        id="CA-08",
        title="Non-medicinal ingredient list",
        detail="Look for a non-medicinal ingredient heading and some text under it.",
        sources=(
            _reg("93.1", "sections 87(3), 93.1(17), 93.3 and 93.6(2) to (5)"),
            _guide("a2.4", "section 2.4, Table 6.g"),
        ),
        groups=((_section_value(_NON_MEDICINAL, r"[^\W\d_]"),),),
        context="Confirm names and completeness, including any permitted leaflet, insert or website reference.",
    ),
    Rule(
        id="CA-09",
        title="Contact details cue",
        detail="Look for a phone, email or website next to a Questions or contact heading.",
        sources=(
            _reg("93.1", "sections 93.1(18), 93.4(a) to (b) and 93.6(1)(a) to (b)"),
            _guide("a2.4", "section 2.4, Table 6.h"),
        ),
        groups=((
            rf"^[ \t]*{_CONTACT_HEADING}{_CONTACT_SEPARATOR}"
            rf"(?:{_CONTACT_LABEL}[ \t]*:[ \t]*)?(?:{_PHONE}|{_EMAIL}|{_WEBSITE}){_CONTACT_END}",
        ),),
        context="Verify the responsible party and actual contact channel. A former-regime address may differ.",
    ),
    Rule(
        id="CA-10",
        title="Required English and French information",
        detail=(
            "Confirm required conditions of use, ingredient names, medicinal source descriptions and "
            "storage conditions in both English and French, subject to the stated naming exceptions. "
            "Check French and English Product Facts titles and headings where a table applies."
        ),
        sources=(
            _reg("87", "sections 87 and 93.1(1)(f), (3) to (6)"),
            _guide("a2", "sections 2.0 and 2.4"),
        ),
        context="A cue in either language can be found in the transcript. Compare the full versions manually.",
        manual_group="Label and packaging",
    ),
    Rule(
        id="CA-11",
        title="Product Facts Table applicability and exemptions",
        detail=(
            "Confirm whether a bilingual Product Facts Table or separate English and French tables "
            "are required on the outermost label. Section 93.5 covers available area of 90 square "
            "centimetres or less, contents for one day or less, up to three recommended dosage "
            "units, and specified localized-effect products. If exempt, check the alternative "
            "label content in section 93.6."
        ),
        sources=(
            _reg("93.5", "sections 93.1(1)(f), 93.5 and 93.6"),
            _guide("a5.1", "sections 5.1 to 5.3"),
        ),
        context="Do not infer eligibility from product wording alone. Small-package placement is a separate check.",
        priority_manual=True,
    ),
    Rule(
        id="CA-12",
        title="Principal display panel and responsible party",
        detail=(
            "Compare the brand name, licence number, dosage form, net amount and bilingual sterility "
            "declaration, if applicable, on each required principal display panel. Verify the required "
            "licence holder or importer name and associated contact line on the applicable labels."
        ),
        sources=(
            _reg("93", "sections 93, 93.1(1)(a) to (b), 93.4(a) to (b) and 93.6(1)(a) to (b)"),
            _guide("a2.1", "sections 2.1 to 2.3 and Annex C"),
        ),
        manual_group="Label and packaging",
    ),
    Rule(
        id="CA-13",
        title="Specialized products and licensed claims",
        detail=(
            "Review the product-specific claim wording and placement against the licence. Refer to "
            "specialized guidance for homeopathic, traditional and single-entity mineral products, "
            "including qualifiers or front-of-package statements where applicable. If you adopt "
            "interchangeable terms, verify that they preserve the authorized meaning."
        ),
        sources=(
            _reg("14", "sections 5(e) to (f), 14 and 93.1(8) to (9)"),
            _guide("a2.4", "section 2.4, Table 6.c, and Annexes A and B"),
            _bulletin("updates-list-interchangeable-terms", "no. 12, August 20, 2026"),
        ),
        manual_group="Claims and records",
    ),
    Rule(
        id="CA-14",
        title="All medicinal ingredients and source material",
        detail=(
            "Verify each medicinal ingredient name, quantity per dosage unit, authorized potency if "
            "applicable, and source material. Check any applicable extract ratios, concentration or "
            "strain designations against the licence and ingredient documentation."
        ),
        sources=(
            _reg("93.1", "sections 93.1(7), 93.3(3), 93.4(c) and 93.6(1)(c), (2)(c) and (4)"),
            _guide("a2.4", "section 2.4, Table 6.b"),
        ),
        manual_group="Product composition",
    ),
    Rule(
        id="CA-15",
        title="Allergens, gluten and sulphites",
        detail=(
            "Compare the formula and supplier records for food allergens, gluten and added sulphites. "
            "Check required source wording and bold print, including the 10 parts per million threshold "
            "in the sulphite statement definition and the cross-contamination exception."
        ),
        sources=(
            _reg("91.1", "sections 1(1), 91.1 to 91.4, 93.1(11), 93.4(h) and 93.6(1)(h)"),
            _guide("app1", "section 2.4, Table 6.d.2, and Appendix 1"),
        ),
        manual_group="Product composition",
    ),
    Rule(
        id="CA-16",
        title="Aspartame and mercury declarations",
        detail=(
            "If present, verify the required aspartame statement and its prominence. If any applicable "
            "mercury compounds are used as non-medicinal ingredients, check the required quantity statement."
        ),
        sources=(
            _reg("93.1", "sections 93.1(12), 93.1(17)(b), 93.4(i), 93.6(1)(i) and 93.6(2)(b)"),
            _guide("a2.4", "section 2.4, Table 6.d.2 and 6.g"),
        ),
        manual_group="Product composition",
    ),
    Rule(
        id="CA-17",
        title="Recommended use, route, duration and storage",
        detail=(
            "Verify the authorized use or purpose, route of administration, full directions and any "
            "specified duration and storage conditions on the correct labels. The guidance allows an "
            "implied oral route where the dosage form makes it clear. Verify any use or storage "
            "statements placed elsewhere on the same label."
        ),
        sources=(
            _reg("93.1", "sections 93.1(1)(c), 93.1(8) to (9), 93.1(14) to (16), 93.4(d) to (g), 93.4(k) and 93.6(1)(d) to (g), (k)"),
            _guide("a2.2", "sections 2.2 and 2.4, Table 6.c, 6.e and 6.f"),
        ),
        manual_group="Claims and records",
    ),
    Rule(
        id="CA-18",
        title="Risk information",
        detail=(
            "Check warnings, contraindications, cautions, interactions and known adverse reactions "
            "against the licence. Verify when a Warnings heading should appear and which warnings "
            "consumers need before purchase or before use."
        ),
        sources=(
            _reg("93.1", "sections 93.1(10) to (13), 93.4(j) and 93.6(1)(j)"),
            _guide("a2.4", "section 2.4, Table 6.d, and section 4.0, Table 11"),
            _bulletin("interim-compliance-approach-labelling-related-monograph-updates", "no. 13, October 13, 2026"),
        ),
        context=(
            "Health Canada's October 2026 bulletin defers certain monograph-related label changes. "
            "Product-specific safety directions from Health Canada remain subject to their stated deadlines."
        ),
        manual_group="Claims and records",
    ),
    Rule(
        id="CA-19",
        title="Artwork, label locations and space flexibilities",
        detail=(
            "Inspect the finished panels, inner and outer labels, table headings and order, "
            "type sizes, contrast, borders and prominence. For smaller packages or displaced "
            "content, verify the measurements, required references, and placement of statements "
            "on the package, leaflet, insert or website."
        ),
        sources=(
            _reg("88", "sections 88, 93.1 to 93.4, 93.6 and 94"),
            _guide("a3", "sections 3.0 to 5.0 and Annex C"),
        ),
        manual_group="Label and packaging",
    ),
    Rule(
        id="CA-20",
        title="Security packaging and special container warnings",
        detail=(
            "Check whether security packaging, a notice about its security feature, pressurized "
            "container warnings, cautionary statements or child-resistant packaging apply. Inspect "
            "the actual container and any applicable exemptions."
        ),
        sources=(
            _reg("95", "sections 95 to 97"),
            _guide("a3.3", "section 3.3 and Annex C"),
        ),
        manual_group="Label and packaging",
    ),
    Rule(
        id="CA-21",
        title="Former-regime label content",
        detail=(
            "If relying on the transition or conditional exemption, apply the former regulations "
            "as they read on June 20, 2025. Former section 93 calls for the licence holder's name "
            "and address and, for an imported product, the importer's name and address, with "
            "section 94 small-package provisions where applicable. Review former ingredient-naming "
            "and other content rules directly."
        ),
        sources=(
            Source("Former Natural Health Products Regulations, section 93", _FORMER_SECTION_93, _ACCESSED),
            Source("Exemption Order SOR/2025-94, sections 1 and 2", _EXEMPTION_ORDER, _ACCESSED),
            _guide("a6", "sections 6.0 and 6.1"),
        ),
        context="The automated amended-regime cues do not implement a separate former-rules checklist.",
        manual_group="Claims and records",
    ),
    Rule(
        id="CA-22",
        title="Recommended use text cue",
        detail="Look for labelled use or purpose text, or a common English or French benefit phrase.",
        sources=(
            _reg("93.1", "sections 93.1(8) to (9), 93.4(d) and 93.6(1)(d)"),
            _guide("a2.4", "section 2.4, Table 6.c"),
        ),
        matcher=_recommended_use_cue,
        context=(
            "Warning and navigation text alone do not supply an indication cue. The licence establishes "
            "permitted claims. Valid wording may appear elsewhere on the label."
        ),
    ),
)

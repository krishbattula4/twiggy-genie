"""One plain spelling for amounts, times and things to avoid, whichever way they were said.

Both readers use this before anything else, so "300 se kam", "Rs. 300 max" and "not more than 300"
all reach the same limit check. A limit that is only half understood must never be dropped quietly:
a phrase is rewritten into a stated limit or left as it was for the parser to ask about.

Every rewrite is stable: applying it twice changes nothing more.
"""

import re
import unicodedata

from ..allergens import CLARIFY, label
from .privacy import besides_order
from .words import FOOD, GLUE, MEANINGS, ROMAN, TRANSLATE

_SCRIPT = ROMAN | TRANSLATE
_WORD = re.compile(r"[\u0900-\u097f]+|(?<!\w)[^\W\d_]+(?!\w)")
_THOUSANDS = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s?k\b")
_UNITS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ek": 1, "do": 2, "teen": 3, "chaar": 4, "char": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "a": 1, "dedh": 1.5, "dhai": 2.5, "dhaai": 2.5,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90, "pachas": 50, "pachaas": 50}
_HUNDREDS = re.compile(
    rf"\b(\d+|{'|'.join(_UNITS)}) (hundred|sau|thousand|hazaar|hazar)\b"
    rf"(?:(?: and)? ({'|'.join(_TENS)}|\d\d)\b(?! ?(?:min|plate|unit)))?"
)
# "Under two fifty". Only after words that lead up to a price.
_SPOKEN = re.compile(
    r"\b((?:under|below|within|up ?to|than|max|budget(?: of| is)?|at most) (?:₹ ?|rs\.? ?)?)"
    rf"(one|two|three|four|five|six|seven|eight|nine) ({'|'.join(_TENS)})\b(?! ?min)"
)
_RUPEES = r"(?:rupees?|rupaye|rupay|rupaiye|rupya|rs\b\.?|inr|bucks|/\s*-)"
_MINUTES = r"(?:minutes?|mins?|minat|mint)\b"
# Not money: a count of something else follows.
_NOT_MONEY = (
    rf"(?!\d|\s*\.\s*\d|\s*(?:{_MINUTES}|units?|plates?|portions?|servings?|stars?|people|persons?|"
    r"log|k?cal\w*|grams?|gms?|g|km|%)(?:\W|$))"
)
_A = rf"(?:₹\s*)?(\d+){_NOT_MONEY}"
# A bare number counts as money only when it could not be a quantity, a rating or a spice level.
_LIKELY = rf"(?:₹\s*(\d+)|(\d{{3,}}|[5-9]\d)){_NOT_MONEY}"
_NO = r"(?:not|no|nothing|never|cannot|can't|dont|don't|doesn't|does not|do not|shouldn't|" \
    r"isn't|won't)"
_JOINING = r"(?:\s+(?:to|cost|costs|costing|be|go|going|that|is|priced|spend|pay|want|for)){0,3}"
_OVER = r"(?:more than|over|above|beyond|exceed(?:ing|s)?|greater than|higher than|" \
    r"costlier than|pricier than|past)"
_ENDING = r"(?:\s+(?:ka|ke|ki|mein|me|wala|wali|wale))?\b"
_SIDE = r"(?:under|below|beneath|less than|lower than|cheaper than|within|up ?to|" \
    r"at (?:the )?most|max(?:imum)?(?: of)?|tops|till|until)"

_MONEY = [(re.compile(pattern), result) for pattern, result in [
    # "Not under 300" may be a lowest price or a mistake. The bare word makes the parser ask.
    (rf"\b(?:{_NO}|mat)(?: (?:show|be|go|keep|it|me|anything|want))* "
     rf"(?:under|below|less than|lower than|cheaper than)\s+{_A}", " budget "),
    # Most specific first. "Not more than 300" must not leave a loose "more than 300".
    (rf"\b{_NO}{_JOINING}\s+{_OVER}\s+{_A}", r" up to ₹\1 "),
    (rf"\b{_SIDE}\s+(?=(?:₹\s*)?\d+{_NOT_MONEY}\s*(?:se (?:kam|neeche|niche|sast[aei])|tak|max)\b)",
     " "),
    (rf"{_A}\s*se (?:zyada|jyada|upar|mehnga)(?: (?!aur\b|dikhao\b)\w+){{0,2}} "
     r"(?:nahi|nahin|mat|na)\b", r" up to ₹\1 "),
    (rf"{_A}\s*(?:is|hai)?\s*(?:(?:my|the|meri|ki) )?(?:limit|ceiling|cap|max|maximum|tops)\b",
     r" up to ₹\1 "),
    (rf"\b(?:limit|ceiling|cap)(?: (?:of|is|hai))*\s+{_A}", r" up to ₹\1 "),
    (rf"\bkeep (?:it|this|the (?:bill|total|price|cost|order)) (?:to|at|around|near)\s+{_A}",
     r" up to ₹\1 "),
    (rf"{_A}\s*(?:ke|ka) budget\b(?: (?:mein|me))?", r" up to ₹\1 "),
    (rf"{_A}\s*(?:se|ke) (?:kam|neeche|niche|sast[aei]|andar|under){_ENDING}", r" under ₹\1 "),
    (rf"{_A}\s*(?:max(?:imum)?|tops|at (?:the )?most|or (?:less|below|under|lower|cheaper)|"
     rf"and (?:below|under|less)|tak){_ENDING}", r" up to ₹\1 "),
    (rf"\b(?:costs?|costing|priced?)\s+(?={_SIDE}\s+(?:₹\s*)?\d)", " "),
    (rf"\b(?:under|below|beneath|less than|lower than|cheaper than)\s+{_A}", r" under ₹\1 "),
    (rf"\b(?:within|up ?to|at (?:the )?most|max(?:imum)?(?: of)?|tops|till|until)\s+{_A}",
     r" up to ₹\1 "),
]]
_RANGE = re.compile(
    rf"\b(?:between\s+|from\s+)?{_LIKELY}\s*(?:and|to|se|-|–)\s*(?:up to\s*|under\s*)?{_LIKELY}"
)
_FLOOR = re.compile(rf"\b(?:{_OVER}|at least|minimum(?: of)?|starting (?:from|at))\s+{_LIKELY}")
_ABOVE = re.compile(rf"{_LIKELY}\s*(?:se|ke) (?:zyada|jyada|upar)\b")
_WEAK = re.compile(
    rf"\b(?:in|for|spend|have|only|sirf|sub)\s+{_LIKELY}(?:\s+(?:mein|me|only))?"
    rf"|{_LIKELY}\s+(?:mein|me)\b"
)
MIN_PRICE = re.compile(r"\bminprice (\d+)\b")

_TERM = r"(?:tree nuts?|ground ?nuts?|soy(?:a)? beans?|sea ?foods?|shell ?fish|dairy products|" \
    r"milk products|dry fruits?|[^\W\d_]+)"
_SEP = r"(?:\s*,\s*(?:and\s+|or\s+|aur\s+)?|\s*[&/]\s*|\s+(?:and|or|nor|aur|ya)\s+)"
_LIST = rf"{_TERM}(?:{_SEP}{_TERM})*"
_LISTS = [re.compile(pattern) for pattern in (
    rf"\b(?:bina|bagair)\s+({_LIST})\s+ke\b(?:\s+bina\b)?",
    rf"\b({_LIST})\s+ke\s+(?:bina|bagair)\b",
    rf"\b({_LIST})\s+(?:chhod ?kar|chhod ke|chod ?kar|hata ?kar|hata ke)\b",
    rf"\b(?:jisme|jismein|usme|usmein)\s+({_LIST})\s+(?:na|nahi|nahin)\s+(?:ho|hon|hai)\b",
    rf"\b({_LIST})\s+(?:wali|wala|wale)\s+(?:cheez|cheezein|dish|dishes)\s+(?:nahi|nahin|mat)\b",
    rf"\b(?:free (?:from|of)|(?:with )?none of (?:that|the|those|your)|zero|devoid of)\s+({_LIST})"
    r"(?:\s+stuff)?\b",
    rf"\b({_LIST})[\s-]+intolerant\b",
    rf"\b(?:i have|i've|have|has|got) (?:an? )?({_LIST})\s+(?:allergy|allergies)\b",
    rf"\ballerg(?:y|ies)\s*[:=-]\s*({_LIST})(?=\s*(?:[.;!?]|$))",
    rf"\b({_LIST})\s+(?:se|ki|ka)\s+(?:mujhe\s+|humein\s+)?"
    r"(?:dikkat|pareshani|taklif|takleef|samasya|problem|issue|door|bachna|parhez)\b"
    r"(?:\s+(?:hai|hoti hai|rehna hai|karna hai))?",
    rf"\b({_LIST})\s+(?:se|ki)\s+(?:mujhe\s+|humein\s+)?(?:allergy|allergic)\b(?:\s+hai)?",
    # After the forms with "se", so that word is never taken for the allergen.
    rf"\b({_LIST})\s+(?:allergic|allergy) (?:hoon|hun|hu|hai)\b",
)]
_LEAVING = re.compile(r"\b(?:chh?od ?kar|chh?od ke|hata ?kar|hata ke)\b")
_FREE = re.compile(rf"\b({_LIST})\s*(?:-?\s*free|-\s*less)\b")
_AND_NO = re.compile(r"(?:\s*,\s*|\s+)(?:and|or|nor|aur|&)?\s*(?:with\s+)?(?:no|without)\b(?=\s)")
_NO_TERM = rf"(?:no|without|avoid|excluding)\s+{_TERM}(?:{_SEP}{_TERM})*?"
_WANTED = re.compile(
    rf"\b({_NO_TERM})\s*,\s*(?=({'|'.join(sorted(FOOD, key=len, reverse=True))})\b"
    r"(?:\s+\w+)?\s+(?:please|pls|plz|chahiye|dikhao|under|within|up|for|in|dena|do)\b)"
)
_KEEP_OFF = re.compile(
    rf"\b(?:leave|keep|take) (?:out|off) (?:the |any )?({_TERM})\b"
    rf"|\b(?:keep|leave|take) (?:the |any )?({_TERM}) (?:out|off|away)\b"
    r"(?: (?:of|from)(?: my| the)?)?"
    rf"|\b(?:hold|skip|omit|drop) (?:the |any )?({_TERM})\b|\bnon[ -](dairy)\b"
)
_NO_HEAT = re.compile(
    r"\b(?:no|without|zero|bina|not any) (?:spice|spices|spicy|teekha|tikha)\b(?: ke\b)?"
    r"|\b(?:go )?(?:easy|light|low) on (?:the )?(?:spice|spices|heat)\b"
)


# "Without any egg" and "minus the egg". Meat has its own label on every menu: the diet.
_LEAD = re.compile(r"\b(no|without|minus|sans|avoid|excluding) (?:any |the |all |some )+(?=\w)")
_MEAT = re.compile(
    r"\b(?:no|without|not|dont|don't|do not|never|minus|sans)"
    r"(?: (?:eat|want|like|any|have|animal))* "
    r"(?:meats?|flesh|non ?-?veg)\b(?: (?:for me|please))?|\b(?:meatless|meat ?-?free)\b"
    r"|\b(?:meat|maas|mans|gosht|nonveg|non veg) (?:nahi|nahin|mat|ke bina)\b"
    r"(?: (?:khata|khati|khate|chahiye))?"
)
_EGG_OK = re.compile(r"\beggs? (?:is |are |to )?(?:ok|okay|fine|allowed|chalega)\b(?: but| and)?"
                     r"|\b(?:i )?(?:do )?(?:eat|take|have) eggs?(?: but| and|,)")
_WITH_EGG = re.compile(
    r"\b(?:pure |only )?(?:veg|vegetarian)\b[\s,]*(?:(?:but|and|who|i|also|do|can|food|dishes) )*"
    r"(?:eats?|plus|with|having|takes?) eggs?\b(?: (?:is|are) (?:ok|okay|fine|allowed))?"
)


_LEADING = GLUE | MEANINGS["suggest"] | MEANINGS["pick"] | {"tak", "andar", "please", "minutes"}


def _known(term):
    return bool(label(term)) or term in CLARIFY


def _avoid(match):
    """Everything in the list is avoided. A word nobody knows still stops for a question."""
    if _LEAVING.search(match[0]) and not _known(match[1]):
        return match[0]  # "Chicken chhodkar" turns down a food, not an allergen.
    terms = [t for t in re.split(_SEP, match[1]) if t]
    lead = ""
    while len(terms) > 1 and terms[0].split()[-1] in _LEADING:
        lead = f"{lead} {terms.pop(0)}"  # "400 tak, soy aur egg ke bina": the list starts later.
    if len(terms) > 1 or " " in terms[0]:
        # "Mujhe dairy se allergy hai": only the end of the first part names something.
        words = terms[0].split()
        if not _known(terms[0]) and _known(words[-1]):
            lead, terms[0] = f"{lead} {' '.join(words[:-1])}", words[-1]
    return f" {lead} " + " ".join(f"without {t}" for t in terms) + " . "


def _free(match):
    """"Dairy and gluten free rice". Reads back only as far as the names go on being allergens."""
    parts = re.split(f"({_SEP})", match[1])
    named = []
    while parts and _known(parts[-1]):
        named.insert(0, parts.pop())
        if parts:
            parts.pop()
    if not named:
        return match[0]
    return f" {''.join(parts)} " + " ".join(f"without {t}" for t in named) + " "


def _first(match, *groups):
    return next(match[g] for g in groups if match[g])


def _range(match):
    low, high = int(_first(match, 1, 2)), int(_first(match, 3, 4))
    return f" minprice {low} up to ₹{high} " if low < high else match[0]


def _floor(match):
    """A lowest price, unless the same clause says no to it: "I can't afford more than 300"."""
    clause = re.split(r"[.,;!?]", match.string[:match.start()])[-1]
    refused = re.search(rf"\b(?:{_NO}|nahi|mat)\b(?: [\w']+){{0,5}} ?$", clause) or re.search(
        r"\b(?:refuse|refusing|avoid|hate|stop|without|pay|paying|spend|spending|afford|budget)\b",
        clause,  # Nobody asks to spend at least so much. When in doubt the price is a ceiling.
    )
    kind = "up to ₹" if refused else "minprice "
    return f" {kind}{_first(match, 1, 2)} "


def _hundreds(match):
    value = float(match[1]) if match[1].isdecimal() else _UNITS[match[1]]
    value *= 100 if match[2] in {"hundred", "sau"} else 1000
    rest = match[3]
    return str(int(value) + (0 if not rest else _TENS.get(rest) or int(rest)))


def _amounts(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(rf"(?<![\w.])(\d+)({_RUPEES}|{_MINUTES}|hours?\b|hrs?\b)", r"\1 \2", text)
    text = _THOUSANDS.sub(lambda m: str(int(float(m[1]) * 1000)), text)
    text = re.sub(r"\b(?:upto|atmost|under|below|within|max|budget|only)(?=\d)", r"\g<0> ", text)
    text = re.sub(r"\bat ?most\b", "at most", text)
    text = _SPOKEN.sub(lambda m: f"{m[1]}{_UNITS[m[2]] * 100 + _TENS[m[3]]}", text)
    text = _HUNDREDS.sub(_hundreds, text)
    text = re.sub(r"\b(?:rs|inr|rupees)\s*\.?\s*(?=\d)", "₹", text)
    text = re.sub(rf"(?<![\d.])(?:₹\s*)?(\d+)\s*{_RUPEES}(?=\W|$)", r"₹\1", text)
    text = re.sub(r"\s*(?:<\s*=|≤|=\s*<)\s*(?=₹|\d)", " up to ", text)
    text = re.sub(r"\s*<\s*(?=₹|\d)", " under ", text)
    text = re.sub(r"\bmax(?:imum)? (?:price|budget|total|amount|cost)(?: (?:is|of))?\b", "max",
                  text)
    # Times first, so "under 30 min" is never read as thirty rupees.
    text = re.sub(r"\b(\d+) (?:hours?|hrs?|ghant[ae])\b", lambda m: f"{int(m[1]) * 60} minutes",
                  text)
    text = re.sub(rf"\b\d+\s*(?:-|–|to|se)\s*(\d+)\s*{_MINUTES}", r"\1 minutes", text)
    text = re.sub(
        rf"(?:\b(?:{_NO}{_JOINING}\s+{_OVER}|in|within|by|{_SIDE})\s+)+(\d+)\s*{_MINUTES}",
        r"within \1 minutes", text,
    )
    text = re.sub(
        rf"(?:\bwithin\s+)?(?<!\d)(\d+)\s*{_MINUTES}"
        r"(?:\s+(?:ke andar|se kam|mein|me|tak|max|or less))+\b",
        r"within \1 minutes", text,
    )
    for pattern, result in _MONEY:
        text = pattern.sub(result, text)
    text = _RANGE.sub(_range, text)
    text = _ABOVE.sub(lambda m: f" minprice {_first(m, 1, 2)} ", text)
    text = _FLOOR.sub(_floor, text)
    return _WEAK.sub(lambda m: f" up to ₹{_first(m, 1, 2, 3, 4)} ", text)


def _avoided(text):
    text = re.sub(r"\bjains\b", "jain", text)
    text = re.sub(r"\bnon ?-?vegetarians?\b", "non veg", text)
    text = re.sub(  # "eggfree", "eggless"
        r"\b([a-z]{3,})(?:less|free)\b", lambda m: f"{m[1]} free" if label(m[1]) else m[0], text
    )
    text = re.sub(r"\bveggie\b(?! (?:burger|pizza|bowl|wrap|roll|rice|noodles))", "veg", text)
    text = re.sub(r"\b(?:minus|sans)\b(?= )", "without", _LEAD.sub(r"\1 ", text))
    text = _KEEP_OFF.sub(
        lambda m: f" without {t} . " if _known(t := next(filter(None, m.groups()))) else m[0], text
    )
    if _MEAT.search(text):
        egg = _EGG_OK.search(text)
        text = _MEAT.sub(" eggetarian " if egg else " veg ", _EGG_OK.sub(" ", text))
    text = _WITH_EGG.sub(" eggetarian ", _NO_HEAT.sub(" mild ", text))
    text = _FREE.sub(_free, text)
    for pattern in _LISTS:
        text = pattern.sub(_avoid, text)
    text = _WANTED.sub(r"\1 . ", text)
    # "No dairy, no egg" and "no dairy and no egg" are two plain exclusions.
    return re.sub(
        rf"(\b(?:no|without)\s+{_TERM}){_AND_NO.pattern}(?=\s+(?:{_TERM}))",
        lambda m: m[1] + " without", text,
    )


def plain(raw):
    """The message with every amount, time and avoided thing in the form the parser knows."""
    text = unicodedata.normalize("NFKC", raw).casefold().replace("’", "'")
    if besides_order(text) != text:
        return " ".join(text.split())  # An order number's digits are never an amount.
    text = _WORD.sub(lambda m: _SCRIPT.get(m[0], m[0]), text)
    text = _avoided(" ".join(text.split()))
    text = " ".join(_amounts(" ".join(text.split())).split())
    return re.sub(r"(?: \.)+(?: ?[,.])*(?= |$)", " .", text).removesuffix(" .")


__all__ = ["MIN_PRICE", "plain"]

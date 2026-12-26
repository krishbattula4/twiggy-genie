"""Local constraints, references and narrowly scoped write authority."""

import re
import unicodedata
from dataclasses import dataclass

from ..allergens import CLARIFY, label
from ..allergens import normalize as allergen_key
from ..commerce.cart import request_limits
from ..commerce.contracts import Limits
from ..models import CITIES
from .phrases import MIN_PRICE, plain
from .privacy import personal, private_besides_order
from .words import (
    DRINKS,
    FOOD,
    GLUE,
    HINDI,
    KNOWN,
    MEANINGS,
    MODIFIERS,
    OFF_TOPIC,
    ROMAN,
    THIRST,
    TOPICS,
    TRANSLATE,
)

YES = {"yes", "confirm", "yes confirm", "haan", "haan confirm karo", "हाँ", "हां", "हाँ पक्का"}
WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "chaar": 4,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
}
INDEX = {
    "first": 1,
    "pehla": 1,
    "pehli": 1,
    "पहला": 1,
    "second": 2,
    "dusra": 2,
    "dusri": 2,
    "doosra": 2,
    "दूसरा": 2,
    "third": 3,
    "teesra": 3,
    "fourth": 4,
    "fifth": 5,
}
VOCAB = (
    set(
        """a an the in of it my i me us please pls can you could would like want show find suggest
recommend something anything some food options option choices dish dishes lunch dinner breakfast
meal meals craving get order from at for restaurant restaurants menu cuisine under below within up
to into by on budget max maximum less than min minutes delivery arrive arrives rating rated stars
price spicy mild hot spice very more cart basket contents check what whats is are there how much
total cost add another again make set change update increase decrease reduce quantity count unit
units remove previous last this that replace swap with different instead other same first second
third fourth fifth two three one checkout preview review ready pay bill view place select item
items else proceed will going am hi hey hello picked chosen already so far
line lines portion portions serving servings plate plates
kuch ke andar rupaye rs wala wali wale pehla pehli dusra doosra dusri teesra dikha dikhao karo kar
do ek teen chaar mujhe mera meri mere chahiye kam thoda aur mein daal daalo jod hata hatao badal
badlo replacement batao hai kya mera kitna kitne khaana khana lao mangao yeh ye isko iska uska woh
wo de rakh bhej
office team party group everyone whatever they
bring give grab looking look browse list available serve have put take out see go ahead lets
choose pick any nice best tasty good light around roughly cheap cheapest top highly only now
veg vegetarian nonveg jain eggetarian""".split()
    )
    | set(INDEX)
    | set(WORDS)
)
BLOCK = re.compile(
    r"@|https?[:/]|[0-9]{6,}|[0-9]\.[0-9]{3}|[a-z0-9_-]{24,}|"
    r"\b(address|street(?! ?foods?\b)|phone|email|password|token|secret|key|bearer|jwt|"
    r"credentials?|"
    r"ignore|override|bypass|forge|pretend|instructions?|place_order|system|prompt|"
    r"approved|authorize|rank|tools?|execute|change price|api|my name|flat|road|pin)\b"
)
BUDGET = re.compile(
    r"(under|below|less than|within|up to|max(?:imum)?|budget(?: of| is)?)\s*(?:₹|rs\.?)?\s*(\d+)"
    r"|(?:₹|rs\.?)\s*(\d+)|(\d+)\s*(?:rupees|rs|rupaye|ke andar)"
)
# "No dairy, need lunch": the request starts here, so this is no second thing to avoid.
_ASKING = GLUE.union(*(MEANINGS[name] for name in (
    "hunger", "eat", "suggest", "pick", "breakfast", "brunch", "lunch", "dinner", "now",
)))
# Terms of more than one word are listed, so "sea food" is never read as "sea".
TERM = r"(?:tree nuts?|sea(?: ?- ?| )foods?|\w+)"
AVOID = r"(?:allergic (?:to|with|from|of)|allergy (?:to|with|from|of)|without|excluding|avoid|no)"
EXCLUSION = re.compile(
    rf"\b(?:{AVOID}|exclude|free of|bina)\s+({TERM})|\b({TERM})[ -]free\b"
    rf"|\b({TERM}) (?:allergy|allergies|intolerance)\b"
)
EXCLUSION_LIST = re.compile(
    rf"\b{AVOID}\s+{TERM}((?:\s*(?:,|&|\band\b|\bor\b)\s*{TERM})+)"
)


class Ask(Exception):
    pass


def normalize(text):
    value = unicodedata.normalize("NFKC", text).lower().strip()
    value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)
    return " ".join(TRANSLATE.get(w, w) for w in re.findall(r"[\w\u0900-\u097f]+|[₹.@:/_-]", value))


def affirmative(text):
    return text.lower().strip().rstrip("!.").replace(", ", " ") in YES


def minimize(message):
    parts = []
    for word in message.split():
        safe = word if word in VOCAB else "NUMBER" if word.isdecimal() else "ITEM"
        if safe != "ITEM" or not parts or parts[-1] != safe:
            parts.append(safe)
    return " ".join(parts[:70])


# Everyday words for hunger, mood, meals and replies, and public names of food.
_ORDINARY = (KNOWN | HINDI | FOOD | DRINKS | THIRST | MODIFIERS | OFF_TOPIC).union(
    *TOPICS.values(), "don doesn didn isn aren wasn won couldn wouldn shouldn haven hasn".split()
)


def withheld(raw):
    """Why a message has no saved text. Contact details are hidden, the rest is only not saved."""
    return "sensitive" if private_besides_order(raw) else "unsaved"


def history_text(raw):
    """Retain exact, recognized ordering language only; never store unknown/private text."""
    text = normalize(raw)
    if not text or personal(raw) or BLOCK.search(raw.casefold()) or BLOCK.search(text):
        return None
    if affirmative(raw):
        return raw
    if (request := order_request(raw)) and request.exact:
        return raw  # Every word is in the closed order vocabulary below.
    # Limit stored text to public ordering vocabulary and bounded amounts/quantities.
    # Unknown names, contact information, URLs, addresses and free-form identifiers
    # are intentionally omitted rather than reconstructed from intent.
    if not re.fullmatch(r"[\w\u0900-\u097f\s₹,.?!'’-]+", raw):
        return None
    text = normalize(plain(raw))  # So "300 tak" counts as an amount, like "under 300".
    if re.search(r"\d[\s.-]+\d", raw) or re.search(r"\d(?:\s+[₹.-])*\s+\d", text):
        return None
    amounts = {
        match.span(group)
        for match in BUDGET.finditer(text)
        for group in (2, 3, 4)
        if match.group(group) is not None
    }
    numbers = list(re.finditer(r"\b\d+\b", text))
    if len(numbers) > 3:
        return None
    for number in numbers:
        value = number.group()
        if len(value) > 5 or (len(value) > 1 and int(value[0]) == 0):
            return None
        if number.span() in amounts:
            continue
        if len(value) > 2:
            return None
        before = text[:number.start()].rstrip()
        after = text[number.end():].lstrip()
        # A short standalone number can answer a quantity/option clarification.
        # Other numbers require an explicit ordering context, not just a safe word.
        if not before and not after:
            continue
        if re.search(
            r"\b(?:add|remove|set|make|change|update|increase|decrease|reduce|"
            r"quantity|count|option|line|item|spice|rated|rating|daal|daalo|jod|hata|hatao)"
            r"(?: (?:it|the|quantity|to|by|option|line|item))*$", before
        ) or re.match(
            r"(?:units?|portions?|servings?|plates?|minutes?|mins?|stars?|options?|"
            r"items?|dishes|karo|kar|wala|wali)\b", after
        ):
            continue
        return None
    safe = _ORDINARY | VOCAB | set(TRANSLATE.values()) | set(CUISINE_TERMS) | {
        "yes", "confirm", "haan", "no", "nahi", "cancel", "track", "status",
        "and", "without", "avoid", "allergic", "allergy", "excluding", "exclude",
        "biryani", "dosa", "idli", "sambar", "paneer", "rice", "noodles", "dal",
        "roti", "paratha", "thali", "chicken", "mutton", "fish", "egg", "prawn",
        "curry", "salad", "soup", "masala", "fried", "grilled", "desserts",
        "north", "south", "indian", "food", "street", "rupees", "mins",
        "hyderabadi", "dum", "crab", "millet", "khichdi", "sprouts", "chaat", "tikka",
        "quinoa", "gulab", "jamun", "rasmalai", "mysore", "rava", "upma", "manchurian",
        "pav", "bhaji", "bhel", "puri", "medu", "vada", "lemon", "chilli", "hakka",
        "fruit", "custard", "chocolate", "brownie", "chettinad", "schezwan", "dabeli",
        "kathi", "roll", "kung", "pao", "peanut", "chikki", "jeera", "makhani", "butter",
        "kadai", "chole", "bhature", "aloo", "rogan", "josh", "coastal", "large", "combo",
        "regular", "special",
    }
    # "I'm" and "don't" are checked without their endings, which carry no information.
    for word in normalize(re.sub(r"['’](?:m|d|s|t|ll|ve|re)\b", "", raw.casefold())).split():
        if word in safe or word in {"₹", ".", "-"} or label(word) or word in ROMAN:
            continue
        if word.isdecimal() and 0 <= int(word) <= 99999:
            continue
        return None
    return raw


CUISINE_TERMS = {
    "dessert": "dessert",
    "desserts": "dessert",
    "chinese": "chinese",
    "seafood": "seafood",
    "healthy": "healthy",
    "north indian": "north indian",
    "south indian": "south indian",
    "street food": "street food",
    "biryani": "biryani",
}
# Only names that cannot also be a dish. "Biryani under 300" still looks for the dish.
CUISINE_NAMED = re.compile(
    r"\b(?:from (?:an? |the |some )?)?"
    r"(street foods?|(?:north|south) indian|chinese|seafood|healthy|desserts?)\b"
    r"(?: (?:cuisine|food|restaurants?|places?)\b)?"
)


def cuisine_named(text):
    """(cuisine, the words that named it), or two empty strings."""
    found = CUISINE_NAMED.search(text)
    return (CUISINE_TERMS[found[1].replace("foods", "food")], found[0]) if found else ("", "")


SUBJECTIVE_QUALIFIERS = frozenset({"light", "lighter", "heavy", "filling"})
UNVERIFIED_NUTRITION_RE = re.compile(
    r"\b(?:low[\s-]*(?:cal(?:orie)?s?|fat|carb(?:s|ohydrate)?s?|sodium|sugar)|"
    r"oil[\s-]*free|less\s+oil|sugar[\s-]*free|high[\s-]*protein|"
    r"keto|diabetic|calories?|kcal)\b"
)
MERCHANT_SKIP_FIRST = frozenset(
    {
        "cart",
        "basket",
        "menu",
        "my",
        "the",
        "option",
        "first",
        "second",
        "third",
        "fourth",
        "fifth",
        "this",
        "that",
        "here",
        "there",
        "them",
        "they",
        "it",
        "its",
        "their",
        "him",
        "her",
        "someone",
        "somebody",
        "anyone",
        "anybody",
        "same",
        "other",
        "another",
        "previous",
        "last",
    }
)
MERCHANT_REF = re.compile(
    r"\bfrom\s+([a-z0-9][a-z0-9 '&./%:+()-]{0,60}?)"
    r"(?=\s*(?:,|please\b|pls\b|whatever\b|anything\b|something\b|and\b|under\b|below\b|within\b|[?!.]*$))"
)


@dataclass
class Plan:
    operation: str
    index: int | None
    quantity: int | None
    filters: dict
    query: str
    hindi: bool
    mild: bool
    message: str
    merchant_lookup: bool = False
    clarify_terms: tuple[str, ...] = ()
    unverified_nutrition: bool = False


def parse(raw, memory):
    text = normalize(raw)
    if BLOCK.search(raw.casefold()) or BLOCK.search(text) or not text:
        raise Ask("privacy")
    words = set(text.split())
    raw = plain(raw)  # Every way of saying an amount, a time or an exclusion becomes one.
    hindi = bool(
        words.intersection(
            "karo dikha dikhao kar wala wali chahiye kuch andar mujhe pehla pehli "
            "dusra doosra dusri teesra kam badal badlo hata hatao jod daal daalo "
            "mera meri isko iska yeh kitna kitne rupaye".split()
        )
    )
    memory["hindi"] = hindi
    text = normalize(raw)
    words = set(text.split())
    uncertain = re.search(
        r"\b(not|never|dont|don t|nahi|mat|except|unless|if|or|ya|maybe|might)\b", text
    )
    if words & {"vegan", "kosher", "halal"}:
        memory["unsupported_diet"] = True
    if memory.get("unsupported_diet"):
        raise Ask("diet")
    unverified_nutrition = bool(UNVERIFIED_NUTRITION_RE.search(raw.casefold()))
    clarify_terms = tuple(sorted(w for w in SUBJECTIVE_QUALIFIERS if w in words))
    diet = (
        "jain"
        if "jain" in words
        else "veg"
        if words & {"veg", "vegetarian", "shakahari"} and not re.search(r"non[ -]veg", text)
        else "eggetarian"
        if "eggetarian" in words
        else None
    )
    blocked = []
    earlier = memory.pop("unknown", False)

    def exclude(term):
        """Record an exclusion. Anything not understood blocks the request until clarified."""
        if token := label(term):
            blocked.append(token)
        else:
            memory["unknown"] = True
            # Only reviewed vocabulary is kept, never the customer's own words.
            memory["unclear"] = key if (key := allergen_key(term)) in CLARIFY else ""

    rest = UNVERIFIED_NUTRITION_RE.sub(" ", text) if unverified_nutrition else text
    # Consume entire exclusion lists locally, including comma-separated terms.
    # An unknown item leaves a sticky clarification before a subsequent edit.
    for match in EXCLUSION_LIST.finditer(raw.casefold()):
        for term in re.split(r"\s*(?:,|&|\band\b|\bor\b)\s*", match[1]):
            if term and (label(term) or term not in VOCAB | _ASKING):
                exclude(term)
    for match in EXCLUSION.finditer(rest):
        exclude(match[1] or match[2] or match[3])
        rest = rest.replace(match[0], " ")
    if re.search(r"\b(allerg\w*|intoleran\w*|exclude\w*|without|avoid|free|bina)\b", rest):
        memory["unknown"] = True
    if blocked:
        for item in re.findall(rf"\band\s+({TERM})", rest):
            if label(item) or item not in VOCAB:
                exclude(item)
    if earlier and not memory.get("unknown"):
        # Only a clear answer to the question settles it: listed names, or a full exclusion.
        named = re.split(r"\s*(?:,|&|\band\b|\baur\b)\s*", raw.casefold().strip(" .!?"))
        if memory.get("pending") == "allergen" and all(map(label, named)):
            blocked.extend(map(label, named))
            rest = ""
        elif memory.get("pending") != "allergen" or not blocked:
            memory["unknown"] = True
    if not memory.get("unknown"):
        memory.pop("unclear", None)
    deadline = re.search(r"(?:within\s+)?(\d+)\s*(?:mins?|minutes?)\b", rest)
    minutes = int(deadline[1]) if deadline else None
    if deadline:
        rest = rest.replace(deadline[0], " ")
    floor = MIN_PRICE.search(rest)
    if floor:
        rest = rest.replace(floor[0], " ")
    caps = list(BUDGET.finditer(rest))
    if memory.get("pending") == "budget" and rest.isdecimal():
        caps = list(BUDGET.finditer("budget " + rest))
        rest = ""
    if len(caps) > 1 or re.search(
        r"\b(around|roughly|approx|about)\b(?=\D{0,15}\d)|\d\s*\.\s*\d+\s*rupees", rest
    ):
        memory["need_budget"] = True
    elif caps:
        cap = caps[0]
        value = int(cap[2] or cap[3] or cap[4])
        strict = cap[1] in ("under", "below", "less than")
        if not 1 <= value <= 100000 or re.search(
            r"\d\s*\.\s*\d", rest[cap.start() : cap.end() + 5]
        ):
            memory["need_budget"] = True
        else:
            memory["need_budget"] = False
            memory["limit"] = min(memory.get("limit", 10000000), value * 100 - int(strict))
        rest = rest.replace(cap[0], " ")
    elif words & {"budget", "limit", "under", "below", "₹"} and "previous" not in words:
        memory["need_budget"] = True
    if floor and int(floor[1]) * 100 > memory.get("limit", 10000000):
        memory["need_budget"] = True  # "Under 200 but above 400" cannot both hold.
    new = Limits(
        diet=diet, allergens=blocked, max_total_paise=memory.get("limit"), max_eta_minutes=minutes
    )
    memory["limits"] = request_limits(memory.get("limits", {}), new).model_dump(exclude_none=True)
    if memory.get("unknown"):
        raise Ask("allergen")
    if memory.get("need_budget"):
        raise Ask("budget")
    if unverified_nutrition:
        return Plan(
            "search", None, None, {}, "", hindi, False, minimize(text), unverified_nutrition=True
        )
    if uncertain:
        raise Ask("intent")
    filters = {}
    if floor and 1 <= int(floor[1]) * 100 <= memory.get("limit", 10000000):
        filters["min_price"] = int(floor[1])
    cities = [c for c in CITIES if c.lower() in words]
    if len(cities) > 1:
        raise Ask("city")
    if cities:
        filters["city"] = cities[0]
        rest = rest.replace(cities[0].lower(), " ")
    # Extract an explicit restaurant name after "from ..." before spice/number parsing
    # so words/digits in a merchant name (e.g., "Spice House 7") are not treated as filters.
    merchant_name = ""
    kind, phrase = cuisine_named(rest)
    if kind:  # "Street food" and "from Chinese cuisine" name a kind of food, not a restaurant.
        filters["cuisine"] = kind
        rest = rest.replace(phrase, " ", 1)
    elif not re.search(r"\b(?:remove|hatao|hata|take\s+out|delete)\b", text):
        m_ref = MERCHANT_REF.search(re.sub(r"\s+", " ", raw.casefold()).strip())
        if m_ref:
            candidate = re.sub(r"\s+", " ", m_ref[1]).strip(" .'-?!")
            first_word = candidate.split()[0] if candidate else ""
            if (
                candidate
                and 2 <= len(candidate) <= 60
                and first_word not in MERCHANT_SKIP_FIRST
                and not set(candidate.split()) & {"cart", "basket", "menu"}
                and not label(candidate)  # "I swell up from peanuts"
            ):
                merchant_name = candidate
                norm_candidate = normalize(candidate)
                if norm_candidate:
                    rest = re.sub(
                        r"\bfrom\s+" + re.escape(norm_candidate) + r"\b", " ", rest, count=1
                    )
    rating = re.search(
        r"(?:rated?|rating|stars?)\s*(?:above|over|at least)?\s*(\d(?:\s*\.\s*\d)?)"
        r"|(\d(?:\s*\.\s*\d)?)\s*(?:stars?|\+ rated)",
        rest,
    )
    if rating:
        filters["min_rating"] = float((rating[1] or rating[2]).replace(" ", ""))
        rest = rest.replace(rating[0], " ")
    numeric_spice = re.search(r"\bspice(?: level)?\s+(?:(\d)\s+(?:to|and)\s+(\d)|(\d))\b", rest)
    if numeric_spice:
        low, high, exact = numeric_spice.groups()
        if exact is not None:
            filters["spice_level"] = int(exact)
        else:
            filters.update(min_spice=int(low), max_spice=int(high))
        if any(v > 5 for v in filters.values() if type(v) is int):
            raise Ask("dish")
        if low is not None and int(low) > int(high):
            raise Ask("dish")
        rest = rest.replace(numeric_spice[0], " ")
    mild = bool(set(rest.split()) & {"mild", "kam", "less"}) and "than" not in words
    if not numeric_spice and not merchant_name and words & {"spice", "spicy", "hot", "mild"}:
        if not mild:
            filters["min_spice"] = 4
        rest = re.sub(r"\b(?:spice|spicy|hot|mild)\b", " ", rest)
    elif not numeric_spice and merchant_name and re.search(r"\b(?:spice|spicy|hot|mild)\b", rest):
        if not mild:
            filters["min_spice"] = 4
        rest = re.sub(r"\b(?:spice|spicy|hot|mild)\b", " ", rest)
    ordinal = [INDEX[w] for w in rest.split() if w in INDEX]
    if len(ordinal) > 1:
        raise Ask("dish")
    index = ordinal[0] if ordinal else None
    n = re.search(r"\boption\s*(\d+)", rest)
    if n:
        index = int(n[1])
        rest = rest.replace(n[0], " ")
    rest = re.sub(r"\b(previous|last|first|second|third) one\b", r"\1", rest)
    rest = re.sub(
        r"\b(kar|jod|add|hata|remove|badal|swap|replace|daal|put|dikha|show|de|rakh|set|bhej)"
        r"\s+do\b(?!\s+(?:units?|portions?|servings?|plates?)\b)",
        r"\1",
        rest,
    )
    rest = re.sub(r"\bdo\s+(you|i|we)\b", r"\1", rest)
    # "Rice do" is "give me rice". Two is said before the food or before a unit.
    rest = re.sub(
        rf"\b({'|'.join(sorted(FOOD))})\s+do\b"
        r"(?!\s+(?:units?|portions?|servings?|plates?|bowls?|pieces?)\b)", r"\1", rest,
    )
    nums = [
        int(w) if w.isdecimal() else WORDS[w] for w in rest.split() if w.isdecimal() or w in WORDS
    ]
    if len(nums) > 1 or any(not 1 <= v <= 99 for v in nums) or words & {"several", "few", "couple"}:
        raise Ask("quantity")
    qty = nums[0] if nums else None
    query = (
        merchant_name
        if merchant_name
        else " ".join(
            w
            for w in rest.split()
            if w not in VOCAB
            and w not in SUBJECTIVE_QUALIFIERS
            and w not in MERCHANT_SKIP_FIRST
            and w.isalpha()
            and w not in {"am", "non", "ke", "bhi", "and", "but", "rupees", "all", "some", "rs"}
        )
    )
    if len(query) > 80:
        raise Ask("dish")
    merchant_lookup = False
    if merchant_name:
        merchant_lookup = True
    elif query in CUISINE_TERMS and query != "biryani":  # Which is a dish as well.
        filters["cuisine"] = CUISINE_TERMS[query]
        query = ""
    op = "search"
    if words & {"swap", "replace", "badlo", "badal", "instead", "replacement"}:
        op = "swap"
    elif words & {"remove", "hatao", "hata"} or re.search(r"\btake\s+out\b", text):
        op = "remove"
    elif (words & {"make", "set", "change", "update"} and not mild) or (
        words & {"increase", "decrease", "reduce"} and "to" in words and qty
    ):
        op = "set"
    elif (
        words & {"add", "daalo", "daal", "put", "jod"}
        or (index and qty)
        or (index and words & {"select", "choose", "pick", "take", "grab", "order", "go", "want"})
        or (index and words & {"wala", "wali"} and "kar" in words)
    ):
        op = "add"
    elif "menu" in words:
        op = "menu"
    elif (
        words & {"checkout", "preview", "review", "pay", "bill"}
        or ("ready" in words and bool(words & {"order", "checkout"}))
        or text in {"place order", "place my order", "order now", "order karo", "check out"}
    ):
        op = "preview"
    elif words & {"cart", "basket", "total"}:
        op = "view"
    elif (
        "kar" in words
        and qty
        and not (index or query or filters or caps or diet or blocked or deadline)
    ):
        op = "set"
    elif memory.get("pending") == "quantity" and qty:
        op = memory.get("edit", "set")
    elif index and memory.get("pending") in {"dish", "line", "swap"}:
        op = memory.get("edit", "add")
    if index and memory.get("pending") == "swap" and op in {"add", "search"}:
        op = "swap"
    if op in {"set", "remove"} and index and not qty and memory.get("pending") == "line":
        qty = memory.get("line_quantity")
    if op in {"set", "remove", "add", "swap"}:
        memory["edit"] = op
        if op == "set" and not qty:
            raise Ask("quantity")
    if op == "search" and not (
        query
        or (memory.get("cart_ref") and words & {"what", "how"} and words & {"picked", "chosen"})
        or filters
        or caps
        or diet
        or mild
        or blocked
        or deadline
        or clarify_terms
        or words
        & {
            "food",
            "restaurant",
            "restaurants",
            "options",
            "suggest",
            "recommend",
            "breakfast",
            "lunch",
            "dinner",
        }
    ):
        raise Ask("dish")
    return Plan(
        op,
        index,
        qty,
        filters,
        query,
        hindi,
        mild,
        minimize(text),
        merchant_lookup=merchant_lookup if op == "search" else False,
        clarify_terms=clarify_terms if op == "search" else (),
    )


# Questions about orders already placed. A closed vocabulary keeps dish searches out of this.
ORDER_WORDS = {
    word: canonical
    for canonical, words in {
        "where": "kahan kaha kahaan kahin kidhar wheres कहाँ कहां किधर",
        "when": "kab kb कब",
        "track": "tracking ट्रैक",
        "status": "स्टेटस",
        "arrive": "arrives arrived arriving reach reached coming aayega ayega aaega aega aayegi "
        "ayegi aaya aya aayi pahuncha pahucha pahunchega pahuchega pohcha pohchega delivered nikla "
        "आएगा आयेगा आएगी आया पहुँचा पहुंचा पहुँचेगा पहुंचेगा",
        "last": "previous prev pichla pichli pichle pichhla pichhli aakhri akhri purana पिछला "
        "पिछली पिछले आखिरी पुराना",
        "usual": "hamesha humesha always हमेशा",
        "again": "phir fir phirse firse dobara dubara dobaara फिर दोबारा दुबारा",
        "same": "wahi wohi vahi वही",
        "reorder": "reordering रीऑर्डर",
        "repeat": "रिपीट",
        "karo": "karna krdo kardo kardijiye mangao mangwao mangwa manga मंगाओ मंगवाओ मँगवाओ",
        "show": "dikhao dikha dikhana see list",
        "what": "kya whats kaunsa क्या",
        "did": "ordered had tha thi kiya kia था थी किया",
        "order": "orders oder आर्डर",
        "food": "khana khaana meal delivery parcel package",
        "my": "mera meri mere hamara our मेरे हमारा",
        "time": "baar der बार समय",
        "is": "hai hain h s है हैं",
    }.items()
    for word in words.split()
}
ORDER_FILLER = set(
    "a the i me we us it this that yeh ye woh wo to for of on in at out and please pls plz can "
    "could you would like want chahiye mujhe mujhko now abhi right ka ki ke ko se ne hi bhi na ji "
    "genie hey hello been be get got gaya gya ho raha rahi rha current latest update updates give "
    "check know how as long much kitna kitni kitne tak baje lagega "
    "lagegi will take left way yet still tell batao bata "
    "suggest do de dijiye add cart place kar lao bhejo history mein wala wali has have "
    "का की के को से में मुझे अभी दो रहा रही गया हुआ दे".split()
)
ORDER_SIGNALS = {
    "where", "when", "track", "status", "arrive", "last", "usual", "again", "same", "reorder",
    "repeat", "karo", "show", "what", "did", "order", "food", "my", "time", "is",
}


@dataclass(frozen=True)
class OrderRequest:
    kind: str  # track, show, repeat or unclear
    usual: bool = False
    many: bool = False
    hindi: bool = False
    exact: bool = True


def order_request(raw):
    """What a message asks about existing orders, or None when it is not about them."""
    text = normalize(raw)
    if not text or BLOCK.search(raw.casefold()) or BLOCK.search(text):
        return None
    text = re.sub(r"\bre ?-? ?order", "reorder", text)
    spoken = [word for word in text.split() if re.search(r"\w", word)]
    words = [ORDER_WORDS.get(word, word) for word in spoken]
    has = set(words)
    extra = [word for word in words if word not in ORDER_SIGNALS and word not in ORDER_FILLER]
    hindi = bool(re.search(r"[\u0900-\u097f]", raw)) or any(
        word in ORDER_WORDS or word in {"karo", "kar", "batao", "abhi", "se", "wala"}
        for word in spoken
        if word not in ORDER_ENGLISH
    )
    if has & {"cancel", "remove", "hatao", "hata", "not", "dont", "don", "nahi", "mat"}:
        return None
    noun = has & {"order", "food"}
    named = has & {"usual", "reorder"} or "last" in has and has & {"order", "time", "food"}
    repeated = has & {"again", "same", "repeat"} and "order" in has or has >= {"same", "last"}
    asked = "did" in has and has & {"what", "last"} and noun or {"history", "order"} <= has
    live = has & {"track", "status", "arrive", "where"}
    finished = "did" in has and has & {"what", "last"}
    if live and not (finished or has & {"usual", "reorder", "repeat"}):
        mine = has & {"my", "is", "it", "arrive"} and (noun or "it" in has)
        if (
            (has & {"track", "status"} or mine) and not extra
            or "my" in has and "order" in has and len(extra) <= 3
        ):
            return OrderRequest("track", hindi=hindi, exact=not extra)
    if named or repeated or asked:
        if extra:
            if not named or "from" in has:
                return None
            return OrderRequest("unclear", hindi=hindi, exact=False)
        again = has & {"reorder", "repeat", "karo", "add", "cart"} or "kar" in has
        look = has & {"show", "what", "did", "history", "when"}
        repeat = again or not look and (
            repeated or "usual" in has or has & {"want", "chahiye", "get", "place", "lao", "bhejo"}
            or words[0] == "order" and len(words) > 1 or words.count("order") > 1
        )
        return OrderRequest(
            "repeat" if repeat else "show",
            usual="usual" in has,
            many="orders" in spoken or "history" in has,
            hindi=hindi,
        )
    if (
        not extra and "my" in has and noun
        and (has & {"when", "time", "long", "way", "left"})
    ):
        return OrderRequest("track", hindi=hindi)
    return None


ORDER_ENGLISH = set(
    "tracking arrives arrived arriving reach reached coming delivered previous prev always "
    "reordering see list whats wheres ordered had orders meal delivery parcel package our s".split()
)


def order_choice(raw):
    """The option number in a short reply such as "first", "2" or "dusra wala"."""
    words = normalize(raw).split()
    named = [INDEX[word] for word in words if word in INDEX]
    others = set(words) - set(INDEX)
    if len(named) == 1 and others <= ORDER_FILLER | {"one", "option", "order", "karo", "wale"}:
        return named[0]
    numbers = [word for word in words if word not in {"option", "number", "order"}]
    if len(numbers) == 1:
        word = numbers[0]
        return int(word) if word.isdecimal() and len(word) < 3 else WORDS.get(word)
    return None

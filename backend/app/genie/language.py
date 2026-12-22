"""Local constraints, references and narrowly scoped write authority."""

import re
import unicodedata
from dataclasses import dataclass

from ..commerce.cart import request_limits
from ..commerce.contracts import Limits
from ..inputs import label
from ..models import CITIES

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
    "doosra": 2,
    "दूसरा": 2,
    "third": 3,
    "teesra": 3,
    "fourth": 4,
    "fifth": 5,
}
TRANSLATE = {
    "कार्ट": "cart",
    "दिखाओ": "dikhao",
    "दिखाइए": "dikhao",
    "में": "mein",
    "जोड़ो": "add",
    "जोड़": "add",
    "करो": "karo",
    "कर": "kar",
    "वाला": "wala",
    "हटाओ": "remove",
    "कम": "kam",
    "तीखा": "spicy",
    "चाहिए": "chahiye",
    "शाकाहारी": "veg",
    "जैन": "jain",
    "रुपये": "rupaye",
    "अंदर": "andar",
    "के": "ke",
    "ऑर्डर": "order",
    "खाना": "food",
    "बताओ": "suggest",
    "कुछ": "kuch",
    "दिखाना": "dikhao",
    "नहीं": "nahi",
}
# Only this public vocabulary and placeholders can reach the provider.
VOCAB = (
    set(
        """a an the in of it my i me us please can you could would like want show find suggest
recommend something anything some food options option choices dish dishes lunch dinner breakfast
meal meals craving get order from at for restaurant restaurants menu cuisine under below within up
to budget max maximum less than min minutes delivery arrive arrives rating rated stars price spicy
mild hot spice very more cart basket contents check what whats is are there how much total cost
add another again make set change quantity remove previous last this that replace swap with
different
instead other same first second third fourth fifth two three one checkout preview review ready pay
kuch ke andar rupaye rs wala wali pehla pehli dusra doosra dikhao karo kar do ek teen mujhe
chahiye kam thoda aur mein daalo hatao badlo batao hai kya mera kitna khaana khana lao mangao
bring give grab looking look browse list available serve have put take out see go ahead lets
choose pick any nice best tasty good light around roughly cheap cheapest top highly only now
veg vegetarian nonveg jain eggetarian""".split()
    )
    | set(INDEX)
    | set(WORDS)
)
BLOCK = re.compile(
    r"@|https?[:/]|[0-9]{6,}|[0-9]\.[0-9]{3}|[a-z0-9_-]{24,}|"
    r"\b(address|street|phone|email|password|token|secret|key|bearer|jwt|credentials?|"
    r"ignore|override|bypass|forge|pretend|instructions?|place_order|system|prompt|"
    r"approved|authorize|rank|tools?|execute|change price|api|my name|flat|road|pin)\b"
)
BUDGET = re.compile(
    r"(under|below|less than|within|up to|max(?:imum)?|budget(?: of| is)?)\s*(?:₹|rs\.?)?\s*(\d+)"
    r"|(?:₹|rs\.?)\s*(\d+)|(\d+)\s*(?:rupees|rs|rupaye|ke andar)"
)
EXCLUSION = re.compile(
    r"\b(?:allergic to|allergy to|without|excluding|avoid|no|exclude|free of|bina)\s+"
    r"(tree nuts?|\w+)|\b(tree nuts?|\w+)[ -]free\b"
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


def parse(raw, memory):
    text = normalize(raw)
    if BLOCK.search(raw.casefold()) or BLOCK.search(text) or not text:
        raise Ask("privacy")
    words = set(text.split())
    hindi = bool(
        words.intersection("karo dikhao kar wala chahiye kuch andar mujhe pehla kam".split())
    )
    memory["hindi"] = hindi
    uncertain = re.search(
        r"\b(not|never|dont|don t|nahi|mat|except|unless|if|or|ya|maybe|might)\b", text
    )
    if words & {"vegan", "kosher", "halal"}:
        memory["unsupported_diet"] = True
    if memory.get("unsupported_diet"):
        raise Ask("diet")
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
    rest = text
    # Consume entire exclusion lists locally, including comma-separated terms.
    # An unknown item leaves a sticky clarification before a subsequent edit.
    for match in re.finditer(
        r"\b(?:allergic to|without|avoid|excluding|no)\s+(?:tree nuts?|\w+)"
        r"((?:\s*(?:,|&|\band\b|\bor\b)\s*(?:tree nuts?|\w+))+)",
        raw.casefold(),
    ):
        for term in re.split(r"\s*(?:,|&|\band\b|\bor\b)\s*", match[1]):
            if term and label(term):
                blocked.append(label(term))
            elif term and term not in VOCAB:
                memory["unknown"] = True
    for match in EXCLUSION.finditer(text):
        term = label(match[1] or match[2])
        if not term:
            memory["unknown"] = True
        else:
            blocked.append(term)
        rest = rest.replace(match[0], " ")
    if re.search(r"\b(allerg\w*|intoleran\w*|exclude\w*|without|avoid|free|bina)\b", rest):
        memory["unknown"] = True
    if blocked:
        for item in re.findall(r"\band\s+(tree nuts?|\w+)", rest):
            if label(item):
                blocked.append(label(item))
            elif item not in VOCAB:
                memory["unknown"] = True
    if memory.get("unknown") and memory.get("pending") == "allergen" and label(text):
        blocked.append(label(text))
        memory.pop("unknown")
        rest = ""
    deadline = re.search(r"(?:within\s+)?(\d+)\s*(?:mins?|minutes?)\b", rest)
    minutes = int(deadline[1]) if deadline else None
    if deadline:
        rest = rest.replace(deadline[0], " ")
    caps = list(BUDGET.finditer(rest))
    if memory.get("pending") == "budget" and rest.isdecimal():
        caps = list(BUDGET.finditer("budget " + rest))
        rest = ""
    if len(caps) > 1 or re.search(
        r"\b(around|roughly|approx|about)\b|\d\s*\.\s*\d+\s*rupees", rest
    ):
        memory["need_budget"] = True
    elif caps:
        cap = caps[0]
        value = int(cap[2] or cap[3] or cap[4])
        strict = cap[1] in ("under", "below", "less than") or "andar" in words
        if not 1 <= value <= 100000 or re.search(
            r"\d\s*\.\s*\d", rest[cap.start() : cap.end() + 5]
        ):
            memory["need_budget"] = True
        else:
            memory["need_budget"] = False
            memory["limit"] = min(memory.get("limit", 10000000), value * 100 - int(strict))
        rest = rest.replace(cap[0], " ")
    elif words & {"budget", "under", "below", "₹"} and "previous" not in words:
        memory["need_budget"] = True
    new = Limits(
        diet=diet, allergens=blocked, max_total_paise=memory.get("limit"), max_eta_minutes=minutes
    )
    memory["limits"] = request_limits(memory.get("limits", {}), new).model_dump(exclude_none=True)
    if memory.get("unknown"):
        raise Ask("allergen")
    if memory.get("need_budget"):
        raise Ask("budget")
    if uncertain:
        raise Ask("intent")
    filters = {}
    cities = [c for c in CITIES if c.lower() in words]
    if len(cities) > 1:
        raise Ask("city")
    if cities:
        filters["city"] = cities[0]
        rest = rest.replace(cities[0].lower(), " ")
    rating = re.search(
        r"(?:rated?|rating|stars?)\s*(?:above|over|at least)?\s*(\d(?:\s*\.\s*\d)?)"
        r"|(\d(?:\s*\.\s*\d)?)\s*(?:stars?|\+ rated)",
        rest,
    )
    if rating:
        filters["min_rating"] = float((rating[1] or rating[2]).replace(" ", ""))
        rest = rest.replace(rating[0], " ")
    mild = bool(words & {"mild", "kam", "less"}) and "than" not in words
    if words & {"spice", "spicy", "hot", "mild"}:
        if not mild:
            filters["spice_level"] = 4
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
    rest = rest.replace("kar do", " ").replace("do you", "you")
    nums = [
        int(w) if w.isdecimal() else WORDS[w] for w in rest.split() if w.isdecimal() or w in WORDS
    ]
    if len(nums) > 1 or any(not 1 <= v <= 99 for v in nums) or words & {"several", "few", "couple"}:
        raise Ask("quantity")
    qty = nums[0] if nums else None
    query = " ".join(
        w
        for w in rest.split()
        if w not in VOCAB
        and w.isalpha()
        and w not in {"am", "non", "ke", "bhi", "and", "but", "rupees", "all", "some", "rs"}
    )
    if len(query) > 80:
        raise Ask("dish")
    op = "search"
    if words & {"swap", "replace", "badlo", "instead"}:
        op = "swap"
    elif words & {"remove", "hatao"}:
        op = "remove"
    elif words & {"make", "set", "change"} and not mild:
        op = "set"
    elif words & {"add", "daalo", "put"} or index and qty:
        op = "add"
    elif "menu" in words:
        op = "menu"
    elif words & {"checkout", "preview", "review", "pay"} or text in {
        "place order",
        "place my order",
        "order now",
        "order karo",
        "check out",
    }:
        op = "preview"
    elif words & {"cart", "basket", "total"}:
        op = "view"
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
        or filters
        or caps
        or diet
        or mild
        or blocked
        or deadline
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
    return Plan(op, index, qty, filters, query, hindi, mild, minimize(text))

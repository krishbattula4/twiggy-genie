"""Questions about dishes on screen or in the cart, answered only from what the menus record.

"Does it have peanuts?" is a question about one dish, never a search for peanuts and never a new
limit. Where a menu says nothing, the answer says so: a missing label is not a promise. Nothing
here calls a tool or changes a cart.
"""

import re
from dataclasses import dataclass

from ..allergens import CLARIFY, label
from .language import BUDGET
from .nothing import listed
from .picks import spoken
from .words import AVOIDANCE, FOOD, MEANINGS, MEDICAL

_WORD = re.compile(r"[\w\u0900-\u097f]+")
_ASKS = re.compile(
    r"\?|^(?:\W|\b(?:and|but|so|ok|okay|hey|wait|also|aur|achha|acha|accha|hmm|then"
    r"|btw|genie|sorry)"
    r"\b)*(?:what|which|who|whose|when|where|why|how|is|are|was|does|do|did|has|have"
    r"|can|could|will|"
    r"would|should|any|tell me|kya|kaun\w*|kitn[aei]|kis\w*|kab|kahan|kaisa|kaisi|kaise)\b"
    r"|\b(?:kya|kaun(?:sa|si|se)?|kitn[aei]|kaisa|kaisi|kaise|kahan|kisne|kiska|kis)\b"
    r"|\b(?:tell me|batao|bataiye|bata do|batana|wondering|want to know|are you sure|difference|"
    r"compare|farak|fark|farq)\b"
)
# These look for something else, or ask for a change, whatever they also mention.
_SEARCHES = re.compile(
    r"\b(?:something|anything|someone|show|suggest|recommend|find|search|dikha\w*|koi|kuch|"
    r"do you have|have you got|got any|any other|other (?:options?|dish\w*)|another|else|aur kya|"
    r"restaurants? (?:with|that|having)|instead|cheaper|sasta wala|milder|options? (?:for|with|"
    r"under|without)|near|delivers?|address|you deliver|add|remove|hata\w*|swap|replace|cancel|"
    r"checkout|place (?:it|my|the|an|this) ?order|order (?:it|now|kar)|make it|change"
    r"|want|need|chahiye|get me|give me|budget|"
    r"menu|under|below|within|rupees|today|aaj|dinner|lunch|breakfast|snack|snacks)\b|₹"
)
_POINTS = re.compile(
    r"\b(?:it|its|this|that|is ?me|us ?me|is(?:ka|ki|ke)|us(?:ka|ki|ke)|yeh|ye|woh|wo|iska|uska|"
    r"isme|usme|inme|unme|isko|usko|the dish|that place|this place|they|them|these|those|one|ones|"
    r"wala|wali|dish|both|dono|all of|any of|sab|sabse|options?|thing|picked|chose|chosen|"
    r"the (?:restaurant|place|kitchen))\b"
)
_ALL = re.compile(
    r"\b(?:these|those|them|they|inme|unme|in ?me ?se|both|dono|all|any of|each"
    r"|sab(?:ka|ki|ke|me)?|"
    r"sabse|options|which|kaun(?:sa|si|se)?)\b"
)
_CART = re.compile(
    r"\b(?:my|in the|meri|mere|mera) (?:cart|basket|order)\b|\bcart (?:mein|me|wal\w+)\b"
)
_MINE = re.compile(r"\b(?:i|me|my|mujhe|mera|meri|mere|main|we|us|he|she|son|daughter|kid)\b")

_CONTACT = re.compile(r"\bcross[ -]?(?:contamina\w*|contact)\b|\bguarante\w*\b")
_UNRECORDED = (
    (
        "ingredients",
        "ingredients",
        re.compile(
            r"\bingredients?\b|\bwhat(?: all)?(?: is| s|'s)? (?:in|inside) (?:it|this|that|the)\b"
            r"|\bmade (?:of|from|with)\b|\b(?:kya|kya kya) (?:kya )?(?:hota|dala|daalte|dalte"
            r"|hai is|milta)\b"
            r"|\b(?:isme|usme|is me|us me) (?:kya|aur kya)\b|\bkis cheez\b|\brecipe\b"
            r"|\bwhat does (?:it|this|that) (?:have|contain|come with)\b|\bcomes? with\b"
        ),
    ),
    (
        "onion or garlic",
        "pyaaz ya lahsun",
        re.compile(r"\b(?:onions?|garlic|pyaa?[zj]|lahsun|lehsun|lasun)\b"),
    ),
    (
        "nutrition",
        "nutrition",
        re.compile(
            r"\b(?:calor\w+|kcal|protein|carbs?|fats?|fibre|fiber|sugar|sodium|salt|nutrition\w*|"
            r"healthy|healthier|healthiest|vitamins?|cheeni|namak|macros)\b"
        ),
    ),
    (
        "portion size",
        "portion size",
        re.compile(
            r"\b(?:portions?|serving size|how (?:big|large|many (?:pieces|people|persons))|size|"
            r"quantity|serves?|enough for|kitne (?:log|logo\w*|piece\w*)"
            r"|kitn[aei] bad[aie]|fill(?:ing)?|"
            r"grams?|pet bhar\w*)\b"
        ),
    ),
    (
        "how it is cooked",
        "kaise banta hai",
        re.compile(
            r"\b(?:oil|oily|ghee|butter|deep ?fried|cooked in|organic|fresh|frozen|msg"
            r"|preservatives?|"
            r"homemade|boneless|halal|kosher|vegan|crispy|soft|smoky|tender|taste"
            r"|tasty|swaad|taa?z[ae]|"
            r"tel)\b"
        ),
    ),
    (
        "how it arrives, such as its temperature",
        "delivery ke waqt kitna garam hoga",
        re.compile(
            r"\b(?:still|garam|thanda|warm|cold) ?(?:be )?(?:hot|warm|rahega|hoga|milega)\b"
        ),
    ),
    (
        "cross-contact or how a kitchen works",
        "cross-contact ya kitchen ka tareeka",
        _CONTACT,
    ),
    (
        "hygiene",
        "saaf safai",
        re.compile(r"\b(?:clean|hygien\w*|saaf|safai)\b"),
    ),
)
_VALUES = (
    (
        "rating",
        re.compile(
            r"\brat(?:ed|ing|ings)\b|\breviews\b|\bstars?\b|\bpopular\b"
            r"|\bpeople (?:\w+ )?like\b|\bliked\b|\bpasand kart\w+\b|\btop\b"
            r"|\b(?:place|restaurant|kitchen|jagah) (?:is )?(?:any )?(?:good|ach?ch?h?[ai]"
            r"|nice|ok|theek)\b"
            r"|\b(?:good|best|better|ach?ch?h?[ai]|nice|badhiya|reliable|worth it)\b"
        ),
    ),
    (
        "restaurant",
        re.compile(
            r"\bwho (?:makes?|sells?|cooks?|is it from)\b|\b(?:which|what|kaun\w*|kis) "
            r"(?:restaurant|place|"
            r"kitchen|outlet|shop|dukaan|jagah)\b|\bwhere(?: is| s)?(?: it| this| that)? "
            r"(?:\w+ )?from\b"
            r"|\bkahan (?:ka|ki|se)\b|\bkaun (?:banata|bana\w*|deta)\b|\b(?:restaurant|place) "
            r"(?:name|"
            r"kaun\w*)\b|\b(?:restaurant|place|kitchen) (?:is )?(?:called|ka naam|ka name)\b"
            r"|\bname of (?:the|this|that) (?:restaurant|place)\b"
            r"|\bsame (?:restaurant|place|kitchen)\b|\bkis(?:ka|ne) (?:hai|bana\w*)\b"
        ),
    ),
    (
        "spice",
        re.compile(
            r"\b(?:spic\w+|hot|hotter|hottest|mild\w*|tee?kh\w+|tikh\w+|mirch\w*|chilli|chili"
            r"|phika|feeka)\b"
        ),
    ),
    (
        "time",
        re.compile(
            r"\bhow (?:long|soon|fast|quick\w*|much time)\b|\b(?:fast\w*|quick\w*|soonest"
            r"|time|minutes?|samay|"
            r"jaldi|der|wait|arrives?|reach\w*|kab|late|gets? here|prep\w*)\b"
        ),
    ),
    (
        "price",
        re.compile(
            r"\bhow much\b|\b(?:price\w*|costs?|costl\w+|cheap\w*|expensive|pricey|rates?"
            r"|daam|kimat|keemat|"
            r"sast[aei]|saste|mehn?ga|mehn?gi|mehng\w+)\b|\bkitn[aei](?: \w+)? (?:ka|ke|ki)\b"
            r"|\bkitn[aei] ka\b"
            r"|\bkitne? (?:rupaye|paise)\b"
        ),
    ),
    ("veg", re.compile(r"\b(?:veg|vegetarian|nonveg|non ?veg|meat|chicken|jain|shakahari|maas)\b")),
)
_MOST = re.compile(
    r"\b(?:\w+est|most|best|top|sabse|least|lowest|highest)\b|\bbetter\b|\b(?:which|kaun\w*)\b.*\b"
    r"(?:\w+er|more|less|zyada|kam|better)\b"
)
_LOW = {
    "spice": re.compile(r"\b(?:least|less|mild\w*|kam|phika|feeka|not)\b"),
    "price": re.compile(r"\b(?:cheap\w*|sast\w+|least|less|lowest|kam)\b"),
    "time": re.compile(r"."),
    "rating": re.compile(r"\b(?:worst|lowest|least)\b"),
}
_SAFE = re.compile(r"\b(?:safe|allergens?|allergy info\w*|allerg(?:y|ies|ic))\b")
_COMPARE = re.compile(
    r"\b(?:difference|differ|different|compare|comparison|farak|fark|farq|antar|vs|versus)\b"
)
_DESCRIBE = re.compile(
    r"\b(?:kaisa|kaisi|kaise) (?:hain?|hoga|hogi|lagta|rahega|rahegi|hot[aei])\b"
    r"|\bhow (?:is|are|about)\b"
    r"|\btell me (?:more )?about\b|\b(?:more )?details?\b|\bke baare (?:mein|me)\b"
)
_ADVICE = re.compile(
    r"\bwhich(?: one)?(?: of (?:these|them|those))? (?:would|should|do|will|shall) (?:you|i|we)\b"
    r"|\bwhat (?:would|do) you (?:suggest|recommend|pick|choose|prefer|think)(?: "
    r"(?:from|of|out of) "
    r"(?:these|them|those))?\W*$"
    r"|\b(?:your|aapk[aei]|tumhar[aei]) (?:pick|choice|favou?rite|recommendation|pasand)\W*$"
    r"|\b(?:you|tum|aap|tu) (?:choose|pick|decide|chuno|chun lo|chun do|decide karo"
    r"|hi batao|hi bata do)\b"
    r"|\bkaun\w* (?:wal\w+ )?(?:loon|lu|lun|loo|lena chahiye|sahi rahega|best rahega|better rahega|"
    r"le lu|le loon)\b"
)
_PLACED = re.compile(
    r"^(?:\W|\b(?:and|so|ok|okay|wait|but|aur|hey)\b)*(?:is|was|has|did"
    r"|have)\b.{0,20}\border\b.{0,20}"
    r"\b(?:placed|confirmed|done|through|gone|go|complete|completed|booked|made"
    r"|received|accepted)\b"
    r"|^(?:\W|\b(?:and|so|ok|okay|wait|but)\b)*(?:did|have) (?:you|i|we) (?:already "
    r")?(?:order|ordered|"
    r"place|placed|book|booked)\b|\border (?:ho gaya|hua|place hua|lag gaya|chala gaya|ho chuka)"
    r"(?: (?:kya|hai|na|hai kya))*\W*\?"
    r"|\bkya (?:mera )?order (?:ho gaya|hua|place\w*|lag gaya)\b"
)


@dataclass(frozen=True)
class Asked:
    """What is asked. `about` is a recorded value, or "unrecorded", "compare" or "advice"."""

    about: str
    detail: tuple = ()
    most: bool = False
    low: bool = False


def placed(text):
    return bool(_PLACED.search(text.replace("mera order", "order")))


def advice(text):
    return bool(_ADVICE.search(text))


_DIET = frozenset("veg vegetarian nonveg jain eggetarian vegan halal kosher".split())
_KEEPS_OUT = re.compile(
    r"\b(?:no|without|avoid|bina|exclude|skip|hate|omit|sans|minus|except) (?!(?:problem|worries|"
    r"idea|rush|hurry|thanks|thank|need|one|more|sorry|wait|i|it|its|let|just|that|this|the|not|"
    r"hang|hold|give|cross)\b)\w+"
    r"|\b(?:dont|do not|cannot|never|not) (?:eat|have|take|like|touch|digest)\b"
    r"|\b(?:nahi|mat|na) (?:kha\w*|dal\w*|daal\w*)\b"
)


def bounds(m):
    """A budget, a diet or something to leave out is stated. No shortcut may answer that away."""
    return bool(
        m.stray
        or BUDGET.search(m.text)
        or _KEEPS_OUT.search(m.text)
        or set(m.words) & _DIET
        and _MINE.search(m.text)
    )


def stated(m):
    """The same, or an allergy: the limits are read first, whatever else the message says."""
    return bounds(m) or bool(m.allergens or set(m.words) & (MEDICAL | _DIET))


def limits_said(m):
    """Words about what this customer must avoid. Those are never only a question."""
    words = set(m.words)
    return (
        bool(words & MEDICAL - {"avoid"})
        and bool(_MINE.search(m.text))
        or bool(
            words & AVOIDANCE and _MINE.search(m.text) and (m.allergens or words & set(CLARIFY))
        )
    )


def asked(m, names=()):
    """The question about a dish in this message, or None."""
    text = re.sub(r"\b(\w+) ?free\b", r"\1", spoken(m))
    if _CONTACT.search(text) and _ASKS.search(text) and not m.allergens:
        return Asked("unrecorded", _UNRECORDED[-2][:2])
    if limits_said(m):
        return None
    if advice(text):
        return Asked("advice")
    if not _ASKS.search(text):
        return None
    if _SEARCHES.search(re.sub(r"\bwant to know\b|\bneed to know\b", " ", text)):
        return None
    if _COMPARE.search(text):
        return Asked("compare")
    if _DESCRIBE.search(text):
        return Asked("compare", most=True)
    words = _WORD.findall(text)
    shown = {w for name in names for w in _WORD.findall(name.casefold())}
    shown |= {w[:-1] for w in shown if w.endswith("s")} | {w + "s" for w in shown}
    found, vague, own = [], [], []
    for i, word in enumerate(words):
        pair = f"{word} {words[i + 1]}" if i + 1 < len(words) else word
        if name := label(pair) or label(word):
            # "Is the paneer fresh?" names the dish. Dairy is asked about only if nothing else is.
            (own if word in shown else found).append(name)
        elif word in CLARIFY and word not in shown and word not in {"fish"}:
            vague.append(word)
    if found or vague:
        return Asked("allergen", (tuple(dict.fromkeys(found)), tuple(vague)))
    if _SAFE.search(text):
        return Asked("allergen")
    most = bool(_MOST.search(text))
    for name, naam, shape in _UNRECORDED:
        if shape.search(text):
            return Asked("unrecorded", (name, naam))
    for about, shape in _VALUES:
        if shape.search(text):
            low = bool(about in _LOW and _LOW[about].search(text))
            return Asked(about, most=most, low=low)
    if own and re.search(r"\b(?:have|has|contain\w*|any|with|in|hai|hota)\b", text):
        return Asked("allergen", (tuple(dict.fromkeys(own)), ()))
    return None


def points(text):
    return bool(_POINTS.search(text))


def everyone(text):
    return bool(_ALL.search(text))


def in_cart(text):
    return bool(_CART.search(text))


def foreign(m, names):
    """A dish is named that is neither shown nor in the cart: that is a search after all."""
    shown = {w for name in names for w in _WORD.findall(name.casefold())}
    shown |= {w[:-1] for w in shown if w.endswith("s")} | {w + "s" for w in shown}
    return bool(
        {
            w
            for w in m.words
            if w in FOOD
            and not label(w)
            and w not in shown | set(CLARIFY)
            and w
            not in MEANINGS["eat"] | {"hot", "spicy", "butter", "ghee", "onion", "garlic", "veg"}
        }
    )


def _spice(level, hindi=False):
    if hindi:
        return ("bilkul teekha nahi", "bahut halka", "halka", "medium", "teekha", "bahut teekha")[
            min(max(level, 0), 5)
        ]
    return ("not spicy", "very mild", "mild", "medium", "spicy", "very spicy")[
        min(max(level, 0), 5)
    ]


def _value(about, card):
    dish = card["dish"]
    eta = (card.get("eta") or {}).get("total_minutes")
    return {
        "spice": dish["spice_level"],
        "price": dish["price"],
        "time": eta if eta is not None else dish["prep_minutes"],
        "rating": dish.get("rating") or 0,
    }[about]


def names_of(cards, joint="and"):
    return listed(list(dict.fromkeys(card["dish"]["name"] for card in cards)), joint)


def naam_of(cards):
    return names_of(cards, "aur")


def best(question, cards):
    """The options that come first for what was asked."""
    values = [_value(question.about, card) for card in cards]
    lowest = question.low or question.about == "time"
    target = min(values) if lowest else max(values)
    return [card for card, value in zip(cards, values, strict=True) if value == target]


def recommended(cards):
    """Highest rated dish of those shown, then the restaurant's rating, then the lower price."""
    return max(
        cards,
        key=lambda c: (
            c["dish"].get("rating") or 0,
            c["restaurant"].get("rating") or 0,
            -c["dish"]["price"],
        ),
    )


def _allergens(question, cards, avoided):
    names, vague = question.detail or ((), ())
    names = list(names)
    for word in vague:
        names += [n for choice in CLARIFY[word]["choices"] for n in choice["labels"]]
    names = list(dict.fromkeys(names))
    said = [n.replace("_", " ") for n in names]
    lines, naam = [], []
    unknown = [c for c in cards if c["dish"]["allergens"] is None]
    known = [c for c in cards if c["dish"]["allergens"] is not None]
    if not names:
        for card in known[:5]:
            has = [a.replace("_", " ") for a in card["dish"]["allergens"]]
            bad = [a.replace("_", " ") for a in card["dish"]["allergens"] if a in avoided]
            name = card["dish"]["name"]
            lines.append(f"{name} lists {listed(has)}." if has else f"{name} lists no allergens.")
            naam.append(
                f"{name} mein {listed(has, 'aur')} listed hai."
                if has
                else f"{name} mein koi allergen listed nahi hai."
            )
            if bad:
                lines.append(f"You asked me to avoid {listed(bad)}, so it isn't for you.")
                naam.append(f"Aap {listed(bad, 'aur')} avoid karte hain, to yeh aapke liye nahi.")
        clear = True
    else:
        having = [c for c in known if set(names) & set(c["dish"]["allergens"])]
        without = [c for c in known if c not in having]
        for has in dict.fromkeys(
            tuple(n for n in names if n in c["dish"]["allergens"]) for c in having
        ):
            same = [
                c for c in having if tuple(n for n in names if n in c["dish"]["allergens"]) == has
            ]
            lines.append(f"Yes, the menu lists {listed(has)} for {names_of(same)}.")
            naam.append(f"Haan, {naam_of(same)} mein {listed(has, 'aur')} listed hai.")
        if without:
            lines.append(f"The menu doesn't list {listed(said, 'or')} for {names_of(without)}.")
            naam.append(f"{naam_of(without)} mein {listed(said, 'ya')} listed nahi hai.")
        clear = bool(without)
    if unknown:
        lines.append(
            f"The allergen details for {names_of(unknown)} are incomplete, so I can't say."
        )
        naam.append(f"{naam_of(unknown)} ki allergen jankari adhoori hai, isliye keh nahi sakta.")
    if clear:
        lines.append(
            "That isn't a guarantee: menus here don't record full ingredients or cross-contact, so "
            "please check with the restaurant if it matters for your health."
        )
        naam.append(
            "Yeh guarantee nahi hai: menu mein poore ingredients ya cross-contact nahi likhe hote. "
            "Sehat ka sawaal ho to restaurant se zaroor poochein."
        )
    return " ".join(lines), " ".join(naam)


def answer(question, cards, avoided=()):
    """(English, Hindi) from recorded values alone."""
    about = question.about
    if about == "allergen":
        return _allergens(question, cards, avoided)
    if about == "unrecorded":
        what, kya = question.detail
        text = (
            f"Menus here don't record {what}, so I can't tell you that for {names_of(cards)}. ",
            f"Menu mein {kya} nahi likha hota, isliye {naam_of(cards)} ke baare mein yeh nahi "
            "bata sakta. ",
        )
        if len(cards) != 1:
            return (
                text[0] + "They do record price, spice level, listed allergens and rating.",
                text[1] + "Price, spice level, listed allergens aur rating likhe hote hain.",
            )
        dish = cards[0]["dish"]
        has = [a.replace("_", " ") for a in dish["allergens"] or []]
        noted = (
            "Its allergen details are incomplete"
            if dish["allergens"] is None
            else (
                f"It lists {listed(has)}"
                if has
                else "It lists no allergens, which is not a guarantee"
            )
        )
        likha = (
            "Allergen jankari adhoori hai"
            if dish["allergens"] is None
            else (
                f"{listed(has, 'aur')} listed hai"
                if has
                else "Koi allergen listed nahi hai, par yeh guarantee nahi"
            )
        )
        return (
            text[0] + f"What I do know: ₹{dish['price']}, {_spice(dish['spice_level'])}, "
            f"rated {dish['rating']:g}. {noted}.",
            text[1] + f"Itna pata hai: ₹{dish['price']}, {_spice(dish['spice_level'], True)}, "
            f"rating {dish['rating']:g}. {likha}.",
        )
    if question.most and len(cards) > 1 and about in _LOW:
        top = best(question, cards)
        value = _value(about, top[0])
        how = {
            "spice": f"spice level {value} of 5",
            "price": f"₹{value}",
            "time": f"about {value} minutes, simulated",
            "rating": f"rated {value:g}",
        }[about]
        word = {
            ("spice", True): "mildest",
            ("spice", False): "spiciest",
            ("price", True): "cheapest",
            ("price", False): "most expensive",
            ("time", True): "fastest",
            ("rating", True): "lowest rated",
            ("rating", False): "highest rated",
        }[about, question.low or about == "time"]
        shabd = {
            "mildest": "sabse kam teekha",
            "spiciest": "sabse teekha",
            "cheapest": "sabse sasta",
            "most expensive": "sabse mehnga",
            "fastest": "sabse jaldi aane wala",
            "lowest rated": "sabse kam rating wala",
            "highest rated": "sabse zyada rating wala",
        }[word]
        verb = "are" if len(top) > 1 else "is"
        return (
            f"{names_of(top)} {verb} the {word} of these: {how}.",
            f"Inmein {shabd} {naam_of(top)} hai: {how}.",
        )
    if about == "compare" and len(cards) == 1:
        facts_, baatein = _allergens(Asked("allergen"), cards, avoided)
        return f"{_line(cards[0])} {facts_}", f"{_line(cards[0], True)} {baatein}"
    if about == "compare":
        return (
            " ".join(_line(card) for card in cards) + " Menus don't record more than this.",
            " ".join(_line(card, True) for card in cards) + " Menu mein isse zyada nahi likha.",
        )
    parts, hisse = [], []
    for card in cards[:5]:
        dish, place = card["dish"], card["restaurant"]
        name = dish["name"]
        eta = (card.get("eta") or {}).get("total_minutes")
        if about == "spice":
            level = dish["spice_level"]
            parts.append(f"{name} is {_spice(level)}, level {level} of 5.")
            hisse.append(f"{name} {_spice(level, True)} hai, level {level}/5.")
        elif about == "price":
            parts.append(f"{name} is ₹{dish['price']}.")
            hisse.append(f"{name} ₹{dish['price']} ka hai.")
        elif about == "time":
            if eta is not None:
                parts.append(f"{name} would take about {eta} minutes, a simulated estimate.")
                hisse.append(f"{name} mein lagbhag {eta} minute lagenge (simulated).")
            else:
                parts.append(
                    f"{name} takes {dish['prep_minutes']} minutes to prepare, before delivery."
                )
                hisse.append(
                    f"{name} banne mein {dish['prep_minutes']} minute lagte hain, delivery alag."
                )
        elif about == "restaurant":
            parts.append(f"{name} is from {place['name']}, rated {place['rating']:g}.")
            hisse.append(f"{name} {place['name']} se hai, rating {place['rating']:g}.")
        elif about == "rating":
            parts.append(
                f"{name} is rated {dish['rating']:g}, and {place['name']} is rated "
                f"{place['rating']:g}, out of 5."
            )
            hisse.append(
                f"{name} ki rating {dish['rating']:g} hai, aur {place['name']} ki "
                f"{place['rating']:g}, 5 mein se."
            )
        elif about == "veg":
            kind = {"veg": "veg", "non-veg": "non-veg", "nonveg": "non-veg"}.get(
                dish["veg_type"], dish["veg_type"]
            )
            jain = " and Jain friendly" if dish["jain_friendly"] else ", not marked Jain friendly"
            parts.append(f"The menu marks {name} as {kind}{jain}.")
            hisse.append(
                f"Menu mein {name} {kind} likha hai, "
                f"{'Jain friendly bhi' if dish['jain_friendly'] else 'Jain friendly nahi'}."
            )
    return " ".join(parts), " ".join(hisse)


def _line(card, hindi=False):
    dish, place = card["dish"], card["restaurant"]
    eta = (card.get("eta") or {}).get("total_minutes")
    late = f", about {eta} minutes" if eta is not None else ""
    if hindi:
        return (
            f"{dish['name']} ({place['name']}): ₹{dish['price']}, "
            f"{_spice(dish['spice_level'], True)}, rating {dish['rating']:g}{late}."
        )
    return (
        f"{dish['name']} from {place['name']}: ₹{dish['price']}, {_spice(dish['spice_level'])}, "
        f"rated {dish['rating']:g}{late}."
    )


_WILL_IT = re.compile(
    r"\b(?:if|when|agar|jab) (?:i|main|mein) (?:say|said|type|reply|tell you|click|bolu|bolun|bola|"
    r"boloon|kahu|kahun)\b.*\b(?:yes|ok|okay|haan|confirm)\b"
    r"|\b(?:will|would|does) (?:it|this|that|my order)(?: (?:be|get|just|automatically))* "
    r"(?:ordered|order|placed|place|charged|go through)\b"
    r"|\b(?:ordered|placed|charged) (?:automatically|straight ?away|right away|immediately|on its "
    r"own|by itself)\b"
)
_MORE_FROM = re.compile(
    r"\b(?:this|that|same|is|us) (?:restaurant|place|jagah|kitchen)\b.*\b(?:kya"
    r"|aur kya|what else)\b"
    r".*\b(?:milta|milega|hai|banta|have)\b|"
    r"\b(?:what|anything|kya)\b.*\b(?:this|that|the same|the|same|is|us) (?:restaurant|place|jagah|"
    r"kitchen)\b.*\b(?:make|makes|have|has|serve|serves|sell|sells|offer|do|does|milta|banata)\b"
    r"|\b(?:what else|anything else|aur kya)\b.*\b(?:they|there|wahan|from (?:there"
    r"|them|this|that))"
    r"\b"
)
_KNOWN_LIMIT = re.compile(
    r"\b(?:remember|still know|you know|noted|aware|yaad|pata hai|keeping|forget|forgot)\b"
)


CONTACT = ("cross-contact or how a kitchen works",)


def about_ordering(text):
    """ "If I say yes, is it ordered straight away?" """
    return bool(_WILL_IT.search(text) and _ASKS.search(text))


def more_from(text):
    return bool(_MORE_FROM.search(text))


def recalls_limit(m):
    """ "You remember I'm allergic to peanuts, right?" """
    return bool(
        m.allergens
        and _KNOWN_LIMIT.search(m.text)
        and _MINE.search(m.text)
        and set(m.words) & (MEDICAL | AVOIDANCE)
    )

"""Read one message without a model: what is said, what it refers to and what it asks for.

The strict parser in `language.py` still owns every limit. This module cleans up the text it
gets, then explains the messages that parser can only turn into a failed search or a question.
Nothing here calls a tool or changes a cart.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache

from ..allergens import CLARIFY, SYNONYMS, label
from ..models import CITIES
from .language import BUDGET, EXCLUSION, INDEX, VOCAB, WORDS
from .mentions import HARMLESS
from .phrases import MIN_PRICE, plain
from .privacy import ORDER_NUMBER, seen, sendable_words
from .times import without_times
from .words import (
    ALLOWANCE,
    ANY_DRINK,
    AVOIDANCE,
    BOUNDS,
    DRINKS,
    FOOD,
    GLUE,
    HINDI,
    KNOWN,
    MEANINGS,
    MODIFIERS,
    NUMBERS,
    OFF_TOPIC,
    ORDINALS,
    REAL_WORDS,
    REFUSALS,
    ROMAN,
    THIRST,
    TOPICS,
    TRANSLATE,
    YES,
)

WORD = re.compile(r"[\w\u0900-\u097f]+")
DIETS = frozenset({"veg", "vegetarian", "nonveg", "jain", "eggetarian", "vegan", "halal", "kosher"})
_TOPIC_WORDS = frozenset().union(*TOPICS.values())
_RECOGNISED = (
    KNOWN | FOOD | DRINKS | THIRST | VOCAB | MODIFIERS | OFF_TOPIC | _TOPIC_WORDS | AVOIDANCE
    | ALLOWANCE | DIETS | set(INDEX) | set(WORDS) | set(ORDINALS) | set(NUMBERS)
    | set(TRANSLATE.values())
    | {city.casefold() for city in CITIES}
    | {"middle", "number", "option", "hundred", "sau", "limit", "message", "track", "status",
       "usual", "regular", "place", "review", "preview", "nutrition", "healthy", "healthiest",
       "minprice"}
)
# Spelling repair may never produce an allergen, a diet or a way to approve something. Filler words
# are no target either: they add nothing, and a correct word would be changed for no gain.
_REPAIRABLE = sorted(
    w for w in KNOWN - GLUE - MEANINGS["thanks"] | FOOD | set(INDEX)
    | {"suggest", "restaurant", "options", "beverage", "beverages", "thirsty"}
    if len(w) > 2 and w not in YES and not label(w)
)
# A customer's own words that ask for a cart change. Describing a situation is not one of them.
_REQUESTS = (
    MEANINGS["pick"] | MEANINGS["swap"] | MEANINGS["remove"] | MEANINGS["more"]
    | MEANINGS["less"] | MEANINGS["double"] | MEANINGS["half"] | MEANINGS["suggest"]
    | {"make", "go", "order", "bring", "send", "need", "do", "karo", "kar", "kardo", "bhejo",
       "please", "pls", "plz", "increase", "bump", "raise", "update", "set"}
)
_COMPANY = frozenset(
    "person persons people guest guests friend friends colleague colleagues cousin cousins kid "
    "kids coming joining joined arriving log banda bande mehmaan mehman dost aadmi".split()
)
_ANSWER = frozenset("the one ones option number wala wali wale please pls plz just only".split())
_LONG_DIETS = ("vegetarian", "eggetarian")
_GUARDED = REFUSALS | BOUNDS | DIETS | {w for w in SYNONYMS if " " not in w}
_SUPPOSED = re.compile(
    r"\b(?:told|wonder\w*|remind|later|might|maybe|perhaps|shayad|thinking|"
    r"too (?:many|much)|zyada hai|(?:was|were) (?:going|about)|"
    r"if (?:it|i|we|you|that|there|they)|cannot|can't|cant|"
    r"(?:i|we|they|he|she|that) would(?! (?:like|love)))\b"
    # "Main office se nikal gaya" is about somebody leaving. "Isko nikal do" is an instruction.
    r"|\bnikal (?:hi |bhi |to |toh )?(?:ga[eiy]\w*|rah\w+|chuk\w+|aay?\w*|pad\w*|jaa?\w*|jaun\w*)\b"
)
# "They removed us", "it is empty outside", "road khali hai", "usne sofa hataya": news in the words
# of an order. Somebody did it, or something is. "I want it removed" and "empty it" ask for it.
_REPORTED = re.compile(
    r"\b(?:i|we|he|she|they|you|who|someone|somebody|everyone|everybody|nobody|people|and)"
    r"(?: (?:have|has|had|just|already|all|also|even|then|finally|accidentally|almost|never))* "
    r"(?:removed|deleted|dropped|cleared|emptied|skipped|scrapped|scratched|discarded|added|"
    r"doubled|halved|reduced|took|taken|threw|thrown|got rid)\b"
    r"|\b(?:is|are|was|were|be|been|looks?|looked|feels?|felt|seems?|seemed|so|very|got|gets)"
    r"(?: (?:so|very|really|quite|totally|completely|all|almost|half|not|now))* (?:empty|clear)\b"
    r"|'s (?:so |all |quite )?(?:empty|clear)\b"
    r"|\bkhali (?:hai|hain|tha|thi|the|ho ga\w+|pad\w+|lag\w+|rah\w+)\b"
    r"|\b(?:hata|nikal|nikaal) (?:di(?:ya|ye)?|li(?:ya|ye)?)\b(?! ja)|\bhat (?:ga\w+|chuk\w+)\b"
)
_DENIED = re.compile(  # "Never said I wanted another one"
    r"\b(?:never|did(?: not|n't)|dont|don't|do not) (?:remember )?"
    r"(?:said|say|asked|ask|told|wanted|meant|mean|ordered|recall|kaha|bola)\b"
    r"|\b(?:maine|humne) (?:kab|nahi)\b|\bnahi (?:kaha|bola|maanga|manga)\b"
)
_REFUSAL = re.compile(
    r"^(?:no|nope|nahi|nahin)\b(?! (?:gluten|egg|dairy|spice))"
    r"|\b(?:chahiye|karna|karo) (?:nahi|mat)\b|\bmat (?:karo|karna)\b"
    r"|\b(?:not|dont|don't|never|mat|nahi|nahin)\b(?: \w+){0,2} "
    r"(?:add|put|order|take|remove|change|daal\w*|dalo|chahiye|karna|karo|kar)\b"
)
_PEOPLE = frozenset(
    "we us hum they there people person persons log guests friends family everyone".split()
)
_STRICT = re.compile(r"\b(allerg\w*|intoleran\w*|without|avoid\w*|exclud\w*|free|bina)\b")
_VERBS = frozenset(
    "kar jod add hata nikal badal daal dikha show de rakh set bhej pack swap replace remove bata "
    "band khali kam".split()
)
_NOT_COUNT = (
    MEANINGS["cheap"] | MEANINGS["spicy"] | MEANINGS["mild"] | MEANINGS["sweet"]
    | MEANINGS["praise"] | MEANINGS["fast"] | MEANINGS["light"]
    | frozenset("this that the other another which any last middle next each every first".split())
    | set(INDEX) | set(ORDINALS)
)


_FOODS = {w for w in FOOD if not label(w)}
_FOODS = "|".join(sorted(  # "Rolls" is "roll" and "s". Reading it in two ways makes a list hang.
    (w for w in _FOODS if w[:-1] not in _FOODS or w[-1] != "s"), key=len, reverse=True
))
_FOODS = rf"(?:{_FOODS})s?(?: (?:{_FOODS})s?)*"
# "Anything but paneer" names what not to show. "Why not paneer?" and "not spicy" do not.
_UNWANTED = re.compile(
    rf"(?<!why )(?<!you )\b(?:dont|not|never|cannot|hate|dislike|except|anything but|"
    r"everything but|but not|"
    r"other than|besides|apart from|(?:tired|bored|sick) of|fed up (?:of|with)|had enough|"
    r"instead of|rather than)"
    r"(?: (?:of|really|want|wanna|like|love|feel|in|the|mood|for|craving|eat|eating|have|to|"
    rf"any|some|a|more|today|again))* ({_FOODS})\b"
    rf"(?:(?:\s*,\s*| )(?:or|and|aur|ya) ({_FOODS})\b(?! ))?"
    rf"|\b({_FOODS}) (?:nahi|nahin|mat|ke alawa|ke siva|ke sivay|chhod ke|chhodkar)\b"
)

_THIRST_HINDI = {w for w in THIRST if w[0] == "p"}
_SIPPED = "|".join(sorted(DRINKS | THIRST, key=len, reverse=True))
# "I don't drink", "no coffee" and "chai nahi" ask for nothing to drink.
_NO_DRINK = re.compile(
    r"\b(?:no|not|dont|never|cannot|without|bina|avoid|hate)"
    r"(?: (?:a|an|any|the|some|want|need|like|really|to|have|more))*"
    rf"(?: (?:{_SIPPED}))+\b"
    rf"|\b(?:{_SIPPED})(?: ke)? (?:nahi|nahin|mat|mana|bina|alawa|siva)\b"
)
# Tea here is the time of day or what the food goes with, not the thing to find.
_WITH_TEA = re.compile(
    r"\b(?:tea|chai)[ -]?time\b|\bteatime\b|\b(?:tea|chai|coffee) ke saa?th\b"
    r"|\bwith (?:my |the |some |a )?(?:evening |morning )?(?:cup of )?(?:tea|chai|coffee)\b"
)
_FULL_MEAL = re.compile(
    r"\b(?:full|proper|complete|whole|poora|pura) (?:meals?|khana|khaana|food)\b"
    r"|\b(?:bhar ?pet|pet ?bhar(?: ke| kar)?)\b(?: (?:khana|khaana|food))?"
    r"|\b(?:very|really|super|so) hungry\b|\bstarving\b|\bfamished\b"
    r"|\b(?:bahut|bohot|zor ki|zoron ki) (?:zyada )?bhoo?kh?\b"
)
# "Coffee cake" is a cake and "pani puri" a snack.
_MADE_WITH = frozenset(
    "cake cakes brownie brownies custard kulfi icecream ice cream cookie cookies puri poori halwa "
    "waffle waffles pancake pancakes pudding toast chestnut पूरी".split()
)


def _drinks(text, words, unwanted, has):
    """What to look for on the menus when a message asks for a drink. Empty when it does not."""
    refused = {w for match in _NO_DRINK.finditer(text) for w in WORD.findall(match[0])} | unwanted
    asked = [
        w for i, w in enumerate(words)
        if w in DRINKS | THIRST and w not in refused and not set(words[i + 1:i + 2]) & _MADE_WITH
    ]
    if not asked or "soup" in words and not set(asked) & DRINKS:  # Soup is drunk too, in Hindi.
        return ()
    names = [w.rstrip("s") if w != "chaas" else w for w in asked if w in DRINKS]
    names = [{"milkshake": "shake", "pani": "water"}.get(w, w) for w in names]
    warm = "hot" in has or bool({"warm", "garam"} & set(words))
    served = "cold" if "cool" in has or "cold" in words else "hot" if warm else ""
    return tuple(dict.fromkeys((*names, *ANY_DRINK[served])))[:4]


def is_drink(name):
    """Whether a dish on a menu is something to drink, by its name."""
    words = WORD.findall(name.casefold())
    return any(
        w in DRINKS and not set(words[i + 1:]) & (FOOD - DRINKS - {"combo"})
        for i, w in enumerate(words)
    )


@lru_cache(maxsize=2048)
def repair(word):
    """The one ordinary word this is a likely misspelling of, or the word itself."""
    if len(word) < 3 or not word.isalpha() or word in _RECOGNISED | REAL_WORDS:
        return word
    if label(word) or word in CLARIFY:
        return word
    squeezed = re.sub(r"(.)\1+$", r"\1", word)
    if squeezed in REFUSALS or len(squeezed) > 3 and squeezed in KNOWN - YES:
        return squeezed  # "nooo"
    if len(diets := near_to(word, _LONG_DIETS)) == 1:
        return diets[0]  # "vegeterian". It only ever tightens.
    best = _likely(word)
    if best == word:
        return word
    if best in REFUSALS | BOUNDS:
        # "nost" may be "not" or "most", and "moat" is not "mat", so they stay as typed.
        short = best in REFUSALS and len(best) < 4
        return word if short or near_to(word, _RECOGNISED - {best}) else best
    # "milkd" must not become "mild", nor "dalal" "daal".
    return word if near_to(word, _GUARDED) else best


def recognised(word):
    """Whether this word, exactly as given, means something here."""
    return len(word) < 2 or word in _RECOGNISED or word.isdecimal() or bool(label(word))


def near_to(word, group):
    """The words of a group one slip away, including two swapped letters."""
    return [
        w for w in group if w != word and abs(len(w) - len(word)) <= 2
        and (_slip(word, w) or len(w) > 2 and sorted(w) == sorted(word) and w[0] == word[0])
    ]


def _likely(word):
    near = [w for w in _REPAIRABLE if w[0] == word[0] and abs(len(w) - len(word)) <= 2]
    swapped = [w for w in near if len(word) > 4 and sorted(w) == sorted(word)]
    if len(swapped) == 1:
        return swapped[0]  # "frist"
    best = get_close_matches(word, near, n=1, cutoff=0.84)
    # "saving" is close to "starving" but says something else. Only a single slip is repaired.
    return best[0] if best and _slip(word, best[0]) else word


def _slip(word, other):
    """One letter missing, added or changed, or two in a long word."""
    row = list(range(len(other) + 1))
    for i, a in enumerate(word, 1):
        above, row = row, [i]
        for j, b in enumerate(other, 1):
            row.append(min(above[j] + 1, row[-1] + 1, above[j - 1] + (a != b)))
    return row[-1] <= (2 if len(word) > 9 else 1)


def tidy(raw, mend=True):
    """The same request in the spelling the strict parser knows. Limits are never loosened."""
    text = seen(raw)
    if number := ORDER_NUMBER.search(text):  # Only the words around an order number are tidied.
        around = (tidy(text[:number.start()], mend), tidy(text[number.end():], mend))
        return f"{around[0]} {number[0]} {around[1]}".strip()
    text = plain(text)
    text = re.sub(r"\bcan'?t\b|\bcan ?not\b", "cannot", text)
    text = re.sub(r"\bwon'?t\b", "not", text)
    text = re.sub(r"\bsecond thoughts?\b", "mind", text)
    text = re.sub(r"\b(?:good|shubh) (?:morning|afternoon|evening|day)\b", "hello", text)
    text = re.sub(r"\b(?:do|does|did|is|are|was|has|have|would|should|could)n'?t\b", "dont", text)
    text = re.sub(r"\b(\w+)'(?:s|m|d|ll|ve|re)\b", r"\1", text)
    text = re.sub(r"\bhalf an? hour\b|\baadh[ae] ghant[ae]\b", "30 minutes", text)
    text = re.sub(r"\b(?:an|one|1|ek) (?:hour|ghant[ae])\b", "60 minutes", text)
    text = re.sub(
        r"\b(?:(\w+) )?(?:hundred|sau)\b(?! and)",
        lambda m: str((WORDS | NUMBERS)[m[1]] * 100) if m[1] in WORDS | NUMBERS
        else f"{m[1] or ''} 100".strip(),
        text,
    )
    strict = bool(_STRICT.search(text))

    def spell(match):
        word = ROMAN.get(match[0], match[0])
        return repair(word) if mend and not strict else word

    text = WORD.sub(spell, text)
    text = re.sub(r"(?<!\w)#\s?(\d)\b", r"option \1", text)
    text = re.sub(  # "Order dene se pehle" means before. Only "pehle wala" is the first one.
        r"\bpa?e?hle\b(?! (?:waa?l[aei]|number|no\b|option|one\b|dish\b))|(?<=\bse )pa?e?hle\b",
        "before", text,
    )
    text = re.sub(r"\bpa?e?hle(?= (?:waa?l[aei]|number|option)\b)", "pehla", text)
    text = _RAISED.sub(lambda m: f"make it {next(filter(None, m.groups()))}", text)
    # "2 number wala" names an option. It never asks for two.
    text = re.sub(
        r"\b(\w+) (?:number|no\.?) (?=(?:waa?l[aei]|ko|one|option|dish)\b)",
        lambda m: f"option {_which(m[1])} " if _which(m[1]) else m[0],
        text,
    )
    # "No wait" and "no, the second" are corrections. "No onion" and "no dairy" stay exclusions.
    text = re.sub(
        r"\bno\b[\s,.!-]+(?=([\w\u0900-\u097f]+))",
        lambda m: "not " if m[1] in _ORDINARY else m[0],
        text,
    )
    # Only "about 200" is a vague amount. "Tell me about the first one" is not.
    return re.sub(r"\babout\b(?!\s*(?:₹|rs\.?)?\s*\d)", " describe ", text)


_AMOUNT_WORD = "|".join(sorted({*WORDS, *NUMBERS} - {"do", "one", "ek"}, key=len, reverse=True))
_RAISED = re.compile(  # "Increase from two to four", "plates badha ke 6 kar dijiye"
    r"\b(?:increase|raise|bump|reduce|lower|change|take|bring|move)(?: \w+){0,3}? from \w+ to "
    rf"(\d{{1,2}}|{_AMOUNT_WORD})\b"
    r"|\b(?:(?:isko|ise|iski|plates?|matra|quantity|ginti) )+(?:badha|badhakar|ghata|ghatakar)"
    rf"(?: (?:ke|kar|kar ke))? (\d{{1,2}}|{_AMOUNT_WORD})(?: plates?)? "
    r"(?:kar (?:do|dijiye|dena|dein|de)|kardo|karo)\b"
)


def _which(word):
    """The option a number word names. "Do number wala" is the second one."""
    if word.isdecimal():
        return int(word) if len(word) < 3 else None
    return (WORDS | NUMBERS | {"ek": 1, "do": 2}).get(word)


_ORDINARY = (KNOWN | set(INDEX) | set(ORDINALS)) - FOOD - MEANINGS["eat"]


@dataclass
class Message:
    raw: str
    text: str  # Tidied, for the strict parser.
    words: list
    has: frozenset
    kinds: list
    index: int | None = None  # An option number. -1 means the last one, 0 the middle one.
    indexes: int = 0
    count: int | None = None
    stray: bool = False  # A number too large for a count, with nothing to say what it is.
    slips: tuple = ()  # Unknown words one slip away from a refusal, a bound or a diet.
    timed: bool = False  # A clock time was named. It was taken out and never counts dishes.
    diet_doubt: bool = False  # A diet was named, but not one clear diet that menus record.
    exact_count: bool = False  # "to three", "only one": a target, not a change.
    allergens: tuple = ()
    unwanted: frozenset = frozenset()  # Foods named only to say no to them.
    dish: str = ""
    drinks: tuple = ()  # What to search for when something to drink is wanted.
    full: bool = False  # A full meal rather than a snack.
    unknown: tuple = ()
    question: bool = False
    asking: bool = False  # Wants an answer, so it may never change a cart.
    hindi: bool = False
    negative: bool = False

    def any(self, *names):
        return any(name in self.has for name in names)

    def said(self, *words):
        return any(word in self.words for word in words)

    @property
    def sendable(self):
        """Public words for Cloudflare, or None when this message must stay here."""
        limited = self.allergens or any(w in CLARIFY for w in self.words)
        if self.full or set(self.words) & DIETS or limited and set(self.words) & AVOIDANCE:
            return None
        typed = frozenset(WORD.findall(tidy(self.raw, mend=False)))
        return sendable_words(self.raw, self.text, self.kinds, typed)


def _numbers(words, text):
    """(count, exact) from digits and number words, ignoring prices, minutes and pronouns."""
    found = []
    for i, word in enumerate(words):
        before = words[i - 1] if i else ""
        after = words[i + 1] if i + 1 < len(words) else ""
        value = int(word) if word.isdecimal() else (WORDS | NUMBERS).get(word)
        if value is None or before in {"option", "number"}:
            continue
        if word == "one" and before in _NOT_COUNT:
            continue
        # Hindi "do" is two only where a count belongs. Elsewhere it is a verb in both languages.
        if word == "do" and not (
            (not i or before in {"sirf", "bas", "only", "just", "mujhe", "haan"})
            and after in {"", "kar", "karo", "chahiye", "aur", "plate", "plates", "de", "dena"}
        ):
            continue
        found.append((value, before in {"to", "only", "just", "need", "want", "sirf", "bas"}))
    values = {value for value, _ in found}
    if len(values) != 1 or not 1 <= found[0][0] <= 99:
        return None, False
    return found[0][0], any(exact for _, exact in found)


_STRAY = re.compile(
    r"(?<![\d.])(?:[3-9]\d|\d{3,})(?!\d|\s*\.\s*\d|"
    r"\s*(?:units?|plates?|portions?|servings?|people|persons?|log|logo|logon|guests?|kids|"
    r"students?|members?|friends?|bande|mehmaan|km|kms|kilometers?|calories|cals?|kcal|grams?|gms?|"
    r"kg|percent|years?|saal|days?|din|marks?|runs?|rows?|seats?|times|degrees?|baje|hours?)\b)"
)
_NEGATED_DIET = re.compile(
    r"\b(?:no|not|dont|never|cannot)(?: (?:a|an|really|pure|strictly|eat|want|like))* "
    r"(?:veg|vegetarian|eggetarian|jain)\b|\b(?:veg|vegetarian|jain) (?:nahi|nahin|mat)\b"
)


# Each family keeps its own rules on these days, so the customer names the diet.
_FAST = re.compile(
    r"\b(?:vrat|vrath|upvas|upwas|upvaas|navratri|navratra|navaratri|ekadashi|"
    r"(?:shravan|sawan|saavan) (?:ka mahina|ke somvar|somvar|month|mein|chal)|paryushan|"
    r"satvik|sattvik|sattvic|satvic)\b|\b(?:am|are|is|i'm|im|we're|while|been) fasting\b"
    r"|\banimal products?\b"
)


_ANIMALS = r"(?:chicken|fish|mutton|seafood|prawns?|beef|pork|lamb)"
_MEATY = re.compile(
    rf"\b(?:meats?|flesh|maas|maans|gosht|nonveg)\b|\b{_ANIMALS}\b.*\b(?!egg){_ANIMALS}\b"
)
_FLESH = re.compile(r"\b(?:meats?|flesh|maas|maans|gosht|nonveg)\b")
_MEAT_WANTED = MEANINGS["suggest"] | MEANINGS["pick"] | MEANINGS["hunger"] | frozenset(
    "eat like love prefer craving chahiye pasand khana khilao some more extra best good".split()
)
_NO_MEAT = MEANINGS["negative"] | frozenset(
    "band mana parhez chhod chod chhoda skip skipping avoid avoiding quit stopped off without "
    "given gave giving left leave limited alag door bachna paap sin against".split()
)
_MEAT_FINE = re.compile(
    r"\b(?:mind|problems?|issues?|dikkat|restrictions?|limits?|only|just|enough|bad|wrong|forget|"
    r"today|tonight|biryani|curry|tikka|or|ya)\b"
)


def _diet_doubt(text, words, unknown):
    """Turned down, contradicted, misspelled or not on any menu: "pescatarian", "veg or nonveg"."""
    text = re.sub(r"\bnon[ -]veg(?:etarian)?\b", "nonveg", text)
    named = set(WORD.findall(text)) & DIETS
    if named <= {"nonveg"} and _MEATY.search(text) and not _MEAT_FINE.search(text) and (
        set(words) & _NO_MEAT
        or _FLESH.search(text) and not set(words) & _MEAT_WANTED and set(unknown) - HARMLESS
    ):
        return True  # Meat is turned down in words nobody listed. Never carry on as if it were not.
    return bool(
        _NEGATED_DIET.search(text) or "nonveg" in named and len(named) > 1
        or not named and _FAST.search(text)
        or re.search(r"\b(?:on|follow|following) (?:a |an |my )?(?:\w+ )?diet\b|\bplant[ -]based\b",
                     text)
        or any(
            w.endswith("tarian") or len(w) > 3 and w not in REAL_WORDS and near_to(w, DIETS)
            for w in unknown
        )
    )


_ASIDE = re.compile(r"[ ,]*\b(?:btw|by the way|fyi|waise)\b(?:[ ,]*(?=\S)|(?=\W*$))")


def message(raw):
    tidied = tidy(raw)
    # "By the way" says nothing by itself, and must not hide the budget or limit beside it.
    text, timed = without_times(" ".join(_ASIDE.sub(" ", tidied).split()) or tidied)
    said, full = _FULL_MEAL.subn("meal", MIN_PRICE.sub(" ", text))
    if not set(WORD.findall(said)) & (FOOD - DRINKS):  # "Samosa with chai" names both.
        said = _WITH_TEA.sub("snack", said)
    uncounted = BUDGET.sub(" ", re.sub(r"\d+\s*(?:mins?|minutes?)\b", " ", said))
    words = [TRANSLATE.get(w, w) for w in WORD.findall(said)]
    counted = [TRANSLATE.get(w, w) for w in WORD.findall(uncounted)]
    ordinals = [(INDEX | ORDINALS)[w] for w in words if w in INDEX or w in ORDINALS]
    option = re.search(r"\b(?:option|number)\s*(\w+)", text)
    if option:
        value = int(option[1]) if option[1].isdecimal() else (WORDS | NUMBERS).get(option[1])
        ordinals = [value] if value else ordinals
    if not ordinals and "middle" in words:
        ordinals = [0]
    if not ordinals and re.search(r"\blast (?:one|option|wal[aie])\b|\baakhri wal[aie]\b", text):
        ordinals = [-1]
    count, exact = _numbers(counted, uncounted)
    # "No dairy" is a limit. Its "no" says nothing about the rest, such as "something spicy".
    limited = Counter(w for match in EXCLUSION.finditer(text) for w in WORD.findall(match[0]))
    refused_food = frozenset(
        w for match in _UNWANTED.finditer(said) for part in match.groups() if part
        for w in part.split()
    )
    found, kinds, parts, unknown, talk = [], [], [], [], []
    for i, word in enumerate(words):
        limit = limited[word] > 0
        limited[word] -= limit
        beside = {words[i - 1] if i else "", words[i + 1] if i + 1 < len(words) else ""}
        if token := label(word):
            found.append(token)
        if word in INDEX or word in ORDINALS or word in {"middle"}:
            kinds.append(("option", "option"))
        elif word.isdecimal() or word in NUMBERS or word in WORDS and word not in {"do", "one"}:
            kinds.append((word, "number"))
        elif word in FOOD or label(word) or word in MODIFIERS and beside & FOOD:
            kinds.append((word, "dish"))
            if not limit and word not in refused_food:
                parts.append(word)
            continue
        elif word in _RECOGNISED or len(word) < 2:
            kinds.append((word, "word"))
        else:
            kinds.append((word, "other"))
            unknown.append(word)
            parts.append(word)
        if not limit:
            talk.append(word)
    # A word used in the name of a dish ("fried rice") states no preference of its own.
    has = frozenset(n for n, group in MEANINGS.items() if any(w in group for w in talk))
    starts = words[0] if words else ""
    opening = [w for w in words if w not in {"and", "so", "but", "ok", "okay", "hmm", "well"}][:2]
    first = opening[0] if opening else ""
    asking = first in {
        "what", "whats", "which", "who", "when", "where", "why", "how", "is", "are", "does", "kya",
        "kaun", "kab", "kaise", "should", "shall",
    } or first in {"do", "did"} and opening[1:] and opening[1] in {"you", "i", "we"}
    return Message(
        raw=raw, text=text, words=words, has=has, kinds=kinds, timed=timed,
        index=ordinals[0] if len(set(ordinals)) == 1 else ordinals[-1] if ordinals else None,
        indexes=len(set(ordinals)), count=count, exact_count=exact,
        unwanted=refused_food, full=bool(full),
        drinks=_drinks(said, words, refused_food, has),
        stray=bool(_STRAY.search(uncounted)),
        slips=tuple(w for w in unknown if w not in REAL_WORDS and near_to(w, REFUSALS)),
        diet_doubt=_diet_doubt(text, words, unknown),
        allergens=tuple(dict.fromkeys(found)), dish=" ".join(parts), unknown=tuple(unknown),
        question="?" in raw or starts in MEANINGS["question"] or bool(
            set(words) & {"kya", "kaun", "kaunsa", "kab", "kaise", "kahan"}
        ),
        asking=asking,
        hindi=any(w in HINDI or w in _THIRST_HINDI for w in words) or bool(
            re.search(r"[\u0900-\u097f]", raw)
        ),
        negative="negative" in has,
    )


@dataclass(frozen=True)
class Wish:
    """A search in fixed terms. Every field is validated and used by host code only."""

    cuisine: str = ""
    min_spice: int | None = None
    max_spice: int | None = None
    meal: str = ""  # A meal period, "brunch", "full" for a full meal, or "now".
    order: str = "fit"  # fit, price, eta or rating
    others: bool = False  # Leave out what is already on screen.
    cheaper: bool = False
    untracked: bool = False  # Asked for a taste or mood the menus do not record.
    served: bool = False  # Asked for something hot or cold, which menus do not record either.
    unverified: str = ""  # The word for it, when it could be taken as a fact about the food.
    inferred: bool = False  # The cuisine was the model's idea, not the customer's words.
    open: bool = False  # No preference at all, so a question goes with the suggestions.


OPEN = Wish(meal="now", open=True)


@dataclass(frozen=True)
class Reading:
    kind: str
    sure: bool = False
    detail: str = ""
    count: int | None = None
    wish: Wish = field(default_factory=Wish)


@dataclass(frozen=True)
class Scene:
    """What is on screen. Counts and yes/no facts only."""

    cards: int = 0
    lines: int = 0
    review: bool = False
    active_order: bool = False
    allergens: tuple = ()


def wish(m, scene):
    """Food preferences in fixed terms, or None when the message states none."""
    taste = m.any("texture", "comfort", "cool", "weather", "feeling", "light")
    mild = m.any("mild") or m.any("spicy", "hot") and (
        m.negative or m.any("less", "light") or m.said("too")
    )
    # "It is so hot outside" is about the weather, not the food.
    spicy = not mild and (m.any("spicy") or m.any("hot") and not m.any("weather"))
    meal = next(
        (n for n in ("brunch", "breakfast", "lunch", "evening_snack", "dinner", "late_night")
         if m.any(n)), "",
    )
    if not meal and (m.full or m.any("now")):
        meal = "full" if m.full else "now"
    order = "price" if m.any("cheap", "costly") else "eta" if m.any("fast") else (
        "rating" if m.any("rated") else "fit"
    )
    others = bool(scene.cards) and (m.any("swap") or m.said("more", "else"))
    result = Wish(
        cuisine="dessert" if m.any("sweet") else "street food" if m.said(
            "chatpata", "chatpate", "tangy"
        ) else "",
        min_spice=4 if spicy else None,
        max_spice=(1 if m.any("mild") and not m.negative else 2) if mild else None,
        meal=meal,
        order=order,
        others=others,
        cheaper=bool(scene.cards) and m.any("costly") or m.said("cheaper"),
        untracked=taste,
        served=not m.any("weather") and (m.any("cool") or m.said("warm", "warming", "garam")),
        unverified=next((w for w in m.words if w in MEANINGS["light"]), ""),
    )
    return result if result != Wish() else None


def topic(m):
    """A question about the app itself. Never guesses: it needs a topic word and a question."""
    words = set(m.words)
    if words & TOPICS["closed"] and not words & FOOD:
        return "closed"
    if m.said("customer", "customers", "user", "users", "someone", "somebody") and m.said(
        "order", "orders", "cart", "account", "data"
    ):
        return "own_only"
    asked = m.question or m.said("explain", "tell", "about", "describe") or len(words) <= 2
    if not asked or m.index is not None:
        return ""
    for name, group in TOPICS.items():
        if words & group and not words & FOOD:
            return name
    if m.said("pay", "paying") and m.said("how", "kaise"):
        return "payment"
    if m.said("cancel") and not m.any("cart", "remove") and m.said("how", "can", "kaise"):
        return "cancel"
    known = MEANINGS["question"] | GLUE | {"you", "help", "work", "works", "app", "this", "use"}
    if words <= known and (words & {"you", "aap", "app", "help", "genie"}):
        return "about"
    return ""


def read(m, scene):
    """The best local explanation of a message, or None. `sure` readings need no second opinion."""
    only = m.has - {"question", "praise"}
    plain = not m.unknown and not m.dish
    asks_food = m.any("eat", "hunger", "suggest", "now") or bool(wish(m, scene))

    if scene.review and m.said("approve", "confirm") and not m.negative:
        return Reading("review_again", True)
    if scene.review and plain and m.index is None:
        if m.negative or m.any("hesitate", "leave"):
            return Reading("stay", True)
        if set(m.words) & YES or m.any("praise", "done", "place"):
            return Reading("review_again", True)
    if plain and only and only <= {"greet", "thanks", "hesitate"} and not m.negative:
        if m.any("greet") and not m.any("hesitate"):
            return Reading("talk", True, "hello")
        if m.any("thanks") and not m.any("hesitate"):
            return Reading("talk", True, "thanks")
    if name := topic(m):
        return Reading("talk", True, name)
    if set(m.words) & OFF_TOPIC and not set(m.words) & FOOD:
        if hungry(m) and not m.asking:  # "Something to eat during a movie"
            return Reading("suggest", False, wish=wish(m, scene) or OPEN)
        # "Something for the movie" may be about food. "Tell me the score" is not.
        return Reading("talk", not m.any("suggest"), "off_topic")
    if m.any("weather") and m.asking and not m.any("eat", "hunger", "suggest", "pick"):
        return Reading("talk", True, "off_topic")
    if re.search(r"\d+\s*(?:times|plus|minus|divided|x|\*|\+|/)\s*\d+", m.text):
        return Reading("talk", True, "off_topic")
    if m.allergens and set(m.words) & ALLOWANCE and not set(m.words) & AVOIDANCE:
        if set(m.allergens) & set(scene.allergens):
            return Reading("talk", True, "allergen_stays")
    if m.said("limit", "limits", "budget", "rule", "rules", "restriction", "restrictions") and (
        m.negative or m.said("ignore", "forget", "anyway", "matter")
    ):
        return Reading("talk", True, "limit_stays")
    if m.said("healthiest", "healthier", "nutrition", "nutritious", "calorie", "calories"):
        return Reading("talk", True, "nutrition")
    if set(m.words) & (YES | {"approve"}) and m.said("all", "everything", "always", "every"):
        return Reading("talk", True, "no_blanket_approval")

    # Orders already placed, then the cart, then what is on screen, then new searches.
    arrival = m.any("when") and not m.any("cart") and plain and m.index is None
    if arrival and not asks_food_only(m):
        if scene.active_order:
            return Reading("status", True)
        if scene.lines:
            return Reading("cart", True, "arrival")
    fed_up = m.negative or m.any("swap") or m.said("bored", "bore", "tired", "enough", "besides")
    if m.said("usual", "regular") and plain and not fed_up or (
        m.said("last", "before", "previous") and m.said("time", "had", "ordered", "same", "before")
        and plain and m.index is None
    ):
        return Reading("past", True, "usual" if m.said("usual", "regular") else "last")
    if m.said("budget") and m.any("left", "howmuch") or m.any("left") and m.any("howmuch"):
        return Reading("cart", True, "left")

    change = read_change(m, scene, plain)
    if change:
        return change

    if m.index is not None and scene.cards:
        found = wish(m, scene)
        if m.any("seller"):
            return Reading("menu", True)
        if found and (found.min_spice or found.max_spice or found.cheaper) and (
            found.others or m.question or m.negative
        ):
            return complaint(found)
        if m.any("remove") and scene.lines:
            return Reading("remove")  # "Remove the one I added first" never adds the first one.
        if m.negative or m.any("hesitate") or m.indexes > 1:
            return Reading("ask_add")
        if m.any("about") or m.asking or m.question and not m.any("pick"):
            return Reading("card", True)
        if found and found.others:
            return complaint(found)
        if len(m.unknown) > 1:
            return Reading("ask_add")  # Too much of it is not understood to act on.
        return Reading("add", True, count=m.count)
    if plain and m.any("leave") and m.any("cart") and not m.any("remove"):
        return Reading("stay", True)
    if not m.dish.strip() or plain:
        if scene.lines and (m.any("total", "howmuch", "cart") or m.said("got", "far")):
            return Reading("cart", True, "total")
    elif scene.lines and m.any("cart", "total") and m.any("question", "suggest"):
        return Reading("cart", False, "total")
    if plain and scene.lines and not m.negative and (
        settling(m) and not asks_food_only(m)
        or m.any("praise") and m.said("go", "ahead")
    ):
        return Reading("review", True)
    if scene.lines and m.any("leave", "hesitate") and m.any("this") and not m.any("cart"):
        return Reading("remove")
    if plain and (
        m.any("leave", "hesitate") or m.negative and not asks_food
        or m.negative and m.any("pick") and m.any("this") and not m.any("suggest", "swap")
    ):
        return Reading("stay")

    if m.said("cheapest", "sasta", "lowest") and m.question and scene.cards and m.said(
        "which", "kaun", "kaunsa"
    ):
        return Reading("cards_cheapest", True)
    found = wish(m, scene)
    if m.dish and not (m.unknown and set(m.dish.split()) <= set(m.unknown)):
        return Reading("search", not m.unknown, m.dish, wish=found or Wish())
    if m.unknown:
        # A name after "want", "any" or "from" may be a dish or a restaurant, so look it up.
        if len(m.unknown) <= 2 and not found and named(m):
            return Reading("search", False, m.dish)
        return Reading("suggest", False, wish=found or OPEN) if asks_food else None
    if found:
        exact = not found.untracked and not found.others
        return Reading("suggest", exact, wish=found)
    if asks_food or m.any("seller", "rated") or m.asking and m.said("have", "got"):
        return Reading("suggest", False, wish=OPEN)
    return None


def hungry(m):
    """Food is asked for in so many words. "Order me a cab" is not such a message."""
    return bool(set(m.words) & (MEANINGS["hunger"] | MEANINGS["eat"] - {
        "order", "cook", "cooking", "bite", "feast",
    }))


def lifted(m, avoided):
    """"Soy is fine for me now", said about something this customer avoids."""
    said = {label(TRANSLATE.get(w, w)) for w in WORD.findall(seen(m.raw))} & set(avoided)
    return bool(said) and not m.allergens and not set(m.words) & AVOIDANCE


def asks_food_only(m):
    """Words such as "delivery" also appear in plain searches: "fast delivery options"."""
    return m.any("suggest", "fast", "cheap") and not m.any("this")


def named(m):
    """Whether the unknown words stand where a dish or restaurant name would."""
    first = m.words.index(m.unknown[0])
    before = m.words[first - 1] if first else ""
    return len(m.words) <= 2 or before in MEANINGS["pick"] | MEANINGS["suggest"] | {
        "some", "any", "from", "eat", "order", "serve", "serves", "have", "got", "like",
    }


def complaint(found):
    """"The first is too spicy, what else?" asks for something different from what it names."""
    return Reading("suggest", False, wish=Wish(
        cuisine=found.cuisine, max_spice=2 if found.max_spice is not None else None,
        min_spice=found.min_spice, order=found.order, others=True, cheaper=found.cheaper,
        meal=found.meal,
    ))


def requested(m):
    """Whether the customer asked for something. "We are only one now" merely says something."""
    said = set(m.words) & _REQUESTS
    if set(m.words) & _COMPANY:  # "One more person is coming" is about people, not plates.
        said -= MEANINGS["more"] | MEANINGS["less"]
    return bool(said)


def bare(m):
    """Only an option or a number, such as "the second one". It answers the last question."""
    return all(kind in {"option", "number"} or word in _ANSWER for word, kind in m.kinds)


def supposed(m):
    """Talk about a change that might be, or was: reported, imagined, put off or regretted."""
    # A repair can turn "removed" into "remove", so what was typed is read as well.
    return bool(_SUPPOSED.search(m.text) or _DENIED.search(m.text)) or any(
        _REPORTED.search(text) for text in (m.text, seen(m.raw))
    )


def refused(m):
    """A plain no to a change: "don't add it", "nahi chahiye"."""
    return not m.asking and bool(_REFUSAL.search(m.text))


def taken_out(m):
    """"Take the dish out of my cart". The cart is where it is, not what to show."""
    return bool(re.search(
        r"\b(?:take|get) (?!me\b)(?:\w+ ){0,4}(?:out|off)\b(?! (?:for|to)\b)", m.text
    )) and not (m.asking or m.negative or m.unknown or supposed(m))


def settling(m):
    """Ready to check out. "Is this enough?" is a question, not a decision."""
    return m.any("done", "place") and not (m.asking and not m.said(
        "checkout", "pay", "place", "proceed", "order", "complete", "finalise", "finalize",
    ))


def read_change(m, scene, plain):
    """Cart changes. Only counts and references written by the customer are used."""
    if not scene.lines or m.asking or m.dish and not m.unknown and not m.any("remove", "swap"):
        return None
    if m.said("message", "request"):
        return Reading("stay", True)
    pointed = m.any("this", "cart") or m.index is None
    off = bool(re.search(r"\b(?:take|get|leave)\b.*\b(?:off|out|rid)\b", m.text))
    number = m.count is not None or m.any("double", "half")
    if m.any("swap") and not (number and m.index is None) or m.any("costly") and m.any("this"):
        if m.any("seller") and m.any("question"):
            return None
        return Reading("swap", not m.unknown)
    if (m.any("remove") or off) and pointed and not (m.count and not m.any("cart")):
        everything = m.any("cart") and m.said("empty", "clear", "khali", "all", "everything")
        return Reading("remove", plain and not m.negative and not m.any("leave", "hesitate"),
                       "all" if everything else "")
    if m.negative and m.any("this") and not number and m.index is None and (
        m.any("pick", "suggest", "more") and not m.any("spicy", "hot", "costly")
    ):
        return Reading("remove")
    # "Bump it up to four" is clear even when its verb is not a word we know.
    clear = plain or m.exact_count and m.any("this") and len(m.unknown) == 1
    if not clear or m.index is not None or m.any("cheap", "costly", "fast"):
        return None
    if number and set(m.words) & _PEOPLE and not requested(m):
        return Reading("ask", False, "quantity")
    if number:
        detail = "double" if m.any("double") else "half" if m.any("half") else "to"
        if detail == "to" and not m.exact_count:
            if m.any("less", "remove") or off:
                detail = "less"
            elif m.any("more"):
                detail = "more"
        return Reading("change", not m.negative, detail, m.count)
    another = m.said("another") and not m.any("eat", "swap", "seller")
    if another and not m.negative and not supposed(m):
        return Reading("change", True, "more", 1)
    return None

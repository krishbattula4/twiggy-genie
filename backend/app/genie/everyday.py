"""Ordinary requests about the order itself: changing a budget, taking "the cheapest one", or asking
for help. Only fixed words and the customer's own numbers are used. Nothing here finds food."""

import re

from .language import BUDGET, plain
from .phrases import romanised
from .words import FOOD, MEANINGS

# "Increase the budget to 500", "budget badha ke 500": filler between the word and the amount.
_FILLER = (
    r"(?:is|to|of|ko|now|at|ab|for|this|the|a|my|chat|should|be|up|kar|karo|ke|se|ka|badh\w*|badao)"
)
_BUDGET_TO = re.compile(
    rf"\b(?:budget|limit)\b(?:\s+{_FILLER})*\s+(?:₹|rs\.?)?\s*(\d{{2,6}})\b(?!\s*(?:min|%|\.\d))"
)
_ABOUT_BUDGET = re.compile(r"\b(?:budget|limit|spend|kharch\w*)\b")
_NO_BUDGET = re.compile(
    r"^(?:(?:ok|okay|please|pls|i|have|want|there|is|mera|meri)\s+)*"
    r"(?:(?:no|remove|clear|drop|delete|lift|cancel)\s+(?:(?:the|my|any|this|price|spending|upper)"
    r"\s+)*(?:budget|limit)|(?:budget|limit)\s+(?:hata\w*|nahi|nahin|mat\s+rakho))"
    r"(?:\s+(?:now|please|hai|do|please|anymore|any\s+more))*\W*$"
)
# "Budget is no issue", "price doesn't matter", "paise ki tension nahi"
_ANY_PRICE = re.compile(
    r"\b(?:price|money|budget|cost|paisa|paise|paison|rate)\b(?: (?:is|are|was|ki|ka|ke|to|koi|"
    r"wali|baat|bhi))* (?:not (?:a|an|any) |no |doesn'?t |does not |don'?t )?(?:issue|problem|bar|"
    r"object|constraint|matter|concern|tension|chinta|fikar|dikkat)s?\b"
    r"(?: (?:nahi|nahin|at all|hai|for me))*"
    r"|\bspend (?:whatever|as much as|any amount)\b|\bno (?:price|spending) (?:limit|bar)\b"
)
_ADDING = frozenset(
    "add daal daalo dal dalo daaldo jodo jod order take buy mangao mangwao lelo lena".split()
)
_WANTING = MEANINGS["pick"] | {"want", "need", "chahiye", "dedo", "dena", "le"}
_LOWEST = frozenset("cheapest lowest".split())
_SOONEST = frozenset("fastest quickest soonest".split())
_BEST = frozenset("best top highest".split())
_ADDRESS = re.compile(
    r"^(?:please |can i |i want to |i need to |mujhe )?"
    r"(?:change|update|set|edit|add|choose|mera|my)"
    r"(?: (?:my|the|a|an|new|delivery|mera))* address"
    r"(?: (?:badl\w*|change|add|karo|karna|kar|do|hai|please))*\W*$"
)
_ORDER_NOW = re.compile(
    r"^(?:please |ok(?:ay)? |now |chalo |ab )*(?:place |confirm |complete )?"
    r"(?:my |the |this |it |yeh )*"
    r"order(?: (?:it|this|now|please|place|confirm|final|pakka|kar|karo|"
    r"kardo|karna|krdo|do|de|dijiye|dedo|hai|abhi))*"
    r"(?:[ ,]*(?:pakka|final|confirm|please))?"
    r"\W*$"
)
_LIKED = re.compile(  # "Looks good, order it"
    r"^(?:(?:ok(?:ay)?|it|this|that|all|everything|yeh|sab|looks?|sounds?|seems?|is|s|so|very) )*"
    r"(?:good|great|fine|perfect|nice|ok|okay|theek|thik|sahi|ach?ch?h?a)(?: (?:hai|to me|now))?"
    r"[ ,.!-]+(?:(?:so|then|and|to|toh|ab|now|just|go ahead and|please|let s|let's) )*"
)
_REVIEW = re.compile(  # "Take me to the review". Reviews of a restaurant are something else.
    r"\b(?:see|show|open|bring|take|go to|check|pull|get|give|dikha\w*|the|my|to)"
    r"\b(?: \w+){0,3} (?:review|(?:final|order|bill) summary)\b|\breview (?:kar\w*"
    r"|dikha\w*|do|my|the|it|please)\b|^review\W*$"
)
_NEXT = re.compile(
    r"\bwhat(?:'s| is|s)? (?:next|now)\b|\bnext step\b|\bnow what\b"
    r"|\bwhat (?:do|should|shall) (?:i|we) do(?: next| now)?\W*$"
    r"|\bhow do (?:i|we) (?:proceed|go ahead|continue|finish)\b"
    r"|\b(?:ab|aage|iske baad)(?: aage)? kya(?: (?:karna|karu|karun|karoon|kare|karein|karna))?"
    r"(?: (?:hai|hoga|padega))?\W*$"
)
_PAY_NOW = re.compile(
    r"\b(?:take me to|go to|proceed to|move to|jump to|open|show) (?:the )?"
    r"(?:payment|checkout|billing)\b"
    r"|\b(?:payment|checkout|billing)(?: (?:pe|par|page|ki taraf))? "
    r"(?:le chalo|chalo|chalte|chalein|jao|jana|kar do|karo|kardo|karna|kar)\b"
)
_HELP = (
    ("diets", re.compile(
        r"\b(?:difference|differ|farak|fark|farq|antar|compare)\b"
        r"(?=.*\b(?:jain|veg|non ?veg|vegetarian|eggetarian)\b)"
        r"|\b(?:jain|veg|vegetarian|non ?veg|eggetarian)\b.*\b(?:difference|farak|fark|farq|antar|"
        r"kise kehte|kisko kehte|kya hota|kya hoti|hota kya|hoti kya|asal me(?:in)?|ka matlab)\b"
        r"|^\W*(?:do|can|are|why do|why don'?t) (?:jains?|vegetarians?)\b"
        r"|\bjain (?:food|khan[ae]|diet|thali)?(?: \w+){0,4} (?:kyun|kyon|kyu|why)\b"
        r"|\bwhat (?:does|do|is) (?:the )?(?:jain|veg|non ?veg|eggetarian)(?: \w+)? "
        r"(?:mean|stand for)\b"
        r"|\bmeaning of (?:jain|veg|non ?veg|eggetarian)\b"
        r"|\b(?:jain|veg|non ?veg|eggetarian)(?: \w+)? (?:ka matlab|matlab kya|kya hota)\b"
    )),
    ("human", re.compile(
        r"\b(?:human|agent|representative|customer (?:care|service|support)|support team|helpline"
        r"|complain\w*|complaint|shikayat)\b|\btalk to (?:someone|somebody|a person)\b"
    )),
    ("area", re.compile(
        r"\b(?:where|which (?:areas?|cities|city|places?)|kahan(?: kahan)?) (?:do|can|all do) ?"
        r"(?:you|u|aap)? ?deliver\b|\bdelivery areas?\b|\bdeliver to (?:me|my)\b"
        r"|\bkahan(?: kahan)? (?:deliver|delivery)\b"
    )),
    ("group", re.compile(
        r"\b(?:order|orders|ordering) (?:for|with) (?:my |some |the )?"
        r"(?:friends?|colleagues|team|office|roommates?|classmates)\b"
        r"|\bdosto\w* ke (?:saath|liye)\b"
    )),
    ("unhappy", re.compile(
        r"^(?:this|it|that|yeh|ye) (?:is|was|isn t|isnt)?\s*(?:very |so |really |not )?"
        r"(?:bad|terrible|awful|useless|horrible|bekar|bekaar|wrong|working|good)(?: hai)?\W*$"
    )),
)


def help_topic(m):
    """A help answer for a question no menu can answer, or an empty string."""
    if set(m.words) & FOOD or m.index is not None:
        return ""
    text = " ".join(re.sub(r"[^\w\s\u0900-\u097f]", " ", romanised(m.raw)).split())
    return next((name for name, pattern in _HELP if pattern.search(text)), "")


def changes_address(raw):
    return bool(_ADDRESS.search(" ".join(raw.casefold().split())))


def orders_now(m):
    """"Order kar do" with dishes in the cart: ready to see the review."""
    text = " ".join(romanised(m.raw).casefold().split())
    if not m.asking and (rest := _LIKED.sub("", text)) != text:
        return bool(_ORDER_NOW.search(rest))
    return bool(_ORDER_NOW.search(text)) and len(text.split()) > 1


def next_step(m):
    """"Looks good, what's next?" after filling the cart. The next step is the review."""
    text = " ".join(romanised(m.raw).casefold().replace("\u2019", "'").split())
    if _PAY_NOW.search(text) and not (m.asking or m.negative or m.any("hesitate")):
        return True
    return bool(_NEXT.search(text)) and not (m.dish or m.unknown or m.negative or m.allergens)


def tidy_budget(text):
    """"Budget to 500" becomes the form every other budget already has."""
    return _BUDGET_TO.sub(r"budget \1", text)


def _setting_aside(m):
    return m.negative or m.said("ignore", "forget", "anyway", "matter", "above", "over", "why")


def stated_budget(m):
    """The one amount this message names as the most to spend, in paise, or None."""
    found = list(BUDGET.finditer(plain(m.text)))
    if len(found) != 1 or _setting_aside(m) or re.search(
        r"\b(?:each|per|around|roughly|approx|about|every|minimum|atleast|at least)\b", m.text
    ):
        return None
    value = int(found[0][2] or found[0][3] or found[0][4])
    if not 1 <= value <= 100000:
        return None
    return value * 100 - int(found[0][1] in ("under", "below", "less than"))


def only_budget(m):
    """The whole message is about how much to spend."""
    return bool(_ABOUT_BUDGET.search(m.raw.casefold())) and not (
        m.dish or m.drinks or m.unknown or m.allergens or m.asking or m.index is not None
        or m.any("eat", "hunger", "suggest", "sweet", "spicy", "mild", "breakfast", "brunch",
                 "lunch", "evening_snack", "dinner", "left", "howmuch", "remove", "swap")
    )


_JUST_THE_PRICE = frozenset(
    "ok okay i im my we our need want it that this them these those ones one but only just keep "
    "make show me please hi hai ho chahiye chaiye ke ka ki andar tak bas mein me to toh is should "
    "be all have can spend budget limit price max maximum rupees rs sirf mera hona dikhao".split()
)


def narrows(m):
    """Only a price is added to what was just asked for: "under 250", "300 ke andar hi chahiye"."""
    return stated_budget(m) is not None and not (m.dish or m.asking or m.index is not None) and (
        set(re.findall(r"[^\W\d]+", BUDGET.sub(" ", plain(m.text)))) <= _JUST_THE_PRICE
    )


def no_budget(m):
    text = " ".join(m.raw.casefold().split())
    if _NO_BUDGET.search(text):
        return True
    said = _ANY_PRICE.search(text)
    free = said and re.search(r"\b(?:not?|nahi|nahin|doesn'?t|don'?t|whatever|any|much)\b", said[0])
    limited = re.search(r"\d|\b(?:but|lekin|par|except)\b", text)
    return bool(free) and not (limited or set(m.dish.split()) & FOOD)


def chosen(m, cards):
    """The option meant by "add the cheapest one", counted from 1. The options are on screen."""
    words = set(m.words)
    if len(cards) < 2 or m.index is not None or m.indexes or m.dish or m.unknown or m.asking or (
        m.negative or m.any("suggest", "hunger", "swap", "remove", "hesitate")
        or words & (MEANINGS["eat"] - {"order"})
    ):
        return None
    pointed = m.said("one", "wala", "wali", "option", "of")
    if not (words & _ADDING or pointed and words & _WANTING):
        return None
    dishes = [card["dish"] for card in cards]
    if words & _LOWEST or words & MEANINGS["cheap"] and m.said("sabse", "most", "wala", "wali"):
        values = [dish["price"] for dish in dishes]
    elif words & _SOONEST or words & MEANINGS["fast"] and m.said("sabse", "wala", "wali"):
        values = [(card.get("eta") or {}).get("total_minutes") for card in cards]
        if None in values:
            return None
    elif words & _BEST:
        values = [-(dish.get("rating") or 0) for dish in dishes]
    else:
        return None
    return values.index(min(values)) + 1


_TIMING = re.compile(
    r"(?:how long|how much time|kitna time|kitni der|when|kab)\b[\w\s]*\b"
    r"(?:take|takes|arrive|come|reach|lagega|lagegi|aayega|aaega|ayega|pahunchega)\W*"
)


def timing(m):
    """"How long will it take?" asks about delivery. It is not a wish for quick food."""
    return bool(_TIMING.fullmatch(m.text))


def wants_review(m):
    text = " ".join(romanised(m.raw).casefold().replace("don't", "dont").split())
    return bool(_REVIEW.search(text)) and not re.search(
        r"\breviews\b|\b(?:dont|not|never|no)(?: \w+){0,3} review\b", text
    )

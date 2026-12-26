"""What leaves the cart and what should come in, for "swap paneer for something less spicy".

The food named beside the verb is the one to replace, not the one to look for. Hindi script is
turned into Latin letters first, so one set of shapes covers English, Hindi and Hinglish.
"""

import re
from dataclasses import dataclass

from .language import INDEX, label, normalize
from .words import FOOD, MODIFIERS, ROMAN

_SCRIPT = {
    "जगह": "jagah", "बदले": "badle", "हटाकर": "hata kar", "हटा": "hata", "हटाके": "hata ke",
    "निकालकर": "nikal kar", "निकाल": "nikal", "बदलकर": "badal kar", "बदल": "badal", "बदलो": "badlo",
    "की": "ki", "के": "ke", "को": "ko", "से": "se", "कर": "kar", "दो": "do", "उसकी": "uski",
    "उसके": "uske", "इसकी": "iski", "इसके": "iske", "इसको": "isko", "इसे": "ise", "यह": "yeh",
}

_THIS = {"it", "this", "that", "isko", "ise", "isse", "iski", "iske", "is", "yeh", "ye", "usko",
         "cart"}
_VERB = r"(?:swap|replace|exchange|change|switch|substitute|trade)"
_AWAY = r"(?:hata|hatao|hataa|remove|nikal|nikaal|badal|badlo|chhod|chod)"
_SHAPES = tuple(map(re.compile, (
    rf"\b{_VERB}\b(?P<out>.*?)\b(?:for|with|to|by|into)\b(?P<into>.+)",
    r"(?P<into>.+?)\b(?:instead of|in place of|rather than)\b(?P<out>.+)",
    r"(?P<out>.+?)\b(?:(?:us|is)?k[ie]) (?:jagah|jagha|badle|badley|bajaye|bajay)\b"
    r"(?P<into>.+)",
    rf"(?P<out>.+?)\b(?:ko )?{_AWAY} ?(?:kar ke|karke|kar|ke)\b(?P<into>.+)",
    r"(?P<out>.+?)\bko\b(?P<into>.+?)\bse (?:badal|badlo|replace|swap|change)\b",
    r"\brather (?:have |eat |get )?(?P<into>.+?)\bthan\b(?P<out>.+)",
    rf"\b{_VERB}\b(?P<out>(?:(?!\b(?:for|with|to|by|into)\b).)+)$",
)))
# "Change my budget to 500" and "replace the address" are not about food.
_OTHER = re.compile(r"\b(?:budget|limit|address|location|city|name|email|password|diet|profile|"
                    r"restaurant|quantity|plates?|order|language)\b")


@dataclass(frozen=True)
class Exchange:
    out: tuple  # Food words that name a line in the cart. Empty for "this".
    into: str
    index: int | None = None  # "The second one".


@dataclass(frozen=True)
class Traded:
    """What the controller needs to know about a swap beside the plan itself."""

    out: tuple = ()
    cheaper: bool = False
    index: int | None = None


def _named(text):
    words = text.split()
    foods = tuple(w for w in words if w in FOOD | MODIFIERS or label(w))
    places = [INDEX[w] for w in words if w in INDEX]
    return foods, bool(_THIS & set(words)), places[0] if len(places) == 1 else None


def exchange(text):
    """The two sides of a swap, or None when the message is not clearly one."""
    words = [_SCRIPT.get(w, w) for w in normalize(text).split()]
    text = " ".join(ROMAN.get(w, w) for w in words)
    for number, shape in enumerate(_SHAPES):
        found = shape.search(text)
        if not found:
            continue
        foods, this, index = _named(found["out"])
        into = found.groupdict().get("into")
        last = into is None
        if _OTHER.search(found["out"]) or not foods and (last or not this and not index):
            continue
        into = "something else" if last else into.strip()
        if into.isdecimal() or re.fullmatch(r"\d+(?: \w+)?", into):
            continue  # "Change it to 3".
        if number in {1, 3} and not foods:
            continue
        return Exchange(foods, into, None if foods else index)
    return None

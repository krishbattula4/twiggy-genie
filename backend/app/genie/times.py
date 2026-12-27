"""Clock times in a message: "at five", "by 9", "3 baje". They never count dishes."""

import re

from .language import WORDS
from .words import NUMBERS

_HOURS = "|".join(
    sorted(
        (
            k
            for k, v in (WORDS | NUMBERS | {"eleven": 11, "twelve": 12}).items()
            if k.isascii()
            and v <= 12
            and k not in {"do", "ek", "pair", "couple", "single", "dozen"}
        ),
        key=len,
        reverse=True,
    )
)
_CLOCK = rf"(?:(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?|{_HOURS})"
_COUNTED = (
    r"(?! ?(?:plates?|pieces?|portions?|servings?|people|persons?|log|guests?|friends?|kids|"
    r"units?|more|of|options?|minutes?|mins?|hours?|rupees|rs|stars?|days?|km|%|\d|x\b))"
)
_TIME = re.compile(
    rf"(?:\b(?:at|by|around|about|before|after|till|until|for|from|sharp) )?\b{_CLOCK} ?"
    r"(?:o ?clock|a\.?m\b\.?|p\.?m\b\.?|baj[ea]y?\b|in the (?:morning|evening|afternoon)\b)"
    r"(?: (?:tak|ko|se|ke baad|sharp)\b)?"
    rf"|\b(?:at|by|after|before|till|until|around) {_CLOCK}\b{_COUNTED}"
    rf"|\b{_CLOCK} (?:tak|ke baad)\b"
    r"|\bin \d{1,2}(?=\W*$)"
)
# "Keep it at three" and "cut it by one" are about how many.
_AMOUNT_BEFORE = re.compile(
    r"\b(?:quantity|keep|leave|hold|stay|set|cap|increase|decrease|reduce|bump|raise|cut|bring|"
    r"lower|drop|swap|replace|change|up|down|kam|budget|under|price|priced|rs|spice|level)"
    r"(?: \w+){0,2} $"
)


def without_times(text):
    """The message without its clock times, and whether it named one."""
    found = []

    def drop(match):
        plain = not re.search(r"clock|m\b\.?|baj|in the|tak|baad|:", match[0])
        if plain and _AMOUNT_BEFORE.search(text[: match.start()]):
            return match[0]
        found.append(match[0])
        return " "

    rest = _TIME.sub(drop, text)
    return (" ".join(rest.split()), True) if found else (text, False)

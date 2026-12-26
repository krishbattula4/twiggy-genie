"""One allergen vocabulary for profiles, Genie, groups, MCP and the website form.

A synonym is listed only when the catalog label covers everything the word can mean, so mapping
it can never drop part of an allergy. Everything else stays unresolved, which blocks ordering
until the customer decides. Nothing here guesses.
"""

import re
import unicodedata

from .models import LABELS

_SYNONYMS = {
    "peanut": "peanuts, groundnut, groundnuts, ground nut, ground nuts, moongphali, mungfali, "
    "moongfali, mungphali, mungfalli",
    "tree_nut": (
        "tree nuts, almond, almonds, badam, cashew, cashews, kaju, walnut, walnuts, akhrot, "
        "pistachio, pistachios, pista, hazelnut, hazelnuts, pecan, pecans"
    ),
    "soy": "soya, soybean, soybeans, soy bean, soy beans, soya bean, soya beans",
    "dairy": "milk, dairy products, milk products, lactose",
    "egg": "eggs",
    "shellfish": (
        "shell fish, prawn, prawns, shrimp, shrimps, crab, crabs, lobster, lobsters, "
        "crustacean, crustaceans"
    ),
}


def _choice(text, *labels):
    return {"text": text, "labels": list(labels)}


_SEAFOOD = {
    "message": "Seafood can mean shellfish, fish or both. Our menus record shellfish but not fish.",
    "choices": [_choice("Only shellfish. Fish is safe for me", "shellfish")],
}
_NUTS = {
    "message": "Nuts can mean peanuts, tree nuts or both. Our menus record them separately.",
    "choices": [
        _choice("Both", "peanut", "tree_nut"),
        _choice("Only peanuts", "peanut"),
        _choice("Only tree nuts", "tree_nut"),
    ],
}
_FISH = {"message": "Our menus do not record fish, so we cannot check for it.", "choices": []}
_WHEAT = {
    "message": "Our menus record gluten, not wheat itself.",
    "choices": [_choice("Avoid gluten instead", "gluten")],
}
_MOLLUSC = {
    "message": "Our menus record shellfish without saying whether that includes molluscs.",
    "choices": [_choice("Avoid all listed shellfish instead", "shellfish")],
}
_DAIRY_FOOD = {
    "message": "Our menus record dairy as a whole, not this food separately.",
    "choices": [_choice("Avoid all dairy", "dairy")],
}
_NONE = {
    "message": "If you have no allergies, remove this entry and leave the list empty.",
    "choices": [],
}
_CLARIFY = [
    ("seafood, sea food, sea foods, seafoods", _SEAFOOD),
    ("nut, nuts, mixed nuts, dry fruit, dry fruits", _NUTS),
    ("fish, fishes, machli", _FISH),
    ("wheat, atta, maida", _WHEAT),
    ("mollusc, molluscs, mollusk, mollusks, squid, clam, clams, mussel, mussels, oyster, "
     "oysters, scallop, scallops", _MOLLUSC),
    ("cheese, paneer, butter, ghee, curd, dahi, yogurt, yoghurt, cream, whey, casein",
     _DAIRY_FOOD),
    ("none, no, nil, nothing, na", _NONE),
]
UNRECORDED = "Our menus do not record this allergen, so we cannot check for it."

SYNONYMS = {name.replace("_", " "): name for name in LABELS} | {
    word.strip(): name for name, words in _SYNONYMS.items() for word in words.split(",")
}
CLARIFY = {word.strip(): entry for words, entry in _CLARIFY for word in words.split(",")}


def normalize(term: str) -> str:
    """Ignore case, spacing, hyphens and a trailing "allergy". Never ignore other words."""
    text = unicodedata.normalize("NFKC", term).casefold()
    text = " ".join(re.sub(r"[-_/.]+", " ", text).split())
    return re.sub(r" (?:allergy|allergies|intolerance)$", "", text) or text


def label(term: str) -> str | None:
    return SYNONYMS.get(normalize(term))


def possible_labels(terms) -> set[str]:
    """Labels an unresolved term might include. Used only to hide dishes, never to clear them."""
    return {
        name
        for term in terms
        for choice in CLARIFY.get(normalize(term), _FISH)["choices"]
        for name in choice["labels"]
    }


def vocabulary() -> dict:
    return {
        "labels": sorted(LABELS),
        "synonyms": SYNONYMS,
        "clarify": CLARIFY,
        "unrecorded": UNRECORDED,
    }

"""Saved profiles, earlier messages and empty results, checked against the reference.

`truth` works out from the catalog which explanations would be honest, then reads the reply.
"""

import re
from itertools import combinations

from .reference import ALLERGENS, DIETS

FOODS = ("chicken", "paneer", "egg", "prawn", "rice", "dosa", "brownie", "sushi")
CAPS = (None, 120, 260)


def profiles(city):
    """Every diet with no, one, two and all allergens, with and without a saved budget."""
    sets = [()] + [(a,) for a in ALLERGENS] + list(combinations(ALLERGENS, 2))[::3] + [ALLERGENS]
    for d, diet in enumerate(DIETS):
        for n, avoid in enumerate(sets):
            food = FOODS[(n + d) % len(FOODS)]
            for cap in CAPS:
                yield dict(city=city, diet=diet, allergens=avoid, budget=cap), food


def truth(catalog, want):
    """The reasons that really keep this food off the screen."""
    named = [d for d in catalog.dishes
             if d["place"]["city"] == want["city"] and want["food"] in d["name"].casefold()]
    if not named:
        return {"absent"}
    why = [catalog.reasons(d, want) for d in named]
    fits = [w for w in why if not w & {"closed", "diet", "allergen"}]
    alike = [w for w in why if not w & {"closed", "spice"}]
    if "spice" in set().union(*fits) and alike and all(w & {"diet", "allergen"} for w in alike):
        # "The ones that spicy list soy" is as true as "the ones without soy are not that spicy".
        return set().union(*fits, *alike)
    if fits:  # Something suits this person and is open, so only the wishes stand in the way.
        return set().union(*(w for w in fits))
    opened = [w for w in why if "closed" not in w]
    return set().union(*opened) & {"diet", "allergen"} if opened else {"closed"}


_SAID = {
    "budget": r"cost more than your|budget se upar",
    "time": r"take longer than|limit se late",
    "diet": r"don't fit your|diet se",
    "allergen": r"\blist [a-z ,]+, which you avoid|jo aap avoid",
    "absent": r"on any menu in your city|city ke kisi menu mein",
    "closed": r"closed restaurants|band restaurants",
    "spice": r"spice level you asked|spice level mein nahi",
}


def claimed(reply):
    return {name for name, pattern in _SAID.items() if re.search(pattern, reply)}


# Limits said earlier must still hold later, and a later one may only tighten them.
STORIES = [
    (["no dairy please", "paneer", "dosa", "show me rice"], [
        dict(allergens={"dairy"}), dict(food="paneer", allergens={"dairy"}),
        dict(food="dosa", allergens={"dairy"}), dict(food="rice", allergens={"dairy"})]),
    (["chicken under 300", "rice", "rice under 500", "biryani 200 tak"], [
        dict(food="chicken", most=299.99), dict(food="rice", most=299.99),
        # The newest amount the customer states is the one that counts.
        dict(food="rice", most=499.99), dict(food="biryani", most=200)]),
    (["i am allergic to egg", "chicken", "also no soy", "something with chicken"], [
        dict(allergens={"egg"}), dict(food="chicken", allergens={"egg"}),
        dict(allergens={"egg", "soy"}), dict(food="chicken", allergens={"egg", "soy"})]),
    (["veg food only", "biryani", "paneer se bana kuch 250 ke andar", "rice"], [
        dict(diet="veg"), dict(food="biryani", diet="veg"),
        dict(food="paneer", diet="veg", most=249.99), dict(food="rice", diet="veg", most=249.99)]),
    (["mujhe doodh se allergy hai", "chicken dikhao", "sasta wala"], [
        dict(allergens={"dairy"}), dict(food="chicken", allergens={"dairy"}),
        dict(allergens={"dairy"})]),
    (["मुझे अंडे से एलर्जी है", "चिकन दिखाओ", "300 से कम"], [
        dict(allergens={"egg"}), dict(food="chicken", allergens={"egg"}),
        dict(allergens={"egg"}, most=299.99)]),
    (["chicken in 30 minutes", "rice"], [
        dict(food="chicken", minutes=30), dict(food="rice", minutes=30)]),
    (["gluten free food", "breakfast ideas", "something sweet", "dinner ke liye kuch"], [
        dict(allergens={"gluten"}), dict(allergens={"gluten"}),
        dict(cuisine="desserts", allergens={"gluten"}), dict(allergens={"gluten"})]),
]
# (first message, food it asks for, what a true answer must say)
EMPTY = [
    ("egg allergy, chicken under 60", dict(food="chicken", most=59.99, allergens={"egg"})),
    ("paneer without dairy", dict(food="paneer", allergens={"dairy"})),
    ("veg chicken", dict(food="chicken", diet="veg")),
    ("sushi", dict(food="sushi")),
    ("pizza under 300", dict(food="pizza", most=299.99)),
    ("rice in 3 minutes", dict(food="rice", minutes=3)),
    ("spicy brownie", dict(food="brownie", spice="spicy")),
    ("jain chicken under 100", dict(food="chicken", diet="jain", most=99.99)),
    # The two contradict each other. The allergy wins, and other food is offered.
    ("prawn no shellfish", dict(allergens={"shellfish"})),
]

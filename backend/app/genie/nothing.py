"""Say why a search found nothing, using only what the search service reported.

A dish that keeps the diet and allergies but costs too much proves the price is what stops it, even
when other dishes were left out for an allergen. When the service gives no reason at all, one wider
search tells "not on any menu" from "closed" and "not at that spice level". It is never shown.
"""

from collections import Counter

from .reader import is_drink
from .words import DRINKS, FOOD, MODIFIERS, SNACKS, THIRST

# Asked for in this message only. None of them is a diet, an allergy or a spending limit.
_WISHES = {
    "min_spice": "spice level", "max_spice": "spice level", "spice_level": "spice level",
    "min_rating": "rating", "min_price": "price range", "max_price": "price range",
    "price_band": "price range",
}


def wishes(args):
    return listed(found) if (
        found := list(dict.fromkeys(_WISHES[key] for key in args if key in _WISHES))
    ) else ""


def listed(names, joint="and"):
    names = [name.replace("_", " ") for name in names]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {joint} {names[-1]}"


def subject(args):
    """What was looked for. Only public food words are repeated: anything else may be private."""
    words = args.get("query", "").split()
    if words == ["ice", "cream"]:
        return "ice cream"
    if words and all({w, w + "s"} & (FOOD | MODIFIERS) for w in words):
        return " ".join(words)
    return "" if words else args.get("cuisine", "")


def rupees(paise):
    return f"₹{paise / 100:g}" if paise % 100 != 99 else f"₹{(paise + 1) // 100}"


def limits(rules, earlier):
    """Limits set earlier in this chat that still apply, so they never surprise anyone."""
    said = []
    if (diet := earlier.get("diet")) and diet != "nonveg":
        said.append(f"{diet} only")
    said += [f"no {name.replace('_', ' ')}" for name in earlier.get("allergens", [])]
    if (cap := earlier.get("max_total_paise")) and cap == rules.max_total_paise:
        said.append(f"{'under' if cap % 100 == 99 else 'up to'} {rupees(cap)}")
    if (late := earlier.get("max_eta_minutes")) and late == rules.max_eta_minutes:
        said.append(f"within {late} minutes")
    return said


async def explain(chat, args, results, units=1):
    rules, summary = results.constraints, results.conflict_summary
    name = subject(args)
    dishes = f"{name} dishes" if name else "matching dishes"
    hindi = f"{name} ke options" if name else "Yeh options"
    if summary and (asked := wishes(args)):
        # The reasons below are only about dishes that match these too.
        dishes, hindi = f"{dishes} at the {asked} you asked for", f"Us {asked} mein {hindi}"
    if summary and (summary.over_budget or summary.too_late):
        why, kyun = [], []
        if summary.over_budget:
            cap = rupees(rules.max_total_paise)
            why.append(f"cost more than your {cap} budget")
            kyun.append(f"{cap} ke budget se upar")
        if summary.too_late:
            why.append(f"take longer than {rules.max_eta_minutes} minutes")
            kyun.append(f"{rules.max_eta_minutes} minute ki limit se late")
        text = (
            f"The open {dishes} that fit your diet and allergies {' or '.join(why)}.",
            f"Aapki diet aur allergies ke hisaab se {hindi} {' ya '.join(kyun)} hain.",
        )
    elif summary:
        why, kyun = [], []
        if summary.allergen_conflicts:
            names = listed(summary.allergen_conflicts, "or")
            why.append(f"list {names}, which you avoid")
            kyun.append(f"mein {names} hai jo aap avoid karte hain")
        if summary.diet_conflict:
            why.append(f"don't fit your {rules.diet} diet")
            kyun.append(f"aapki {rules.diet} diet se match nahi karte")
        if summary.metadata_unknown:
            why.append("have unverified allergen metadata")
            kyun.append("ki allergen jankari verify nahi hai")
        text = (
            f"The open {dishes} conflict with your limits: they {' or '.join(why)}. "
            "Cross-contact is unknown.",
            f"{hindi} recommend nahi kar sakta: {' ya '.join(kyun)}. Cross-contact ka pata nahi "
            "hai.",
        )
    else:
        text = await _absent(chat, args, name, dishes, hindi)
    await chat.say(*text)
    kept = limits(rules, chat.earlier)
    if kept:
        await chat.say(
            f"From earlier in this chat I'm still keeping: {listed(kept)}. Delete chat starts "
            "without them.",
            f"Is chat mein pehle bola tha, isliye abhi bhi: {listed(kept)}. Delete chat se nayi "
            "shuruaat hoti hai.",
        )
    query = args.get("query", "")
    words = set(query.split())
    # A name nobody here knows, or a drink, gets words only: any dish shown would be a guess.
    known = chat.offers and not words & (DRINKS | THIRST) and (not words or words & FOOD)
    await instead(chat, query if known else None, units)


def hearty(match):
    """A meal rather than a sweet or a snack, going by the cuisine and the name."""
    return match.restaurant.cuisine.casefold() != "desserts" and not (
        set(match.dish.name.casefold().split()) & SNACKS
    )


def varied(matches):
    """At most three dishes, each from another cuisine where there is one. Meals come first."""
    ranked = sorted(matches, key=lambda m: not hearty(m))
    chosen, kinds = [], set()
    for match in [m for m in ranked if m.restaurant.is_open]:
        if match.restaurant.cuisine not in kinds and not is_drink(match.dish.name):
            chosen.append(match)
            kinds.add(match.restaurant.cuisine)
    return chosen[:3]


async def nearest(chat, query, fitting):
    """Open dishes that share a food word with what was asked for, under every current limit."""
    words = [w for w in query.split() if w in FOOD]
    for word in dict.fromkeys(reversed(words)) if len(query.split()) > 1 else ():
        page = await chat.search(**chat.memory.get("limits", {}), query=word, limit=30)
        if page is None:
            break
        if found := fitting(page):
            return found, word
    return [], ""


async def instead(chat, query=None, units=1):
    """End with real choices that fit every current limit, never passed off as what was asked for.

    Without a query, only the open cuisines are named: food is no alternative to a drink.
    """
    if query is not None:
        def fitting(page):  # Three plates within ₹500 rules out a dish for ₹200.
            cap = page.constraints.max_total_paise
            return [
                m for m in page.matches
                if chat.wanted(m) and (not cap or m.dish.price * 100 * (units or 1) <= cap)
            ]

        found, word = await nearest(chat, query, fitting)
        page = None if found else await chat.search(**chat.memory.get("limits", {}), limit=30)
        found = found or varied(fitting(page) if page else [])
        if found:
            named = {}
            for match in found:
                named.setdefault(match.dish.name, match)
            chat.show(list(named.values())[:3], units)
            await chat.emit("recommendations", cards=chat.memory["cards"], alternative=True)
            what = f"other {word} dishes" if word else "other dishes"
            kya = f"doosri {word} dishes" if word else "doosri dishes"
            return await chat.say(
                f"These are not what you asked for. They are {what} that are open now and fit "
                "your limits. Pick one, or name another dish or cuisine. Cross-contact is unknown.",
                f"Yeh wahi nahi hai jo aapne maanga. Yeh {kya} hain jo abhi khuli hain aur aapki "
                "limits mein hain. Inmein se chunein, ya koi aur dish ya cuisine batayein. "
                "Cross-contact ka pata nahi hai.",
            )
        return await chat.say(
            "Which other dish or cuisine should I look for?",
            "Kaunsi doosri dish ya cuisine dekhoon?",
        )
    page = await chat.search(**chat.memory.get("limits", {}), limit=30)
    counts = Counter(match.restaurant.cuisine for match in page.matches) if page else {}
    if counts:
        kinds = [name for name, _ in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:4]]
        return await chat.say(
            f"Open now within your limits: {listed(kinds)}. Which one would you like, or another "
            "dish?",
            f"Abhi khula hai aur aapki limits mein: {listed(kinds, 'aur')}. Inmein se kya chahiye, "
            "ya koi aur dish?",
        )
    await chat.say(
        "Which other dish or cuisine should I look for?", "Kaunsi doosri dish ya cuisine dekhoon?"
    )


async def _absent(chat, args, name, dishes, hindi):
    if "restaurant_id" in args:
        return (
            "Nothing on this restaurant's menu fits your current limits.",
            "Is restaurant ke menu mein aapki limits ke hisaab se kuch nahi hai.",
        )
    wider = {key: value for key, value in args.items() if key not in _WISHES}
    seen = await chat.search(**wider, availability="all")
    if seen is None:
        return "No open matching item found under your current filters.", (
            "In filters mein koi open match nahi mila."
        )
    if any(match.restaurant.is_open for match in seen.matches) and (asked := wishes(args)):
        return (
            f"There are open {dishes} within your limits, but none at the {asked} you asked for.",
            f"{hindi} hain, lekin us {asked} mein nahi.",
        )
    if seen.matches:
        return (
            f"Only closed restaurants have {dishes} within your limits right now.",
            f"{hindi} sirf band restaurants mein hain.",
        )
    if seen.conflict_summary:
        return (
            f"No open restaurant has {dishes} that fit everything you asked for together.",
            f"{hindi} hain, lekin aapki sabhi limits ek saath poori nahi hoti.",
        )
    if name and not args.get("query"):
        return (
            f"I found no {name} restaurant in your city.",
            f"Aapke city mein koi {name} restaurant nahi mila.",
        )
    if name:
        return (
            f"I found no {name} on any menu in your city.",
            f"Aapke city ke kisi menu mein {name} nahi mila.",
        )
    return (
        "I found no dish or restaurant with that name in your city.",
        "Is naam ki koi dish ya restaurant aapke city mein nahi mila.",
    )

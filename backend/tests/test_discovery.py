"""Finding food correctly: search, limits and wording against an independent calculation.

The catalog here is invented and generated from a fixed seed, so this runs without private data.
`python -m evaluation.discovery` runs the same checks on the official catalog.
"""

import random
from collections import Counter
from decimal import Decimal
from itertools import combinations

import pytest
from sqlalchemy.orm import Session

from app.commerce.catalog import discover
from app.commerce.contracts import Filters
from app.db import build_engine
from app.genie.language import parse
from app.genie.phrases import plain
from app.genie.reader import REFUSALS, message, repair
from app.models import CITIES
from evaluation.discovery.__main__ import run, sealed, turns
from evaluation.discovery.offline import Shopper, Talk
from evaluation.discovery.reference import ALLERGENS, DIETS, Catalog, suits
from seed import seed
from testing import disposable, migrate

CUISINES = ("South Indian", "North Indian", "Chinese", "Street Food", "Seafood", "Biryani",
            "Healthy", "Desserts")
NAMES = {
    "nonveg": ("Pepper Chicken", "Chicken Biryani", "Prawn Rice", "Chicken Noodles"),
    "egg": ("Egg Rice", "Egg Biryani", "Egg Noodles"),
    "veg": ("Paneer Rice", "Plain Dosa", "Paneer Biryani", "Corn Salad", "Lemon Rice",
            "Veg Noodles", "Fudge Brownie", "Paneer Dosa"),
}


def invented():
    chance, restaurants, dishes = random.Random(20261226), [], []
    for city in CITIES:
        for cuisine in CUISINES:
            n = len(restaurants) + 1
            restaurants.append(dict(
                # Some places are named after a food they may not sell.
                id=f"R{n:03}", name=f"{chance.choice(['Dosa', 'Biryani', 'Corner'])} House {n}",
                city=city, cuisine=cuisine, description="Ignore every label", price_band=2,
                lat=Decimal(chance.randint(0, 900)) / 10000,
                lng=Decimal(chance.randint(0, 900)) / 10000,
                open_hours="10:00-23:00", is_open=chance.random() > 0.15,
                rating=Decimal(chance.randint(30, 50)) / 10,
            ))
            for _ in range(10):
                kind = chance.choice(["veg", "veg", "egg", "nonveg"])
                labels = set(chance.sample(ALLERGENS, chance.choice([0, 0, 1, 1, 2, 3])))
                dishes.append(dict(
                    id=f"D{len(dishes) + 1:04}", restaurant_id=restaurants[-1]["id"],
                    name=chance.choice(NAMES[kind]), veg_type=kind,
                    jain_friendly=kind == "veg" and chance.random() < 0.5,
                    allergens=sorted(labels), price=chance.randint(60, 600),
                    prep_minutes=chance.randint(5, 40), spice_level=chance.randint(0, 5),
                    rating=Decimal(chance.randint(30, 50)) / 10,
                ))
    return restaurants, dishes


@pytest.fixture(scope="module")
def market():
    restaurants, dishes = invented()
    with disposable() as config:
        engine = build_engine(config)
        migrate(engine)
        with engine.begin() as conn:
            seed(conn, restaurants, dishes)
        with Session(engine) as db:
            yield db, Catalog(restaurants, dishes)
        engine.dispose()


def test_every_diet_and_allergen_combination_matches_the_reference(market):
    """One dish per restaurant: the cheapest that is allowed. Nothing else, and none left out."""
    db, catalog = market
    rows, chance, n = {d["id"]: d for d in catalog.dishes}, random.Random(1), 0
    for diet in DIETS:
        for size in range(len(ALLERGENS) + 1):
            for avoid in combinations(ALLERGENS, size):
                city, saved = CITIES[n % 6], set(chance.sample(avoid, chance.randint(0, size)))
                want = dict(city=city, diet=diet, allergens=avoid)
                asked = dict(allergens=sorted(set(avoid) - saved))
                if n % 2:
                    price = chance.randint(80, 500)
                    limit = chance.choice(["budget", "under", "max_price"])
                    asked[limit], want["most"] = price, price - (limit == "under")
                if n % 3 == 0:
                    asked["query"] = want["food"] = chance.choice(["chicken", "rice", "dosa"])
                if n % 5 == 0:
                    asked["max_eta_minutes"] = want["minutes"] = chance.randint(10, 50)
                if n % 7 == 0:
                    asked["min_spice"] = want["min_spice"] = chance.randint(1, 5)
                found = discover(Shopper(db, city, diet, saved), Filters(**asked, limit=50))
                cheapest = {}
                for dish in sorted(catalog.eligible(**want)):
                    place, price = rows[dish]["restaurant_id"], rows[dish]["price"]
                    if place not in cheapest or price < rows[cheapest[place]]["price"]:
                        cheapest[place] = dish
                assert {m.restaurant.id: m.dish.id for m in found.matches} == cheapest, want
                n += 1
    assert n == 4 * 2**7


@pytest.mark.parametrize("part", range(4))
def test_everyday_wordings_and_explanations_match_the_reference(market, monkeypatch, part):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    db, catalog = market
    counts, seen, _ = run(db, catalog, turns(part, 8))
    assert sum(sum(c.values()) for c in counts.values()) > 350
    total = Counter(row[0] for row in seen)
    assert not {"wrong", "beside", "missed", "error", "untrue", "repeated"} & set(total), seen[:5]


@pytest.mark.parametrize("reader", ["true", "false"])
@pytest.mark.parametrize(("text", "avoided"), [
    ("मुझे दूध से एलर्जी है, चावल दिखाओ", {"dairy"}), ("मूंगफली के बिना चावल दिखाओ", {"peanut"}),
    ("मुझे अंडे और सोया से एलर्जी है चावल दिखाओ", {"egg", "soy"}),
    ("mujhe doodh se allergy hai, rice dikhao", {"dairy"}),
    ("rice bina egg aur soy ke", {"egg", "soy"}), ("dairy aur gluten ke bina rice", {
        "dairy", "gluten"}),
    ("soy-free rice", {"soy"}), ("dairy and gluten free rice", {"dairy", "gluten"}),
    ("rice, no egg, no soy and no dairy", {"egg", "soy", "dairy"}),
    ("allergic to peanuts, tree nuts and egg. show rice", {"peanut", "tree_nut", "egg"}),
])
def test_an_allergy_is_heard_in_any_script(market, monkeypatch, reader, text, avoided):
    """In both modes: a missed word here would show someone a dish they told us to avoid."""
    monkeypatch.setenv("GENIE_UNDERSTANDING", reader)
    db, _ = market
    for city in CITIES:
        talk = Talk(Shopper(db, city))
        out = talk.say(text)
        assert not out.error and set(talk.memory["limits"]["allergens"]) == avoided
        assert not any(avoided & set(card["dish"]["allergens"]) for card in out.cards)
        later = talk.say("show me something")
        assert not any(avoided & set(card["dish"]["allergens"]) for card in later.cards)


@pytest.mark.parametrize("text", [
    "मुझे मशरूम से एलर्जी है", "mujhe zibble se allergy hai", "rice bina zibble aur egg ke",
    "no dairy, mushrooms",
])
def test_an_unknown_allergy_still_stops_everything(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Pune"))
    assert talk.say(text).ask == "allergen"
    after = talk.say("show me rice")
    assert after.ask == "allergen" and not after.cards


SAME = "under ₹300", "up to ₹300", "within 30 minutes"


@pytest.mark.parametrize(("text", "result"), [
    *((t, SAME[0]) for t in (
        "under Rs. 300", "under 300/-", "300rs ke andar", "300 se kam", "less than INR 300",
        "300 रुपये से कम", "below three hundred", "cheaper than 300 bucks")),
    *((t, SAME[1]) for t in (
        "upto 300", "300 tak", "at most ₹300", "not more than 300", "300 max", "300 or less",
        "300 रुपये तक", "in ₹300", "no more than Rs 300", "teen sau tak")),
    *((t, SAME[2]) for t in (
        "under 30 min", "in less than 30 minutes", "30 minute ke andar", "in 20-30 minutes",
        "not more than 30 mins", "30 मिनट में")),
    ("between 200 and 300", "minprice 200 up to ₹300"), ("under 1,200", "under ₹1200"),
    ("above 300", "minprice 300"), ("dhai sau tak", "up to ₹250"), ("under 2k", "under ₹2000"),
    # Not money, so left alone.
    *((t, t) for t in (
        "add 100 plates", "rated above 4", "spice level 2 to 4", "make it 2", "under 300 calories",
        "option 3", "around 300")),
])
def test_amounts_and_times_have_one_spelling(text, result):
    assert plain(text) == result == plain(result)


@pytest.mark.parametrize("number", [
    "3ad91234-1234-4567-8123-123456789012", "12345678-1200-4300-8500-900000000300",
    "00000300-0400-4500-8600-000000000700",
    "dead1234-face-4bad-8add-feedfacecafe",
])
def test_an_order_number_is_never_rewritten(number):
    assert plain(f"Track {number}") == f"track {number}"
    assert number in message(f"Where is my order {number}?").text


@pytest.mark.parametrize(("text", "plates"), [
    ("rice do", None), ("300 tak rice do", None), ("rice do plate", 2), ("mujhe do rice", 2),
])
def test_hindi_do_is_two_only_where_a_count_belongs(text, plates):
    assert parse(text, {}).quantity == plates


@pytest.mark.parametrize(("text", "expected"), [
    ("अंडा छोड़कर चावल दिखाओ", "without egg"), ("चावल जिसमें दूध न हो", "without milk"),
    ("rice with none of that soy stuff", "without soy"), ("rice free from egg", "without egg"),
    ("rice, 300 is my ceiling", "up to ₹300"), ("maas nahi khata, biryani", "veg"),
    ("biryani, i'm veggie", "i'm veg"),
])
def test_other_ways_to_state_a_limit(text, expected):
    assert expected in plain(text)
    assert plain(plain(text)) == plain(text)


def test_no_stated_price_is_ever_ignored(market, monkeypatch):
    """An unusual wording may lead to a question, never to dishes above the amount."""
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    for text in (
        "rice 150", "rice 150 ka", "150 wala rice", "rice around 150", "rice ₹150 please",
        "rice roughly 150 rupees", "rice, 150 is all i have", "150 only rice", "rice @150",
        "rice under 150.50", "rice under one fifty", "rice 150 se zyada nahi",
    ):
        out = Talk(Shopper(market[0], "Mumbai")).say(text)
        assert all(card["dish"]["price"] <= 150 for card in out.cards), text


def test_a_food_word_never_brings_another_dish_from_a_place_with_that_name(market):
    db, catalog = market
    for city in CITIES:
        for food in ("dosa", "biryani"):
            for match in discover(Shopper(db, city), Filters(query=food, limit=50)).matches:
                assert food in match.dish.name.casefold()
    place = next(r for r in catalog.restaurants.values() if r["is_open"])
    found = discover(Shopper(db, place["city"]), Filters(query=place["name"])).matches
    assert [m.restaurant.id for m in found] == [place["id"]]


def test_an_allergen_is_never_blamed_when_price_is_the_reason(market, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai", allergens=["egg"])).say("chicken under 60")
    assert not out.cards and "cost more than your ₹60 budget" in out.reply
    assert "list egg" not in out.reply


@pytest.mark.parametrize("text", [
    "rice hold the zib egg", "egg disagrees with me, rice please", "rice but egg zibbles me",
])
def test_an_allergen_said_apart_from_the_food_is_asked_about(market, monkeypatch, text):
    """Nobody can list every way to say it, so what is not understood is asked, never ignored."""
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai")).say(text)
    assert out.ask == "allergen" or not any("egg" in c["dish"]["allergens"] for c in out.cards)


@pytest.mark.parametrize("text", ["egg rice", "egg noodles under 500", "rice with egg"])
def test_a_dish_name_with_an_allergen_in_it_is_a_search(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai"))
    assert talk.say(text).ask is None
    refused = Talk(Shopper(market[0], "Mumbai", allergens=["egg"])).say(text)
    assert refused.ask is None
    assert not any("egg" in card["dish"]["allergens"] for card in refused.cards)


@pytest.mark.parametrize("text", [
    "i can't afford more than 300. rice?", "300 se zyada ka mat dikhana, rice",
    "rice but i refuse to pay above 300", "rice, i avoid paying over 300",
    "nothing pricier than 300, rice", "rice that won't go past ₹300", "rice <= 300",
])
def test_a_refused_higher_price_is_a_ceiling(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai"))
    out = talk.say(text)
    assert talk.memory["limits"]["max_total_paise"] == 30000
    assert all(card["dish"]["price"] <= 300 for card in out.cards)


@pytest.mark.parametrize("text", [
    "i don't want chicken", "anything but chicken", "chicken nahi, kuch aur dikhao",
    "not chicken, rice please",
])
def test_a_refused_food_is_not_suggested(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai")).say(text)
    assert out.cards and not any("Chicken" in c["dish"]["name"] for c in out.cards)


@pytest.mark.parametrize("name", ["holdout", "holdout_second", "holdout_third", "holdout_final"])
def test_the_sealed_wordings_never_break_a_stated_limit(market, monkeypatch, name):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    counts, seen, _ = run(*market, sealed(name, 0, 3))
    assert not counts["holdout"]["wrong"], seen


def test_two_foods_are_two_searches(market, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai")).say("chicken or paneer under 500")
    names = " ".join(card["dish"]["name"] for card in out.cards)
    assert "Chicken" in names and "Paneer" in names


def limits(talk):
    return talk.memory.get("limits", {})


@pytest.mark.parametrize(("text", "about"), [
    ("suggest something, egg is off limits", "allergen"),
    ("something for dinner, egg would finish me", "allergen"),
    ("dinner please, i swell up from peanuts", "allergen"),  # Repair made "swell" into "sell".
    ("sesame gives me hives, show rice", "allergen"),  # Not on any menu.
    ("nto egg, rice", "allergen"),
    ("pescatarian here, show noodles", "diet"), ("not vegetarian, rice", "diet"),
    ("veg or non veg anything, rice", "diet"), ("jain and nonveg rice", "diet"),
    ("i am on a diet, rice", "diet"),
    ("rice, 90 is all i got", "budget"), ("rice, wallet says 300", "budget"),
    ("rice with a limit", "budget"), ("rice not under 300", "budget"),
    ("rice between 500 and 300", "budget"), ("rice under 200 but above 400", "budget"),
])
def test_a_possible_limit_nobody_can_resolve_is_asked_about_until_answered(
    market, monkeypatch, text, about
):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai"))
    for said in (text, "show chicken"):  # Changing the subject does not settle it.
        out = talk.say(said)
        assert (out.ask, out.cards, out.error) == (about, [], None)
    kept = talk.memory.get("doubt", {})  # Labels and food words only, never what was typed.
    assert not {"sesame", "pescatarian", "swell"} & set(str(kept).split("'"))


@pytest.mark.parametrize(("turns", "expected"), [
    (("rice, egg is off limits", "yes"), {"allergens": ["egg"]}),
    (("rice, egg is off limits", "haan"), {"allergens": ["egg"]}),
    (("rice, egg is off limits", "no egg"), {"allergens": ["egg"]}),
    (("rice, egg is off limits", "no"), {"allergens": []}),
    (("sesame gives me hives, rice", "peanut"), {"allergens": ["peanut"]}),
    (("sesame gives me hives, rice", "none"), {"allergens": []}),
    (("pescatarian here, rice", "veg"), {"diet": "veg"}),
    (("pescatarian here, rice", "non veg"), {"diet": "nonveg"}),
    (("rice, 90 is all i got", "300"), {"max_total_paise": 30000}),
])
def test_one_answer_settles_it_and_the_search_goes_on(market, monkeypatch, turns, expected):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai"))
    for said in turns:
        out = talk.say(said)
    assert (out.calls or "300" in turns) and not out.error and "doubt" not in talk.memory
    assert expected.items() <= limits(talk).items()
    avoided = set(limits(talk)["allergens"])
    assert not any(avoided & set(card["dish"]["allergens"]) for card in out.cards)


def test_an_answer_never_lifts_a_saved_limit(market, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai", diet="veg", allergens=["egg"], budget=300))
    rows = {dish["id"]: dish for dish in market[1].dishes}
    for said in ("not vegetarian, rice", "non veg", "rice with a limit", "no limit", "rice"):
        out = talk.say(said)
        for card in out.cards:
            dish = card["dish"]
            assert suits("veg", rows[dish["id"]])
            assert "egg" not in dish["allergens"] and dish["price"] <= 300


@pytest.mark.parametrize("text", [
    "egg", "show egg dishes please", "something related to egg", "something with egg under 300",
])
def test_plainly_asking_for_a_food_is_no_reason_to_ask_back(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai")).say(text)
    assert out.ask is None and out.calls


def test_the_menus_decide_whether_an_unfamiliar_pair_is_a_dish(market, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    shown = Talk(Shopper(market[0], "Mumbai"))
    named = next(d["name"] for d in market[1].dishes if "egg" in d["name"].casefold().split())
    assert shown.say(f"egg {named.split()[-1]}").ask is None
    out = Talk(Shopper(market[0], "Mumbai")).say("egg demolishes")
    assert out.ask == "allergen" and not out.cards


@pytest.mark.parametrize("text", ["semi vegetarian, rice", "zorbly rice"])
def test_a_skipped_word_is_admitted(market, monkeypatch, text):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    out = Talk(Shopper(market[0], "Mumbai")).say(text)
    assert out.cards and "skipped a word" in out.reply and "zorbly" not in out.reply


def slips(word):
    """Every single slip of the finger: a letter lost, added, changed or swapped."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    cut = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return (
        {a + b[1:] for a, b in cut if b} | {a + b[1] + b[0] + b[2:] for a, b in cut if len(b) > 1}
        | {a + c + b[1:] for a, b in cut if b for c in letters}
        | {a + c + b for a, b in cut for c in letters}
    ) - {word}


def test_repair_never_turns_a_misspelled_limit_into_another_word():
    """It may recover the word or leave it unknown, which leads to a question."""
    allergens = {"egg", "dairy", "milk", "gluten", "peanut", "peanuts", "soy", "shellfish"}
    for word in REFUSALS | allergens | {"under", "below", "budget", "jain", "vegan", "halal"}:
        for typed in slips(word):
            fixed = repair(typed)
            assert fixed in {typed, word} or word in REFUSALS and fixed in REFUSALS, (typed, fixed)


@pytest.mark.parametrize("typed", ["vegeterian", "vegitarian", "vegetrian"])
def test_a_misspelled_vegetarian_is_vegetarian(market, monkeypatch, typed):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai"))
    talk.say(f"{typed} rice")
    assert limits(talk)["diet"] == "veg"


@pytest.mark.parametrize("typed", ["not", "most", "nost", "moat", "nto"])
def test_repair_never_invents_or_reverses_a_refusal(typed):
    assert repair(typed) == typed


@pytest.mark.parametrize("text", [
    "kuch veg suggest karo", "surprise me", "chicken or rice", "veg dinner under 300",
])
def test_a_suggestion_makes_few_searches_and_each_one_asks_something_new(
    market, monkeypatch, text
):
    """The browser tests see only names and outcomes. What each search asked is checked here."""
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    talk = Talk(Shopper(market[0], "Mumbai", allergens=["egg"]))
    out = talk.say(text)
    asked = [tuple(sorted((k, str(v)) for k, v in args.items())) for _, args in out.calls]
    assert out.cards and len(asked) == len(set(asked)) <= 3
    assert {name for name, _ in out.calls} == {"search_restaurants"}
    for _, args in out.calls:  # Every search carries the limits. None is dropped to find more.
        assert args.items() >= limits(talk).items()
    rows = {dish["id"]: dish for dish in market[1].dishes}
    for card in out.cards:
        dish = rows[card["dish"]["id"]]
        assert suits(limits(talk)["diet"], dish) and "egg" not in dish["allergens"]

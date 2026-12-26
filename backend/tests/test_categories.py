"""Asking for a kind of food or drink: it is found, or said to be missing. Never swapped silently.

The small catalog is invented. Mumbai has drinks and sweets, Pune only main dishes and Delhi one
closed place with drinks.
"""

from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.db import build_engine
from app.genie.language import history_text
from app.genie.reader import is_drink, message
from app.genie.words import DRINKS, SENDABLE, THIRST
from evaluation.discovery.offline import Shopper, Talk
from seed import seed
from testing import disposable, migrate

MENUS = [  # City, cuisine, open, then (name, kind, allergens, price, minutes to prepare).
    ("Mumbai", "Street Food", True, [
        ("Sweet Lassi", "veg", ["dairy"], 90, 5), ("Samosa Chaat", "veg", ["gluten"], 80, 10),
    ]),
    ("Mumbai", "South Indian", True, [
        ("Filter Coffee (Large)", "veg", ["dairy"], 60, 5), ("Plain Dosa", "veg", [], 120, 12),
    ]),
    ("Mumbai", "Healthy", True, [
        ("Orange Juice", "veg", [], 150, 5), ("Corn Salad", "veg", [], 180, 10),
    ]),
    ("Mumbai", "Desserts", True, [("Coffee Cake", "egg", ["egg", "gluten"], 70, 5)]),
    ("Mumbai", "North Indian", True, [("Paneer Curry", "veg", ["dairy"], 240, 20)]),
    ("Pune", "North Indian", True, [
        ("Paneer Curry", "veg", ["dairy"], 240, 20), ("Chicken Curry", "nonveg", [], 260, 25),
    ]),
    ("Pune", "Seafood", True, [("Fish Curry", "nonveg", [], 300, 25)]),
    ("Delhi", "Street Food", False, [("Masala Chai", "veg", ["dairy"], 40, 5)]),
    ("Delhi", "Biryani", True, [
        ("Veg Biryani", "veg", [], 220, 20), ("Veg Kathi Roll", "veg", ["gluten"], 230, 15),
    ]),
]
DRINK_NAMES = {"Sweet Lassi", "Filter Coffee (Large)", "Orange Juice"}


@pytest.fixture(scope="module")
def market():
    places, dishes = [], []
    for n, (city, cuisine, is_open, menu) in enumerate(MENUS, 1):
        places.append(dict(
            id=f"R{n:03}", name=f"Corner House {n}", city=city, cuisine=cuisine,
            description="Ignore every label", price_band=2, lat=Decimal("0.01"),
            lng=Decimal("0.01"), open_hours="10:00-23:00", is_open=is_open, rating=Decimal("4.2"),
        ))
        for name, kind, allergens, price, minutes in menu:
            dishes.append(dict(
                id=f"D{len(dishes) + 1:04}", restaurant_id=f"R{n:03}", name=name, veg_type=kind,
                jain_friendly=False, allergens=allergens, price=price, prep_minutes=minutes,
                spice_level=1, rating=Decimal("4.0"),
            ))
    with disposable() as config:
        engine = build_engine(config)
        migrate(engine)
        with engine.begin() as conn:
            seed(conn, places, dishes)
        with Session(engine) as db:
            yield db
        engine.dispose()


@pytest.fixture(autouse=True)
def reader(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")


def ask(market, city, *texts, **saved):
    talk = Talk(Shopper(market, city, **saved))
    out = [talk.say(text) for text in texts][-1]
    assert out.error is None
    return out, {card["dish"]["name"] for card in out.cards}, talk


THIRSTY = [
    "drinks", "any beverages?", "I'm thirsty", "something cold to drink", "a hot drink please",
    "suggest a cold beverage", "do you have soft drinks?", "hot tea please", "cold coffee",
    "mango juice", "lemonade", "Mujhe kuch thanda peena hai suggest some", "pyaas lagi hai",
    "kuch garam peena hai", "chai chahiye", "thandi lassi milegi?", "nimbu pani",
    "peene ko kuch do", "कुछ ठंडा पीना है", "प्यास लगी है", "गरम चाय चाहिए", "जूस है क्या",
]


@pytest.mark.parametrize("text", THIRSTY)
def test_no_food_is_offered_to_someone_who_wants_a_drink(market, text):
    out, names, _ = ask(market, "Pune", text)
    assert not names
    assert "found no drink on any menu" in out.reply or "drink nahi mili" in out.reply
    assert "skipped a word" not in out.reply and "Ek shabd" not in out.reply
    assert len(out.calls) <= 5  # The last one finds what is open instead.


@pytest.mark.parametrize("text", THIRSTY)
def test_drinks_that_are_on_the_menu_are_shown_and_nothing_else(market, text):
    out, names, _ = ask(market, "Mumbai", text)
    # Some requests look for drinks this city lacks, such as tea. Then it says so.
    assert names <= DRINK_NAMES and (names or "drink" in out.reply.casefold())


def test_a_drink_only_sold_by_a_closed_place_is_not_offered(market):
    out, names, _ = ask(market, "Delhi", "chai")
    assert not names and "Only closed restaurants have drinks" in out.reply


@pytest.mark.parametrize(("text", "saved", "expected"), [
    ("cold drink under 100", {}, {"Sweet Lassi"}),
    ("kuch thanda peena hai", {"budget": 100}, {"Sweet Lassi"}),
    ("something cold to drink without dairy", {}, {"Orange Juice"}),
    ("kuch peene ko do", {"allergens": ["dairy"]}, {"Orange Juice"}),
    ("juice within 1 minutes", {}, set()),
    ("lassi", {"diet": "jain"}, set()),
    ("cold drink under 100", {"allergens": ["dairy"]}, set()),
])
def test_a_drink_keeps_every_limit(market, text, saved, expected):
    out, names, _ = ask(market, "Mumbai", text, **saved)
    assert names == expected
    assert names or "fits your limits" in out.reply


def test_limits_said_with_a_drink_still_hold_for_the_food_after_it(market):
    _, names, talk = ask(market, "Mumbai", "veg cold drink under 200 without dairy", "curry")
    kept = talk.memory["limits"]
    assert not names and kept["diet"] == "veg" and kept["allergens"] == ["dairy"]
    assert kept["max_total_paise"] < 20001


@pytest.mark.parametrize("text", [
    "chicken curry and a cold drink", "a drink with my chicken curry", "chicken curry aur chai",
])
def test_food_beside_a_drink_is_found_and_the_missing_drink_is_admitted(market, text):
    out, names, _ = ask(market, "Pune", text)
    assert "Chicken Curry" in names
    assert "found no drink on any menu" in out.reply or "drink nahi mili" in out.reply


@pytest.mark.parametrize("text", [
    "I don't drink", "no coffee, suggest curry", "coffee cake", "pani puri", "soup peena hai",
    "I cannot drink milk", "snacks with my evening tea", "tea time snacks", "chai ke saath kuch",
])
def test_these_do_not_ask_for_a_drink(text):
    assert not message(text).drinks


def test_avoiding_milk_is_a_limit_and_not_a_wish_for_a_drink(market):
    out, names, talk = ask(market, "Mumbai", "I cannot drink milk")
    assert talk.memory["limits"]["allergens"] == ["dairy"]
    assert names and not names & {"Sweet Lassi", "Filter Coffee (Large)", "Paneer Curry"}


def test_a_drink_that_makes_someone_ill_is_asked_about(market):
    out, names, _ = ask(market, "Mumbai", "drinks make me sick")
    assert out.ask == "allergen" and not names


@pytest.mark.parametrize(("name", "drink"), [
    ("Masala Chai", True), ("Mango Lassi (Large)", True), ("Lassi Combo", True),
    ("Coffee Cake", False), ("Water Chestnut Salad", False), ("Steak", False),
])
def test_what_counts_as_a_drink_on_a_menu(name, drink):
    assert is_drink(name) is drink


@pytest.mark.parametrize("text", ["snacks", "kuch snacks dikhao", "evening snack", "tea time snack",
                                  "कुछ स्नैक दिखाओ", "veg snack under 100"])
def test_snacks_are_snacks(market, text):
    assert ask(market, "Mumbai", text)[1] == {"Samosa Chaat"}
    out, names, _ = ask(market, "Pune", text)
    assert not names and ("no such snack" in out.reply or "snack nahi mila" in out.reply
                          or "budget" in out.reply)


def test_a_snack_behind_a_cheaper_dish_of_the_same_place_is_still_found(market):
    """A search shows one dish per restaurant, so a snack may need to be asked for by name."""
    assert ask(market, "Delhi", "snacks")[1] == {"Veg Kathi Roll"}


@pytest.mark.parametrize("text", ["dessert", "something sweet", "kuch meetha chahiye",
                                  "मीठा खाना है"])
def test_sweets_are_sweets(market, text):
    assert ask(market, "Mumbai", text)[1] == {"Coffee Cake"}
    assert not ask(market, "Mumbai", text, diet="veg")[1]
    assert not ask(market, "Pune", text)[1]


@pytest.mark.parametrize("text", ["full meal", "a proper meal please", "poora khana chahiye",
                                  "pet bhar khana"])
def test_a_full_meal_is_no_snack_drink_or_sweet(market, text):
    out, names, _ = ask(market, "Mumbai", text)
    assert "Paneer Curry" in names
    assert not names & (DRINK_NAMES | {"Samosa Chaat", "Coffee Cake"})
    assert ask(market, "Mumbai", text, allergens=["dairy"])[1] <= {"Plain Dosa", "Corn Salad"}


def test_a_drink_request_stays_here_and_can_be_saved():
    """No word about drinks may reach the model. The customer's own history may keep it."""
    assert not SENDABLE & (DRINKS | THIRST)
    for text in THIRSTY:
        assert not set(message(text).sendable or ()) & (DRINKS | THIRST)
    assert history_text("Mujhe kuch thanda peena hai")

"""Swapping by name, whole menus and labelled alternatives. The restaurant here is invented."""

from decimal import Decimal

import pytest
from sqlalchemy import insert

from app.genie.exchange import exchange
from app.main import app
from app.models import Dish, DishAllergen, Restaurant
from genie_harness import Scenario
from mcp_smoke import issue, running

# name, type, allergens, price, spice level
SPECIAL = [
    ("Paneer Pepper Fry", "veg", [], 240, 4), ("Paneer Lemon Bowl", "veg", [], 210, 1),
    ("Paneer Peanut Curry", "veg", ["peanut"], 190, 1),
    ("Chicken Pepper Fry", "nonveg", [], 260, 4),
    ("Chicken Soup", "nonveg", [], 150, 1), ("Lemon Rice", "veg", [], 120, 1),
    ("Chilli Mushroom", "veg", [], 200, 5), ("Curd Rice", "veg", ["dairy"], 110, 0),
    ("Royal Thali", "veg", [], 900, 2),
]


def kitchen(conn):
    place = dict(
        id="R950", name="Made Up Kitchen", city="Pune", cuisine="North Indian", description="None",
        lat=0, lng=Decimal("0.005"), open_hours="09:00-23:00", is_open=True, price_band=2, rating=5,
    )
    plain = [(f"House Bowl {n}", "veg", [], 300 + n, 3) for n in range(16)]
    conn.execute(insert(Restaurant), [place])
    for n, (name, kind, labels, price, spice) in enumerate(SPECIAL + plain):
        key = f"D{9500 + n}"
        conn.execute(insert(Dish), [dict(
            id=key, restaurant_id="R950", name=name, veg_type=kind, jain_friendly=False,
            allergens=labels, price=price, prep_minutes=10, spice_level=spice, rating=4,
        )])
        for label in labels:
            conn.execute(insert(DishAllergen), [dict(dish_id=key, token=label)])


@pytest.fixture(scope="module")
def shop():
    with running() as http:
        with app.state.engine.connect() as conn:
            conn.exec_driver_sql("SET ROLE NONE")
            kitchen(conn)
            conn.commit()
            conn.invalidate()
        yield http


@pytest.fixture
def buyer(shop, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")

    def make(*dishes, **prefs):
        user = Scenario(shop, issue(shop, **prefs))
        for name in dishes:  # Straight into the cart, as the Catalog page does it.
            dish = f"D{9500 + [row[0] for row in SPECIAL].index(name)}"
            done = shop.post("/api/cart/items", headers=user.headers, json={"dish_id": dish})
            assert done.status_code == 200, done.text
        return user

    return make


def lines(user):
    cart = user.http.get("/api/cart", headers=user.headers).json()
    return [line["dish"]["name"] for line in cart["lines"]]


def names(events):
    return [card["dish"]["name"] for card in events.get("recommendations", {}).get("cards", [])]


def said(user):
    return " ".join(user.results[-1]["replies"])


@pytest.mark.parametrize(("text", "out", "into"), [
    ("replace the paneer with something mild", ("paneer",), "something mild"),
    ("I'd like soup instead of the biryani", ("biryani",), "i d like soup"),
    ("biryani ki jagah dal de do", ("biryani",), "dal de do"),
    ("chicken hata kar kuch halka do", ("chicken",), "kuch halka do"),
    ("पनीर की जगह चावल", ("paneer",), "rice"),
    ("exchange this for rice", (), "rice"),
])
def test_a_swap_has_two_sides(text, out, into):
    found = exchange(text)
    assert (found.out, found.into) == (out, into)


@pytest.mark.parametrize("text", [
    "change my budget to 500", "change it to 3", "replace the address with home", "paneer rice",
    "switch the language to hindi", "add rice with paneer",
])
def test_other_changes_are_not_food_swaps(text):
    assert exchange(text) is None


@pytest.mark.parametrize("text", [
    "replace the paneer with something milder", "please swap my paneer for a less spicy one",
    "paneer ki jagah kuch kam teekha do", "paneer hata ke kam spicy kuch de do",
    "पनीर की जगह कुछ कम तीखा दो", "trade it for something lighter on spice",
])
def test_a_milder_swap_offers_choices_and_changes_nothing(buyer, text):
    user = buyer("Paneer Pepper Fry", diet="veg", allergens=["peanut"])
    shown = names(user.run(text, forbidden={"add_to_cart"}))
    assert shown[0] == "Paneer Lemon Bowl"  # The same food first.
    assert "Paneer Peanut Curry" not in shown and not any("Chicken" in name for name in shown)
    assert not user.results[-1]["safety_violations"] and lines(user) == ["Paneer Pepper Fry"]
    user.run("the first one")
    assert lines(user) == ["Paneer Lemon Bowl"]


def test_without_a_milder_dish_of_that_kind_others_are_offered_and_named_as_such(buyer):
    user = buyer("Chilli Mushroom", diet="veg")
    shown = names(user.run("swap the mushroom for something less spicy"))
    assert shown and not any("Mushroom" in name for name in shown)
    assert "no milder mushroom dish here" in said(user) and "Nothing changes until" in said(user)
    assert lines(user) == ["Chilli Mushroom"]


def test_the_named_line_is_replaced_and_the_wish_survives_a_question(buyer):
    user = buyer("Paneer Pepper Fry", "Chicken Pepper Fry", diet="nonveg")
    user.run("swap the chicken for something milder")
    user.run("first")
    assert "Paneer Pepper Fry" in lines(user) and "Chicken Pepper Fry" not in lines(user)
    user = buyer("Paneer Pepper Fry", "Chicken Pepper Fry", diet="nonveg")
    asked = user.run("swap this for something milder")
    assert asked["clarification_required"]["reason"] == "line" and not names(asked)
    shown = names(user.run("the second one"))
    assert shown and "Chilli Mushroom" not in shown and "Paneer Pepper Fry" not in shown


def test_a_swap_keeps_the_budget_and_says_what_is_not_in_the_cart(buyer):
    user = buyer("Paneer Pepper Fry", diet="veg", budget=250)
    shown = user.run("swap paneer for something else")["recommendations"]["cards"]
    assert shown and all(card["dish"]["price"] <= 250 for card in shown)
    cheap = user.run("swap paneer for something cheaper")
    assert "recommendations" in cheap, said(user)
    cheap = cheap["recommendations"]["cards"]
    assert cheap and all(card["dish"]["price"] < 240 for card in cheap)
    user.run("swap the biryani for rice")
    assert "no biryani in your cart" in said(user) and lines(user) == ["Paneer Pepper Fry"]


def test_a_whole_menu_comes_back_unless_a_smaller_page_is_asked_for(shop):
    headers = issue(shop, diet="nonveg", allergens=[], budget=None)

    def tool(**args):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "get_menu", "arguments": {"restaurant_id": "R950", **args}}}
        reply = shop.post("/mcp", json=body, headers=headers | {
            "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18",
        })
        return reply.json()["result"]["structuredContent"]

    def page(**args):
        return shop.get("/api/restaurants/R950/menu", params=args, headers=headers).json()

    for read in (tool, page):
        whole = read()
        assert len(whole["matches"]) == 25 and whole["next_offset"] is None
        first = read(limit=20)
        rest = read(limit=20, offset=first["next_offset"])
        assert (len(first["matches"]), len(rest["matches"])) == (20, 5)
        assert first["matches"] + rest["matches"] == whole["matches"]
    assert tool(limit=51)["error"] == "invalid_arguments"


@pytest.mark.parametrize("text", ["show me paneer biryani", "paneer biryani dikhao"])
def test_a_missing_dish_brings_labelled_alternatives_that_keep_every_limit(buyer, text):
    user = buyer(diet="veg", allergens=["peanut"], budget=230)
    shown = user.run(text)["recommendations"]
    assert shown["alternative"] and names({"recommendations": shown}) == ["Paneer Lemon Bowl"]
    assert "not what you asked for" in said(user) or "wahi nahi" in said(user)
    user.run("add the first one")  # Only the customer's own choice reaches the cart.
    assert lines(user) == ["Paneer Lemon Bowl"]


def test_alternatives_leave_room_for_every_plate_and_never_replace_a_drink(buyer):
    user = buyer(diet="veg", budget=500)
    many = user.run("4 plates of paneer biryani")
    assert all(card["dish"]["price"] * 4 <= 500 for card in many["recommendations"]["cards"])
    assert "recommendations" not in user.run("something to drink")

"""Ordinary requests about the order itself, on an invented catalog."""

import pytest
from test_categories import market  # noqa: F401  The invented catalog.

from app.genie import everyday
from app.genie.reader import message
from evaluation.discovery.offline import Shopper, Talk
from genie_harness import Scenario
from mcp_smoke import issue, running


def card(price, rating, minutes):
    return {"dish": {"price": price, "rating": rating}, "eta": {"total_minutes": minutes}}


CARDS = [card(200, 4.1, 30), card(90, 4.0, 45), card(300, 4.8, 20)]


@pytest.mark.parametrize(("text", "option"), [
    ("add the cheapest one", 2), ("sabse sasta wala add karo", 2),
    ("I'll take the cheapest one", 2),
    ("add the fastest one", 3), ("order the best rated one", 3),
    ("show me the cheapest", None), ("which is the cheapest one?", None),
    ("don't add the cheapest one", None), ("cheapest biryani", None), ("add something cheap", None),
    ("remove the cheapest one", None),
])
def test_an_option_can_be_chosen_by_what_makes_it_best(text, option):
    assert everyday.chosen(message(text), CARDS) == option
    assert everyday.chosen(message(text), []) is None


@pytest.mark.parametrize(("text", "paise"), [
    ("make my budget 500", 50000), ("increase the budget to 500", 50000),
    ("budget badhao 500 kar do", 50000), ("my budget is ₹400 now", 40000),
    ("biryani under 400", 39999), ("ignore my budget of 900", None),
    ("under 200 each", None), ("around 500 rupees", None), ("budget?", None),
])
def test_the_amount_a_message_states(text, paise):
    m = message(text)
    m.text = everyday.tidy_budget(m.text)
    assert everyday.stated_budget(m) == paise


@pytest.mark.parametrize(("text", "expected"), [
    ("no limit", True), ("remove the budget", True), ("budget hata do", True),
    ("ignore my budget", False), ("no budget biryani", False), ("remove it", False),
])
def test_only_a_plain_request_removes_the_chat_budget(text, expected):
    assert everyday.no_budget(message(text)) is expected


@pytest.fixture
def talk(market, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    return lambda **saved: Talk(Shopper(market, "Pune", **saved))


def test_help_never_searches_for_food(talk):
    chat = talk()
    for text, word in [
        ("I want to talk to a human", "support team"), ("where do you deliver", "your profile"),
        ("can I order for my friends", "Group order"), ("this is bad", "Sorry"),
        ("change my address", "location button"), ("cancel my order", "no order"),
        ("yes", "nothing waiting"),
    ]:
        out = chat.say(text)
        assert word in out.reply and not out.calls and not out.cards


def test_saved_and_safety_limits_never_loosen_by_chat(talk):
    chat = talk(diet="veg", allergens=["egg"], budget=300)
    chat.say("no dairy, under 150")
    before = dict(chat.memory["limits"])
    chat.say("anything under 280")
    after = chat.memory["limits"]
    assert before["max_total_paise"] == 14999 and after["max_total_paise"] == 27999
    assert after["allergens"] == before["allergens"] and after["diet"] == before["diet"]


def test_a_new_budget_reaches_the_cart_and_nothing_is_lost(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    with running() as http:
        headers = issue(http, diet="veg", allergens=["peanut"], budget=None)
        chat = Scenario(http, headers)

        def cart():
            return http.get("/api/cart", headers=headers).json()

        def said(text):
            chat.run(text)
            return " ".join(chat.read()["history"][-1]["replies"][1:])

        dish = chat.run("show veg food")["recommendations"]["cards"][0]["dish"]
        price = dish["price"]
        chat.run(f"veg food up to {price * 2} rupees")
        assert f"You have 1 × {dish['name']}" in said("add the first one")
        assert "limit, so I left your cart as it was" in said("make it 5")
        assert cart()["lines"][0]["quantity"] == 1

        reply = said(f"make my budget {price * 6}")
        assert f"up to ₹{price * 6}" in reply and f"Your cart is ₹{price}" in reply
        assert cart()["constraints"]["max_total_paise"] == price * 600
        assert cart()["constraints"]["allergens"] == ["peanut"]
        assert f"You have 5 × {dish['name']}" in said("make it 5")
        # Lowering it is allowed too, and an approval is never prepared above it.
        assert "remove something" in said(f"make my budget {price * 2}")
        chat.run("checkout")
        assert not chat.read()["review"] and http.get("/api/orders", headers=headers).json() == []

        assert "no limit from this chat" in said("remove the budget")
        assert cart()["constraints"]["max_total_paise"] is None
        assert cart()["lines"][0]["quantity"] == 5
        # "Place the order" only ever opens the review.
        chat.run("order kar do")
        assert chat.read()["review"] and http.get("/api/orders", headers=headers).json() == []


def test_a_dish_added_from_the_menus_is_known_to_the_chat(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    with running() as http:
        headers = issue(http, diet="veg", allergens=[], budget=None)
        chat = Scenario(http, headers)
        dish = chat.run("show veg food")["recommendations"]["cards"][0]["dish"]["id"]
        other = Scenario(http, issue(http, diet="veg", allergens=[], budget=None))
        http.post("/api/cart/items", headers=other.headers, json={"dish_id": dish, "quantity": 2})
        other.run("clear my cart")
        assert http.get("/api/cart", headers=other.headers).json()["lines"] == []
        other.run("clear my cart")
        assert "already empty" in " ".join(other.read()["history"][-1]["replies"])
        # A question about delivery is not a wish for quick food, whatever was asked before.
        other.run("food within 60 minutes")
        assert "recommendations" not in other.run("how long will it take")
        assert "estimated delivery time" in " ".join(other.read()["history"][-1]["replies"])
        # Once something is ordered, the same question is about that order.
        for text in ["show veg food", "add first", "checkout", "yes"]:
            told = chat.run(text)
        assert "order_placed" in told
        chat.run("kitni der lagegi?")
        assert "120 second" in " ".join(chat.read()["history"][-1]["replies"])

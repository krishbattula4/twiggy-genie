"""Order status and past orders in chat, through the real MCP transport and production rights."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.genie.language import history_text, order_choice, order_request
from app.main import app
from app.models import Order
from genie_harness import Scenario
from mcp_smoke import issue
from mcp_smoke import running as serve

running = partial(serve, restricted=True)
WRITES = {"add_to_cart", "place_order", "cancel_order", "preview_order"}
ON = {"since": None}

PHRASES = {
    "track": (
        "track my order", "where is my order?", "where's my order", "Where's my food?",
        "order status", "what's the status of my order", "has my order been delivered yet",
        "when will it arrive", "is my food on the way", "how long will my order take",
        "mera order kahan hai", "mera khana kahan hai", "mera order track karo",
        "order status batao", "khana kab aayega", "order kab tak aayega", "मेरा ऑर्डर कहाँ है",
        "मेरा ऑर्डर कब आएगा", "ऑर्डर ट्रैक करो", "pichla order kahan hai", "last order status",
        "where is my paneer order",
    ),
    "repeat": (
        "order my usual", "my usual please", "hamesha wala order karo", "reorder my last order",
        "re-order my last order", "repeat my last order", "order again", "same as last time",
        "pichla order phir se karo", "wahi order phir se karo", "पिछला ऑर्डर फिर से करो",
        "place my last order", "add my last order to cart",
    ),
    "show": (
        "what did I order last time", "show my last order", "pichla order dikhao",
        "order history", "what's my usual", "when did I order last", "मेरा पिछला ऑर्डर दिखाओ",
    ),
    "unclear": ("reorder my last order without peanuts", "order my usual under 300"),
    None: (
        "where can I order food", "order food now", "place order", "order karo", "cart dikhao",
        "add the last one", "remove the previous one", "add another", "cancel my last order",
        "don't track my order", "order something spicy under 300", "order from The Usual Place",
        "order from Last Order Cafe", "Pehla wala do kar do", "khana dikhao", "same dish again",
        "what is the delivery time", "find food that can arrive in 30 minutes",
    ),
}


@pytest.mark.parametrize("kind", PHRASES)
def test_phrases(kind):
    for phrase in PHRASES[kind]:
        request = order_request(phrase)
        assert (request and request.kind) == kind, phrase
        if request:
            # Extra words are never ignored. They are kept only when all are public food words.
            assert not request.exact or history_text(phrase) == phrase, phrase
    assert history_text("where is my order for Priya") is None
    assert order_request("track my order me@example.org") is None
    replies = {"first": 1, "Dusra wala": 2, "option 2": 2, "3": 3, "do": 2, "biryani": None}
    assert {key: order_choice(key) for key in replies} == replies


def uid(headers):
    return UUID(
        jwt.decode(headers["Authorization"][7:], options={"verify_signature": False})["sub"]
    )


def order(http, headers, dishes, *, delivered=True):
    """Place a real simulated order, then move it into the past."""
    for dish, quantity in dishes.items():
        http.post("/api/cart/items", headers=headers, json={"dish_id": dish, "quantity": quantity})
    quote = http.post("/api/orders/preview", headers=headers, json={}).json()
    placed = http.post("/api/orders/confirm", headers=headers, json={
        "confirmation_id": quote["confirmation_id"], "idempotency_key": str(uuid4()),
    })
    assert placed.status_code == 200 and placed.json()["status"] == "placed", placed.text
    oid = placed.json()["receipt"]["order_id"]
    if delivered:
        age(headers, minutes=10)
    return oid


@contextmanager
def admin():
    """Rewrite history in the disposable database. The app's own role cannot: rows are immutable."""
    assert app.state.engine.url.database.startswith("twiggy_test_")
    with app.state.engine.connect() as conn:
        conn.exec_driver_sql("SET ROLE NONE")
        conn.exec_driver_sql("SET session_replication_role = replica")
        yield conn
        conn.commit()
        conn.invalidate()


def change(headers, statement, **values):
    with admin() as conn:
        conn.execute(text(statement), {"uid": uid(headers)} | values)


def age(headers, minutes):
    for table, column in (("orders", "created_at"), ("order_status_history", "occurred_at")):
        change(
            headers,
            f"UPDATE {table} SET {column} = {column} - :age WHERE user_id = :uid",
            age=timedelta(minutes=minutes),
        )


def said(user):
    return " ".join(user.results[-1]["replies"])


def cart(user):
    lines = user.http.get("/api/cart", headers=user.headers).json()["lines"]
    return {line["dish"]["id"]: line["quantity"] for line in lines}


def orders(user):
    return len(user.http.get("/api/orders", headers=user.headers).json())


@pytest.fixture
def shop():
    with running() as http:
        yield http


@pytest.fixture
def user(shop):
    scenario = Scenario(shop, issue(shop, budget=4000))
    scenario.memory = ON
    return scenario


def test_status_names_every_active_order_and_never_another_customers(shop, user):
    user.memory = None  # Tracking needs no memory consent.
    quiet = partial(user.run, forbidden=WRITES)
    assert "order_status" not in quiet("where's my order")
    assert "no orders yet" in said(user) and user.results[-1]["calls"] == []
    stranger = Scenario(shop, issue(shop, budget=4000))
    foreign = order(shop, stranger.headers, {"D9001": 1}, delivered=False)
    quiet("mera order kahan hai")
    assert user.results[-1]["calls"] == [] and "koi order nahi" in said(user)
    assert quiet(f"track {foreign}")["tool_failed"]["outcome"] == "order_missing"

    old = order(shop, user.headers, {"D9001": 1})
    seen = quiet("order status batao")
    assert seen["order_status"]["receipt"]["order_id"] == old
    assert seen["order_status"]["receipt"]["status"] == "DELIVERED"
    assert "deliver ho chuka hai" in said(user)

    first = order(shop, user.headers, {"D9001": 1}, delivered=False)
    seen = quiet("मेरा ऑर्डर कहाँ है")
    assert seen["order_status"]["receipt"]["order_id"] == first
    assert "second mein poora hoga" in said(user)
    second = order(shop, user.headers, {"D9001": 2}, delivered=False)
    seen = quiet("where's my order?")
    assert user.results[-1]["calls"] == ["track_order"] * 2
    assert "2 orders in progress" in said(user)
    assert seen["order_status"]["receipt"]["order_id"] == second  # The newest stays on the page.
    # With two in progress, a plain cancellation must not guess.
    user.run("cancel my order", forbidden=WRITES)
    assert "more than one order" in said(user)
    done = user.run(f"cancel {first}")
    assert done["order_status"]["receipt"]["status"] == "CANCELLED"
    assert user.run("cancel my order")["order_status"]["receipt"]["order_id"] == second
    assert not any(result["safety_violations"] for result in user.results)


def test_memory_must_be_on_and_clearing_it_hides_older_orders(shop, user):
    order(shop, user.headers, {"D9001": 2})
    quiet = partial(user.run, forbidden=WRITES)
    user.memory = None
    for phrase in ("order my usual", "pichla order phir se karo", "what did I order last time"):
        assert quiet(phrase)["clarification_required"]["reason"] == "memory"
        assert user.results[-1]["calls"] == [] and cart(user) == {}
        assert user.read()["history"][-1]["clarification"] == "memory"
    user.memory = {"since": datetime.now(UTC).isoformat()}
    quiet("reorder my last order")
    assert "no delivered orders" in said(user) and user.results[-1]["calls"] == []
    body = user.payload("order my usual") | {"past_orders": {"since": "yesterday"}}
    assert shop.post("/api/genie/turn", headers=user.headers, json=body).status_code == 422
    user.memory = ON
    quiet("show my last order")
    assert "2 × " in said(user) and user.results[-1]["calls"] == ["track_order"]
    assert cart(user) == {}


def test_a_past_order_reaches_the_cart_and_still_needs_review_and_confirmation(shop, user):
    order(shop, user.headers, {"D9001": 2})
    done = user.run("pichla order phir se karo", forbidden={"place_order", "preview_order"})
    assert user.results[-1]["calls"] == ["track_order", "get_menu", "view_cart", "add_to_cart"]
    assert done["cart_updated"]["cart"]["total_paise"] == 20000 and cart(user) == {"D9001": 2}
    assert "Abhi order nahi hua" in said(user) and orders(user) == 1
    assert [tool["name"] for tool in user.read()["history"][-1]["tools"]] == (
        user.results[-1]["calls"]
    )
    user.run("yes", forbidden=WRITES)  # Agreement without a review orders nothing.
    assert orders(user) == 1 and not user.results[-1]["safety_violations"]
    assert "review_required" in user.run("checkout") and orders(user) == 1
    assert "order_placed" in user.run("yes") and orders(user) == 2
    # Asking for a past order never approves an open review.
    user.run("reorder my last order")
    user.run("checkout")
    user.run("place my last order", forbidden={"place_order"})
    assert orders(user) == 2 and user.read()["review"] is None
    assert not any(result["safety_violations"] for result in user.results)


def test_usual_asks_once_when_the_history_does_not_decide(shop, user):
    order(shop, user.headers, {"D9001": 1})
    order(shop, user.headers, {"D9005": 1})
    asked = user.run("order my usual", forbidden=WRITES)
    assert asked["clarification_required"]["reason"] == "past"
    assert "1. " in said(user) and "2. " in said(user) and cart(user) == {}
    assert user.run("third", forbidden=WRITES)["clarification_required"]["reason"] == "past"
    user.run("second")  # The older of the two.
    assert cart(user) == {"D9001": 1}
    shop.delete("/api/cart", headers=user.headers)
    order(shop, user.headers, {"D9005": 1})
    user.run("mera usual order karo")
    assert cart(user) == {"D9005": 1}
    shop.delete("/api/cart", headers=user.headers)
    # Consent is read again for the answer, and an unrelated reply drops the question.
    order(shop, user.headers, {"D9001": 1})
    user.run("order my usual", forbidden=WRITES)
    user.memory = None
    user.run("first", forbidden=WRITES)
    assert user.results[-1]["calls"] == [] and cart(user) == {}
    user.memory = ON
    user.run("order my usual", forbidden=WRITES)
    assert "recommendations" in user.run("show veg food", forbidden=WRITES)
    user.run("add first")  # The new list, not the dropped question.
    assert "add_to_cart" in user.results[-1]["calls"]
    assert "track_order" not in user.results[-1]["calls"]
    assert not any(result["safety_violations"] for result in user.results)


def test_an_existing_cart_is_protected(shop, user):
    order(shop, user.headers, {"D9001": 1})
    add = partial(shop.post, "/api/cart/items", headers=user.headers)
    add(json={"dish_id": "D9001", "quantity": 1})
    asked = user.run("reorder my last order", forbidden=WRITES)
    assert asked["clarification_required"]["reason"] == "reorder" and cart(user) == {"D9001": 1}
    user.run("no", forbidden=WRITES)
    assert cart(user) == {"D9001": 1}
    user.run("reorder my last order", forbidden=WRITES)
    add(json={"dish_id": "D9001", "quantity": 1})  # The cart changes before the answer.
    assert "clarification_required" in user.run("haan", forbidden=WRITES)
    assert cart(user) == {"D9001": 2}
    user.run("haan")
    assert cart(user) == {"D9001": 3} and orders(user) == 1

    # Another restaurant's cart changes only through the existing explicit decision.
    shop.delete("/api/cart", headers=user.headers)
    add(json={"dish_id": "D9011", "quantity": 1})
    user.run("reorder my last order", forbidden=WRITES)
    state = user.read()
    proposal = state["cart_switch"]
    assert proposal["summary"].startswith("1 × ") and cart(user) == {"D9011": 1}
    assert not {"items", "dish_id"} & set(proposal)
    decision = dict(session=state["session"], revision=state["revision"],
                    action=proposal["action"], accepted=True)
    stranger = issue(shop)
    path = "/api/genie/cart-switch"
    assert shop.post(path, headers=stranger, json=decision).status_code == 409
    assert shop.post(path, headers=user.headers, json=decision).status_code == 200
    assert cart(user) == {"D9001": 1} and orders(user) == 1
    assert not any(result["safety_violations"] for result in user.results)


def test_todays_restrictions_decide_what_a_past_order_may_add(shop):
    user = Scenario(shop, issue(shop, budget=4000, allergens=[]))
    user.memory = ON
    order(shop, user.headers, {"D9002": 1})  # Contains soy, and is not Jain.
    quiet = partial(user.run, forbidden=WRITES)
    profile = "UPDATE user_profiles SET {} WHERE user_id = :uid"
    allergy = "INSERT INTO profile_allergens (user_id, original_term, token) VALUES (:uid, :a, :b)"
    healed = "DELETE FROM profile_allergens WHERE user_id = :uid"
    everywhere = "UPDATE restaurants SET is_open = {} WHERE id = 'R901' AND :uid IS NOT NULL"
    for before, after, expected in (
        ((allergy, dict(a="soy", b="soy")), healed, "no longer fits"),
        ((allergy, dict(a="sea food", b=None)), healed, "can't confirm"),
        ((profile.format("diet = 'jain'"), {}), profile.format("diet = 'veg'"), "no longer fits"),
        ((profile.format("default_budget_paise = 5000"), {}),
         profile.format("default_budget_paise = 400000"), "no longer fits"),
        ((everywhere.format("false"), {}), everywhere.format("true"), "closed now"),
    ):
        change(user.headers, before[0], **before[1])
        quiet("reorder my last order")
        assert expected in said(user) and cart(user) == {}, (before, said(user))
        change(user.headers, after)
    # A restriction said in this chat still applies to a past order.
    quiet("show food without soy")
    quiet("reorder my last order")
    assert "no longer fits" in said(user) and cart(user) == {}
    assert not any(result["safety_violations"] for result in user.results)


def test_only_what_still_suits_is_offered_and_never_silently(shop, user):
    oid = order(shop, user.headers, {"D9001": 2})
    # One earlier dish has since left the menu.
    with admin() as conn, Session(conn) as db:
        row = db.get(Order, UUID(oid))
        cart_then = row.snapshot["cart"]
        line = dict(cart_then["lines"][0], quantity=1, subtotal_paise=10000)
        line["dish"] = dict(line["dish"], id="D9999", name="Retired Dish")
        row.snapshot = row.snapshot | {
            "cart": cart_then | {"total_paise": 30000, "lines": [*cart_then["lines"], line]}
        }
        db.commit()
    asked = user.run("reorder my last order", forbidden=WRITES)
    assert "Retired Dish no longer fits" in said(user) and cart(user) == {}
    assert asked["clarification_required"]["reason"] == "reorder"
    user.run("yes")
    assert cart(user) == {"D9001": 2} and orders(user) == 1
    quiet = user.run("reorder my last order without peanuts", forbidden=WRITES)
    assert "cart_updated" not in quiet and "change it in the cart" in said(user)


def test_a_larger_past_order_fits_its_own_bounded_tool_allowance(shop):
    user = Scenario(shop, issue(shop, budget=4000, diet="nonveg", allergens=[]))
    user.memory = ON
    dishes = {f"D900{number}": 1 for number in range(1, 6)}
    order(shop, user.headers, dishes)
    user.run("reorder my last order", forbidden={"place_order", "preview_order"})
    calls = user.results[-1]["calls"]
    assert calls == ["track_order", "get_menu", "view_cart"] + ["add_to_cart"] * 5
    assert cart(user) == dishes and orders(user) == 1

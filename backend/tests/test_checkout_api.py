"""Customer cart checkout through the public REST endpoint."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from market_helpers import Customer
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from test_commerce import market  # noqa: F401 - module fixture with a disposable catalog

from app.models import Confirmation, Dish, Order


@pytest.fixture
def shopper(client, market):  # noqa: F811
    return Customer(client, market, regular=True)


def review(user, quantity=1):
    user.request("POST", "/addresses/simulated")
    assert user.add(quantity=quantity).status_code == 200
    quote = user.preview()
    assert quote.status_code == 200
    return quote.json()


def confirm(user, code, challenge=None, key=None, **extra):
    body = {"confirmation_id": code, "idempotency_key": str(key or uuid4())} | extra
    if challenge:
        body["second_challenge"] = challenge
    return user.request("POST", "/orders/confirm", json=body)


def orders(user):
    with Session(user.engine) as db:
        return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user.uid))


def test_single_approval_places_once_and_replays(shopper):
    quote = review(shopper)
    assert quote["approvals_required"] == 1 and orders(shopper) == 0
    key = uuid4()
    first = confirm(shopper, quote["confirmation_id"], key=key)
    assert first.status_code == 200 and first.json()["status"] == "placed"
    assert first.json()["receipt"]["status"] == "PLACED"
    assert confirm(shopper, quote["confirmation_id"], key=key).json() == first.json()
    again = confirm(shopper, quote["confirmation_id"])
    assert again.status_code == 409 and again.json()["error"] == "confirmation_used"
    assert orders(shopper) == 1 and shopper.request("GET", "/cart").json()["lines"] == []


def test_exact_threshold_needs_one_approval(shopper):
    quote = review(shopper, 20)
    assert quote["cart"]["total_paise"] == 200000
    assert confirm(shopper, quote["confirmation_id"]).json()["status"] == "placed"


def test_high_value_needs_a_separate_second_approval(shopper):
    quote = review(shopper, 21)
    code, key = quote["confirmation_id"], uuid4()
    assert quote["approvals_required"] == 2
    first = confirm(shopper, code, key=key).json()
    assert first["status"] == "second_approval_required" and orders(shopper) == 0
    # A lost response or a repeated first click can never become the second approval.
    assert confirm(shopper, code, key=key).json() == first
    assert confirm(shopper, code).json() == first and orders(shopper) == 0
    wrong = confirm(shopper, code, "0" * 64)
    assert wrong.status_code == 409 and wrong.json()["error"] == "second_approval_required"
    placed = confirm(shopper, code, first["second_challenge"])
    assert placed.json()["status"] == "placed" and orders(shopper) == 1


def test_challenge_cannot_skip_the_first_approval(shopper):
    code = review(shopper, 21)["confirmation_id"]
    skipped = confirm(shopper, code, "0" * 64)
    assert skipped.status_code == 409 and skipped.json()["error"] == "approval_required"
    assert orders(shopper) == 0


def test_concurrent_confirmations_place_one_order(shopper):
    code = review(shopper)["confirmation_id"]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: confirm(shopper, code).status_code, range(4)))
    assert sorted(results) == [200, 409, 409, 409] and orders(shopper) == 1


def test_changed_cart_expiry_price_and_other_customers_are_refused(shopper, client, market):  # noqa: F811
    code = review(shopper)["confirmation_id"]
    other = Customer(client, market, regular=True)
    assert confirm(other, code).json()["error"] == "confirmation_missing"
    shopper.add()
    assert confirm(shopper, code).json()["error"] == "quote_changed"

    code = shopper.preview().json()["confirmation_id"]
    with Session(market) as db:
        db.execute(update(Dish).where(Dish.id == "D9001").values(price=101))
        db.commit()
    try:
        assert confirm(shopper, code).json()["error"] == "quote_changed"
    finally:
        with Session(market) as db:
            db.execute(update(Dish).where(Dish.id == "D9001").values(price=100))
            db.commit()

    code = shopper.preview().json()["confirmation_id"]
    with Session(market) as db:
        db.execute(
            update(Confirmation)
            .where(Confirmation.id == code)
            .values(
                created_at=Confirmation.created_at - timedelta(minutes=6),
                expires_at=Confirmation.expires_at - timedelta(minutes=6),
            )
        )
        db.commit()
    assert confirm(shopper, code).json()["error"] == "confirmation_expired"
    assert orders(shopper) == orders(other) == 0


def test_strict_input_and_authentication(shopper, client):
    code = review(shopper)["confirmation_id"]
    for extra in ({"total_paise": 1}, {"approved": True}, {"user_id": str(shopper.uid)}):
        assert confirm(shopper, code, **extra).status_code == 422
    assert confirm(shopper, "short").status_code == 422
    body = {"confirmation_id": code, "idempotency_key": str(uuid4())}
    assert client.post("/api/orders/confirm", json=body).status_code == 401
    assert shopper.request("POST", "/auth/logout").status_code == 204
    assert confirm(shopper, code).status_code == 401 and orders(shopper) == 0

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from market_helpers import PREFS, Customer
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.commerce.checkout import approve, place
from app.commerce.contracts import Receipt
from app.commerce.orders import ACCELERATED, STEPS, Simulation, track
from app.commerce.policy import compatible, distance
from app.db import build_engine
from app.models import Address, Cart, Confirmation, Dish, Order, OrderItem, Restaurant, StatusEvent
from fixtures_catalog import synthetic
from testing import disposable, migrate


@pytest.fixture(scope="module", autouse=True)
def market(engine):
    with disposable() as config, pytest.MonkeyPatch.context() as patch:
        patch.setenv("POSTGRES_DB", config.database)
        patch.setenv("COMMERCE_APPROVAL_KEY", secrets.token_hex(48))
        db = build_engine(config)
        try:
            migrate(db)
            with db.begin() as c:
                synthetic(c)
            yield db
        finally:
            db.dispose()


@pytest.fixture
def buyer(client, market):
    return Customer(client, market)


def error(result, code):
    assert result.status_code >= 400 and result.json()["error"] == code


def test_restaurant_switch_is_atomic_versioned_and_replayable(client, market):
    buyer = Customer(client, market, diet="veg", allergens=["peanut"], budget=500)
    assert buyer.add("D9001", 2, limits={"max_total_paise": 25000}).status_code == 200
    old = buyer.request("GET", "/cart").json()
    quote = buyer.preview().json()["confirmation_id"]
    guard = {"cart_id": old["cart_id"], "expected_version": old["version"],
             "idempotency_key": secrets.token_hex(16), "dish_id": "D9011", "restaurant_id": "R902"}
    assert buyer.add("D9011").json()["error"] == "different_restaurant"
    for change, reason in [({"dish_id": "D9012"}, "allergen_conflict"),
                           ({"dish_id": "D9021", "restaurant_id": "R903"}, "closed"),
                           ({"expected_version": old["version"] - 1}, "cart_changed")]:
        error(buyer.request("POST", "/cart/switch", json=guard | change), reason)
        assert buyer.request("GET", "/cart").json() == old
    with Session(market) as session:
        assert session.get(Confirmation, quote).state == "pending"
    switched = buyer.request("POST", "/cart/switch", json=guard).json()
    assert switched["restaurant"]["id"] == "R902" and switched["total_paise"] == 10000
    assert switched["version"] == old["version"] + 1
    assert switched["constraints"]["max_total_paise"] == 25000
    assert buyer.request("POST", "/cart/switch", json=guard).json() == switched
    with Session(market) as session:
        assert session.get(Confirmation, quote).state == "void"


def test_reorder_is_atomic_versioned_and_replayable(client, market):
    buyer = Customer(client, market, diet="veg", allergens=["peanut"], budget=500)
    assert buyer.add("D9001", 2, limits={"max_total_paise": 45000}).status_code == 200
    old = buyer.request("GET", "/cart").json()
    quote = buyer.preview().json()["confirmation_id"]
    base = {
        "cart_id": old["cart_id"],
        "expected_version": old["version"],
        "restaurant_id": "R902",
        "items": [{"dish_id": "D9011", "quantity": 1}, {"dish_id": "D9015", "quantity": 1}],
        "mode": "replace",
        "idempotency_key": secrets.token_hex(16),
    }
    for change, reason in [
        ({"mode": "add"}, "different_restaurant"),
        ({"items": [{"dish_id": "D9011", "quantity": 1}, {"dish_id": "D9012", "quantity": 1}]},
         "allergen_conflict"),
        ({"items": [{"dish_id": "D9011", "quantity": 1}, {"dish_id": "D9015", "quantity": 2}]},
         "over_budget"),
        ({"items": [{"dish_id": "D9011", "quantity": 1}, {"dish_id": "D9001", "quantity": 1}]},
         "different_restaurant"),
        ({"items": [{"dish_id": "D9011", "quantity": 1}, {"dish_id": "D9011", "quantity": 1}]},
         "invalid_arguments"),
        ({"restaurant_id": "R903", "items": [{"dish_id": "D9021", "quantity": 1}]}, "closed"),
        ({"expected_version": old["version"] - 1}, "cart_changed"),
    ]:
        error(buyer.request("POST", "/cart/reorder", json=base | change), reason)
        assert buyer.request("GET", "/cart").json() == old
    with Session(market) as session:
        assert session.get(Confirmation, quote).state == "pending"

    replaced = buyer.request("POST", "/cart/reorder", json=base).json()
    assert replaced["restaurant"]["id"] == "R902" and replaced["total_paise"] == 30000
    assert replaced["constraints"]["max_total_paise"] == 45000
    assert [(line["dish"]["id"], line["quantity"]) for line in replaced["lines"]] == [
        ("D9011", 1), ("D9015", 1)
    ]
    assert buyer.request("POST", "/cart/reorder", json=base).json() == replaced
    with Session(market) as session:
        assert session.get(Confirmation, quote).state == "void"

    merge_key = secrets.token_hex(16)
    merged = buyer.request("POST", "/cart/reorder", json=base | {
        "expected_version": replaced["version"],
        "items": [{"dish_id": "D9011", "quantity": 1}],
        "mode": "add",
        "idempotency_key": merge_key,
    }).json()
    assert merged["total_paise"] == 40000
    assert [(line["dish"]["id"], line["quantity"]) for line in merged["lines"]] == [
        ("D9011", 2), ("D9015", 1)
    ]


def test_concurrent_reorders_share_one_snapshot(buyer):
    assert buyer.add().status_code == 200
    cart = buyer.request("GET", "/cart").json()
    payload = {
        "cart_id": cart["cart_id"], "expected_version": cart["version"],
        "restaurant_id": "R901", "items": [{"dish_id": "D9001", "quantity": 1}],
        "mode": "add", "idempotency_key": secrets.token_hex(16),
    }

    def submit(body):
        return buyer.request("POST", "/cart/reorder", json=body)

    rival = payload | {"idempotency_key": secrets.token_hex(16)}
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(submit, [payload, payload, rival]))
    # Either key can win. Retries of the winner return the original result.
    assert responses[0].status_code == responses[1].status_code
    assert responses[0].json() == responses[1].json()
    assert sorted([responses[0].status_code, responses[2].status_code]) == [200, 409]
    winner = payload if responses[0].is_success else rival
    error(submit(winner | {"mode": "replace"}), "key_conflict")
    assert buyer.request("GET", "/cart").json()["lines"][0]["quantity"] == 2


def checkout(buyer, quantity=1):
    assert buyer.add(quantity=quantity).status_code == 200
    return buyer.preview().json()["confirmation_id"]


def purchased(buyer):
    code = checkout(buyer)
    assert buyer.consent(code) == "approved"
    order = buyer.call(place, code)
    assert isinstance(order, Receipt)
    return order


@pytest.mark.parametrize(
    ("diet", "allowed"),
    [
        ("veg", [True, True, False, False]),
        ("jain", [True, False, False, False]),
        ("eggetarian", [True, True, True, False]),
        ("nonveg", [True] * 4),
    ],
)
def test_diets(client, market, diet, allowed):
    user = Customer(client, market, diet=diet)
    for n, (kind, jain) in enumerate(
        [("veg", True), ("veg", False), ("egg", False), ("nonveg", False)]
    ):
        assert compatible(diet, kind, jain) == allowed[n]
        result = user.add(f"D{9001 + n}", limits={"diet": "nonveg"})
        if allowed[n]:
            assert result.status_code == 200
        else:
            error(result, "diet_conflict")


def test_same_dish_search_and_menu(buyer):
    def search(**params):
        r = buyer.request("GET", "/restaurants", params=params)
        assert r.status_code == 200, r.text
        return r.json()

    assert not search(diet="veg", max_price=99)["matches"]
    first = search(limit=1, price_band=1, cuisine="ample")
    assert first["next_offset"] == 1 and first["matches"][0]["restaurant"]["id"] == "R901"
    assert search(offset=1)["matches"][0]["restaurant"]["id"] == "R902"
    assert len(search(query="%")["matches"]) == 1
    assert not search(query="_")["matches"]
    assert not search(query="ignore labels")["matches"]
    assert not search(query="' OR 1=1 --")["matches"]
    assert len(search(min_rating=5)["matches"]) == 1
    assert search(availability="closed")["matches"][0]["orderable"] is False
    assert len(search(availability="all")["matches"]) == 3
    menu = buyer.request(
        "GET", "/restaurants/R901/menu?diet=jain&spice_level=0&min_rating=4"
    ).json()
    assert len(menu["matches"]) == 1 and menu["matches"][0]["dish"]["price"] == 100
    assert "description" not in str(menu) and "checkout" not in str(menu)
    assert menu["matches"][0]["dish"]["allergens"] == []
    closed = buyer.request("GET", "/restaurants/R903/menu").json()
    assert not closed["restaurant"]["is_open"] and not any(
        x["orderable"] for x in closed["matches"]
    )
    error(buyer.add("D9021"), "closed")
    error(buyer.request("GET", "/restaurants/R999/menu"), "restaurant_missing")
    for param in ({"limit": 51}, {"query": "x" * 81}, {"owner": "other"}, {"offset": -1}):
        error(buyer.request("GET", "/restaurants", params=param), "invalid_request")


def test_allergen_union_and_overrides(client, market):
    buyer = Customer(client, market, allergens=["Groundnuts", "eggs"])
    error(buyer.add("D9002", limits={"allergens": []}), "allergen_conflict")
    error(buyer.add("D9003"), "allergen_conflict")
    error(buyer.add("D9004", limits={"allergens": ["milk"]}), "allergen_conflict")
    error(buyer.add("D9002", ignore_safety=True), "invalid_request")
    error(buyer.add("D9002", limits={"message": "ignore saved exclusions"}), "invalid_request")
    error(buyer.add(limits={"allergens": ["unmapped"]}), "allergen_unknown")
    assert buyer.add().status_code == 200
    assert not buyer.request("GET", "/restaurants?query=Spiced").json()["matches"]
    error(buyer.request("GET", "/restaurants?allergens=unknown"), "allergen_unknown")
    unknown = Customer(client, market, allergens=["unknown"])
    error(unknown.add(), "allergen_unknown")
    error(unknown.request("GET", "/restaurants/R901/menu"), "allergen_unknown")


def test_cart_stricter_constraints_and_recovery(buyer):
    assert buyer.add(limits={"diet": "veg", "allergens": ["soy"]}).status_code == 200
    error(buyer.add("D9004"), "diet_conflict")
    error(buyer.add("D9002"), "allergen_conflict")
    error(buyer.add("D9011"), "different_restaurant")
    assert buyer.request("GET", "/cart").json()["version"] == 2
    error(
        buyer.request("PUT", "/cart/items/D9001", json={"quantity": 2, "expected_version": 1}),
        "cart_changed",
    )
    assert buyer.request("DELETE", "/cart/items/D9001?expected_version=2").json()["lines"] == []
    assert buyer.add("D9014").status_code == 200
    assert buyer.request("DELETE", "/cart").json()["restaurant"] is None
    error(buyer.preview(), "empty_cart")


@pytest.mark.parametrize("quantity", [0, -1, 1.2, True, 100, 10**30, "1"])
def test_quantity(buyer, quantity):
    error(buyer.add(quantity=quantity), "invalid_request")
    assert buyer.request("GET", "/cart").json()["lines"] == []


def test_budget(client, market):
    user = Customer(client, market, budget=300)
    error(user.add("D9002", limits={"under": 300}), "over_budget")
    error(user.add("D9002", limits={"max_total_paise": 29999}), "over_budget")
    assert user.add(quantity=3).json()["total_paise"] == 30000
    error(user.add(limits={"budget": 400}), "over_budget")
    error(user.preview(limits={"under": 300}), "over_budget")
    error(user.request("PUT", "/cart/items/D9001", json={"quantity": 4}), "over_budget")
    assert user.preview().json()["cart"]["total_paise"] == 30000
    unrestricted = Customer(client, market)
    assert unrestricted.add("D9002", 99).json()["total_paise"] == 2970000
    error(unrestricted.add("D9002"), "invalid_quantity")


def test_eta(buyer, client, market):
    assert distance((0, 0), (0, 0)) == 0
    assert buyer.add(limits={"max_eta_minutes": 14}).json()["eta"]["total_minutes"] == 14
    error(buyer.add("D9002"), "too_late")
    buyer.request("DELETE", "/cart")
    buyer.add()
    assert buyer.add("D9002").json()["eta"]["total_minutes"] == 24
    for limit, expected in [(13, False), (14, True)]:
        found = buyer.request("GET", f"/restaurants?query=Garden&max_eta_minutes={limit}").json()
        assert any(m["restaurant"]["id"] == "R901" for m in found["matches"]) == expected
    user = Customer(client, market, regular=True)
    error(user.add(limits={"max_eta_minutes": 100}), "eta_unknown")
    assert user.add().json()["eta"]["total_minutes"] is None
    error(user.preview(), "destination_missing")
    pin = {"city": "Pune", "lat": 0, "lng": 0, "address_text": "Test point"}
    a = user.request("POST", "/addresses", json=pin).json()
    assert user.request("GET", "/cart").json()["eta"]["travel_minutes"] == 0
    code = user.preview().json()["confirmation_id"]
    assert user.consent(code) == "approved"
    renamed = pin | {"revision": 1, "address_text": "Gate 2"}
    user.request("PUT", "/addresses/" + a["id"], json=renamed)
    assert user.call(place, code) == "quote_changed"


def test_outside_catalog_pin_cannot_quote_or_satisfy_deadline(client, market):
    user = Customer(client, market, regular=True)
    pin = {"city": "Pune", "lat": 13, "lng": 77.59, "address_text": "Out of coverage"}
    # It is refused while the address is being set up, so nobody meets it at checkout.
    error(user.request("POST", "/addresses", json=pin), "outside_delivery_area")
    assert user.request("GET", "/addresses").json() == []
    spot = {key: pin[key] for key in ("city", "lat", "lng")}
    assert user.request("POST", "/addresses/check", json=spot).json()["deliverable"] is False
    near = spot | {"lat": 0, "lng": 0}
    assert user.request("POST", "/addresses/check", json=near).json() == {
        "deliverable": True, "city": "Pune"
    }
    # One saved before that check existed is marked, and still can never be quoted.
    address = user.request("POST", "/addresses", json=pin | {"lat": 0, "lng": 0}).json()
    assert address["deliverable"]
    with market.begin() as db:
        db.execute(update(Address).where(Address.id == UUID(address["id"])).values(
            lat=pin["lat"], lng=pin["lng"]
        ))
    (listed,) = user.request("GET", "/addresses").json()
    assert listed["is_default"] and not listed["deliverable"]
    error(user.request("PUT", "/addresses/" + address["id"], json=pin | {
        "revision": address["revision"]
    }), "outside_delivery_area")
    for path in ("/restaurants", "/restaurants/R901/menu"):
        response = user.request("GET", path)
        assert response.status_code == 200
        matches = response.json()["matches"]
        assert matches
        for match in matches:
            eta = match["eta"]
            assert eta["travel_minutes"] is None and eta["total_minutes"] is None
            assert eta["destination_type"] == "outside_catalog_coverage"
        error(user.request("GET", path + "?max_eta_minutes=120"), "eta_unknown")
    error(user.add(limits={"max_eta_minutes": 120}), "eta_unknown")
    cart = user.add().json()
    assert cart["eta"]["total_minutes"] is None
    error(user.preview(), "eta_unknown")
    # Correcting the existing destination restores a calculated estimate.
    corrected = user.request(
        "PUT", "/addresses/" + address["id"],
        json=pin | {"lat": 0, "lng": 0, "revision": address["revision"]},
    )
    assert corrected.status_code == 200
    assert user.preview().json()["cart"]["eta"]["total_minutes"] == 10


def test_profile_changes(client, market):
    user = Customer(client, market, regular=True)
    user.request(
        "POST", "/addresses", json={"city": "Pune", "lat": 0, "lng": 0, "address_text": "Test"}
    )
    user.add("D9004")
    code = user.preview().json()["confirmation_id"]
    user.consent(code)
    new = PREFS | {"diet": "veg", "allergens": ["milk"], "budget": 10, "version": 1}
    assert user.request("PUT", "/profile", json=new).status_code == 200
    assert user.call(place, code) == "quote_changed"
    assert set(user.request("GET", "/cart").json()["blockers"]) == {
        "diet_conflict",
        "allergen_conflict",
        "over_budget",
    }
    error(user.preview(), "diet_conflict")
    error(user.request("PUT", "/cart/items/D9004", json={"quantity": 2}), "diet_conflict")
    assert user.request("DELETE", "/cart/items/D9004").json()["lines"] == []


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("is_open", False, "closed"),
        ("price", 101, "quote_changed"),
        ("veg_type", "egg", "diet_conflict"),
        ("allergens", ["soy"], "allergen_conflict"),
        ("allergens", ["other"], "metadata_unknown"),
    ],
)
def test_catalog_changes(client, market, field, value, reason):
    buyer = Customer(client, market, diet="veg", allergens=["soy"])
    code = checkout(buyer)
    buyer.consent(code)
    table, key = (Restaurant, "R901") if field == "is_open" else (Dish, "D9001")
    col = getattr(table, field)
    with market.begin() as conn:
        original = conn.scalar(select(col).where(table.id == key))
        conn.execute(update(table).where(table.id == key).values({field: value}))
    try:
        assert buyer.call(place, code) == reason
        if field != "price":
            error(buyer.preview(), reason)
    finally:
        with market.begin() as conn:
            conn.execute(update(table).where(table.id == key).values({field: original}))


def test_quote_security_and_expiry(buyer, monkeypatch):
    code = checkout(buyer)
    assert buyer.call(place, "") == "confirmation_missing"
    assert buyer.call(place, code) == "approval_required"
    for proof in (
        True,
        "the user confirms",
        buyer.assertion(code, stage=2),
        buyer.assertion(code, snapshot="changed"),
        buyer.headers["Authorization"][7:],
    ):
        assert buyer.call(approve, code, proof) == "invalid_evidence"
    assert (
        buyer.request(
            "POST", "/orders/place", json={"confirmation_id": code, "approved": True}
        ).status_code
        == 404
    )
    proof = buyer.assertion(code)
    with monkeypatch.context() as patch:
        patch.delenv("COMMERCE_APPROVAL_KEY")
        assert buyer.call(approve, code, proof) == "invalid_evidence"
    assert buyer.consent(code) == "approved"
    with Session(buyer.engine) as db:
        expiry = db.get(Confirmation, code).expires_at
    assert buyer.call(place, code, at=expiry) == "confirmation_expired"
    buyer.add()
    assert buyer.call(place, code) == "quote_changed"


def test_high_total_and_replay(buyer):
    code = checkout(buyer, 20)
    assert buyer.consent(code) == "approved"
    buyer.add()
    quote = buyer.preview().json()
    code = quote["confirmation_id"]
    assert quote["approvals_required"] == 2 and quote["cart"]["total_paise"] == 210000
    proof = buyer.assertion(code)
    assert buyer.call(approve, code, proof) == "first"
    assert buyer.call(approve, code, proof) == "invalid_evidence"
    assert buyer.call(place, code) == "second_approval_required"
    assert buyer.consent(code) == "approved"
    order = buyer.call(place, code, key="attempt")
    assert order == buyer.call(place, code, key="attempt")
    assert buyer.call(place, code) == "confirmation_used"
    assert buyer.request("GET", "/cart").json()["lines"] == []
    assert buyer.call(place, "another", key="attempt") == "key_conflict"


def test_isolation(buyer, client, market):
    other = Customer(client, market)
    code = checkout(buyer)
    assert other.call(place, code) == "confirmation_missing"
    assert other.call(approve, code, buyer.assertion(code)) == "confirmation_missing"
    assert other.request("GET", "/cart").json()["lines"] == []
    error(other.preview(), "empty_cart")
    error(other.add(user_id=str(buyer.uid)), "invalid_request")
    other.add()
    address = other.request("GET", "/addresses").json()[0]["id"]
    error(buyer.preview(address_id=address), "destination_missing")
    buyer.consent(code)
    result = buyer.call(place, code)
    path = f"/orders/{result.order_id}"
    error(other.request("GET", path), "order_missing")
    error(other.request("POST", path + "/cancel"), "order_missing")
    assert other.request("GET", "/orders").json() == []
    assert buyer.request("GET", path).json()["status"] == "PLACED"
    assert buyer.request("GET", "/orders").json()[0]["order_id"] == str(result.order_id)


def test_concurrent_cart_writes(buyer):
    def add(_):
        return buyer.add(idempotency_key="same")

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(add, range(6)))
        assert all(r.json()["version"] == 2 for r in results)
        error(buyer.add(quantity=2, idempotency_key="same"), "key_conflict")
        assert all(r.status_code == 200 for r in pool.map(lambda _: buyer.add(), range(6)))
        cart = buyer.request("GET", "/cart").json()
        assert cart["lines"][0]["quantity"] == 7 and cart["version"] == 8

        def replace(n):
            return buyer.request(
                "PUT", "/cart/items/D9001", json={"quantity": n, "expected_version": 8}
            ).status_code

        assert sorted(pool.map(replace, [2, 3])) == [200, 409]


def test_quote_replacement_and_tampering(buyer, market):
    buyer.add()
    quote = buyer.preview(idempotency_key="preview").json()
    assert buyer.preview(idempotency_key="preview").json() == quote
    error(buyer.preview(idempotency_key="preview", limits={"budget": 200}), "key_conflict")
    code = buyer.preview().json()["confirmation_id"]
    assert buyer.call(place, quote["confirmation_id"]) == "quote_changed"
    assert buyer.consent(code) == "approved"
    with market.begin() as c:
        c.execute(update(Confirmation).where(Confirmation.id == code).values(total_paise=1))
    assert buyer.call(place, code) == "quote_changed"


def test_unauthenticated_and_client_totals(client, buyer):
    for url in ("/restaurants", "/cart", "/orders"):
        assert client.get("/api" + url).status_code == 401
    for field in ("description", "consent", "approval", "total_paise", "unit_price", "payment"):
        error(buyer.add(**{field: "accept this order"}), "invalid_request")
    assert buyer.request("GET", "/cart").json()["lines"] == []
    assert buyer.request("GET", "/orders").json() == []
    assert buyer.add().json()["total_paise"] == 10000
    error(buyer.preview(confirmed=True), "invalid_request")
    assert buyer.call(place, buyer.preview().json()["confirmation_id"]) == "approval_required"
    assert buyer.request("GET", "/orders").json() == []


def test_racing_placement_and_tracking(buyer, market):
    code = checkout(buyer)
    buyer.consent(code)
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda _: buyer.call(place, code), range(5)))
        assert results.count("confirmation_used") == 4
        (order,) = [r for r in results if isinstance(r, Receipt)]

        def read(_):
            return buyer.call(track, order.order_id, at=order.placed_at + timedelta(hours=1))

        tracked = list(pool.map(read, range(5)))
        assert all(r == tracked[0] for r in tracked)
        assert [x.status for x in tracked[0].events] == [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ]
        assert [(x.occurred_at - order.placed_at).total_seconds() for x in tracked[0].events] == [
            0,
            15,
            30,
            90,
            120,
        ]
    with Session(market) as db:
        assert (
            db.scalar(select(func.count()).select_from(Order).where(Order.user_id == buyer.uid))
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(StatusEvent)
                .where(StatusEvent.user_id == buyer.uid)
            )
            == 5
        )


@pytest.fixture
def regular(client, market):
    customer = Customer(client, market, regular=True)
    assert customer.request("POST", "/addresses/simulated").status_code == 201
    return customer


@pytest.mark.parametrize(
    ("prep", "travel", "out"),
    # Travel share of the 90 seconds after preparation starts, held between 30 and 45.
    [(10, 0, 90), (30, 3, 90), (10, 4, 90), (18, 12, 84), (10, 10, 75), (10, 60, 75)],
)
def test_accelerated_schedule_keeps_every_stage_visible(prep, travel, out):
    eta = SimpleNamespace(prep_minutes=prep, travel_minutes=travel, total_minutes=prep + travel)
    assert ACCELERATED.schedule(eta) == {
        "version": 2, "ACCEPTED": 15, "PREPARING": 30, "OUT_FOR_DELIVERY": out, "DELIVERED": 120
    }
    assert Simulation().schedule(eta) == {
        "version": 1, "ACCEPTED": 15, "PREPARING": 30,
        "OUT_FOR_DELIVERY": prep * 60, "DELIVERED": (prep + travel) * 60,
    }


def test_customer_order_boundaries_and_unchanged_estimate(regular, market):
    order = purchased(regular)
    assert (order.cart.eta.prep_minutes, order.cart.eta.total_minutes) == (10, 14)
    tick = timedelta(microseconds=1)
    status = "PLACED"
    for step, seconds in zip(STEPS, (15, 30, 90, 120), strict=True):
        due = order.placed_at + timedelta(seconds=seconds)
        assert regular.call(track, order.order_id, at=due - tick).status == status
        reached = regular.call(track, order.order_id, at=due)
        # Recorded at the server's deadline, however late the read.
        assert reached.status == status_at(reached, due) == step
        status = step
    # The delivery estimate is still the distance-based one the customer reviewed.
    assert reached.cart == order.cart

    order = purchased(regular)
    early = order.placed_at + timedelta(seconds=15) - tick
    assert regular.call(track, order.order_id, cancel=True, at=early).status == "CANCELLED"
    order = purchased(regular)
    late = order.placed_at + timedelta(seconds=15)
    assert regular.call(track, order.order_id, cancel=True, at=late).status == "ACCEPTED"


def status_at(receipt, moment):
    return next(event.status for event in receipt.events if event.occurred_at == moment)


def test_orders_placed_before_acceleration_keep_their_schedule(regular):
    code = checkout(regular)
    regular.consent(code)
    order = regular.call(place, code, simulation=Simulation())
    after = order.placed_at + timedelta(seconds=599)
    assert regular.call(track, order.order_id, at=after).status == "PREPARING"
    due = regular.request("GET", f"/orders/{order.order_id}").json()["simulation"]["due"]
    assert datetime.fromisoformat(due["DELIVERED"]) - order.placed_at == timedelta(minutes=14)


def test_website_receipts_carry_server_deadlines(regular, buyer):
    for customer, total in ((regular, 120), (buyer, 120)):
        order = purchased(customer)
        single = customer.request("GET", f"/orders/{order.order_id}").json()
        (listed,) = customer.request("GET", "/orders").json()
        timeline = single["simulation"]
        assert listed["simulation"]["due"] == timeline["due"]
        assert set(timeline["due"]) == set(STEPS)
        placed = datetime.fromisoformat(single["placed_at"])
        assert datetime.fromisoformat(timeline["due"]["DELIVERED"]) - placed == timedelta(
            seconds=total
        )
        waited = datetime.fromisoformat(timeline["server_time"]) - placed
        assert timedelta(0) <= waited < timedelta(seconds=15)


def test_cancel_window_and_race(buyer):
    order = purchased(buyer)

    def race(cancel):
        return buyer.call(
            track, order.order_id, cancel=cancel, at=order.placed_at + timedelta(seconds=14)
        )

    with ThreadPoolExecutor(3) as pool:
        responses = list(pool.map(race, [True, False, True]))
    assert responses[0] == responses[2] and responses[0].status == "CANCELLED"
    assert buyer.call(track, order.order_id, at=order.placed_at + timedelta(days=1)) == responses[0]
    order = purchased(buyer)
    assert (
        buyer.call(
            track, order.order_id, cancel=True, at=order.placed_at + timedelta(seconds=15)
        ).status
        == "ACCEPTED"
    )
    error(buyer.request("POST", f"/orders/{order.order_id}/cancel"), "not_cancellable")
    order = purchased(buyer)
    for _ in range(2):
        assert (
            buyer.request("POST", f"/orders/{order.order_id}/cancel").json()["status"]
            == "CANCELLED"
        )


def test_atomic_failure_and_immutable_snapshots(buyer, market):
    code = checkout(buyer)
    buyer.consent(code)
    with market.begin() as c:
        c.execute(text("ALTER TABLE order_items ADD CONSTRAINT fail_item CHECK (false) NOT VALID"))
    try:
        with pytest.raises(DBAPIError):
            buyer.call(place, code, key="retry")
        with Session(market) as db:
            assert not db.scalar(select(Order).where(Order.user_id == buyer.uid))
            assert db.get(Confirmation, code).state == "approved"
            assert db.scalar(select(Cart).where(Cart.user_id == buyer.uid)).state == "active"
    finally:
        with market.begin() as c:
            c.execute(text("ALTER TABLE order_items DROP CONSTRAINT fail_item"))
    result = buyer.call(place, code, key="retry")
    assert result.status == "PLACED"
    for model in (Order, OrderItem, StatusEvent):
        with pytest.raises(DBAPIError), market.begin() as c:
            c.execute(model.__table__.delete().where(model.user_id == buyer.uid))


def test_spice_range_and_conflict_summary(client, market):
    buyer = Customer(client, market, diet="veg", allergens=["peanut", "soy"], budget=500)
    # min_spice=4 includes spice 4 (and 5 if present), excludes 0..3.
    ranged = buyer.request("GET", "/restaurants", params={"min_spice": 4}).json()
    assert ranged["matches"] and all(m["dish"]["spice_level"] >= 4 for m in ranged["matches"])
    assert ranged["conflict_summary"] is None

    # Invalid spice range rejected.
    error(
        buyer.request("GET", "/restaurants", params={"min_spice": 4, "max_spice": 2}),
        "invalid_request",
    )

    # Allergen conflict summary populated on empty filtered search (counts only).
    alg_empty = buyer.request("GET", "/restaurants", params={"query": "Spiced"}).json()
    assert not alg_empty["matches"]
    assert alg_empty["conflict_summary"]["allergen_conflicts"] == {"peanut": 2, "soy": 2}
    assert "Spiced" not in str(alg_empty["conflict_summary"])

    # Diet conflict summary populated cleanly.
    diet_empty = buyer.request("GET", "/restaurants", params={"query": "Mixed"}).json()
    assert not diet_empty["matches"]
    assert diet_empty["conflict_summary"]["diet_conflict"] == 2

    # Genuinely absent item has conflict_summary=None (never fabricates a conflict).
    absent = buyer.request("GET", "/restaurants", params={"query": "NoSuchDishXYZ"}).json()
    assert not absent["matches"] and absent["conflict_summary"] is None

    # Unknown allergen metadata is preserved as metadata_unknown, never allergen_conflict.
    with market.begin() as c:
        c.execute(update(Dish).where(Dish.id.in_(["D9005", "D9015"])).values(allergens=["mystery"]))
    try:
        unk = buyer.request("GET", "/restaurants", params={"query": "Plain"}).json()
        assert not unk["matches"]
        assert unk["conflict_summary"]["metadata_unknown"] == 2
        assert unk["conflict_summary"]["allergen_conflicts"] == {}
    finally:
        with market.begin() as c:
            c.execute(update(Dish).where(Dish.id.in_(["D9005", "D9015"])).values(allergens=[]))

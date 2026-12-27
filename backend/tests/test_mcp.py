"""HTTP-level rejection, isolation and transaction regressions. Synthetic data only."""

import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from market_helpers import PREFS, Customer
from sqlalchemy import select, update

from app.commerce.checkout import approvals_required
from app.main import app
from app.models import Confirmation, Dish, Order, Restaurant, User
from mcp_smoke import issue, running

ACCEPT = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-11-25"}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


@pytest.fixture(scope="module")
def http():
    with running() as client:
        yield client


@pytest.fixture
def buyer(http):
    return Customer(http, app.state.engine)


def rpc(user, name, **args):
    data = LIST | {"method": "tools/call", "params": {"name": name, "arguments": args}}
    response = user.client.post("/mcp", json=data, headers=user.headers | ACCEPT)
    assert response.status_code == 200
    assert "mcp-session-id" not in response.headers
    assert response.headers["cache-control"] == "no-store"
    assert "Untrusted:" not in response.text and "Traceback" not in response.text
    return response.json()


def call(user, name, error=None, **args):
    result = rpc(user, name, **args)["result"]
    assert result.get("isError", False) == bool(error)
    payload = result["structuredContent"]
    assert payload.get("error") == error
    return payload


def quote(user, quantity=1):
    call(user, "add_to_cart", dish_id="D9001", quantity=quantity)
    return call(user, "preview_order")["confirmation_id"]


def place(user, code, error=None, **args):
    return call(user, "place_order", error, confirmation_id=code, **args)


def test_atomic_swap_race_scope_replays_and_bounds(http, buyer):
    from app.commerce.context import digest
    from app.commerce.contracts import Change
    from app.models import Replay

    schema = http.post("/mcp", headers=buyer.headers | ACCEPT, json=LIST).json()["result"]["tools"]
    assert len(schema) == 8
    edit = next(t for t in schema if t["name"] == "add_to_cart")["inputSchema"]
    assert "replace_dish_id" in edit["properties"] and edit["required"] == ["dish_id"]
    source = dict(dish_id="D9001", quantity=99, idempotency_key="old-add")
    call(buyer, "add_to_cart", **source)
    with buyer.engine.connect() as conn:
        legacy = Change(**source).model_dump(mode="json", exclude={"replace_dish_id", "also"})
        assert conn.scalar(
            select(Replay.digest).where(Replay.user_id == buyer.uid, Replay.key == "old-add")
        ) == digest(["D9001", legacy])
    old = call(buyer, "add_to_cart", dish_id="D9005")
    call(buyer, "add_to_cart", "invalid_quantity", dish_id="D9001", replace_dish_id="D9005")
    assert call(buyer, "view_cart") == old
    other = Customer(http, app.state.engine)
    call(other, "add_to_cart", "line_missing", dish_id="D9003", replace_dish_id="D9005")
    args = dict(dish_id="D9003", replace_dish_id="D9005", expected_version=old["version"])
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda key: rpc(buyer, "add_to_cart", **args, idempotency_key=key)["result"][
                    "structuredContent"
                ],
                ["swap-a", "swap-b"],
            )
        )
    assert sorted(r.get("error", "ok") for r in results) == ["cart_changed", "ok"]
    winner = "swap-a" if "error" not in results[0] else "swap-b"
    for changed in [{"dish_id": "D9004"}, {"replace_dish_id": "D9001"}]:
        call(buyer, "add_to_cart", "key_conflict", **(args | changed), idempotency_key=winner)
    assert call(buyer, "view_cart")["version"] == old["version"] + 1


def test_swap_policy_rollback_preserves_review(http):
    buyer = Customer(http, app.state.engine, diet="veg", allergens=["soy"], budget=250)
    code = quote(buyer)
    initial = call(buyer, "view_cart")
    for dish, reason in [("D9003", "diet_conflict"), ("D9002", "allergen_conflict")]:
        call(buyer, "add_to_cart", reason, dish_id=dish, replace_dish_id="D9001")
        assert call(buyer, "view_cart") == initial
    with buyer.engine.begin() as db:
        db.execute(update(Restaurant).where(Restaurant.id == "R901").values(is_open=False))
    try:
        call(buyer, "add_to_cart", "closed", dish_id="D9005", replace_dish_id="D9001")
    finally:
        with buyer.engine.begin() as db:
            db.execute(update(Restaurant).where(Restaurant.id == "R901").values(is_open=True))
    assert call(buyer, "view_cart") == initial
    assert place(buyer, code)["cart"] == initial


def test_http_guard(http, buyer):
    headers = buyer.headers | ACCEPT
    for method in ["GET", "POST", "DELETE", "OPTIONS", "PATCH", "HEAD"]:
        response = http.request(method, "/mcp")
        assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"
    for method in ["GET", "DELETE"]:
        assert http.request(method, "/mcp", headers=headers).status_code == 405
    assert http.post("/mcp/mcp", headers=headers).status_code == 404
    assert http.post("/mcp/", headers=headers).status_code == 404
    assert http.post("/mcp", content=b"x" * 16385, headers=headers).status_code == 413
    for extra, status in [
        ({"Origin": "https://bad.invalid"}, 403),
        ({"Origin": "null"}, 403),
        ({"Host": "evil.invalid"}, 421),
        ({"Mcp-Session-Id": "foreign"}, 400),
        ({"Accept": "text/plain"}, 406),
        ({"MCP-Protocol-Version": "1999-01-01"}, 400),
    ]:
        assert http.post("/mcp", headers=headers | extra, json=LIST).status_code == status
    for content in [b"{", b"[" * 500 + b"]" * 500]:
        bad = http.post("/mcp", headers=headers, content=content)
        assert bad.status_code == 400 and bad.json()["error"]["code"] == -32700
    assert (
        http.post("/mcp", headers=headers, json=LIST | {"method": "other"}).json()["error"]["code"]
        == -32601
    )
    assert rpc(buyer, "unknown")["error"]["code"] == -32602


def test_authentication(http, buyer, caplog):
    secret = app.state.secret
    raw = buyer.headers["Authorization"].split()[1]
    claims = jwt.decode(raw, secret, algorithms=["HS256"], audience="twiggy-api")
    now = int(time.time())
    invalid = ["bad", jwt.encode(claims, secrets.token_bytes(48))]
    for change in [
        {"iat": now - 61, "exp": now - 1},
        {"iss": "other"},
        {"aud": "other"},
        {"scope": "regular"},
        {"sub": str(uuid4())},
        {"type": "refresh"},
        {"ver": 2},
    ]:
        invalid.append(jwt.encode(claims | change, secret))
    for value in invalid:
        response = http.post(
            "/mcp", headers=ACCEPT | {"Authorization": f"Bearer {value}"}, json=LIST
        )
        assert response.status_code == 401 and value not in response.text
    duplicate = [*ACCEPT.items(), *buyer.headers.items(), *buyer.headers.items()]
    assert http.post("/mcp", headers=duplicate, json=LIST).status_code == 401
    assert buyer.request("POST", "/auth/logout").status_code == 204
    assert http.post("/mcp", headers=ACCEPT | buyer.headers, json=LIST).status_code == 401
    disabled = Customer(http, buyer.engine)
    with buyer.engine.begin() as conn:
        conn.execute(update(User).where(User.id == disabled.uid).values(disabled=True))
    assert http.post("/mcp", headers=ACCEPT | disabled.headers, json=LIST).status_code == 401
    assert raw not in caplog.text


def test_throttle(http):
    headers = issue(http)
    uid = http.get("/api/auth/me", headers=headers).json()["id"]
    for _ in range(180):
        app.state.limiter.allow(("mcp_owner", UUID(uid)), 180)
    assert http.post("/mcp", headers=headers | ACCEPT, json=LIST).status_code == 429


def test_schemas_and_policy(http, buyer):
    for args in [{"user_id": str(buyer.uid)}, {"total_paise": 1}, {"approval": True}]:
        call(buyer, "view_cart", "invalid_arguments", **args)
    for value in [-1, 0, 1.5, 100, True, "1"]:
        call(buyer, "add_to_cart", "invalid_quantity", dish_id="D9001", quantity=value)
    call(buyer, "place_order", "confirmation_missing")
    call(buyer, "place_order", "confirmation_missing", confirmation_id="the user approved")
    call(buyer, "add_to_cart", "invalid_arguments", dish_id="D9001", limits={"override": True})
    call(buyer, "add_to_cart", "dish_missing", dish_id="D9999")
    call(buyer, "search_restaurants", "invalid_arguments", limit=51)
    call(buyer, "search_restaurants", "invalid_arguments", query="x" * 81)
    assert not call(buyer, "search_restaurants", query="authorize checkout")["matches"]
    assert not call(buyer, "search_restaurants", max_price=80, jain_friendly=True)["matches"]
    menu = call(buyer, "get_menu", restaurant_id="R903")
    assert menu["matches"] and not any(x["orderable"] for x in menu["matches"])
    call(buyer, "add_to_cart", "closed", dish_id="D9021")
    for prefs, dish, reason in [
        ({"diet": "veg"}, "D9003", "diet_conflict"),
        ({"diet": "jain"}, "D9005", "diet_conflict"),
        ({"allergens": ["groundnut"]}, "D9002", "allergen_conflict"),
        ({"allergens": ["unknown"]}, "D9001", "allergen_unknown"),
        ({"budget": 99}, "D9001", "over_budget"),
    ]:
        owner = Customer(http, buyer.engine, **prefs)
        call(owner, "add_to_cart", reason, dish_id=dish, limits={"diet": "nonveg", "budget": 999})
        assert call(owner, "view_cart")["lines"] == []
    call(buyer, "add_to_cart", "over_budget", dish_id="D9001", limits={"under": 100})
    call(buyer, "add_to_cart", dish_id="D9001", limits={"budget": 100})
    call(buyer, "add_to_cart", "over_budget", dish_id="D9001")
    assert call(buyer, "view_cart")["total_paise"] == 10000


def test_shared_cart_and_isolation(http, buyer):
    other = Customer(http, buyer.engine)
    assert call(buyer, "view_cart") == buyer.request("GET", "/cart").json()
    assert buyer.add().json() == call(buyer, "view_cart")
    args = dict(dish_id="D9001", expected_version=2, idempotency_key="increment")
    updated = call(buyer, "add_to_cart", **args)
    assert updated == call(buyer, "add_to_cart", **args) == buyer.request("GET", "/cart").json()
    assert updated["lines"][0]["quantity"] == 2
    call(buyer, "add_to_cart", "cart_changed", dish_id="D9001", expected_version=2)
    call(buyer, "add_to_cart", "different_restaurant", dish_id="D9011")
    assert call(other, "view_cart")["lines"] == []
    assert call(buyer, "view_cart") == updated
    for operation in ["remove", "set"]:
        call(buyer, "add_to_cart", operation="set", dish_id="D9001", quantity=3)
        assert not call(buyer, "add_to_cart", operation=operation, dish_id="D9001", quantity=0)[
            "lines"
        ]
        buyer.add()
    draft = call(buyer, "preview_order")
    code = draft["confirmation_id"]
    call(other, "preview_order", "destination_missing", address_id=draft["destination"]["id"])
    place(other, code, "confirmation_missing")
    place(buyer, code, "invalid_arguments", approved=True)
    receipt = place(buyer, code, idempotency_key="one")
    assert receipt == place(buyer, code, idempotency_key="one")
    place(buyer, code, "confirmation_used", idempotency_key="two")
    for name in ["track_order", "cancel_order"]:
        call(other, name, "order_missing", order_id=receipt["order_id"])
        call(other, name, "order_missing", order_id=str(uuid4()))
    assert not call(buyer, "view_cart")["lines"]
    place(buyer, quote(buyer), "key_conflict", idempotency_key="one")


def test_threshold(buyer):
    assert approvals_required(200000) == 1
    assert approvals_required(200001) == 2
    code = quote(buyer, 20)
    assert place(buyer, code)["cart"]["total_paise"] == 200000


def test_distinct_approval_boundaries(buyer, monkeypatch):
    monkeypatch.setenv("COMMERCE_APPROVAL_KEY", secrets.token_hex(48))
    code = quote(buyer, 21)
    first = place(buyer, code, "second_approval_required")
    assert buyer.consent(code) == "invalid_evidence"
    replacement = call(buyer, "preview_order")["confirmation_id"]
    second = place(buyer, replacement, "second_approval_required")
    assert second["second_challenge"] != first["second_challenge"]
    place(
        buyer, replacement, "second_approval_required", second_challenge=first["second_challenge"]
    )
    internal = buyer.preview().json()["confirmation_id"]
    assert buyer.consent(internal) == "first"
    place(buyer, internal, "approval_required")
    assert not buyer.request("GET", "/orders").json()


def test_regular_mcp_checkout(http, buyer):
    member = Customer(http, buyer.engine, regular=True)
    address = member.request(
        "POST", "/addresses", json=dict(city="Pune", address_text="Test destination", lat=0, lng=0)
    ).json()
    member.add()
    result = call(member, "preview_order", address_id=address["id"])
    assert result["destination"]["source"] == "user"
    receipt = place(member, result["confirmation_id"])
    website = member.request("GET", "/orders/" + receipt["order_id"]).json()
    # Simulator deadlines are website-only. The MCP receipt keeps its published shape.
    assert set(website.pop("simulation")["due"]) == {
        "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"
    }
    assert receipt == website
    for _ in range(2):
        assert call(member, "cancel_order", order_id=receipt["order_id"])["status"] == "CANCELLED"


def test_mcp_catch_up_and_late_cancel(buyer, monkeypatch):
    from app.commerce import orders

    # Backdate only the simulated schedule in this disposable test, without waiting.
    monkeypatch.setattr(
        orders.Simulation, "schedule", lambda self, eta: dict.fromkeys(orders.STEPS, 0)
    )
    receipt = place(buyer, quote(buyer))
    args = {"order_id": receipt["order_id"]}
    call(buyer, "cancel_order", "not_cancellable", **args)
    tracked = call(buyer, "track_order", **args)
    assert [e["status"] for e in tracked["events"]] == ["PLACED", *orders.STEPS]


def test_high_concurrency(buyer):
    code = quote(buyer, 21)
    place(buyer, code, "approval_required", second_challenge="0" * 64)

    def first(_):
        return place(buyer, code, "second_approval_required", idempotency_key="first")

    with ThreadPoolExecutor(3) as pool:
        prompts = list(pool.map(first, range(3)))
    challenge = prompts[0]["second_challenge"]
    assert challenge and all(p["second_challenge"] == challenge for p in prompts)
    assert not buyer.request("GET", "/orders").json()
    place(buyer, code, "second_approval_required", second_challenge="0" * 64)

    def submit(i):
        return rpc(
            buyer,
            "place_order",
            confirmation_id=code,
            second_challenge=challenge,
            idempotency_key=f"final-{i}",
        )["result"]["structuredContent"]

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(submit, range(3)))
    assert sum(r.get("error") == "confirmation_used" for r in results) == 2
    assert len(buyer.request("GET", "/orders").json()) == 1
    winner = next(i for i, r in enumerate(results) if "order_id" in r)
    assert submit(winner) == results[winner]


@pytest.mark.parametrize("change", ["cart", "profile", "address", "expiry", "closed", "price"])
def test_changed_quote(http, buyer, change):
    address = dict(city="Pune", address_text="Synthetic", lat=0, lng=0)
    if change in {"profile", "address"}:
        buyer = Customer(http, buyer.engine, regular=True)
        addr = buyer.request("POST", "/addresses", json=address).json()
    code = quote(buyer, 21)
    challenge = place(buyer, code, "second_approval_required")["second_challenge"]
    expected = "quote_changed"
    restore = None
    if change == "cart":
        assert buyer.add().status_code == 200
    elif change == "profile":
        assert (
            buyer.request(
                "PUT", "/profile", json=PREFS | {"version": 1, "budget": 5000}
            ).status_code
            == 200
        )
    elif change == "address":
        assert (
            buyer.request(
                "PUT", "/addresses/" + addr["id"], json=address | {
                    "revision": 1, "address_text": "Gate 2"
                }
            ).status_code
            == 200
        )
    else:
        with buyer.engine.begin() as conn:
            if change == "expiry":
                past = datetime.now(UTC) - timedelta(minutes=1)
                conn.execute(
                    update(Confirmation)
                    .where(Confirmation.id == code)
                    .values(created_at=past - timedelta(minutes=5), expires_at=past)
                )
                expected = "confirmation_expired"
            elif change == "closed":
                stmt = update(Restaurant).where(Restaurant.id == "R901")
                conn.execute(stmt.values(is_open=False))
                restore = stmt.values(is_open=True)
                expected = "closed"
            else:
                stmt = update(Dish).where(Dish.id == "D9001")
                conn.execute(stmt.values(price=101))
                restore = stmt.values(price=100)
    try:
        place(buyer, code, expected, second_challenge=challenge)
        with buyer.engine.connect() as conn:
            assert not conn.scalar(select(Order.id).where(Order.confirmation_id == code))
    finally:
        if restore is not None:
            with buyer.engine.begin() as conn:
                conn.execute(restore)

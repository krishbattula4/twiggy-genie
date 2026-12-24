import json
import secrets
from datetime import UTC, datetime, timedelta
from functools import partial
from time import monotonic
from uuid import uuid4

import pytest
from market_helpers import Customer

from app.commerce.checkout import place
from app.commerce.contracts import Conflict, Receipt
from app.commerce_api import TrackingStream
from app.db import build_engine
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


def _place_order(buyer: Customer) -> Receipt:
    assert buyer.add().status_code == 200
    code = buyer.preview().json()["confirmation_id"]
    assert buyer.consent(code) == "approved"
    order = buyer.call(place, code)
    assert isinstance(order, Receipt)
    return order


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    items = []
    event_name = ""
    for line in body.splitlines():
        if line.startswith("event: "):
            event_name = line[7:].strip()
        elif line.startswith("data: "):
            items.append((event_name, json.loads(line[6:])))
            event_name = ""
    return items


def test_order_survives_access_expiry_without_signing_in_again(client, market, monkeypatch):
    import jwt

    from app import accounts, commerce_api, security
    from app.commerce.context import transaction

    buyer = Customer(client, market, regular=True, continuity=True)
    assert buyer.request("POST", "/addresses/simulated").status_code == 201
    order = _place_order(buyer)
    url = f"/api/orders/{order.order_id}/stream"
    # Advance signature verification and the simulator independently of wall time.

    class Clock(datetime):
        elapsed = 0

        @classmethod
        def now(cls, tz=None):
            return (order.placed_at + timedelta(seconds=cls.elapsed)).astimezone(tz)

    monkeypatch.setattr(jwt.api_jwt, "datetime", Clock)
    monkeypatch.setattr(accounts, "datetime", Clock)
    monkeypatch.setattr(security, "datetime", Clock)
    monkeypatch.setattr(
        commerce_api, "transaction", partial(transaction, clock=lambda: Clock.now(UTC))
    )
    Clock.elapsed = 901
    assert client.get(url, headers=buyer.headers).status_code == 401
    result = client.post(
        "/api/auth/renew", headers={"Authorization": "Session " + buyer.renewal}
    )
    assert result.status_code == 200
    current = {"Authorization": "Bearer " + result.json()["token"]}
    assert client.get("/api/auth/me", headers=current).json()["id"] == str(buyer.uid)
    Clock.elapsed = max(1080, order.cart.eta.total_minutes * 60)
    response = client.get(url, headers=current)
    assert response.status_code == 200
    events = _parse_sse(response.text)
    assert events[-1] == (
        "tracking_complete", {"order_id": str(order.order_id), "status": "DELIVERED"}
    )
    assert [item["status"] for item in events[0][1]["events"]] == [
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"
    ]
    assert client.get(url, headers=buyer.headers).status_code == 401
    other = Customer(client, market, regular=True)
    assert client.get(url, headers=other.headers).status_code == 404


def test_order_stream_requires_auth_and_ownership(client, market):
    buyer = Customer(client, market)
    other = Customer(client, market)
    order = _place_order(buyer)

    anon = client.get(f"/api/orders/{order.order_id}/stream")
    assert anon.status_code == 401

    foreign = other.request("GET", f"/orders/{order.order_id}/stream")
    assert foreign.status_code == 404

    missing = buyer.request("GET", f"/orders/{uuid4()}/stream")
    assert missing.status_code == 404


def test_order_stream_emits_receipt_and_closes_when_cancelled(client, market):
    buyer = Customer(client, market)
    order = _place_order(buyer)
    cancel = buyer.request("POST", f"/orders/{order.order_id}/cancel")
    assert cancel.status_code == 200

    res = buyer.request("GET", f"/orders/{order.order_id}/stream")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers["cache-control"] == "no-store"

    events = _parse_sse(res.text)
    assert len(events) == 2
    assert events[0][0] == "order_status"
    assert events[0][1]["order_id"] == str(order.order_id)
    assert events[0][1]["status"] == "CANCELLED"
    assert events[0][1]["simulated"] is True
    assert events[0][1]["seq"] == 1
    assert events[1] == (
        "tracking_complete",
        {"order_id": str(order.order_id), "status": "CANCELLED"},
    )


@pytest.mark.parametrize("change", ["expiry", "revocation", "disabled"])
def test_stream_rechecks_auth_and_releases_slots(client, market, monkeypatch, change):
    import jwt
    from sqlalchemy import update

    from app import commerce_api, security
    from app.models import User

    buyer = Customer(client, market)
    order = _place_order(buyer)
    original = commerce_api._read_tracked

    def changed(*args):
        if change == "expiry":

            def expired(*args, **kwargs):
                raise jwt.ExpiredSignatureError()

            monkeypatch.setattr(security.jwt, "decode", expired)
        else:
            values = {"auth_version": 99} if change == "revocation" else {"disabled": True}
            with market.begin() as c:
                c.execute(update(User).where(User.id == buyer.uid).values(**values))
        return original(*args)

    monkeypatch.setattr(commerce_api, "_read_tracked", changed)
    monkeypatch.setattr(commerce_api, "STREAM_POLL_SECONDS", 0.01)
    response = buyer.request("GET", f"/orders/{order.order_id}/stream")
    assert response.status_code == 200
    events = _parse_sse(response.text)
    assert [name for name, _ in events] == ["order_status", "error"]
    assert events[-1][1]["code"] == "authentication_required"
    assert client.app.state.order_stream_owners == {}
    assert client.app.state.order_stream_slots._value == 16
    assert client.app.state.engine.pool.checkedout() == 0


def test_stream_concurrent_admission_limits(client, market):
    buyer = Customer(client, market)
    order = _place_order(buyer)
    state = client.app.state
    # Two unrelated live tabs. A third is refused until the older one must have ended.
    tabs = [TrackingStream(uuid4(), monotonic() + left) for left in (20, 80)]
    state.order_stream_owners[buyer.uid] = list(tabs)
    for headers in ({}, {"X-Tracking-Connection": str(uuid4())}):
        response = client.get(
            f"/api/orders/{order.order_id}/stream", headers={**buyer.headers, **headers}
        )
        assert response.status_code == 429
        assert 18 <= int(response.headers["Retry-After"]) <= 20
    assert state.order_stream_owners[buyer.uid] == tabs
    assert not any(tab.replaced.is_set() for tab in tabs)
    assert state.order_stream_slots._value == 16
    state.order_stream_owners.clear()
    state.order_stream_slots._value = 0
    try:
        response = buyer.request("GET", f"/orders/{order.order_id}/stream")
        assert response.status_code == 429
    finally:
        state.order_stream_slots._value = 16


def test_stream_slow_consumer_deadline_releases_admission(client, market, monkeypatch):
    import asyncio

    from starlette.requests import Request

    from app import commerce_api

    buyer = Customer(client, market)
    order = _place_order(buyer)
    monkeypatch.setattr(commerce_api, "STREAM_MAX_SECONDS", -4.95)

    async def exercise():
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/orders/stream",
            "headers": [(b"authorization", buyer.headers["Authorization"].encode())],
            "client": ("127.0.0.1", 1234),
            "app": client.app,
            "asgi": {"spec_version": "2.4"},
        }
        response = await commerce_api.stream_order(order.order_id, Request(scope))

        async def send(message):
            if message["type"] == "http.response.body":
                await asyncio.Event().wait()

        async def receive():
            await asyncio.Event().wait()

        await asyncio.wait_for(response(scope, receive, send), timeout=1)
        assert client.app.state.order_stream_owners == {}
        assert client.app.state.order_stream_slots._value == 16

    asyncio.run(exercise())


def _open_stream(client, buyer, order, connection=None):
    """Drive the endpoint in the test's loop, like a proxy that never reports a disconnect."""
    import asyncio

    from starlette.requests import Request

    from app import commerce_api

    sent = []

    async def run():
        scope = {
            "type": "http", "method": "GET", "path": "/api/orders/stream",
            "headers": [(b"authorization", buyer.headers["Authorization"].encode())],
            "client": ("127.0.0.1", 1234), "app": client.app, "asgi": {"spec_version": "2.4"},
        }

        async def send(message):
            sent.append(message.get("body", b""))

        async def receive():
            await asyncio.Event().wait()

        response = await commerce_api.stream_order(
            order.order_id, Request(scope, receive), connection
        )
        return asyncio.create_task(response(scope, receive, send))

    return run(), lambda: [name for name, _ in _parse_sse(b"".join(sent).decode())]


def test_reconnecting_tab_replaces_only_its_own_stale_stream(client, market, monkeypatch):
    import asyncio

    from fastapi import HTTPException

    from app import commerce_api

    buyer, other = Customer(client, market), Customer(client, market)
    order, foreign = _place_order(buyer), _place_order(other)
    monkeypatch.setattr(commerce_api, "STREAM_POLL_SECONDS", 0.05)
    state = client.app.state

    async def refused(connection, who=buyer, target=order):
        coroutine, _ = _open_stream(client, who, target, connection)
        with pytest.raises((HTTPException, Conflict)) as error:
            await coroutine
        return error.value

    async def exercise():
        tab, second, theirs = uuid4(), uuid4(), uuid4()
        opened = []
        for who, target, connection in (
            (buyer, order, tab), (buyer, order, second), (other, foreign, theirs)
        ):
            coroutine, names = _open_stream(client, who, target, connection)
            opened.append((await coroutine, names))
        try:
            # Eight abrupt drops that the proxy hides. Each reconnect reuses the same slot.
            for _ in range(8):
                coroutine, names = _open_stream(client, buyer, order, tab)
                stale, stale_names = opened[0]
                opened[0] = (await coroutine, names)
                await asyncio.wait_for(stale, 2)
                assert stale_names()[-1] == "replaced"
            assert len(state.order_stream_owners[buyer.uid]) == 2
            assert state.order_stream_slots._value == 13
            # The other tab and the other customer were never touched.
            await asyncio.sleep(0.2)
            assert not opened[1][0].done() and not opened[2][0].done()
            assert "replaced" not in opened[1][1]() + opened[2][1]()
            # A third tab waits. Another customer's connection ID gives it nothing.
            for connection in (uuid4(), theirs, None):
                busy = await refused(connection)
                assert busy.status_code == 429
                assert 1 <= int(busy.headers["Retry-After"]) <= 95
            # A guessed ID cannot close a stream through an order the caller does not own.
            assert (await refused(tab, other, order)).code == "order_missing"
            assert (await refused(tab, buyer, foreign)).code == "order_missing"
            await asyncio.sleep(0.1)
            assert not any(task.done() for task, _ in opened)
        finally:
            for task, _ in opened:
                task.cancel()
            await asyncio.gather(*(task for task, _ in opened), return_exceptions=True)
        assert state.order_stream_owners == {}
        assert state.order_stream_slots._value == 16

    state.limiter.windows.clear()
    asyncio.run(exercise())


def test_reconnects_stay_rate_limited_and_ids_are_validated(client, market):
    buyer = Customer(client, market)
    order = _place_order(buyer)
    assert buyer.request("POST", f"/orders/{order.order_id}/cancel").status_code == 200
    url = f"/api/orders/{order.order_id}/stream"
    client.app.state.limiter.windows.clear()
    bad = client.get(url, headers={**buyer.headers, "X-Tracking-Connection": "not-a-uuid"})
    assert bad.status_code == 422
    headers = {**buyer.headers, "X-Tracking-Connection": str(uuid4())}
    codes = [client.get(url, headers=headers) for _ in range(31)]
    assert [response.status_code for response in codes] == [200] * 30 + [429]
    assert codes[-1].headers["Retry-After"] == "60"
    assert client.app.state.order_stream_owners == {}
    assert client.app.state.order_stream_slots._value == 16

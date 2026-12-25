import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from alembic import command
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_cf_completion import completion, encode, meter

from app.genie import store
from app.genie.cloudflare import WorkersAI, read_call
from app.genie.eligibility import (
    CF_INPUT_BYTES_LIMIT,
    CF_INPUT_TOKEN_BOUND,
    CF_MODEL,
    CF_NOTICE,
    CF_OUTPUT_TOKEN_BOUND,
    CF_PRODUCTION_SCOPE,
    CF_SCOPE,
)
from app.main import app
from app.models import Attempt, CloudflareConsent, ProviderEligibility, ProviderLedger, User
from app.security import token
from evaluation.metrics import classify_inference
from genie_harness import Scenario
from mcp_smoke import issue, running
from testing import migrate


@pytest.fixture
def configure(monkeypatch):
    now = datetime.now(UTC)
    account = "b" * 32

    def setup(engine):
        with Session(engine) as db:
            pin = db.get(ProviderLedger, 1).instance_id
        for k, v in {
            "AI_ENABLED": "true",
            "AI_PROVIDER": "cloudflare",
            "CF_QUOTA_MODE": "pilot",
            "CF_FREE_ACCOUNT_REVIEWED": "true",
            "CF_ACCOUNT_ID": account,
            "CF_REVIEW_ACCOUNT_ID": account,
            "CF_API_TOKEN": "synthetic",
            "CF_REVIEW_FROM": now.isoformat(),
            "CF_REVIEW_UNTIL": (now + timedelta(days=1)).isoformat(),
            "PROVIDER_LEDGER_ID": str(pin),
        }.items():
            monkeypatch.setenv(k, v)
        return pin

    return setup


@pytest.fixture
def grant(engine, configure):
    now = datetime.now(UTC)
    users = []

    def bind(owner, jti):
        pin = configure(engine)
        with Session(engine) as db, db.begin():
            db.add(User(id=owner, kind="evaluation", expires_at=now + timedelta(hours=1)))
            db.flush()
            db.add(
                CloudflareConsent(
                    user_id=owner,
                    token_id=jti,
                    auth_version=1,
                    notice=CF_NOTICE,
                    accepted_at=now,
                    expires_at=now + timedelta(hours=1),
                )
            )
        users.append(owner)
        return dict(owner=owner, token_id=jti, ledger_id=pin)

    yield bind
    with engine.begin() as conn:
        conn.execute(delete(User).where(User.id.in_(users)))
        conn.execute(delete(Attempt).where(Attempt.model == CF_MODEL))


class Fragmented(httpx.AsyncByteStream):
    async def __aiter__(self):
        body = encode(completion())
        for i in range(0, len(body), 17):
            yield body[i : i + 17]


def test_signed_turn_over_mcp(configure, monkeypatch):
    sent = []

    def handler(request):
        assert request.url.host == "api.cloudflare.com"
        assert request.url.path.endswith("/ai/v1/chat/completions")
        payload = json.loads(request.content)
        assert payload["model"] == CF_MODEL and payload["stream"] is False
        assert payload["max_tokens"] == CF_OUTPUT_TOKEN_BOUND
        assert payload["options"] == {"rejectIfBusy": True}
        assert len(request.content) <= CF_INPUT_BYTES_LIMIT
        assert payload["messages"][1]["content"].endswith("Request: show food")
        assert "veg" not in payload["messages"][1]["content"]
        assert all(tool["type"] == "function" for tool in payload["tools"])
        sent.append(True)
        return httpx.Response(
            200, headers={"content-type": "application/json"}, stream=Fragmented()
        )

    with running() as http:
        engine = app.state.engine
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE provider_ledger SET state='active', source_id=gen_random_uuid(),
                transfer_id=gen_random_uuid(), snapshot_count=1, frozen_at=now(),
                snapshot_digest=repeat('0',64) WHERE id=1""")
            )
        configure(engine)
        headers = issue(http)
        claims = jwt.decode(
            headers["Authorization"][7:],
            app.state.secret,
            algorithms=["HS256"],
            audience="twiggy-api",
            issuer="twiggy",
        )
        owner, jti = UUID(claims["sub"]), UUID(claims["jti"])
        app.state.provider = WorkersAI(engine, transport=httpx.MockTransport(handler))
        demo = Scenario(http, headers)
        path = "/api/genie/cloudflare-consent"
        consent = {"notice": CF_NOTICE, "accepted": True}
        assert demo.read()["cloudflare_offer"] and not demo.read()["ai"]
        assert http.put(path, json=consent).status_code == 401
        assert (
            http.put(path, headers=headers, json=consent | {"user_id": str(owner)}).status_code
            == 422
        )
        assert (
            http.put(path, headers=headers, json=consent | {"accepted": False}).status_code == 403
        )
        for name, value in [("AI_PROVIDER", "gemini"), ("PROVIDER_LEDGER_ID", str(uuid4()))]:
            with monkeypatch.context() as patch:
                patch.setenv(name, value)
                assert http.put(path, headers=headers, json=consent).status_code == 403
        assert http.put(path, headers=headers, json=consent).status_code == 200
        assert http.put(path, headers=headers, json=consent).status_code == 200
        with Session(engine) as db:
            sibling = token(db.get(User, owner), app.state.secret, datetime.now(UTC))
            assert db.get(CloudflareConsent, (owner, jti)).expires_at.timestamp() == claims["exp"]
            assert not db.scalar(select(func.count()).select_from(ProviderEligibility))
        other = {"Authorization": "Bearer " + sibling}
        foreign = issue(http)
        assert not http.get("/api/genie", headers=foreign).json()["ai"]
        assert http.delete(path, headers=foreign).status_code == 200
        assert not http.get("/api/genie", headers=other).json()["ai"]
        assert http.put(path, headers=other, json=consent).status_code == 200
        assert http.get("/api/genie", headers=other).json()["ai"]
        assert http.delete(path, headers=other).status_code == 200
        assert not sent
        assert demo.read()["ai"]
        assert "cart_updated" in demo.run("show veg food")
        assert demo.results[-1]["calls"] == ["view_cart"]
        assert "synthetic-private" not in repr(demo.results) + repr(demo.read()["history"])
        attempt = demo.read()["history"][-1]["attempts"][0]
        assert attempt["outcome"] == "ok" and attempt["function"] == "view_cart"
        assert classify_inference([attempt]) == ("model", {})
        assert "local mode" not in str(demo.read()["history"][-1]["replies"])
        # Exhaustion still completes locally, without sending another request.
        assert "cart_updated" in demo.run("show veg food")
        assert demo.run("show veg food")["recommendations"]["cards"]
        assert "local mode" in str(demo.read()["history"][-1]["replies"])
        assert http.delete(path, headers=headers).status_code == 200
        assert not demo.read()["ai"]
        assert demo.run("show veg food")["recommendations"]["cards"]
        assert sent == [True, True]
        assert http.put(path, headers=headers, json=consent).status_code == 200
        assert http.post("/api/auth/logout", headers=headers).status_code == 204
        assert http.put(path, headers=headers, json=consent).status_code == 401
        assert not app.state.provider.for_user(owner, jti).available()


def call(name="add_to_cart", args="{}", number=1):
    return dict(id=f"call_{number}", type="function", function=dict(name=name, arguments=args))


# Synthetic replies for "Pehla wala do plate daal do". The live reply itself was never kept.
CART_REPLIES = [
    ({}, None),
    ({"tool_calls": [call(args='{"option":1,"quantity":2}')]}, "tool_args_property"),
    ({"tool_calls": [call(args='{"dish_id":"D9999","price":1}')]}, "tool_args_property"),
    ({"tool_calls": [call(args='{"quantity":99,"quantity":2}')]}, "tool_args_duplicate"),
    ({"tool_calls": [call(args='{"quantity":99')]}, "tool_args_json"),
    ({"tool_calls": [call(args="")]}, "tool_args_empty"),
    ({"tool_calls": [call(), call(number=2)]}, "tool_call_count"),
    ({"tool_calls": [call("view_cart"), call(number=2)]}, "tool_call_count"),
    ({"tool_calls": [call("place_order")]}, "tool_unknown"),
    ({"content": "synthetic-private"}, "tool_content"),
]


def test_hinglish_cart_turn_calls_the_model_once(configure, monkeypatch):
    """Search in local mode, consent, then one model request. Bad proposals change nothing."""
    monkeypatch.setattr(store, "cf_budget", lambda *args: "test")  # Ten customers in one run.
    sent = []

    def handler(request):
        payload = json.loads(request.content)
        assert len(request.content) <= CF_INPUT_BYTES_LIMIT
        assert payload["messages"][1]["content"] == (
            "Prior operation=search; pending reference=none; edit=add; options shown=yes\n"
            "Request: pehla wala daal"
        )
        assert [tool["function"]["name"] for tool in payload["tools"]] == [
            "add_to_cart",
            "search_restaurants",
            "view_cart",
        ]
        assert payload["tools"][0]["function"]["parameters"] == {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        }
        sent.append(True)
        message = CART_REPLIES[len(sent) - 1][0]
        return httpx.Response(200, json=completion(meter(227, 471), "add_to_cart", **message))

    with running() as http:
        engine = app.state.engine
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE provider_ledger SET state='active', source_id=gen_random_uuid(),
                transfer_id=gen_random_uuid(), snapshot_count=1, frozen_at=now(),
                snapshot_digest=repeat('0',64) WHERE id=1""")
            )
        configure(engine)
        app.state.provider = WorkersAI(engine, transport=httpx.MockTransport(handler))
        for number, (_, reason) in enumerate(CART_REPLIES, 1):
            headers = issue(http, diet="veg", allergens=["peanut"], budget=400)
            demo = Scenario(http, headers)
            events = demo.run("Mujhe 300 rupaye ke andar veg food dikhao")
            first = events["recommendations"]["cards"][0]["dish"]
            assert not demo.read()["ai"] and not demo.read()["history"][-1]["attempts"]
            assert len(sent) == number - 1
            consent = {"notice": CF_NOTICE, "accepted": True}
            path = "/api/genie/cloudflare-consent"
            assert http.put(path, headers=headers, json=consent).status_code == 200
            assert len(sent) == number - 1
            events = demo.run("Pehla wala do plate daal do")
            assert len(sent) == number and "error" not in events
            assert demo.results[-1]["calls"] == ["view_cart", "add_to_cart"]
            record = demo.read()["history"][-1]
            (attempt,) = record["attempts"]
            assert (attempt["input"], attempt["output"], attempt["total"]) == (471, 227, 698)
            assert attempt.get("failure_reason") == reason
            assert ("local mode" in " ".join(record["replies"])) == bool(reason)
            assert classify_inference([attempt]) == (
                ("failed", {reason: 1}) if reason else ("model", {})
            )
            assert "synthetic-private" not in repr(record) + repr(events)
            # Whatever the model wrote, the host's own dish, quantity and price apply once.
            cart = http.get("/api/cart", headers=headers).json()
            assert [(x["dish"]["id"], x["quantity"]) for x in cart["lines"]] == [(first["id"], 2)]
            assert cart["total_paise"] == first["price"] * 200
            assert http.get("/api/orders", headers=headers).json() == []
        with Session(engine) as db:
            rows = db.scalars(select(Attempt).where(Attempt.model == CF_MODEL)).all()
            assert len(rows) == len(sent) == len(CART_REPLIES)
            assert not any(row.retry_at for row in rows)


def test_provider_failure_continues_locally(configure):
    """A spent attempt still answers the customer, says AI was not used, and is never resent."""
    replies = [
        lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("synthetic-private")),
        lambda request: httpx.Response(200, json=completion(meter(4, total_tokens=536))),
    ]
    sent = []

    def handler(request):
        sent.append(True)
        return replies[len(sent) - 1](request)

    with running() as http:
        engine = app.state.engine
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE provider_ledger SET state='active', source_id=gen_random_uuid(),
                transfer_id=gen_random_uuid(), snapshot_count=1, frozen_at=now(),
                snapshot_digest=repeat('0',64) WHERE id=1""")
            )
        configure(engine)
        headers = issue(http, diet="veg", allergens=["peanut"], budget=500)
        app.state.provider = WorkersAI(engine, transport=httpx.MockTransport(handler))
        demo = Scenario(http, headers)
        consent = {"notice": CF_NOTICE, "accepted": True}
        path = "/api/genie/cloudflare-consent"
        assert http.put(path, headers=headers, json=consent).status_code == 200

        def rows():
            with Session(engine) as db:
                query = select(Attempt).where(Attempt.model == CF_MODEL)
                return db.scalars(query.order_by(Attempt.created_at)).all()

        def turn(message, attempts):
            events = demo.run(message)
            record = demo.read()["history"][-1]
            assert "error" not in events and "turn_completed" in events
            assert "order_placed" not in events and "review_required" not in events
            assert len(sent) == len(rows()) == attempts
            assert "synthetic-private" not in repr(record) + repr(events)
            return events, record

        # A broken connection: the same safe search runs through MCP, without an AI claim.
        events, record = turn("Show me vegetarian food under 400 rupees", 1)
        assert "without AI" in " ".join(record["replies"])
        assert record["attempts"][0]["outcome"] == "provider_error"
        assert record["attempts"][0]["failure_reason"] == "timeout"
        assert classify_inference(record["attempts"]) == ("failed", {"timeout": 1})
        assert demo.results[-1]["calls"] == ["search_restaurants"]
        dishes = [card["dish"] for card in events["recommendations"]["cards"]]
        assert dishes and all(
            d["price"] <= 400
            and d["veg_type"] == "veg"
            and d["allergens"] is not None
            and "peanut" not in d["allergens"]
            for d in dishes
        )
        # Contradictory accounting: the item is added once by the host and dispatch is fenced.
        events, record = turn("Add the first option", 2)
        assert "without AI" in " ".join(record["replies"])
        assert record["attempts"][0]["failure_reason"] == "usage_total"
        assert demo.results[-1]["calls"] == ["view_cart", "add_to_cart"]
        assert [line["quantity"] for line in events["cart_updated"]["cart"]["lines"]] == [1]
        # The cooldown refuses the next dispatch and the budget still applies locally.
        events, record = turn("Add 10 more of the same item", 2)
        assert "Continuing in local mode" in " ".join(record["replies"])
        cart = http.get("/api/cart", headers=headers).json()
        assert [line["quantity"] for line in cart["lines"]] == [1]
        assert cart["total_paise"] <= 40000
        for row in rows():
            assert row.reserved == CF_INPUT_TOKEN_BOUND and store.cf_neurons(row) >= 200
        assert [bool(row.retry_at) for row in rows()] == [False, True]
        assert http.get("/api/orders", headers=headers).json() == []


def test_old_schema_remains_local_until_upgrade(configure):
    with running() as http:
        engine = app.state.engine
        migrate(engine, command.downgrade, "0005")
        configure(engine)
        app.state.provider = WorkersAI(
            engine, transport=httpx.MockTransport(lambda _: pytest.fail("dispatch"))
        )
        demo = Scenario(http, issue(http))
        assert not demo.read()["cloudflare_offer"] and not demo.read()["ai"]
        path = "/api/genie/cloudflare-consent"
        assert (
            http.put(
                path,
                headers=demo.headers,
                json={
                    "notice": CF_NOTICE,
                    "accepted": True,
                },
            ).status_code
            == 403
        )
        assert http.delete(path, headers=demo.headers).status_code == 200
        assert demo.run("show veg food")["recommendations"]["cards"]


@pytest.mark.parametrize("status", [401, 429, 503, 302, 200])
def test_no_retry_and_permanent_failure(engine, grant, status):
    calls = []
    owner, jti = uuid4(), uuid4()
    access = grant(owner, jti)

    def handler(request):
        calls.append(True)
        return httpx.Response(status, headers={"retry-after": "120"}, text="private-error-detail")

    provider = WorkersAI(engine, owner, jti, httpx.MockTransport(handler))
    with pytest.raises(store.Quota if status == 429 else store.CloudflareFailed):
        asyncio.run(provider.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    assert calls == [True]
    with Session(engine) as db:
        row = db.scalars(select(Attempt).where(Attempt.model == CF_MODEL)).one()
        assert row.result["budget_scope"] == CF_SCOPE and row.result["status"] == status
        assert "private-error-detail" not in repr(row.result)
    if status == 429:
        with pytest.raises(store.Quota):
            store.reserve(engine, uuid4(), CF_MODEL, 8192, scope=CF_SCOPE, **access)


def test_authorization_before_reservation(engine, grant, monkeypatch):
    owner, jti = uuid4(), uuid4()
    access = grant(owner, jti)
    provider = WorkersAI(engine, owner, jti, httpx.MockTransport(lambda _: pytest.fail("dispatch")))
    assert provider.available()
    assert not provider.for_user(uuid4(), jti).available()
    assert not provider.for_user(owner, uuid4()).available()
    for name, value in [
        ("AI_ENABLED", "false"),
        ("AI_PROVIDER", "gemini"),
        ("CF_FREE_ACCOUNT_REVIEWED", "false"),
        ("CF_REVIEW_UNTIL", "bad"),
        ("CF_REVIEW_ACCOUNT_ID", "other"),
        ("PROVIDER_LEDGER_ID", str(uuid4())),
        ("CF_API_TOKEN", ""),
        ("CF_QUOTA_MODE", "invalid"),
    ]:
        with monkeypatch.context() as patch:
            patch.setenv(name, value)
            with pytest.raises(store.LocalOnly):
                asyncio.run(provider.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    with engine.begin() as conn:
        conn.execute(
            update(CloudflareConsent)
            .where(CloudflareConsent.user_id == owner)
            .values(expires_at=datetime.now(UTC))
        )
    with pytest.raises(store.LocalOnly):
        store.reserve(engine, uuid4(), CF_MODEL, 8192, scope=CF_SCOPE, **access)
    assert not provider.available()
    with Session(engine) as db:
        assert not db.scalars(select(Attempt).where(Attempt.model == CF_MODEL)).all()


def test_database_fence_enforces_cloudflare_session_and_role(engine, grant):
    owner, jti = uuid4(), uuid4()
    auth = grant(owner, jti)
    role = "cf_test_" + uuid4().hex
    with engine.connect() as conn, conn.begin():
        conn.exec_driver_sql(f"CREATE ROLE {role}")
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        conn.exec_driver_sql(f"GRANT SELECT ON provider_ledger,provider_eligibility TO {role}")
        conn.exec_driver_sql(
            f"GRANT SELECT, INSERT, DELETE ON cloudflare_session_consents TO {role}"
        )
        conn.exec_driver_sql(
            f"GRANT SELECT, INSERT, UPDATE(result,retry_at) ON provider_attempts TO {role}"
        )
        conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
        insert_attempt = text("""
            INSERT INTO provider_attempts(id,request_id,created_at,model,reserved,result)
            VALUES(gen_random_uuid(),gen_random_uuid(),now(),:model,8192,
            '{"budget_scope":"cloudflare-production-v1"}')
        """)
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(insert_attempt, {"model": CF_MODEL})
        conn.execute(
            text("SELECT set_config('twiggy.provider_ledger',:pin,true)"),
            {"pin": str(auth["ledger_id"])},
        )
        for session_id in (uuid4(), jti):
            conn.execute(
                text("SELECT set_config('twiggy.provider_owner',:owner,true)"),
                {"owner": f"{owner}:{session_id}"},
            )
            if session_id != jti:
                with pytest.raises(DBAPIError), conn.begin_nested():
                    conn.execute(insert_attempt, {"model": CF_MODEL})
            else:
                with conn.begin_nested():
                    conn.execute(insert_attempt, {"model": CF_MODEL})
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(insert_attempt, {"model": "synthetic-gemini"})
        for sql in (
            "UPDATE provider_eligibility SET unpaid_consent=true",
            "UPDATE provider_ledger SET state='active'",
            "UPDATE provider_attempts SET reserved=0",
            "DELETE FROM provider_attempts",
            "TRUNCATE provider_attempts",
        ):
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(text(sql))
        conn.execute(
            text("DELETE FROM cloudflare_session_consents WHERE user_id=:uid"), {"uid": owner}
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(insert_attempt, {"model": CF_MODEL})
        conn.rollback()


@pytest.mark.parametrize(
    "usage",
    [
        {"prompt_tokens": CF_INPUT_TOKEN_BOUND + 1, "completion_tokens": 10},
        {"prompt_tokens": 10, "completion_tokens": CF_OUTPUT_TOKEN_BOUND + 1},
        {"prompt_tokens": 10, "completion_tokens": -1},
        {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 9000},
        {
            "prompt_tokens": 10,
            "completion_tokens": 10,
            "completion_tokens_details": {"reasoning_tokens": 9000},
        },
    ],
)
def test_usage_outside_bound_fences_next_dispatch(engine, grant, monkeypatch, usage):
    owner, jti = uuid4(), uuid4()
    grant(owner, jti)
    requests = []
    if "total_tokens" not in usage:
        usage = usage | {"total_tokens": usage["prompt_tokens"] + usage["completion_tokens"]}

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=completion(usage))

    provider = WorkersAI(engine, owner, jti, httpx.MockTransport(handler))
    with pytest.raises((store.CloudflareExhausted, store.CloudflareFailed)):
        asyncio.run(provider.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    with Session(engine) as db:
        row = db.scalars(select(Attempt).where(Attempt.model == CF_MODEL)).one()
        hours = 24 if usage.get("completion_tokens") != -1 else 1
        assert timedelta(hours=hours, minutes=-1) < row.retry_at - datetime.now(UTC) <= timedelta(
            hours=hours
        )
        assert store.cf_neurons(row) >= 200
        if usage["total_tokens"] == 9000 or "completion_tokens_details" in usage:
            assert store.cf_neurons(row) > 200
    monkeypatch.setenv("CF_QUOTA_MODE", "production")
    with pytest.raises(store.CloudflareExhausted):
        asyncio.run(provider.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    assert len(requests) == 1


def test_quota_concurrent_day_and_lifetime(engine, grant):
    auth = grant(uuid4(), uuid4())
    now = datetime.now(UTC)

    def reserve(t):
        return store.reserve(engine, uuid4(), CF_MODEL, 8192, t, scope=CF_SCOPE, **auth)

    def concurrent(_):
        try:
            return reserve(now)
        except store.Quota:
            return None

    with ThreadPoolExecutor(4) as pool:
        assert sum(bool(ticket) for ticket in pool.map(concurrent, range(6))) == 2
    for i in range(3):
        reserve(now + timedelta(minutes=i + 2))
    with pytest.raises(store.Quota):
        reserve(now + timedelta(hours=23))
    for i in range(19):
        reserve(now + timedelta(days=i + 1, minutes=10))
    with pytest.raises(store.Quota):
        reserve(now + timedelta(days=22))


def test_cancelled_transport_burns_attempt(engine, grant):
    owner, jti = uuid4(), uuid4()
    grant(owner, jti)

    async def cancel(request):
        raise asyncio.CancelledError

    provider = WorkersAI(engine, owner, jti, httpx.MockTransport(cancel))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(provider.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    with Session(engine) as db:
        row = db.scalars(select(Attempt).where(Attempt.model == CF_MODEL)).one()
        assert row.result["outcome"] == "interrupted"


def test_production_last_slot_mode_switch_and_rollover(engine, grant, monkeypatch):
    assert store.neurons(CF_INPUT_TOKEN_BOUND, CF_OUTPUT_TOKEN_BOUND) == 163
    assert store.CF_RESERVATION == 200
    accounts = [grant(uuid4(), uuid4()) for _ in range(5)]
    start = datetime.now(UTC).replace(hour=23, minute=58, second=0, microsecond=0)
    # One pilot reservation and 43 production reservations leave exactly one shared slot.
    store.reserve(engine, uuid4(), CF_MODEL, 8192, start, scope=CF_SCOPE, **accounts[0])
    monkeypatch.setenv("CF_QUOTA_MODE", "production")

    def reserve(at, account):
        return store.reserve(
            engine, uuid4(), CF_MODEL, 8192, at, scope=CF_PRODUCTION_SCOPE, **account
        )

    for i in range(43):
        reserve(start + timedelta(minutes=i + 1), accounts[i % 5])
    end = start + timedelta(minutes=45)

    def last(account):
        try:
            return reserve(end, account)
        except store.CloudflareExhausted:
            return None

    with ThreadPoolExecutor(5) as pool:
        assert sum(bool(key) for key in pool.map(last, accounts)) == 1
    with pytest.raises(store.CloudflareExhausted):
        reserve(start + timedelta(days=1), accounts[1])
    assert reserve(start + timedelta(days=1, minutes=1), accounts[2])
    with pytest.raises(store.Quota):
        store.reserve(engine, uuid4(), CF_MODEL, 8192, end, scope=CF_SCOPE, **accounts[0])


def test_production_inflight_user_and_rate_limits(engine, grant, monkeypatch):
    accounts = [grant(uuid4(), uuid4()) for _ in range(5)]
    monkeypatch.setenv("CF_QUOTA_MODE", "production")
    now = datetime.now(UTC)

    def reserve(index, minute=0):
        return store.reserve(
            engine,
            uuid4(),
            CF_MODEL,
            8192,
            now + timedelta(minutes=minute),
            scope=CF_PRODUCTION_SCOPE,
            **accounts[index],
        )

    a, b = reserve(0), reserve(0)
    with pytest.raises(store.CloudflareExhausted):
        reserve(0)  # Two per owner per minute
    c = reserve(1)
    with pytest.raises(store.CloudflareExhausted):
        reserve(2)  # Three unsettled across accounts
    for key in (a, b, c):
        store.settle(engine, key, {"outcome": "interrupted"}, None)
    reserve(1)
    reserve(2)
    store.settle(engine, reserve(3), {"outcome": "ok"}, None)
    with pytest.raises(store.CloudflareExhausted):
        reserve(4)  # Six across accounts even after settlement
    for minute in range(1, 11):
        reserve(0, minute)
    with pytest.raises(store.CloudflareExhausted):
        reserve(0, 11)  # Twelve per account in a rolling day
    assert reserve(1, 11)


def test_usage_and_independent_cooldowns(engine, grant, authorize, monkeypatch):
    gemini = authorize(engine)
    original = gemini(uuid4(), "synthetic", 8192)
    try:
        store.settle(
            engine, original, {"outcome": "provider_error"}, datetime.now(UTC) + timedelta(hours=1)
        )
        with Session(engine) as db:
            historical = dict(db.get(Attempt, original).result)
        auth = grant(uuid4(), uuid4())
        request = uuid4()
        key = store.reserve(engine, request, CF_MODEL, 8192, scope=CF_SCOPE, **auth)
        with pytest.raises(store.Quota):
            store.reserve(engine, request, CF_MODEL, 8192, scope=CF_SCOPE, **auth)
        metrics = {}
        body = encode(completion(meter(80, prompt=60000)))
        assert read_call(body, ["view_cart"], metrics).name == "view_cart"
        store.settle(engine, key, metrics, None)
        with pytest.raises(store.Quota):
            store.reserve(engine, uuid4(), CF_MODEL, 8192, scope=CF_SCOPE, **auth)
        with Session(engine) as db:
            assert db.get(Attempt, original).result == historical
            assert db.get(Attempt, key).result["input"] == 60000
    finally:
        with engine.begin() as conn:
            conn.execute(delete(Attempt).where(Attempt.id == original))


@pytest.mark.parametrize(
    ("enabled", "selected", "provider"),
    [
        ("false", "cloudflare", None),
        ("true", "unknown", None),
        ("true", "cloudflare", "WorkersAI"),
        ("true", "gemini", "Gemini"),
    ],
)
def test_startup_selection(engine, monkeypatch, enabled, selected, provider):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("AI_ENABLED", enabled)
    monkeypatch.setenv("AI_PROVIDER", selected)
    with TestClient(app):
        actual = app.state.provider
        assert (type(actual).__name__ if actual else None) == provider

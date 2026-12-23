"""P11-A: disposable local databases and SDK fakes only; never the permanent ledger."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import delete, event, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db import build_engine
from app.genie import ledger_transfer as transfer
from app.genie import store
from app.genie.provider import Gemini
from app.main import app
from app.models import Attempt, ProviderEligibility, ProviderLedger
from genie_harness import Scenario
from mcp_smoke import issue, running
from testing import disposable, migrate


def test_operator_connection_policy(monkeypatch):
    from provider_ledger import operator_engine

    for side, host in (("source", "127.0.0.1"), ("target", "ep-test.example.neon.tech")):
        prefix = f"LEDGER_{side.upper()}_"
        for key, value in dict(
            HOST=host, PORT="5432", DB="synthetic", USER="test", PASSWORD="synthetic"
        ).items():
            monkeypatch.setenv(prefix + key, value)
        # Engine construction is lazy and never opens a connection in this test.
        engine = operator_engine(side)
        assert engine.url.host == host
        engine.dispose()
        monkeypatch.setenv("PGHOSTADDR", "127.0.0.1")
        with pytest.raises(transfer.TransferBlocked):
            operator_engine(side)
        monkeypatch.delenv("PGHOSTADDR")
        monkeypatch.setenv(prefix + "HOST", "a.neon.tech,b.neon.tech")
        with pytest.raises(transfer.TransferBlocked):
            operator_engine(side)


@contextmanager
def ledgers():
    with disposable() as a, disposable() as b:
        source, target = build_engine(a), build_engine(b)
        try:
            migrate(source)
            migrate(target)
            with source.begin() as conn:
                conn.execute(update(ProviderLedger).values(state="active"))
                now = datetime.now(UTC)
                conn.execute(
                    Attempt.__table__.insert(),
                    [
                        dict(
                            id=uuid4(),
                            request_id=uuid4(),
                            model="historical",
                            reserved=8192,
                            created_at=now - timedelta(seconds=i, microseconds=123456),
                            result={}
                            if i == 0
                            else {
                                "budget_scope": "p8-evaluation-v1",
                                "budget_run": "kept",
                                "outcome": "provider_error",
                                "input": None,
                                "nested": {"original": [True, "unchanged"]},
                            },
                            retry_at=None if i == 0 else now + timedelta(minutes=5),
                        )
                        for i in range(2)
                    ],
                )
            yield source, target
        finally:
            source.dispose()
            target.dispose()


def metadata(engine):
    with engine.connect() as conn:
        return transfer.control(conn)


def records(engine):
    with engine.connect() as conn:
        return transfer.snapshot(conn)


def test_scoped_retry_and_stale_target_grant(authorize):
    with ledgers() as (source, target):
        tid = uuid4()
        transfer.freeze(source, tid, metadata(target)["instance_id"], quiesced=True)
        authorize(target)
        with pytest.raises(transfer.TransferBlocked):
            transfer.copy(source, target, tid)
        with target.begin() as conn:
            conn.execute(delete(ProviderEligibility))
        transfer.copy(source, target, tid)
        authorize(target)
        with pytest.raises(transfer.TransferBlocked):
            transfer.activate(source, target, tid)
        with target.begin() as conn:
            conn.execute(delete(ProviderEligibility))
        transfer.activate(source, target, tid)
        first, second = authorize(target), authorize(target)
        rid, after_cooldown = uuid4(), datetime.now(UTC) + timedelta(minutes=10)
        first(rid, "synthetic", 8192, after_cooldown)
        with pytest.raises(store.Quota):
            first(rid, "synthetic", 8192, after_cooldown)
        second(rid, "synthetic", 8192, after_cooldown)
        assert len(records(target)[0]) == 4


def test_transactional_idempotent_cutover_fences_old_writers_and_second_destination(authorize):
    with ledgers() as (source, target):
        original = records(source)
        with pytest.raises(store.LocalOnly):
            store.reserve(target, uuid4(), "fake", 8192)
        tid, destination = uuid4(), metadata(target)["instance_id"]
        with pytest.raises(transfer.TransferBlocked):
            transfer.copy(source, target, tid)
        with pytest.raises(transfer.TransferBlocked):
            transfer.freeze(source, tid, destination, quiesced=False)
        frozen = transfer.freeze(source, tid, destination, quiesced=True)
        assert transfer.freeze(source, tid, destination, quiesced=True) == frozen
        with pytest.raises(transfer.TransferBlocked):
            transfer.freeze(source, tid, uuid4(), quiesced=True)
        # Raw DML represents an older client that has no application-level fence check.
        for statement in [
            "INSERT INTO provider_attempts"
            "(id,created_at,model,request_id,reserved,result,retry_at) "
            "SELECT gen_random_uuid(),created_at,model,request_id,reserved,result,retry_at "
            "FROM provider_attempts LIMIT 1",
            "UPDATE provider_attempts SET reserved=1",
            "DELETE FROM provider_attempts",
            "TRUNCATE provider_attempts",
            "UPDATE provider_ledger SET state='active'",
            "DELETE FROM provider_ledger",
            "TRUNCATE provider_ledger",
        ]:
            with pytest.raises(DBAPIError), source.begin() as conn:
                conn.execute(text(statement))
        with pytest.raises(store.LocalOnly):
            store.reserve(source, uuid4(), "fake", 8192)

        # The transfer is all-or-nothing even if the final metadata write fails.
        def interrupt(conn, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE provider_ledger") and "snapshot_digest" in statement:
                raise RuntimeError("injected local failure")

        event.listen(target, "before_cursor_execute", interrupt)
        try:
            with pytest.raises(RuntimeError):
                transfer.copy(source, target, tid)
        finally:
            event.remove(target, "before_cursor_execute", interrupt)
        assert metadata(target)["state"] == "unconfigured" and records(target)[0] == []
        assert records(source) == original
        staged = transfer.copy(source, target, tid)
        assert staged["state"] == "staged" and records(target) == original
        assert transfer.copy(source, target, tid) == staged
        with pytest.raises(store.LocalOnly):
            store.reserve(target, uuid4(), "fake", 8192)
        active = transfer.activate(source, target, tid)
        assert active["state"] == "active"
        assert transfer.activate(source, target, tid) == active
        assert transfer.copy(source, target, tid) == active
        assert records(source) == records(target) == original
        # Shared Retry-After survives the transfer and still blocks both budget scopes.
        reserve = authorize(target)
        for scope in store.BUDGET_CAPS:
            with pytest.raises(store.Quota):
                reserve(uuid4(), "fake", 8192, scope=scope)
        with disposable() as third:
            other = build_engine(third)
            try:
                migrate(other)
                with pytest.raises(transfer.TransferBlocked):
                    transfer.copy(source, other, tid)
                with pytest.raises(transfer.TransferBlocked):
                    transfer.activate(source, other, tid)
                assert records(other)[0] == []
            finally:
                other.dispose()


def test_transfer_refuses_conflicts_and_retains_global_quota(authorize):
    with ledgers() as (source, target):
        tid = uuid4()
        transfer.freeze(source, tid, metadata(target)["instance_id"], quiesced=True)
        with target.begin() as conn:
            conn.execute(update(ProviderLedger).values(state="active"))
        with pytest.raises(transfer.TransferBlocked):
            transfer.copy(source, target, tid)
        assert records(target)[0] == []
    with ledgers() as (source, target):
        # Use an old snapshot without cooldown to exercise the imported rolling counters.
        with source.begin() as conn:
            conn.execute(update(Attempt).values(retry_at=None, created_at=datetime.now(UTC)))
        tid = uuid4()
        transfer.freeze(source, tid, metadata(target)["instance_id"], quiesced=True)
        transfer.copy(source, target, tid)
        transfer.activate(source, target, tid)

        authorized = authorize(target)

        def reserve(i):
            try:
                return authorized(
                    uuid4(), "fake", 8192, scope="p6" if i % 2 else "p8-evaluation-v1"
                )
            except store.Quota:
                return None

        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(reserve, range(14)))
        assert sum(x is not None for x in results) == 10  # Two imported + ten new = 12.
        assert len(records(target)[0]) == 12
        transfer.copy(source, target, tid)  # Retry after new traffic never resets it.
        assert len(records(target)[0]) == 12


def test_unconfigured_wrong_identity_and_revoked_grants_never_create_attempts(engine, monkeypatch):
    from app.genie.eligibility import policy_current

    owner, token_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    for key, value in {
        "AI_ENABLED": "true",
        "GEMINI_ADULT_ONLY_REVIEWED": "true",
        "GEMINI_BILLING_DISABLED": "true",
        "GEMINI_SERVER_REGION": "IN",
        "GEMINI_UNPAID_REVIEW_FROM": now.isoformat(),
        "GEMINI_UNPAID_REVIEW_UNTIL": (now + timedelta(hours=1)).isoformat(),
    }.items():
        monkeypatch.setenv(key, value)
    assert policy_current()
    with Session(engine) as db, db.begin():
        db.add(
            ProviderEligibility(
                user_id=owner,
                token_id=token_id,
                adult_verified=True,
                country="IN",
                unpaid_consent=True,
                verified_at=now,
                expires_at=now + timedelta(minutes=30),
            )
        )
    try:
        before = records(engine)
        with pytest.raises(store.LocalOnly):
            store.reserve(engine, uuid4(), "fake", 8192, owner=owner)
        with pytest.raises(store.LocalOnly):
            store.reserve(engine, uuid4(), "fake", 8192, ledger_id=uuid4(), owner=owner)
        pin = metadata(engine)["instance_id"]
        monkeypatch.setenv("PROVIDER_LEDGER_ID", str(pin))
        monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
        assert Gemini(engine, owner=owner, token_id=token_id).available()
        assert not Gemini(engine, owner=uuid4(), token_id=token_id).available()
        assert not Gemini(engine, owner=owner, token_id=uuid4()).available()
        with engine.begin() as conn:
            conn.execute(
                update(ProviderEligibility)
                .where(ProviderEligibility.user_id == owner)
                .values(unpaid_consent=False)
            )
        with pytest.raises(store.LocalOnly):
            store.reserve(
                engine,
                uuid4(),
                "fake",
                8192,
                ledger_id=metadata(engine)["instance_id"],
                owner=owner,
                token_id=token_id,
            )
        assert not Gemini(engine, owner=owner, token_id=token_id).available()
        # Key lookup / SDK construction must never be reached for an unknown/revoked user.
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        with pytest.raises(store.LocalOnly):
            asyncio.run(
                Gemini(engine, owner=owner, token_id=token_id).propose(
                    ("show", "cart"), ["view_cart"], uuid4(), []
                )
            )
        assert records(engine) == before
    finally:
        with Session(engine) as db, db.begin():
            db.delete(db.get(ProviderEligibility, owner))


@pytest.mark.parametrize("ceiling", ["tokens", "day", "lifetime"])
def test_imported_reservations_enforce_token_day_and_lifetime_caps(ceiling, authorize):
    now = datetime(2026, 12, 22, 20, tzinfo=UTC)
    with ledgers() as (source, target):
        count = {"tokens": 1, "day": 400, "lifetime": 24}[ceiling]
        with source.begin() as conn:
            conn.execute(delete(Attempt))
            conn.execute(
                Attempt.__table__.insert(),
                [
                    dict(
                        id=uuid4(),
                        request_id=uuid4(),
                        model="historical",
                        created_at=now
                        if ceiling == "tokens"
                        else now - timedelta(minutes=2 if ceiling == "day" else 2880),
                        reserved=199999 if ceiling == "tokens" else 8192,
                        result={"budget_scope": "p8-evaluation-v1"}
                        if ceiling == "lifetime"
                        else {},
                        retry_at=None,
                    )
                    for _ in range(count)
                ],
            )
        tid = uuid4()
        transfer.freeze(source, tid, metadata(target)["instance_id"], quiesced=True)
        transfer.copy(source, target, tid)
        transfer.activate(source, target, tid)
        before = records(target)
        with pytest.raises(store.Quota):
            authorize(target)(uuid4(), "fake", 8192, now, scope="p8-evaluation-v1")
        assert records(target) == before == records(source)


def test_ineligible_request_uses_local_flow_and_client_cannot_self_authorize(engine, monkeypatch):
    monkeypatch.setenv("AI_ENABLED", "false")
    monkeypatch.delenv("PROVIDER_LEDGER_ID", raising=False)
    before = records(engine)
    with running() as http:
        app.state.provider = Gemini(engine)
        demo = Scenario(http, issue(http, budget=4000))
        assert demo.read()["ai"] is False
        payload = demo.payload("show cart") | {"adult_verified": True, "unpaid_consent": True}
        response = http.post("/api/genie/turn", headers=demo.headers, json=payload)
        assert response.status_code == 422
        assert demo.run("show veg food")["recommendations"]["cards"]
        assert demo.run("add first")["cart_updated"]["cart"]["lines"]
        assert "review_required" in demo.run("preview")
        assert "order_placed" not in demo.run("no")
        assert all(not row["attempts"] and not row["safety_violations"] for row in demo.results)
    assert records(engine) == before


def test_populated_0004_parallel_cutover_and_runtime_permissions(authorize):
    with disposable() as a, disposable() as b:
        source, target = build_engine(a), build_engine(b)
        try:
            migrate(source, command.upgrade, "0004")
            with source.begin() as conn:
                conn.execute(
                    text("""
                    INSERT INTO provider_attempts(id,request_id,created_at,model,reserved,result)
                    VALUES(gen_random_uuid(),gen_random_uuid(),now(),'old',8192,
                           '{"usage":[0.123456789012345678901234567890]}'::jsonb)
                """)
                )
            before = records(source)
            migrate(source)
            migrate(target)
            assert records(source) == before
            tid, dest = uuid4(), metadata(target)["instance_id"]
            for action in (
                lambda: transfer.freeze(source, tid, dest, quiesced=True),
                lambda: transfer.copy(source, target, tid),
                lambda: transfer.activate(source, target, tid),
            ):
                with ThreadPoolExecutor(2) as pool:
                    futures = [pool.submit(action) for _ in range(2)]
                    assert futures[0].result() == futures[1].result()
            assert records(target) == before
            for engine, state in [(source, "frozen"), (target, "active")]:
                with pytest.raises(DBAPIError):
                    migrate(engine, command.downgrade, "0004")
                assert metadata(engine)["state"] == state and records(engine) == before
                migrate(engine, command.check)
            authorized = authorize(target)
            historical = before[0][0]["id"]
            role = "audit_runtime_" + uuid4().hex
            with target.connect() as conn:
                # Role and grants exist only in this uncommitted transaction.
                conn.exec_driver_sql(f"CREATE ROLE {role}")
                conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
                conn.exec_driver_sql(
                    f"GRANT SELECT ON provider_ledger,provider_eligibility TO {role}"
                )
                conn.exec_driver_sql(
                    f"GRANT SELECT, INSERT, UPDATE(result,retry_at) ON provider_attempts TO {role}"
                )
                conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
                for sql in [
                    "UPDATE provider_ledger SET state='active'",
                    "UPDATE provider_eligibility SET unpaid_consent=true",
                    "DELETE FROM provider_retained_attempts",
                    "UPDATE provider_attempts SET reserved=0",
                    "DELETE FROM provider_attempts",
                    "TRUNCATE provider_attempts",
                    "ALTER TABLE provider_attempts DISABLE TRIGGER USER",
                    "UPDATE provider_attempts SET result='{}' WHERE id=:id",
                ]:
                    with pytest.raises(DBAPIError), conn.begin_nested():
                        conn.execute(text(sql), {"id": historical})
                insert = text("""
                    INSERT INTO provider_attempts(id,request_id,created_at,model,reserved,result)
                    VALUES(:id,gen_random_uuid(),now(),'synthetic',8192,'{"budget_scope":"p6"}')
                """)
                key = uuid4()
                with pytest.raises(DBAPIError), conn.begin_nested():
                    conn.execute(insert, {"id": key})  # Legacy insert on active target.
                conn.execute(
                    text(
                        "SELECT set_config('twiggy.provider_ledger',:pin,true), "
                        "set_config('twiggy.provider_owner',:owner,true)"
                    ),
                    dict(
                        pin=str(dest),
                        owner=f"{authorized.keywords['owner']}:{authorized.keywords['token_id']}",
                    ),
                )
                conn.execute(insert, {"id": key})
                assert (
                    conn.execute(
                        text(
                            "UPDATE provider_attempts SET result=result || "
                            '\'{"outcome":"ok"}\' WHERE id=:id'
                        ),
                        {"id": key},
                    ).rowcount
                    == 1
                )
            assert records(target) == before
        finally:
            source.dispose()
            target.dispose()

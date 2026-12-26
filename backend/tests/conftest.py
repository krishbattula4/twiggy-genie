import os
import secrets
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import build_engine
from app.genie import store
from app.main import app
from app.models import ProviderEligibility, ProviderLedger
from testing import disposable, migrate


@pytest.fixture(scope="session", autouse=True)
def engine():
    with disposable() as config, pytest.MonkeyPatch.context() as patch:
        patch.setenv("POSTGRES_DB", config.database)
        patch.setenv("AI_ENABLED", "false")
        patch.setenv("JWT_SECRET", secrets.token_hex(48))
        db = build_engine(config)
        try:
            migrate(db)
            # Synthetic disposable ledger only. Production starts unconfigured and is
            # activated solely by the reviewed, fenced transfer procedure.
            with db.begin() as conn:
                conn.execute(
                    text("""
                    UPDATE provider_ledger SET state='active', source_id=gen_random_uuid(),
                    transfer_id=gen_random_uuid(), snapshot_count=1, frozen_at=now(),
                    snapshot_digest=repeat('0',64) WHERE id=1
                """)
                )
            yield db
        finally:
            db.dispose()


@pytest.fixture
def client(engine):
    with TestClient(app) as api:
        assert app.state.engine.url.database == os.environ["POSTGRES_DB"]
        yield api


@pytest.fixture
def authorize(monkeypatch):
    """Issue a disposable grant for accounting-only tests. No provider is constructed."""
    now = datetime.now(UTC)
    until = now + timedelta(hours=1)
    for key, value in {
        "AI_ENABLED": "true",
        "GEMINI_ADULT_ONLY_REVIEWED": "true",
        "GEMINI_BILLING_DISABLED": "true",
        "GEMINI_SERVER_REGION": "IN",
        "GEMINI_UNPAID_REVIEW_FROM": now.isoformat(),
        "GEMINI_UNPAID_REVIEW_UNTIL": until.isoformat(),
    }.items():
        monkeypatch.setenv(key, value)

    def bind(engine):
        owner, token_id = uuid4(), uuid4()
        with Session(engine) as db, db.begin():
            pin = db.get(ProviderLedger, 1).instance_id
            db.add(
                ProviderEligibility(
                    user_id=owner,
                    token_id=token_id,
                    adult_verified=True,
                    country="IN",
                    unpaid_consent=True,
                    verified_at=now,
                    expires_at=until,
                )
            )
        return partial(store.reserve, engine, owner=owner, token_id=token_id, ledger_id=pin)

    return bind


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
def earlier_request(monkeypatch):
    """For tests of the 512-token model request itself. Recovery replaces that request, and
    test_understanding.py holds the same checks for it."""
    monkeypatch.setenv("GENIE_RECOVERY", "false")

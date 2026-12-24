"""Offline startup checks. Never connect to a database or provider."""

import os
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from app.genie.eligibility import cf_policy_current, cf_startup_gates
from app.models import ProviderLedger


def test_startup_gates_are_boolean_and_fail_closed():
    now = datetime.now(UTC)
    pin = uuid4()
    ledger = ProviderLedger(
        state="active", instance_id=pin, source_id=uuid4(), transfer_id=uuid4(),
        frozen_at=now, snapshot_count=1, snapshot_digest="synthetic",
    )
    env = {
        "AI_ENABLED": "true", "AI_PROVIDER": "cloudflare", "CF_QUOTA_MODE": "pilot",
        "CF_ACCOUNT_ID": "a" * 32, "CF_REVIEW_ACCOUNT_ID": "a" * 32,
        "CF_API_TOKEN": "synthetic", "CF_FREE_ACCOUNT_REVIEWED": "true",
        "CF_REVIEW_FROM": (now - timedelta(hours=1)).isoformat(),
        "CF_REVIEW_UNTIL": (now + timedelta(hours=1)).isoformat(),
        "PROVIDER_LEDGER_ID": str(pin),
    }
    with patch.dict(os.environ, env, clear=True), patch("sqlalchemy.orm.Session") as session:
        db = session.return_value.__enter__.return_value
        db.scalar.return_value = True
        db.get.return_value = ledger
        gates = cf_startup_gates(Mock())
        assert all(value is True for value in gates.values())
        assert cf_policy_current(now)
        assert not cf_policy_current(now + timedelta(hours=1))
        for key in env:
            with patch.dict(os.environ, {key: " " if key == "CF_API_TOKEN" else "invalid"}):
                failed = cf_startup_gates(Mock())
                assert failed.keys() == gates.keys()
                assert all(type(value) is bool for value in failed.values())
                assert not all(failed.values())
                if key != "PROVIDER_LEDGER_ID":
                    assert not cf_policy_current(now)
        ledger.snapshot_count = 0
        assert not cf_startup_gates(Mock())["snapshot_positive"]
        session.side_effect = RuntimeError("synthetic private connection error")
        failed = cf_startup_gates(Mock())
        assert failed.keys() == gates.keys()
        assert not failed["database_checked"]
        assert all(type(value) is bool for value in failed.values())

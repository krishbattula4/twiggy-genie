"""Monotonic cutover: commit the source fence before any destination write.

There is deliberately no distributed transaction or automatic thaw/rollback. A failed
copy leaves AI unavailable, with all source rows retained. Only operators use this module.
"""

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Text, cast, select, text, update

from ..models import Attempt, CloudflareConsent, ProviderEligibility, ProviderLedger

LOCK = 6781306
RECEIPT = ("transfer_id", "snapshot_digest", "snapshot_count", "frozen_at")


class TransferBlocked(Exception):
    """Fixed error category; never expose database messages or row payloads."""


def lock(conn):
    conn.execute(text("SET LOCAL lock_timeout = '5s'"))
    conn.execute(text("SET LOCAL statement_timeout = '30s'"))
    conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK})
    conn.execute(text("LOCK TABLE provider_attempts IN ACCESS EXCLUSIVE MODE"))


def require_empty_grants(conn):
    conn.execute(text("LOCK TABLE provider_eligibility, cloudflare_session_consents IN SHARE MODE"))
    for grants in (ProviderEligibility, CloudflareConsent):
        if conn.scalar(select(grants.user_id).limit(1)):
            raise TransferBlocked


def control(conn):
    row = conn.execute(select(ProviderLedger.__table__)).mappings().one()
    return dict(row)


def snapshot(conn):
    # Preserve PostgreSQL JSONB numerics exactly, including nested decimals.
    cols = [
        cast(col, Text).label("result") if col.name == "result" else col
        for col in Attempt.__table__.columns
    ]
    rows = [dict(r) for r in conn.execute(select(*cols).order_by(Attempt.id)).mappings()]
    return rows, fingerprint(rows)


def fingerprint(rows):
    def encode(value):
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, datetime):
            return value.astimezone(UTC).isoformat(timespec="microseconds")
        raise TypeError

    payload = json.dumps(
        rows, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def retains(actual, original, digest):
    ids = {r["id"] for r in original}
    baseline = [r for r in actual if r["id"] in ids]
    return len(baseline) == len(original) and fingerprint(baseline) == digest


def freeze(source, transfer_id: UUID, destination_id: UUID, *, quiesced: bool):
    """Caller must stop/drain every writer and revoke old runtime access first."""
    if not quiesced:
        raise TransferBlocked
    with source.begin() as conn:
        lock(conn)
        state = control(conn)
        rows, digest = snapshot(conn)
        if destination_id == state["instance_id"]:
            raise TransferBlocked
        if state["state"] == "frozen":
            if (
                state["transfer_id"] != transfer_id
                or state["destination_id"] != destination_id
                or state["snapshot_digest"] != digest
                or state["snapshot_count"] != len(rows)
            ):
                raise TransferBlocked
            return state
        if state["state"] not in {"unconfigured", "active"} or not rows:
            # An empty/new database is never silently adopted as the permanent source.
            raise TransferBlocked
        conn.execute(
            update(ProviderLedger)
            .where(ProviderLedger.id == 1)
            .values(
                state="frozen",
                transfer_id=transfer_id,
                destination_id=destination_id,
                snapshot_digest=digest,
                snapshot_count=len(rows),
                frozen_at=datetime.now(UTC),
            )
        )
        return control(conn)


def frozen_snapshot(conn, transfer_id):
    conn.execute(text("SET LOCAL lock_timeout = '5s'"))
    conn.execute(text("SET LOCAL statement_timeout = '30s'"))
    conn.execute(select(ProviderLedger.id).with_for_update(read=True))
    state = control(conn)
    rows, digest = snapshot(conn)
    if (
        state["state"] != "frozen"
        or state["transfer_id"] != transfer_id
        or state["snapshot_digest"] != digest
        or state["snapshot_count"] != len(rows)
    ):
        raise TransferBlocked
    return state, rows


def matches(source, target):
    return (
        source["destination_id"] == target["instance_id"]
        and source["instance_id"] == target["source_id"]
        and source["lineage_id"] == target["lineage_id"]
        and all(source[k] == target[k] for k in RECEIPT)
    )


def copy(source, destination, transfer_id: UUID):
    """All-or-nothing import; retry checks the original receipt and every original column."""
    with source.begin() as src:
        original, rows = frozen_snapshot(src, transfer_id)
        with destination.begin() as dst:
            lock(dst)
            target = control(dst)
            if original["destination_id"] != target["instance_id"]:
                raise TransferBlocked
            if target["state"] in {"staged", "active"}:
                if not matches(original, target):
                    raise TransferBlocked
                actual, _ = snapshot(dst)
                if not retains(actual, rows, original["snapshot_digest"]):
                    raise TransferBlocked
                if target["state"] == "staged" and len(actual) != len(rows):
                    raise TransferBlocked
                return target
            if target["state"] != "unconfigured" or snapshot(dst)[0]:
                raise TransferBlocked
            require_empty_grants(dst)
            # Transient active state is invisible outside this transaction. The DB trigger
            # permits this operator insert without a session-level bypass available to clients.
            dst.execute(
                update(ProviderLedger)
                .where(ProviderLedger.id == 1)
                .values(state="active", transfer_id=transfer_id)
            )
            if rows:
                dst.execute(
                    text("""
                    INSERT INTO provider_attempts
                        (id,created_at,request_id,model,reserved,result,retry_at)
                    VALUES (:id,:created_at,:request_id,:model,:reserved,
                            CAST(:result AS jsonb),:retry_at)
                """),
                    rows,
                )
                dst.execute(
                    text("INSERT INTO provider_retained_attempts SELECT id FROM provider_attempts")
                )
            if snapshot(dst) != (rows, original["snapshot_digest"]):
                raise TransferBlocked
            dst.execute(
                update(ProviderLedger)
                .where(ProviderLedger.id == 1)
                .values(
                    state="staged",
                    lineage_id=original["lineage_id"],
                    source_id=original["instance_id"],
                    destination_id=None,
                    **{k: original[k] for k in RECEIPT},
                )
            )
            return control(dst)


def activate(source, destination, transfer_id: UUID):
    """Separate manual action; never activates a second destination or thaws a source."""
    with source.begin() as src:
        original, rows = frozen_snapshot(src, transfer_id)
        with destination.begin() as dst:
            lock(dst)
            target = control(dst)
            if not matches(original, target) or target["state"] not in {"staged", "active"}:
                raise TransferBlocked
            actual, digest = snapshot(dst)
            if target["state"] == "active":
                if not retains(actual, rows, original["snapshot_digest"]):
                    raise TransferBlocked
                return target
            if actual != rows or digest != original["snapshot_digest"]:
                raise TransferBlocked
            require_empty_grants(dst)
            dst.execute(update(ProviderLedger).where(ProviderLedger.id == 1).values(state="active"))
            return control(dst)

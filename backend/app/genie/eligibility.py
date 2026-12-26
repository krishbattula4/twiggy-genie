"""Fail-closed unpaid-provider policy. No age/location is inferred from profile or IP."""

import os
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid5

from sqlalchemy import func, select

from ..models import CloudflareConsent, ProviderEligibility, ProviderLedger, User

# Deliberately narrower than Google's list: P11-A prepares India-only adult access.
# Expanding regions or admitting a public/minor-likely audience needs a new owner review.
COUNTRIES = frozenset({"IN"})
SERVER_REGIONS = frozenset({"IN", "SG", "US"})


def policy_current(now=None):
    now = now or datetime.now(UTC)
    try:
        start = datetime.fromisoformat(os.getenv("GEMINI_UNPAID_REVIEW_FROM", ""))
        until = datetime.fromisoformat(os.getenv("GEMINI_UNPAID_REVIEW_UNTIL", ""))
        return (
            start <= now < until <= start + timedelta(days=30)
            and os.getenv("AI_ENABLED", "false").lower() == "true"
            and os.getenv("AI_PROVIDER", "gemini") == "gemini"
            and os.getenv("GEMINI_ADULT_ONLY_REVIEWED") == "true"
            and os.getenv("GEMINI_BILLING_DISABLED") == "true"
            and os.getenv("GEMINI_SERVER_REGION") in SERVER_REGIONS
        )
    except (ValueError, TypeError):
        return False


def grant_current(grant, now=None):
    now = now or datetime.now(UTC)
    try:
        return bool(
            grant
            and grant.adult_verified is True
            and grant.unpaid_consent is True
            and grant.country in COUNTRIES
            and grant.verified_at
            <= now
            < grant.expires_at
            <= grant.verified_at + timedelta(hours=1)
        )
    except (TypeError, AttributeError):
        return False


CF_MODEL = "@cf/openai/gpt-oss-20b"
CF_SCOPE = "cloudflare-pilot-v1"
CF_PRODUCTION_SCOPE = "cloudflare-production-v1"
CF_NOTICE = "workers-ai-v2"  # The text a customer must have been shown.
CF_RECORD = "workers-ai-v1"  # The only label the database fence accepts in a stored row.
CF_INPUT_BYTES_LIMIT = 4096
CF_INPUT_TOKEN_BOUND = 8192
CF_OUTPUT_TOKEN_BOUND = 512
# The understanding layer needs room for reasoning. Its worst case still fits one reservation.
CF_ADVICE_TOKEN_BOUND = 1024
# Also enforced by the database trigger, whatever this value says.
CF_CONSENT_LIFETIME = timedelta(hours=1)


def cf_scope():
    return {"pilot": CF_SCOPE, "production": CF_PRODUCTION_SCOPE}.get(
        os.getenv("CF_QUOTA_MODE", "pilot")
    )


def cf_policy_gates(now=None):
    now = now or datetime.now(UTC)
    account = os.getenv("CF_ACCOUNT_ID", "")
    gates = {
        "enabled": os.getenv("AI_ENABLED", "false").lower() == "true",
        "provider_selected": os.getenv("AI_PROVIDER") == "cloudflare",
        "quota_valid": cf_scope() is not None,
        "account_valid": bool(re.fullmatch("[0-9a-f]{32}", account)),
        "token_present": bool(os.getenv("CF_API_TOKEN", "").strip()),
        "account_matches": bool(account and os.getenv("CF_REVIEW_ACCOUNT_ID") == account),
        "free_reviewed": os.getenv("CF_FREE_ACCOUNT_REVIEWED") == "true",
    }

    def review_date(key):
        try:
            value = datetime.fromisoformat(os.environ[key])
            return value if value.utcoffset() is not None else None
        except (KeyError, ValueError, OverflowError):
            return None

    start = review_date("CF_REVIEW_FROM")
    until = review_date("CF_REVIEW_UNTIL")
    gates.update(
        start_valid=start is not None,
        end_valid=until is not None,
        started=False,
        unexpired=False,
        duration_valid=False,
    )
    try:
        gates["started"] = start is not None and start <= now
        gates["unexpired"] = until is not None and now < until
        if start and until:
            gates["duration_valid"] = timedelta(0) < until - start <= timedelta(days=30)
    except (TypeError, OverflowError):
        pass
    return gates


def cf_policy_current(now=None):
    return all(cf_policy_gates(now).values())


def cf_startup_gates(engine):
    from sqlalchemy.orm import Session

    gates = cf_policy_gates()
    try:
        pin = UUID(os.getenv("PROVIDER_LEDGER_ID", ""))
    except ValueError:
        pin = None
    gates["pin_valid"] = pin is not None
    gates.update(
        consent_schema=False, ledger_present=False, ledger_active=False, pin_matches=False,
        source_present=False, transfer_present=False, frozen=False, snapshot_positive=False,
        digest_present=False, ledger_accepts=False, database_checked=False,
    )
    try:
        with Session(engine) as db:
            gates["consent_schema"] = cf_consent_schema(db)
            ledger = db.get(ProviderLedger, 1)
            gates["ledger_present"] = ledger is not None
            gates["source_present"] = bool(ledger and ledger.source_id)
            gates["transfer_present"] = bool(ledger and ledger.transfer_id)
            gates["frozen"] = bool(ledger and ledger.frozen_at)
            gates["snapshot_positive"] = bool(ledger and (ledger.snapshot_count or 0) > 0)
            gates["digest_present"] = bool(ledger and ledger.snapshot_digest)
            gates["ledger_active"] = bool(ledger and ledger.state == "active")
            gates["pin_matches"] = bool(ledger and pin and ledger.instance_id == pin)
            gates["ledger_accepts"] = bool(ledger and pin and ledger.accepts_provider(pin))
            gates["database_checked"] = True
    except Exception:
        # Diagnostics must neither expose connection errors nor prevent local fallback.
        gates["database_checked"] = False
    return gates


def cf_configured(db):
    if not cf_policy_current() or not cf_consent_schema(db):
        return False
    try:
        pin = UUID(os.getenv("PROVIDER_LEDGER_ID", ""))
    except ValueError:
        return False
    ledger = db.get(ProviderLedger, 1)
    return bool(ledger and ledger.accepts_provider(pin))


def cf_consent_schema(db):
    # Existing installations can still use deterministic Genie before the approved upgrade.
    return db.scalar(select(func.to_regclass("public.cloudflare_session_consents"))) is not None


def cf_consent_key(login):
    """The stored identity of a consent: this login and this version of the notice.

    The database fence looks consents up by this value, so an approval of an older text, given
    before a release or in a page that was left open, can never admit a request.
    """
    return uuid5(login, CF_NOTICE)


def cf_consent_until(db, owner, token_id):
    """When the current consent ends by itself. Validity is always decided by `cf_consented`."""
    return db.scalar(select(CloudflareConsent.expires_at).where(
        CloudflareConsent.user_id == owner, CloudflareConsent.token_id == token_id,
        CloudflareConsent.expires_at > func.now(),
    ))


def cf_consented(db, owner, token_id, now=None):
    now = now or datetime.now(UTC)
    return (
        db.scalar(
            select(CloudflareConsent.token_id)
            .join(User)
            .where(
                CloudflareConsent.user_id == owner,
                CloudflareConsent.token_id == token_id,
                CloudflareConsent.notice == CF_RECORD,
                CloudflareConsent.accepted_at <= now,
                CloudflareConsent.expires_at > now,
                CloudflareConsent.expires_at <= CloudflareConsent.accepted_at + timedelta(hours=1),
                User.auth_version == CloudflareConsent.auth_version,
                ~User.disabled,
                (User.expires_at.is_(None) | (User.expires_at > now)),
            )
        )
        is not None
    )


def permitted(db, owner, token_id, now=None, *, cloudflare=False):
    if cloudflare:
        return (
            cf_policy_current(now)
            and cf_consent_schema(db)
            and cf_consented(db, owner, token_id, now)
        )

    return (
        policy_current(now)
        and isinstance(owner, UUID)
        and isinstance(token_id, UUID)
        and (grant := db.get(ProviderEligibility, owner)) is not None
        and grant.token_id == token_id
        and grant_current(grant, now)
    )

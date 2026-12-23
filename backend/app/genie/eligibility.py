"""Fail-closed unpaid-provider policy. No age/location is inferred from profile or IP."""

import os
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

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
CF_NOTICE = "workers-ai-v1"
CF_INPUT_BYTES_LIMIT = 4096
CF_INPUT_TOKEN_BOUND = 8192
CF_OUTPUT_TOKEN_BOUND = 512


def cf_scope():
    return {"pilot": CF_SCOPE, "production": CF_PRODUCTION_SCOPE}.get(
        os.getenv("CF_QUOTA_MODE", "pilot")
    )


def cf_policy_current(now=None):
    now = now or datetime.now(UTC)
    try:
        start = datetime.fromisoformat(os.environ["CF_REVIEW_FROM"])
        until = datetime.fromisoformat(os.environ["CF_REVIEW_UNTIL"])
        return (
            start <= now < until <= start + timedelta(days=30)
            and os.getenv("AI_ENABLED", "false").lower() == "true"
            and os.getenv("AI_PROVIDER") == "cloudflare"
            and cf_scope() is not None
            and bool(re.fullmatch("[0-9a-f]{32}", os.getenv("CF_ACCOUNT_ID", "")))
            and bool(os.getenv("CF_API_TOKEN", "").strip())
            and os.getenv("CF_REVIEW_ACCOUNT_ID") == os.getenv("CF_ACCOUNT_ID")
            and os.getenv("CF_FREE_ACCOUNT_REVIEWED") == "true"
        )
    except (KeyError, TypeError, ValueError):
        return False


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


def cf_consented(db, owner, token_id, now=None):
    now = now or datetime.now(UTC)
    return (
        db.scalar(
            select(CloudflareConsent.token_id)
            .join(User)
            .where(
                CloudflareConsent.user_id == owner,
                CloudflareConsent.token_id == token_id,
                CloudflareConsent.notice == CF_NOTICE,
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

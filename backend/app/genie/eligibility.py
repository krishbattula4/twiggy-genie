"""Fail-closed unpaid-provider policy. No age/location is inferred from profile or IP."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID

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


def permitted(db, owner, token_id, now=None):
    from ..models import ProviderEligibility

    return (
        policy_current(now)
        and isinstance(owner, UUID)
        and isinstance(token_id, UUID)
        and (grant := db.get(ProviderEligibility, owner)) is not None
        and grant.token_id == token_id
        and grant_current(grant, now)
    )

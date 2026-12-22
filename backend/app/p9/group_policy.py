"""Pure, zero-DB invariant checks for the isolated P9 group-ordering design.

Reuses app.commerce.policy.intersect and app.commerce.checkout.approvals_required.
No routes, migrations, or MCP bindings are modified here.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..commerce.checkout import approvals_required
from ..commerce.context import digest
from ..commerce.contracts import Effective, Limits
from ..commerce.policy import intersect

GroupAction = Literal[
    "add_item",
    "update_item",
    "remove_item",
    "remove_member",
    "invite",
    "revoke_invite",
    "lock",
    "preview",
    "confirm",
    "view_private_prefs",
]
GroupState = Literal["OPEN", "LOCKED", "PLACED", "CANCELLED", "EXPIRED"]

DEFAULT_INVITE_TTL_MINUTES = 30
MAX_INVITE_TTL_MINUTES = 240
CONFIRM_TTL_MINUTES = 5


class GroupPolicyError(Exception):
    def __init__(self, code: str, message: str = ""):
        self.code = code
        super().__init__(message or code)


class InviteRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invite_id: UUID
    group_id: UUID
    token_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime
    expires_at: datetime
    max_uses: int = Field(ge=1, le=50)
    uses: int = Field(default=0, ge=0)
    revoked_at: datetime | None = None


class GroupMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    member_id: UUID
    user_id: UUID
    display_alias: str = Field(min_length=1, max_length=32)
    rules: Effective
    budget_paise: int | None = Field(default=None, ge=1)
    active: bool = True


class GroupItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    member_id: UUID
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    restaurant_id: str = Field(pattern=r"^R[0-9]{3}$")
    quantity: int = Field(ge=1, le=99)
    unit_paise: int = Field(ge=1)

    @property
    def subtotal_paise(self) -> int:
        return self.quantity * self.unit_paise


class GroupConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    group_id: UUID
    owner_id: UUID
    group_version: int = Field(ge=1)
    snapshot_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    total_paise: int = Field(ge=1)
    approvals_required: int = Field(ge=1, le=2)
    created_at: datetime
    expires_at: datetime
    state: Literal["pending", "first", "consumed", "void"] = "pending"


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_invite(
    *,
    invite_id: UUID,
    group_id: UUID,
    now: datetime,
    ttl_minutes: int = DEFAULT_INVITE_TTL_MINUTES,
    max_uses: int = 10,
) -> tuple[str, InviteRecord]:
    """Generate a CSPRNG invite token and return (raw_once, hashed_record)."""
    if not 1 <= ttl_minutes <= MAX_INVITE_TTL_MINUTES:
        raise GroupPolicyError("invalid_invite_ttl")
    if not 1 <= max_uses <= 50:
        raise GroupPolicyError("invalid_max_uses")
    raw_token = secrets.token_urlsafe(32)
    record = InviteRecord(
        invite_id=invite_id,
        group_id=group_id,
        token_sha256=hash_invite_token(raw_token),
        created_at=now,
        expires_at=now + timedelta(minutes=ttl_minutes),
        max_uses=max_uses,
    )
    return raw_token, record


def validate_invite(record: InviteRecord, raw_token: str, *, now: datetime) -> None:
    """Validate an invite token in constant time with expiry, revocation and use bounds."""
    if not raw_token or not isinstance(raw_token, str):
        raise GroupPolicyError("invite_invalid")
    candidate = hash_invite_token(raw_token)
    if not hmac.compare_digest(record.token_sha256, candidate):
        raise GroupPolicyError("invite_invalid")
    if record.revoked_at is not None:
        raise GroupPolicyError("invite_revoked")
    if not (record.created_at <= now < record.expires_at):
        raise GroupPolicyError("invite_expired")
    if record.uses >= record.max_uses:
        raise GroupPolicyError("invite_exhausted")


def combine_group_rules(
    member_rules: list[Effective],
    group_limits: Limits | None = None,
) -> Effective:
    """Compute strictest intersection across active members using policy.intersect()."""
    if not member_rules:
        raise GroupPolicyError("empty_group")
    combined = member_rules[0]
    unresolved = set(combined.unresolved)
    for rules in member_rules[1:]:
        unresolved.update(rules.unresolved)
        combined = intersect(
            combined,
            Limits(
                diet=rules.diet,
                allergens=rules.allergens,
                max_total_paise=rules.max_total_paise,
                max_eta_minutes=rules.max_eta_minutes,
            ),
        )
    if group_limits is not None:
        combined = intersect(combined, group_limits)
        unresolved.update(combined.unresolved)
    combined = combined.model_copy(update={"unresolved": sorted(unresolved)})
    if combined.unresolved:
        raise GroupPolicyError("allergen_unknown", "Unresolved allergen blocks group ordering")
    return combined


def validate_member_access(
    *,
    actor_id: UUID,
    owner_id: UUID,
    action: GroupAction,
    target_member_user_id: UUID | None = None,
) -> None:
    """Enforce owner-only group controls and participant self-only item mutations."""
    owner_only = {
        "remove_member",
        "invite",
        "revoke_invite",
        "lock",
        "preview",
        "confirm",
    }
    if action in owner_only:
        if actor_id != owner_id:
            raise GroupPolicyError("owner_required")
        return
    if action in {"add_item", "update_item", "remove_item", "view_private_prefs"}:
        if target_member_user_id is None:
            raise GroupPolicyError("member_missing")
        if actor_id != target_member_user_id:
            raise GroupPolicyError("participant_isolation")
        return
    raise GroupPolicyError("invalid_action")


def redact_group_summary(
    *,
    members: list[GroupMember],
    items: list[GroupItem],
    viewer_id: UUID,
    owner_id: UUID,
) -> dict:
    """Return non-PII group summary; strip raw allergens/budgets of other members."""
    by_member: dict[UUID, list[GroupItem]] = {}
    for item in items:
        by_member.setdefault(item.member_id, []).append(item)
    lines = []
    total_paise = 0
    for member in members:
        if not member.active:
            continue
        m_items = by_member.get(member.member_id, [])
        m_total = sum(i.subtotal_paise for i in m_items)
        total_paise += m_total
        entry = {
            "member_id": str(member.member_id),
            "display_alias": member.display_alias,
            "is_self": member.user_id == viewer_id,
            "subtotal_paise": m_total,
            "items": [
                {
                    "dish_id": i.dish_id,
                    "restaurant_id": i.restaurant_id,
                    "quantity": i.quantity,
                    "unit_paise": i.unit_paise,
                    "subtotal_paise": i.subtotal_paise,
                }
                for i in m_items
            ],
        }
        # Only a member sees their own raw allergen list and personal budget cap.
        if member.user_id == viewer_id:
            entry["allergens"] = list(member.rules.allergens)
            entry["budget_paise"] = member.budget_paise
        lines.append(entry)
    return {
        "viewer_is_owner": viewer_id == owner_id,
        "members": lines,
        "total_paise": total_paise,
    }


def validate_group_budgets(
    *,
    items: list[GroupItem],
    member_budgets_paise: dict[UUID, int | None],
    group_budget_paise: int | None,
) -> list[str]:
    """Validate integer-paise per-member and group total caps; return blocker codes."""
    if not items:
        return ["empty_cart"]
    restaurant_ids = {i.restaurant_id for i in items}
    if len(restaurant_ids) > 1:
        return ["different_restaurant"]
    blockers: list[str] = []
    per_member: dict[UUID, int] = {}
    group_total = 0
    for item in items:
        sub = item.subtotal_paise
        per_member[item.member_id] = per_member.get(item.member_id, 0) + sub
        group_total += sub
    for member_id, spent in per_member.items():
        cap = member_budgets_paise.get(member_id)
        if cap is not None and spent > cap:
            blockers.append(f"member_over_budget:{member_id}")
    if group_budget_paise is not None and group_total > group_budget_paise:
        blockers.append("group_over_budget")
    return blockers


def check_version_and_replay(
    *,
    expected_version: int | None,
    current_version: int,
    existing_digest: str | None = None,
    request_digest: str | None = None,
) -> None:
    """Enforce optimistic version matching and idempotency-key payload binding."""
    if existing_digest is not None:
        if request_digest != existing_digest:
            raise GroupPolicyError("key_conflict")
        return
    if expected_version is None or expected_version != current_version:
        raise GroupPolicyError("cart_changed")


def _snapshot_digest(
    *,
    group_id: UUID,
    group_version: int,
    member_ids: list[UUID],
    items: list[GroupItem],
    combined_rules: Effective,
    destination_id: UUID,
    destination_revision: int,
    total_paise: int,
) -> str:
    payload = {
        "group_id": str(group_id),
        "group_version": group_version,
        "member_ids": sorted(str(m) for m in member_ids),
        "items": sorted(
            (i.model_dump(mode="json") for i in items),
            key=lambda x: (x["member_id"], x["dish_id"]),
        ),
        "combined_rules": combined_rules.model_dump(mode="json"),
        "destination_id": str(destination_id),
        "destination_revision": destination_revision,
        "total_paise": total_paise,
    }
    return digest(payload)


def build_confirmation_snapshot(
    *,
    group_id: UUID,
    actor_id: UUID,
    owner_id: UUID,
    group_state: GroupState,
    group_version: int,
    member_ids: list[UUID],
    items: list[GroupItem],
    combined_rules: Effective,
    destination_id: UUID,
    destination_revision: int,
    now: datetime,
) -> GroupConfirmation:
    """Create an owner-only 5-minute quote snapshot reusing the Rs. 2,000 threshold."""
    validate_member_access(actor_id=actor_id, owner_id=owner_id, action="preview")
    if group_state != "LOCKED":
        raise GroupPolicyError("group_not_locked")
    if not items:
        raise GroupPolicyError("empty_cart")
    if len({i.restaurant_id for i in items}) > 1:
        raise GroupPolicyError("different_restaurant")
    if combined_rules.unresolved:
        raise GroupPolicyError("allergen_unknown")
    total_paise = sum(i.subtotal_paise for i in items)
    snap = _snapshot_digest(
        group_id=group_id,
        group_version=group_version,
        member_ids=member_ids,
        items=items,
        combined_rules=combined_rules,
        destination_id=destination_id,
        destination_revision=destination_revision,
        total_paise=total_paise,
    )
    return GroupConfirmation(
        confirmation_id=secrets.token_urlsafe(32),
        group_id=group_id,
        owner_id=owner_id,
        group_version=group_version,
        snapshot_digest=snap,
        total_paise=total_paise,
        approvals_required=approvals_required(total_paise),
        created_at=now,
        expires_at=now + timedelta(minutes=CONFIRM_TTL_MINUTES),
    )


def validate_confirmation_snapshot(
    confirmation: GroupConfirmation,
    *,
    actor_id: UUID,
    owner_id: UUID,
    group_version: int,
    member_ids: list[UUID],
    items: list[GroupItem],
    combined_rules: Effective,
    destination_id: UUID,
    destination_revision: int,
    now: datetime,
    second_stage_approved: bool = False,
) -> None:
    """Verify owner authority, state, TTL, exact snapshot digest and two-stage approval."""
    validate_member_access(actor_id=actor_id, owner_id=owner_id, action="confirm")
    if confirmation.owner_id != owner_id or actor_id != confirmation.owner_id:
        raise GroupPolicyError("owner_required")
    if confirmation.state == "consumed":
        raise GroupPolicyError("confirmation_used")
    if confirmation.state == "void":
        raise GroupPolicyError("quote_changed")
    if not (confirmation.created_at <= now < confirmation.expires_at):
        raise GroupPolicyError("confirmation_expired")
    live_total = sum(i.subtotal_paise for i in items)
    live_digest = _snapshot_digest(
        group_id=confirmation.group_id,
        group_version=group_version,
        member_ids=member_ids,
        items=items,
        combined_rules=combined_rules,
        destination_id=destination_id,
        destination_revision=destination_revision,
        total_paise=live_total,
    )
    if (
        confirmation.group_version != group_version
        or confirmation.total_paise != live_total
        or confirmation.snapshot_digest != live_digest
    ):
        raise GroupPolicyError("quote_changed")
    if confirmation.approvals_required == 2 and not second_stage_approved:
        raise GroupPolicyError("second_approval_required")

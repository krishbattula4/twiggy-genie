"""Targeted offline tests for isolated P9 time-aware and group-policy modules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.commerce.context import Context
from app.commerce.contracts import Conflict, Effective, Filters, Limits
from app.config import ROOT
from app.p9 import (
    GroupItem,
    GroupMember,
    GroupPolicyError,
    build_confirmation_snapshot,
    check_version_and_replay,
    classify_meal_period,
    combine_group_rules,
    evaluate_open_hours,
    issue_invite,
    parse_open_hours,
    recommend_for_time,
    redact_group_summary,
    validate_confirmation_snapshot,
    validate_group_budgets,
    validate_invite,
    validate_member_access,
)

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def _ist(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


def test_open_hours_same_day_overnight_and_malformed():
    # Same-day window.
    assert evaluate_open_hours("10:00-23:00", _ist(2026, 12, 22, 9, 59))[0] == "closed_for_hours"
    st, rem, soon = evaluate_open_hours("10:00-23:00", _ist(2026, 12, 22, 10, 0))
    assert st == "open" and rem == 780 and soon is False
    st2, rem2, soon2 = evaluate_open_hours(
        "10:00-23:00", _ist(2026, 12, 22, 22, 25), eta_total_minutes=40
    )
    assert st2 == "closing_soon" and rem2 == 35 and soon2 is True
    assert evaluate_open_hours("10:00-23:00", _ist(2026, 12, 22, 23, 0))[0] == "closed_for_hours"

    # Overnight midnight wrap-around (matches real catalog 18:00-02:00).
    assert evaluate_open_hours("18:00-02:00", _ist(2026, 12, 22, 17, 59))[0] == "closed_for_hours"
    st3, rem3, _ = evaluate_open_hours("18:00-02:00", _ist(2026, 12, 22, 23, 30))
    assert st3 == "open" and rem3 == 150
    st4, rem4, soon4 = evaluate_open_hours("18:00-02:00", _ist(2026, 12, 23, 1, 35))
    assert st4 == "closing_soon" and rem4 == 25 and soon4 is True
    assert evaluate_open_hours("18:00-02:00", _ist(2026, 12, 23, 2, 0))[0] == "closed_for_hours"

    # 24-hour vs malformed/ambiguous strings (fail closed).
    w24 = parse_open_hours("00:00-24:00")
    assert w24 is not None and w24.always_open is True
    for bad in ("00:00-00:00", "25:00-02:00", "10:60-23:00", "open 24h", "", None):
        assert evaluate_open_hours(bad, _ist(2026, 12, 22, 12, 0))[0] == "hours_unknown"

    # Naive datetime rejected.
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate_open_hours("10:00-23:00", datetime(2026, 12, 22, 12, 0))


def test_meal_periods_all_windows():
    assert classify_meal_period(_ist(2026, 12, 22, 7, 30)) == "breakfast"
    assert classify_meal_period(_ist(2026, 12, 22, 13, 0)) == "lunch"
    assert classify_meal_period(_ist(2026, 12, 22, 17, 15)) == "evening_snack"
    assert classify_meal_period(_ist(2026, 12, 22, 20, 45)) == "dinner"
    assert classify_meal_period(_ist(2026, 12, 22, 23, 10)) == "late_night"
    assert classify_meal_period(_ist(2026, 12, 23, 1, 0)) == "late_night"


def test_recommend_for_time_reuses_safety_rules_synthetic():
    from sqlalchemy.orm import Session

    from app.main import app
    from app.models import User
    from mcp_smoke import issue, running

    with running(official=False) as http:
        headers = issue(http, city="Pune", diet="veg", allergens=["peanut"], budget=500)
        # Obtain user id cleanly through existing authenticated profile endpoint.
        token = headers["Authorization"].split(" ", 1)[1]
        import jwt

        uid = jwt.decode(token, options={"verify_signature": False})["sub"]
        with Session(app.state.engine) as db:
            owner = db.get(User, uid)
            ctx = Context(db, owner, write=False)

            # Synthetic merchants have 18:00-02:00 hours.
            midday = recommend_for_time(ctx, Filters(), local_now=_ist(2026, 12, 22, 13, 0))
            assert midday.meal_period == "lunch"
            assert not midday.recommendations
            assert midday.excluded_by_hours == 2

            late = recommend_for_time(ctx, Filters(), local_now=_ist(2026, 12, 23, 0, 30))
            assert late.meal_period == "late_night"
            assert late.recommendations
            assert all(r.match.restaurant.is_open for r in late.recommendations)
            assert all(r.match.dish.veg_type == "veg" for r in late.recommendations)
            assert all("peanut" not in r.match.dish.allergens for r in late.recommendations)
            assert "description" not in late.model_dump_json()

            # Closed availability filter rejected.
            with pytest.raises(Conflict):
                recommend_for_time(
                    ctx, Filters(availability="closed"), local_now=_ist(2026, 12, 23, 0, 30)
                )

            # conflict_summary preserved on empty filtered discovery.
            empty = recommend_for_time(
                ctx, Filters(query="Spiced"), local_now=_ist(2026, 12, 23, 0, 30)
            )
            assert not empty.recommendations
            assert empty.conflict_summary is not None
            assert empty.conflict_summary.allergen_conflicts == {"peanut": 2}


@pytest.mark.skipif(not (ROOT / "data").exists(), reason="Private dataset only")
def test_recommend_for_time_official_overnight_windows():
    import jwt
    from sqlalchemy.orm import Session

    from app.main import app
    from app.models import User
    from mcp_smoke import issue, running

    with running(official=True) as http:
        headers = issue(http, city="Bengaluru", diet="veg", allergens=["peanut"], budget=500)
        uid = jwt.decode(
            headers["Authorization"].split(" ", 1)[1], options={"verify_signature": False}
        )["sub"]
        with Session(app.state.engine) as db:
            owner = db.get(User, uid)
            ctx = Context(db, owner, write=False)

            late = recommend_for_time(ctx, Filters(), local_now=_ist(2026, 12, 23, 0, 30), limit=20)
            assert late.meal_period == "late_night"
            assert late.excluded_by_hours > 0
            assert all(r.match.restaurant.open_hours == "18:00-02:00" for r in late.recommendations)

            closed_all = recommend_for_time(
                ctx, Filters(), local_now=_ist(2026, 12, 23, 4, 0), limit=20
            )
            assert not closed_all.recommendations
            assert closed_all.excluded_by_hours > 0


def test_group_invite_isolation_rules_budgets_and_owner_confirmation():
    now = datetime.now(UTC)
    gid, oid, u1, u2 = uuid4(), uuid4(), uuid4(), uuid4()
    m1_id, m2_id = uuid4(), uuid4()

    # 1. Expiring hashed invite tokens.
    raw, rec = issue_invite(invite_id=uuid4(), group_id=gid, now=now, ttl_minutes=30, max_uses=2)
    assert raw not in rec.model_dump_json()
    validate_invite(rec, raw, now=now + timedelta(minutes=5))
    with pytest.raises(GroupPolicyError, match="invite_invalid"):
        validate_invite(rec, raw + "x", now=now)
    with pytest.raises(GroupPolicyError, match="invite_expired"):
        validate_invite(rec, raw, now=now + timedelta(minutes=30))
    with pytest.raises(GroupPolicyError, match="invite_revoked"):
        validate_invite(rec.model_copy(update={"revoked_at": now}), raw, now=now)
    with pytest.raises(GroupPolicyError, match="invite_exhausted"):
        validate_invite(rec.model_copy(update={"uses": 2}), raw, now=now)
    with pytest.raises(GroupPolicyError, match="invalid_invite_ttl"):
        issue_invite(invite_id=uuid4(), group_id=gid, now=now, ttl_minutes=241)

    # 2. Combined dietary/allergen constraints (strictest diet + union + unresolved fail-closed).
    owner_rules = Effective(
        diet="nonveg",
        allergens=["peanut"],
        unresolved=[],
        max_total_paise=300_000,
        max_eta_minutes=None,
    )
    guest_rules = Effective(
        diet="jain",
        allergens=["soy", "dairy"],
        unresolved=[],
        max_total_paise=250_000,
        max_eta_minutes=None,
    )
    combined = combine_group_rules([owner_rules, guest_rules], Limits(max_eta_minutes=40))
    assert combined.diet == "jain"
    assert combined.allergens == ["dairy", "peanut", "soy"]
    assert combined.max_total_paise == 250_000
    assert combined.max_eta_minutes == 40
    with pytest.raises(GroupPolicyError) as exc_info:
        combine_group_rules(
            [
                owner_rules,
                Effective(
                    diet="veg",
                    allergens=[],
                    unresolved=["sesame"],
                    max_total_paise=None,
                    max_eta_minutes=None,
                ),
            ]
        )
    assert exc_info.value.code == "allergen_unknown"

    # 3. Participant isolation & redaction.
    validate_member_access(actor_id=u1, owner_id=oid, action="add_item", target_member_user_id=u1)
    with pytest.raises(GroupPolicyError, match="participant_isolation"):
        validate_member_access(
            actor_id=u2, owner_id=oid, action="remove_item", target_member_user_id=u1
        )
    with pytest.raises(GroupPolicyError, match="owner_required"):
        validate_member_access(actor_id=u2, owner_id=oid, action="confirm")

    members = [
        GroupMember(
            member_id=m1_id,
            user_id=u1,
            display_alias="Owner",
            rules=owner_rules,
            budget_paise=200_000,
        ),
        GroupMember(
            member_id=m2_id,
            user_id=u2,
            display_alias="Guest",
            rules=guest_rules,
            budget_paise=50_000,
        ),
    ]
    items = [
        GroupItem(
            member_id=m1_id, dish_id="D9001", restaurant_id="R901", quantity=10, unit_paise=15_000
        ),
        GroupItem(
            member_id=m2_id, dish_id="D9005", restaurant_id="R901", quantity=2, unit_paise=30_000
        ),
    ]
    redacted_for_u2 = redact_group_summary(members=members, items=items, viewer_id=u2, owner_id=oid)
    assert "allergens" not in redacted_for_u2["members"][0]
    assert "budget_paise" not in redacted_for_u2["members"][0]
    assert redacted_for_u2["members"][1]["allergens"] == ["soy", "dairy"]
    assert redacted_for_u2["members"][1]["budget_paise"] == 50_000

    # 4. Budgets & single-restaurant check (integer paise).
    blockers = validate_group_budgets(
        items=items,
        member_budgets_paise={m1_id: 200_000, m2_id: 50_000},
        group_budget_paise=200_000,
    )
    assert f"member_over_budget:{m2_id}" in blockers
    assert "group_over_budget" in blockers
    assert validate_group_budgets(
        items=[
            items[0],
            items[1].model_copy(update={"restaurant_id": "R902"}),
        ],
        member_budgets_paise={},
        group_budget_paise=None,
    ) == ["different_restaurant"]

    # 5. Concurrent version & replay digest check.
    check_version_and_replay(expected_version=3, current_version=3)
    with pytest.raises(GroupPolicyError, match="cart_changed"):
        check_version_and_replay(expected_version=2, current_version=3)
    check_version_and_replay(
        expected_version=2, current_version=3, existing_digest="abc", request_digest="abc"
    )
    with pytest.raises(GroupPolicyError, match="key_conflict"):
        check_version_and_replay(
            expected_version=3, current_version=3, existing_digest="abc", request_digest="xyz"
        )

    # 6. Owner-only confirmation snapshot (> Rs. 2,000 triggers 2-stage approval).
    dest_id = uuid4()
    conf = build_confirmation_snapshot(
        group_id=gid,
        actor_id=oid,
        owner_id=oid,
        group_state="LOCKED",
        group_version=4,
        member_ids=[m1_id, m2_id],
        items=items,
        combined_rules=combined,
        destination_id=dest_id,
        destination_revision=1,
        now=now,
    )
    assert conf.total_paise == 210_000 and conf.approvals_required == 2
    with pytest.raises(GroupPolicyError, match="second_approval_required"):
        validate_confirmation_snapshot(
            conf,
            actor_id=oid,
            owner_id=oid,
            group_version=4,
            member_ids=[m1_id, m2_id],
            items=items,
            combined_rules=combined,
            destination_id=dest_id,
            destination_revision=1,
            now=now + timedelta(seconds=10),
            second_stage_approved=False,
        )
    validate_confirmation_snapshot(
        conf,
        actor_id=oid,
        owner_id=oid,
        group_version=4,
        member_ids=[m1_id, m2_id],
        items=items,
        combined_rules=combined,
        destination_id=dest_id,
        destination_revision=1,
        now=now + timedelta(seconds=10),
        second_stage_approved=True,
    )
    with pytest.raises(GroupPolicyError, match="quote_changed"):
        validate_confirmation_snapshot(
            conf,
            actor_id=oid,
            owner_id=oid,
            group_version=5,
            member_ids=[m1_id, m2_id],
            items=items,
            combined_rules=combined,
            destination_id=dest_id,
            destination_revision=1,
            now=now + timedelta(seconds=10),
            second_stage_approved=True,
        )
    with pytest.raises(GroupPolicyError, match="confirmation_expired"):
        validate_confirmation_snapshot(
            conf,
            actor_id=oid,
            owner_id=oid,
            group_version=4,
            member_ids=[m1_id, m2_id],
            items=items,
            combined_rules=combined,
            destination_id=dest_id,
            destination_revision=1,
            now=now + timedelta(minutes=5),
            second_stage_approved=True,
        )

"""Short transactions only. Never hold a pool connection across an external call."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..commerce.context import transaction
from ..commerce.orders import references
from ..models import Attempt, Conversation, GenieRequest, ProviderLedger
from .eligibility import (
    CF_ADVICE_TOKEN_BOUND,
    CF_INPUT_TOKEN_BOUND,
    CF_MODEL,
    CF_OUTPUT_TOKEN_BOUND,
    CF_PRODUCTION_SCOPE,
    CF_SCOPE,
    cf_scope,
    permitted,
)

PACIFIC = ZoneInfo("America/Los_Angeles")
# Untagged historical rows remain P6; neither allowance can borrow from the other.
BUDGET_CAPS = {"p6": 40, "p8-evaluation-v1": 24}
CF_INPUT_RATE = 18182
CF_OUTPUT_RATE = 27273


def neurons(input_tokens, output_tokens):
    return (input_tokens * CF_INPUT_RATE + output_tokens * CF_OUTPUT_RATE + 999999) // 1000000


# Retain the original pilot's 200-neuron floor, including after mode switches. It covers the
# worst case of either request: 163 neurons at 512 output tokens and 177 at 1,024.
CF_RESERVATION = max(
    200, neurons(CF_INPUT_TOKEN_BOUND, max(CF_OUTPUT_TOKEN_BOUND, CF_ADVICE_TOKEN_BOUND))
)


def cf_neurons(row):
    # Published neuron prices per million tokens. Round up; never refund the reservation.
    measured = neurons(row.result.get("input", 0), row.result.get("output", 0))
    return max(CF_RESERVATION, measured)


def budget_scope(row):
    return row.result.get("budget_scope", "p6")


class Busy(Exception):
    pass


class Quota(Exception):
    pass


class CloudflareExhausted(Quota):
    """The local MCP controller may continue without a provider proposal."""


class CloudflareFailed(Exception):
    """The one attempt was spent without a usable proposal. Never retry it."""


def cf_budget(db, scope, owner, now):
    model_rows = select(Attempt).where(Attempt.model == CF_MODEL)
    pilot = scope == CF_SCOPE
    # Keep recent pilot and production charges together across mode switches.
    # Include a minute of dispatch slack at the day boundary (15s transport timeout).
    start = now - timedelta(days=1, minutes=1)
    daily = db.scalars(model_rows.where(Attempt.created_at > start)).all()
    recent = [r for r in daily if r.created_at > now - timedelta(minutes=1)]
    if db.scalar(model_rows.with_only_columns(Attempt.id).where(Attempt.retry_at > now).limit(1)):
        raise CloudflareExhausted
    if pilot:
        pilot_count = db.scalar(
            model_rows.with_only_columns(func.count(Attempt.id)).where(
                Attempt.result["budget_scope"].astext == CF_SCOPE
            )
        )
        if pilot_count >= 24:
            raise CloudflareExhausted
    minute_limit, daily_neurons = (2, 1000) if pilot else (6, 9000)
    charged = sum(cf_neurons(r) for r in daily)
    if len(recent) >= minute_limit or charged + CF_RESERVATION > daily_neurons:
        raise CloudflareExhausted
    if sum("outcome" not in r.result for r in recent) >= 3:
        raise CloudflareExhausted
    # Opaque daily account buckets prevent a fresh login from resetting its limits.
    # Include every UTC date intersecting the rolling window.
    today = now.astimezone(UTC).date()
    buckets = [str(uuid5(owner, f"cf:{today - timedelta(days=i)}")) for i in range(3)]
    if not pilot and (
        sum(r.result.get("budget_run") in buckets for r in recent) >= 2
        or sum(r.result.get("budget_run") in buckets for r in daily) >= 12
    ):
        raise CloudflareExhausted
    return buckets[0]


def cf_open(engine, owner):
    """Read-only: whether a request would be admitted now. Shared counts are never exposed."""
    try:
        with Session(engine) as db:
            cf_budget(db, cf_scope(), owner, db.scalar(select(func.clock_timestamp())))
            return True
    except (CloudflareExhausted, SQLAlchemyError):
        return False


class LocalOnly(Exception):
    pass


def public(review):
    if review and datetime.fromisoformat(review["quote"]["expires_at"]) > datetime.now(UTC):
        return {"quote": review["quote"], "stage": review["stage"], "action": review["action"]}


def public_switch(proposal):
    if proposal and datetime.fromisoformat(proposal["expires_at"]) > datetime.now(UTC):
        return {key: value for key, value in proposal.items() if key not in {"dish_id", "items"}}


def conversation(engine, owner, turn=None, reset=False, record=None):
    with Session(engine, expire_on_commit=False) as db, db.begin():
        db.execute(insert(Conversation).values(user_id=owner).on_conflict_do_nothing())
        row = db.scalar(select(Conversation).filter_by(user_id=owner).with_for_update())
        now = datetime.now(UTC)
        busy = bool(row.busy_until and row.busy_until > now)
        if row.review and not public(row.review):
            row.review = None
            row.memory = dict(row.memory, state="EXPIRED")
        if not turn:
            return dict(
                session=str(row.id),
                revision=row.revision,
                busy=busy,
                history=row.history,
                review=public(row.review),
                cards=row.memory.get("cards", []),
                cards_turn=row.memory.get("cards_turn"),
                order=row.memory.get("order"),
                active_budget_paise=row.memory.get("limits", {}).get("max_total_paise"),
                cart_switch=public_switch(row.memory.get("cart_switch")),
            )
        if busy or row.id != turn.session or row.revision != turn.revision:
            raise Busy
        if reset:
            db.delete(row)
            return
        if db.get(GenieRequest, (row.id, turn.request_id)):
            raise Busy
        db.add(GenieRequest(session_id=row.id, request_id=turn.request_id))
        row.revision += 1
        row.busy_until = now + timedelta(seconds=60)
        if record is not None:
            row.history = row.history[-19:] + [dict(record, pending=True)]
        # Burn the old action before any network I/O, including on process death.
        previous, row.review = row.review, None
        if "cart_switch" in row.memory:
            row.memory = {key: value for key, value in row.memory.items() if key != "cart_switch"}
        return row.memory, previous


def order_references(engine, owner):
    """`owner` is the authenticated user record of this request."""
    with Session(engine) as db, transaction(db, owner, read_only=True) as ctx:
        return references(ctx)


def finish(engine, owner, turn, memory, review, record):
    with Session(engine) as db, db.begin():
        row = db.scalar(
            select(Conversation)
            .filter_by(user_id=owner, id=turn.session, revision=turn.revision + 1)
            .with_for_update()
        )
        if row:
            row.busy_until = None
            row.memory, row.review = memory, review
            history = [h for h in row.history if h.get("request_id") != record["request_id"]]
            row.history = history[-19:] + [record]


def reserve(
    engine,
    request_id,
    model,
    tokens,
    now=None,
    *,
    scope="p6",
    run_id=None,
    ledger_id=None,
    owner=None,
    token_id=None,
):
    cloudflare = scope in (CF_SCOPE, CF_PRODUCTION_SCOPE)
    if cloudflare != (model == CF_MODEL) or (
        cloudflare and (tokens != CF_INPUT_TOKEN_BOUND or scope != cf_scope())
    ):
        raise Quota
    if (not cloudflare and scope not in BUDGET_CAPS) or type(tokens) is not int:
        raise Quota
    if not 1 <= tokens <= 200000:
        raise Quota
    with Session(engine) as db, db.begin():
        if cloudflare:
            db.execute(text("SET LOCAL lock_timeout = '5s'"))
            db.execute(text("SET LOCAL statement_timeout = '10s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(6781306)"))
        now = now or db.scalar(select(func.clock_timestamp()))
        ledger = db.get(ProviderLedger, 1)

        if (
            not ledger
            or not ledger.accepts_provider(ledger_id)
            or not permitted(db, owner, token_id, cloudflare=cloudflare)
        ):
            raise LocalOnly
        db.execute(
            text(
                "SELECT set_config('twiggy.provider_ledger', :ledger, true), "
                "set_config('twiggy.provider_owner', :owner, true)"
            ),
            {"ledger": str(ledger_id), "owner": f"{owner}:{token_id}"},
        )
        # Client request IDs are unique within a conversation, not globally.
        request_id = uuid5(owner, str(request_id))
        if db.scalar(select(Attempt.id).where(Attempt.request_id == request_id).limit(1)):
            raise Quota
        if cloudflare:
            run_id = cf_budget(db, scope, owner, now)
        else:
            midnight = now.astimezone(PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0)
            rows = db.scalars(select(Attempt).where(Attempt.model != CF_MODEL)).all()
            recent = [x for x in rows if x.created_at > now - timedelta(minutes=1)]
            if (
                any(x.retry_at and x.retry_at > now for x in rows)
                or sum(budget_scope(x) == scope for x in rows) >= BUDGET_CAPS[scope]
                or len(recent) >= 12
                or sum(x.created_at >= midnight for x in rows) >= 400
                or sum(max(x.reserved, x.result.get("input") or 0) for x in recent) + tokens
                > 200000
            ):
                raise Quota
        key = uuid4()
        db.add(
            Attempt(
                id=key,
                created_at=now,
                request_id=request_id,
                model=model,
                reserved=tokens,
                result={"budget_scope": scope, **({"budget_run": run_id} if run_id else {})},
            )
        )
        return key


def settle(engine, key, result, retry_at):
    with Session(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(6781306)"))
        row = db.get(Attempt, key)
        preserved = {k: row.result[k] for k in ("budget_scope", "budget_run") if k in row.result}
        row.result, row.retry_at = (
            dict(
                result,
                budget_scope=budget_scope(row),
                **{k: v for k, v in preserved.items() if k != "budget_scope"},
            ),
            retry_at,
        )

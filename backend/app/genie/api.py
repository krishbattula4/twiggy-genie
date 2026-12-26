"""Authenticated POST SSE. Reading saved state never submits a turn."""

import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from types import SimpleNamespace
from typing import Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from ..commerce.cart import ActiveCart
from ..commerce.contracts import Conflict, Limits
from ..commerce_api import Work
from ..inputs import Input
from ..models import CloudflareConsent, Conversation, User
from ..security import DB, Owner
from . import assistant, store
from .cloudflare import WorkersAI
from .controller import Controller
from .eligibility import (
    CF_CONSENT_LIFETIME,
    CF_NOTICE,
    CF_RECORD,
    cf_configured,
    cf_consent_key,
    cf_consent_schema,
    cf_consent_until,
    cf_consented,
)
from .gateway import connect
from .language import history_text, withheld

router = APIRouter(prefix="/api/genie")


class Revision(Input):
    session: UUID = Field(strict=False)
    revision: int = Field(ge=0)


class PastOrders(Input):
    """Sent only while the customer has past-order memory on. Clearing it moves `since`."""

    since: AwareDatetime | None = Field(default=None, strict=False)


class Turn(Revision):
    request_id: UUID = Field(strict=False)
    text: str = Field(min_length=1, max_length=350)
    action: UUID | None = Field(default=None, strict=False)
    past_orders: PastOrders | None = None


class Consent(Input):
    notice: Literal["workers-ai-v2"]  # An older page showed an older text, so it is refused.
    accepted: bool


class CartSwitchDecision(Revision):
    action: UUID = Field(strict=False)
    accepted: bool


def consent_id(request):
    """One consent per password login and notice version. It survives renewal, and never reaches
    another login or a newer notice.

    A token without a login identity, such as an evaluation token, keeps its own consent.
    """
    state = request.state
    if isinstance(request.app.state.provider, WorkersAI):
        return cf_consent_key(state.login_id)
    return state.token_id


@router.put("/cloudflare-consent")
def opt_in(payload: Consent, request: Request, owner: Owner, db: DB):
    state = request.app.state
    if not payload.accepted or not isinstance(state.provider, WorkersAI) or not cf_configured(db):
        raise HTTPException(403)
    if not state.limiter.allow(("cf-consent", owner.id), 12):
        raise HTTPException(429, headers={"Retry-After": "60"})
    now = db.scalar(select(func.clock_timestamp()))
    if (
        request.state.token_expiry <= now
        or db.scalar(
            select(User.id)
            .where(
                User.id == owner.id,
                User.auth_version == owner.auth_version,
                ~User.disabled,
                (User.expires_at.is_(None) | (User.expires_at > now)),
            )
            .with_for_update(read=True)
        )
        is None
    ):
        raise HTTPException(401)
    # Expired records for this owner no longer serve an authorization purpose.
    db.execute(
        delete(CloudflareConsent).where(
            CloudflareConsent.user_id == owner.id,
            CloudflareConsent.expires_at <= now,
        )
    )
    db.execute(
        insert(CloudflareConsent)
        .values(
            user_id=owner.id,
            token_id=consent_id(request),
            auth_version=owner.auth_version,
            notice=CF_RECORD,
            accepted_at=now,
            # Access ends sooner at logout or at the login's own two-hour stop.
            expires_at=request.state.token_expiry
            if request.state.login_id == request.state.token_id else now + CF_CONSENT_LIFETIME,
        )
        .on_conflict_do_nothing()
    )
    db.commit()
    return {"consented": True}


@router.delete("/cloudflare-consent")
def withdraw(request: Request, owner: Owner, db: DB):
    if cf_consent_schema(db):
        db.execute(
            delete(CloudflareConsent).where(
                CloudflareConsent.user_id == owner.id,
                # Rows written by an earlier version are cleared as well.
                CloudflareConsent.token_id.in_([
                    consent_id(request), request.state.login_id, request.state.token_id,
                ]),
            )
        )
        db.commit()
    return {"consented": False}


@router.get("")
def history(request: Request, owner: Owner, db: DB):
    state = request.app.state
    uid = owner.id
    login = consent_id(request)
    consented = cf_consent_schema(db) and cf_consented(db, uid, login)
    until = cf_consent_until(db, uid, login) if consented else None
    cf_offer = isinstance(state.provider, WorkersAI) and cf_configured(db)
    db.commit()  # Release authentication's connection before opening the store transaction.
    provider = state.provider
    ai = provider is not None
    if ai and hasattr(provider, "for_user"):
        ai = provider.for_user(uid, login).available()
    return store.conversation(state.engine, uid) | {
        "ai": ai,
        "cloudflare_offer": cf_offer,
        "cloudflare_consented": consented,
        "cloudflare_until": until,
        "cloudflare_notice": CF_NOTICE,
        # One word for the page. "limited" never says whose requests used the shared allowance.
        "ai_status": "unavailable" if not cf_offer else "off" if not ai
        else "ready" if store.cf_open(state.engine, uid) else "limited",
    }


@router.delete("")
def reset(payload: Revision, request: Request, owner: Owner, db: DB):
    uid = owner.id
    db.commit()
    try:
        store.conversation(request.app.state.engine, uid, payload, True)
    except store.Busy:
        raise HTTPException(409) from None
    return {"deleted": True}


@router.post("/turn")
async def turn(payload: Turn, request: Request, owner: Owner):
    state = request.app.state
    if not state.limiter.allow(("genie", owner.id), 30) or state.slots.locked():
        raise HTTPException(429, headers={"Retry-After": "60"})
    reference = SimpleNamespace(id=owner.id, auth_version=owner.auth_version)
    auth = request.headers["authorization"]
    return StreamingResponse(
        stream(state, reference, auth, payload, consent_id(request)),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


@router.post("/cart-switch")
def decide_cart_switch(payload: CartSwitchDecision, ctx: Work):
    row = ctx.db.scalar(select(Conversation).filter_by(user_id=ctx.uid).with_for_update())
    now = datetime.now(UTC)
    if (row is None or row.id != payload.session or row.revision != payload.revision
            or (row.busy_until and row.busy_until > now)):
        raise Conflict("cart_changed")
    memory = dict(row.memory)
    proposal = memory.pop("cart_switch", None)
    if not store.public_switch(proposal) or proposal["action"] != str(payload.action):
        raise Conflict("cart_changed")
    result = None
    if payload.accepted:
        cart = ActiveCart(ctx)
        cart.check_snapshot(UUID(proposal["cart_id"]), proposal["cart_version"])
        limits = Limits.model_validate(memory.get("limits", {}))
        if items := proposal.get("items"):
            result = cart.reorder_items(proposal["restaurant_id"], items, "replace", limits)
        else:
            result = cart.switch_restaurant(
                proposal["dish_id"], proposal["restaurant_id"], proposal["quantity"], limits
            )
        memory.update(cart_ref=[str(result.cart_id), result.version], cart_lines=len(result.lines),
                      last=proposal["dish_id"], units=1)
        row.review = None
    row.memory = memory
    row.revision += 1
    return {"cart": result, "revision": row.revision}


async def stream(state, owner, auth, payload, token_id):
    queue = asyncio.Queue(maxsize=64)
    producer = asyncio.create_task(produce(state, owner, auth, payload, queue, token_id))
    try:
        while event := await queue.get():
            yield f"id: {event['seq']}\nevent: {event['type']}\ndata: {json.dumps(event)}\n\n"
    finally:
        producer.cancel()
        with anyio.CancelScope(shield=True):
            with suppress(asyncio.CancelledError):
                await producer


async def produce(state, owner, auth, payload, queue, token_id):
    uid = owner.id
    rid = str(payload.request_id)
    start = monotonic()
    record = dict(
        request_id=rid,
        at=datetime.now(UTC).isoformat(),
        tools=[],
        attempts=[],
        replies=[],
        intent="request",
        user_text=history_text(payload.text),
    )
    if record["user_text"] is None:
        record["withheld"] = withheld(payload.text)  # The reason only, never the text.
    seq = 0
    started = {}

    async def emit(kind, **fields):
        nonlocal seq
        seq += 1
        elapsed = round((monotonic() - start) * 1000)
        if kind == "tool_started":
            started[fields["name"]] = elapsed
        if kind in {"tool_finished", "tool_failed"}:
            record["tools"].append(dict(
                fields, seq=seq, elapsed_ms=elapsed,
                started_ms=started.pop(fields["name"], max(0, elapsed - fields["ms"])),
            ))
        if kind == "assistant_delta":
            record["replies"].append(fields["text"])
        if kind == "recommendations":
            record["cards"] = fields["cards"]
        if kind == "clarification_required":
            record["clarification"] = fields["reason"]
        if kind == "error":
            record["error"] = fields["code"]
        if kind == "order_placed":
            record["order_id"] = fields["receipt"]["order_id"]
        queue.put_nowait(
            dict(
                type=kind,
                request_id=rid,
                seq=seq,
                elapsed_ms=elapsed,
                **fields,
            )
        )

    try:
        async with state.slots:
            memory, previous = await asyncio.to_thread(
                store.conversation, state.engine, uid, payload, False, record
            )
            provider = state.provider
            if provider is not None and hasattr(provider, "for_user"):
                provider = provider.for_user(uid, token_id)
                if not await asyncio.to_thread(provider.available):
                    provider = None
            ctx = (assistant.Assistant if assistant.enabled() else Controller)(
                payload, memory, emit, provider, record["attempts"],
                orders=lambda: asyncio.to_thread(store.order_references, state.engine, owner),
            )
            try:
                await emit("turn_started", revision=payload.revision + 1)
                await emit("assistant_delta", text="Checking your request…")
                async with asyncio.timeout(35), connect(state.origin, auth, emit) as gateway:
                    try:
                        await ctx.run(gateway, previous)
                    except store.Quota:
                        await emit(
                            "error",
                            code="quota",
                            message="Provider limit reached. Try again later.",
                        )
            except (Exception, asyncio.CancelledError) as exc:
                ctx.review = None
                if memory.get("state") != "PLACED":
                    ctx.state("CANCELLED")
                await emit(
                    "error",
                    code="interrupted",
                    message="Interrupted. Check cart and orders before another action.",
                )
                if isinstance(exc, asyncio.CancelledError):
                    raise
            finally:
                record.update(
                    ms=round((monotonic() - start) * 1000),
                    state=memory.get("state"),
                    intent=getattr(ctx, "intent", "request"),
                )
                await asyncio.to_thread(
                    store.finish, state.engine, uid, payload, memory, ctx.review, record
                )
            await emit("turn_completed", revision=payload.revision + 1)
    except store.Busy:
        await emit("error", code="stale", message="Refresh the conversation before continuing.")
    except Exception:
        await emit("error", code="unavailable", message="Refresh conversation and cart.")
    finally:
        queue.put_nowait(None)

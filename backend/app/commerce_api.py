"""Thin REST adapters. Checkout reuses the shared quote, approval and placement service."""

import asyncio
import json
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import chain
from math import ceil
from types import SimpleNamespace
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from .commerce.cart import ActiveCart
from .commerce.catalog import discover
from .commerce.checkout import external_placement, preview
from .commerce.context import Context, transaction
from .commerce.contracts import (
    Basket,
    Browse,
    BrowseMenu,
    CartSnapshot,
    Change,
    Conflict,
    DishID,
    Key,
    Limits,
    Preview,
    Quote,
    Receipt,
    Replace,
    RestaurantID,
    Results,
    TrackedReceipt,
    Write,
)
from .commerce.orders import history, timed, track
from .security import DB, Owner, principal

commerce = APIRouter(prefix="/api")


class DeleteOptions(Write):
    model_config = ConfigDict(strict=False)


class CartSwitch(CartSnapshot):
    dish_id: DishID
    restaurant_id: RestaurantID
    idempotency_key: Key


class ReorderItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    dish_id: DishID
    quantity: int = Field(ge=1, le=99)


class CartReorder(CartSnapshot):
    restaurant_id: RestaurantID
    items: list[ReorderItem] = Field(min_length=1, max_length=25)
    mode: Literal["add", "replace"] = "add"
    idempotency_key: Key


class OrderApproval(BaseModel):
    """One deliberate approval of one reviewed quote. Totals are never accepted."""

    model_config = ConfigDict(extra="forbid", strict=True)
    confirmation_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    second_challenge: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    idempotency_key: UUID = Field(strict=False)


class Placed(BaseModel):
    status: Literal["placed"] = "placed"
    receipt: Receipt


class SecondApproval(BaseModel):
    status: Literal["second_approval_required"] = "second_approval_required"
    second_challenge: str


def conflict_response(_: Request, exc: Conflict):
    code = exc.code
    status = 409
    if code in ("restaurant_missing", "dish_missing", "line_missing", "order_missing"):
        status = 404
    elif code == "authentication_required":
        status = 401
    elif code in ("invalid_quantity", "allergen_unknown", "metadata_unknown"):
        status = 422
    return JSONResponse({"error": code, "message": str(exc)}, status)


def operation(db: DB, owner: Owner):
    with transaction(db, owner) as ctx:
        yield ctx


def browsing(db: DB, owner: Owner):
    with transaction(db, owner, read_only=True) as ctx:
        yield ctx


Work = Annotated[Context, Depends(operation, scope="function")]
Read = Annotated[Context, Depends(browsing, scope="function")]


@commerce.get("/restaurants")
def restaurants(ctx: Read, filters: Annotated[Browse, Query()]) -> Results:
    return discover(ctx, filters, view_only=filters.view_only)


@commerce.get("/restaurants/{restaurant_id}/menu")
def menu(
    restaurant_id: RestaurantID, ctx: Read, filters: Annotated[BrowseMenu, Query()]
) -> Results:
    return discover(ctx, filters, restaurant_id, view_only=filters.view_only)


@commerce.get("/cart")
def view(ctx: Work) -> Basket:
    return ActiveCart(ctx).view()


@commerce.post("/cart/items")
def add(payload: Change, ctx: Work) -> Basket:
    return ActiveCart(ctx).edit(payload)


@commerce.post("/cart/switch")
def switch_cart(payload: CartSwitch, ctx: Work) -> Basket:
    def switch():
        cart = ActiveCart(ctx)
        cart.check_snapshot(payload.cart_id, payload.expected_version)
        return cart.switch_restaurant(payload.dish_id, payload.restaurant_id, 1, Limits())

    return ctx.once(
        "switch_cart", payload.idempotency_key, payload.model_dump(mode="json"), Basket, switch
    )


@commerce.post("/cart/reorder")
def reorder_cart(payload: CartReorder, ctx: Work) -> Basket:
    def reorder():
        items: dict[str, int] = {}
        for entry in payload.items:
            if entry.dish_id in items:
                raise Conflict("invalid_arguments")
            items[entry.dish_id] = entry.quantity
        cart = ActiveCart(ctx)
        cart.check_snapshot(payload.cart_id, payload.expected_version)
        return cart.reorder_items(payload.restaurant_id, items, payload.mode, Limits())

    return ctx.once(
        "reorder_cart", payload.idempotency_key, payload.model_dump(mode="json"), Basket, reorder
    )


@commerce.put("/cart/items/{dish_id}")
def replace(dish_id: DishID, payload: Replace, ctx: Work) -> Basket:
    return ActiveCart(ctx).edit(payload, dish_id)


@commerce.delete("/cart/items/{dish_id}")
def remove(dish_id: DishID, ctx: Work, options: Annotated[DeleteOptions, Query()]) -> Basket:
    return ActiveCart(ctx).edit(options, dish_id)


@commerce.delete("/cart")
def clear(ctx: Work, options: Annotated[DeleteOptions, Query()]) -> Basket:
    return ActiveCart(ctx).edit(options)


@commerce.post("/orders/preview")
def quote(ctx: Work, payload: Preview | None = None) -> Quote:
    return preview(ctx, payload or Preview())


@commerce.post("/orders/confirm")
def confirm_order(payload: OrderApproval, ctx: Work) -> Placed | SecondApproval:
    # The signed-in customer approves in the cart. Above INR 2,000 the first call only
    # records stage one; the order needs a separate request carrying its challenge.
    result = external_placement(
        ctx, payload.confirmation_id, payload.second_challenge, f"web:{payload.idempotency_key}"
    )
    if isinstance(result, str):
        return SecondApproval(second_challenge=result)
    return Placed(receipt=result)


@commerce.get("/orders")
def list_orders(
    ctx: Read,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> list[TrackedReceipt]:
    return timed(ctx, history(ctx, limit, offset))


@commerce.get("/orders/{order_id:uuid}")
def get_order(order_id: UUID, ctx: Read) -> TrackedReceipt:
    return timed(ctx, [track(ctx, order_id)])[0]


TERMINAL_STATUSES = frozenset({"DELIVERED", "CANCELLED"})
STREAM_POLL_SECONDS = 1.5
STREAM_HEARTBEAT_SECONDS = 15.0
STREAM_MAX_SECONDS = 90.0
STREAM_CLOSE_SECONDS = 5.0


@dataclass(eq=False)
class TrackingStream:
    """One admitted stream. A proxy can keep it open after its browser has gone."""

    connection: UUID | None
    deadline: float
    replaced: asyncio.Event = field(default_factory=asyncio.Event)


def _stream_busy(streams, now: float) -> HTTPException:
    """Refuse until the oldest of these streams must have ended, never past its deadline."""
    wait = min((item.deadline for item in streams), default=now + 60) - now
    return HTTPException(429, headers={"Retry-After": str(max(1, ceil(wait)))})


def _authorize_and_track(request: Request, engine, order_id: UUID):
    # Open and immediately close the session so StreamingResponse never holds a DB connection.
    with Session(engine, expire_on_commit=False) as db:
        owner = principal(request, db)
        owner_ref = SimpleNamespace(id=owner.id, auth_version=owner.auth_version)
        with transaction(db, owner_ref, read_only=True) as ctx:
            initial = timed(ctx, [track(ctx, order_id)])[0]
    return owner_ref, initial


def _read_tracked(request, engine, owner_ref, order_id: UUID) -> TrackedReceipt:
    with Session(engine, expire_on_commit=False) as db:
        current = principal(request, db)
        if current.id != owner_ref.id or current.auth_version != owner_ref.auth_version:
            raise HTTPException(401)
        with transaction(db, owner_ref, read_only=True) as ctx:
            return timed(ctx, [track(ctx, order_id)])[0]


def _sse(event: str, payload: dict, seq: int | None = None) -> str:
    prefix = f"id: {seq}\n" if seq is not None else ""
    return f"{prefix}event: {event}\ndata: {json.dumps(payload)}\n\n"


@commerce.get("/orders/{order_id:uuid}/stream")
async def stream_order(
    order_id: UUID,
    request: Request,
    connection: Annotated[UUID | None, Header(alias="X-Tracking-Connection")] = None,
):
    state = request.app.state
    now = asyncio.get_running_loop().time
    engine = state.engine
    peer = request.client.host if request.client else "unknown"
    if not state.limiter.allow(("order_stream", peer), 60):
        raise HTTPException(429, headers={"Retry-After": "60"})
    if state.order_stream_slots.locked():
        raise _stream_busy(chain.from_iterable(state.order_stream_owners.values()), now())
    await state.order_stream_slots.acquire()
    owner_id = None
    try:
        owner_ref, initial = await asyncio.to_thread(
            _authorize_and_track, request, engine, order_id
        )
        if not state.limiter.allow(("track", owner_ref.id), 30):
            raise HTTPException(429, headers={"Retry-After": "60"})
        owner_id = owner_ref.id
        streams = state.order_stream_owners.get(owner_id, [])
        # The caller is authenticated and owns this order. It may supersede only its own
        # connection ID. Other tabs keep their slots and are never closed on its behalf.
        stale = [item for item in streams if connection and item.connection == connection]
        if len(streams) - len(stale) >= 2:
            raise _stream_busy(streams, now())
        for item in stale:
            streams.remove(item)
            item.replaced.set()
        lease = TrackingStream(connection, now() + STREAM_MAX_SECONDS + STREAM_CLOSE_SECONDS)
        state.order_stream_owners[owner_id] = [*streams, lease]
    except BaseException:
        state.order_stream_slots.release()
        raise

    async def events():
        seq = 1
        last_key = (initial.status, len(initial.events))
        data = initial.model_dump(mode="json") | {"seq": seq}
        yield _sse("order_status", data, seq)
        if initial.status in TERMINAL_STATUSES:
            yield _sse("tracking_complete", {"order_id": str(order_id), "status": initial.status})
            return

        loop = asyncio.get_running_loop()
        started = loop.time()
        last_sent = started
        while loop.time() - started < STREAM_MAX_SECONDS:
            if await request.is_disconnected():
                return
            with suppress(TimeoutError):
                await asyncio.wait_for(lease.replaced.wait(), STREAM_POLL_SECONDS)
            if lease.replaced.is_set():
                yield _sse("replaced", {"order_id": str(order_id)})
                return
            if await request.is_disconnected():
                return
            try:
                current = await asyncio.to_thread(
                    _read_tracked, request, engine, owner_ref, order_id
                )
            except HTTPException:
                yield _sse(
                    "error", {"code": "authentication_required", "message": "Sign in again."}
                )
                return
            except Conflict as exc:
                yield _sse("error", {"code": exc.code, "message": str(exc)})
                return
            key = (current.status, len(current.events))
            if key != last_key:
                seq += 1
                last_key = key
                last_sent = loop.time()
                yield _sse("order_status", current.model_dump(mode="json") | {"seq": seq}, seq)
                if current.status in TERMINAL_STATUSES:
                    yield _sse(
                        "tracking_complete", {"order_id": str(order_id), "status": current.status}
                    )
                    return
            elif loop.time() - last_sent >= STREAM_HEARTBEAT_SECONDS:
                last_sent = loop.time()
                yield ": keepalive\n\n"
        yield _sse("reconnect", {"order_id": str(order_id), "reason": "window_elapsed"})

    class BoundedStream(StreamingResponse):
        async def __call__(self, scope, receive, send):
            try:
                # Bound slow consumers too, including time blocked writing a chunk.
                async with asyncio.timeout(STREAM_MAX_SECONDS + STREAM_CLOSE_SECONDS):
                    await super().__call__(scope, receive, send)
            except TimeoutError:
                pass
            finally:
                state.order_stream_slots.release()
                remaining = [
                    item for item in state.order_stream_owners.get(owner_id, [])
                    if item is not lease
                ]
                if remaining:
                    state.order_stream_owners[owner_id] = remaining
                else:
                    state.order_stream_owners.pop(owner_id, None)

    return BoundedStream(
        events(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


@commerce.post("/orders/{order_id:uuid}/cancel")
def cancel_order(order_id: UUID, ctx: Work, request: Request) -> Receipt:
    result = track(ctx, order_id, cancel=True)
    if result.status != "CANCELLED":
        # Commit any elapsed transitions even when the cancellation window has closed.
        return conflict_response(request, Conflict("not_cancellable"))
    return result

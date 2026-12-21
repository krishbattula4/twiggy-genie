"""Thin REST adapters. Approval and placement have no public P4 endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import ConfigDict

from .commerce.cart import ActiveCart
from .commerce.catalog import discover
from .commerce.checkout import preview
from .commerce.context import Context, transaction
from .commerce.contracts import (
    Basket,
    Change,
    Conflict,
    DishID,
    Filters,
    Preview,
    Quote,
    Receipt,
    Replace,
    RestaurantID,
    Results,
    Write,
)
from .commerce.orders import history, track
from .security import DB, Owner

commerce = APIRouter(prefix="/api")


class DeleteOptions(Write):
    model_config = ConfigDict(strict=False)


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
def restaurants(ctx: Read, filters: Annotated[Filters, Query()]) -> Results:
    return discover(ctx, filters)


@commerce.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: RestaurantID, ctx: Read, filters: Annotated[Filters, Query()]) -> Results:
    return discover(ctx, filters, restaurant_id)


@commerce.get("/cart")
def view(ctx: Work) -> Basket:
    return ActiveCart(ctx).view()


@commerce.post("/cart/items")
def add(payload: Change, ctx: Work) -> Basket:
    return ActiveCart(ctx).edit(payload)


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


@commerce.get("/orders")
def list_orders(
    ctx: Read,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> list[Receipt]:
    return history(ctx, limit, offset)


@commerce.get("/orders/{order_id:uuid}")
def get_order(order_id: UUID, ctx: Read) -> Receipt:
    return track(ctx, order_id)


@commerce.post("/orders/{order_id:uuid}/cancel")
def cancel_order(order_id: UUID, ctx: Work, request: Request) -> Receipt:
    result = track(ctx, order_id, cancel=True)
    if result.status != "CANCELLED":
        # Commit any elapsed transitions even when the cancellation window has closed.
        return conflict_response(request, Conflict("not_cancellable"))
    return result

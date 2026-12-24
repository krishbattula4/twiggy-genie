"""Shared quote validation, approval transitions and atomic placement."""

import os
import re
import secrets
from datetime import timedelta

import jwt
from sqlalchemy import select

from ..models import Cart, Confirmation, Order, OrderItem, StatusEvent
from .cart import ActiveCart
from .context import Context, digest
from .contracts import Basket, Conflict, Destination, Limits, Preview, Quote, Receipt
from .orders import ACCELERATED, Simulation, receipt


def approvals_required(total_paise: int) -> int:
    return 2 if total_paise > 200_000 else 1


def snapshot(cart: ActiveCart, extra: Limits) -> dict:
    basket = cart.view(extra)
    if not basket.lines:
        raise Conflict("empty_cart")
    if basket.blockers:
        raise Conflict(basket.blockers[0])
    if basket.eta.total_minutes is None:
        raise Conflict("eta_unknown")
    address = cart.address
    return {
        "cart": basket.model_dump(mode="json"),
        "destination": Destination.model_validate(address).model_dump(mode="json"),
        "profile_version": cart.ctx.profile.version,
        "pin": [str(address.lat), str(address.lng)] if address.source == "user" else None,
        "limits": extra.model_dump(mode="json"),
    }


def preview(ctx: Context, command: Preview) -> Quote:
    def issue():
        cart = ActiveCart(ctx, command.address_id)
        cart.check_version(command)
        data = snapshot(cart, command.limits)
        total = data["cart"]["total_paise"]
        cart.invalidate()
        now = ctx.clock()
        quote = Confirmation(
            id=secrets.token_urlsafe(32),
            user_id=ctx.uid,
            cart_id=cart.row.id,
            cart_version=cart.row.version,
            profile_version=ctx.profile.version,
            address_id=cart.address.id,
            address_revision=cart.address.revision,
            snapshot=data,
            total_paise=total,
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            state="pending",
            challenge=secrets.token_urlsafe(32),
        )
        ctx.db.add(quote)
        ctx.db.flush()
        return Quote(
            confirmation_id=quote.id,
            cart=data["cart"],
            destination=data["destination"],
            profile_version=quote.profile_version,
            approvals_required=approvals_required(total),
            expires_at=quote.expires_at,
        )

    return ctx.once(
        "preview", command.idempotency_key, command.model_dump(mode="json"), Quote, issue
    )


def validated(ctx: Context, confirmation_id: str):
    if not confirmation_id:
        raise Conflict("confirmation_missing")
    owned = select(Confirmation).where(
        Confirmation.id == confirmation_id, Confirmation.user_id == ctx.uid
    )
    prior = ctx.db.scalar(owned)
    if not prior:
        raise Conflict("confirmation_missing")
    if prior.state == "consumed":
        raise Conflict("confirmation_used")
    if prior.state == "void":
        raise Conflict("quote_changed")
    cart = ActiveCart(ctx, prior.address_id)
    q = ctx.db.scalar(owned.with_for_update().execution_options(populate_existing=True))
    if q.state not in ("pending", "first", "approved"):
        raise Conflict("quote_changed")
    if (
        cart.row.id != q.cart_id
        or cart.row.version != q.cart_version
        or cart.address.revision != q.address_revision
        or ctx.profile.version != q.profile_version
    ):
        raise Conflict("quote_changed")
    live = snapshot(cart, Limits.model_validate(q.snapshot["limits"]))
    if live != q.snapshot or live["cart"]["total_paise"] != q.total_paise:
        raise Conflict("quote_changed")
    if not q.created_at <= ctx.clock() < q.expires_at:
        raise Conflict("confirmation_expired")
    return cart, q


def approve(ctx: Context, confirmation_id: str, evidence: str) -> str:
    """Validate a signed assertion from a separate trusted authority, never chat text.

    P4 has no runtime issuer. Only isolated integration tests provision an authority.
    """
    _, q = validated(ctx, confirmation_id)
    key = os.getenv("COMMERCE_APPROVAL_KEY", "")
    if (
        q.challenge.startswith("external:")
        or not re.fullmatch("[0-9a-f]{96}", key)
        or len(set(key)) < 10
        or key == os.getenv("JWT_SECRET", "").lower()
        or not isinstance(evidence, str)
        or len(evidence) > 2048
        or q.state == "approved"
    ):
        raise Conflict("invalid_evidence")
    try:
        claims = jwt.decode(
            evidence,
            bytes.fromhex(key),
            algorithms=["HS256"],
            issuer="twiggy-consent",
            audience="order-approval",
            options={"strict_aud": True, "require": ["exp", "iat", "sub", "jti"]},
        )
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError, AttributeError):
        raise Conflict("invalid_evidence") from None
    stage = 1 if q.state == "pending" else 2
    if (
        claims["sub"] != str(ctx.uid)
        or claims["jti"] != q.challenge
        or claims.get("confirmation_id") != q.id
        or claims.get("snapshot") != digest(q.snapshot)
        or type(claims.get("stage")) is not int
        or claims["stage"] != stage
        or type(claims["iat"]) is not int
        or type(claims["exp"]) is not int
        or claims["iat"] < int(q.created_at.timestamp())
        or claims["exp"] > q.expires_at.timestamp()
    ):
        raise Conflict("invalid_evidence")
    return _record_stage(ctx, q, stage)


def _record_stage(ctx, q, stage, *, prefix=""):
    now = ctx.clock()
    if now >= q.expires_at or (q.approved_at and now < q.approved_at):
        raise Conflict("confirmation_expired")
    q.challenge = prefix + secrets.token_urlsafe(32)
    if stage == 1:
        q.approved_at = now
        q.state = "first" if approvals_required(q.total_paise) == 2 else "approved"
    else:
        q.second_at = now
        q.state = "approved"
    ctx.db.flush()
    return q.state


def _external_challenge(q: Confirmation) -> str:
    # Never hand the private approval nonce to a client.
    return digest(["external-stage-2", str(q.user_id), q.id, q.challenge, q.snapshot])


def external_placement(
    ctx: Context, confirmation_id: str, second_challenge: str | None, key: str | None
) -> Receipt | str:
    """Authenticated MCP host, group host or customer cart approval of a reviewed quote.

    Return a second-stage challenge or a receipt.

    Returning the challenge commits stage one. Raising a conflict rolls back.
    The caller holds the owner profile lock across validation and placement.
    """

    def submit():
        _, q = validated(ctx, confirmation_id)
        if q.state == "pending" and second_challenge is None:
            _record_stage(ctx, q, 1, prefix="external:")
        elif q.state == "first" and q.challenge.startswith("external:"):
            if second_challenge is not None:
                if not secrets.compare_digest(second_challenge, _external_challenge(q)):
                    raise Conflict("second_approval_required")
                _record_stage(ctx, q, 2)
        else:
            raise Conflict("approval_required")
        if q.state == "first":
            return _external_challenge(q)
        return place(ctx, confirmation_id)

    # Cache only completed placements. Always revalidate an outstanding stage.
    return ctx.once(
        "mcp_place",
        key,
        [confirmation_id, second_challenge],
        Receipt,
        submit,
        cache_if=lambda result: isinstance(result, Receipt),
    )


def place(
    ctx: Context,
    confirmation_id: str,
    *,
    key: str | None = None,
    simulation: Simulation | None = None,
) -> Receipt:
    def submit():
        cart, q = validated(ctx, confirmation_id)
        if not q.approved_at:
            raise Conflict("approval_required")
        if approvals_required(q.total_paise) == 2 and not q.second_at:
            raise Conflict("second_approval_required")
        if q.state != "approved":
            raise Conflict("approval_required")
        basket = Basket.model_validate(q.snapshot["cart"])
        now = ctx.clock()
        if now >= q.expires_at or now < (q.second_at or q.approved_at):
            raise Conflict("confirmation_expired")
        order = Order(
            user_id=ctx.uid,
            confirmation_id=q.id,
            restaurant_id=cart.row.restaurant_id,
            created_at=now,
            snapshot=q.snapshot,
            total_paise=q.total_paise,
            schedule=(simulation or ACCELERATED).schedule(basket.eta),
        )
        q.state = "consumed"
        q.consumed_at = now
        cart.row.state = "sealed"
        cart.row.version += 1
        ctx.db.add(order)
        ctx.db.flush()
        for line in basket.lines:
            dish = line.dish
            ctx.db.add(
                OrderItem(
                    order_id=order.id,
                    user_id=ctx.uid,
                    restaurant_id=order.restaurant_id,
                    dish_id=dish.id,
                    name=dish.name,
                    quantity=line.quantity,
                    unit_paise=line.unit_paise,
                    labels=dish.model_dump(include={"veg_type", "jain_friendly", "allergens"}),
                )
            )
        first = StatusEvent(
            user_id=ctx.uid, order_id=order.id, status="PLACED", sequence=0, occurred_at=now
        )
        ctx.db.add(first)
        ctx.db.add(Cart(user_id=ctx.uid))
        ctx.db.flush()
        return receipt(order, [first])

    return ctx.once("place", key, confirmation_id, Receipt, submit)

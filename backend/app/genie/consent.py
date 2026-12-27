"""Only this controller can turn a new authenticated event into placement."""

import re
from datetime import UTC, datetime
from uuid import uuid4

from ..commerce.checkout import approvals_required
from .gateway import Rejected
from .language import Ask
from .nothing import listed
from .store import public


async def preview(ctx, basket=None):
    ctx.state("REVIEW_REQUIRED")
    if basket is None:
        basket = await ctx.cart()
    if not basket.lines:
        raise Rejected("empty_cart")
    limits = ctx.memory.get("limits", {})
    try:
        quote = await ctx.call(
            "preview_order",
            expected_version=basket.version,
            idempotency_key=ctx.key("preview"),
            limits=limits,
        )
    except Rejected as error:
        avoided = set(limits.get("allergens", [])) | set(basket.constraints.allergens)
        bad = [x for x in basket.lines if avoided & set(x.dish.allergens or [])]
        if error.code != "allergen_conflict" or not bad:
            raise
        # Say which dish it is, so that "remove it" means that one.
        ctx.memory.update(last=bad[0].dish.id, focus=bad[0].dish.id)
        found = listed(sorted(avoided & set(bad[0].dish.allergens)))
        return await ctx.say(
            f"I can't review this order: {bad[0].dish.name} lists {found}, which you avoid. "
            "Say “remove it” or “swap it”.",
            f"Yeh order review nahi ho sakta: {bad[0].dish.name} mein {found} listed hai, jo aap "
            "avoid karte hain. “Hatao” ya “badlo” likhein.",
        )
    if (
        quote.cart.cart_id != basket.cart_id
        or quote.cart.version != basket.version
        or quote.cart.lines != basket.lines
        or quote.cart.total_paise != basket.total_paise
        or quote.approvals_required != approvals_required(quote.cart.total_paise)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", quote.confirmation_id)
        or quote.expires_at <= datetime.now(UTC)
    ):
        raise ValueError
    await show(
        ctx,
        dict(
            quote=quote.model_dump(mode="json", exclude={"confirmation_id"}),
            confirmation_id=quote.confirmation_id,
            stage=1,
        ),
    )


async def show(ctx, review):
    second = review["stage"] == 2
    ctx.state("AWAITING_SECOND_APPROVAL" if second else "AWAITING_FIRST_APPROVAL")
    ctx.review = review | {"action": str(uuid4())}
    data = public(ctx.review)
    if not data:
        ctx.review = None
        raise Rejected("confirmation_expired")
    await ctx.emit("second_approval_required" if second else "review_required", **data)
    await ctx.say(
        "This order is above ₹2,000, so please confirm the amount once more."
        if second
        else "Here is your order. Check it, then confirm to place it.",
        "Order ₹2,000 se upar hai, isliye rakam dobara confirm karein."
        if second else "Yeh aapka order hai. Dekh kar “haan” boliye.",
    )


async def approve(ctx, previous):
    if not previous or str(ctx.turn.action) != previous["action"]:
        raise Ask("review")
    if not public(previous):
        ctx.state("EXPIRED")
        await ctx.say(
            "That review ran out of time. Here is a fresh one.",
            "Us review ka time khatam ho gaya. Yeh naya review hai.",
        )
        return await preview(ctx)
    ctx.state("PLACING")
    quote = previous["quote"]
    second = previous["stage"] == 2
    args = {"confirmation_id": previous["confirmation_id"], "idempotency_key": ctx.key("place")}
    if second:
        args["second_challenge"] = previous["challenge"]
    try:
        receipt = await ctx.call("place_order", **args)
    except Rejected as error:
        if error.code in {"confirmation_expired", "quote_changed", "cart_changed"}:
            ctx.state("EXPIRED")
            await ctx.say(
                "Something in the order changed, so please check it again.",
                "Order mein kuch badla hai, isliye phir se dekhein.",
            )
            return await preview(ctx)
        if (
            error.code == "second_approval_required"
            and not second
            and quote["approvals_required"] == 2
            and re.fullmatch("[0-9a-f]{64}", error.challenge or "")
        ):
            return await show(ctx, previous | {"stage": 2, "challenge": error.challenge})
        raise
    if (
        receipt.status != "PLACED"
        or receipt.cart.model_dump(mode="json") != quote["cart"]
        or receipt.destination.model_dump(mode="json") != quote["destination"]
        or (quote["approvals_required"] == 2) != second
    ):
        raise ValueError
    ctx.memory.clear()
    ctx.state("PLACED")
    ctx.memory["order"] = str(receipt.order_id)
    await ctx.emit("order_placed", receipt=receipt.model_dump(mode="json"))
    await ctx.say(
        "Simulated order placed. You can cancel it for the next 15 seconds.",
        "Simulated order ho gaya. Agle 15 second tak cancel kar sakte hain.",
    )
    await ctx.cart()

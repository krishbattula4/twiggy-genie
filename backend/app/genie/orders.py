"""Order status and past orders in chat.

The host supplies only the owner's order references. Receipts, menus and cart changes come from
the MCP tools, so ownership, diet, allergens, budget and availability are checked there. Nothing
here can place an order.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from ..commerce.contracts import MESSAGES
from .gateway import Rejected
from .language import Ask, affirmative, order_choice, order_request

SHOWN = 3
MAX_DISHES = 10
NO = {"no", "nahi", "cancel", "नहीं"}
STATUS = {
    "PLACED": ("is placed and waiting for the restaurant", "restaurant ko mil gaya hai"),
    "ACCEPTED": ("was accepted by the restaurant", "restaurant ne accept kar liya hai"),
    "PREPARING": ("is being prepared", "ban raha hai"),
    "OUT_FOR_DELIVERY": ("is out for delivery", "raaste mein hai"),
    "DELIVERED": ("was delivered", "deliver ho chuka hai"),
    "CANCELLED": ("was cancelled", "cancel ho chuka hai"),
}


def rupees(paise):
    return f"₹{paise / 100:g}"


def contents(lines):
    return ", ".join(f"{line.quantity} × {line.dish.name}" for line in lines)


async def handle(ctx, raw):
    """Answer an order question. False leaves the message to ordinary ordering."""
    waiting = ctx.memory.pop("reorder", None)
    pending = ctx.memory.get("pending")
    request = order_request(raw)
    if request and request.kind == "unclear" and not ctx.keep_limits(raw):
        return False  # "Last time prawns put me in hospital": the allergy matters more.
    if request is None and not (waiting and pending in {"past", "reorder"}):
        return False
    ctx.memory.pop("pending", None)
    if request:
        ctx.memory["hindi"] = request.hindi
        if request.kind == "track":
            await status(ctx)
        elif request.kind == "unclear":
            await ctx.say(
                "I can repeat a past order as it was, and you can change it in the cart. "
                "Say “reorder my last order” to start.",
                "Main purana order waisa hi cart mein daal sakta hoon, phir aap badal sakte hain. "
                "“Pichla order phir se karo” likhein.",
            )
        else:
            await past(ctx, request)
        return True
    if raw.lower().strip(" .!") in NO:
        await ctx.say("Okay. Your cart is unchanged.", "Theek hai. Cart waisa hi hai.")
        return True
    if pending == "reorder":
        if affirmative(raw):
            await reorder(ctx, waiting["orders"][0], await allowed(ctx), waiting)
            return True
        return False
    index = order_choice(raw)
    if index is None and not affirmative(raw):
        return False
    if index is None or index > len(waiting["orders"]):
        ctx.memory["reorder"] = waiting
        raise Ask("past")
    await reorder(ctx, waiting["orders"][index - 1], await allowed(ctx))
    return True


async def status(ctx, order_id=None):
    """Read-only. Every order in progress is named, so none is mistaken for another."""
    ctx.intent = "track"
    refs = await ctx.orders()
    seconds = {str(ref.id): ref.seconds_left for ref in refs}
    active = [str(ref.id) for ref in refs if ref.state == "active"]
    chosen = [order_id] if order_id else active[:SHOWN] or [str(ref.id) for ref in refs[:1]]
    if not chosen:
        return await ctx.say(
            "You have no orders yet. What would you like to eat?",
            "Abhi tak koi order nahi hai. Kya khana hai?",
        )
    receipts = []
    for key in chosen:
        receipt = await ctx.call("track_order", order_id=key)
        if str(receipt.order_id) != key:
            raise ValueError
        receipts.append(receipt)
    for receipt in reversed(receipts):  # The page keeps following the newest one.
        await ctx.emit("order_status", receipt=receipt.model_dump(mode="json"))
    ctx.memory["order"] = chosen[0]
    if len(receipts) > 1:
        await ctx.say(
            f"You have {len(active)} orders in progress.",
            f"Aapke {len(active)} order chal rahe hain.",
        )
    for receipt in receipts:
        english, hindi = STATUS[receipt.status]
        name = receipt.cart.restaurant.name
        await ctx.say(f"Your order from {name} {english}.", f"{name} ka order {hindi}.")
        remaining = seconds.get(str(receipt.order_id))
        if remaining and receipt.status not in {"DELIVERED", "CANCELLED"}:
            left = max(5, round(remaining / 5) * 5)
            await ctx.say(
                f"This simulation finishes in about {left} seconds.",
                f"Simulation lagbhag {left} second mein poora hoga.",
            )
    if len(active) > SHOWN and not order_id:
        await ctx.say("Open Orders to see the rest.", "Baaki Orders mein dekhein.")


async def allowed(ctx):
    """Delivered orders this customer currently lets Genie read, newest first."""
    consent = ctx.turn.past_orders
    if consent is None:
        return None
    return [
        ref
        for ref in await ctx.orders()
        if ref.state == "delivered" and (not consent.since or ref.placed_at > consent.since)
    ]


async def memory_off(ctx):
    await ctx.emit("clarification_required", reason="memory")
    await ctx.say(
        "Past-order memory is off, so I haven't read your earlier orders. Turn it on, then ask "
        "again.",
        "Past-order memory band hai, isliye maine purane order nahi dekhe. Ise on karke phir "
        "poochhein.",
    )


def usual(refs):
    """The most repeated basket. Several candidates mean only the customer can say."""
    groups = {}
    for ref in refs:
        groups.setdefault((ref.restaurant_id, ref.dishes), []).append(ref)
    most = max(map(len, groups.values()), default=0)
    return [group[0] for group in groups.values() if len(group) == most]


async def past(ctx, request):
    ctx.intent = "past"
    refs = await allowed(ctx)
    if refs is None:
        return await memory_off(ctx)
    if not refs:
        return await ctx.say(
            "I have no delivered orders to go by yet. What would you like to eat?",
            "Abhi koi deliver hua order nahi mila. Kya khana hai?",
        )
    choices = usual(refs) if request.usual else refs
    show = request.kind == "show"
    if show or request.usual and len(choices) > 1:
        count = SHOWN if request.many or not show or request.usual else 1
        choices = choices[:count]
        receipts = [await ctx.call("track_order", order_id=str(ref.id)) for ref in choices]
        for number, receipt in enumerate(receipts, 1):
            day = receipt.placed_at.astimezone(ctx.zone)
            await ctx.say(
                f"{f'{number}. ' if len(receipts) > 1 else 'Your last delivered order: '}"
                f"{contents(receipt.cart.lines)} from {receipt.cart.restaurant.name}, "
                f"{rupees(receipt.cart.total_paise)} on {day.day} {day:%b}.",
            )
        if show:
            return await ctx.say(
                "Say “reorder my last order” to put it in your cart.",
                "Cart mein daalne ke liye “pichla order phir se karo” likhein.",
            )
        ctx.memory["reorder"] = {"orders": [str(ref.id) for ref in choices]}
        raise Ask("past")
    newest = next((r for r in await ctx.orders() if r.state != "cancelled"), None)
    if not request.usual and newest and newest.state == "active":
        await ctx.say(
            "Your newest order is still on its way, so this is the last delivered one.",
            "Naya order abhi raaste mein hai, isliye yeh pichla deliver hua order hai.",
        )
    await reorder(ctx, str(choices[0].id), refs)


async def reorder(ctx, order_id, refs, agreed=None):
    """Put a past order in the cart under today's rules. It is never placed from here."""
    ctx.intent = "reorder"
    if refs is None:
        return await memory_off(ctx)
    if order_id not in {str(ref.id) for ref in refs}:
        raise Ask("dish")  # Cleared from memory since the question was asked.
    # Restrictions stated in this chat still apply, and an unclear one still stops everything.
    for flag, reason in (
        ("unknown", "allergen"), ("doubt", "allergen"), ("unsupported_diet", "diet"),
        ("need_budget", "budget"),
    ):
        if ctx.memory.get(flag):
            raise Ask(reason)
    limits = ctx.memory.get("limits", {})
    receipt = await ctx.call("track_order", order_id=order_id)
    place = receipt.cart.restaurant
    if len(receipt.cart.lines) > MAX_DISHES:
        return await ctx.say(
            "That order is too large to rebuild in chat. Open it in Orders and choose Reorder.",
            "Yeh order chat ke liye bada hai. Orders mein kholkar Reorder chunein.",
        )
    page = await ctx.call("get_menu", restaurant_id=place.id, limit=50, **limits)
    if not page.restaurant.is_open:
        return await ctx.say(
            f"{place.name} is closed now, so I left your cart unchanged.",
            f"{place.name} abhi band hai, isliye cart nahi badla.",
        )
    menu = {match.dish.id: match.dish for match in page.matches if match.orderable}
    lines = [line for line in receipt.cart.lines if line.dish.id in menu]
    missing = [line.dish.name for line in receipt.cart.lines if line.dish.id not in menu]
    if missing:
        await ctx.say(
            f"{', '.join(missing)} no longer fits your current diet, allergens, budget, city or "
            "the menu.",
            f"{', '.join(missing)} ab aapki diet, allergens, budget, city ya menu ke hisaab se "
            "nahi chalega.",
        )
    if not lines:
        raise Ask("dish")
    basket = await ctx.cart()
    total = sum(menu[line.dish.id].price * 100 * line.quantity for line in lines)
    switching = bool(basket.lines) and basket.restaurant.id != place.id
    full = total if switching else total + basket.total_paise
    caps = [c.max_total_paise for c in (page.constraints, basket.constraints) if c.max_total_paise]
    if caps and full > min(caps):
        return await ctx.say(
            f"That would bring your cart to {rupees(full)}, above your {rupees(min(caps))} limit. "
            "I left it unchanged.",
            f"Isse cart {rupees(full)} ho jayega, jo {rupees(min(caps))} ki limit se zyada hai. "
            "Cart nahi badla.",
        )
    if switching:
        ctx.memory["cart_switch"] = {
            "action": str(uuid4()),
            "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
            "cart_id": str(basket.cart_id), "cart_version": basket.version,
            "from_restaurant": basket.restaurant.name,
            "item_count": sum(line.quantity for line in basket.lines),
            "to_restaurant": place.name, "restaurant_id": place.id,
            "dish_name": lines[0].dish.name, "dish_id": lines[0].dish.id,
            "quantity": lines[0].quantity,
            "summary": contents(lines),
            "items": {line.dish.id: line.quantity for line in lines},
        }
        return await ctx.say(
            "Your cart has items from another restaurant. Choose whether to switch or keep it.",
            "Cart mein doosre restaurant ke items hain. Switch karein ya yahi rakhein?",
        )
    # What the customer agrees to. Anything different by the time they answer is asked again.
    offer = {
        "orders": [order_id],
        "cart": [str(basket.cart_id), basket.version],
        "items": {line.dish.id: line.quantity for line in lines},
        "total": total,
    }
    if (missing or basket.lines) and offer != agreed:
        if basket.lines:
            await ctx.say(
                f"Your cart already has {contents(basket.lines)}.",
                f"Cart mein pehle se {contents(basket.lines)} hai.",
            )
        await ctx.say(
            f"I would add {contents(lines)} for {rupees(total)}.",
            f"Main {contents(lines)} add karunga, {rupees(total)}.",
        )
        ctx.memory["reorder"] = offer
        raise Ask("reorder")
    ctx.call.allow(len(lines))
    version = basket.version
    for number, line in enumerate(lines):
        try:
            basket = await ctx.call(
                "add_to_cart",
                dish_id=line.dish.id,
                quantity=line.quantity,
                operation="add",
                limits=limits,
                expected_version=version,
                idempotency_key=ctx.key(f"past{number}"),
            )
        except Rejected as error:
            await ctx.say(
                f"Added {number} of {len(lines)} dishes, then stopped. {MESSAGES[error.code]}"
            )
            return
        version = basket.version
        ctx.memory["cart_ref"] = [str(basket.cart_id), version]
        ctx.memory["cart_lines"] = min(len(basket.lines), 99)
        ctx.memory.update(last=line.dish.id, units=1)
        await ctx.emit("cart_updated", cart=basket.model_dump(mode="json"))
    await ctx.say(
        f"Added {contents(lines)} from {place.name}. Your cart is {rupees(basket.total_paise)} at "
        "today's prices. Nothing is ordered yet. Say “checkout” to review it.",
        f"{place.name} se {contents(lines)} cart mein hai. Total {rupees(basket.total_paise)}, "
        "aaj ke daam par. Abhi order nahi hua. Review ke liye “checkout” likhein.",
    )

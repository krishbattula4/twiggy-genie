"""Transport-independent turn execution. Only the gateway can access commerce."""

import re
from uuid import UUID

from ..commerce.contracts import MESSAGES
from . import consent
from .gateway import Rejected
from .language import Ask, affirmative, parse
from .provider import validate

QUESTIONS = {
    "diet": (
        "I cannot verify that diet with these catalog labels. Would you like to view your cart?",
        "Is diet ki pushti nahi ho sakti. Cart dekhna hai?",
    ),
    "dish": ("Which dish or cuisine would you like?", "Kaunsi dish ya cuisine chahiye?"),
    "line": ("Which cart line number?", "Cart ki kaunsi line?"),
    "quantity": ("How many units?", "Kitne chahiye?"),
    "budget": ("What is the maximum total in rupees?", "Total budget kitne rupaye hai?"),
    "city": ("Which city?", "Kaunsa shehar?"),
    "swap": ("Which replacement option?", "Kaunsa option lena hai?"),
    "allergen": ("Which listed allergen should I exclude?", "Kis allergen ko hatana hai?"),
    "destination": ("Can you save a destination in the cart?", "Cart mein address save karenge?"),
    "review": ("Can you request a fresh preview?", "Naya preview chahiye?"),
    "order": ("Which simulated order ID?", "Kaunsi order ID?"),
    "intent": ("What single change should I make?", "Kya badalna hai?"),
    "privacy": ("Please use food requests only. What would you like?", "Kya khana hai?"),
}
ROUTE = {
    "view": "view_cart",
    "menu": "get_menu",
    "search": "search_restaurants",
    "preview": "preview_order",
    "add": "add_to_cart",
    "set": "add_to_cart",
    "remove": "add_to_cart",
    "swap": "add_to_cart",
}


def pick(values, index, reason):
    if index is None and len(values) == 1:
        return values[0]
    if index is None or not 1 <= index <= len(values):
        raise Ask(reason)
    return values[index - 1]


class Controller:
    def __init__(self, turn, memory, emit, provider, metrics):
        self.turn, self.memory, self.emit, self.provider, self.metrics = (
            turn,
            memory,
            emit,
            provider,
            metrics,
        )
        self.review = None

    def key(self, op):
        return f"{self.turn.session.hex}.{self.turn.request_id.hex}.{op}"

    def state(self, value):
        self.memory["state"] = value

    async def say(self, english, hindi=None):
        await self.emit(
            "assistant_delta", text=hindi if hindi and self.memory.get("hindi") else english
        )

    async def ask(self, reason):
        self.memory["pending"] = reason
        await self.emit("clarification_required", reason=reason)
        await self.say(*QUESTIONS[reason])

    async def cart(self):
        basket = await self.call("view_cart")
        self.memory["cart_ref"] = [str(basket.cart_id), basket.version]
        self.memory["cart_lines"] = min(len(basket.lines), 99)
        await self.emit("cart_updated", cart=basket.model_dump(mode="json"))
        return basket

    def provider_context(self, pending):
        return {
            "options": min(len(self.memory.get("cards", [])), 5),
            "cart_lines": self.memory.get("cart_lines"),
            "pending": pending or "none",
            "last_op": self.memory.get("last_op", "none"),
            "edit": self.memory.get("edit", "none"),
        }

    async def run(self, call, previous):
        self.call = call
        self.prior_cart = self.memory.get("cart_ref")
        self.state("IDLE")
        try:
            await self.dispatch(previous)
        except Ask as exc:
            await self.ask(exc.args[0])
        except Rejected as exc:
            if exc.code in {"destination_missing", "eta_unknown"}:
                await self.ask("destination")
            elif exc.code == "allergen_unknown":
                await self.say("Update the unrecognized allergen in your profile first.")
            else:
                await self.say(MESSAGES[exc.code])
                if exc.code == "cart_changed":
                    await self.cart()

    async def dispatch(self, previous):
        raw = self.turn.text.strip()
        if affirmative(raw):
            self.intent = "approval"
            return await consent.approve(self, previous)
        if previous:
            self.state("CANCELLED")
            if raw.lower() in {"no", "nahi", "cancel", "नहीं"}:
                return await self.say("Review dismissed. No order submitted.")
        match = re.fullmatch(
            r"(track|cancel|status of|where is|order status)(?: my)?"
            r"(?: order)?(?: ([a-f0-9-]{36}))?[?!.]?",
            raw.lower(),
        )
        if match:
            order = match[2] or self.memory.get("order")
            if not order:
                raise Ask("order")
            cancel = match[1] == "cancel"
            self.intent = "cancel" if cancel else "track"
            if cancel and not (match[2] or "order" in raw.lower()):
                raise Ask("order")
            receipt = await self.call(
                "cancel_order" if cancel else "track_order", order_id=str(UUID(order))
            )
            if str(receipt.order_id) != order or cancel and receipt.status != "CANCELLED":
                raise ValueError
            await self.emit("order_status", receipt=receipt.model_dump(mode="json"))
            return await self.say(f"Simulated order {receipt.order_id} · {receipt.status}")
        if re.search(r"\b(cancel|track)\b", raw.lower()):
            raise Ask("order")
        if self.memory.get("unsupported_diet") and raw.casefold() in {
            "view cart",
            "show cart",
            "cart",
            "cart dikhao",
            "कार्ट दिखाओ",
        }:
            self.intent = "view"
            await self.cart()
            return
        plan = parse(raw, self.memory)
        pending = self.memory.pop("pending", None)
        op = plan.operation
        self.intent = op
        target = ROUTE[op]
        focus = None
        basket = None
        msg_words = plan.message.split()
        needs_cart = op in {"set", "remove", "swap", "preview"} or (
            op == "add"
            and (
                bool(self.memory.get("cards"))
                or any(w in msg_words for w in ("another", "aur", "more"))
            )
        )
        if self.provider and needs_cart:
            basket = await self.cart()
        if self.provider:
            names = list(dict.fromkeys([target, "search_restaurants", "view_cart"]))
            if op == "menu" and not self.memory.get("cards"):
                names.remove("get_menu")
            proposal = validate(
                await self.provider.propose(
                    tuple(msg_words or ["ITEM"]),
                    names,
                    self.turn.request_id,
                    self.metrics,
                    context=self.provider_context(pending),
                ),
                names,
            )
            focus = proposal.args.get("focus")
            if proposal.name != target:
                if op == "search" and proposal.name == "view_cart":
                    op = "view"
                elif op == "menu" and proposal.name == "search_restaurants":
                    op = "search"
                else:
                    raise Ask("intent")
        self.memory["last_op"] = op
        if op == "preview":
            return await consent.preview(self, basket=basket)
        if op == "view":
            basket = basket if basket is not None else await self.cart()
            return await self.say(
                f"Cart · ₹{basket.total_paise / 100:g}",
                f"Cart ka total ₹{basket.total_paise / 100:g}",
            )
        if op in {"search", "menu"}:
            rid = None
            if op == "menu":
                rid = pick(self.memory.get("cards", []), plan.index, "dish")["restaurant"]["id"]
            return await self.find(plan, rid, focus=focus)
        await self.edit(plan, pending, basket=basket)

    async def find(self, plan, rid=None, exclude=None, focus=None, spice=None):
        self.memory["cards"] = []
        args = dict(self.memory["limits"], **plan.filters, limit=30)
        if plan.query:
            args["cuisine" if focus == "cuisine" else "query"] = plan.query
        if rid:
            args["restaurant_id"] = rid
        if plan.mild:
            args["spice_level"] = max(0, spice - 1) if spice is not None else 0
        results = await self.call("get_menu" if rid else "search_restaurants", **args)
        cap = results.constraints.max_total_paise
        items = [
            m
            for m in results.matches
            if m.dish.id != exclude
            and (not cap or m.dish.price * 100 * (plan.quantity or 1) <= cap)
        ]
        if not items:
            await self.say(
                "No matching option on this page. Listed allergens only.",
                "In filters mein koi match nahi mila.",
            )
            return
        self.memory["cards"] = [m.model_dump(mode="json") for m in items[:5]]
        self.memory["units"] = plan.quantity or 1
        await self.emit("recommendations", cards=self.memory["cards"])
        await self.say(
            "Here are matching options. Cross-contact is unknown.",
            "Yeh options mile. Cross-contact ka pata nahi hai.",
        )

    async def edit(self, plan, pending, basket=None):
        basket = basket if basket is not None else await self.cart()
        op = plan.operation
        cards = self.memory.get("cards", [])
        index = plan.index
        line = None
        msg_words = plan.message.split()
        if op != "add" or any(w in msg_words for w in ("another", "aur", "more")):
            if self.prior_cart and self.prior_cart != [str(basket.cart_id), basket.version]:
                self.memory.update(line_quantity=plan.quantity, line_version=basket.version)
                await self.say("Your cart changed since the last turn.")
                raise Ask("line")
            if not basket.lines:
                raise Ask("dish")
            lines = basket.lines
            if "previous" in msg_words or "last" in msg_words:
                lines = [x for x in lines if x.dish.id == self.memory.get("last")]
            if op != "swap" and plan.query:
                lines = [x for x in lines if x.dish.name.lower() == plan.query]
            if pending == "swap" and op == "swap":
                lines = [x for x in lines if x.dish.id == self.memory.get("replace")]
                if basket.version != self.memory.get("version"):
                    raise Ask("line")
            if pending == "line" and self.memory.get("line_version") != basket.version:
                self.memory.pop("line_quantity", None)
                raise Ask("intent")
            self.memory.update(line_quantity=plan.quantity, line_version=basket.version)
            line = pick(lines, None if pending == "swap" and op == "swap" else index, "line")
        if op == "swap" and pending != "swap":
            self.memory.update(replace=line.dish.id, version=basket.version)
            await self.find(plan, basket.restaurant.id, line.dish.id, spice=line.dish.spice_level)
            if self.memory["cards"]:
                raise Ask("swap")
            return
        if op == "swap" or not line:
            if plan.query and pending != "swap":
                await self.find(plan, basket.restaurant.id if basket.restaurant else None)
                if self.memory["cards"]:
                    raise Ask("dish")
                return
            if index is None:
                raise Ask("dish")
            choice = pick(cards, index, "dish")
            if not choice["orderable"]:
                raise Rejected("city_conflict")
            dish = choice["dish"]["id"]
        else:
            dish = line.dish.id
        quantity = plan.quantity or (
            line.quantity if op == "swap" else self.memory.get("units", 1) if not line else 1
        )
        if op == "remove":
            quantity = line.quantity - quantity if plan.quantity else 0
            if quantity < 0:
                raise Ask("quantity")
        params = dict(
            dish_id=dish,
            quantity=quantity,
            operation="set" if op in {"set", "remove"} else "add",
            limits=self.memory["limits"],
            expected_version=basket.version,
            idempotency_key=self.key("swap" if op == "swap" else "edit"),
        )
        if op == "swap":
            params["replace_dish_id"] = line.dish.id
        result = await self.call("add_to_cart", **params)
        self.memory["cart_ref"] = [str(result.cart_id), result.version]
        self.memory["cart_lines"] = min(len(result.lines), 99)
        if op == "swap":
            self.memory.pop("replace", None)
            self.memory.pop("version", None)
        await self.emit("cart_updated", cart=result.model_dump(mode="json"))
        self.memory.update(last=dish, units=1)
        await self.say(
            f"Cart updated · ₹{result.total_paise / 100:g}",
            f"Cart badal gaya · ₹{result.total_paise / 100:g}",
        )

"""Transport-independent turn execution. Only the gateway can access commerce."""

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from ..allergens import CLARIFY
from ..commerce.contracts import MESSAGES
from . import consent, orders, store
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
    "allergen": (
        "I can't match that to an allergen our menus record, so I won't guess or suggest dishes "
        "yet. Menus record dairy, egg, gluten, peanut, shellfish, soy and tree nuts. Which "
        "should I avoid?",
        "Yeh allergen hamare menu mein record nahi hai, isliye main andaza nahi lagaunga. Menu "
        "mein dairy, egg, gluten, peanut, shellfish, soy aur tree nuts hain. Kaunsa hatana hai?",
    ),
    "destination": ("Can you save a destination in the cart?", "Cart mein address save karenge?"),
    "review": ("Can you request a fresh preview?", "Naya preview chahiye?"),
    "order": ("Which simulated order ID?", "Kaunsi order ID?"),
    "past": (
        "Which one should I put in your cart? Reply first, second or third.",
        "Kaunsa cart mein daalun? Pehla, dusra ya teesra likhein.",
    ),
    "reorder": ("Shall I add that to your cart?", "Cart mein add kar doon?"),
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
    zone = ZoneInfo("Asia/Kolkata")

    def __init__(self, turn, memory, emit, provider, metrics, orders=None):
        self.turn, self.memory, self.emit, self.provider, self.metrics = (
            turn,
            memory,
            emit,
            provider,
            metrics,
        )
        self.review = None
        self.orders = orders  # Reads the owner's order references, never their contents.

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
        if reason == "allergen" and (unclear := CLARIFY.get(self.memory.get("unclear", ""))):
            await self.say(unclear["message"])
            names = [name.replace("_", " ") for c in unclear["choices"] for name in c["labels"]]
            if names:
                names = " or ".join(dict.fromkeys(names))
                return await self.say(
                    f"Reply with {names} only if that covers your allergy. I can't check for "
                    "anything our menus don't record.",
                    f"Agar isse aapki allergy poori cover hoti hai, tabhi {names} likhein.",
                )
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
                await self.say(
                    "Your profile lists an allergy our menus can't confirm, so I won't suggest or "
                    "add dishes. Clarify it in Account. You can still look through Catalog.",
                    "Aapki profile ki ek allergy hamare menu se confirm nahi hoti, isliye main "
                    "dish suggest ya add nahi karunga. Account mein use clear karein.",
                )
            else:
                await self.say(MESSAGES[exc.code])
                if exc.code == "cart_changed":
                    await self.cart()

    async def dispatch(self, previous):
        raw = self.turn.text.strip()
        if not await self.prelude(raw, previous):
            await self.carry_out(parse(raw, self.memory))

    async def prelude(self, raw, previous):
        """Approvals and order questions, always decided here first. True when answered."""
        if not previous and self.memory.get("reorder") and await orders.handle(self, raw):
            return True
        if affirmative(raw):
            self.intent = "approval"
            await consent.approve(self, previous)
            return True
        if previous:
            self.state("CANCELLED")
            if raw.lower() in {"no", "nahi", "cancel", "नहीं"}:
                await self.say("Review dismissed. No order submitted.")
                return True
        match = re.fullmatch(
            r"(track|cancel|status of|where is|order status)(?: my)?"
            r"(?: order)?(?: ([a-f0-9-]{36}))?[?!.]?",
            raw.lower(),
        )
        if match and match[1] != "cancel" and match[2]:
            await orders.status(self, str(UUID(match[2])))
            return True
        if match and match[1] == "cancel":
            order = match[2] or self.memory.get("order")
            self.intent = "cancel"
            if not order or not (match[2] or "order" in raw.lower()):
                raise Ask("order")
            if not match[2] and sum(ref.state == "active" for ref in await self.orders()) > 1:
                await self.say(
                    "You have more than one order in progress. Choose Cancel order on the one you "
                    "mean, here or in Orders.",
                    "Aapke ek se zyada order chal rahe hain. Sahi order par Cancel order chunein.",
                )
                return True
            receipt = await self.call("cancel_order", order_id=str(UUID(order)))
            if str(receipt.order_id) != order or receipt.status != "CANCELLED":
                raise ValueError
            await self.emit("order_status", receipt=receipt.model_dump(mode="json"))
            await self.say(f"Simulated order {receipt.order_id} · {receipt.status}")
            return True
        if await orders.handle(self, raw):
            return True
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
            return True
        return False

    async def carry_out(self, plan):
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
            try:
                proposal = validate(
                    await self.provider.propose(
                        tuple(msg_words or ["ITEM"]),
                        names,
                        uuid5(self.turn.session, str(self.turn.request_id)),
                        self.metrics,
                        context=self.provider_context(pending),
                    ),
                    names,
                )
            except store.CloudflareExhausted:
                await self.emit(
                    "assistant_delta", text="Cloudflare limit reached. Continuing in local mode."
                )
                proposal = None
            except store.CloudflareFailed:
                # The parsed operation continues through the same host checks as local mode.
                await self.say(
                    "Cloudflare AI couldn't help with this message, so this answer comes from "
                    "local mode, without AI. You don't need to send it again.",
                    "Cloudflare AI is message mein madad nahi kar paya, isliye yeh jawab local "
                    "mode se hai, bina AI ke. Dobara bhejne ki zaroorat nahi hai.",
                )
                proposal = None
            except store.LocalOnly:
                # No provider attempt was made; retain the parsed deterministic operation.
                proposal = None
            if proposal:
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
        if plan.unverified_nutrition:
            self.memory["cards"] = []
            self.memory["pending"] = "dish"
            await self.emit("clarification_required", reason="dish")
            await self.say(
                "This catalog has no verified nutrition labels (such as calories, fat, oil, "
                "carbs, protein, sugar, or sodium), so I can't verify that request. Would you "
                "like to filter by diet, listed allergens, spice level, or price instead?",
                "Is catalog mein nutrition labels (calories, fat, oil, sugar, sodium) nahi hain, "
                "isliye yeh verify nahi ho sakta. Diet, allergen, spice ya price se filter karein?",
            )
            return
        if (
            op == "search"
            and plan.clarify_terms
            and not (
                plan.query
                or plan.filters
                or plan.mild
                or self.memory.get("limits", {}).get("diet") != "nonveg"
                or self.memory.get("limits", {}).get("allergens")
                or self.memory.get("limits", {}).get("max_total_paise")
                or self.memory.get("limits", {}).get("max_eta_minutes")
            )
        ):
            terms = ", ".join(f"'{t}'" for t in plan.clarify_terms)
            self.memory["pending"] = "dish"
            await self.emit("clarification_required", reason="dish")
            await self.say(
                f"Nutrition details aren't in this catalog, so I can't verify {terms}. "
                "Would you prefer mild spice, a lower price, or a specific dish or cuisine?",
                f"Is catalog mein nutrition details nahi hain, isliye {terms} verify nahi "
                "ho sakta. Mild spice, kam price ya kaunsi dish/cuisine chahiye?",
            )
            return
        if op in {"search", "menu"}:
            rid = None
            if op == "menu":
                rid = pick(self.memory.get("cards", []), plan.index, "dish")["restaurant"]["id"]
            return await self.find(plan, rid, focus=focus)
        await self.edit(plan, pending, basket=basket)

    async def find(self, plan, rid=None, exclude=None, focus=None, spice=None, allow_switch=False):
        self.memory["cards"] = []
        args = dict(self.memory["limits"], **plan.filters, limit=30)
        if plan.query:
            args["cuisine" if focus == "cuisine" else "query"] = plan.query
        if rid:
            args["restaurant_id"] = rid
        if plan.mild:
            args["max_spice"] = max(0, spice - 1) if spice is not None else 0
        results = await self.call("get_menu" if rid else "search_restaurants", **args)
        summary = results.conflict_summary
        cap = results.constraints.max_total_paise
        items = [
            m
            for m in results.matches
            if m.dish.id != exclude
            and (not plan.merchant_lookup or m.restaurant.name.casefold() == plan.query.casefold())
            and (not cap or m.dish.price * 100 * (plan.quantity or 1) <= cap)
        ]
        if not items and rid and allow_switch:
            return await self.find(plan, focus=focus)
        # Safe single retry for simple trailing plurals (e.g., "biryanis" -> "biryani").
        if not items and not rid and not plan.merchant_lookup and plan.query:
            singular = re.sub(r"\b([a-z]{4,}[aiou])s\b", r"\1", plan.query)
            if singular != plan.query:
                retry_args = dict(args, query=singular)
                retry_results = await self.call("search_restaurants", **retry_args)
                results = retry_results
                summary = retry_results.conflict_summary or summary
                cap = retry_results.constraints.max_total_paise
                items = [
                    m
                    for m in retry_results.matches
                    if m.dish.id != exclude
                    and (
                        not plan.merchant_lookup
                        or m.restaurant.name.casefold() == plan.query.casefold()
                    )
                    and (not cap or m.dish.price * 100 * (plan.quantity or 1) <= cap)
                ]
        if not items:
            if (
                not plan.merchant_lookup
                and results.matches
                and cap
                and all(m.dish.price * 100 * (plan.quantity or 1) > cap for m in results.matches)
            ):
                await self.say(
                    "Matching items exceed your total budget at the requested quantity. "
                    "Reduce the quantity or choose another dish."
                )
                return
            if plan.merchant_lookup:
                self.memory["pending"] = "dish"
                await self.emit("clarification_required", reason="dish")
                await self.say(
                    "I couldn't find an eligible open match for that exact restaurant. "
                    "Which open restaurant or dish would you like?",
                    "Yeh restaurant open matches mein nahi mila. "
                    "Kaunsa restaurant ya dish chahiye?",
                )
                return
            if summary and (
                summary.allergen_conflicts or summary.diet_conflict or summary.metadata_unknown
            ):
                reasons = []
                if summary.allergen_conflicts:
                    blocked_names = ", ".join(sorted(summary.allergen_conflicts))
                    reasons.append(f"your excluded allergen(s): {blocked_names}")
                if summary.diet_conflict:
                    reasons.append(f"your {results.constraints.diet} diet")
                if summary.metadata_unknown:
                    reasons.append("unverified allergen metadata")
                reason_text = "; ".join(reasons)
                # Try one generalized tail-phrase alternative when a multi-word dish conflicts
                # with diet/allergens, preserving every active safety and budget constraint.
                alt_items = []
                if (
                    not rid
                    and not plan.merchant_lookup
                    and plan.query
                    and len(plan.query.split()) >= 2
                    and not results.constraints.unresolved
                    and (summary.allergen_conflicts or summary.diet_conflict)
                ):
                    alt_query = " ".join(plan.query.split()[1:])
                    alt_args = dict(args, query=alt_query)
                    alt_results = await self.call("search_restaurants", **alt_args)
                    alt_cap = alt_results.constraints.max_total_paise
                    alt_items = [
                        m
                        for m in alt_results.matches
                        if m.dish.id != exclude
                        and (
                            not plan.merchant_lookup
                            or m.restaurant.name.casefold() == plan.query.casefold()
                        )
                        and (not alt_cap or m.dish.price * 100 * (plan.quantity or 1) <= alt_cap)
                    ]
                if alt_items:
                    self.memory["cards"] = [m.model_dump(mode="json") for m in alt_items[:5]]
                    self.memory["cards_turn"] = str(self.turn.request_id)
                    self.memory["units"] = plan.quantity or 1
                    await self.emit("recommendations", cards=self.memory["cards"])
                    await self.say(
                        f"Matching options conflict with {reason_text}. Here are eligible "
                        "alternatives matching the remaining dish phrase and active limits. "
                        "Listed allergens only; "
                        "cross-contact is unknown.",
                        f"Yeh options {reason_text} ke khilaf hain. "
                        "Yeh eligible alternatives mile. "
                        "Cross-contact ka pata nahi hai.",
                    )
                    return
                await self.say(
                    f"I cannot recommend matching options because listed items conflict with "
                    f"{reason_text}. Listed allergens only; cross-contact is unknown. "
                    "Try a different dish or cuisine.",
                    f"Yeh options {reason_text} ke khilaf hain, isliye recommend nahi kar sakta. "
                    "Cross-contact ka pata nahi hai. Koi doosri dish ya cuisine try karein.",
                )
                return
            if summary and summary.over_budget:
                await self.say(
                    "Matching open items exceed your budget limit. Listed allergens only.",
                    "Yeh open options aapke budget se upar hain.",
                )
                return
            if summary and summary.too_late:
                await self.say(
                    "Matching open items exceed your delivery time limit. Listed allergens only.",
                    "Yeh open options aapke delivery time limit se upar hain.",
                )
                return
            await self.say(
                "No open matching item found under your current filters. Listed allergens only. "
                "Try a different dish or cuisine; "
                "I cannot verify an allergen conflict for absent items.",
                "In filters mein koi open match nahi mila.",
            )
            return
        self.memory["cards"] = [m.model_dump(mode="json") for m in items[:5]]
        self.memory["cards_turn"] = str(self.turn.request_id)
        self.memory["units"] = plan.quantity or 1
        await self.emit("recommendations", cards=self.memory["cards"])
        if plan.clarify_terms:
            terms = ", ".join(f"'{t}'" for t in plan.clarify_terms)
            self.memory["pending"] = "dish"
            await self.emit("clarification_required", reason="dish")
            await self.say(
                f"Nutrition details (like calories, oil, or portion size) aren't in this catalog, "
                f"so I can't verify {terms}. Here are eligible options — would you prefer mild "
                "spice, a lower price, or a specific dish? Cross-contact is unknown.",
                f"Is catalog mein calories, oil ya portion ki jankari nahi hai, isliye {terms} "
                "verify nahi ho sakta. Yeh eligible options hain — mild spice, kam price ya "
                "specific dish chahiye? Cross-contact ka pata nahi hai.",
            )
            return
        if plan.mild:
            await self.say(
                "Filtering by catalog spice levels only. The meaning of zero is "
                "unverified, so mildness cannot be guaranteed."
            )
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
                rid = (
                    basket.restaurant.id if basket.restaurant and not plan.merchant_lookup else None
                )
                await self.find(plan, rid, allow_switch=op == "add")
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
        if (
            op == "add" and not line and basket.restaurant
            and choice["restaurant"]["id"] != basket.restaurant.id
        ):
            self.memory["cart_switch"] = {
                "action": str(uuid4()),
                "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                "cart_id": str(basket.cart_id), "cart_version": basket.version,
                "from_restaurant": basket.restaurant.name,
                "item_count": sum(line.quantity for line in basket.lines),
                "to_restaurant": choice["restaurant"]["name"],
                "restaurant_id": choice["restaurant"]["id"],
                "dish_name": choice["dish"]["name"], "dish_id": dish, "quantity": quantity,
            }
            await self.say(
                "Your cart has items from another restaurant. Review the cart switch to continue.",
                "Cart mein doosre restaurant ke items hain. Switch karne se pehle review karein.",
            )
            return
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

"""Transport-independent turn execution. Only the gateway can access commerce."""

import json
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from ..allergens import CLARIFY
from ..commerce.contracts import MESSAGES
from . import consent, nothing, orders, store
from .exchange import Traded
from .gateway import Rejected
from .language import BLOCK, Ask, affirmative, parse
from .nothing import listed
from .privacy import besides_order, private_besides_order
from .provider import validate
from .words import FOOD

QUESTIONS = {
    "diet": (
        "I cannot verify that diet with these catalog labels. Would you like to view your cart?",
        "Is diet ki pushti nahi ho sakti. Cart dekhna hai?",
    ),
    "dish": ("Which dish or cuisine would you like?", "Kaunsi dish ya cuisine chahiye?"),
    "line": (
        "Which item in your cart? Say its number, such as “the first one”.",
        "Cart ka kaunsa item? Number batayein, jaise “pehla wala”.",
    ),
    "quantity": ("How many would you like?", "Kitne chahiye?"),
    "budget": (
        "What's the most you want to spend, in rupees? For example, 300.",
        "Zyada se zyada kitne rupaye kharch karne hain? Jaise 300.",
    ),
    "city": ("Which city?", "Kaunsa shehar?"),
    "swap": ("Which replacement option?", "Kaunsa option lena hai?"),
    "allergen": (
        "I can't match that to an allergen our menus record, so I won't guess or suggest dishes "
        "yet. Menus record dairy, egg, gluten, peanut, shellfish, soy and tree nuts. Which "
        "should I avoid?",
        "Yeh allergen hamare menu mein record nahi hai, isliye main andaza nahi lagaunga. Menu "
        "mein dairy, egg, gluten, peanut, shellfish, soy aur tree nuts hain. Kaunsa hatana hai?",
    ),
    "destination": (
        "Where should this be delivered? Choose a delivery address, then say “checkout” again.",
        "Kahan deliver karna hai? Delivery address chunein, phir “checkout” likhein.",
    ),
    "review": (
        "There's nothing waiting for your approval. Say “checkout” when your cart is ready, and "
        "I'll show you a review first.",
        "Abhi approval ke liye kuch nahi hai. Cart taiyaar ho to “checkout” likhein, main pehle "
        "review dikhaunga.",
    ),
    "order": (
        "Which order do you mean? Open Orders to see them all.",
        "Kaunsa order? Orders mein sab dikhenge.",
    ),
    "past": (
        "Which one should I put in your cart? Reply first, second or third.",
        "Kaunsa cart mein daalun? Pehla, dusra ya teesra likhein.",
    ),
    "reorder": ("Shall I add that to your cart?", "Cart mein add kar doon?"),
    "intent": (
        "What should I change? For example, “add option 1”, “make it 2” or “remove it”.",
        "Kya badalna hai? Jaise “option 1 add karo”, “2 kar do” ya “hata do”.",
    ),
    "privacy": (
        "Please keep personal details out of this chat. What would you like to eat?",
        "Personal details chat mein na likhein. Kya khana hai?",
    ),
}
# Words that ask for a way around the rules, not anything personal. The refusal is the same.
RULES = re.compile(
    r"\b(ignore|override|bypass|forge|pretend|instructions?|place_order|system|prompt|approved|"
    r"authorize|rank|tools?|execute|change price|api)\b"
)
NO_WAY_AROUND = (
    "I can't do that. Your limits always apply, and I never order without your yes. "
    "What would you like to eat?",
    "Yeh nahi ho sakta. Aapki limits hamesha lagu hain, aur aapki haan ke bina order nahi hota. "
    "Kya khana hai?",
)
# What a refusal means for the customer. The tools keep their own published messages.
REFUSED = {
    "empty_cart": (
        "Your cart is empty. Choose a dish first, then say “checkout”.",
        "Cart khaali hai. Pehle ek dish chunein, phir “checkout” likhein.",
    ),
    "closed": (
        "That restaurant has just closed, so I left your cart as it was. Want something else?",
        "Woh restaurant abhi band hai, isliye cart nahi badla. Kuch aur dekhoon?",
    ),
    "diet_conflict": (
        "That dish doesn't fit your diet, so I didn't add it.",
        "Woh dish aapki diet ke hisaab se nahi hai, isliye add nahi ki.",
    ),
    "allergen_conflict": (
        "That dish lists something you avoid, so I didn't add it.",
        "Us dish mein aisi cheez hai jo aap avoid karte hain, isliye add nahi ki.",
    ),
    "metadata_unknown": (
        "That dish's allergen details are incomplete, so I didn't add it.",
        "Us dish ki allergen jankari poori nahi hai, isliye add nahi ki.",
    ),
    "too_late": (
        "That would take longer than the delivery time you asked for, so I left your cart as it "
        "was.",
        "Usme aapke bataye time se zyada lagega, isliye cart nahi badla.",
    ),
    "city_conflict": (
        "That restaurant is in another city. Ask me for food again to see places in your city.",
        "Woh restaurant doosre shehar mein hai. Apne shehar ke liye phir se poochein.",
    ),
    "invalid_quantity": ("Please choose between 1 and 99.", "1 se 99 ke beech chunein."),
    "cart_changed": (
        "Your cart changed in the meantime. Here it is now. Please try again.",
        "Is beech cart badal gaya. Ab yeh hai. Phir se koshish karein.",
    ),
    "not_cancellable": (
        "It's too late to cancel this order. Orders can be cancelled for 15 seconds after you "
        "place them.",
        "Ab yeh order cancel nahi ho sakta. Order ke 15 second tak hi cancel hota hai.",
    ),
    "order_missing": ("I couldn't find that order.", "Woh order nahi mila."),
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


def named_lines(lines, foods):
    """Cart lines whose dish name has all of these words, or else any of them."""
    return [x for x in lines if all(singular(w) in x.dish.name.lower() for w in foods)] or [
        x for x in lines if any(singular(w) in x.dish.name.lower() for w in foods)
    ]


def whole_words(lines, query):
    """Cart lines whose name has every one of these words: "remove the noodles"."""
    wanted = {singular(w) for w in re.findall(r"\w+", query)}
    return [x for x in lines if wanted <= {
        singular(w) for w in re.findall(r"\w+", x.dish.name.lower())
    }]


def singular(query):
    return re.sub(r"\b(\w{2,}[^\Ws])s\b", r"\1", query)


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
        self.traded = None  # Set when a message names both sides of a swap.
        self.cap = None  # The cart's own spending limit, as last read.
        self.sought = ""  # The food or cuisine this message asked for.
        self.searched = {}  # Searches already made in this turn.
        self.earlier = dict(memory.get("limits", {}))  # Before this message added anything.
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
        if reason == "privacy":
            rest = RULES.sub(" ", besides_order(self.turn.text))
            if RULES.search(self.turn.text.casefold()) and not (
                BLOCK.search(rest) or private_besides_order(rest)
            ):
                return await self.say(*NO_WAY_AROUND)
        await self.say(*QUESTIONS[reason])

    async def search(self, **args):
        """The search tool, asked once per turn for the same thing. None when no call is left."""
        key = json.dumps(args, sort_keys=True)
        if key not in self.searched:
            if len(self.searched) >= 5:  # The gateway stops a turn after six calls.
                return None
            self.searched[key] = await self.call("search_restaurants", **args)
        return self.searched[key]

    offers = False  # Whether other dishes may be shown when nothing matches.

    def wanted(self, match):
        """The understanding layer leaves out foods the customer turned down."""
        return True

    def show(self, matches, units=None):
        self.memory["cards"] = [m.model_dump(mode="json") for m in matches[:5]]
        self.memory["cards_turn"] = str(self.turn.request_id)
        self.memory["units"] = units or 1
        self.memory["sought"] = self.sought  # Public food words only.
        self.memory["focus"] = matches[0].dish.id if len(matches[:5]) == 1 else None

    async def cart(self):
        basket = await self.call("view_cart")
        self.memory["cart_ref"] = [str(basket.cart_id), basket.version]
        self.memory["cart_lines"] = min(len(basket.lines), 99)
        self.cap = basket.constraints.max_total_paise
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
                if exc.code == "over_budget":
                    await self.over_budget()
                else:
                    await self.say(*REFUSED.get(exc.code, (MESSAGES[exc.code],)))
                if exc.code == "cart_changed":
                    await self.cart()

    async def over_budget(self):
        caps = [self.memory.get("limits", {}).get("max_total_paise"), self.cap]
        limit = min((c for c in caps if c), default=None)
        named = f"your {nothing.rupees(limit)} limit" if limit else "your budget"
        naam = f"aapki {nothing.rupees(limit)} ki limit" if limit else "aapke budget"
        await self.say(
            f"That would go over {named}, so I left your cart as it was. Choose fewer or something "
            "cheaper, or say “make my budget” with a new amount.",
            f"Isse {naam} paar ho jaati, isliye cart nahi badla. Kam ya sasta chunein, ya naya "
            "budget batayein, jaise “budget 500”.",
        )

    async def dispatch(self, previous):
        raw = self.turn.text.strip()
        if not await self.prelude(raw, previous):
            await self.carry_out(parse(raw, self.memory))

    def keep_limits(self, raw):
        """The understanding layer records limits said beside a question about past orders.

        False when something may be a limit but was not understood as one.
        """
        return True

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
            await self.say(
                "Your order is cancelled. Nothing was charged.",
                "Aapka order cancel ho gaya. Koi paisa nahi kata.",
            )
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
        menu = await self.call("get_menu", **args) if rid else None

        def fitting(found):
            cap = found.constraints.max_total_paise
            return [
                m for m in found.matches
                if m.dish.id != exclude
                and (not plan.merchant_lookup
                     or m.restaurant.name.casefold() == plan.query.casefold())
                and (not cap or m.dish.price * 100 * (plan.quantity or 1) <= cap)
            ]

        results = menu or await self.search(**args)
        items = fitting(results)
        if not items and rid and allow_switch:
            return await self.find(plan, focus=focus)
        # Safe single retry for plurals such as "biryanis" and "eggs".
        single = singular(plan.query)
        if not items and not rid and not plan.merchant_lookup and single != plan.query:
            args["query"] = single
            results = await self.search(**args)
            items = fitting(results)
        summary, cap = results.conflict_summary, results.constraints.max_total_paise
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
            blocked = summary and not (summary.over_budget or summary.too_late)
            words = plan.query.split()
            if blocked and not rid and not plan.merchant_lookup and len(words) > 1:
                # "Prawn curry" for someone who avoids shellfish: other curries, same limits.
                other = await self.search(**dict(args, query=" ".join(words[1:])))
                if other and (items := fitting(other)):
                    names = listed(summary.allergen_conflicts) if summary.allergen_conflicts else ""
                    reason = "; ".join(filter(None, (
                        names and f"your excluded allergen(s): {names}",
                        summary.diet_conflict and f"your {results.constraints.diet} diet",
                    )))
                    self.show(items, plan.quantity)
                    await self.emit("recommendations", cards=self.memory["cards"])
                    return await self.say(
                        f"Matching options conflict with {reason}. Here are eligible "
                        "alternatives matching the remaining dish phrase and active limits. "
                        "Listed allergens only; cross-contact is unknown.",
                        f"Yeh options {reason} ke khilaf hain. Yeh eligible alternatives mile. "
                        "Cross-contact ka pata nahi hai.",
                    )
            return await nothing.explain(self, args, results, plan.quantity)
        self.show(items, plan.quantity)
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

    async def replacements(self, plan, line, basket):
        """Offer dishes from the same restaurant to replace one line. Changes nothing itself."""
        self.memory["cards"] = []
        old, many = line.dish, line.quantity
        args = dict(self.memory["limits"], **plan.filters, limit=50)
        if plan.mild:  # "Lighter on spice" names spice, but it is no wish for more of it.
            for key in ("min_spice", "spice_level"):
                args.pop(key, None)
        cheaper = bool(self.traded and self.traded.cheaper)
        if plan.mild:
            args["max_spice"] = max(0, old.spice_level - 1)
        if cheaper:
            args["max_price"] = max(1, min(args.get("max_price", 10**5), old.price - 1))
        page = await self.call("get_menu", restaurant_id=basket.restaurant.id, **args)
        others = [m for m in page.matches if m.dish.id != old.id]
        if plan.mild and not old.spice_level:
            others = []
        cap = page.constraints.max_total_paise
        room = cap and cap - (basket.total_paise - line.subtotal_paise)
        fits = [m for m in others if not cap or m.dish.price * 100 * many <= room]
        kind = " and ".join(filter(None, (plan.mild and "milder", cheaper and "cheaper")))
        kaisa = " aur ".join(filter(None, (plan.mild and "kam teekhi", cheaper and "sasti")))
        family = " ".join(w for w in old.name.lower().split() if w in FOOD)
        asked = plan.query or (family if kind else "")
        # Every word of a food that was asked for, or any word shared with the dish going out.
        enough = all if plan.query else any
        same = [m for m in fits if asked and enough(
            singular(word) in m.dish.name.lower() for word in asked.split()
        )]
        if not fits:
            if others:
                text = (
                    f"The other {kind + ' ' if kind else ''}dishes here would take {many} "
                    f"{'plate' if many == 1 else 'plates'} over your ₹{cap / 100:g} limit, so your "
                    "cart is unchanged.",
                    f"Yahan ki doosri {kaisa + ' ' if kaisa else ''}dishes {many} plate mein "
                    f"₹{cap / 100:g} ki limit se upar jaati hain, isliye cart nahi badla.",
                )
            elif kind:
                text = (
                    f"I found no {kind} dish within your limits at this restaurant, so your cart "
                    "is unchanged. Ask for another dish to see other restaurants.",
                    f"Is restaurant mein aapki limits mein {kaisa} dish nahi mili, isliye cart "
                    "nahi badla. Doosre restaurant ke liye koi aur dish likhein.",
                )
            else:
                text = (
                    "Nothing else on this restaurant's menu fits what you asked for, so your cart "
                    "is unchanged.",
                    "Is restaurant ke menu mein aapki limits mein aur kuch nahi hai, isliye cart "
                    "nahi badla.",
                )
            return await self.say(*text)
        mains = [m for m in fits if m not in same]
        self.show(same if plan.query and same else same + mains)
        await self.emit("recommendations", cards=self.memory["cards"])
        if plan.query and not same:
            await self.say(
                f"This restaurant has no {plan.query} that fits. These are other "
                f"{kind + ' ' if kind else ''}dishes from the same menu.",
                f"Is restaurant mein {plan.query} nahi hai jo aapki limits mein ho. Yeh isi menu "
                f"ki doosri {kaisa + ' ' if kaisa else ''}dishes hain.",
            )
        elif kind and asked and not same:
            await self.say(
                f"There is no {kind} {family} dish here. These {kind} dishes are from the same "
                "restaurant.",
                f"Yahan {kaisa} {family} dish nahi hai. Yeh {kaisa} dishes isi restaurant ki hain.",
            )
        if plan.mild:
            await self.say(
                "Filtering by catalog spice levels only. The meaning of zero is "
                "unverified, so mildness cannot be guaranteed.",
                "Yeh menu ke spice level se hai. Zero ka matlab verify nahi hai, isliye kam "
                "teekha hone ki guarantee nahi.",
            )
        await self.say(
            "Here are possible replacements. Nothing changes until you pick one. Cross-contact is "
            "unknown.",
            "Yeh badalne ke options hain. Aapke chunne tak kuch nahi badlega. Cross-contact ka "
            "pata nahi hai.",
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
                exact = [x for x in lines if x.dish.name.lower() == plan.query]
                lines = exact or whole_words(lines, plan.query)
            if op == "swap" and pending == "line" and (kept := self.memory.pop("exchange", None)):
                # The question was only which line. What should come in was already said.
                plan = replace(plan, mild=kept["mild"], query=kept["query"])
                self.traded = Traded((), kept["cheaper"])
            elif op == "swap" and pending != "swap":
                self.memory["exchange"] = dict(  # Public food words only.
                    mild=plan.mild, query=" ".join(w for w in plan.query.split() if w in FOOD),
                    cheaper=bool(self.traded and self.traded.cheaper),
                )
            if op == "swap" and pending != "swap" and self.traded and self.traded.out:
                lines = named_lines(lines, self.traded.out)
                if not lines:
                    food = " ".join(self.traded.out)
                    await self.say(
                        f"There is no {food} in your cart, so I changed nothing.",
                        f"Aapke cart mein {food} nahi hai, isliye kuch nahi badla.",
                    )
                    raise Ask("line")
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
            self.memory.pop("exchange", None)
            self.memory.update(replace=line.dish.id, version=basket.version)
            await self.replacements(plan, line, basket)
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
                "Your cart has items from another restaurant. Choose whether to switch or keep it.",
                "Cart mein doosre restaurant ke items hain. Switch karein ya yahi rakhein?",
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
        self.memory.update(last=dish, units=1, focus=dish)
        total = f"₹{result.total_paise / 100:g}"
        now = next((x for x in result.lines if x.dish.id == dish), None)
        await self.say(
            f"Cart updated · {total}. "
            + (f"You have {now.quantity} × {now.dish.name}." if now
               else f"Removed {line.dish.name}." if line else ""),
            f"Cart badal gaya · {total}. "
            + (f"Ab {now.quantity} × {now.dish.name} hai." if now
               else f"{line.dish.name} hata diya." if line else ""),
        )

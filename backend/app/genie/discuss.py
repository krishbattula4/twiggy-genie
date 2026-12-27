"""Talking about one dish across turns: questions, "that one", several picks at once.

The dish under discussion is remembered by its public ID only. Every write still goes through the
add_to_cart tool, which checks the diet, allergens, budget, restaurant and cart version again.
"""

import re
from contextlib import suppress
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from . import everyday, facts, orders, remarks
from .controller import Controller
from .gateway import Rejected
from .language import Ask, Plan, affirmative, parse
from .nothing import listed, rupees
from .picks import (
    Picks,
    after_aside,
    again_in_part,
    cleared,
    had_enough,
    mentioned,
    only_that_many,
    picks,
    placed_best,
    postponed,
    rather,
    same_again,
    spoken,
    taken_away,
    understood,
    without_apology,
    without_reason,
)
from .reader import Reading, bare, hungry, message, supposed
from .words import FOOD, GLUE, MEANINGS, YES

_AGREES = YES | GLUE | MEANINGS["thanks"] | frozenset("please add it that daal do de".split())


_BOTH = re.compile(
    r"^(?:(?:ok|okay|yes|haan|i want|i ll take|add|give me|then) )*"
    r"(?:both|dono|all|all of them|sab)"
    r"(?: (?:of them|please|pls|add|daal|de|do|kar|karo|chahiye))*\W*$"
)


class Discussing(Controller):
    between = None  # Two or more options named together in the turn before this one.

    def names(self):
        return [card["dish"]["name"] for card in self.memory.get("cards", [])]

    def look_at(self, dish_id):
        self.memory["focus"] = dish_id

    def focused(self):
        """The number of the shown option being talked about, or None."""
        ids = [card["dish"]["id"] for card in self.memory.get("cards", [])]
        focus = self.memory.get("focus")
        return ids.index(focus) + 1 if focus in ids else 1 if len(ids) == 1 else None

    def said(self, text, m):
        new = message(text)
        new.hindi = m.hindi
        return text, new

    def accepted(self, raw, m, previous):
        """ "Yes" straight after "Do you want this one?" answers that question and nothing else."""
        offer, self.between = self.memory.pop("offer", None), self.memory.pop("between", None)
        if not offer or previous or self.memory.get("doubt") or self.memory.get("need_budget"):
            return raw, m
        words = set(m.words)
        if not (affirmative(raw) or words & YES and words <= _AGREES) or m.asking or m.negative:
            return raw, m
        ids = [card["dish"]["id"] for card in self.memory.get("cards", [])]
        if offer["dish"] not in ids:
            return raw, m
        count = f"{offer['count']} of " if offer.get("count") else ""
        return self.said(f"add {count}option {ids.index(offer['dish']) + 1}", m)

    # Questions.

    async def discuss(self, raw, m, previous):
        """Answer a question about a dish or an order. True when that was all."""
        before = self.memory.pop("asked", None)
        text = spoken(m)
        if self.memory.get("doubt"):
            return False
        if everyday.next_step(m) or facts.bounds(m):
            return False
        if facts.recalls_limit(m) and await self.kept(m):
            return True
        limited = facts.stated(m)  # "Back in ten minutes, and I'm allergic to milk"
        if not limited and postponed(text):
            self.memory.pop("pending", None)
            await self.do_stay(None, m, None, None)
            return True
        if not limited and facts.about_ordering(text):
            self.intent = "talk"
            await self.say(
                "No. An order is placed only when you say yes to a review of it, and you can still "
                "change your mind before that. Say “checkout” to see the review.",
                "Nahi. Order tabhi hota hai jab aap uske review par haan kehte hain. Us se pehle "
                "sab badal sakte hain. Review ke liye “checkout” likhein.",
            )
            return True
        if not limited and facts.placed(" ".join(raw.casefold().split())):
            self.intent = "talk"
            if self.memory.get("order"):
                await orders.status(self)
                return True
            lines = self.memory.get("cart_lines")
            await self.say(
                "No, nothing is ordered yet. "
                + (
                    "Say “checkout” to review your cart. I order only after you confirm."
                    if lines
                    else "Your order starts once you confirm a review of your cart."
                ),
                "Nahi, abhi kuch order nahi hua. "
                + (
                    "Cart review karne ke liye “checkout” likhein. Aapki haan ke baad hi order "
                    "hoga."
                    if lines
                    else "Cart review karke haan kehne par hi order hota hai."
                ),
            )
            return True
        cards = self.memory.get("cards", [])
        lines = self.memory.get("cart_lines") or 0
        if not (cards or lines):
            return False
        names = self.names()
        question = facts.asked(m, names)
        if not question and before and not m.dish.replace(m.dish if self.named(m) else "", ""):
            question = self.again(before, raw, text)
        if not limited and facts.more_from(text) and await self.same_menu():
            return True
        if (
            not question
            or question.detail[:1] != facts.CONTACT
            and (len(set(m.unknown) - self.shown_words()) > 2)
        ):
            return False
        if question.about == "advice":
            return await self.advise(cards)
        numbers = mentioned(text, names, question.about == "compare")
        subject = await self.subject(question, text, m, numbers, cards, lines)
        if not subject and question.about == "time" and lines and not self.memory.get("order"):
            await self.do_cart(Reading("cart", True, "arrival"), m, None, None)
            return True
        if not subject:
            return False
        avoided = self.memory.get("limits", {}).get("allergens", [])
        self.intent = "talk"
        self.memory.pop("pending", None)
        self.memory["asked"] = [question.about, question.detail, question.most, question.low]
        if len(subject) == 1:
            self.look_at(subject[0]["dish"]["id"])
        elif question.most and question.about != "unrecorded":
            top = (
                facts.best(question, subject)
                if question.about in {"spice", "price", "time", "rating"}
                else []
            )
            if len(top) == 1:
                self.look_at(top[0]["dish"]["id"])
        await self.say(*facts.answer(question, subject, avoided))
        return True

    def shown_words(self):
        return {w for name in self.names() for w in name.casefold().split()}

    def named(self, m):
        return bool(set(m.dish.split()) & self.shown_words())

    @staticmethod
    def again(before, raw, text):
        """ "And the first?" repeats the question that was just answered."""
        words = text.split()
        if not ("?" in raw or words[:1] in (["and"], ["aur"], ["what"], ["how"])):
            return None
        rest = text.replace("?", " ").replace("what about", " ").replace("how about", " ")
        if picks(rest, [""] * 5) is None and not mentioned(rest, [""] * 5):
            return None
        about, detail, most, low = before
        detail = tuple(tuple(x) if isinstance(x, list) else x for x in detail)
        return facts.Asked(about, detail, False, low)

    async def subject(self, question, text, m, numbers, cards, lines):
        """The dishes a question is about, as shown cards. Empty when that is not clear."""
        if numbers:
            return [cards[n - 1] for n in numbers]
        if question.about == "compare" and not question.most:
            return cards[:5] if len(cards) > 1 and facts.everyone(text) else []
        focus = self.memory.get("focus")
        known = [card for card in cards if card["dish"]["id"] == focus]
        cart = facts.in_cart(text)
        if facts.foreign(m, self.names()) and not (lines or facts.points(text)):
            return []
        if not (facts.points(text) or cart) and len(m.words) > 6:
            return []
        if cards and not cart:
            if facts.everyone(text) and len(cards) > 1 and (question.most or not known):
                return cards[:5]
            if known and focus != self.memory.get("last"):
                return known
            if not lines:
                if question.about == "time" and not known and len(cards) > 1:
                    return []  # "How long will it take?" about nothing in particular.
                return known or cards[:5]
        if not lines:
            return []
        if question.about in {"price", "time"}:
            return []  # The cart's own total and delivery time answer these.
        basket = await self.cart()
        if not basket.lines:
            return known or []
        place = basket.restaurant.model_dump(mode="json")
        found = [
            {"dish": x.dish.model_dump(mode="json"), "restaurant": place} for x in basket.lines
        ]
        named = [
            x
            for x in found
            if set(m.dish.split()) & FOOD & set(x["dish"]["name"].casefold().split())
        ]
        if facts.foreign(m, [x["dish"]["name"] for x in found]):
            return []
        recent = [x for x in found if x["dish"]["id"] == (focus or self.memory.get("last"))]
        return named or (found if cart or facts.everyone(text) else recent or found)

    async def kept(self, m):
        """An allergy the customer asks about is one this chat or their profile already has."""
        basket = await self.cart()
        now = set(basket.constraints.allergens) | set(
            self.memory.get("limits", {}).get("allergens", [])
        )
        if not set(m.allergens) <= now:
            return False
        self.intent = "talk"
        names, naam = listed(sorted(set(m.allergens))), listed(sorted(set(m.allergens)), "aur")
        await self.say(
            f"Yes. I leave out every dish that lists {names}. A menu can miss something, and "
            "cross-contact is unknown, so check with the restaurant too.",
            f"Haan. {naam} wali koi dish nahi dikhata. Menu mein kuch chhoot sakta hai aur "
            "cross-contact ka pata nahi, isliye restaurant se bhi poochein.",
        )
        return True

    async def same_menu(self):
        """The menu of the restaurant being talked about."""
        focus = self.memory.get("focus")
        place = next(
            (
                c["restaurant"]["id"]
                for c in self.memory.get("cards", [])
                if c["dish"]["id"] == focus
            ),
            None,
        )
        if self.memory.get("cart_lines") and focus in {None, self.memory.get("last")}:
            basket = await self.cart()
            place = basket.restaurant.id if basket.restaurant else place
        if not place:
            return False
        self.intent = self.memory["last_op"] = "menu"
        self.memory.pop("pending", None)
        await self.find(Plan("menu", None, None, {}, "", False, False, ""), place)
        return True

    async def advise(self, cards):
        """Genie's own suggestion, with the recorded reason for it."""
        if not cards:
            return False
        self.intent = "talk"
        card = facts.recommended(cards)
        dish, place = card["dish"], card["restaurant"]
        self.look_at(dish["id"])
        self.memory["offer"] = {"dish": dish["id"]}
        self.memory.pop("pending", None)
        await self.say(
            f"I'd go with {dish['name']} from {place['name']}. It's the highest rated of these at "
            f"{dish['rating']:g}, and costs ₹{dish['price']}. Shall I add it?",
            f"Main {place['name']} ka {dish['name']} lunga. Inmein sabse zyada rating "
            f"{dish['rating']:g} hai, aur ₹{dish['price']} ka hai. Add kar doon?",
        )
        return True

    # Picks.

    def resolve(self, raw, m, reviewing=False):
        """(raw, m, picks to handle here). One clear pick becomes a plain order for that option."""
        cards = self.memory.get("cards", [])
        text = spoken(m)
        if cards and not any("dal" in name.casefold().split() for name in self.names()):
            text = re.sub(r"\bdal (?=do\b|de\b|dijiye\b|dena\b)", "daal ", text)
        pending = self.memory.get("pending")
        if self.memory.get("cart_lines"):
            if (rest := without_apology(text)) != text:
                raw, m = self.said(rest, m)
                text = spoken(m)
            if cleared(text):
                return *self.said("empty my cart", m), None
            if shorter := taken_away(text):
                raw, m = self.said(shorter, m)
                return raw, m, None
            rest = after_aside(text)
            if rest:
                new = message(rest)
                if (
                    remarks.finished(new)
                    or everyday.orders_now(new)
                    or (new.count and not new.dish and not new.unknown)
                ):
                    raw, m = self.said(rest, m)
                    text = spoken(m)
            if enough := only_that_many(text) or rather(text):
                return *self.said(f"make it {enough}", m), None
            shorter = without_reason(text)
            if shorter != text:
                return *self.said(shorter, m), None
            more = same_again(text) or again_in_part(text)
            if more and not m.asking:
                return *self.said("one more" if more == 1 else f"add {more} more", m), None
        if not cards or m.asking or supposed(m) or pending == "line":
            return raw, m, None
        chosen = placed_best(text.replace("?", " "), cards)
        found = understood(chosen, self.names())
        if found and spoken(m).replace("?", " ") != chosen and "option" in chosen and not (
            "option" in text or found.asked and "?" not in raw or found.instead
            or re.search(r"\bplates?\b", text)
        ):
            found = None  # "Top rated" and "sabse sasta" ask to see dishes. They order nothing.
        if not found and self.between and _BOTH.search(text):
            found = Picks(tuple((n, None) for n in self.between), asked=True)
        if not found or "?" in raw and not found.asked:
            return raw, m, None
        here = self.focused()
        items = [(n or here, count) for n, count in found.items]
        left = [n or here for n in found.left]
        if not all(n for n, _ in items) or len({n for n, _ in items}) != len(items):
            return raw, m, None
        trading = found.instead and (left or self.memory.get("cart_lines"))
        if found.either or len(items) > 1 or trading and pending != "swap":
            return raw, m, (items, left, found)
        number, count = items[0]
        pointed = found.items[0][0] is None
        if pointed and (reviewing or self.memory.get("cart_lines") and m.said("order")):
            return raw, m, None  # "Order it" is about the whole cart, never one more dish.
        dish = cards[number - 1]["dish"]["id"]
        if pointed and self.memory.get("cart_lines") and dish == self.memory.get("last"):
            return raw, m, None  # Already added. "Add it" is not a second plate.
        if bare(m) and m.index == number and not count:
            return raw, m, None
        if pending == "swap":
            return *self.said(f"option {number}", m), None
        if not (pointed or m.timed) and self.reads_the_same(m, number, count):
            return raw, m, None
        return *self.said(
            f"add {count} of option {number}" if count else f"add option {number}", m
        ), None

    def reads_the_same(self, m, number, count):
        """Whether the strict parser already hears this very pick. Then it keeps its own words."""
        try:
            plan = parse(self.strict(m), deepcopy(self.memory))
        except Ask:
            return False
        return bool(plan) and plan.operation == "add" and plan.index == number and (
            count in (None, plan.quantity)
        )

    def gate(self):
        """An unclear restriction stops every pick, exactly as it stops a search."""
        for flag, reason in (
            ("unknown", "allergen"),
            ("doubt", "allergen"),
            ("unsupported_diet", "diet"),
            ("need_budget", "budget"),
        ):
            if self.memory.get(flag):
                raise Ask(reason)

    async def take(self, chosen):
        """Add every picked dish, or none of them."""
        items, left, found = chosen
        cards = self.memory["cards"]
        self.gate()
        self.intent = "add"
        self.memory["edit"] = self.memory["last_op"] = "add"
        self.memory["pending"] = "dish"
        self.memory["between"] = [n for n, _ in items]
        if found.either:
            await self.emit("clarification_required", reason="dish")
            names = [f"{cards[n - 1]['dish']['name']} (option {n})" for n, _ in items]
            return await self.say(
                f"Which one: {listed(names, 'or')}? I haven't added anything yet.",
                f"Kaunsa: {listed(names, 'ya')}? Abhi kuch add nahi kiya.",
            )
        basket = await self.cart()
        picked = [(cards[n - 1], count) for n, count in items]
        if found.instead and len(picked) == 1:
            out = {cards[n - 1]["dish"]["id"] for n in left if n} or {self.memory.get("last")}
            out -= {picked[0][0]["dish"]["id"]}
            line = next((x for x in basket.lines if x.dish.id in out), None)
            if line:
                return await self.exchange_for(picked[0], line, basket)
        picked = [(card, count or 1) for card, count in picked]
        names = listed([card["dish"]["name"] for card, _ in picked])
        naam = listed([card["dish"]["name"] for card, _ in picked], "aur")
        none, kuch_nahi = (
            ("neither", "dono mein se koi")
            if len(picked) == 2
            else ("none of them", "koi bhi")
            if len(picked) > 2
            else ("nothing", "kuch")
        )
        limits = self.memory["limits"]
        for card, _ in picked:
            dish = card["dish"]
            bad = set(dish["allergens"] or []) & (
                set(limits.get("allergens", [])) | set(basket.constraints.allergens)
            )
            if bad:
                return await self.say(
                    f"{dish['name']} lists {listed(sorted(bad))}, which you avoid, so I added "
                    f"{none}. Tell me if you want the rest without it.",
                    f"{dish['name']} mein {listed(sorted(bad), 'aur')} listed hai, jo aap avoid "
                    f"karte hain, isliye {kuch_nahi} add nahi kiya. Baaki chahiye to batayein.",
                )
        places = {card["restaurant"]["id"]: card["restaurant"]["name"] for card, _ in picked}
        if len(places) > 1:
            await self.emit("clarification_required", reason="dish")
            return await self.say(
                f"{names} come from different restaurants: {listed(list(places.values()))}. A cart "
                f"holds one restaurant at a time, so I added {none}. Which one should I start "
                f"with?",
                f"{naam} alag restaurants se hain: {listed(list(places.values()), 'aur')}. Cart "
                f"mein ek hi restaurant ho sakta hai, isliye {kuch_nahi} add nahi kiya. Kaunsa "
                "pehle?",
            )
        total = sum(card["dish"]["price"] * 100 * count for card, count in picked)
        switching = basket.lines and basket.restaurant.id not in places
        full = total if switching else total + basket.total_paise
        caps = [c for c in (basket.constraints.max_total_paise, limits.get("max_total_paise")) if c]
        if caps and full > min(caps):
            return await self.say(
                f"{names} would bring your cart to {rupees(full)}, over your {rupees(min(caps))} "
                f"limit, so I added {none}. Choose one of them, or fewer plates.",
                f"{naam} se cart {rupees(full)} ho jayega, jo {rupees(min(caps))} ki limit se "
                f"zyada hai, isliye {kuch_nahi} add nahi kiya. Ek chunein ya kam plates.",
            )
        first, quantity = picked[0]
        dish = first["dish"]["id"]
        summary = listed([f"{count} × {card['dish']['name']}" for card, count in picked])
        self.memory.pop("pending", None)
        if switching:
            self.memory["cart_switch"] = {
                "action": str(uuid4()),
                "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                "cart_id": str(basket.cart_id),
                "cart_version": basket.version,
                "from_restaurant": basket.restaurant.name,
                "item_count": sum(line.quantity for line in basket.lines),
                "to_restaurant": first["restaurant"]["name"],
                "restaurant_id": first["restaurant"]["id"],
                "dish_name": first["dish"]["name"],
                "dish_id": dish,
                "quantity": quantity,
                "summary": summary,
                "items": {card["dish"]["id"]: count for card, count in picked},
            }
            return await self.say(
                "Your cart has items from another restaurant. Choose whether to switch or keep it.",
                "Cart mein doosre restaurant ke items hain. Switch karein ya yahi rakhein?",
            )
        more = [{"dish_id": c["dish"]["id"], "quantity": count} for c, count in picked[1:]]
        try:
            result = await self.call(
                "add_to_cart",
                dish_id=dish,
                quantity=quantity,
                operation="add",
                limits=limits,
                expected_version=basket.version,
                idempotency_key=self.key("edit"),
                **({"also": more} if more else {}),
            )
        except Rejected as error:
            if len(picked) > 1 and error.code not in {"destination_missing", "eta_unknown"}:
                await self.say(
                    f"I added {none}, because they have to go in together.",
                    f"Saath mein add hona tha, isliye {kuch_nahi} add nahi kiya.",
                )
            raise
        await self.changed(result, picked[-1][0]["dish"]["id"])
        await self.say(
            f"Added {summary}. Your cart is {rupees(result.total_paise)}. Say “checkout” to review "
            "it.",
            f"{summary} add ho gaya. Cart {rupees(result.total_paise)} ka hai. Review ke liye "
            "“checkout” likhein.",
        )

    async def exchange_for(self, picked, line, basket):
        card, count = picked
        self.intent = "swap"
        self.memory.pop("pending", None)
        if card["restaurant"]["id"] != basket.restaurant.id:
            return await self.say(
                f"{card['dish']['name']} is from {card['restaurant']['name']}, and your cart is "
                f"from {basket.restaurant.name}, so I couldn't exchange them. Nothing changed.",
                f"{card['dish']['name']} {card['restaurant']['name']} se hai, aur cart "
                f"{basket.restaurant.name} ka hai, isliye badla nahi. Kuch nahi badla.",
            )
        result = await self.call(
            "add_to_cart",
            dish_id=card["dish"]["id"],
            quantity=count or line.quantity,
            operation="add",
            limits=self.memory["limits"],
            expected_version=basket.version,
            idempotency_key=self.key("swap"),
            replace_dish_id=line.dish.id,
        )
        await self.changed(result, card["dish"]["id"])
        await self.say(
            f"Swapped {line.dish.name} for {card['dish']['name']}. Your cart is "
            f"{rupees(result.total_paise)}.",
            f"{line.dish.name} ki jagah {card['dish']['name']} aa gaya. Cart "
            f"{rupees(result.total_paise)} ka hai.",
        )

    async def changed(self, basket, dish_id):
        self.memory["cart_ref"] = [str(basket.cart_id), basket.version]
        self.memory["cart_lines"] = min(len(basket.lines), 99)
        self.memory.update(last=dish_id, units=1, focus=dish_id)
        await self.emit("cart_updated", cart=basket.model_dump(mode="json"))

    # Statements about limits, times and what was eaten lately.

    async def heard_allergy(self, m):
        """A new allergy with dishes already in the cart. True when nothing else was asked."""
        new = set(self.memory["limits"].get("allergens", [])) - set(
            self.earlier.get("allergens", [])
        )
        if not new or not self.memory.get("cart_lines"):
            return False
        with suppress(Rejected):
            basket = await self.cart()
            bad = [x for x in basket.lines if new & set(x.dish.allergens or [])]
            names, naam = listed(sorted(new)), listed(sorted(new), "aur")
            wants = (
                hungry(m)
                or m.any("suggest", "swap", "remove")
                or bool(
                    {w for w in m.dish.split() if w in FOOD} - {n.replace("_", " ") for n in new}
                )
            )
            if bad:
                self.memory.update(last=bad[0].dish.id, focus=bad[0].dish.id)
                dishes = listed([x.dish.name for x in bad])
                each = "lists it" if len(new) == 1 else "lists some of it"
                await self.say(
                    f"Noted, I'll keep dishes that list {names} out. {dishes} in your cart "
                    f"{each}, so this cart can't be ordered as it is. Say “remove it” or “swap "
                    f"it”.",
                    f"Theek hai, {naam} wali dishes nahi dikhaunga. Aapke cart mein "
                    f"{listed([x.dish.name for x in bad], 'aur')} mein yeh listed hai, isliye yeh "
                    "cart order nahi ho sakta. “Hatao” ya “badlo” likhein.",
                )
            elif not wants:
                await self.say(
                    f"Noted, I'll keep dishes that list {names} out. Nothing in your cart lists "
                    f"{'it' if len(new) == 1 else 'them'}, though menus can't guarantee that.",
                    f"Theek hai, {naam} wali dishes nahi dikhaunga. Cart mein yeh kahin listed "
                    "nahi hai, par menu guarantee nahi dete.",
                )
            return not wants
        return False

    async def scheduled(self, m, plan):
        """ "I'll have mine at three" names a time. Orders here cannot wait for one."""
        if (
            not m.timed
            or m.index is not None
            or m.count is not None
            or m.dish
            or m.drinks
            or (
                m.allergens
                or m.any("hunger", "remove", "swap", "done", "place")
                or m.said("something", "anything", "suggest", "show", "recommend", "kuch", "dikhao")
                or plan
                and plan.operation in {"menu", "preview", "remove"}
            )
        ):
            return False
        self.intent = "talk"
        self.memory.pop("pending", None)
        await self.say(
            "I can't schedule a delivery for a set time. An order starts when you confirm it, and "
            "every option shows its estimated time. Your cart hasn't changed.",
            "Main kisi tay samay ke liye order nahi rakh sakta. Haan kehte hi order shuru "
            "hota hai, "
            "aur har option par estimated time likha hai. Cart nahi badla.",
        )
        return True

    async def what_now(self, m, lines):
        if lines or not everyday.next_step(m):
            return False
        self.intent = "talk"
        if self.memory.get("cards"):
            await self.say(
                "Pick one by its number, such as “add option 1”, or ask me about any of them. Then "
                "say “checkout” to review your order.",
                "Number se chunein, jaise “add option 1”, ya kisi ke baare mein poochein. Phir "
                "review ke liye “checkout” likhein.",
            )
        else:
            await self.say(
                "Tell me what you feel like eating, or say “suggest something”.",
                "Bataiye kya khane ka mann hai, ya “kuch suggest karo” likhein.",
            )
        return True

    @staticmethod
    def eaten(m):
        """Food eaten lately is left out of the search instead of searched for."""
        if foods := had_enough(m):
            m.unwanted = frozenset(m.unwanted | foods)
            m.dish = " ".join(w for w in m.dish.split() if w not in foods)

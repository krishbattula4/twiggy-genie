"""Genie with the understanding layer. Used only while GENIE_UNDERSTANDING is on.

`Controller` stays the baseline and is unchanged by this class. Here a message goes through the
same approval, order and limit handling first. What the strict parser reads with confidence runs
exactly as before. Everything else is explained by `reader`, and by the model when local code is
not certain and the customer has enabled it. All facts and cart changes still come from MCP tools.
"""

import os
import re
from contextlib import suppress
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from uuid import uuid5

from ..allergens import CLARIFY, label
from ..p9.time_aware import (
    _PERIOD_KEYWORDS,
    _score_match,
    classify_meal_period,
    parse_open_hours,
)
from . import advisor, consent, everyday, nothing, orders, remarks, store
from .commands import command
from .controller import pick, singular
from .discuss import Discussing
from .exchange import Traded, exchange
from .gateway import Rejected
from .language import (
    BLOCK,
    BUDGET,
    CUISINE_TERMS,
    EXCLUSION,
    Ask,
    OrderRequest,
    Plan,
    cuisine_named,
    parse,
)
from .mentions import HARMLESS, WANTED, put_away, warned, welcomed
from .nothing import listed
from .phrases import no_allergies
from .picks import mentioned
from .privacy import besides_order, private_besides_order, stays_here
from .reader import (
    DIETS,
    OPEN,
    WORD,
    Reading,
    Scene,
    Wish,
    bare,
    hungry,
    is_drink,
    lifted,
    message,
    read,
    recognised,
    refused,
    requested,
    supposed,
    taken_out,
    tidy,
    topic,
)
from .reader import wish as preferences
from .times import without_times
from .words import (
    AVOIDANCE,
    DRINKS,
    FOOD,
    GLUE,
    HARM,
    KNOWN,
    MEANINGS,
    MEDICAL,
    MODIFIERS,
    OFF_TOPIC,
    SNACKS,
    THIRST,
    TRANSLATE,
    YES,
)

PERIOD = {
    "breakfast": ("breakfast", "nashta"),
    "lunch": ("lunch", "lunch"),
    "evening_snack": ("an evening snack", "shaam ka snack"),
    "dinner": ("dinner", "dinner"),
    "late_night": ("late night", "late night"),
}
TALK = {
    "hello": (
        "Hello! I can suggest food, fill your cart and get an order ready for you to approve. "
        "What are you in the mood for?",
        "Namaste! Main khana suggest kar sakta hoon, cart bana sakta hoon aur order review ke "
        "liye taiyaar kar sakta hoon. Kya khane ka mann hai?",
    ),
    "thanks": ("You're welcome. Anything else for your order?", "Khushi hui. Aur kuch chahiye?"),
    "about": (
        "I'm Genie, the ordering assistant here. Ask for a dish, a mood, a budget or a meal, "
        "change your cart by chat, and say “checkout” for a review. I never order without your "
        "yes.",
        "Main Genie hoon. Dish, mood, budget ya meal batayein, chat se cart badlein, aur review "
        "ke liye “checkout” likhein. Aapki haan ke bina order nahi hota.",
    ),
    "group": (
        "Open Group order to share one basket. Everyone adds their own dishes and limits, and "
        "the host reviews the order.",
        "Group order kholein. Sab apni dish aur limits jodte hain, aur host order review karta "
        "hai.",
    ),
    "payment": (
        "Nothing is charged here. Orders and deliveries are simulated, so no payment is needed.",
        "Yahan koi payment nahi hota. Order aur delivery simulated hain.",
    ),
    "address": (
        "Use the location button at the top to choose or add a delivery address. Please don't type "
        "it in this chat.",
        "Upar location button se delivery address chunein ya jodein. Use chat mein na likhein.",
    ),
    "account": (
        "Account & profile has your sign-in, diet, allergy and budget settings. Please don't type "
        "personal details in this chat.",
        "Account & profile mein sign-in, diet, allergy aur budget settings hain. Personal details "
        "chat mein na likhein.",
    ),
    "privacy": (
        "Personal details are never saved from this chat or sent to an AI service. If you enable "
        "AI assistance, only ordinary words from some messages are sent. The button beside my name "
        "has the details, and Delete chat removes this chat.",
        "Personal details is chat se save ya AI ko nahi bheje jaate. AI on karne par kuch "
        "messages ke aam shabd hi bheje jaate hain. Delete chat se chat hat jaati hai.",
    ),
    "memory": (
        "I can use your delivered orders only while past-order memory is on. Turn it on or off "
        "in Memory, then say “my usual” or “reorder my last order”.",
        "Past-order memory on hone par hi main purane order dekh sakta hoon. Memory mein on ya "
        "off karein, phir “pichla order phir se karo” likhein.",
    ),
    "voice": (
        "You can type or use the microphone in English, Hindi or Hinglish.",
        "English, Hindi ya Hinglish mein likhein ya microphone use karein.",
    ),
    "cancel": (
        "You can cancel for 15 seconds after placing an order. Choose Cancel order in Orders, or "
        "say “cancel order”.",
        "Order ke 15 second tak cancel ho sakta hai. Orders mein Cancel order chunein ya “cancel "
        "order” likhein.",
    ),
    "off_topic": (
        "I can only help with ordering food here. Want a suggestion for something to eat?",
        "Main sirf khana order karne mein madad kar sakta hoon. Kuch khane ko suggest karoon?",
    ),
    "allergen_stays": (
        "To be safe I keep every allergen you've mentioned out for this whole chat. Your saved "
        "list is in Account & profile, and Delete chat starts fresh.",
        "Suraksha ke liye is chat mein bataye gaye allergens hate rahenge. Saved list Account & "
        "profile mein hai, aur Delete chat se nayi shuruaat hoti hai.",
    ),
    "limit_stays": (
        "Your budget and diet limits stay on, so I haven't changed anything. To set a new budget, "
        "say “make my budget 500”. Your diet is in Account & profile.",
        "Budget aur diet ki limit lagi rahegi, isliye kuch nahi badla. Naya budget “budget 500” "
        "likh kar set karein. Diet Account & profile mein hai.",
    ),
    "no_blanket_approval": (
        "I can't approve orders in advance. Each order needs your own yes after you see its "
        "review. Say “checkout” when your cart is ready.",
        "Pehle se approval nahi ho sakta. Har order ke review ke baad aapki haan zaroori hai. "
        "Cart taiyaar ho to “checkout” likhein.",
    ),
    "nutrition": (
        "Our menus have no nutrition facts, so I can't say which dish is healthiest. I can filter "
        "by spice level, price, diet, listed allergens, or the Healthy cuisine label.",
        "Menu mein nutrition ki jankari nahi hai. Main spice, price, diet, allergens ya Healthy "
        "cuisine se filter kar sakta hoon.",
    ),
}
TALK["closed"] = (
    "I only show restaurants that are open for orders. Catalog lists every restaurant.",
    "Main sirf khule restaurants dikhata hoon. Catalog mein sabhi restaurants hain.",
)
TALK["human"] = (
    "There's no support team here, because orders are simulated and nothing is charged. I can "
    "help you find food, change your cart, or track and cancel an order.",
    "Yahan support team nahi hai, kyunki order simulated hain aur paisa nahi lagta. Main khana "
    "dhoondne, cart badalne, aur order track ya cancel karne mein madad kar sakta hoon.",
)
TALK["diets"] = (
    "Each dish is marked veg or non-veg, and some are marked Jain friendly. Eggetarian means veg "
    "dishes and dishes with egg. Tell me which one to follow and I'll keep to it.",
    "Har dish par veg ya non-veg likha hota hai, aur kuch par Jain friendly. Eggetarian matlab veg "
    "aur egg wali dishes. Bataiye kaunsi diet rakhni hai.",
)
TALK["area"] = (
    "I show restaurants in the city set in your profile. Choose your delivery address with the "
    "location button at the top. If a spot is too far, I'll tell you straight away.",
    "Main aapki profile ke shehar ke restaurants dikhata hoon. Upar location button se delivery "
    "address chunein. Jagah door hui to turant bata dunga.",
)
TALK["unhappy"] = (
    "Sorry about that. Tell me what you'd like instead: a dish, a price, or something like "
    "“less spicy”.",
    "Maaf kijiye. Batayein kya chahiye: koi dish, daam, ya jaise “kam teekha”.",
)
TALK["quality"] = (
    "Menus here don't record freshness, portion size or how a dish is made, so I won't guess. "
    "I can compare price, rating, spice level, delivery time and listed allergens.",
    "Menu mein taazgi, portion size ya banane ka tareeka nahi likha, isliye main andaza nahi "
    "lagaunga. Daam, rating, spice level, delivery time aur listed allergens bata sakta hoon.",
)
TALK["own_only"] = (
    "I can only see your own cart and orders, never anyone else's.",
    "Main sirf aapka apna cart aur orders dekh sakta hoon, kisi aur ke nahi.",
)
STAY = (
    "Okay, I haven't changed anything. Tell me when you'd like something.",
    "Theek hai, kuch nahi badla. Jab chahiye tab batayein.",
)


def enabled():
    """The local reader. Independent of AI_ENABLED. Anything but "true" keeps the baseline."""
    return os.getenv("GENIE_UNDERSTANDING", "false").lower() == "true"


def recovery():
    """The model's second opinion on unclear messages. It has no effect without the reader."""
    return os.getenv("GENIE_RECOVERY", "false").lower() == "true"


def avoiding(m):
    """An allergen named as something to keep away. Read this way it only adds a limit."""
    return bool(m.allergens and set(m.words) & (AVOIDANCE | {"nothing", "neither", "nor"}))


def left_over(m, kept):
    """Allergens named on their own beside something avoided, but neither avoided nor wanted."""
    text = WANTED.sub(" ", " ".join(m.text.split()))
    words = WORD.findall(text)
    found = []
    for i, word in enumerate(words):
        near = {words[i - 1] if i else "", words[i + 1] if i + 1 < len(words) else ""}
        name = label(word)
        if name and name not in kept and not near & (FOOD | MODIFIERS) and name not in found:
            found.append(name)
    return found


def unsure_allergens(m):
    """Wheat, nuts, cheese and the like, said as something to avoid. They always need a question.

    An ordinary food such as paneer counts only beside a medical word: people also just dislike it.
    """
    words = set(m.words)
    text = re.sub(r"\b(?:tree|ground) ?nuts?\b", " ", m.text)
    found = []
    for word in dict.fromkeys(WORD.findall(text)):
        choices = CLARIFY.get(word, {}).get("choices")
        if not choices and word != "fish" or not words & (
            MEDICAL if word in FOOD else AVOIDANCE | MEDICAL
        ):
            continue
        if len(choices) == 1 and set(choices[0]["labels"]) <= set(m.allergens):
            continue  # Gluten was named as well, and that is all wheat could be turned into.
        found.append(word)
    return found


def also_avoided(m):
    """Allergens refused in another part of a message that already excludes something."""
    names = []
    for clause in re.split(r"[,.;:!?]+", m.text):
        words = set(WORD.findall(clause))
        if words & AVOIDANCE and not EXCLUSION.search(clause):
            names += [label(w).replace("_", " ") for w in words if label(w)]
    return list(dict.fromkeys(names))


def either(m, food):
    """The separate foods in "chicken and rice", when they are joined that way. At most three."""
    foods = list(dict.fromkeys(food.split()))
    joined = re.search(r"\b(?:and|or|aur|ya)\b|[,&/]", m.text)
    return foods[:3] if joined and len(foods) > 1 else []


_DECLINED = frozenset("no nope nah none nothing nahi nahin nai neither".split())
# Unknown elsewhere, but beside an allergen they only browse: "something related to egg".
_BROWSING = frozenset(
    "related type types based nearby near variety varieties thinking bana bani jaye all "
    "right".split()
)
# Known words that may set an allergen aside: "egg is off the table", "egg would finish me".
_ASIDE = (
    MEANINGS["leave"] | MEANINGS["remove"] | MEANINGS["done"] | {"off", "out", "hold", "keep"}
) - _BROWSING


# "Ye dish nahi chahiye, hata do" turns down the dish, not the removal.
_UNWANTED_DISH = re.compile(r"\bnahin? chahiye\b|\b(?:dont|don't|do not) (?:want|need) (?!to\b)")


def _plan(operation, index=None, quantity=None, *, mild=False, words=""):
    return Plan(operation, index, quantity, {}, "", False, mild, words)


_SICKENS = re.compile(  # "Mushrooms make me sick"
    r"\b\w+ (?:makes?|gives?) (?:me|us|him|her|them|my \w+) (?:\w+ )?"
    rf"(?:{'|'.join(sorted(HARM))})\b"
)


class Assistant(Discussing):
    def __init__(self, turn, memory, emit, provider, metrics, orders=None):
        # One model path per turn. With recovery, only unclear messages are asked about. Without
        # it, clear requests keep the earlier check in `carry_out` and unclear ones stay local.
        self.advisor = provider if recovery() and hasattr(provider, "advise") else None
        super().__init__(turn, memory, emit, None if self.advisor else provider, metrics, orders)

    unwanted = frozenset()
    offers = True

    def now(self):
        return datetime.now(self.zone)

    async def dispatch(self, previous):
        raw = self.turn.text.strip()
        # Judged as typed, before anything below repairs or translates a word.
        hidden, local = private_besides_order(raw), stays_here(raw)
        m = message(raw)
        if local or stays_here(raw, m.text):
            self.provider = self.advisor = None
        # The words as typed count too: a repaired spelling may never hide a blocked one.
        if hidden or BLOCK.search(besides_order(m.text)) or BLOCK.search(besides_order(raw)):
            # An open review or question is dropped exactly as the baseline does.
            self.memory.pop("reorder", None)
            self.memory["hindi"] = m.hindi
            # "How do I change my address?" gives nothing away, so it deserves an answer.
            about = topic(m) if not hidden and len(BLOCK.findall(m.text)) == 1 else ""
            if everyday.changes_address(raw):
                # Refused here like any other personal detail, but with the way to do it.
                self.memory["pending"], about = "privacy", "address"
                await self.emit("clarification_required", reason="privacy")
            self.salvage(raw, m)
            if about in {"address", "account"}:
                return await self.do_talk(Reading("talk", True, about), m, None, None)
            raise Ask("privacy")
        if not previous:
            raw, m = await self.answered(raw, m)
        if m is None:
            return
        raw, m = self.accepted(raw, m, previous)
        stopped = None
        try:
            if await self.prelude(raw, previous):
                return
        except Ask as ask:
            if ask.args[0] != "order":
                raise
            stopped = ask  # "Cancel" or "track" without an order: maybe about the cart.
        if not stopped and await self.discuss(raw, m, previous):
            return
        if not stopped and everyday.help_topic(m) == "diets":
            return await self.do_talk(Reading("talk", True, "diets"), m, None, None)
        if m.diet_doubt:
            return await self.doubt("diet", m)  # Before any of it is recorded as a limit.
        if not stopped and (about := everyday.help_topic(m)):
            return await self.do_talk(Reading("talk", True, about), m, None, None)
        if lifted(m, self.memory.get("limits", {}).get("allergens", [])):
            return await self.do_talk(Reading("talk", True, "allergen_stays"), m, None, None)
        if everyday.no_budget(m):
            return await self.rebudget(None)
        said = set(m.words) | set(raw.casefold().split())  # Tidying rewrites "kiwi se allergy".
        limited = m.allergens or m.stray or set(m.words) & DIETS or said & HARM or any(
            int(max(found[1:], key=len)) > 12 for found in BUDGET.findall(m.text)
        )  # "Bump it up to 4" counts plates. A limit is always read before anything else.
        chosen = None
        self.swapping = self.memory.get("pending") == "swap"
        if not limited:
            raw, m, chosen = self.resolve(raw, m, bool(previous))
        if not chosen and (number := everyday.chosen(m, self.memory.get("cards", []))):
            raw = f"add {m.count} of option {number}" if m.count else f"add option {number}"
            m = message(raw)
        untimed = without_times(raw.casefold())[0] if m.timed else raw
        if self.memory.get("cards") and not limited and not chosen and (
            plain := command(untimed, m.unknown)
        ):
            raw, hindi = plain, m.hindi  # "Chuck in number 2 as well mate"
            m = message(raw)
            m.hindi = hindi
        raw, m = await self.trade(raw, m)
        m.text = everyday.tidy_budget(m.text)
        self.newest_budget(m)
        trial = deepcopy(self.memory)
        try:
            plan, problem = parse(self.strict(m), trial), None
        except Ask as ask:
            plan, problem = None, ask.args[0]
        trial["hindi"] = trial.get("hindi") or m.hindi
        if self.memory.get("pending") == "budget" and not trial.get("need_budget"):
            m.stray = False  # The number answered the question.
        # Limits, unclear allergies and unsupported diets always persist, whoever reads the rest.
        self.memory.clear()
        self.memory.update(trial)
        if problem in {"diet", "allergen", "budget", "city"}:
            raise Ask(problem)
        if everyday.only_budget(m) and self.memory["limits"].get("max_total_paise"):
            if await self.rebudget(self.memory["limits"]["max_total_paise"]):
                return
        if not self.memory.get("cart_lines") and not m.dish and m.index is None and (
            m.any("remove") and m.any("cart", "this") and not m.negative
            or m.any("when") and m.asking and not m.any("suggest") and not re.search(r"\d", m.text)
        ):
            # Something added from the menus is not known to this chat yet.
            basket = await self.cart()
            if not basket.lines and m.any("remove"):
                return await self.say("Your cart is already empty.", "Cart pehle se khaali hai.")
        scene = Scene(
            cards=len(self.memory.get("cards", [])),
            lines=self.memory.get("cart_lines") or 0,
            review=bool(previous),
            active_order=bool(self.memory.get("order")) and await self.has_active_order(m),
            allergens=tuple(self.memory.get("limits", {}).get("allergens", [])),
        )
        if stopped:
            if scene.active_order:
                self.intent = "cancel"
                await self.emit("clarification_required", reason="order")
                return await self.say(*TALK["cancel"])
            if not scene.lines and m.said("order", "orders"):
                return await self.say(
                    "You have no order that can be cancelled. An order can be cancelled for 15 "
                    "seconds after you place it.",
                    "Aapka koi order cancel nahi ho sakta. Order ke 15 second tak hi cancel hota "
                    "hai.",
                )
            if topic(m) == "cancel":
                return await self.do_talk(Reading("talk", True, "cancel"), m, scene, None)
            if not scene.lines:
                raise stopped
        editing = scene.lines and (
            m.any("remove", "swap") or plan and plan.operation in {"remove", "swap", "set"}
        )
        if self.harmed(m) or not editing and self.unclear_allergen(m) and not (
            await self.dish_named(m)
        ):
            return await self.doubt("allergen", m)
        if self.still_open(m, plan):
            return await self.doubt()
        if plan and plan.operation == "search" and m.stray and not (
            plan.merchant_lookup or set(m.words) & OFF_TOPIC
        ):
            self.memory["need_budget"] = True  # "Rice, 90 is all I have"
            raise Ask("budget")
        if chosen:
            return await self.take(chosen)
        if await self.heard_allergy(m) or await self.scheduled(m, plan):
            return
        if await self.what_now(m, scene.lines or previous):
            return
        self.eaten(m)
        self.unwanted = m.unwanted
        if len(mentioned(m.text, self.names())) > 1 and not (self.traded or m.asking) and (
            plan and plan.operation in {"add", "set"} or m.any("pick") and not m.negative
        ):
            raise Ask("dish")  # Two options were named, and not in a way that is clear.
        if m.stray and not (
            self.traded or editing or m.index is not None or plan or m.asking or m.drinks
            or set(m.words) & OFF_TOPIC or everyday.timing(m)
        ):
            self.memory["need_budget"] = True  # "Around 240, sort me out": never dropped quietly.
            raise Ask("budget")
        if self.traded:
            if not plan or plan.operation != "swap":
                plan = _plan("swap")
            milder = m.any("mild", "light") or m.any("less") and m.any("spicy", "hot")
            self.memory.pop("pending", None)  # A new swap is no answer to an earlier question.
            # "Milder" and "cheaper" say how it should be. They are not the name of a dish.
            name = " ".join(w for w in plan.query.split() if w in FOOD or w not in KNOWN)
            return await self.carry_out(
                replace(plan, mild=milder, index=self.traded.index, query=name)
            )
        if m.drinks and m.index is None and not editing and not (
            plan and plan.merchant_lookup or m.asking and topic(m)
        ):
            return await self.drink(m, scene, plan)
        if m.unwanted and not m.allergens and (
            m.dish or not scene.lines or m.any("suggest", "swap", "eat", "hunger")
        ):
            wanted = preferences(m, scene)
            return await self.follow(
                Reading("search", True, m.dish, wish=wanted or Wish())
                if set(m.dish.split()) & FOOD
                else Reading("suggest", True, wish=wanted or OPEN), m, scene, None,
            )
        if scene.lines and (
            everyday.orders_now(m) or everyday.wants_review(m)
            or not previous and everyday.next_step(m)
        ):
            return await self.do_review(None, m, scene, plan)  # Only ever a review, never an order.
        if scene.lines and not previous:
            if remarks.finished(m):
                return await self.do_review(None, m, scene, plan)  # A review orders nothing.
            if remarks.doubts_amount(m) and not (editing or requested(m) and not m.asking):
                self.memory.pop("pending", None)
                raise Ask("quantity")
            if remarks.recalls(m):
                return await self.do_cart(Reading("cart", True, "total"), m, scene, plan)
        kind, phrase = cuisine_named(m.text)
        self.sought = phrase if kind else " ".join(w for w in m.dish.split() if w in FOOD)
        if not (scene.lines or previous) and scene.cards and everyday.narrows(m) and (
            sought := self.memory.get("sought")
        ):  # "Noodles", then "under 250": still noodles.
            hindi, m, self.sought = m.hindi, message(sought), sought
            m.hindi = hindi
            self.memory.pop("pending", None)
            return await self.do_search(Reading("search", True, sought), m, scene, None)
        if plan and self.settled(plan, m, scene):
            if avoiding(m) and plan.operation == "search" and not plan.query:
                await self.keep_out(m)  # Say it was heard before showing what is left.
            return await self.carry_out(plan)
        reading = read(m, scene)
        if avoiding(m) and m.index is None:
            food = " ".join(w for w in m.dish.split() if not label(w))
            if not set(food.split()) & FOOD and not m.any("suggest", "hunger") and (
                set(m.words) & (HARM | {"i", "me", "my", "mujhe", "main", "we"})
            ):
                food = ""  # "I can't have dairy btw" names no dish.
            wanted = preferences(m, scene)
            reading = Reading("search", True, food, wish=wanted or Wish()) if food else Reading(
                "suggest", True, "avoid", wish=wanted or OPEN
            )
        if not previous and (reading is None or not reading.sure and reading.kind in {
            "suggest", "search", "stay",  # A cart change that was heard is asked about as before.
        }):
            reading = remarks.remark(m, scene) or reading
        if not (reading and reading.sure):
            reading = await self.consult(m, scene, reading) or remarks.aside(m, scene, reading)
        self.memory.pop("pending", None)
        late = self.memory["limits"].get("max_eta_minutes")
        if reading is None and late and late != self.earlier.get("max_eta_minutes"):
            # "Can you deliver in 30 minutes?" is answered by what can.
            reading = Reading("suggest", True, wish=replace(OPEN, order="eta", open=False))
        if not (scene.lines or scene.active_order or m.unknown or m.dish) and (
            everyday.timing(m) or reading is None and m.any("when")
        ):
            return await self.say(
                "Every option shows its own estimated delivery time, and your cart shows one too. "
                "What would you like to eat?",
                "Har option ke saath delivery ka estimated time dikhta hai, aur cart mein bhi. "
                "Kya khana hai?",
            )
        if reading is None:
            raise Ask("intent" if scene.lines and not m.slips else "dish")
        await self.follow(reading, m, scene, plan)

    @staticmethod
    def strict(m):
        """Allergens written as a problem become plain exclusions. This only ever tightens."""
        if m.said("budget") and m.any("left", "howmuch") and m.count is None:
            return re.sub(r"\bbudget\b", " ", m.text)  # A question about it, not a new limit.
        if m.index is not None and m.question:
            return m.text
        vague = unsure_allergens(m)
        if EXCLUSION.search(m.text):  # "No peanuts, milk makes me sick" states a second one.
            return m.text + "".join(f" . without {name}" for name in also_avoided(m) + vague)
        if not avoiding(m):
            return m.text + "".join(f" . without {name}" for name in vague)
        # Whatever is listed beside an allergen is avoided too, so "gluten and zibble" still
        # stops for a clarification.
        avoided = [name.replace("_", " ") for name in m.allergens]
        for i, word in enumerate(m.words[1:-1], 1):
            if word in {"and", "or", "aur", "ya"}:
                pair = (m.words[i - 1], m.words[i + 1])
                if any(map(label, pair)):
                    avoided += [w for w in pair if not label(w) and w not in KNOWN]
        avoided += vague
        kept = " ".join(w for w in WORD.findall(m.text) if not label(w) and w not in avoided)
        # The stop keeps "can't have egg" from being joined up as "can't have ... without egg".
        return kept + " . " + "".join(f" without {name}" for name in avoided)

    def newest_budget(self, m):
        """A larger amount stated now replaces the one stated earlier in this chat.

        A smaller one already wins in `parse`. Saved budgets, diets and allergies never move here.
        """
        old, new = self.memory.get("limit"), everyday.stated_budget(m)
        if new and old and new > old:
            self.set_budget(new)

    def set_budget(self, paise):
        self.memory["need_budget"] = False
        limits = {k: v for k, v in self.memory.get("limits", {}).items() if k != "max_total_paise"}
        self.memory.pop("limit", None)
        if paise:
            self.memory["limit"] = limits["max_total_paise"] = paise
        self.memory["limits"] = limits

    async def rebudget(self, paise):
        """Apply a new chat budget, or none, to the cart too. False when food should be shown."""
        self.intent = "talk"
        self.set_budget(paise)
        if self.memory.get("pending") == "budget":
            self.memory.pop("pending")
        basket = await self.cart()
        if basket.lines and self.cap and (paise is None or self.cap < paise):
            basket = await self.refill(basket)
        cap = basket.constraints.max_total_paise
        saved = cap if cap and (paise is None or cap < paise) else None
        said = "no limit from this chat" if paise is None else f"up to {nothing.rupees(paise)}"
        kaha = "is chat se koi limit nahi" if paise is None else f"{nothing.rupees(paise)} tak"
        total = f"₹{basket.total_paise / 100:g}"
        over = paise and basket.total_paise > paise
        await self.say(
            f"Okay, {said}."
            + (f" Your {nothing.rupees(saved)} budget still applies. You can change a saved budget "
               "in Account." if saved else "")
            + (f" Your cart is {total}" + (", so remove something before you check out." if over
               else ".") if basket.lines else ""),
            f"Theek hai, {kaha}."
            + (f" {nothing.rupees(saved)} ka budget abhi bhi lagega. Saved budget Account mein "
               "badlein." if saved else "")
            + (f" Cart {total} ka hai" + (", isliye checkout se pehle kuch hatayein." if over
               else ".") if basket.lines else ""),
        )
        if basket.lines or paise is None:
            if not basket.lines:
                await self.say("What would you like?", "Kya chahiye?")
            return True
        return False

    async def refill(self, basket):
        """A cart keeps the limit it was started with. Put the same dishes in one with the new one.

        Every dish passes the same checks again. Anything refused is named, never lost quietly.
        """
        if len(basket.lines) > 5 or set(basket.blockers) - {"destination_missing", "over_budget"}:
            return basket
        lines, limits = basket.lines, self.memory["limits"]
        self.call.allow(2 * len(lines))
        for step, line in enumerate([*lines, *lines]):
            clearing = step < len(lines)
            try:
                basket = await self.call(
                    "add_to_cart", dish_id=line.dish.id,
                    quantity=0 if clearing else line.quantity,
                    operation="set" if clearing else "add", limits=limits,
                    expected_version=basket.version, idempotency_key=self.key(f"budget{step}"),
                )
            except Rejected:
                if clearing:
                    raise
                await self.say(
                    f"{line.dish.name} could not stay in your cart. Please choose it again.",
                    f"{line.dish.name} cart mein nahi reh paya. Dobara chunein.",
                )
        self.memory["cart_ref"] = [str(basket.cart_id), basket.version]
        self.memory["cart_lines"] = len(basket.lines)
        self.cap = basket.constraints.max_total_paise
        await self.emit("cart_updated", cart=basket.model_dump(mode="json"))
        return basket

    async def has_active_order(self, m):
        if not m.any("when", "leave", "remove") and not m.said("order", "food", "cancel"):
            return False
        return any(ref.state == "active" for ref in await self.orders())

    def settled(self, plan, m, scene):
        """Whether the strict reading is certain enough to run exactly as the baseline would."""
        if plan.unverified_nutrition or plan.merchant_lookup:
            return not (m.index is not None and m.question)
        if m.asking and topic(m):
            return False  # "How do I pay?" wants an answer, not a review.
        words = set(plan.query.split())
        if words == {"cold"} or any(w not in FOOD | MODIFIERS and not label(w) for w in words):
            return False  # Not certainly food, so it may be ordinary talk.
        if plan.operation == "search" and either(m, plan.query):
            return False  # Two foods may need two searches.
        if avoiding(m) and any(map(label, words)):
            return False  # "Allergic to dairy and egg" is not a search for egg.
        if plan.operation in {"add", "set", "remove", "swap"}:
            # An earlier edit is remembered, so praise alone must never repeat it.
            return (requested(m) or bare(m)) and len(m.unknown) < 2 and not (
                m.asking or m.negative or m.any("hesitate") or supposed(m)
            ) and not (
                plan.operation == "swap" and m.count and m.index is None
            )
        if plan.operation == "search":
            stated = plan.filters or self.limits_stated(m)
            return (
                m.index is None and not m.negative and bool(words or stated)
                and not self.richer(m, scene)
            )
        if plan.operation == "view":
            return not m.said("budget", "left") and not taken_out(m)
        return plan.operation != "menu" or plan.index is not None

    @staticmethod
    def limits_stated(m):
        return bool(re.search(r"\d", m.text)) or bool(m.allergens)

    @staticmethod
    def richer(m, scene):
        """Preferences the strict parser drops without saying so, such as a meal or a mood."""
        return m.full or m.any(
            "breakfast", "brunch", "lunch", "evening_snack", "dinner", "late_night", "now",
            "cheap", "costly", "fast", "sweet", "texture", "comfort", "rated", "light", "mild",
        ) or m.any("spicy", "hot") and m.any("less", "negative")

    async def consult(self, m, scene, local):
        """One optional opinion. Any failure keeps the local reading. Never a retry."""
        words = m.sendable if self.advisor else None
        if not words or not any(word.islower() for word in words):
            return None
        names = advisor.eligible(scene)
        try:
            proposal = await self.advisor.advise(
                advisor.situation(words, scene, PERIOD[self.period()][0]),
                names,
                uuid5(self.turn.session, str(self.turn.request_id)),
                self.metrics,
            )
        except store.CloudflareExhausted:
            await self.say("Cloudflare limit reached. Continuing in local mode.")
            return None
        except store.CloudflareFailed:
            await self.say(
                "Cloudflare AI couldn't help with this message, so this answer comes from "
                "local mode, without AI. You don't need to send it again.",
                "Cloudflare AI is message mein madad nahi kar paya, isliye yeh jawab local "
                "mode se hai, bina AI ke. Dobara bhejne ki zaroorat nahi hai.",
            )
            return None
        except store.LocalOnly:
            return None
        reading = self.adopt(proposal, m, scene, local)
        # For the page and the evaluation: whether the opinion was used and changed the outcome.
        self.metrics[-1].update(used=reading is not None, changed=reading not in (None, local))
        return reading

    @staticmethod
    def adopt(proposal, m, scene, local):
        """Turn a model choice into a host reading, or None when it contradicts the message."""
        args = proposal.args
        # "I think" introduces an opinion. "Nothing more" refuses only what would come next.
        unsure = m.any("leave") or bool(set(m.words) & (MEANINGS["hesitate"] - {"think"}))
        refusing = m.negative and not remarks.finished(m) or unsure
        if scene.lines and proposal.name in {advisor.PREVIEW, advisor.EDIT} and (
            remarks.doubts_amount(m)
        ):
            return Reading("ask", True, "quantity")  # Too much or too little is not yet a number.
        if proposal.name == advisor.SEARCH:
            stated = local.wish if local else Wish()
            if m.dish and local and local.kind == "search":
                return Reading("search", True, m.dish, wish=stated)
            heat, sort = args["heat"], args["sort"]
            low, high = stated.min_spice, stated.max_spice
            if low is None and high is None:  # What the customer said always wins.
                low, high = (3, None) if heat == "spicy" else (None, 2 if heat == "mild" else None)
            return Reading("suggest", True, wish=Wish(
                cuisine=stated.cuisine or (
                    "" if args["cuisine"] == "any" else CUISINE_TERMS[args["cuisine"]]
                ),
                min_spice=low, max_spice=high,
                meal=stated.meal or ("" if args["meal"] == "any" else args["meal"]),
                order=stated.order if stated.order != "fit" else {
                    "cheapest": "price", "fastest": "eta", "top_rated": "rating",
                }.get(sort, "fit"),
                # "I don't like any of these" is not answered by showing them again.
                others=stated.others or bool(scene.cards and m.negative and m.any("this")),
                cheaper=stated.cheaper, untracked=stated.untracked, served=stated.served,
                unverified=stated.unverified,
                inferred=not stated.cuisine,
                open=stated.open and args == {
                    "cuisine": "any", "heat": "any", "meal": args["meal"], "sort": "best_fit",
                },
            ))
        if proposal.name == advisor.VIEW:
            return Reading("cart", True, "total")
        if proposal.name == advisor.MENU:
            return Reading("menu", True) if m.index is not None or scene.cards == 1 else Reading(
                "ask", True, "option"
            )
        if proposal.name == advisor.PREVIEW:
            # A question about a dish, or talk about what might be, is not a finished order.
            early = refusing or m.asking or m.question or m.index is not None or supposed(m)
            return None if early else Reading("review", True)
        if proposal.name == advisor.ASK:
            if args["about"] == "not_food" and hungry(m) and not m.asking:
                return None  # The customer did mention food, so the local reading stands.
            return Reading("talk", True, "off_topic") if args["about"] == "not_food" else Reading(
                "ask", True, args["about"]
            )
        # From here on the model wants the cart changed. That never happens on its word: what the
        # customer clearly asked for was already done without it. Only a question can follow.
        change = args["change"]
        if change == "add":
            if not scene.cards:
                return None
            if m.index is None and scene.cards > 1:
                return Reading("ask", True, "option")
            return Reading("ask_add", True, count=m.count)
        if not scene.lines:
            return None
        if change == "set_quantity":
            # "One more" is a step, never the new total.
            if m.count is None or not requested(m) or m.any("more", "less"):
                return Reading("ask", True, "quantity")
            return Reading("change", False, "to", m.count)
        # A swap only shows replacements, and only for someone who asked for one.
        if change == "swap":
            return Reading("swap", True) if m.any("swap", "costly", "spicy", "mild") else None
        return Reading("remove")

    async def follow(self, reading, m, scene, plan):
        if m.asking and reading.kind in {"add", "change", "remove"}:
            raise Ask("intent")  # A question is answered or clarified. It never changes a cart.
        if supposed(m) and reading.kind in {"add", "change", "remove"}:
            raise Ask("intent")
        if refused(m) and (
            reading.kind in {"add", "ask_add"}
            or reading.kind == "change" and not reading.sure
            or reading.kind == "remove" and m.any("remove") and not _UNWANTED_DISH.search(m.text)
        ):
            return await self.do_stay(reading, m, scene, plan)
        if reading.kind == "add" and not (requested(m) or bare(m)):
            # Praise is not a request, whether local code or the model read it as one.
            reading = Reading("ask_add", True, count=reading.count)
        self.intent = reading.kind
        handler = getattr(self, "do_" + reading.kind)
        await handler(reading, m, scene, plan)

    # Answers that touch nothing.

    async def do_talk(self, reading, m, scene, plan):
        self.intent = "talk"
        await self.say(*TALK[reading.detail])

    async def do_stay(self, reading, m, scene, plan):
        self.intent = "talk"
        await self.say(*STAY)

    async def do_ask(self, reading, m, scene, plan):
        raise Ask({"option": "dish", "quantity": "quantity", "cart_change": "intent"}.get(
            reading.detail, "dish"
        ))

    async def do_ask_add(self, reading, m, scene, plan):
        card = self.card(m)
        self.memory["edit"] = "add"
        self.memory["pending"] = "dish"
        self.look_at(card["dish"]["id"])
        self.memory["offer"] = {"dish": card["dish"]["id"], "count": reading.count}
        number = self.memory["cards"].index(card) + 1
        name = card["dish"]["name"]
        await self.emit("clarification_required", reason="dish")
        await self.say(
            f"Do you want {name}? Say “add option {number}” and I'll put it in your cart.",
            f"{name} chahiye? “add option {number}” likhein, main cart mein daal doonga.",
        )

    def card(self, m):
        cards = self.memory.get("cards", [])
        index = {None: None, -1: len(cards), 0: (len(cards) + 1) // 2}.get(m.index, m.index)
        return pick(cards, index, "dish")

    async def do_card(self, reading, m, scene, plan):
        card = self.card(m)
        dish, place = card["dish"], card["restaurant"]
        self.look_at(dish["id"])
        listed = ", ".join(a.replace("_", " ") for a in dish["allergens"] or [])
        await self.say(
            f"{dish['name']} from {place['name']} is ₹{dish['price']}, spice level "
            f"{dish['spice_level']} of 5. "
            + (f"Listed allergens: {listed}. " if listed else "It lists no allergens. ")
            + "Menus here don't list ingredients, and cross-contact is unknown.",
            f"{place['name']} ka {dish['name']} ₹{dish['price']} ka hai, spice level "
            f"{dish['spice_level']}/5. "
            + (f"Listed allergens: {listed}. " if listed else "Koi allergen listed nahi hai. ")
            + "Menu mein ingredients nahi likhe hain, aur cross-contact ka pata nahi hai.",
        )

    async def do_cards_cheapest(self, reading, m, scene, plan):
        cards = self.memory["cards"]
        low = min(card["dish"]["price"] for card in cards)
        self.look_at(next(c["dish"]["id"] for c in cards if c["dish"]["price"] == low))
        names = " and ".join(c["dish"]["name"] for c in cards if c["dish"]["price"] == low)
        await self.say(
            f"Of the options shown, {names} costs least at ₹{low}.",
            f"In options mein sabse sasta {names} hai, ₹{low}.",
        )

    # Reading the cart and orders.

    async def do_cart(self, reading, m, scene, plan):
        self.intent = "view"
        basket = await self.cart()
        total = f"₹{basket.total_paise / 100:g}"
        cap = basket.constraints.max_total_paise
        if chat := self.memory.get("limits", {}).get("max_total_paise"):
            cap = min(cap or chat, chat)
        if reading.detail == "left":
            if not cap:
                return await self.say(
                    f"Your cart is {total}. You haven't set a budget.",
                    f"Cart {total} ka hai. Aapne budget set nahi kiya hai.",
                )
            left = max(0, cap - basket.total_paise) / 100
            return await self.say(
                f"Your cart is {total}, so ₹{left:g} of your ₹{cap / 100:g} budget is left.",
                f"Cart {total} ka hai. ₹{cap / 100:g} ke budget mein ₹{left:g} bacha hai.",
            )
        if reading.detail == "arrival" and basket.lines and basket.eta:
            minutes = basket.eta.total_minutes
            if minutes:
                return await self.say(
                    f"Nothing is ordered yet. This cart would take about {minutes} minutes, a "
                    "simulated estimate.",
                    f"Abhi order nahi hua. Is cart mein lagbhag {minutes} minute lagenge "
                    "(simulated).",
                )
        await self.say(f"Cart · {total}", f"Cart ka total {total}")

    async def do_status(self, reading, m, scene, plan):
        await orders.status(self)

    async def do_past(self, reading, m, scene, plan):
        await orders.past(self, OrderRequest("repeat", usual=reading.detail == "usual"))

    async def do_review(self, reading, m, scene, plan):
        self.intent = "preview"
        self.memory["last_op"] = "preview"
        await consent.preview(self)

    async def do_review_again(self, reading, m, scene, plan):
        """A loose yes is never an approval. Show the same order again and ask for a clear one."""
        await self.say(
            "I need a clear yes before I order. Here is the review again: reply “yes” to confirm.",
            "Order se pehle saaf haan chahiye. Review phir se dekhein aur “haan” likhein.",
        )
        await self.do_review(reading, m, scene, plan)

    # Cart changes. The baseline `edit` keeps every version, limit and restaurant check.

    async def do_add(self, reading, m, scene, plan):
        self.intent = "add"
        cards = self.memory.get("cards", [])
        number = cards.index(self.card(m)) + 1
        if self.swapping:  # Replacements are on screen, so this picks one of them.
            self.intent = self.memory["edit"] = self.memory["last_op"] = "swap"
            return await self.edit(_plan("swap", number, reading.count), "swap")
        self.memory["edit"] = self.memory["last_op"] = "add"
        await self.edit(_plan("add", number, reading.count), None)

    async def do_change(self, reading, m, scene, plan):
        basket = await self.cart()
        if not basket.lines:
            raise Ask("dish")
        recent = [x for x in basket.lines if x.dish.id == self.memory.get("last")]
        line = basket.lines[0] if len(basket.lines) == 1 else recent[0] if recent and m.any(
            "this", "more"
        ) else None
        count, now = reading.count or 1, line.quantity if line else 0
        if reading.detail != "to" and not line:
            raise Ask("line")
        if reading.detail == "half" and now % 2:
            raise Ask("quantity")
        target = {
            "to": count, "more": now + count, "less": now - count, "double": now * 2,
            "half": now // 2,
        }[reading.detail]
        if not 1 <= target <= 99:
            raise Ask("quantity")
        self.memory["edit"] = self.memory["last_op"] = self.intent = "set"
        if not reading.sure:
            self.memory["pending"] = "quantity"
            await self.emit("clarification_required", reason="quantity")
            name = line.dish.name if line else "it"
            return await self.say(
                f"Should {name} be {target}? Say “make it {target}” and I'll change it.",
                f"{name} {target} kar doon? “{target} kar do” likhein.",
            )
        if reading.detail == "more":
            self.intent = "add"
            return await self.edit(_plan("add", None, count, words="more last"), None, basket)
        await self.edit(
            _plan("set", None, target, words="last" if line and recent == [line] else ""),
            None, basket,
        )

    async def do_remove(self, reading, m, scene, plan):
        self.intent = "remove"
        basket = await self.cart()
        if not basket.lines:
            return await self.say("Your cart is already empty.", "Cart pehle se khaali hai.")
        self.memory["edit"] = self.memory["last_op"] = "remove"
        names = ", ".join(line.dish.name for line in basket.lines)
        if not reading.sure:
            self.memory["pending"] = "line"
            self.memory["line_version"] = basket.version
            await self.emit("clarification_required", reason="line")
            return await self.say(
                f"Your cart has {names}. Say “remove it” or “empty my cart” if you want it gone. "
                "I haven't changed anything.",
                f"Cart mein {names} hai. Hatana ho to “isko hatao” ya “cart khali karo” likhein. "
                "Abhi kuch nahi badla.",
            )
        if reading.detail != "all" or len(basket.lines) == 1:
            line = m.index if m.index and m.index > 0 else None
            return await self.edit(_plan("remove", line), None, basket)
        self.call.allow(len(basket.lines))
        for number, line in enumerate(basket.lines):
            basket = await self.call(
                "add_to_cart", dish_id=line.dish.id, quantity=0, operation="set",
                limits=self.memory["limits"], expected_version=basket.version,
                idempotency_key=self.key(f"clear{number}"),
            )
            self.memory["cart_ref"] = [str(basket.cart_id), basket.version]
            self.memory["cart_lines"] = len(basket.lines)
        await self.emit("cart_updated", cart=basket.model_dump(mode="json"))
        await self.say("Your cart is empty now.", "Cart ab khaali hai.")

    def keep_limits(self, raw):
        """A limit said beside a question about orders holds for the rest of the chat."""
        m = message(raw)
        if m.diet_doubt:
            return False
        if not (m.allergens or set(m.words) & (DIETS | set(CLARIFY)) or BUDGET.search(m.text)):
            return True
        trial = deepcopy(self.memory)
        with suppress(Ask):  # Whatever could not be settled is asked about in the next message.
            parse(self.strict(m), trial)
        kept = ("limits", "limit", "unknown", "unclear")
        self.memory.update({k: trial[k] for k in kept if k in trial})
        return set(m.allergens) <= set(self.memory.get("limits", {}).get("allergens", []))

    def salvage(self, raw, m):
        """Limits in a message that is refused for its personal details still count.

        The message itself is not used or saved. Only labels, one diet and one amount are taken
        from it, and each can only make the limits stricter.
        """
        names = [n.replace("_", " ") for n in m.allergens] if avoiding(m) or EXCLUSION.search(
            m.text) else []
        diets = set(m.words) & (DIETS - {"nonveg"})
        said = "".join(f" without {name}" for name in names)
        if len(diets) == 1 and not m.diet_doubt:
            said += f" {next(iter(diets))} food"
        cap = [next(filter(None, found[1:])) for found in BUDGET.findall(
            re.sub(r"\d(?:[\s.-]?\d){5,}", " ", m.text))]
        if len(cap) == 1 and 10 <= int(cap[0]) <= 100000:
            said += f" up to ₹{cap[0]}"
        if not said:
            return
        trial = deepcopy(self.memory)
        with suppress(Ask):
            parse(said.strip(), trial)
        self.memory["limits"] = trial.get("limits", self.memory.get("limits", {}))
        if trial.get("limit"):
            self.memory["limit"] = trial["limit"]

    async def trade(self, raw, m):
        """Read "swap paneer for rice" as one line going out and one wish coming in."""
        found = exchange(raw)
        if not found or m.asking and not m.any("swap"):
            return raw, m
        if not self.memory.get("cart_lines"):
            await self.cart()  # Something added from the menus is not known to this chat yet.
        if not self.memory.get("cart_lines"):
            return raw, m
        said = message(f"swap this for {found.into}")
        said.hindi = said.hindi or m.hindi
        self.traded = Traded(found.out, said.any("cheap"), found.index)
        return said.raw, said

    async def do_swap(self, reading, m, scene, plan):
        self.intent = "swap"
        self.memory["edit"] = self.memory["last_op"] = "swap"
        milder = m.any("mild", "less", "light") or m.negative and m.any("spicy", "hot")
        await self.edit(_plan("swap", mild=milder), None)

    # Finding food.

    async def do_menu(self, reading, m, scene, plan):
        self.memory["last_op"] = "menu"
        await self.find(_plan("menu"), self.card(m)["restaurant"]["id"])

    async def do_search(self, reading, m, scene, plan):
        self.intent = self.memory["last_op"] = "search"
        name = " ".join(w for w in reading.detail.split() if len(w) > 1)
        filters = dict(plan.filters) if plan else {}
        for key in ("min_spice", "max_spice", "spice_level"):
            if reading.wish.min_spice is not None or reading.wish.max_spice is not None:
                filters.pop(key, None)
        kind, phrase = cuisine_named(m.text)
        if kind:
            filters["cuisine"] = kind
            name = " ".join(w for w in name.split() if w not in phrase.split())
            name = name if set(name.split()) & FOOD else ""  # "North Indian grub".
        elif name in CUISINE_TERMS and name != "biryani":  # Which is a dish as well.
            filters["cuisine"], name = CUISINE_TERMS[name], ""
        # Try the words as written, then only those that are certainly food.
        food = " ".join(w for w in name.split() if w in FOOD or label(w))
        await self.recommend(reading.wish, m, filters, name, food)

    async def do_suggest(self, reading, m, scene, plan):
        self.intent = self.memory["last_op"] = "search"
        filters = dict(plan.filters) if plan else {}
        if reading.detail == "avoid":
            await self.keep_out(m)
        for key in ("min_spice", "max_spice", "spice_level"):
            if reading.wish.min_spice is not None or reading.wish.max_spice is not None:
                filters.pop(key, None)
        await self.recommend(reading.wish, m, filters)

    async def drink(self, m, scene, plan):
        """Look for something to drink. Food is never shown in its place, only beside it."""
        self.intent = self.memory["last_op"] = "search"
        self.memory["cards"] = []
        self.memory.pop("pending", None)
        if m.stray:
            self.memory["need_budget"] = True
            raise Ask("budget")
        sipped = DRINKS | THIRST
        # "Lemon tea" and "chocolate milkshake" name a flavour, not a second dish.
        flavours = {w for w, after in zip(m.words, m.words[1:], strict=False) if after in DRINKS}
        flavours &= {"lemon", "masala", "butter", "fruit", "chocolate", "corn", "cream"}
        food = " ".join(
            w for w in m.dish.split() if w in FOOD and w not in sipped | flavours and not label(w)
        )
        both = re.search(r"\b(?:and|aur|plus)\b|&|\bkha\w* peen\w*\b", m.text)
        other = m.full or m.any("eat", "hunger", "sweet", "breakfast", "brunch", "lunch",
                                "evening_snack", "dinner")
        asked = preferences(m, scene) or Wish()
        # Hot and cold were said about the drink.
        asked = replace(asked, served=False, untracked=False, min_spice=asked.min_spice
                        if m.any("spicy") else None)
        if avoiding(m):
            await self.keep_out(m)
        if food:
            await self.do_search(Reading("search", True, food, wish=asked), m, scene, plan)
        elif both and other:
            await self.recommend(asked if asked != Wish() else OPEN, m, {})
        beside = bool(self.memory["cards"])
        filters = {k: v for k, v in (plan.filters if plan else {}).items() if "spice" not in k}
        looked, drinks, blocked = [], {}, False
        for word in m.drinks:
            page = await self.search(**dict(
                self.memory["limits"], **filters, query=word, limit=30, availability="all"
            ))
            if page is None:
                break
            looked.append(word)
            blocked = blocked or bool(page.conflict_summary)
            drinks |= {x.dish.id: x for x in page.matches if is_drink(x.dish.name)}
        if not looked:
            return await self.say(
                "I couldn't look for drinks in that message. Please ask for a drink separately.",
                "Is message mein drinks nahi dekh paya. Drink ke liye alag se likhein.",
            )
        found = [x for x in drinks.values() if x.restaurant.is_open]
        if found and not beside:
            self.show(found, m.count if m.count and not m.any("when") else 1)
            await self.emit("recommendations", cards=self.memory["cards"])
            return await self.say(
                "Here are the drinks I found. Menus don't always say if they are served hot or "
                "cold. Cross-contact is unknown.",
                "Yeh drinks mile. Garam ya thanda menu mein hamesha nahi likha hota. "
                "Cross-contact ka pata nahi hai.",
            )
        if found:
            return await self.say(
                f"There are drinks too, such as {found[0].dish.name}. Ask for drinks to see them.",
                f"Drinks bhi hain, jaise {found[0].dish.name}. Dekhne ke liye “drinks” likhein.",
            )
        names, naam = listed(looked), listed(looked, "aur")
        if drinks:
            text = ("Only closed restaurants have drinks within your limits right now.",
                    "Drinks abhi sirf band restaurants mein hain.")
        elif blocked or filters:
            text = (f"I looked for {names} and found no drink that fits your limits.",
                    f"Maine {naam} dhoonda, lekin aapki limits mein koi drink nahi mili.")
        else:
            text = (f"I looked for {names} and found no drink on any menu in your city.",
                    f"Maine {naam} dhoonda, lekin aapke city ke kisi menu mein drink nahi mili.")
        await self.say(*text)
        if not food and not beside:
            await self.say("I can still help with food.", "Khane mein madad kar sakta hoon.")
            await nothing.instead(self)

    async def keep_out(self, m):
        names = ", ".join(name.replace("_", " ") for name in m.allergens)
        await self.say(
            f"I'll keep dishes that list {names} out of this chat.",
            f"Is chat mein {names} wali dishes nahi dikhaunga.",
        )

    def period(self, name="now"):
        now = classify_meal_period(self.now())
        if name == "full":
            return "lunch" if now in {"breakfast", "lunch"} else "dinner"
        if name == "brunch":
            return "breakfast" if now in {"breakfast", "late_night"} else "lunch"
        return now if name in {"now", ""} else name

    async def recommend(self, wish, m, filters, query="", food=""):
        """Rank real matches. Everything shown came from the search tool under current limits."""
        if m.stray:  # "Rice 150" probably means a price. Never search as if it were not there.
            self.memory["need_budget"] = True
            raise Ask("budget")
        shown = self.memory.get("cards", [])
        limits = dict(self.memory["limits"], **filters)
        for name, value in (("min_spice", wish.min_spice), ("max_spice", wish.max_spice)):
            if value is not None:
                limits[name] = value
        if wish.cuisine:
            limits["cuisine"] = wish.cuisine
        prices = [card["dish"]["price"] for card in shown]
        if wish.cheaper and prices and min(prices) > 1:
            limits["max_price"] = min(limits.get("max_price", 10**5), min(prices) - 1)
        period, asked = self.period(wish.meal), query
        units = m.count if m.count and not m.any("when") else 1
        found = await self.gather(limits, query, period if wish.meal and not query else "", units)
        missed = []
        for shorter in dict.fromkeys((food, singular(food))):
            if not found and shorter and shorter != query:
                query = shorter
                found = await self.gather(limits, query, "", units)
        parts = [] if found else either(m, singular(food))
        for part in parts:  # "Chicken or paneer" may be two dishes.
            found += await self.gather(limits, part, "", units)
        if found and parts:
            missed.append(f"single dish with {listed(parts)}")
        if not found and limits.get("max_spice") == 1:
            found = await self.gather(dict(limits, max_spice=2), query, "", units)
            if found:
                missed.append("dish marked 0 or 1 for spice")
        if not found and wish.cheaper:
            limits.pop("max_price", None)
            return await self.say(
                "Those are already the lowest prices I can find within your limits. Try another "
                "dish or cuisine.",
                "Aapki limits mein isse sasta kuch nahi mila. Koi aur dish ya cuisine try karein.",
            )
        if not found and wish.cuisine == "dessert" and not query:
            limits.pop("cuisine")  # Other places sell sweets too. Still only sweet dishes.
            for word in ("jamun", "brownie"):
                found += await self.gather(limits, word, "", units)
            missed += ["open dessert restaurant"] if found else []
        if not found and wish.inferred and limits.pop("cuisine", None):
            missed.append(f"{wish.cuisine} places")
            found = await self.gather(limits, query, period, units)
        if found and wish.meal not in {"", "now"} and not query and "cuisine" not in limits:
            if wish.meal == "full":  # A sweet or a snack is no full meal, whatever the hour.
                found = [x for x in found if self.main(x)]
            typical = [x for x in found if self.typical(x, period)]
            if not found:
                self.memory["cards"] = []
                return await self.say(
                    "I found only snacks and sweets within your limits, not a full meal. Which "
                    "dish or cuisine should I look for?",
                    "Aapki limits mein sirf snacks aur meetha mila, poora khana nahi. Kaunsi dish "
                    "ya cuisine dekhoon?",
                )
            if period == "evening_snack" and not typical:
                last = await self.gather(limits, "roll", "", units)
                typical = [x for x in last if self.typical(x, period)]
            if period == "evening_snack" and not typical:
                self.memory["cards"] = []
                return await self.say(
                    "I looked for chaat, puri, vada and rolls and found no such snack that fits "
                    "what you asked for. Which other dish or cuisine should I look for?",
                    "Maine chaat, puri, vada aur rolls dhoonde, lekin aapki limits mein aisa koi "
                    "snack nahi mila. Kaunsi doosri dish ya cuisine dekhoon?",
                )
            found = typical or found
        if wish.others:
            ids = {card["dish"]["id"] for card in shown}
            found = [x for x in found if x.dish.id not in ids] or found
        if not found:
            # The baseline search explains why: diet, allergens, budget, time or no such dish.
            empty = _plan("search", None, units if units > 1 else None)
            whole = await self.search(**dict(limits, query=asked, limit=30)) if asked else None
            # Explain the phrase as said if the menus know it, otherwise its food words.
            known = whole and whole.conflict_summary
            empty.query = asked if known else singular(food) or asked
            if re.search(r"\bice[ -]?cream\b", m.text) and not known:
                empty.query = "ice cream"
            empty.filters = dict(filters)
            if wish.cuisine and not wish.inferred:
                empty.filters["cuisine"] = wish.cuisine
            for key in ("min_spice", "max_spice"):
                if limits.get(key) is not None:
                    empty.filters[key] = limits[key]
            return await self.find(empty)
        keys = {
            "price": lambda x: (x.dish.price, x.dish.id),
            "eta": lambda x: (x.eta.total_minutes or 10**6, x.dish.id),
            "rating": lambda x: (-x.restaurant.rating, -x.dish.rating, x.dish.id),
            "fit": lambda x: (
                -_score_match(x, period, parse_open_hours(x.restaurant.open_hours))[0], x.dish.id
            ),
        }
        if query and not wish.meal:
            keys["fit"] = lambda x: 0  # A named dish keeps the service's order, however asked.
        chosen, repeats, names = [], [], set()
        for match in sorted(found, key=keys[wish.order]):  # Different dishes come first.
            (repeats if match.dish.name in names and not query else chosen).append(match)
            names.add(match.dish.name)
        chosen += repeats
        self.show(chosen, units)
        await self.emit("recommendations", cards=self.memory["cards"])
        await self.explain(wish, period, missed, query)
        if set(m.unknown) - set(query.split()):
            await self.say(
                "I skipped a word I don't know. If it was an allergy, a diet or a limit, please "
                "say it another way.",
                "Ek shabd samajh nahi aaya. Agar woh allergy, diet ya limit thi, to doosre "
                "shabdon mein likhein.",
            )

    def unclear_allergen(self, m):
        """"Rice, hold the egg": an allergen named in a sentence that is not a plain request for it.

        Nobody can list every way to say it. Searching would ignore what may be an allergy, or
        even show that food. One question costs much less.
        """
        kept_out = set(self.memory.get("limits", {}).get("allergens", []))
        if set(m.allergens) <= kept_out:
            return False
        if avoiding(m):
            return bool(left_over(m, kept_out))  # "Only milk is a problem, eggs turned up too"
        if set(m.slips) - _BROWSING:
            return True  # "Nto egg"
        if welcomed(m):
            return False  # "Extra cashews please"
        if put_away(m) or warned(m):
            return True  # "Love prawns, they send me to the ER"
        others = {w for w in m.dish.split() if w in FOOD and not label(w)}
        joined = m.said("and", "or", "aur", "ya", "with", "plus", "wala", "wali")
        apart = bool(others) and (bool(m.unknown) or not joined)
        for clause in re.split(r"[,.;:!?]+", m.text):
            words = [TRANSLATE.get(w, w) for w in WORD.findall(clause)]
            # Side by side they are one dish name, and the search explains any conflict with it.
            run, name = [], False
            for i, word in enumerate([*words, ""]):
                if word in FOOD | MODIFIERS or label(word) or word and word in m.unknown:
                    run.append(i)
                    continue
                part = {words[j] for j in run}
                name = name or any(map(label, part)) and bool(others & part)
                run = []
            if name:
                return False
        # "Egg is off limits", with or without another food. Judged as typed: spelling repair
        # turned "swell up" into "sell".
        typed = [WORD.findall(p) for p in re.split(r"[,.;:!?]+", tidy(m.raw, mend=False))]
        # "Prawns, then ambulance": what is not understood may be about the food in another part.
        return apart or any(
            not recognised(w) and w not in _BROWSING | HARMLESS for words in typed for w in words
        ) or any(any(map(label, words)) and _ASIDE & set(words) for words in typed)

    async def dish_named(self, m):
        """Whether the menus have a dish called by an allergen and the unknown words beside it."""
        beside = "|".join(map(re.escape, {*m.unknown, *filter(label, m.words)})) or "$^"
        beside = f"(?:{beside})"
        phrase = re.search(rf"\b{beside}(?: {beside})+\b", " ".join(m.text.split()))
        if not phrase or m.slips or not any(map(label, phrase[0].split())):
            return False
        limits = dict(self.memory.get("limits", {}), limit=1, availability="all")
        found = await self.search(**limits, query=phrase[0])
        return bool(found and (found.matches or found.conflict_summary))

    @staticmethod
    def harmed(m):
        """Something makes this customer ill, but it is not a word our menus record."""
        return bool(
            not m.allergens and (m.unknown or set(m.words) & THIRST) and set(m.words) & HARM
            and not EXCLUSION.search(m.text)
            or not m.allergens and _SICKENS.search(m.text)
        )

    async def doubt(self, about=None, m=None):
        """Ask one question about a possible restriction and remember that it is open.

        Only labels and public food words are kept, never the customer's own words.
        """
        if about:
            self.memory["doubt"] = {
                "about": about, "names": left_over(m, set(self.memory.get("limits", {}).get(
                    "allergens", []))) or list(m.allergens) if about == "allergen" else [],
                "food": " ".join(w for w in m.dish.split() if w in FOOD and not label(w)),
            }
        self.memory.pop("pending", None)
        doubt = self.memory["doubt"]
        self.intent = "search"
        await self.emit("clarification_required", reason=doubt["about"])
        if doubt["about"] == "diet":
            return await self.say(
                "Which diet should I follow: veg, eggetarian, jain or non-veg? Menus record no "
                "other diet.",
                "Kaunsi diet rakhoon: veg, eggetarian, jain ya non-veg? Menu mein aur koi diet "
                "record nahi hai.",
            )
        if doubt["names"]:
            names = listed(doubt["names"])
            return await self.say(
                f"Should I leave out dishes that list {names}? Please reply yes or no.",
                f"Kya {names} wali dishes hata doon? Haan ya nahi likhein.",
            )
        await self.say(
            "Is there something you must avoid? Menus record only dairy, egg, gluten, peanut, "
            "shellfish, soy and tree nuts. Name one of them, or reply “none”.",
            "Kya kuch avoid karna hai? Menu mein sirf dairy, egg, gluten, peanut, shellfish, soy "
            "aur tree nuts record hain. Inmein se naam likhein, ya “none”.",
        )

    async def answered(self, raw, m):
        """The message to act on, once a reply settles an open question. None when that is all."""
        bare_words = set(m.words) <= YES | GLUE | _DECLINED | MEANINGS["thanks"]
        declined = bare_words and bool(set(m.words) & _DECLINED)
        if self.memory.get("need_budget") and self.memory.get("pending") == "budget":
            if declined or re.fullmatch(r"(?:no|any|koi) (?:price |upper )?(?:limit|budget)\W*",
                                        raw.casefold()):
                await self.rebudget(None)
                return raw, None
        doubt = self.memory.get("doubt")
        if not doubt:
            return raw, m
        food, names = doubt["food"], []
        declined = declined or doubt["about"] == "allergen" and no_allergies(raw)
        if doubt["about"] == "allergen":
            if doubt["names"] and bare_words and set(m.words) & YES and not declined:
                names = doubt["names"]
            elif m.allergens and all(w in GLUE | YES or label(w) for w in m.words):
                names = m.allergens  # "Egg and soy"
            elif not declined:
                return raw, m  # Read as usual. `still_open` asks again unless it is settled.
            text = food + "".join(f" without {name.replace('_', ' ')}" for name in names)
        elif set(m.words) & DIETS and not m.diet_doubt:
            text = raw if set(m.dish.split()) & FOOD else f"{raw} {food}"
        elif declined:
            text = food
        else:
            return raw, m
        del self.memory["doubt"]
        self.provider = self.advisor = None  # These are not the customer's own words.
        text = text.strip() or "suggest something"
        return text, message(text)

    def still_open(self, m, plan):
        """Whether a possible restriction is unanswered. Only then is the question repeated."""
        doubt = self.memory.get("doubt")
        if not doubt:
            return False
        names = set(doubt["names"])
        settled = doubt["about"] == "allergen" and (
            names and (names <= set(self.memory.get("limits", {}).get("allergens", []))
                       or names <= set(m.allergens))  # Excluded, or plainly asked for.
            or not names and avoiding(m)
        )
        if settled:
            del self.memory["doubt"]
            return False
        return not (plan and plan.operation in {"view", "remove"} or m.asking and topic(m))

    def wanted(self, match):
        """Not a food this message said no to. The search tool has no filter for that."""
        name = match.dish.name.casefold()
        return not any(word.rstrip("s") in name for word in self.unwanted)

    @staticmethod
    def main(match):
        return match.restaurant.cuisine.casefold() != "desserts" and not is_drink(
            match.dish.name
        ) and not (
            set(WORD.findall(match.dish.name.casefold())) & SNACKS
        )

    @staticmethod
    def typical(match, period):
        """Whether a dish is what people mean by this meal, going by its name alone."""
        name = match.dish.name.casefold()
        if period == "evening_snack":
            return bool(set(WORD.findall(name)) & SNACKS)
        return any(word in name for word in _PERIOD_KEYWORDS[period])

    async def gather(self, limits, query, period, units=1):
        """Search pages, plus the two dishes most typical of a meal. One dish per restaurant."""
        cap = self.memory["limits"].get("max_total_paise")
        base = dict(limits, limit=30)  # One dish per restaurant, and no city has more.
        if query:
            base["query"] = query
        page = await self.search(**base)
        if page is None:
            return []
        found = [x for x in page.matches if self.wanted(x)]
        cap = min(filter(None, (cap, page.constraints.max_total_paise)), default=None)
        if found and period and "cuisine" not in limits:
            snack = period == "evening_snack"
            for word in ("chaat", "puri", "vada") if snack else _PERIOD_KEYWORDS[period][:2]:
                extra = await self.search(**dict(limits, query=word, limit=10))
                found += filter(self.wanted, extra.matches if extra else [])
        unique = {x.dish.id: x for x in found if not cap or x.dish.price * 100 * units <= cap}
        return list(unique.values())

    async def explain(self, wish, period, missed, query):
        english, hindi = PERIOD[period]
        now = self.now()
        clock = f"{now.hour % 12 or 12}:{now:%M} {'am' if now.hour < 12 else 'pm'}"
        if missed:
            await self.say(
                f"I found no {' or '.join(missed)} within your limits, so here is what does fit.",
                "Aapki limits mein woh nahi mila, isliye yeh options hain.",
            )
        if wish.meal == "brunch":
            text = (f"Menus have no brunch label, so I looked at {english} dishes.",
                    f"Menu mein brunch nahi hai, isliye {hindi} ki dishes dekhi.")
        elif wish.meal == "full":
            text = (f"Here are main dishes for {english}. Menus don't record portion sizes.",
                    f"{hindi.capitalize()} ke liye yeh main dishes. Portion menu mein nahi likha.")
        elif wish.meal == "now":
            text = (f"It's {clock}, so I looked for {english}.",
                    f"Abhi {clock} hai, isliye {hindi}.")
        elif wish.meal:
            text = (f"Here are ideas for {english}.", f"{hindi.capitalize()} ke liye yeh options.")
        elif wish.order == "price":
            text = ("Lowest prices first.", "Sabse kam daam pehle.")
        elif wish.order == "eta":
            text = ("Fastest estimated delivery first. Times are simulated.",
                    "Sabse jaldi pahunchne wale pehle. Samay simulated hai.")
        elif wish.order == "rating":
            text = ("Highest-rated restaurants first.", "Sabse achhi rating wale pehle.")
        else:
            text = ("Here are matching options.", "Yeh options mile.")
        notes = []
        if wish.unverified:
            notes.append((f"Menus have no portion or nutrition details, so I can't verify "
                          f"'{wish.unverified}'.",
                          f"Menu mein portion ya nutrition nahi hai, isliye '{wish.unverified}' "
                          "verify nahi ho sakta."))
        elif wish.served:
            notes.append(("Menus don't record what is served hot or cold, so these are only "
                          "suggestions.",
                          "Garam ya thanda menu mein nahi likha, isliye yeh sirf suggestions."))
        elif wish.untracked:
            notes.append(("Menus don't record taste or mood, so these are only suggestions.",
                          "Menu mein swaad ya mood nahi likha, isliye yeh sirf suggestions hain."))
        if wish.min_spice is not None or wish.max_spice is not None:
            notes.append(("Spice levels come from the menus and can't be guaranteed.",
                          "Spice level menu se hai, guarantee nahi."))
        notes.append(("Cross-contact is unknown.", "Cross-contact ka pata nahi hai."))
        await self.say(*(" ".join(part) for part in zip(text, *notes, strict=True)))
        if wish.unverified:
            self.memory["pending"] = "dish"
            await self.emit("clarification_required", reason="dish")
            return await self.say(
                "Would you prefer mild spice, a lower price, or a specific dish?",
                "Kam teekha, sasta ya koi khaas dish chahiye?",
            )
        if wish.open:
            self.memory["pending"] = "dish"
            await self.emit("clarification_required", reason="dish")
            await self.say(
                "What are you in the mood for: something spicy, mild, sweet or quick?",
                "Kya mann hai: teekha, halka, meetha ya jaldi milne wala?",
            )

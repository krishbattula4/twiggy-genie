"""Run chat requests in this process against the real search service, with no model and no network.

Only searching is wired up. A request that tries to touch a cart is reported, never carried out.
"""

import asyncio
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.commerce.catalog import discover
from app.commerce.context import Context
from app.commerce.contracts import Conflict, Effective, Filters
from app.genie.assistant import Assistant
from app.genie.gateway import Rejected

LIMIT = 6  # The gateway allows this many tool calls in one turn.


class Shopper(Context):
    """A customer with saved rules and the city's default destination."""

    def __init__(self, db, city, diet="nonveg", allergens=(), budget=None):
        self.db, self.city = db, city
        self.profile = SimpleNamespace(city=city)
        self.rules = Effective(
            diet=diet, allergens=sorted(allergens), unresolved=[],
            max_total_paise=budget * 100 if budget else None, max_eta_minutes=None,
        )

    def destination(self, address_id=None):
        return SimpleNamespace(city=self.city, source="seed")


class Talk:
    """One conversation. Memory carries over from turn to turn, as it does in the app."""

    def __init__(self, shopper, assistant=Assistant):
        self.shopper, self.assistant, self.memory = shopper, assistant, {}

    def say(self, text):
        out = SimpleNamespace(calls=[], cards=[], others=[], said=[], ask=None, error=None)

        async def emit(kind, **data):
            if kind == "recommendations":
                if data.get("alternative"):  # Labelled as not what was asked for.
                    out.others = data["cards"]
                else:
                    out.cards = data["cards"]
            elif kind == "assistant_delta":
                out.said.append(data["text"])
            elif kind == "clarification_required":
                out.ask = data["reason"]

        async def call(name, **args):
            out.calls.append((name, args))
            if len(out.calls) > LIMIT:
                raise ValueError("Too many tool calls")
            if name == "view_cart":  # Nothing can be added here, so the cart is always empty.
                return SimpleNamespace(
                    cart_id=UUID(int=2), version=1, lines=[], total_paise=0, restaurant=None,
                    constraints=SimpleNamespace(max_total_paise=None), model_dump=lambda **_: {},
                )
            if name not in {"search_restaurants", "get_menu"}:
                raise LookupError(name)
            place = args.pop("restaurant_id", None)
            try:
                return discover(self.shopper, Filters.model_validate(args), place)
            except Conflict as exc:
                raise Rejected(exc.code) from exc

        turn = SimpleNamespace(
            text=text, session=UUID(int=1), request_id=uuid4(), action=None, past_orders=None
        )
        chat = self.assistant(turn, self.memory, emit, None, [], lambda: _none())
        try:
            asyncio.run(chat.run(call, None))
        except Exception as exc:  # Reported by the caller, which knows what was expected.
            out.error = f"{type(exc).__name__}: {str(exc)[:80]}"
        out.reply = " ".join(out.said)
        return out


async def _none():
    return []

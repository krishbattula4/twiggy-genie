"""Pinned official MCP client. No model access to transport or capabilities."""

import json
from contextlib import asynccontextmanager
from time import monotonic

import httpx2
from jsonschema import Draft202012Validator
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from ..commerce.contracts import MESSAGES, Basket, Quote, Receipt
from ..mcp_tools import DEFINITIONS, TOOLS, Failure

LABELS = {
    "search_restaurants": "Searching eligible restaurants",
    "get_menu": "Checking menu options",
    "view_cart": "Checking your cart",
    "add_to_cart": "Updating your cart",
    "preview_order": "Validating your order preview",
    "place_order": "Submitting your approval",
    "track_order": "Tracking your simulated order",
    "cancel_order": "Requesting cancellation",
}


class Rejected(Exception):
    def __init__(self, code, challenge=None):
        self.code, self.challenge = code, challenge


def validate(name, result):
    data = result.structured_content
    if not isinstance(data, dict) or len(json.dumps(data, ensure_ascii=False).encode()) > 131072:
        raise ValueError
    Draft202012Validator(DEFINITIONS[name].output_schema).validate(data)
    if result.is_error:
        error = Failure.model_validate(data, extra="forbid")
        if error.error not in MESSAGES:
            raise ValueError
        raise Rejected(error.error, error.second_challenge)
    obj = TOOLS[name].output.model_validate_json(json.dumps(data), strict=True, extra="forbid")
    cart = obj.cart if isinstance(obj, (Quote, Receipt)) else obj
    if isinstance(cart, Basket):
        if (
            cart.version < 1
            or cart.total_paise != sum(line.subtotal_paise for line in cart.lines)
            or any(
                line.unit_paise != line.dish.price * 100
                or line.unit_paise <= 0
                or not 1 <= line.quantity <= 99
                or line.quantity * line.unit_paise != line.subtotal_paise
                for line in cart.lines
            )
        ):
            raise ValueError
    if isinstance(obj, (Quote, Receipt)) and (
        not obj.simulated
        or not cart.lines
        or cart.blockers
        or not cart.restaurant
        or not cart.eta
        or cart.eta.total_minutes is None
    ):
        raise ValueError
    if isinstance(obj, Receipt) and (
        not obj.events
        or obj.status != obj.events[-1].status
        or obj.status
        not in {"PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"}
    ):
        raise ValueError
    return obj


@asynccontextmanager
async def connect(origin, authorization, emit):
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": authorization},
            trust_env=False,
            follow_redirects=False,
            timeout=7,
        ) as transport,
        Client(
            streamable_http_client(origin + "/mcp", http_client=transport), read_timeout_seconds=7
        ) as client,
    ):
        listing = (await client.list_tools()).tools
        if len(listing) != 8 or {t.name: (t.input_schema, t.output_schema) for t in listing} != {
            k: (t.input_schema, t.output_schema) for k, t in DEFINITIONS.items()
        }:
            raise ValueError
        gateway = Gateway(client, emit)
        yield gateway


class Gateway:
    def __init__(self, client, emit):
        self.client, self.emit, self.count = client, emit, 0
        self.limit = 6

    def allow(self, extra):
        """Host code only: a past order needs one cart change for each of its dishes."""
        self.limit += min(max(extra, 0), 10)

    async def __call__(self, name, **args):
        if self.count >= self.limit:
            raise ValueError
        TOOLS[name].args.model_validate(args)
        Draft202012Validator(DEFINITIONS[name].input_schema).validate(args)
        self.count += 1
        start = monotonic()
        await self.emit("tool_started", name=name, label=LABELS[name])
        outcome = "interrupted"
        try:
            result = validate(name, await self.client.call_tool(name, args))
            outcome = "ok"
            return result
        except Rejected as exc:
            outcome = exc.code
            raise
        finally:
            await self.emit(
                "tool_finished" if outcome == "ok" else "tool_failed",
                name=name,
                outcome=outcome,
                ms=round((monotonic() - start) * 1000),
            )

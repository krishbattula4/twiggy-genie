"""Single-step function selection. No provider transcript or tool response is sent back."""

import asyncio
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from time import monotonic
from uuid import UUID

import anyio
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models import ProviderLedger
from . import store
from .eligibility import permitted
from .language import VOCAB

MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
PROMPT = """Select one Twiggy tool from the ordered request words and prior operation.
Private details have been omitted. Use the preceding turn to interpret short replies.
Reply with exactly one tool call and no text before, beside or after it.
You choose only the tool. The host already holds the chosen option, dish, quantity, cart line,
price, diet and IDs, and supplies them itself. Words may be missing; never ask for or add them.
Arguments: search_restaurants takes only focus. Every other tool takes none: send exactly {}.
- search_restaurants: find dishes, cuisines, or restaurants; set focus (cuisine, name, general).
- get_menu: view the menu of a previously shown restaurant (when available).
- view_cart: read the current basket, items, or total (e.g., show cart, cart dikhao).
- add_to_cart: add/select a shown option or dish (add, choose, select, pick, daalo, jod,
  pehla, dusra), set/update/change/make a quantity, remove a line (hatao), or swap/replace
  a dish (badlo). Choose add_to_cart directly for cart changes instead of view_cart first.
- preview_order: create a priced order review/quote (preview, checkout, review, ready to
  order). Preview never places or authorizes an order.
For a bare ordinal or number replying to a pending dish/line/quantity/swap ask, match edit.
Keep constraints, IDs, prices, and approvals with the host. Never infer authorization."""
DESCRIPTIONS = {
    "search_restaurants": (
        "Discover dishes, cuisines, or restaurants matching preferences. "
        "Set focus to cuisine, name, or general."
    ),
    "get_menu": "Browse the menu of a previously shown restaurant.",
    "view_cart": "Read or check current cart contents, lines, or total.",
    "add_to_cart": (
        "Add or select a dish/option, set or change quantity, remove a line, "
        "or substitute/swap a dish in the cart. No arguments: the host supplies the "
        "option, quantity and line."
    ),
    "preview_order": (
        "Create a priced order preview/quote for user review. Does not place an order."
    ),
}
CONTEXT_PENDING = frozenset(
    {
        "none",
        "diet",
        "dish",
        "line",
        "quantity",
        "budget",
        "city",
        "swap",
        "allergen",
        "destination",
        "review",
        "order",
        "intent",
        "privacy",
    }
)
CONTEXT_OPS = frozenset(
    {"none", "search", "menu", "view", "add", "set", "remove", "swap", "preview"}
)
CONTEXT_EDITS = frozenset({"none", "add", "set", "remove", "swap"})
CONTEXT_KEYS = frozenset({"options", "cart_lines", "pending", "last_op", "edit"})

# Only ordering language crosses the unpaid provider boundary. Omit preferences,
# entities, free text, prices and quantities even when the local parser knows them.
REQUEST_WORDS = frozenset(
    """
show find suggest recommend browse list food options option dish dishes restaurant restaurants
menu cuisine cart basket contents check total add another again make set change update increase
decrease reduce quantity count remove previous last this that replace swap with different
instead other same first second third fourth fifth checkout preview review view select item
items picked chosen already so far line lines choose pick dikha dikhao karo kar daal daalo jod
hata hatao badal badlo pehla pehli dusra doosra dusri teesra isko iska wala wali aur
""".split()
)


def format_context(context: dict | None) -> str:
    if context is None:
        return ""
    if type(context) is not dict or not set(context) <= CONTEXT_KEYS:
        raise ValueError
    options = context.get("options", 0)
    cart_lines = context.get("cart_lines")
    pending = context.get("pending", "none")
    last_op = context.get("last_op", "none")
    edit = context.get("edit", "none")
    if type(options) is not int or not 0 <= options <= 5:
        raise ValueError
    if cart_lines is not None and (type(cart_lines) is not int or not 0 <= cart_lines <= 99):
        raise ValueError
    if (
        type(pending) is not str
        or pending not in CONTEXT_PENDING
        or type(last_op) is not str
        or last_op not in CONTEXT_OPS
        or type(edit) is not str
        or edit not in CONTEXT_EDITS
    ):
        raise ValueError
    # Only the conversational referent matters. Counts and dietary/privacy
    # clarification categories stay local.
    referent = pending if pending in {"dish", "line", "quantity", "swap"} else "none"
    return (
        f"Prior operation={last_op}; pending reference={referent}; edit={edit}; "
        f"options shown={'yes' if options else 'no'}\n"
    )


@dataclass
class Proposal:
    name: str
    args: dict
    # Retain the original Content including ID and thought signatures only in memory.
    content: object = None


def declarations(names):
    return [
        dict(
            name=name,
            description=DESCRIPTIONS[name],
            parameters_json_schema={
                "type": "object",
                "properties": {"focus": {"type": "string", "enum": ["cuisine", "name", "general"]}}
                if name == "search_restaurants"
                else {},
            },
        )
        for name in names
    ]


def validate(proposal, names):
    if proposal.name not in names or type(proposal.args) is not dict:
        raise ValueError
    if proposal.args and (
        proposal.name != "search_restaurants"
        or set(proposal.args) != {"focus"}
        or proposal.args["focus"] not in ("cuisine", "name", "general")
    ):
        raise ValueError
    return proposal


def retry_at(headers, status):
    value = headers.get("retry-after") if headers else None
    if value:
        try:
            if value.isdigit():
                return datetime.now(UTC) + timedelta(seconds=int(value))
            return parsedate_to_datetime(value).astimezone(UTC)
        except (ValueError, TypeError, OverflowError):
            pass
    if status == 429:
        return datetime.now(UTC) + timedelta(minutes=1)


def provider_input(tokens, names, context):
    # Accept only finite grammar symbols and bounded nonpersonal state, never raw messages.
    if (
        type(tokens) is not tuple
        or not 1 <= len(tokens) <= 70
        or any(
            type(word) is not str or word not in VOCAB | {"NUMBER", "ITEM"} for word in tokens
        )
        or not names
        or any(name not in DESCRIPTIONS for name in names)
    ):
        raise ValueError
    prefix = format_context(context)
    words = [word for word in tokens if word in REQUEST_WORDS]
    if not words and context and context.get("pending") in {"dish", "line", "swap", "quantity"}:
        if len(tokens) == 1 and tokens[0] in {"NUMBER", "one", "two", "three", "ek", "do"}:
            words = ["number"]
    if not words:
        raise store.LocalOnly
    grammar = prefix + "Request: " + " ".join(words)
    return grammar, sorted(set(names))


class Gemini:
    def __init__(self, engine, *, budget_scope="p6", budget_run=None, owner=None, token_id=None):
        if budget_scope not in store.BUDGET_CAPS:
            raise ValueError("Unknown provider budget")
        self.budget_run = budget_run
        self.budget_scope = budget_scope
        self.engine = engine
        self.owner = owner
        self.token_id = token_id
        self.model = os.getenv("GEMINI_MODEL", MODELS[0])
        if self.model not in MODELS:
            raise ValueError("Unsupported model")

    def for_user(self, owner, token_id):
        return Gemini(
            self.engine,
            budget_scope=self.budget_scope,
            budget_run=self.budget_run,
            owner=owner,
            token_id=token_id,
        )

    def available(self):
        try:
            if not os.getenv("GEMINI_API_KEY", "").strip():
                return False
            ledger_id = UUID(os.getenv("PROVIDER_LEDGER_ID", ""))
            with Session(self.engine) as db:
                if not permitted(db, self.owner, self.token_id):
                    return False
                ledger = db.get(ProviderLedger, 1)
                return bool(ledger and ledger.accepts_provider(ledger_id))
        except (ValueError, SQLAlchemyError):
            return False

    async def propose(
        self, tokens: tuple[str, ...], names, request_id, metrics, context: dict | None = None
    ):
        grammar, names = provider_input(tokens, names, context)
        try:
            ledger_id = UUID(os.getenv("PROVIDER_LEDGER_ID", ""))
        except ValueError:
            raise store.LocalOnly from None
        if not await asyncio.to_thread(self.available):
            raise store.LocalOnly
        from google import genai
        from google.genai import errors, types

        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            raise store.LocalOnly
        tools = declarations(names)
        if len((PROMPT + grammar + json.dumps(tools)).encode()) > 6000:
            raise ValueError
        config = types.GenerateContentConfig(
            system_instruction=PROMPT,
            tools=[types.Tool(function_declarations=tools)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            automatic_continuation=False,
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="ANY", allowed_function_names=names
                )
            ),
            max_output_tokens=512,
            candidate_count=1,
        )
        options = dict(trust_env=False, follow_redirects=False)
        http = types.HttpOptions(
            base_url="https://generativelanguage.googleapis.com",
            timeout=15000,
            retry_options=types.HttpRetryOptions(attempts=1),
            client_args=options,
            async_client_args=options,
        )
        with genai.Client(api_key=key, vertexai=False, http_options=http) as sdk:
            async with sdk.aio as client:
                try:
                    ticket = await asyncio.to_thread(
                        store.reserve,
                        self.engine,
                        request_id,
                        self.model,
                        8192,
                        scope=self.budget_scope,
                        run_id=self.budget_run,
                        ledger_id=ledger_id,
                        owner=self.owner,
                        token_id=self.token_id,
                    )
                except SQLAlchemyError:
                    raise store.LocalOnly from None
                stats = {"model": self.model, "chunks": 0, "status": None, "outcome": "interrupted"}
                metrics.append(stats)
                start = monotonic()
                retry = None
                try:
                    stream = await client.models.generate_content_stream(
                        model=self.model, contents=grammar, config=config
                    )
                    calls, parts, stop = [], [], None
                    async for chunk in stream:
                        stats.setdefault("first_chunk_ms", round((monotonic() - start) * 1000))
                        stats["chunks"] += 1
                        stats["status"] = 200
                        if chunk.model_version in MODELS:
                            stats["version"] = chunk.model_version
                        if usage := chunk.usage_metadata:
                            stats.update(
                                input=usage.prompt_token_count,
                                output=usage.candidates_token_count,
                                thinking=usage.thoughts_token_count,
                            )
                        for candidate in chunk.candidates or []:
                            if candidate.finish_reason:
                                stop = candidate.finish_reason
                            for part in getattr(candidate.content, "parts", None) or []:
                                parts.append(part)
                                if call := part.function_call:
                                    if call.partial_args or call.will_continue:
                                        raise ValueError
                                    calls.append(call)
                    if stop != types.FinishReason.STOP or len(calls) != 1:
                        raise ValueError
                    call = calls[0]
                    proposal = validate(
                        Proposal(
                            call.name, call.args or {}, types.Content(role="model", parts=parts)
                        ),
                        names,
                    )
                    stats["outcome"] = "ok"
                    stats["function"] = proposal.name
                    return proposal
                except errors.APIError as exc:
                    stats.update(status=exc.code, outcome="provider_error")
                    # Record only fixed categories. Error messages may include private values.
                    detail = str(exc).casefold()
                    for phrase, category in (
                        ("api key not valid", "invalid_key"),
                        ("api_key_invalid", "invalid_key"),
                        ("billing", "billing"),
                        ("location", "region"),
                        ("quota", "quota"),
                        ("not found", "model_unavailable"),
                        ("permission", "permission"),
                        ("not supported", "unsupported"),
                        ("invalid argument", "invalid_argument"),
                    ):
                        if phrase in detail:
                            stats["reason"] = category
                            break
                    retry = retry_at(getattr(exc.response, "headers", {}), exc.code)
                    if exc.code == 429:
                        raise store.Quota from None
                    raise RuntimeError from None
                except ValueError:
                    stats["outcome"] = "invalid_proposal"
                    raise
                finally:
                    stats["ms"] = round((monotonic() - start) * 1000)
                    with anyio.CancelScope(shield=True):
                        await asyncio.to_thread(store.settle, self.engine, ticket, stats, retry)

"""Single-step function selection. No provider transcript or tool response is sent back."""

import asyncio
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from time import monotonic

import anyio

from . import store
from .language import VOCAB

MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
PROMPT = """Select one Twiggy operation for the latest English, Hindi or Hinglish request.
ITEM represents local food or merchant words. NUMBER is resolved locally.
Keep all edits, quantities, filters and references with the host.
Search for suggestions or ambiguous food. A cart question means view_cart.
Use add_to_cart for quantity changes including removals, only when available.
Preview only requests a review. Never infer payment or authorization."""
DESCRIPTIONS = {
    "search_restaurants": "Find dishes or restaurants. Choose search focus if evident.",
    "get_menu": "Find dishes from the selected restaurant.",
    "view_cart": "Inspect the current basket.",
    "add_to_cart": "Request a host-validated basket edit.",
    "preview_order": "Show a quote for review.",
}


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


class Gemini:
    def __init__(self, engine):
        self.engine = engine
        self.model = os.getenv("GEMINI_MODEL", MODELS[0])
        if self.model not in MODELS:
            raise ValueError("Unsupported model")

    async def propose(self, tokens: tuple[str, ...], names, request_id, metrics):
        # Accept only finite grammar symbols, never a raw message or a catalog value.
        if (
            type(tokens) is not tuple
            or not 1 <= len(tokens) <= 70
            or any(
                type(word) is not str or word not in VOCAB | {"NUMBER", "ITEM"} for word in tokens
            )
            or any(name not in DESCRIPTIONS for name in names)
        ):
            raise ValueError
        grammar = " ".join(tokens)
        from google import genai
        from google.genai import errors, types

        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            raise RuntimeError("No key")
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
                ticket = await asyncio.to_thread(
                    store.reserve, self.engine, request_id, self.model, 8192
                )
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
                        stats["chunks"] += 1
                        stats["status"] = 200
                        if chunk.model_version:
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
                    return proposal
                except errors.APIError as exc:
                    stats.update(status=exc.code, outcome="provider_error")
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

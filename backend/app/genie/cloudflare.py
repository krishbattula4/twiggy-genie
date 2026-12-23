"""Single stateless Workers AI Chat Completions request per admitted turn."""

import asyncio
import json
import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import anyio
import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import store
from .eligibility import (
    CF_INPUT_BYTES_LIMIT,
    CF_INPUT_TOKEN_BOUND,
    CF_MODEL,
    CF_OUTPUT_TOKEN_BOUND,
    cf_configured,
    cf_consented,
    cf_scope,
)
from .provider import PROMPT, Proposal, declarations, provider_input, retry_at, validate


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def record_usage(usage, stats):
    """Preserve conservative counts even when optional usage fields disagree."""
    if not isinstance(usage, dict):
        stats["usage_invalid"] = True
        raise ValueError
    prompt, completion = usage.get("prompt_tokens"), usage.get("completion_tokens")

    def valid(value, ceiling=131072):
        return type(value) is int and 0 <= value <= ceiling

    if not valid(prompt) or not valid(completion):
        stats["usage_invalid"] = True
        raise ValueError
    output = completion
    total = usage.get("total_tokens", prompt + completion)
    inconsistent = not valid(total, 262144) or total != prompt + completion
    if valid(total, 262144):
        # Charge any unclassified tokens at the more expensive output rate.
        output = max(output, total - prompt)
    details = usage.get("completion_tokens_details")
    if details is not None:
        reasoning = details.get("reasoning_tokens", 0) if isinstance(details, dict) else None
        if not valid(reasoning):
            inconsistent = True
        elif reasoning > completion:
            # Completion normally includes reasoning; conflicting details get no discount.
            output = max(output, completion + reasoning)
            inconsistent = True
    stats.update(
        input=max(stats.get("input", 0), prompt), output=max(stats.get("output", 0), output)
    )
    if inconsistent:
        stats["usage_invalid"] = True
        raise ValueError


def read_call(body, names, stats=None):
    """Process complete SSE records. Never forward provider text or reasoning."""
    raw = body.decode("utf-8").replace("\r\n", "\n")
    records = raw.split("\n\n")
    if records.pop().strip():
        raise ValueError
    name = call_id = ""
    arguments = []
    finished = done = usage_seen = False
    usage_stats = stats if stats is not None else {}
    for record in records:
        lines = record.splitlines()
        data = "\n".join(line[5:].lstrip(" ") for line in lines if line.startswith("data:"))
        if not data:
            continue
        if done:
            raise ValueError
        if data == "[DONE]":
            if not finished:
                raise ValueError
            done = True
            continue
        chunk = json.loads(data, object_pairs_hook=unique_keys)
        if "error" in chunk:
            raise ValueError
        if (usage := chunk.get("usage")) is not None:
            record_usage(usage, usage_stats)
            if usage_seen:
                usage_stats["usage_invalid"] = True
                raise ValueError
            usage_seen = True
            if finished and chunk["choices"] == []:
                continue
        if finished or len(chunk["choices"]) != 1:
            raise ValueError
        choice = chunk["choices"][0]
        delta = choice["delta"]
        if type(choice["index"]) is not int or choice["index"] != 0:
            raise ValueError
        if delta.get("role", "assistant") != "assistant" or "function_call" in delta:
            raise ValueError
        calls = delta.get("tool_calls") or []
        if len(calls) > 1 or delta.get("content") or delta.get("refusal"):
            raise ValueError
        if calls:
            call = calls[0]
            if type(call["index"]) is not int or call["index"] != 0:
                raise ValueError
            if call.get("type", "function") != "function":
                raise ValueError
            if call.get("id"):
                if call_id or type(call["id"]) is not str:
                    raise ValueError
                call_id = call["id"]
            function = call["function"]
            if function.get("name"):
                if name or function["name"] not in names:
                    raise ValueError
                name = function["name"]
            arguments.append(function.get("arguments", ""))
        if choice.get("finish_reason") is not None:
            if choice["finish_reason"] != "tool_calls":
                raise ValueError
            finished = True
    if not done or not call_id or not name:
        raise ValueError
    args = json.loads("".join(arguments), object_pairs_hook=unique_keys)
    return validate(Proposal(name, args), names)


@dataclass
class WorkersAI:
    engine: object
    owner: UUID | None = None
    token_id: UUID | None = None
    transport: httpx.AsyncBaseTransport | None = None

    def for_user(self, owner, token_id):
        return replace(self, owner=owner, token_id=token_id)

    def available(self):
        try:
            with Session(self.engine) as db:
                return cf_configured(db) and cf_consented(db, self.owner, self.token_id)
        except (ValueError, SQLAlchemyError):
            return False

    async def propose(self, tokens, names, request_id, metrics, context=None):
        grammar, names = provider_input(tokens, names, context)
        if not await asyncio.to_thread(self.available):
            raise store.LocalOnly
        functions = []
        for declaration in declarations(names):
            schema = declaration.pop("parameters_json_schema")
            functions.append(
                {
                    "type": "function",
                    "function": {
                        **declaration,
                        "parameters": {**schema, "additionalProperties": False},
                    },
                }
            )
        payload = {
            "model": CF_MODEL,
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": grammar},
            ],
            "tools": functions,
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": CF_OUTPUT_TOKEN_BOUND,
            "options": {"rejectIfBusy": True},
        }
        # The projection and declared tools are finite ASCII strings. With a byte-level
        # BPE tokenizer, this leaves at least 4 KiB for provider chat-template overhead.
        encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        if len(names) > 3 or len(encoded) > CF_INPUT_BYTES_LIMIT:
            raise store.LocalOnly
        account = os.getenv("CF_ACCOUNT_ID", "")
        url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
        headers = {
            "Authorization": "Bearer " + os.environ["CF_API_TOKEN"],
            "Accept-Encoding": "identity",
            "Content-Type": "application/json",
        }
        try:
            ticket = await asyncio.to_thread(
                store.reserve,
                self.engine,
                request_id,
                CF_MODEL,
                CF_INPUT_TOKEN_BOUND,
                scope=cf_scope(),
                ledger_id=UUID(os.environ["PROVIDER_LEDGER_ID"]),
                owner=self.owner,
                token_id=self.token_id,
            )
        except (KeyError, ValueError, SQLAlchemyError):
            raise store.LocalOnly from None

        stats = {"model": CF_MODEL, "outcome": "interrupted", "status": None, "chunks": 0}
        metrics.append(stats)
        retry = None
        try:
            async with (
                asyncio.timeout(15),
                httpx.AsyncClient(
                    transport=self.transport, trust_env=False, follow_redirects=False, timeout=15
                ) as client,
                client.stream("POST", url, headers=headers, content=encoded) as response,
            ):
                stats["status"] = response.status_code
                if response.status_code != 200:
                    retry = retry_at(response.headers, response.status_code)
                    stats["outcome"] = "provider_error"
                    if response.status_code == 429:
                        retry = max(
                            retry or datetime.now(UTC), datetime.now(UTC) + timedelta(minutes=1)
                        )
                        raise store.CloudflareExhausted
                    raise RuntimeError("provider_error")
                media = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if (
                    media != "text/event-stream"
                    or response.headers.get("content-encoding", "identity").lower() != "identity"
                ):
                    raise ValueError
                body = bytearray()
                async for part in response.aiter_bytes():
                    if len(body) + len(part) > 65536:
                        raise ValueError
                    body.extend(part)
                    stats["chunks"] += 1
                proposal = read_call(body, names, stats)
                if exceeds_bound(stats):
                    stats["outcome"] = "usage_limit"
                    raise store.CloudflareExhausted
                stats.update(outcome="ok", function=proposal.name)
                return proposal
        except (ValueError, AttributeError, TypeError, IndexError, KeyError, RecursionError):
            stats["outcome"] = "invalid_proposal"
            raise ValueError("invalid_proposal") from None
        except (httpx.HTTPError, TimeoutError):
            stats["outcome"] = "provider_error"
            raise RuntimeError("provider_error") from None
        finally:
            if exceeds_bound(stats) or stats.get("usage_invalid"):
                # Suspend all further admissions across modes if observed accounting
                # contradicts our bounds. The reservation and reported counts persist.
                retry = max(retry or datetime.now(UTC), datetime.now(UTC) + timedelta(days=1))
            with anyio.CancelScope(shield=True):
                await asyncio.to_thread(store.settle, self.engine, ticket, stats, retry)


def exceeds_bound(stats):
    return (
        stats.get("input", 0) > CF_INPUT_TOKEN_BOUND
        or stats.get("output", 0) > CF_OUTPUT_TOKEN_BOUND
    )

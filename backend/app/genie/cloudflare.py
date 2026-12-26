"""Single stateless Workers AI Chat Completions request per admitted turn."""

import asyncio
import json
import logging
import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID

import anyio
import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import advisor, store
from .eligibility import (
    CF_ADVICE_TOKEN_BOUND,
    CF_INPUT_BYTES_LIMIT,
    CF_INPUT_TOKEN_BOUND,
    CF_MODEL,
    CF_OUTPUT_TOKEN_BOUND,
    cf_configured,
    cf_consented,
    cf_scope,
)
from .provider import PROMPT, Proposal, declarations, provider_input, retry_at, validate

logger = logging.getLogger("uvicorn.error")
MAX_REPLY_BYTES = 65536
METERS = ("status", "ms", "bytes", "input", "output", "total", "cached", "reasoning")
# Documented finish reasons other than the accepted one. Anything else is recorded as unknown.
FINISHES = frozenset({"stop", "length", "content_filter", "function_call"})


def cooldown(stats, provider_deadline, now, output_bound=CF_OUTPUT_TOKEN_BOUND):
    """Choose a deadline only for the new attempt. Existing fences remain independent."""
    deadline = provider_deadline
    reason = "provider_retry_after"
    if exceeds_bound(stats, output_bound):
        reason, deadline = "token_bound", now + timedelta(days=1)
    elif stats.get("usage_invalid"):
        reason, deadline = "invalid_metering", now + timedelta(hours=1)
    elif stats.get("status") == 429:
        reason, deadline = "rate_limit", now + timedelta(minutes=1)
    if provider_deadline and provider_deadline > deadline:
        reason, deadline = "provider_retry_after", provider_deadline
    if deadline and deadline > now:
        stats["cooldown_reason"] = reason
        return deadline
    return None


class DuplicateKey(ValueError):
    pass


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKey
        result[key] = value
    return result


def invalid_usage(stats, reason):
    # Only fixed internal labels enter the attempt record, never upstream values.
    stats.update(usage_invalid=True, failure_reason=reason)
    raise ValueError


def record_usage(usage, stats):
    """Require one complete, consistent total. Any conflict keeps the highest charge."""

    def valid(value, ceiling=131072):
        return type(value) is int and 0 <= value <= ceiling

    if usage is None:
        invalid_usage(stats, "usage_missing")
    if type(usage) is not dict:
        invalid_usage(stats, "usage_shape")
    prompt, completion = usage.get("prompt_tokens"), usage.get("completion_tokens")
    total = usage.get("total_tokens")
    if valid(prompt):
        stats["input"] = prompt
    if valid(completion):
        stats["output"] = completion
    if valid(total, 262144):
        stats["total"] = total
    if not valid(prompt) or not valid(completion):
        stats["output"] = max(stats.get("output", 0), stats.get("total", 0))
        invalid_usage(stats, "usage_counts")

    failure = None
    if stats.get("total") != prompt + completion:
        # Charge any unclassified tokens at the more expensive output rate.
        stats["output"] = max(completion, stats.get("total", 0) - prompt)
        failure = "usage_total"
    elif not prompt or not completion:
        failure = "usage_zero"

    # The breakdowns are optional, but a reported one must fit inside its total.
    for group, field, label, whole in (
        ("prompt_tokens_details", "cached_tokens", "cached", prompt),
        ("completion_tokens_details", "reasoning_tokens", "reasoning", completion),
    ):
        details = usage.get(group)
        if details is None:
            continue
        part = details.get(field) if type(details) is dict else False
        if part is None:
            continue
        if not valid(part):
            failure = f"usage_{label}"
            continue
        stats[label] = part
        if part > whole:
            failure = f"usage_{label}_excess"
            if label == "reasoning":
                # Ambiguous breakdown: retain both at output rates.
                stats["output"] = max(stats["output"], completion + part)
    if failure:
        invalid_usage(stats, failure)


def read_call(body, names, stats=None, advice=False):
    """Read one complete Chat Completions object. Never forward provider text or reasoning."""
    stats = stats if stats is not None else {}
    try:
        try:
            reply = json.loads(body.decode("utf-8"), object_pairs_hook=unique_keys)
        except (ValueError, RecursionError):
            reply = None
        if type(reply) is not dict:
            invalid_usage(stats, "response_json")
        # Settle the accounting first, so a bad proposal still records what it cost.
        record_usage(reply.get("usage"), stats)
        return read_proposal(reply, names, stats, advice)
    except (ValueError, AttributeError, TypeError, IndexError, KeyError, RecursionError):
        raise ValueError("invalid_proposal") from None


def read_proposal(reply, names, stats, advice=False):
    stats["failure_reason"] = "response_shape"
    if reply.get("error") is not None or len(reply["choices"]) != 1:
        raise ValueError
    choice = reply["choices"][0]
    message = choice["message"]
    if type(choice["index"]) is not int or choice["index"] != 0 or message["role"] != "assistant":
        raise ValueError
    finish = choice["finish_reason"]
    if finish != "tool_calls":
        stats["failure_reason"] = f"finish_{finish}" if finish in FINISHES else "finish_reason"
        raise ValueError
    # Each rule has its own fixed label. The first broken rule is recorded, never its value.
    for field, label in (
        ("content", "tool_content"),
        ("refusal", "tool_refusal"),
        ("function_call", "tool_legacy_call"),
    ):
        if message.get(field):
            stats["failure_reason"] = label
            raise ValueError
    stats["failure_reason"] = "tool_call_count"
    calls = message["tool_calls"]
    if type(calls) is not list or len(calls) != 1:
        raise ValueError
    stats["failure_reason"] = "tool_metadata"
    call = calls[0]
    if call["type"] != "function" or type(call["id"]) is not str or not call["id"]:
        raise ValueError
    function = call["function"]
    name, arguments = function["name"], function["arguments"]
    if type(name) is not str or type(arguments) is not str:
        raise ValueError
    stats["failure_reason"] = "tool_unknown"
    if name not in names:
        raise ValueError
    stats["failure_reason"] = "tool_args_json" if arguments.strip() else "tool_args_empty"
    try:
        args = json.loads(arguments, object_pairs_hook=unique_keys)
    except DuplicateKey:
        stats["failure_reason"] = "tool_args_duplicate"
        raise
    stats["failure_reason"] = "tool_args_shape"
    if type(args) is not dict:
        raise ValueError
    stats["failure_reason"] = "tool_args_property"
    known = (
        advisor.CHOICES[name] if advice
        else declarations([name])[0]["parameters_json_schema"]["properties"]
    )
    if not set(args) <= set(known) and (known or not advice):
        raise ValueError
    # The shared validator still decides. Only missing or unlisted values are left to refuse here.
    stats["failure_reason"] = "tool_args_value"
    proposal = (
        advisor.check(name, args, names) if advice else validate(Proposal(name, args), names)
    )
    del stats["failure_reason"]
    return proposal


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
        if len(names) > 3:
            raise store.LocalOnly
        return await self.request(
            PROMPT, grammar, functions, names, CF_OUTPUT_TOKEN_BOUND, request_id, metrics
        )

    async def advise(self, situation, names, request_id, metrics):
        """One opinion for the understanding layer, under the same consent, ledger and limits."""
        if not situation.isascii() or not set(names) <= set(advisor.CHOICES):
            raise store.LocalOnly
        if not await asyncio.to_thread(self.available):
            raise store.LocalOnly
        return await self.request(
            advisor.PROMPT, situation, advisor.tools(names), names, CF_ADVICE_TOKEN_BOUND,
            request_id, metrics, advice=True,
        )

    async def request(
        self, prompt, content, functions, names, output_bound, request_id, metrics, *, advice=False
    ):
        payload = {
            "model": CF_MODEL,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": content},
            ],
            "tools": functions,
            # Asks for one call. The model still chooses the tool, and the host still checks.
            "parallel_tool_calls": False,
            # The published contract gives one final usage object only without streaming.
            "stream": False,
            "max_tokens": output_bound,
            "options": {"rejectIfBusy": True},
        }
        # The projection and declared tools are finite ASCII strings. With a byte-level
        # BPE tokenizer, this leaves at least 4 KiB for provider chat-template overhead.
        encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        if len(encoded) > CF_INPUT_BYTES_LIMIT:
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

        stats = {"model": CF_MODEL, "outcome": "interrupted", "status": None, "bytes": 0}
        metrics.append(stats)
        retry = None
        started = monotonic()
        try:
            async with (
                asyncio.timeout(15),
                httpx.AsyncClient(
                    transport=self.transport, trust_env=False, follow_redirects=False, timeout=15
                ) as client,
                client.stream("POST", url, headers=headers, content=encoded) as response,
            ):
                stats["status"] = response.status_code
                retry = retry_at(response.headers, response.status_code)
                if response.status_code != 200:
                    stats["outcome"] = "provider_error"
                    if response.status_code == 429:
                        raise store.CloudflareExhausted
                    raise store.CloudflareFailed
                body = bytearray()
                async for part in response.aiter_bytes():
                    stats["bytes"] += len(part)
                    if stats["bytes"] > MAX_REPLY_BYTES:
                        invalid_usage(stats, "response_size")
                    body.extend(part)
                media = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if (
                    media != "application/json"
                    or response.headers.get("content-encoding", "identity").lower() != "identity"
                ):
                    invalid_usage(stats, "response_media")
                proposal = read_call(body, names, stats, advice)
                if exceeds_bound(stats, output_bound):
                    stats["failure_reason"] = "token_bound"
                    stats["outcome"] = "usage_limit"
                    raise store.CloudflareExhausted
                stats.update(outcome="ok", function=proposal.name)
                return proposal
        except (ValueError, AttributeError, TypeError, IndexError, KeyError, RecursionError):
            stats.setdefault("failure_reason", "response_format")
            stats["outcome"] = "invalid_proposal"
            raise store.CloudflareFailed from None
        except (httpx.HTTPError, TimeoutError) as error:
            stats["failure_reason"] = (
                "timeout"
                if isinstance(error, (TimeoutError, httpx.TimeoutException))
                else "network"
            )
            stats["outcome"] = "provider_error"
            raise store.CloudflareFailed from None
        finally:
            stats["ms"] = round((monotonic() - started) * 1000)
            retry = cooldown(stats, retry, datetime.now(UTC), output_bound)
            with anyio.CancelScope(shield=True):
                await asyncio.to_thread(store.settle, self.engine, ticket, stats, retry)
            # Numbers and fixed labels only. Neurons are our estimate from published prices.
            logger.info(
                "Cloudflare metering outcome=%s %s estimated_neurons=%s",
                stats["outcome"],
                " ".join(f"{key}={stats.get(key)}" for key in METERS),
                store.neurons(stats["input"], stats["output"])
                if {"input", "output"} <= stats.keys()
                else None,
            )
            if retry:
                logger.warning(
                    "Cloudflare dispatch suspended reason=%s failure=%s retry_at_utc=%s",
                    stats["cooldown_reason"],
                    stats.get("failure_reason", stats["outcome"]),
                    retry.isoformat(),
                )


def exceeds_bound(stats, output_bound=CF_OUTPUT_TOKEN_BOUND):
    return (
        stats.get("input", 0) > CF_INPUT_TOKEN_BOUND or stats.get("output", 0) > output_bound
    )

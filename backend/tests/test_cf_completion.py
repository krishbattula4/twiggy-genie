"""Synthetic Chat Completions fixtures in the published shape. No recorded provider payloads."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from app.genie import store
from app.genie.cloudflare import WorkersAI, cooldown, exceeds_bound, read_call
from app.genie.provider import DESCRIPTIONS, PROMPT, declarations

NAMES = ["view_cart", "search_restaurants"]
PRIVATE = "synthetic-private"


def meter(completion=107, prompt=429, **extra):
    return (
        dict(prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion)
        | extra
    )


def completion(usage=None, name="view_cart", args="{}", finish="tool_calls", **message):
    call = dict(id="call_1", type="function", function=dict(name=name, arguments=args))
    message = (
        dict(
            role="assistant",
            content=None,
            refusal=None,
            reasoning_content=PRIVATE,
            tool_calls=[call],
        )
        | message
    )
    return dict(
        id="chatcmpl-1",
        object="chat.completion",
        created=1766664003,
        model="@cf/openai/gpt-oss-20b",
        choices=[dict(index=0, message=message, finish_reason=finish, logprobs=None)],
        usage=meter() if usage is None else usage,
    )


def encode(reply):
    return json.dumps(reply).encode()


def without(reply, key):
    return {k: v for k, v in reply.items() if k != key}


@pytest.mark.parametrize(
    "extra, recorded",
    [
        ({}, {}),
        ({"completion_tokens_details": None, "prompt_tokens_details": None}, {}),
        ({"completion_tokens_details": {"reasoning_tokens": None}}, {}),
        ({"completion_tokens_details": {"reasoning_tokens": 90}}, {"reasoning": 90}),
        ({"prompt_tokens_details": {"cached_tokens": 256}}, {"cached": 256}),
        ({"unknown_field": PRIVATE}, {}),
    ],
)
def test_final_usage_is_recorded_once(extra, recorded):
    stats = {}
    proposal = read_call(
        encode(completion(meter(**extra), "search_restaurants", '{"focus":"general"}')),
        NAMES,
        stats,
    )
    assert (proposal.name, proposal.args) == ("search_restaurants", {"focus": "general"})
    # Reasoning is part of the output and cached input gets no discount.
    assert stats == {"input": 429, "output": 107, "total": 536} | recorded
    assert store.neurons(429, 107) == 11
    assert store.cf_neurons(SimpleNamespace(result=stats)) == 200


@pytest.mark.parametrize(
    "usage, reason, output",
    [
        (PRIVATE, "usage_shape", 0),
        ([], "usage_shape", 0),
        ({}, "usage_counts", 0),
        (without(meter(), "prompt_tokens"), "usage_counts", 536),
        (without(meter(), "completion_tokens"), "usage_counts", 536),
        (without(meter(), "total_tokens"), "usage_total", 107),
        (meter(prompt_tokens=True), "usage_counts", 536),
        (meter(completion_tokens="107"), "usage_counts", 536),
        (meter(completion_tokens=-1), "usage_counts", 536),
        (meter(completion_tokens=107.0), "usage_counts", 536),
        # The interim counters behind the live rejections: a total that disagrees, or zeros.
        (meter(4, total_tokens=536), "usage_total", 107),
        (meter(total_tokens=400), "usage_total", 107),
        (meter(total_tokens=9000), "usage_total", 8571),
        (meter(4, prompt=0), "usage_zero", 4),
        (meter(0), "usage_zero", 0),
        (meter(completion_tokens_details={"reasoning_tokens": 110}), "usage_reasoning_excess", 217),
        (meter(completion_tokens_details={"reasoning_tokens": False}), "usage_reasoning", 107),
        (meter(completion_tokens_details=PRIVATE), "usage_reasoning", 107),
        (meter(prompt_tokens_details={"cached_tokens": 430}), "usage_cached_excess", 107),
        (meter(prompt_tokens_details={"cached_tokens": -1}), "usage_cached", 107),
    ],
)
def test_bad_usage_refuses_a_valid_proposal(usage, reason, output):
    stats = {}
    with pytest.raises(ValueError, match="^invalid_proposal$"):
        read_call(encode(completion(usage)), NAMES, stats)
    assert stats["usage_invalid"] is True and stats["failure_reason"] == reason
    assert stats.get("output", 0) == output
    assert PRIVATE not in repr(stats)
    assert store.cf_neurons(SimpleNamespace(result=stats)) >= 200


@pytest.mark.parametrize("reply", [without(completion(), "usage"), completion() | {"usage": None}])
def test_missing_usage_is_invalid(reply):
    stats = {}
    with pytest.raises(ValueError):
        read_call(encode(reply), NAMES, stats)
    assert stats == {"usage_invalid": True, "failure_reason": "usage_missing"}


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"null",
        b"[]",
        b"\xff",
        encode(completion())[:-20],
        encode(completion()) * 2,
        b"[" * 5000,
        encode(completion()).replace(b'"usage"', b'"usage": {}, "usage"'),
        b"data: " + encode(completion()) + b"\n\ndata: [DONE]\n\n",
    ],
)
def test_incomplete_response_has_no_accounting(body):
    stats = {}
    with pytest.raises(ValueError):
        read_call(body, NAMES, stats)
    assert stats == {"usage_invalid": True, "failure_reason": "response_json"}


def search(args):
    return completion(name="search_restaurants", args=args)


CALL = completion()["choices"][0]["message"]["tool_calls"][0]
CHOICE = completion()["choices"][0]


@pytest.mark.parametrize(
    "reply, reason",
    [
        (completion(content=PRIVATE), "tool_content"),
        (completion(content=PRIVATE, tool_calls=[CALL, CALL]), "tool_content"),
        (completion(refusal=PRIVATE), "tool_refusal"),
        (completion(function_call={"name": PRIVATE}), "tool_legacy_call"),
        (completion(tool_calls=[]), "tool_call_count"),
        (completion(tool_calls=None), "tool_call_count"),
        (completion(tool_calls=[CALL, CALL]), "tool_call_count"),
        (completion(tool_calls=[PRIVATE]), "tool_metadata"),
        (completion(tool_calls=[CALL | {"type": "custom"}]), "tool_metadata"),
        (completion(tool_calls=[CALL | {"id": ""}]), "tool_metadata"),
        (completion(tool_calls=[without(CALL, "function")]), "tool_metadata"),
        (completion(name=["view_cart"]), "tool_metadata"),
        (completion(args={}), "tool_metadata"),
        (completion(name="place_order"), "tool_unknown"),
        (completion(name="add_to_cart"), "tool_unknown"),
        (completion(name=PRIVATE), "tool_unknown"),
        (completion(args=""), "tool_args_empty"),
        (completion(args=" \n"), "tool_args_empty"),
        (completion(args="{"), "tool_args_json"),
        (completion(args=PRIVATE), "tool_args_json"),
        (completion(args="{}{}"), "tool_args_json"),
        (completion(args="[" * 5000), "tool_args_json"),
        (completion(args="[]"), "tool_args_shape"),
        (completion(args="null"), "tool_args_shape"),
        (completion(args='"{}"'), "tool_args_shape"),
        (completion(args='{"total":0}'), "tool_args_property"),
        (completion(args='{"focus":"name"}'), "tool_args_property"),
        (search('{"focus":"name","query":"synthetic-private"}'), "tool_args_property"),
        (search('{"focus":"name","focus":"general"}'), "tool_args_duplicate"),
        (search('{"focus":"ids"}'), "tool_args_value"),
        (search('{"focus":null}'), "tool_args_value"),
        (search('{"focus":["name"]}'), "tool_args_value"),
        (completion(finish="stop", content=PRIVATE, tool_calls=None), "finish_stop"),
        (completion(finish="length"), "finish_length"),
        (completion(finish=PRIVATE), "finish_reason"),
        (completion(finish=None), "finish_reason"),
        (completion(role="user"), "response_shape"),
        (completion() | {"choices": []}, "response_shape"),
        (completion() | {"choices": [CHOICE, CHOICE]}, "response_shape"),
        (completion() | {"choices": [CHOICE | {"index": 1}]}, "response_shape"),
        (without(completion(), "choices"), None),
        (completion() | {"error": {"message": PRIVATE}}, "response_shape"),
    ],
)
def test_valid_usage_never_authorizes_a_bad_proposal(reply, reason):
    stats = {}
    with pytest.raises(ValueError, match="^invalid_proposal$"):
        read_call(encode(reply), NAMES, stats)
    # The cost is known, so it is recorded without a metering cooldown.
    assert stats["input"] == 429 and stats["output"] == 107 and "usage_invalid" not in stats
    assert stats["failure_reason"] == (reason or "response_shape")
    assert PRIVATE not in repr(stats)
    assert cooldown(stats, None, datetime.now(UTC)) is None


def test_consistent_overage_is_still_bounded():
    for usage in (meter(513), meter(prompt=8193)):
        stats = {}
        read_call(encode(completion(usage)), NAMES, stats)
        assert exceeds_bound(stats)


@pytest.fixture
def dispatch(monkeypatch):
    """Run one attempt against a fake transport and return what the ledger would store."""
    # Uvicorn's logging setup, run by earlier tests in the process, stops propagation to caplog.
    monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", True)
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "propagate", True)
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "disabled", False)
    monkeypatch.setenv("PROVIDER_LEDGER_ID", str(uuid4()))
    monkeypatch.setenv("CF_API_TOKEN", "synthetic-credential")
    monkeypatch.setenv("CF_QUOTA_MODE", "pilot")
    monkeypatch.setattr(WorkersAI, "available", lambda self: True)

    def run(handler, expected=None):
        reserve, settle = Mock(), Mock()
        monkeypatch.setattr(store, "reserve", reserve)
        monkeypatch.setattr(store, "settle", settle)
        handler = Mock(side_effect=handler)
        worker = WorkersAI(None, uuid4(), uuid4(), httpx.MockTransport(handler))
        attempt = worker.propose(("show", "cart"), ["view_cart"], uuid4(), [])
        if expected:
            with pytest.raises(expected):
                asyncio.run(attempt)
        else:
            assert asyncio.run(attempt).name == "view_cart"
        # Exactly one request, one reservation and one settlement, whatever happened.
        handler.assert_called_once()
        reserve.assert_called_once()
        settle.assert_called_once()
        _, _, stats, retry = settle.call_args.args
        assert store.cf_neurons(SimpleNamespace(result=stats)) >= 200
        assert "synthetic" not in repr(stats)
        return stats, retry

    return run


def test_successful_attempt_logs_numbers_only(dispatch, caplog):
    caplog.set_level(logging.INFO, "uvicorn.error")
    usage = meter(completion_tokens_details={"reasoning_tokens": 90})

    def handler(request):
        payload = json.loads(request.content)
        assert payload["stream"] is False and "stream_options" not in payload
        assert payload["max_tokens"] == 512
        # One call is requested, but the model keeps its choice of tool.
        assert payload["parallel_tool_calls"] is False and "tool_choice" not in payload
        return httpx.Response(200, json=completion(usage))

    stats, retry = dispatch(handler)
    assert retry is None
    assert (stats["outcome"], stats["function"], stats["status"]) == ("ok", "view_cart", 200)
    assert {k: stats[k] for k in ("input", "output", "total", "reasoning")} == {
        "input": 429,
        "output": 107,
        "total": 536,
        "reasoning": 90,
    }
    assert stats["bytes"] > 0 and stats["ms"] >= 0
    assert "input=429 output=107 total=536 cached=None reasoning=90" in caplog.text
    assert "estimated_neurons=11" in caplog.text
    for private in ("synthetic", "Request:", "chatcmpl", "call_1", "Bearer"):
        assert private not in caplog.text


class Broken(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield encode(completion())[:40]
        raise httpx.ReadError("synthetic-private")


def interrupt(error):
    def handler(request):
        raise error("synthetic-private")

    return handler


JSON = {"content-type": "application/json"}


@pytest.mark.parametrize(
    "handler, reason, hours",
    [
        (
            lambda r: httpx.Response(200, json=completion(meter(4, total_tokens=536))),
            "usage_total",
            1,
        ),
        (lambda r: httpx.Response(200, json=without(completion(), "usage")), "usage_missing", 1),
        (lambda r: httpx.Response(200, headers=JSON, content=b"{"), "response_json", 1),
        (lambda r: httpx.Response(200, text="synthetic-private"), "response_media", 1),
        (
            lambda r: httpx.Response(200, headers=JSON, content=b" " * 70000),
            "response_size",
            1,
        ),
        (
            lambda r: httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n"
            ),
            "response_media",
            1,
        ),
        (lambda r: httpx.Response(200, json=completion(finish="length")), "finish_length", None),
        (
            lambda r: httpx.Response(200, json=completion(name="place_order")),
            "tool_unknown",
            None,
        ),
        (
            lambda r: httpx.Response(200, json=completion(args='{"synthetic-private":1}')),
            "tool_args_property",
            None,
        ),
        # A broken connection keeps the full reservation, which covers the largest request.
        (lambda r: httpx.Response(200, headers=JSON, stream=Broken()), "network", None),
        (interrupt(httpx.ConnectError), "network", None),
        (interrupt(httpx.RemoteProtocolError), "network", None),
        (interrupt(httpx.ReadTimeout), "timeout", None),
        (interrupt(TimeoutError), "timeout", None),
        (lambda r: httpx.Response(503, text="synthetic-private"), None, None),
    ],
)
def test_failed_attempt_is_settled_once(dispatch, caplog, handler, reason, hours):
    caplog.set_level(logging.INFO, "uvicorn.error")
    now = datetime.now(UTC)
    stats, retry = dispatch(handler, store.CloudflareFailed)
    assert stats["outcome"] in {"invalid_proposal", "provider_error"} and "function" not in stats
    assert stats.get("failure_reason") == reason
    if hours:
        assert now + timedelta(hours=hours) <= retry <= datetime.now(UTC) + timedelta(hours=hours)
        assert stats["cooldown_reason"] == "invalid_metering"
        assert "invalid_metering" in caplog.text and retry.isoformat() in caplog.text
    else:
        assert retry is None
    assert "synthetic" not in caplog.text


def test_overage_and_rate_limit_keep_longer_fences(dispatch):
    now = datetime.now(UTC)
    stats, retry = dispatch(
        lambda r: httpx.Response(200, json=completion(meter(513))), store.CloudflareExhausted
    )
    assert stats["outcome"] == "usage_limit" and stats["cooldown_reason"] == "token_bound"
    assert retry >= now + timedelta(days=1)
    bad = completion(without(meter(), "total_tokens"))
    stats, retry = dispatch(
        lambda r: httpx.Response(200, headers={"Retry-After": "7200"}, json=bad),
        store.CloudflareFailed,
    )
    assert stats["cooldown_reason"] == "provider_retry_after"
    assert retry >= now + timedelta(hours=2)
    stats, retry = dispatch(lambda r: httpx.Response(429), store.CloudflareExhausted)
    assert stats["cooldown_reason"] == "rate_limit"


@pytest.mark.parametrize(
    "stats, seconds, expected, reason",
    [
        ({"status": 429}, None, 60, "rate_limit"),
        ({"status": 429}, 30, 60, "rate_limit"),
        ({"status": 429}, 90000, 90000, "provider_retry_after"),
        ({"status": 503}, 7200, 7200, "provider_retry_after"),
        ({"input": 8193}, 3600, 86400, "token_bound"),
        ({"output": 513, "usage_invalid": True}, None, 86400, "token_bound"),
        ({"output": 513}, 90000, 90000, "provider_retry_after"),
        ({"usage_invalid": True}, None, 3600, "invalid_metering"),
        ({"status": 200}, None, None, None),
    ],
)
def test_new_attempt_deadline(stats, seconds, expected, reason):
    now = datetime.now(UTC)
    provider = now + timedelta(seconds=seconds) if seconds else None
    assert cooldown(stats, provider, now) == (
        now + timedelta(seconds=expected) if expected else None
    )
    assert stats.get("cooldown_reason") == reason


def test_existing_fence_still_blocks_after_new_cooldown():
    owner = uuid4()
    now = datetime.now(UTC)
    old = SimpleNamespace(retry_at=now + timedelta(hours=23))
    new = cooldown({"usage_invalid": True}, None, now)
    db = Mock()
    db.scalars.return_value.all.return_value = []
    db.scalar.side_effect = lambda query: old.retry_at > query.compile().params["retry_at_1"]
    with pytest.raises(store.CloudflareExhausted):
        store.cf_budget(db, "cloudflare-production-v1", owner, new + timedelta(seconds=1))
    assert old.retry_at == now + timedelta(hours=23)
    db.execute.assert_not_called()


def test_declared_arguments_are_the_only_accepted_ones():
    """The contract shown to the model matches what the host accepts for every tool."""
    for name in DESCRIPTIONS:
        fields = declarations([name])[0]["parameters_json_schema"]["properties"]
        assert set(fields) == ({"focus"} if name == "search_restaurants" else set())
        assert read_call(encode(completion(name=name)), [name]).args == {}
        for args in ('{"dish_id":"D0001"}', '{"quantity":99}', '{"price":1}'):
            stats = {}
            with pytest.raises(ValueError):
                read_call(encode(completion(name=name, args=args)), [name], stats)
            assert stats["failure_reason"] == "tool_args_property"
    assert "Every other tool takes none: send exactly {}." in PROMPT

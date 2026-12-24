"""Synthetic Chat Completions SSE fixtures. No recorded provider payloads."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from app.genie import store
from app.genie.cloudflare import WorkersAI, exceeds_bound, read_call


def meter(count, **extra):
    return dict(prompt_tokens=429, completion_tokens=count, total_tokens=429 + count, **extra)


def frame(delta, usage, finish=None):
    choices = [] if delta is None else [dict(index=0, delta=delta, finish_reason=finish)]
    return b"data: " + json.dumps(dict(choices=choices, usage=usage)).encode() + b"\n\n"


def fixture(first, last, trailer=None, finish="tool_calls", args="{}"):
    call = dict(index=0, id="test", function=dict(name="view_cart", arguments=args))
    return (
        frame({"reasoning_content": "synthetic-private"}, first)
        + frame({"tool_calls": [call]}, last, finish)
        + (frame(None, trailer) if trailer is not None else b"")
        + b"data: [DONE]\n\n"
    )


@pytest.mark.parametrize("initial", [None, 0, 2, 4])
@pytest.mark.parametrize("trailer", [False, True])
def test_cumulative_and_equal_snapshots(initial, trailer):
    final = meter(4, completion_tokens_details={"reasoning_tokens": 3})
    body = fixture(None if initial is None else meter(initial), final, final if trailer else None)
    stats = {}
    assert read_call(body.replace(b"\n", b"\r\n"), ["view_cart"], stats).name == "view_cart"
    assert stats == {"input": 429, "output": 4}
    assert store.cf_neurons(SimpleNamespace(result=stats)) == 200


@pytest.mark.parametrize(
    "last, reason, retained",
    [
        (meter(3), "usage_regression", 4),
        (dict(prompt_tokens=430, completion_tokens=5), "usage_prompt_changed", 5),
        (dict(meter(4), total_tokens=9000), "usage_total", 8571),
        (meter(4, completion_tokens_details={"reasoning_tokens": 6}), "usage_reasoning_excess", 10),
        (meter(4, completion_tokens_details={"reasoning_tokens": False}), "usage_reasoning", 4),
        (
            meter(4, completion_tokens_details={"reasoning_tokens": 1}),
            "usage_reasoning_regression",
            4,
        ),
        ({"prompt_tokens": True, "completion_tokens": 4}, "usage_counts", 4),
        ("synthetic-private", "usage_shape", 4),
    ],
)
def test_conflict_fences_and_redacts(last, reason, retained):
    stats = {}
    first = meter(4, completion_tokens_details={"reasoning_tokens": 2})
    with pytest.raises(ValueError, match="^invalid_proposal$"):
        read_call(fixture(first, last), ["view_cart"], stats)
    assert stats["usage_invalid"] is True
    assert stats["failure_reason"] == reason
    assert stats["input"] >= 429 and stats["output"] == retained
    assert "synthetic-private" not in repr(stats)


@pytest.mark.parametrize(
    "body",
    [
        fixture(meter(1), meter(4), finish="stop"),
        fixture(meter(1), meter(4), args='{"forged":1}'),
        fixture(meter(1), meter(4), args='{"x":0,"x":0}'),
        fixture(meter(1), meter(4)).replace(b"view_cart", b"place_order"),
        fixture(meter(1), meter(4)).replace(b"data: [DONE]", b""),
        fixture(meter(1), meter(4)) * 2,
        fixture(meter(1), meter(4), meter(4)).replace(
            b"data: [DONE]", frame(None, meter(4)) + b"data: [DONE]"
        ),
    ],
)
def test_metering_never_authorizes_bad_stream(body):
    with pytest.raises(ValueError):
        read_call(body, ["view_cart"])


def test_later_snapshot_cannot_hide_overage():
    stats = {}
    read_call(fixture(meter(4), meter(513)), ["view_cart"], stats)
    assert exceeds_bound(stats)


def test_mock_transport_keeps_reservation_and_cooldown(monkeypatch):
    reserve, settle = Mock(), Mock()
    monkeypatch.setattr(store, "reserve", reserve)
    monkeypatch.setattr(store, "settle", settle)
    monkeypatch.setenv("PROVIDER_LEDGER_ID", str(uuid4()))
    monkeypatch.setenv("CF_API_TOKEN", "synthetic")
    monkeypatch.setenv("CF_QUOTA_MODE", "pilot")
    monkeypatch.setattr(WorkersAI, "available", lambda self: True)
    response = httpx.Response(
        200, headers={"content-type": "text/event-stream"}, content=fixture(meter(4), meter(2))
    )
    handler = Mock(return_value=response)
    worker = WorkersAI(None, uuid4(), uuid4(), httpx.MockTransport(handler))
    before = datetime.now(UTC)
    with pytest.raises(ValueError):
        asyncio.run(worker.propose(("show", "cart"), ["view_cart"], uuid4(), []))
    handler.assert_called_once()
    reserve.assert_called_once()
    settle.assert_called_once()
    _, _, stats, retry = settle.call_args.args
    assert stats["failure_reason"] == "usage_regression"
    assert stats["outcome"] == "invalid_proposal"
    assert retry >= before + timedelta(days=1)
    assert store.cf_neurons(SimpleNamespace(result=stats)) == 200
    assert "synthetic" not in repr(stats)


def test_synthetic_dashboard_equivalent_with_final_usage_only_finish():
    # Illustrative equivalent charge, not a reconstruction of the historical response.
    call = dict(index=0, id="synthetic", function=dict(name="view_cart", arguments="{}"))
    final = meter(159, completion_tokens_details={"reasoning_tokens": 120})
    body = (
        frame({"reasoning_content": "private"}, meter(1))
        + frame({"reasoning_content": "private"}, meter(4))
        + frame({"tool_calls": [call]}, meter(158))
        + frame({}, final, "tool_calls")
        + frame(None, final)
        + b"data: [DONE]\n\n"
    )
    stats = {}
    assert read_call(body, ["view_cart"], stats).name == "view_cart"
    assert stats == {"input": 429, "output": 159}
    assert store.neurons(429, 159) == 13
    assert store.cf_neurons(SimpleNamespace(result=stats)) == 200

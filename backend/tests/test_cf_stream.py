"""Synthetic Chat Completions SSE fixtures. No recorded provider payloads."""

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


@pytest.mark.parametrize(
    "delay, hours, reason",
    [
        ("60", 1, "invalid_metering"),
        ("7200", 2, "provider_retry_after"),
    ],
)
def test_mock_transport_keeps_reservation_and_cooldown(monkeypatch, caplog, delay, hours, reason):
    # Uvicorn's logging setup, run by earlier tests in the process, stops propagation to caplog.
    monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", True)
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "propagate", True)
    reserve, settle = Mock(), Mock()
    monkeypatch.setattr(store, "reserve", reserve)
    monkeypatch.setattr(store, "settle", settle)
    monkeypatch.setenv("PROVIDER_LEDGER_ID", str(uuid4()))
    monkeypatch.setenv("CF_API_TOKEN", "synthetic")
    monkeypatch.setenv("CF_QUOTA_MODE", "pilot")
    monkeypatch.setattr(WorkersAI, "available", lambda self: True)
    response = httpx.Response(
        200,
        headers={"content-type": "text/event-stream", "Retry-After": delay},
        content=fixture(meter(4), meter(2)),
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
    assert before + timedelta(hours=hours) <= retry <= datetime.now(UTC) + timedelta(hours=hours)
    assert stats["cooldown_reason"] == reason
    assert reason in caplog.text and retry.isoformat() in caplog.text
    assert "synthetic" not in caplog.text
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

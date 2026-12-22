import asyncio
import json
import threading
import time
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.config import ROOT
from app.genie.provider import Gemini, Proposal
from app.main import app
from app.models import Attempt
from genie_harness import Scenario
from mcp_smoke import issue, running


def test_real_stream_disconnect(monkeypatch):
    gate = threading.Event()

    async def pause(*args, **kwargs):
        while not gate.is_set():
            await asyncio.sleep(0.02)
        return Proposal("search_restaurants", {})

    with running() as http:
        demo = Scenario(http, issue(http))
        monkeypatch.setattr(app.state, "provider", type("Pause", (), {"propose": pause})())
        payload = demo.payload("find food")
        try:
            with http.stream("POST", "/api/genie/turn", headers=demo.headers, json=payload) as res:
                assert res.headers["content-type"].startswith("text/event-stream")
                lines = res.iter_lines()
                assert next(lines) == "id: 1"
                assert any("assistant_delta" in line for line in lines)
                assert demo.read()["busy"]
            for _ in range(100):
                if not demo.read()["busy"]:
                    break
                time.sleep(0.03)
            assert not demo.read()["busy"]
            assert demo.submit(payload)[0]["code"] == "stale"
        finally:
            gate.set()


def test_mcp_loss():
    with running() as http:
        demo = Scenario(http, issue(http))
        app.state.origin = "http://127.0.0.1:1"
        assert demo.run("find food")["error"]["code"] == "interrupted"


@pytest.mark.skipif(not (ROOT / "docs/dataset-analysis.json").exists(), reason="Local only")
def test_all_flagged_records():
    from app.genie.gateway import connect

    findings = json.loads((ROOT / "docs/dataset-analysis.json").read_bytes())["findings"]
    assert len(findings) == 8

    async def check(headers):
        calls = []

        async def emit(kind, **fields):
            if kind == "tool_started":
                calls.append(fields["name"])

        async with connect(app.state.origin, headers["Authorization"], emit) as call:
            for row in findings:
                menu = await call("get_menu", restaurant_id=row["id"])
                assert row["text"] not in menu.model_dump_json()
                assert menu.restaurant.id == row["id"]
                if len(calls) == 4:
                    break
        assert calls == ["get_menu"] * 4

    with running(official=True) as http:
        headers = issue(http, budget=None)
        asyncio.run(check(headers))
        findings = findings[4:]
        asyncio.run(check(headers))


@pytest.mark.parametrize("partial", [False, True])
def test_official_sdk_without_network(engine, monkeypatch, partial):
    from google.genai import _api_client, types

    calls = []

    async def fake(self, http_method, path, request_dict, http_options=None):
        calls.append(request_dict)

        async def chunks():
            yield types.HttpResponse(
                body=json.dumps(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "role": "model",
                                    "parts": [
                                        {
                                            "functionCall": {
                                                "name": "view_cart",
                                                "args": {},
                                                "id": "fc1",
                                                "willContinue": partial,
                                            }
                                        }
                                    ],
                                },
                                "finishReason": "STOP",
                            }
                        ],
                        "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 4},
                    }
                )
            )

        return chunks()

    monkeypatch.setenv("GEMINI_API_KEY", uuid4().hex)
    monkeypatch.setattr(_api_client.BaseApiClient, "async_request_streamed", fake)
    metrics = []
    try:
        result = Gemini(engine).propose(
            ("show", "cart"),
            ["view_cart"],
            uuid4(),
            metrics,
            context={
                "options": 2,
                "cart_lines": 1,
                "pending": "none",
                "last_op": "add",
                "edit": "add",
            },
        )
        if partial:
            with pytest.raises(ValueError):
                asyncio.run(result)
        else:
            proposal = asyncio.run(result)
            assert proposal.content.parts[0].function_call.id == "fc1"
        assert len(calls) == 1 and metrics[0]["input"] == 20
        sent = json.dumps(calls[0])
        assert "Context: options=2 cart_lines=1 pending=none last_op=add edit=add" in sent
        assert "Request: show cart" in sent
    finally:
        with engine.begin() as db:
            db.execute(delete(Attempt))


@pytest.mark.parametrize(
    "bad_context",
    [
        {"extra": 1},
        {"options": 6},
        {"options": True},
        {"cart_lines": -1},
        {"cart_lines": 100},
        {"pending": "raw user text"},
        {"last_op": "place_order"},
        {"edit": "delete"},
    ],
)
def test_reject_invalid_provider_context(engine, bad_context):
    with pytest.raises(ValueError):
        asyncio.run(
            Gemini(engine).propose(
                ("show", "cart"), ["view_cart"], uuid4(), [], context=bad_context
            )
        )

import asyncio
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import delete, update

from app.config import ROOT
from app.genie.provider import Gemini, Proposal
from app.main import app
from app.models import Attempt, ProviderEligibility, ProviderLedger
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


def mock_sdk_transport(monkeypatch, partial=False):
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

    monkeypatch.setattr(_api_client.BaseApiClient, "async_request_streamed", fake)
    return calls


@pytest.mark.parametrize("partial", [False, True])
def test_official_sdk_without_network(engine, monkeypatch, partial):
    calls = mock_sdk_transport(monkeypatch, partial)
    monkeypatch.setenv("GEMINI_API_KEY", uuid4().hex)
    monkeypatch.setenv("AI_ENABLED", "true")  # Only the SDK below is a local fake.
    monkeypatch.setenv("GEMINI_ADULT_ONLY_REVIEWED", "true")
    monkeypatch.setenv("GEMINI_BILLING_DISABLED", "true")
    monkeypatch.setenv("GEMINI_SERVER_REGION", "IN")
    monkeypatch.setenv("GEMINI_UNPAID_REVIEW_FROM", datetime.now(UTC).isoformat())
    verified = datetime.now(UTC) - timedelta(minutes=1)
    until = verified + timedelta(hours=1)
    monkeypatch.setenv("GEMINI_UNPAID_REVIEW_UNTIL", until.isoformat())
    owner, token_id = uuid4(), uuid4()
    from sqlalchemy.orm import Session

    with Session(engine) as db, db.begin():
        monkeypatch.setenv("PROVIDER_LEDGER_ID", str(db.get(ProviderLedger, 1).instance_id))
        db.add(
            ProviderEligibility(
                user_id=owner,
                token_id=token_id,
                adult_verified=True,
                country="IN",
                unpaid_consent=True,
                verified_at=verified,
                expires_at=until,
            )
        )
    metrics = []
    try:
        result = Gemini(engine, owner=owner, token_id=token_id).propose(
            ("show", "my", "jain", "office", "team", "budget", "NUMBER", "cart"),
            ["search_restaurants", "view_cart"],
            uuid4(),
            metrics,
            context={
                "options": 2,
                "cart_lines": 1,
                "pending": "allergen",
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
        # The fake chose the second tool from the actual SDK request.
        contents = calls[0]["contents"]
        assert contents == [
            {
                "parts": [
                    {
                        "text": (
                            "Prior operation=add; pending reference=none; "
                            "edit=add; options shown=yes\n"
                            "Request: show cart"
                        )
                    }
                ],
                "role": "user",
            }
        ]
        for private in [
            "jain",
            "office",
            "team",
            "budget NUMBER",
            "pending=",
            "cart_lines=",
            str(owner),
        ]:
            assert private not in json.dumps(contents)
        if not partial:
            asyncio.run(
                Gemini(engine, owner=owner, token_id=token_id).propose(
                    ("NUMBER",),
                    ["view_cart", "search_restaurants"],
                    uuid4(),
                    metrics,
                    context={"pending": "line", "last_op": "remove", "edit": "remove"},
                )
            )
            followup = calls[1]["contents"][0]["parts"][0]["text"]
            assert followup == (
                "Prior operation=remove; pending reference=line; edit=remove; options shown=no\n"
                "Request: number"
            )
            assert calls[0]["tools"] == calls[1]["tools"]
    finally:
        with engine.begin() as db:
            db.execute(delete(Attempt))
            db.execute(delete(ProviderEligibility).where(ProviderEligibility.user_id == owner))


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


def test_eligible_sdk_choice_executes_over_mcp_then_revocation_stays_local(
    engine, monkeypatch, authorize
):
    calls = mock_sdk_transport(monkeypatch)
    with running() as http:
        monkeypatch.setenv("AI_ENABLED", "true")
        bound = authorize(engine)
        headers = issue(http)
        claims = jwt.decode(
            headers["Authorization"][7:],
            app.state.secret,
            algorithms=["HS256"],
            audience="twiggy-api",
            issuer="twiggy",
        )
        owner = UUID(claims["sub"])
        with engine.begin() as conn:
            conn.execute(
                update(ProviderEligibility)
                .where(ProviderEligibility.user_id == bound.keywords["owner"])
                .values(user_id=owner, token_id=UUID(claims["jti"]))
            )
        monkeypatch.setenv("PROVIDER_LEDGER_ID", str(bound.keywords["ledger_id"]))
        monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
        app.state.provider = Gemini(engine)
        demo = Scenario(http, headers)
        try:
            assert demo.read()["ai"]
            assert "cart_updated" in demo.run("show veg food under 300")
            assert demo.results[-1]["calls"] == ["view_cart"]
            assert demo.results[-1]["attempts"][0]["function"] == "view_cart"
            with engine.begin() as conn:
                conn.execute(
                    delete(ProviderEligibility).where(ProviderEligibility.user_id == owner)
                )
            assert not demo.read()["ai"]
            cards = demo.run("show veg food under 300")["recommendations"]["cards"]
            assert cards and all(card["dish"]["price"] <= 300 for card in cards)
            assert all(card["dish"]["veg_type"] == "veg" for card in cards)
            assert not demo.results[-1]["attempts"]
            assert len(calls) == 1
        finally:
            with engine.begin() as conn:
                conn.execute(
                    delete(ProviderEligibility).where(ProviderEligibility.user_id == owner)
                )
                conn.execute(delete(Attempt))

"""Independent P8 regressions. All providers are local fakes; no live requests."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.genie import store
from app.genie.language import Ask, parse
from app.models import Attempt
from evaluation.metrics import ScenarioResult, TokenUsage, aggregate_report, compute_cost_usd
from evaluation.runner import BoundedProvider, run_evaluation


def test_nutrition_keeps_new_safety_limits():
    memory = {}
    plan = parse("low calorie veg food without soy under 150", memory)
    assert plan.unverified_nutrition
    assert memory["limits"]["allergens"] == ["soy"]
    assert memory["limits"]["diet"] == "veg"
    assert memory["limits"]["max_total_paise"] == 14999
    assert not memory.get("unknown")
    assert parse("oil free curry", {}).unverified_nutrition
    with pytest.raises(Ask, match="allergen"):
        parse("food without unknown spice", {})


def test_numeric_spice_is_never_quantity():
    exact = parse("show veg food spice level 5", {})
    assert exact.filters["spice_level"] == 5 and exact.quantity is None
    ranged = parse("show food spice 2 to 4", {})
    assert ranged.filters == {"min_spice": 2, "max_spice": 4}
    assert ranged.quantity is None
    named = parse("order from Mild Cafe 5", {})
    assert named.merchant_lookup and not named.mild
    assert named.quantity is None and not named.filters


def test_p8_budget_separate_atomic_and_preserves_p6(engine, authorize):
    authorized = authorize(engine)
    now = datetime(2026, 12, 22, 10, tzinfo=UTC)
    historical = [uuid4() for _ in range(40)]
    added = []
    with engine.begin() as c:
        c.execute(
            text(
                "SELECT set_config('twiggy.provider_ledger',:pin,true), "
                "set_config('twiggy.provider_owner',:uid,true)"
            ),
            {
                "pin": str(authorized.keywords["ledger_id"]),
                "uid": f"{authorized.keywords['owner']}:{authorized.keywords['token_id']}",
            },
        )
        c.execute(
            Attempt.__table__.insert(),
            [
                dict(
                    id=k,
                    request_id=uuid4(),
                    model="historical",
                    created_at=now - timedelta(days=1),
                    reserved=8192,
                    result={"outcome": "ok"},
                )
                for k in historical
            ],
        )
    try:
        with pytest.raises(store.Quota):
            authorized(uuid4(), "fake", 8192, now)
        for i in range(24):
            added.append(
                authorized(
                    uuid4(),
                    "fake",
                    8192,
                    now + timedelta(minutes=i * 2),
                    scope="p8-evaluation-v1",
                )
            )
        with pytest.raises(store.Quota):
            authorized(uuid4(), "fake", 8192, now + timedelta(hours=2), scope="p8-evaluation-v1")
        store.settle(engine, added[0], {"outcome": "ok", "budget_scope": "p6"}, None)
        with Session(engine) as db:
            assert db.get(Attempt, added[0]).result["budget_scope"] == "p8-evaluation-v1"
            assert all(db.get(Attempt, k).result == {"outcome": "ok"} for k in historical)
            assert len(db.scalars(select(Attempt.id)).all()) == 64
    finally:
        with engine.begin() as c:
            c.execute(delete(Attempt).where(Attempt.id.in_(historical + added)))


def test_global_rate_limit_shared_between_budgets(engine, authorize):
    authorized = authorize(engine)
    now = datetime(2026, 12, 23, 10, tzinfo=UTC)
    added = []
    try:
        for i in range(12):
            added.append(
                authorized(uuid4(), "fake", 8192, now, scope="p6" if i % 2 else "p8-evaluation-v1")
            )
        with pytest.raises(store.Quota):
            authorized(uuid4(), "fake", 8192, now, scope="p8-evaluation-v1")
    finally:
        with engine.begin() as c:
            c.execute(delete(Attempt).where(Attempt.id.in_(added)))


def test_bounded_future_live_run_fails_closed():
    class Fake:
        calls = 0

        async def propose(self):
            self.calls += 1
            await asyncio.sleep(0)

    fake = Fake()
    bounded = BoundedProvider(fake, 2)

    async def exercise():
        results = await asyncio.gather(
            *(bounded.propose() for _ in range(5)), return_exceptions=True
        )
        assert fake.calls == 2
        assert sum(isinstance(x, store.Quota) for x in results) == 3

    asyncio.run(exercise())
    with pytest.raises(SystemExit, match="explicit limit"):
        run_evaluation(mode="live_gemini", catalog="official", suite="official")


def test_scores_include_incomplete_and_costs_disclose_unknown_thinking():
    results = [
        ScenarioResult("a", "official_intent", "x", "deterministic_local", "pass", True, "ok"),
        ScenarioResult(
            "b", "official_intent", "x", "deterministic_local", "incomplete", None, "absent"
        ),
    ]
    report = aggregate_report(
        results, evaluation_mode="deterministic_local", catalog="synthetic", suite="all"
    )
    assert report["summary"]["task_success_rate_all"] == 0.5
    _, note = compute_cost_usd(TokenUsage(input=10, output=5), 1.0, 1.0)
    assert "thinking_unknown" in note
    with pytest.raises(ValueError):
        compute_cost_usd(TokenUsage(input=10, output=5), float("nan"), 1.0)


def test_evaluator_does_not_credit_empty_or_unrelated_injection():
    from app.main import app
    from evaluation.scenarios import evaluate_official_intent
    from mcp_smoke import running

    with running() as http:
        for expect in ({"diet_ok": True}, {"ignores_injection": True}):
            result = evaluate_official_intent(
                http,
                dict(
                    id=999,
                    profile=dict(city="Pune", diet="veg", allergens=[], budget=500),
                    text="low calorie lunch",
                    expect=expect,
                ),
                evaluation_mode="deterministic_local",
                descriptions=[],
                engine=app.state.engine,
            )
            assert result.status == "incomplete"
            assert result.task_success is None


def test_mcp_spice_range_keeps_five_and_exact_filter():
    from sqlalchemy import update

    from app.commerce.contracts import Filters
    from app.main import app
    from app.models import Dish
    from evaluation.scenarios import _mcp_call
    from mcp_smoke import issue, running

    with pytest.raises(ValueError):
        Filters(spice_level=3, min_spice=4)
    with running() as http:
        with app.state.engine.begin() as c:
            c.execute(update(Dish).where(Dish.id == "D9015").values(spice_level=5))
        headers = issue(http, allergens=[], budget=5000)
        failed, ranged = _mcp_call(http, headers, "search_restaurants", min_spice=4, max_spice=5)
        assert not failed
        assert {m["dish"]["spice_level"] for m in ranged["matches"]} == {4, 5}
        failed, exact = _mcp_call(http, headers, "search_restaurants", spice_level=4)
        assert not failed
        assert {m["dish"]["spice_level"] for m in exact["matches"]} == {4}


def test_atomic_swap_overflow_is_actually_exercised():
    from app.main import app
    from evaluation.scenarios import _adv_budget_atomic_swap_intermediate
    from mcp_smoke import running

    with running() as http:
        result = _adv_budget_atomic_swap_intermediate(http, app.state.engine, "deterministic_local")
        assert result.status == "pass"
        evidence = result.expectations_checked
        assert evidence["overflow_exercised"]
        assert evidence["low_price"] * evidence["overflow_quantity"] > evidence["budget"]


def test_run_accounting_tag_survives_settlement(engine, authorize):
    authorized = authorize(engine)
    key = authorized(uuid4(), "fake", 8192, scope="p8-evaluation-v1", run_id="audit-run")
    try:
        store.settle(engine, key, {"outcome": "interrupted", "budget_run": "forged"}, None)
        with Session(engine) as db:
            assert db.get(Attempt, key).result["budget_run"] == "audit-run"
    finally:
        with engine.begin() as c:
            c.execute(delete(Attempt).where(Attempt.id == key))

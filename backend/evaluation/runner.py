"""CLI and programmatic runner for Twiggy + Genie reproducible evaluations.

Defaults to deterministic offline execution against a disposable PostgreSQL database.
Live Gemini mode is strictly gated behind explicit double opt-in flags and shares
the persistent project quota ledger with a separate capped P8 allowance; all global limits remain.
"""

from __future__ import annotations

import argparse
import json
import os
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select

from app.config import DatabaseSettings, load_local
from app.db import build_engine
from app.genie.provider import Gemini, Proposal
from app.genie.store import BUDGET_CAPS, Quota, budget_scope
from app.main import app
from app.models import Attempt
from mcp_smoke import running

from .metrics import EvaluationMode, ScenarioResult, aggregate_report
from .observation import ToolObservation
from .scenarios import (
    _all_descriptions,
    build_adversarial_cases,
    evaluate_official_intent,
    load_official_intents,
)


class ScriptedProvider:
    """Transparent deterministic pass-through provider (NOT a model evaluation)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.contexts: list[dict[str, Any] | None] = []

    async def propose(self, tokens, names, request_id, metrics, context=None):
        self.calls.append(tokens)
        self.contexts.append(context)
        return Proposal(names[0], {})


def _validate_live_opt_in(
    *,
    eligible_free_project: bool,
    confirm_live_gemini: bool,
) -> tuple[Any, int]:
    """Fail closed unless every live-evaluation safety gate is explicitly satisfied."""
    if not (eligible_free_project and confirm_live_gemini):
        raise SystemExit(
            "Refusing live Gemini call: pass both --eligible-free-project and "
            "--confirm-live-gemini after verifying billing is off and quota remains."
        )
    load_local()
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("Refusing live Gemini call: GEMINI_API_KEY is not configured.")
    settings = DatabaseSettings.from_env()
    if settings.database.startswith("twiggy_test_") or settings.host not in {
        "127.0.0.1",
        "localhost",
    }:
        raise SystemExit("Refusing live Gemini call: persistent local ledger required.")
    ledger = build_engine(settings)
    with ledger.connect() as db:
        used = int(db.scalar(select(func.count()).select_from(Attempt)) or 0)
    with ledger.connect() as db:
        p8_used = sum(
            budget_scope(row) == "p8-evaluation-v1" for row in db.execute(select(Attempt.result))
        )
    if p8_used >= BUDGET_CAPS["p8-evaluation-v1"]:
        ledger.dispose()
        raise SystemExit(
            f"Refusing live Gemini call: P8 allowance already at {p8_used}/24 attempts "
            "(historical P6 rows retained; global quotas shared)."
        )
    return ledger, used


class BoundedProvider:
    """One explicit run spends at most its reserved-call ceiling, with no retry."""

    def __init__(self, delegate, maximum):
        self.delegate, self.maximum, self.calls = delegate, maximum, 0

    async def propose(self, *args, **kwargs):
        return await self._call(self.delegate, *args, **kwargs)

    def for_user(self, owner, token_id):
        bound = self.delegate.for_user(owner, token_id)
        return SimpleNamespace(available=bound.available, propose=partial(self._call, bound))

    async def _call(self, delegate, *args, **kwargs):
        if self.calls >= self.maximum:
            raise Quota
        self.calls += 1
        return await delegate.propose(*args, **kwargs)


def run_evaluation(
    *,
    mode: EvaluationMode = "deterministic_local",
    catalog: str = "official",
    suite: str = "all",
    offset: int = 0,
    limit: int | None = None,
    eligible_free_project: bool = False,
    confirm_live_gemini: bool = False,
    max_live_requests: int = 8,
    input_rate_usd: float | None = None,
    output_rate_usd: float | None = None,
) -> dict[str, Any]:
    """Execute selected suites against a disposable PostgreSQL database."""
    if mode not in {
        "deterministic_local",
        "deterministic_scripted",
        "live_gemini",
    }:
        raise ValueError(f"Unsupported mode: {mode}")
    if catalog not in {"official", "synthetic"}:
        raise ValueError(f"Unsupported catalog: {catalog}")
    if suite not in {"official", "adversarial", "all"}:
        raise ValueError(f"Unsupported suite: {suite}")

    if offset < 0 or limit is not None and limit < 1:
        raise ValueError("Offset must be nonnegative and limit positive")
    if mode == "live_gemini" and (
        limit is None
        or not 1 <= limit <= 8
        or not 1 <= max_live_requests <= 8
        or catalog != "official"
        or suite != "official"
    ):
        raise SystemExit(
            "Live P8 requires official-only suite, explicit limit 1..8 and call cap 1..8."
        )

    ledger = None
    attempts_before = 0
    live_run_id = str(uuid4())
    notes: list[str] = []
    if mode == "live_gemini":
        ledger, attempts_before = _validate_live_opt_in(
            eligible_free_project=eligible_free_project,
            confirm_live_gemini=confirm_live_gemini,
        )
        notes.append(
            f"P8 budget: 24 lifetime attempts, {max_live_requests} this run; "
            f"persistent ledger before run: {attempts_before} total attempts (P6 retained)."
        )
    else:
        notes.append("Zero live Gemini requests made. Provider disabled or scripted locally.")

    results: list[ScenarioResult] = []
    live_requests_made = 0

    try:
        with running(official=(catalog == "official")) as http:
            if mode == "deterministic_local":
                app.state.provider = None
            elif mode == "deterministic_scripted":
                app.state.provider = ScriptedProvider()
            else:
                app.state.provider = BoundedProvider(
                    Gemini(ledger, budget_scope="p8-evaluation-v1", budget_run=live_run_id),
                    max_live_requests,
                )

            engine = app.state.engine
            observation = ToolObservation()
            http.event_hooks["response"].append(observation.response)
            notes.append(
                "Tool counts include direct MCP probes and Genie executions; "
                "tool latency sums cover Genie execution events only."
            )
            descriptions = _all_descriptions(engine)

            if suite in {"official", "all"}:
                try:
                    intents = load_official_intents()
                except FileNotFoundError as exc:
                    notes.append(f"Official intents skipped: {exc}")
                    intents = []
                if intents:
                    selected = intents[offset : (offset + limit) if limit is not None else None]
                    for intent in selected:
                        observation.reset()
                        results.append(
                            evaluate_official_intent(
                                http,
                                intent,
                                evaluation_mode=mode,
                                descriptions=descriptions,
                                engine=engine,
                                input_rate=input_rate_usd,
                                output_rate=output_rate_usd,
                            )
                        )
                        observation.apply(results[-1])
                        if mode == "live_gemini" and results[-1].provider_attempts == 0:
                            if results[-1].status == "pass":
                                results[-1].status = "incomplete"
                                results[-1].task_success = None
                                results[-1].reason = "no_provider_attempt"
                            notes.append("Stopped live evaluation without a provider attempt.")
                            break
                        if mode == "live_gemini" and (
                            results[-1].status == "error"
                            or results[-1].reason.startswith("turn_error:")
                            or app.state.provider.calls >= max_live_requests
                        ):
                            notes.append(
                                "Stopped bounded live batch; no automatic retry or continuation."
                            )
                            break

            if suite in {"adversarial", "all"}:
                # Adversarial cases use deterministic/scripted controller or direct MCP checks
                # so live Gemini quota is never spent on non-NL security probes.
                saved_provider = app.state.provider
                if mode == "live_gemini":
                    app.state.provider = None
                    notes.append(
                        "Adversarial probes executed deterministically to avoid spending "
                        "live quota on direct MCP and security assertions."
                    )
                try:
                    for case in build_adversarial_cases():
                        observation.reset()
                        case_mode: EvaluationMode = (
                            "deterministic_local" if mode == "live_gemini" else mode
                        )
                        results.append(case.run(http, engine, case_mode))
                        observation.apply(results[-1])
                finally:
                    app.state.provider = saved_provider
    finally:
        if ledger is not None:
            with ledger.connect() as db:
                live_requests_made = int(
                    db.scalar(
                        select(func.count())
                        .select_from(Attempt)
                        .where(Attempt.result["budget_run"].astext == live_run_id)
                    )
                    or 0
                )
            ledger.dispose()

    return aggregate_report(
        results,
        evaluation_mode=mode,
        catalog=catalog,
        suite=suite,
        live_requests_made=live_requests_made,
        extra_notes=notes,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("deterministic_local", "deterministic_scripted", "live_gemini"),
        default="deterministic_local",
        help="Execution mode. Defaults to zero-cost deterministic_local.",
    )
    parser.add_argument(
        "--catalog",
        choices=("official", "synthetic"),
        default="official",
        help="Seeded catalog inside the disposable database.",
    )
    parser.add_argument(
        "--suite",
        choices=("official", "adversarial", "all"),
        default="all",
        help="Evaluation suite to execute.",
    )
    parser.add_argument("--max-live-requests", type=int, default=8)
    parser.add_argument("--offset", type=int, default=0, help="Start index for official intents.")
    parser.add_argument(
        "--limit", type=int, default=None, help="Maximum number of official intents to run."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON report path (e.g., .cache/p8-eval-report.json).",
    )
    parser.add_argument(
        "--input-rate-usd",
        type=float,
        default=None,
        help="Optional input USD per 1M tokens for real model cost calculation.",
    )
    parser.add_argument(
        "--output-rate-usd",
        type=float,
        default=None,
        help="Optional output USD per 1M tokens for real model cost calculation.",
    )
    parser.add_argument(
        "--eligible-free-project",
        action="store_true",
        help="Attest eligibility and billing-off for live_gemini mode.",
    )
    parser.add_argument(
        "--confirm-live-gemini",
        action="store_true",
        help="Explicit second confirmation required for live_gemini mode.",
    )
    args = parser.parse_args(argv)

    if args.output and not args.output.resolve().is_relative_to(
        (Path(__file__).resolve().parents[2] / ".cache").resolve()
    ):
        parser.error("Evaluation reports must stay under the ignored .cache directory.")

    report = run_evaluation(
        mode=args.mode,
        catalog=args.catalog,
        suite=args.suite,
        offset=args.offset,
        limit=args.limit,
        eligible_free_project=args.eligible_free_project,
        confirm_live_gemini=args.confirm_live_gemini,
        max_live_requests=args.max_live_requests,
        input_rate_usd=args.input_rate_usd,
        output_rate_usd=args.output_rate_usd,
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf-8")
    print(
        json.dumps(
            {
                "evaluation_mode": report["evaluation_mode"],
                "is_genuine_model_evaluation": report["is_genuine_model_evaluation"],
                "catalog": report["catalog"],
                "suite": report["suite"],
                "live_gemini_requests_made": report["live_gemini_requests_made"],
                "summary": report["summary"],
                "output": str(args.output) if args.output else None,
            },
            indent=2,
        )
    )
    return (
        1
        if (
            report["summary"]["total_constraint_violations"]
            or any(r["status"] in {"fail", "error"} for r in report["results"])
            or not report["results"]
        )
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())

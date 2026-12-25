"""Structured evaluation metrics and report aggregation.

Never fabricates token counts, costs, or hidden-test claims.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

EvaluationMode = Literal[
    "deterministic_local",
    "deterministic_scripted",
    "mcp_deterministic",
    "live_gemini",
]
ScenarioSource = Literal["official_intent", "adversarial_generalized"]
ScenarioStatus = Literal["pass", "fail", "unsupported", "incomplete", "error"]
# "failed" and "mixed" scenarios were completed by the local controller, wholly or partly.
Inference = Literal["none", "model", "mixed", "failed"]

DISCLAIMER = (
    "Local reproducibility evaluation only. These scenarios are NOT the organizers' "
    "hidden evaluation suite. Deterministic runs do not measure real LLM accuracy."
)


@dataclass
class Violation:
    code: str
    detail: str


@dataclass
class TokenUsage:
    input: int | None = None
    output: int | None = None
    thinking: int | None = None
    reserved: int | None = None


@dataclass
class ScenarioResult:
    scenario_id: str
    source: ScenarioSource
    category: str
    evaluation_mode: EvaluationMode
    status: ScenarioStatus
    task_success: bool | None
    reason: str
    violations: list[Violation] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)
    tool_call_count: int = 0
    tool_latency_ms_sum: int = 0
    tool_latency_ms_max: int = 0
    total_latency_ms: int = 0
    provider_attempts: int = 0
    provider_latency_ms_sum: int = 0
    provider_failures: dict[str, int] = field(default_factory=dict)
    inference: Inference = "none"
    tokens: TokenUsage = field(default_factory=TokenUsage)
    cost_usd: float | None = None
    cost_note: str = "unknown_no_live_pricing_applied"
    clarification: str | None = None
    order_placed: bool = False
    expectations_checked: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_inference(attempts: list[dict[str, Any]]) -> tuple[Inference, dict[str, int]]:
    """Separate validated model selections from spent attempts that fell back locally."""
    failed = [a for a in attempts if a.get("outcome") != "ok"]
    reasons = Counter(str(a.get("failure_reason") or a.get("outcome")) for a in failed)
    if not attempts:
        return "none", {}
    if not failed:
        return "model", {}
    return "failed" if len(failed) == len(attempts) else "mixed", dict(sorted(reasons.items()))


def require_inference(result: ScenarioResult) -> None:
    """In a live run, a pass that relied on local fallback is not a model success."""
    if result.status == "pass" and result.inference != "model":
        result.status, result.task_success = "incomplete", None
        result.reason = (
            "no_provider_attempt"
            if result.inference == "none"
            else "inference_failed_local_fallback"
        )


def compute_cost_usd(
    tokens: TokenUsage,
    input_per_million_usd: float | None,
    output_per_million_usd: float | None,
) -> tuple[float | None, str]:
    """Compute cost only when real token counts and explicit rates are supplied."""
    if input_per_million_usd is None or output_per_million_usd is None:
        return None, "unknown_no_rates_configured"
    if tokens.input is None or tokens.output is None:
        return None, "unavailable_no_real_token_counts"
    if any(
        not math.isfinite(rate) or rate < 0
        for rate in (input_per_million_usd, output_per_million_usd)
    ):
        raise ValueError("Rates must be finite and nonnegative")
    cost = (
        tokens.input * input_per_million_usd
        + (tokens.output + (tokens.thinking or 0)) * output_per_million_usd
    ) / 1_000_000.0
    return round(cost, 8), (
        "estimated_from_reported_tokens_thinking_unknown"
        if tokens.thinking is None
        else "estimated_from_configured_rates_and_reported_tokens"
    )


def aggregate_report(
    results: list[ScenarioResult],
    *,
    evaluation_mode: EvaluationMode,
    catalog: str,
    suite: str,
    live_requests_made: int = 0,
    extra_notes: list[str] | None = None,
) -> dict[str, Any]:
    """Aggregate scenario results while keeping modes, sources, and statuses distinct."""
    by_status = Counter(r.status for r in results)
    by_source: dict[str, dict[str, int]] = {}
    by_category: dict[str, dict[str, int]] = {}
    violations_by_code = Counter(v.code for r in results for v in r.violations)
    failures: Counter[str] = Counter()
    for r in results:
        failures.update(r.provider_failures)

    for r in results:
        src = by_source.setdefault(r.source, {})
        src[r.status] = src.get(r.status, 0) + 1
        cat = by_category.setdefault(r.category, {})
        cat[r.status] = cat.get(r.status, 0) + 1

    decided = [r for r in results if r.task_success is not None]
    passed = sum(1 for r in decided if r.task_success)
    latencies = sorted(r.total_latency_ms for r in results)
    p50_ms = latencies[len(latencies) // 2] if latencies else 0
    max_ms = latencies[-1] if latencies else 0

    real_input_tokens = [r.tokens.input for r in results if r.tokens.input is not None]
    real_output_tokens = [r.tokens.output for r in results if r.tokens.output is not None]
    real_thinking_tokens = [r.tokens.thinking for r in results if r.tokens.thinking is not None]
    real_costs = [r.cost_usd for r in results if r.cost_usd is not None]

    return {
        "schema_version": "1.2",
        "generated_at": datetime.now(UTC).isoformat(),
        "disclaimer": DISCLAIMER,
        "evaluation_mode": evaluation_mode,
        "is_genuine_model_evaluation": (
            evaluation_mode == "live_gemini"
            and live_requests_made > 0
            and any(r.inference in {"model", "mixed"} for r in results)
        ),
        "catalog": catalog,
        "suite": suite,
        "live_gemini_requests_made": live_requests_made,
        "summary": {
            "total_scenarios": len(results),
            "counts_by_status": dict(sorted(by_status.items())),
            "counts_by_source": by_source,
            "counts_by_category": by_category,
            "decided_count": len(decided),
            "task_success_rate_all": round(passed / len(results), 4) if results else None,
            "coverage_note": (
                "Incomplete, unsupported and error outcomes remain in the all-scenario denominator."
            ),
            "task_success_count": passed,
            "task_success_rate_on_decided": round(passed / len(decided), 4) if decided else None,
            "total_constraint_violations": sum(violations_by_code.values()),
            "violations_by_code": dict(sorted(violations_by_code.items())),
            "total_tool_calls": sum(r.tool_call_count for r in results),
            "latency_ms": {
                "sum": sum(latencies),
                "p50": p50_ms,
                "max": max_ms,
            },
            "provider_attempts": sum(r.provider_attempts for r in results),
            "provider_latency_ms_sum": sum(r.provider_latency_ms_sum for r in results),
            "provider_failures": sum(sum(r.provider_failures.values()) for r in results),
            "provider_failures_by_reason": dict(sorted(failures.items())),
            "inference": {
                kind: {
                    "scenarios": sum(r.inference == kind for r in results),
                    "task_success_count": sum(
                        r.inference == kind and bool(r.task_success) for r in results
                    ),
                }
                for kind in ("none", "model", "mixed", "failed")
            },
            "tokens": {
                "input_total": sum(real_input_tokens) if real_input_tokens else None,
                "output_total": sum(real_output_tokens) if real_output_tokens else None,
                "thinking_total": sum(real_thinking_tokens) if real_thinking_tokens else None,
                "totals_are_reported_portions_only": True,
                "scenarios_with_reported_input": len(real_input_tokens),
                "scenarios_with_reported_output": len(real_output_tokens),
                "note": (
                    "reported_by_provider"
                    if real_input_tokens or real_output_tokens
                    else "unreported_provider_usage"
                    if any(r.provider_attempts for r in results)
                    else "none_no_live_model_calls"
                ),
            },
            "cost_usd": {
                "total": round(sum(real_costs), 8) if real_costs else None,
                "note": (
                    "estimated_from_configured_rates"
                    if real_costs
                    else "unavailable_no_live_model_cost"
                ),
            },
        },
        "notes": extra_notes or [],
        "results": [r.to_dict() for r in results],
    }

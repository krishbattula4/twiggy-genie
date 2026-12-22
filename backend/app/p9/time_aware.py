"""Isolated time-aware recommendation logic reusing existing catalog/policy rules.

Uses local time (default Asia/Kolkata), actual open_hours windows (including overnight
spans such as 18:00-02:00), and transparent heuristic ranking over real catalog labels.
Does not invent nutrition metadata, breakfast-only flags, or live traffic data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from ..commerce.catalog import discover
from ..commerce.context import Context
from ..commerce.contracts import Conflict, ConflictSummary, Filters, Match

MealPeriod = Literal["breakfast", "lunch", "evening_snack", "dinner", "late_night"]
HoursStatus = Literal["open", "closing_soon", "closed_for_hours", "hours_unknown"]

_HOURS_RE = re.compile(r"^([0-2][0-9]):([0-5][0-9])-([0-2][0-9]):([0-5][0-9])$")
_DEFAULT_TZ_NAME = "Asia/Kolkata"
_IST_FALLBACK = timezone(timedelta(hours=5, minutes=30), "IST")
_LIMITATION = (
    "Time-of-day ranking uses local time, open_hours and catalog labels only. "
    "Ranks at most the first 150 eligible matches; not exhaustive. "
    "No verified nutrition, kitchen-cutoff, or live traffic data. Listed allergens only."
)
_CLOSING_SOON_FLOOR_MIN = 30
_MAX_SCAN_OFFSET = 120

_PERIOD_CUISINES: dict[MealPeriod, frozenset[str]] = {
    "breakfast": frozenset({"south indian", "healthy"}),
    "lunch": frozenset({"north indian", "south indian", "biryani", "healthy"}),
    "evening_snack": frozenset({"street food", "desserts", "chinese"}),
    "dinner": frozenset({"north indian", "biryani", "chinese", "seafood", "south indian"}),
    "late_night": frozenset({"street food", "biryani", "chinese", "desserts", "south indian"}),
}
_PERIOD_KEYWORDS: dict[MealPeriod, tuple[str, ...]] = {
    "breakfast": ("idli", "dosa", "upma", "vada", "paratha", "sprouts", "chole bhature"),
    "lunch": ("thali", "rice", "biryani", "khichdi", "salad", "dal", "paneer", "bowl", "curry"),
    "evening_snack": (
        "chaat",
        "puri",
        "vada pav",
        "dabeli",
        "roll",
        "pav bhaji",
        "brownie",
        "jamun",
        "custard",
        "chikki",
        "rasmalai",
        "noodles",
    ),
    "dinner": (
        "biryani",
        "curry",
        "masala",
        "butter",
        "kadai",
        "dal",
        "rogan",
        "fried rice",
        "manchurian",
        "noodles",
        "fish",
        "crab",
        "prawn",
    ),
    "late_night": (
        "roll",
        "pav bhaji",
        "vada pav",
        "dabeli",
        "biryani",
        "noodles",
        "fried rice",
        "brownie",
        "jamun",
        "dosa",
    ),
}
_QUICK_PREP_PERIODS: frozenset[MealPeriod] = frozenset({"breakfast", "evening_snack", "late_night"})


def _resolve_tz(tz_name: str) -> tzinfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        if tz_name == _DEFAULT_TZ_NAME:
            return _IST_FALLBACK
        raise ValueError(f"Unknown timezone: {tz_name}") from None


def _ensure_aware_local(local_now: datetime, tz: tzinfo) -> datetime:
    if local_now.tzinfo is None or local_now.utcoffset() is None:
        raise ValueError("local_now must be timezone-aware")
    return local_now.astimezone(tz)


@dataclass(frozen=True)
class OpenHoursWindow:
    start_minute: int
    end_minute: int
    always_open: bool = False

    @property
    def overnight(self) -> bool:
        return not self.always_open and self.end_minute < self.start_minute

    def evaluate(
        self,
        local_dt: datetime,
        *,
        eta_total_minutes: int | None = None,
    ) -> tuple[HoursStatus, int | None, bool]:
        """Return (status, minutes_until_close, closing_soon) for a local aware datetime."""
        if self.always_open:
            return "open", None, False
        now_min = local_dt.hour * 60 + local_dt.minute
        if not self.overnight:
            if not (self.start_minute <= now_min < self.end_minute):
                return "closed_for_hours", None, False
            remaining = self.end_minute - now_min
        else:
            if now_min >= self.start_minute:
                remaining = (1440 - now_min) + self.end_minute
            elif now_min < self.end_minute:
                remaining = self.end_minute - now_min
            else:
                return "closed_for_hours", None, False
        buffer_min = max(_CLOSING_SOON_FLOOR_MIN, eta_total_minutes or 0)
        closing_soon = remaining <= buffer_min
        return ("closing_soon" if closing_soon else "open"), remaining, closing_soon


def parse_open_hours(spec: str | None) -> OpenHoursWindow | None:
    """Parse strict HH:MM-HH:MM local hours. Returns None for malformed or ambiguous strings."""
    if not isinstance(spec, str):
        return None
    match = _HOURS_RE.fullmatch(spec.strip())
    if not match:
        return None
    sh, sm, eh, em = (int(part) for part in match.groups())
    if sh > 23 or sm > 59 or em > 59:
        return None
    if eh == 24 and em == 0 and sh == 0 and sm == 0:
        return OpenHoursWindow(start_minute=0, end_minute=1440, always_open=True)
    if eh > 23:
        return None
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    if start_min == end_min:
        return None
    return OpenHoursWindow(start_minute=start_min, end_minute=end_min)


def evaluate_open_hours(
    spec: str | None,
    local_dt: datetime,
    *,
    tz_name: str = _DEFAULT_TZ_NAME,
    eta_total_minutes: int | None = None,
) -> tuple[HoursStatus, int | None, bool]:
    """Fail-closed evaluation of open_hours at the given timezone-aware datetime."""
    tz = _resolve_tz(tz_name)
    aware = _ensure_aware_local(local_dt, tz)
    window = parse_open_hours(spec)
    if window is None:
        return "hours_unknown", None, False
    return window.evaluate(aware, eta_total_minutes=eta_total_minutes)


def classify_meal_period(local_dt: datetime, *, tz_name: str = _DEFAULT_TZ_NAME) -> MealPeriod:
    """Map an aware local datetime into a broad meal-period label."""
    tz = _resolve_tz(tz_name)
    aware = _ensure_aware_local(local_dt, tz)
    hour = aware.hour
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "evening_snack"
    if 19 <= hour < 23:
        return "dinner"
    return "late_night"


class TimeAwareRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    match: Match
    hours_status: HoursStatus
    minutes_until_close: int | None = None
    closing_soon: bool = False
    score: float
    reasons: list[str] = Field(default_factory=list)


class TimeAwareResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    local_time_iso: str
    timezone: str
    meal_period: MealPeriod
    recommendations: list[TimeAwareRecommendation] = Field(default_factory=list)
    excluded_by_hours: int = 0
    excluded_unknown_hours: int = 0
    conflict_summary: ConflictSummary | None = None
    limitation: str = _LIMITATION


def _score_match(
    match: Match,
    period: MealPeriod,
    window: OpenHoursWindow | None,
) -> tuple[float, list[str]]:
    score = float(match.restaurant.rating) * 0.2 + float(match.dish.rating) * 0.1
    reasons: list[str] = [f"period:{period}"]
    cuisine_low = (match.restaurant.cuisine or "").casefold()
    if cuisine_low in _PERIOD_CUISINES[period]:
        score += 2.0
        reasons.append(f"cuisine_affinity:{match.restaurant.cuisine}")
    dish_low = (match.dish.name or "").casefold()
    if any(kw in dish_low for kw in _PERIOD_KEYWORDS[period]):
        score += 1.5
        reasons.append("dish_keyword_affinity")
    if period in _QUICK_PREP_PERIODS and match.dish.prep_minutes <= 18:
        score += 0.75
        reasons.append(f"quick_prep:{match.dish.prep_minutes}m")
    if period == "late_night" and window is not None and window.overnight:
        score += 1.0
        reasons.append("overnight_hours")
    return round(score, 3), reasons


def recommend_for_time(
    ctx: Context,
    filters: Filters,
    *,
    local_now: datetime | None = None,
    tz_name: str = _DEFAULT_TZ_NAME,
    enforce_open_hours: bool = True,
    limit: int = 10,
) -> TimeAwareResponse:
    """Return time-aware eligible recommendations reusing discover() and policy rules."""
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    if filters.availability == "closed":
        raise Conflict("closed")
    tz = _resolve_tz(tz_name)
    base_now = local_now if local_now is not None else ctx.clock()
    aware = _ensure_aware_local(base_now, tz)
    period = classify_meal_period(aware, tz_name=tz_name)

    all_matches: list[Match] = []
    offset = 0
    conflict_summary: ConflictSummary | None = None
    while offset < _MAX_SCAN_OFFSET:
        page_filters = filters.model_copy(
            update={"availability": "open", "offset": offset, "limit": 50}
        )
        page = discover(ctx, page_filters)
        if offset == 0 and not page.matches:
            conflict_summary = page.conflict_summary
        all_matches.extend(page.matches)
        if page.next_offset is None:
            break
        offset = page.next_offset

    ranked: list[TimeAwareRecommendation] = []
    excluded_by_hours = 0
    excluded_unknown_hours = 0
    for match in all_matches:
        window = parse_open_hours(match.restaurant.open_hours)
        if window is None:
            status: HoursStatus = "hours_unknown"
            remaining: int | None = None
            closing_soon = False
        else:
            status, remaining, closing_soon = window.evaluate(
                aware, eta_total_minutes=match.eta.total_minutes
            )
        if enforce_open_hours:
            if status == "closed_for_hours":
                excluded_by_hours += 1
                continue
            if status == "hours_unknown":
                excluded_unknown_hours += 1
                continue
        score, reasons = _score_match(match, period, window)
        if closing_soon:
            reasons.append("closing_soon")
        ranked.append(
            TimeAwareRecommendation(
                match=match,
                hours_status=status,
                minutes_until_close=remaining,
                closing_soon=closing_soon,
                score=score,
                reasons=reasons,
            )
        )

    ranked.sort(
        key=lambda item: (
            0 if item.hours_status == "open" else 1 if item.hours_status == "closing_soon" else 2,
            -item.score,
            item.match.restaurant.id,
            item.match.dish.id,
        )
    )
    return TimeAwareResponse(
        local_time_iso=aware.isoformat(),
        timezone=tz_name,
        meal_period=period,
        recommendations=ranked[:limit],
        excluded_by_hours=excluded_by_hours,
        excluded_unknown_hours=excluded_unknown_hours,
        conflict_summary=conflict_summary,
    )

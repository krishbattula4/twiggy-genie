"""Pure rules shared by catalog, cart, quote and checkout."""

from functools import lru_cache
from math import asin, ceil, cos, radians, sin, sqrt

from ..allergens import label
from ..models import LABELS
from .contracts import Effective, Estimate, Limits

# The four approved diets form a nested chain of allowed sets.
DIET_ORDER = ("jain", "veg", "eggetarian", "nonveg")


def tightest(*values):
    return min((v for v in values if v is not None), default=None)


def intersect(previous: Effective, limits: Limits) -> Effective:
    known, unknown = set(previous.allergens), set(previous.unresolved)
    for term in limits.allergens:
        if token := label(term):
            known.add(token)
        else:
            unknown.add(term)
    return Effective(
        diet=min(previous.diet, limits.diet or previous.diet, key=DIET_ORDER.index),
        allergens=sorted(known),
        unresolved=sorted(unknown),
        max_total_paise=tightest(
            previous.max_total_paise,
            limits.max_total_paise,
            limits.budget * 100 if limits.budget else None,
            limits.under * 100 - 1 if limits.under else None,
        ),
        max_eta_minutes=tightest(previous.max_eta_minutes, limits.max_eta_minutes),
    )


def compatible(diet: str, veg_type: str, jain: bool) -> bool:
    if veg_type == "veg":
        return diet != "jain" or jain
    if veg_type == "egg":
        return diet in ("eggetarian", "nonveg")
    return veg_type == "nonveg" and diet == "nonveg"


def dish_issues(dish, rules: Effective) -> list[str]:
    issues = []
    if not compatible(rules.diet, dish.veg_type, dish.jain_friendly):
        issues.append("diet_conflict")
    if rules.unresolved:
        issues.append("allergen_unknown")
    labels = dish.allergens
    if not isinstance(labels, list) or any(token not in LABELS for token in labels):
        issues.append("metadata_unknown")
    elif set(labels).intersection(rules.allergens):
        issues.append("allergen_conflict")
    return issues


def total_issues(total: int, eta: Estimate, rules: Effective) -> list[str]:
    issues = []
    if rules.max_total_paise is not None and total > rules.max_total_paise:
        issues.append("over_budget")
    if rules.max_eta_minutes is not None:
        if eta.total_minutes is None:
            issues.append("eta_unknown")
        elif eta.total_minutes > rules.max_eta_minutes:
            issues.append("too_late")
    return issues


def distance(a, b):
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 12742 * asin(sqrt(min(1, h)))


@lru_cache(maxsize=32)
def medoid(points: tuple):
    """Cache by the ordered official IDs and exact city coordinates."""

    def score(row):
        return sum(distance(row[1:], q[1:]) for q in points), row[0]

    return min(points, key=score)[1:] if points else None


def within_catalog_coverage(points: tuple, pin: tuple) -> bool:
    """Conservative simulation coverage: the city's catalog radius around its medoid."""
    center = medoid(points)
    if center is None or None in pin:
        return False
    radius = max(distance(center, row[1:]) for row in points)
    return distance(center, pin) <= radius


def estimate(prep: int, restaurant, point, source: str) -> Estimate:
    travel = None
    if point and None not in point:
        travel = ceil(distance((restaurant.lat, restaurant.lng), point) * 60 / 20)
    return Estimate(
        prep_minutes=prep,
        travel_minutes=travel,
        destination_type=source,
        total_minutes=None if travel is None else prep + travel,
    )

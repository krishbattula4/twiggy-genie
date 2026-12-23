from types import SimpleNamespace

from app.commerce.contracts import Effective, Limits
from app.commerce.policy import (
    dish_issues,
    distance,
    estimate,
    intersect,
    medoid,
    total_issues,
    within_catalog_coverage,
)


def rules():
    return Effective(
        diet="veg", allergens=["soy"], unresolved=[], max_total_paise=30000, max_eta_minutes=30
    )


def test_missing_unknown_and_empty_labels():
    dish = SimpleNamespace(veg_type="veg", jain_friendly=False, allergens=None)
    assert dish_issues(dish, rules()) == ["metadata_unknown"]
    dish.allergens = ["unknown"]
    assert dish_issues(dish, rules()) == ["metadata_unknown"]
    dish.allergens = []
    assert dish_issues(dish, rules()) == []
    unclear = intersect(rules(), Limits(allergens=["unknown"]))
    assert dish_issues(dish, unclear) == ["allergen_unknown"]
    dish.allergens = ["soy"]
    assert dish_issues(dish, rules()) == ["allergen_conflict"]


def test_bounds_and_deadlines():
    point = SimpleNamespace(lat=0, lng=0)
    exact = estimate(30, point, (0, 0), "user_unverified")
    assert not total_issues(30000, exact, rules())
    assert total_issues(30001, exact, rules()) == ["over_budget"]
    strict = intersect(rules(), Limits(under=300))
    assert strict.max_total_paise == 29999
    assert total_issues(30000, exact, strict) == ["over_budget"]
    assert total_issues(1, estimate(31, point, (0, 0), "user_unverified"), rules()) == ["too_late"]
    assert total_issues(1, estimate(10, point, None, "missing"), rules()) == ["eta_unknown"]


def test_medoid_tie_break_and_intersection():
    assert medoid((("b", 0, 0), ("a", 0, 1))) == (0, 1)
    merged = intersect(
        rules(),
        Limits(diet="nonveg", allergens=["groundnuts", "milk"], budget=500, max_eta_minutes=50),
    )
    assert merged.diet == "veg" and merged.allergens == ["dairy", "peanut", "soy"]
    assert merged.max_total_paise == 30000 and merged.max_eta_minutes == 30


def test_catalog_coverage_and_distance_units():
    # Synthetic Bengaluru points: the medoid and two catalog edges.
    points = (("a", 13, 77.58), ("b", 13, 77.59), ("c", 13, 77.60))
    assert medoid(points) == (13, 77.59)
    assert within_catalog_coverage(points, (13, 77.59))
    assert within_catalog_coverage(points, (13, 77.60))
    assert not within_catalog_coverage(points, (13, 77.6001))
    assert not within_catalog_coverage(points, (0, 0))
    assert not within_catalog_coverage(points, (77.59, 13))
    assert not within_catalog_coverage(points, (None, 77.59))
    assert not within_catalog_coverage((), (13, 77.59))
    assert 111 < distance((0, 0), (0, 1)) < 112  # Kilometers, not meters.
    restaurant = SimpleNamespace(lat=13, lng=77.59)
    distant = estimate(20, restaurant, (0, 0), "user_unverified")
    assert 25000 < distant.total_minutes < 27000  # The old unguarded result.
    nearby = estimate(20, restaurant, (13, 77.60), "user_unverified")
    assert nearby.travel_minutes == 4 and nearby.total_minutes == 24

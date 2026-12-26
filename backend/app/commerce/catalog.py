from sqlalchemy import and_, exists, select

from ..allergens import possible_labels
from ..models import Dish, Restaurant
from .context import Context
from .contracts import Conflict, ConflictSummary, Filters, Item, Match, Merchant, Results
from .policy import dish_issues, estimate, intersect, total_issues


def discover(
    ctx: Context, filters: Filters, restaurant_id: str | None = None, *, view_only: bool = False
) -> Results:
    """Eligible dishes. An unresolved allergy refuses the search unless it is only for viewing.

    A view-only page marks nothing orderable and also hides labels the allergy might include.
    """
    rules = checked = intersect(ctx.rules, filters)
    if rules.unresolved:
        if not view_only:
            raise Conflict("allergen_unknown")
        hidden = possible_labels(rules.unresolved).union(rules.allergens)
        checked = rules.model_copy(update={"allergens": sorted(hidden), "unresolved": []})
    city = filters.city or ctx.profile.city
    merchant = None
    if restaurant_id:
        row = ctx.db.get(Restaurant, restaurant_id)
        if not row:
            raise Conflict("restaurant_missing")
        merchant = Merchant.model_validate(row)
        if filters.city and row.city != city:
            raise Conflict("city_conflict")
        city = row.city

    local = city == ctx.profile.city
    point, source = ctx.point(ctx.destination()) if local else (None, "outside_profile_city")
    if not point and rules.max_eta_minutes:
        raise Conflict("eta_unknown")
    rating = Dish.rating if merchant else Restaurant.rating
    q = (
        select(Restaurant, Dish)
        .join(Dish)
        .where(
            Restaurant.city == city, Dish.price >= filters.min_price, rating >= filters.min_rating
        )
    )
    if merchant:
        q = q.where(Restaurant.id == restaurant_id)
    elif filters.availability != "all":
        q = q.where(Restaurant.is_open == (filters.availability == "open"))
    if filters.cuisine:
        q = q.where(Restaurant.cuisine.icontains(filters.cuisine, autoescape=True))
    if filters.query:
        def named(column):  # Every word, in any order.
            return and_(*(column.icontains(w, autoescape=True) for w in filters.query.split()))

        match = named(Dish.name)
        # A word used in dish names asks for those dishes. "Biryani" must not bring back some
        # other dish because its restaurant has the word in its name. Anything else may be one.
        if not merchant and not ctx.db.scalar(select(exists().where(match))):
            match = named(Restaurant.name)
        q = q.where(match)
    if filters.max_price is not None:
        q = q.where(Dish.price <= filters.max_price)
    for column, value in [
        (Restaurant.price_band, filters.price_band),
        (Dish.spice_level, filters.spice_level),
        (Dish.jain_friendly, filters.jain_friendly),
    ]:
        if value is not None:
            q = q.where(column == value)
    if filters.min_spice is not None:
        q = q.where(Dish.spice_level >= filters.min_spice)
    if filters.max_spice is not None:
        q = q.where(Dish.spice_level <= filters.max_spice)
    # v1 has 3,000 rows. Stream a bounded join, then page after all safety checks.
    q = q.order_by(rating.desc(), Restaurant.id, Dish.price, Dish.id).limit(3000)
    matches = []
    seen = set()
    skipped = 0
    next_offset = None
    diet_excluded = 0
    unknown_excluded = 0
    allergen_excluded: dict[str, int] = {}
    budget_excluded = 0
    eta_excluded = 0
    collect_summary = filters.offset == 0 and not rules.unresolved
    with ctx.db.execute(q.execution_options(yield_per=100)) as rows:
        for r, d in rows:
            issues = dish_issues(d, checked)
            if issues:
                if collect_summary:
                    if "diet_conflict" in issues:
                        diet_excluded += 1
                    if "metadata_unknown" in issues:
                        unknown_excluded += 1
                    elif "allergen_conflict" in issues:
                        for token in set(d.allergens).intersection(rules.allergens):
                            allergen_excluded[token] = allergen_excluded.get(token, 0) + 1
                continue
            if not merchant and r.id in seen:
                continue
            eta = estimate(d.prep_minutes, r, point, source)
            t_issues = total_issues(d.price * 100, eta, rules)
            if t_issues:
                if collect_summary:
                    if "over_budget" in t_issues:
                        budget_excluded += 1
                    if "too_late" in t_issues:
                        eta_excluded += 1
                continue
            seen.add(r.id)
            if skipped < filters.offset:
                skipped += 1
                continue
            if len(matches) == filters.limit:
                next_offset = filters.offset + filters.limit
                break
            matches.append(
                Match(
                    restaurant=Merchant.model_validate(r),
                    dish=Item.model_validate(d),
                    eta=eta,
                    orderable=r.is_open and local and not rules.unresolved,
                )
            )
    summary = None
    if (
        not matches
        and collect_summary
        and (
            diet_excluded
            or unknown_excluded
            or allergen_excluded
            or budget_excluded
            or eta_excluded
        )
    ):
        summary = ConflictSummary(
            diet_conflict=diet_excluded,
            allergen_conflicts=dict(sorted(allergen_excluded.items())),
            metadata_unknown=unknown_excluded,
            over_budget=budget_excluded,
            too_late=eta_excluded,
        )
    return Results(
        restaurant=merchant,
        matches=matches,
        next_offset=next_offset,
        constraints=rules,
        conflict_summary=summary,
    )

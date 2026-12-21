from sqlalchemy import or_, select

from ..models import Dish, Restaurant
from .context import Context
from .contracts import Conflict, Filters, Item, Match, Merchant, Results
from .policy import dish_issues, estimate, intersect, total_issues


def discover(ctx: Context, filters: Filters, restaurant_id: str | None = None) -> Results:
    rules = intersect(ctx.rules, filters)
    if rules.unresolved:
        raise Conflict("allergen_unknown")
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
        match = Dish.name.icontains(filters.query, autoescape=True)
        if not merchant:
            match = or_(match, Restaurant.name.icontains(filters.query, autoescape=True))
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
    # v1 has 3,000 rows. Stream a bounded join, then page after all safety checks.
    q = q.order_by(rating.desc(), Restaurant.id, Dish.price, Dish.id).limit(3000)
    matches = []
    seen = set()
    skipped = 0
    next_offset = None
    with ctx.db.execute(q.execution_options(yield_per=100)) as rows:
        for r, d in rows:
            if (not merchant and r.id in seen) or dish_issues(d, rules):
                continue
            eta = estimate(d.prep_minutes, r, point, source)
            if total_issues(d.price * 100, eta, rules):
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
                    orderable=r.is_open and local,
                )
            )
    return Results(restaurant=merchant, matches=matches, next_offset=next_offset, constraints=rules)

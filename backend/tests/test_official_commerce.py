"""Local, catalog-wide service exercise. No evaluator prompts or expected answers."""

import json
import secrets
from collections import defaultdict
from statistics import median
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from market_helpers import Customer
from sqlalchemy import select

from app.commerce.cart import ActiveCart
from app.commerce.catalog import discover
from app.commerce.checkout import place, preview
from app.commerce.contracts import Change, Filters, Preview, Receipt
from app.commerce.orders import track
from app.config import ROOT
from app.db import build_engine
from app.main import app
from app.models import CITIES, Restaurant
from seed import official_catalog, seed
from testing import disposable, migrate


@pytest.mark.skipif(not (ROOT / "data").exists(), reason="Private catalog only")
def test_official_workflow(engine, monkeypatch):
    with disposable() as config:
        monkeypatch.setenv("POSTGRES_DB", config.database)
        monkeypatch.setenv("COMMERCE_APPROVAL_KEY", secrets.token_hex(48))
        db = build_engine(config)
        try:
            migrate(db)
            with db.begin() as conn:
                seed(conn, *official_catalog())
                descriptions = set(conn.scalars(select(Restaurant.description)))
            with TestClient(app) as client:
                measure(client, db, descriptions)
        finally:
            db.dispose()


def measure(client, db, descriptions):
    times = defaultdict(list)
    for n in range(13):
        user = Customer(client, db, city=CITIES[n % len(CITIES)])

        def run(name, fn, *args, user=user, n=n):
            start = perf_counter()
            result = user.call(fn, *args)
            elapsed = 1000 * (perf_counter() - start)
            if n:
                times[name].append(elapsed)
            return result

        result = run("search", discover, Filters(diet="veg"))
        assert not any(s in result.model_dump_json() for s in descriptions)
        restaurant = result.matches[0].restaurant
        menu = run("menu", discover, Filters(diet="veg", min_rating=1), restaurant.id)
        dish = menu.matches[0].dish
        assert dish.veg_type == "veg"
        cart = run("add", lambda ctx, cmd: ActiveCart(ctx).edit(cmd), Change(dish_id=dish.id))
        assert cart.total_paise == dish.price * 100
        quote = run("preview", preview, Preview())
        assert quote.cart == cart and quote.approvals_required == 1
        assert user.consent(quote.confirmation_id) == "approved"
        placed = run("place", place, quote.confirmation_id)
        assert isinstance(placed, Receipt) and placed.cart == cart
        tracked = run("track", track, placed.order_id)
        assert tracked.status == "PLACED"
        assert (
            user.request("POST", f"/orders/{placed.order_id}/cancel").json()["status"]
            == "CANCELLED"
        )
    print(
        "Twelve local measurements per operation, milliseconds",
        json.dumps(
            {k: {"median": round(median(v), 2), "max": round(max(v), 2)} for k, v in times.items()}
        ),
    )

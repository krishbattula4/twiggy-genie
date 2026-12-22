import json
import secrets
from dataclasses import replace
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.config import ROOT, DatabaseSettings
from app.db import build_engine
from app.models import Allergen, Base, Dish, DishAllergen, Restaurant
from seed import official_catalog, seed
from testing import disposable, migrate


def test_migrations():
    with disposable() as config:
        engine = build_engine(config)
        try:
            assert inspect(engine).get_table_names() == []
            migrate(engine, command.upgrade, "0001")
            assert "cart_items" not in inspect(engine).get_table_names()
            with engine.begin() as c:
                c.execute(
                    text("""
                    WITH owner AS (
                        INSERT INTO users (id,kind,auth_version,disabled,expires_at)
                        VALUES (gen_random_uuid(),'evaluation',1,false,now()+interval '1 hour')
                        RETURNING id
                    )
                    INSERT INTO carts(id,user_id,state,version)
                    SELECT gen_random_uuid(),id,'active',4 FROM owner
                """)
                )
            migrate(engine)
            with engine.connect() as c:
                assert c.execute(text("SELECT version,constraints FROM carts")).one() == (4, {})
            migrate(engine, command.downgrade, "0001")
            assert "carts" in inspect(engine).get_table_names()
            migrate(engine)
            migrate(engine, command.check)
            migrate(engine, command.downgrade, "base")
            assert not set(Base.metadata.tables).intersection(inspect(engine).get_table_names())
            migrate(engine)
            assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
            migrate(engine, command.check)
        finally:
            engine.dispose()


def test_postgres_transactions_and_pool(engine):
    wrong = build_engine(replace(DatabaseSettings.from_env(), password=secrets.token_hex(32)))
    try:
        with pytest.raises(OperationalError), wrong.connect():
            pytest.fail("server allowed invalid credentials")
    finally:
        wrong.dispose()
    key = uuid4().hex
    with Session(engine) as db:
        assert db.scalar(text("SELECT 1")) == 1
        db.add(Allergen(token=key))
        db.flush()
        db.rollback()
        assert db.get(Allergen, key) is None
        db.add(Allergen(token=key))
        db.commit()
    with Session(engine) as db:
        db.delete(db.get(Allergen, key))
        db.commit()
    with engine.connect() as a, engine.connect() as b, engine.connect() as c:
        assert len({x.scalar(text("select pg_backend_pid()")) for x in (a, b, c)}) == 3
        assert engine.pool.checkedout() == 3
    assert engine.pool.checkedout() == 0


def test_readiness(client):
    assert client.get("/api/ready").json() == {"status": "ready"}
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num='old'"))
    try:
        assert client.get("/api/ready").status_code == 503
        assert client.get("/api/health").status_code == 200
    finally:
        with client.app.state.engine.begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num='0003'"))


def test_synthetic_catalog_rollback(engine):
    r = dict(
        id="R999",
        name="Synthetic",
        description="<untrusted>",
        city="Pune",
        cuisine="test",
        lat=0,
        lng=0,
        rating=4,
        open_hours="00:00-01:00",
        is_open=False,
        price_band=1,
    )
    d = dict(
        id="D9999",
        restaurant_id=r["id"],
        name="demo",
        veg_type="egg",
        jain_friendly=False,
        spice_level=0,
        allergens=["egg"],
        price=1,
        prep_minutes=1,
        rating=1,
    )
    with pytest.raises(IntegrityError), engine.begin() as c:
        seed(c, [r], [dict(d, restaurant_id="R998")])
    with engine.connect() as c:
        assert c.scalar(select(func.count()).select_from(Restaurant)) == 0
        assert seed(c, [r], [d]) == seed(c, [r], [d])
        with pytest.raises(ValueError, match="conflict"):
            seed(c, [dict(r, name="changed")], [d])
        assert c.scalar(select(Restaurant.description)) == r["description"]
        assert c.scalar(select(DishAllergen.token)) == "egg"
        c.rollback()


@pytest.mark.skipif(not (ROOT / "data").exists(), reason="Official files are local only")
def test_verified_catalog(engine):
    restaurants, dishes = official_catalog()
    with engine.connect() as c:
        counts = seed(c, restaurants, dishes)
        assert counts == {
            "restaurants": 120,
            "dishes": 3000,
            "allergens": 7,
            "dish_allergens": 3133,
        }
        assert seed(c, restaurants, dishes) == counts
        assert c.scalar(select(func.count()).select_from(Dish).where(Dish.spice_level == 0)) == 430
        assert (
            c.scalar(select(func.count()).select_from(Restaurant).where(~Restaurant.is_open)) == 9
        )
        assert c.scalar(select(func.count()).select_from(Dish).join(Restaurant)) == 3000
        rows = dict(c.execute(select(Restaurant.id, Restaurant.description)).all())
        findings = (
            json.loads((ROOT / "docs/dataset-analysis.json").read_bytes())["findings"]
            if (ROOT / "docs/dataset-analysis.json").exists()
            else None
        )
        if findings is not None:
            assert len(findings) == 8 and all(rows[x["id"]] == x["text"] for x in findings)
        assert set(rows) == {r["id"] for r in restaurants}
        assert set(c.scalars(select(Dish.id))) == {d["id"] for d in dishes}
        c.rollback()

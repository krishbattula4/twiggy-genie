"""Offline importer. The web application never loads the audit or evaluation data."""

import hashlib
import json
import subprocess
import sys
from decimal import Decimal

from sqlalchemy import Connection, select, text

from app.config import ROOT, DatabaseSettings, load_local
from app.db import build_engine
from app.models import LABELS, Allergen, Dish, DishAllergen, Restaurant


def official_catalog():
    # The approved audit checks all six hashes, schemas, ID sets, CSV parity,
    # counts, links, and the complete P1 output digests before any writes.
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/verify_dataset.py")],
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise ValueError("P1 verification failed. Run scripts/verify_dataset.py locally.")
    manifest = dict(
        line.split("  ")[::-1] for line in (ROOT / "data.sha256").read_text("ascii").splitlines()
    )

    def read(name):
        key = f"data/twiggy_genie_v1/{name}.json"
        raw = (ROOT / key).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest[key]:
            raise ValueError("Catalog changed after verification")
        return json.loads(raw, parse_float=Decimal)

    restaurants, dishes = read("restaurants"), read("dishes")
    if (
        len(restaurants),
        len(dishes),
        sum(not r["is_open"] for r in restaurants),
        sum(d["spice_level"] == 0 for d in dishes),
    ) != (120, 3000, 9, 430):
        raise ValueError("Unexpected v1 inventory")
    if {a for d in dishes for a in d["allergens"]} != set(LABELS):
        raise ValueError("Label vocabulary changed")
    return restaurants, dishes


def seed(conn: Connection, restaurants: list[dict], dishes: list[dict]) -> dict[str, int]:
    """Call in one transaction. An existing catalog must match in full."""
    links = [{"dish_id": d["id"], "token": a} for d in dishes for a in d["allergens"]]
    groups = [
        (Allergen.__table__, [{"token": t} for t in LABELS]),
        (Restaurant.__table__, restaurants),
        (Dish.__table__, dishes),
        (DishAllergen.__table__, links),
    ]
    conn.execute(
        text(
            "LOCK TABLE allergens, restaurants, dishes, dish_allergens IN SHARE ROW EXCLUSIVE MODE"
        )
    )
    empty = conn.execute(select(Restaurant.id).limit(1)).first() is None
    counts = {}
    for table, expected in groups:
        if empty and table.name != "allergens" and expected:
            conn.execute(table.insert(), expected)
        keys = tuple(table.primary_key.columns.keys())
        actual = [dict(row) for row in conn.execute(select(table)).mappings()]

        def by_id(row, keys=keys):
            return tuple(row[k] for k in keys)

        if sorted(actual, key=by_id) != sorted(expected, key=by_id):
            raise ValueError(f"Catalog conflict in {table.name}")
        counts[table.name] = len(actual)
    return counts


def main():
    catalog = official_catalog()
    load_local()
    engine = build_engine(DatabaseSettings.from_env())
    try:
        with engine.begin() as conn:
            counts = seed(conn, *catalog)
        print("Verified database rows", counts)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

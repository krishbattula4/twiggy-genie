"""Create a unique PostgreSQL database for a suite and remove only that database."""

import os
import secrets
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.config import ROOT, DatabaseSettings, load_local
from app.db import build_engine


@contextmanager
def disposable():
    load_local()
    settings = DatabaseSettings.from_env()
    if settings.host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("Tests create and drop databases only on this computer")
    name = "twiggy_test_" + uuid4().hex
    admin = create_engine(
        settings.url(), isolation_level="AUTOCOMMIT", poolclass=NullPool, hide_parameters=True
    )
    # The identifier consists solely of a fixed prefix and a generated UUID.
    with admin.connect() as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    try:
        yield replace(settings, database=name)
    finally:
        with admin.connect() as conn:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
        admin.dispose()


# The rights production gives its runtime login. Tests that connect as the table owner cannot
# notice a missing one. Update this together with any reviewed production grant.
RUNTIME_GRANTS = {
    "SELECT": "alembic_version allergens dish_allergens dishes provider_eligibility "
    "provider_ledger restaurants",
    "SELECT, INSERT": "commerce_replays genie_requests order_items order_status_history orders "
    "provider_attempts",
    "SELECT, INSERT, UPDATE": "addresses carts group_orders order_confirmations user_profiles "
    "users",
    "SELECT, INSERT, DELETE": "cloudflare_session_consents profile_allergens",
    "SELECT, INSERT, UPDATE, DELETE": "cart_items customer_session_grants genie_sessions",
    "UPDATE(id)": "dishes orders restaurants",
    "UPDATE(result, retry_at)": "provider_attempts",
}


@contextmanager
def runtime_role(engine):
    """A throwaway role limited like production, and the connection option that selects it."""
    role = "runtime_" + uuid4().hex
    with engine.begin() as conn:
        conn.exec_driver_sql(f"CREATE ROLE {role}")
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        for rights, tables in RUNTIME_GRANTS.items():
            conn.exec_driver_sql(f"GRANT {rights} ON {', '.join(tables.split())} TO {role}")
    try:
        yield {"PGOPTIONS": f"-c role={role}"}
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"DROP OWNED BY {role}")
            conn.exec_driver_sql(f"DROP ROLE {role}")


def migrate(engine, action=command.upgrade, *args):
    config = Config(str(ROOT / "backend/alembic.ini"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        action(config, *(args or (("head",) if action == command.upgrade else ())))


# Real orders cross every simulator stage by moving a test-only commerce clock.
# Tracking also shortens the stream window so held connections expire within the test.
CLOCKED = {
    "checkout.spec.ts": {},
    "groups.spec.ts": {},
    "tracking.spec.ts": {"SIMULATOR_STREAM_SECONDS": "12"},
}


# These register several customers each, so they do not share a server with the general suite.
P12K = ["allergy.spec.ts", "layout.spec.ts", "password.spec.ts"]
ASSIST = ["assist.spec.ts"]
CART = ["cart.spec.ts"]


def browser_suite(args=()):
    from fixtures_catalog import synthetic

    web = ROOT / "frontend"
    # Separate the P12 registration-heavy scenarios from the existing suite.
    # Each batch has a fresh disposable API and database; production limits
    # remain active for every browser test.
    existing = [path.name for path in sorted((web / "tests").glob("*.spec.ts"))
                if path.name not in {"p12.spec.ts", *P12K, *ASSIST, *CART, *CLOCKED}]
    batches = [list(args)] if args else [
        existing, ["p12.spec.ts"], P12K, ASSIST, CART, *([name] for name in CLOCKED)
    ]
    result = 0
    for batch in batches:
        code = run_browser_batch(web, batch, synthetic)
        if code and not result:
            result = code
    return result


def run_browser_batch(web, args, synthetic):
    clocked = [name for name in CLOCKED if name in args]
    with disposable() as settings, tempfile.TemporaryDirectory() as scratch:
        clock = Path(scratch, "simulator-clock")
        clock.write_text("0")
        engine = build_engine(settings)
        try:
            migrate(engine)
            with engine.begin() as conn:
                synthetic(conn)
        finally:
            engine.dispose()
        result = subprocess.run(
            ["node", str(web / "node_modules/@playwright/test/cli.js"), "test", *args],
            cwd=web,
            env={
                **os.environ,
                "POSTGRES_DB": settings.database,
                "AI_ENABLED": "false",
                "JWT_SECRET": secrets.token_hex(48),
                **({"SIMULATOR_CLOCK_FILE": str(clock)} if clocked else {}),
                **{key: value for name in clocked for key, value in CLOCKED[name].items()},
            },
            check=False,
        )
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(browser_suite(sys.argv[1:]))

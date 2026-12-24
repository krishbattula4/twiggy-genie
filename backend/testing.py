"""Create a unique PostgreSQL database for a suite and remove only that database."""

import os
import secrets
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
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


def migrate(engine, action=command.upgrade, *args):
    config = Config(str(ROOT / "backend/alembic.ini"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        action(config, *(args or (("head",) if action == command.upgrade else ())))


def browser_suite(args=()):
    from fixtures_catalog import synthetic

    web = ROOT / "frontend"
    # Separate the P12 registration-heavy scenarios from the existing suite.
    # Each batch has a fresh disposable API and database; production limits
    # remain active for every browser test.
    existing = [path.name for path in sorted((web / "tests").glob("*.spec.ts"))
                if path.name != "p12.spec.ts"]
    batches = [list(args)] if args else [existing, ["p12.spec.ts"]]
    result = 0
    for batch in batches:
        code = run_browser_batch(web, batch, synthetic)
        if code and not result:
            result = code
    return result


def run_browser_batch(web, args, synthetic):
    with disposable() as settings:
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
            },
            check=False,
        )
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(browser_suite(sys.argv[1:]))

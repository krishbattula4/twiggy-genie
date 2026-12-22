import os
import secrets

import pytest
from fastapi.testclient import TestClient

from app.db import build_engine
from app.main import app
from testing import disposable, migrate


@pytest.fixture(scope="session", autouse=True)
def engine():
    with disposable() as config, pytest.MonkeyPatch.context() as patch:
        patch.setenv("POSTGRES_DB", config.database)
        patch.setenv("AI_ENABLED", "false")
        patch.setenv("JWT_SECRET", secrets.token_hex(48))
        db = build_engine(config)
        try:
            migrate(db)
            yield db
        finally:
            db.dispose()


@pytest.fixture
def client(engine):
    with TestClient(app) as api:
        assert app.state.engine.url.database == os.environ["POSTGRES_DB"]
        yield api

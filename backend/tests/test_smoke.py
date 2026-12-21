import pytest
from fastapi.testclient import TestClient

from app.config import DatabaseSettings
from app.db import build_engine
from app.main import app


def test_health_and_origin():
    with TestClient(app) as client:
        result = client.get("/api/health", headers={"Origin": "https://outside.invalid"})
        assert result.status_code == 200
        assert result.json() == {"status": "ok"}
        assert "access-control-allow-origin" not in result.headers


def test_unknown_route_and_method():
    with TestClient(app) as client:
        missing = client.get("/private")
        assert missing.status_code == 404
        assert missing.json() == {"error": "not_found"}
        assert client.post("/api/health").status_code == 405


def test_database_config(monkeypatch):
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    with pytest.raises(ValueError):
        DatabaseSettings.from_env()
    sample = "test" + "@/colon:"
    monkeypatch.setenv("POSTGRES_PASSWORD", sample)
    settings = DatabaseSettings.from_env()
    assert sample not in repr(settings)
    engine = build_engine(settings)
    try:
        assert engine.url.password == sample
        assert engine.dialect.name == "postgresql"
    finally:
        engine.dispose()

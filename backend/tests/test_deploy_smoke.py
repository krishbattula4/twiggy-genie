import pytest

import remote_mcp_smoke as smoke


@pytest.mark.parametrize("origin", [
    "https://user:private@example.com",
    "https://user@example.com",
    "https://example.com/path",
    "https://example.com?token=private",
    "http://example.com",
])
def test_remote_target_rejects_credentials_and_ambiguous_origins(origin):
    with pytest.raises(ValueError):
        smoke._validate_target(origin, False)


def test_explicit_https_and_local_targets():
    assert smoke._validate_target("https://example.com/", False) == "https://example.com"
    assert smoke._validate_target("http://127.0.0.1:8123", True) == "http://127.0.0.1:8123"


def test_verified_tls_uses_ca_bundle_and_preserves_explicit_override(monkeypatch):
    import certifi

    from app import db
    from app.config import DatabaseSettings

    monkeypatch.setenv("PGSSLMODE", "verify-full")
    monkeypatch.delenv("PGSSLROOTCERT", raising=False)
    monkeypatch.setattr(db, "create_engine", lambda *a, **kw: kw)
    options = db.build_engine(DatabaseSettings(password="test-only"))
    assert options["connect_args"] == {"connect_timeout": 15, "sslrootcert": certifi.where()}
    monkeypatch.setenv("PGSSLROOTCERT", "trusted-ca-file.crt")
    options = db.build_engine(DatabaseSettings(password="test-only"))
    assert options["connect_args"]["sslrootcert"] == "trusted-ca-file.crt"


def test_public_target_needs_separate_write_confirmation(monkeypatch, capsys):
    monkeypatch.setattr(smoke, "run_smoke", lambda *a, **kw: pytest.fail("contacted a public host"))
    with pytest.raises(SystemExit) as stopped:
        smoke.main(["--target-origin", "https://example.com"])
    assert stopped.value.code == 2
    assert "--confirm-remote-writes" in capsys.readouterr().err


def test_test_databases_are_created_only_on_this_computer(monkeypatch):
    import testing

    monkeypatch.setenv("POSTGRES_HOST", "db.example.com")
    monkeypatch.setattr(testing, "create_engine", lambda *a, **kw: pytest.fail("connected"))
    with pytest.raises(RuntimeError), testing.disposable():
        pass

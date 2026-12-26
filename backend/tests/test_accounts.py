import logging
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from argon2 import extract_parameters
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import accounts, security
from app.genie.eligibility import CF_NOTICE, CF_RECORD, cf_consent_key, cf_consented
from app.main import app
from app.models import DIETS, Address, Cart, CloudflareConsent, Profile, User
from app.security import HASHER

PREFS = {"diet": "veg", "city": "Hyderabad", "budget": 500, "allergens": ["peanut"]}
PIN = {"address_text": "Synthetic test point", "lat": 0, "lng": 0, "city": "Hyderabad"}


def credentials():
    return {"email": uuid4().hex + "@example.org", "password": secrets.token_urlsafe(24)}


def bearer(value):
    return {"Authorization": "Bearer " + value}


def signup(client):
    body = credentials()
    assert client.post("/api/auth/register", json=body | PREFS).status_code == 201
    login = client.post("/api/auth/login", json=body)
    assert login.status_code == 200
    return bearer(login.json()["token"])


def test_registration_login(client, engine, caplog):
    caplog.set_level(logging.INFO)
    creds = credentials()
    profile = creds | PREFS
    response = client.post(
        "/api/auth/register", json=profile | {"email": " " + creds["email"].upper() + " "}
    )
    assert response.status_code == 201
    assert set(response.json()) == {"id", "email", "kind"}
    assert response.json()["email"] == creds["email"]
    assert client.post("/api/auth/register", json=profile).status_code == 409
    with Session(engine) as db:
        user = db.get(User, UUID(response.json()["id"]))
        assert extract_parameters(user.password_hash).memory_cost == 32768
        assert user.password_hash.startswith("$argon2id$")
        assert HASHER.verify(user.password_hash, creds["password"])
        assert db.get(Profile, user.id).default_budget_paise == 50000
    wrong = client.post("/api/auth/login", json=creds | {"password": secrets.token_hex(24)})
    unknown = client.post("/api/auth/login", json=credentials())
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    login = client.post("/api/auth/login", json=creds)
    assert set(login.json()) == {"token"}
    value = login.json()["token"]
    auth = bearer(value)
    me = client.get("/api/auth/me", headers=auth)
    assert me.json() == response.json() and me.headers["cache-control"] == "no-store"
    for sensitive in (creds["password"], creds["email"], value, user.password_hash):
        assert sensitive not in caplog.text
    assert client.post("/api/auth/logout", headers=auth).status_code == 204
    assert client.get("/api/auth/me", headers=auth).status_code == 401


def test_database_unavailable_during_readiness_login_or_profile(client, monkeypatch, caplog):
    # A preceding live-server fixture configures Uvicorn with propagation off.
    # Capture the actual diagnostic logger regardless of suite order.
    import logging

    monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", True)
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "propagate", True)
    creds = credentials()
    assert client.post("/api/auth/register", json=creds | PREFS).status_code == 201
    marker = "synthetic database failure detail"

    def unavailable(*args, **kwargs):
        raise SQLAlchemyError(marker)

    with monkeypatch.context() as patch:
        patch.setattr(Session, "scalar", unavailable)
        assert client.get("/api/health").json() == {"status": "ok"}
        for response in (client.get("/api/ready"), client.post("/api/auth/login", json=creds)):
            assert response.status_code == 503 and response.json() == {"error": "unavailable"}

    assert client.get("/api/ready").json() == {"status": "ready"}
    issued = client.post("/api/auth/login", json=creds)
    assert issued.status_code == 200
    auth = bearer(issued.json()["token"])
    with monkeypatch.context() as patch:
        patch.setattr(Session, "get", unavailable)
        response = client.get("/api/profile", headers=auth)
        assert response.status_code == 503 and response.json() == {"error": "unavailable"}
    assert client.get("/api/profile", headers=auth).status_code == 200
    assert "stage=readiness status=503" in caplog.text
    assert "stage=login status=503" in caplog.text
    assert "stage=profile_read status=503" in caplog.text
    assert marker not in caplog.text and creds["password"] not in caplog.text
    assert creds["email"] not in caplog.text and issued.json()["token"] not in caplog.text


@pytest.mark.parametrize(
    "change",
    [
        {"email": "invalid"},
        {"email": "' OR 1=1 --"},
        {"password": "tiny"},
        {"password": "x" * 129},
        {"password": " " * 16},
        {"kind": "admin"},
        {"auth_version": 10},
        {"user_id": str(uuid4())},
    ],
)
def test_registration_rejects_invalid(client, change):
    result = client.post("/api/auth/register", json=credentials() | PREFS | change)
    assert result.status_code == 422 and result.json() == {"error": "invalid_request"}


def test_concurrent_duplicate(client):
    body = credentials() | PREFS
    with ThreadPoolExecutor(2) as threads:
        codes = list(
            threads.map(
                lambda _: client.post("/api/auth/register", json=body).status_code, range(2)
            )
        )
    assert sorted(codes) == [201, 409]


def test_bounded_session_grant(client, engine, monkeypatch):
    creds = credentials()
    result = client.post("/api/auth/register", json=creds | PREFS)
    assert result.status_code == 201
    uid = UUID(result.json()["id"])
    start = datetime.now(UTC).replace(microsecond=0)

    class Clock(datetime):
        elapsed = 0

        @classmethod
        def now(cls, tz=None):
            return (start + timedelta(seconds=cls.elapsed)).astimezone(tz)

    for module in (accounts, security, jwt.api_jwt):
        monkeypatch.setattr(module, "datetime", Clock)

    def login():
        return client.post(
            "/api/auth/login", json=creds, headers={"X-Session-Continuity": "1"}
        ).json()

    def renew(grant):
        return client.post("/api/auth/renew", headers={"Authorization": "Session " + grant})

    def read(access):
        return client.get("/api/auth/me", headers=bearer(access))

    def claims(access):
        return jwt.decode(
            access, app.state.secret, algorithms=["HS256"], audience=security.AUDIENCE
        )

    first = login()
    original = claims(first["token"])
    assert original["exp"] - original["iat"] == 900
    assert read(first["renewal"]).status_code == 401
    assert renew(first["token"]).status_code == 401
    assert client.post("/api/auth/renew", headers=bearer(first["token"])).status_code == 401
    evaluation = client.post("/api/eval/token", json=PREFS).json()
    assert set(evaluation) == {"token"}
    assert renew(evaluation["token"]).status_code == 401
    with Session(engine) as db:
        db.add(CloudflareConsent(
            user_id=uid, token_id=UUID(original["jti"]), auth_version=original["ver"],
            notice=CF_RECORD, accepted_at=start, expires_at=start + timedelta(minutes=15),
        ))
        db.commit()
        assert cf_consented(db, uid, UUID(original["jti"]), start)
        rotated = renew(first["renewal"]).json()
        new_id = UUID(claims(rotated["token"])["jti"])
        assert not cf_consented(db, uid, new_id, start)

    Clock.elapsed = 900
    assert read(first["token"]).status_code == 401
    assert renew(first["renewal"]).status_code == 401
    renewed = renew(rotated["renewal"])
    assert renewed.status_code == 200 and renewed.headers["cache-control"] == "no-store"
    assert set(renewed.json()) == {"token", "expires_in", "renewal"}
    assert read(renewed.json()["token"]).json()["id"] == str(uid)
    assert renewed.json()["expires_in"] == 900
    Clock.elapsed = security.SESSION_SECONDS - 31
    final = renew(renewed.json()["renewal"]).json()
    assert final["expires_in"] == 31
    assert claims(final["token"])["exp"] == original["iat"] + security.SESSION_SECONDS
    Clock.elapsed = security.SESSION_SECONDS
    assert read(final["token"]).status_code == 401
    assert renew(final["renewal"]).status_code == 401


def test_session_isolation_and_logout(client, engine):
    def customer():
        creds = credentials()
        assert client.post("/api/auth/register", json=creds | PREFS).status_code == 201
        return client.post(
            "/api/auth/login", json=creds, headers={"X-Session-Continuity": "1"}
        ).json()

    def renew(login):
        return client.post(
            "/api/auth/renew", headers={"Authorization": "Session " + login["renewal"]}
        )

    alice, bob = customer(), customer()
    with ThreadPoolExecutor(2) as threads:
        responses = list(threads.map(renew, [alice, alice]))
    assert sorted(r.status_code for r in responses) == [200, 401]
    winner = next(r.json() for r in responses if r.status_code == 200)
    assert winner["renewal"] != alice["renewal"]
    assert renew(alice).status_code == 401
    # The winning grant is usable once, even after the losing request.
    latest = renew(winner).json()
    active = latest["token"]
    assert client.post("/api/auth/logout", headers=bearer(active)).status_code == 204
    assert renew(alice).status_code == 401
    assert renew(latest).status_code == 401
    for access in (active, alice["token"], winner["token"]):
        assert client.get("/api/profile", headers=bearer(access)).status_code == 401
    bob_session = renew(bob).json()
    other = bob_session["token"]
    me = client.get("/api/auth/me", headers=bearer(other)).json()
    assert me == client.get("/api/auth/me", headers=bearer(bob["token"])).json()
    with engine.begin() as db:
        db.execute(update(User).where(User.id == UUID(me["id"])).values(disabled=True))
    assert renew(bob_session).status_code == 401


def test_token_validation(client, engine):
    auth = signup(client)
    key = app.state.secret
    raw = auth["Authorization"].split()[1]
    claims = jwt.decode(raw, key, algorithms=["HS256"], audience="twiggy-api")
    now = int(time.time())
    assert claims["exp"] - claims["iat"] == 900
    invalid = [
        "bad",
        raw[:-8] + "aaaaaaaa",
        jwt.encode(claims, secrets.token_bytes(48)),
        jwt.encode(claims, key, algorithm="HS384"),
    ]
    for override in (
        {"iat": now - 1000, "exp": now - 1},
        {"iat": now + 300},
        {"type": "refresh"},
        {"iss": "other"},
        {"aud": "other"},
        {"scope": "evaluation"},
        {"ver": False},
        {"sub": str(uuid4())},
        {"sub": "invalid"},
        {"iat": []},
        {"exp": None},
    ):
        invalid.append(jwt.encode(claims | override, key, algorithm="HS256"))
    assert client.get("/api/auth/me").status_code == 401
    for item in invalid:
        assert client.get("/api/auth/me", headers=bearer(item)).status_code == 401
    with engine.begin() as c:
        c.execute(update(User).where(User.id == UUID(claims["sub"])).values(disabled=True))
    assert client.get("/api/auth/me", headers=auth).status_code == 401


def test_profiles(client):
    first, second = signup(client), signup(client)
    url = "/api/profile"
    other = client.get(url, headers=second).json()
    data = client.get(url, headers=first).json()
    assert data["user_id"] != other["user_id"]
    for diet in DIETS:
        body = PREFS | {
            "diet": diet,
            "version": data["version"],
            "budget": None,
            "allergens": [" Peanuts ", "milk", "Fish", "tree nuts"],
        }
        result = client.put(url, headers=first, json=body)
        assert result.status_code == 200
        data = result.json()
        assert data["known_allergens"] == ["dairy", "peanut", "tree_nut"]
        assert data["unknown_allergens"] == ["Fish"]
        assert data["budget"] is None and data["version"] == body["version"] + 1
        assert client.put(url, headers=first, json=body).status_code == 409
    assert (
        client.put(url, headers=first, json=body | {"user_id": other["user_id"]}).status_code == 422
    )
    assert client.get(url, headers=second).json() == other


def test_address_isolation(client, engine):
    a, b = signup(client), signup(client)
    path = "/api/addresses"
    one = client.post(path, json=PIN, headers=a).json()
    assert one["is_default"] and not one["coordinates_verified"]
    url = path + "/" + one["id"]
    assert client.get(path, headers=b).json() == []
    for method, suffix, body in [
        ("GET", "", None),
        ("PUT", "", PIN | {"revision": 1}),
        ("DELETE", "", None),
        ("PUT", "/default", None),
    ]:
        assert client.request(method, url + suffix, json=body, headers=b).status_code == 404
    for change in (
        {"lat": 91},
        {"lng": -181},
        {"lat": True},
        {"city": "Delhi"},
        {"source": "simulated"},
        {"user_id": str(uuid4())},
    ):
        assert client.post(path, json=PIN | change, headers=a).status_code == 422
    untrusted = "Test point ' with punctuation --"
    edited = PIN | {"revision": 1, "address_text": untrusted}
    assert client.put(url, json=edited, headers=a).json()["revision"] == 2
    assert client.put(url, json=edited, headers=a).status_code == 409
    assert client.get(url, headers=a).json()["address_text"] == untrusted
    two = client.post(path, json=PIN, headers=a).json()
    assert not two["is_default"]
    assert client.put(path + "/" + two["id"] + "/default", headers=a).json()["is_default"]
    assert client.get(url, headers=a).json()["revision"] == 3
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.execute(update(Address).where(Address.id == UUID(one["id"])).values(is_default=True))
    assert client.delete(url, headers=a).status_code == 204
    assert client.get(url, headers=a).status_code == 404
    assert (
        client.put(
            "/api/profile", headers=a, json=PREFS | {"city": "Pune", "version": 1}
        ).status_code
        == 200
    )
    assert not client.get(path, headers=a).json()[0]["is_default"]


def test_regular_simulated_city_destination_and_atomic_default_selection(client):
    owner, other = signup(client), signup(client)
    path = "/api/addresses"
    manual = client.post(path, headers=owner, json=PIN).json()
    simulated = client.post(path + "/simulated", headers=owner).json()
    assert simulated["source"] == "simulated" and simulated["is_default"]
    assert simulated["lat"] is None and simulated["lng"] is None
    assert client.post(path + "/simulated", headers=owner).json()["id"] == simulated["id"]
    assert client.get(path + "/" + manual["id"], headers=owner).json()["is_default"] is False
    assert client.get(path + "/" + simulated["id"], headers=other).status_code == 404
    new = client.post(path, headers=owner, json=PIN | {"make_default": True}).json()
    assert new["is_default"] and new["source"] == "user"
    # Saving a name again moves that address. It never adds a second one.
    assert new["id"] == manual["id"]
    rows = client.get(path, headers=owner).json()
    assert len(rows) == 2 and sum(row["is_default"] for row in rows) == 1
    moved = client.post(path, headers=owner, json=PIN | {
        "address_text": PIN["address_text"].upper(), "lat": 1.5
    }).json()
    assert moved["id"] == manual["id"] and moved["is_default"] and float(moved["lat"]) == 1.5
    other_name = client.post(path, headers=owner, json=PIN | {"address_text": "Office"}).json()
    assert other_name["id"] != manual["id"] and not other_name["is_default"]
    assert client.post(path + "/check", headers=other, json=PIN).status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"diet": "egg"},
        {"city": "unknown"},
        {"budget": -5},
        {"budget": True},
        {"budget": 1.2},
        {"budget": "500"},
        {"budget": 0},
        {"budget": 100001},
        {"allergens": None},
        {"allergens": [" "]},
        {"allergens": ["x" * 65]},
        {"allergens": [5]},
        {"admin": True},
        {"city": "x' OR 1=1 --"},
    ],
)
def test_bad_preferences(client, change):
    assert client.post("/api/eval/token", json=PREFS | change).status_code == 422
    auth = signup(client)
    assert (
        client.put("/api/profile", headers=auth, json=PREFS | change | {"version": 1}).status_code
        == 422
    )


def test_fresh_evaluation_principals(client, engine):
    def issue(_):
        result = client.post("/api/eval/token", json=PREFS)
        assert result.status_code == 200 and set(result.json()) == {"token"}
        return bearer(result.json()["token"])

    with ThreadPoolExecutor(6) as threads:
        auths = list(threads.map(issue, range(8)))
    ids = set()
    for auth in auths:
        me = client.get("/api/auth/me", headers=auth).json()
        assert me["kind"] == "evaluation" and me["email"] is None
        ids.add(UUID(me["id"]))
        profile = client.get("/api/profile", headers=auth).json()
        assert all(profile[k] == v for k, v in PREFS.items()) and profile["user_id"] == me["id"]
        (destination,) = client.get("/api/addresses", headers=auth).json()
        assert destination["source"] == "simulated" and destination["is_default"]
        assert all(destination[k] is None for k in ("address_text", "lat", "lng"))
        assert (
            client.put("/api/profile", headers=auth, json=PREFS | {"version": 1}).status_code == 403
        )
        assert client.post("/api/addresses", headers=auth, json=PIN).status_code == 403
    assert len(ids) == 8
    assert client.get("/api/addresses/" + destination["id"], headers=auths[0]).status_code == 404
    with Session(engine) as db:
        carts = db.scalars(select(Cart).where(Cart.user_id.in_(ids))).all()
        assert len(carts) == len({c.destination_id for c in carts}) == 8
        assert all(c.restaurant_id is None and c.state == "active" for c in carts)
        with pytest.raises(IntegrityError):
            carts[0].destination_id = carts[1].destination_id
            db.flush()
        db.rollback()
    raw = auths[0]["Authorization"].split()[1]
    claims = jwt.decode(raw, app.state.secret, algorithms=["HS256"], audience="twiggy-api")
    assert claims["exp"] - claims["iat"] == 3600
    with Session(engine) as db:
        for auth in auths:
            data = jwt.decode(
                auth["Authorization"].split()[1],
                app.state.secret,
                algorithms=["HS256"],
                audience="twiggy-api",
            )
            account = db.get(User, UUID(data["sub"]))
            assert account.expires_at.timestamp() == data["exp"] == data["iat"] + 3600
    with engine.begin() as c:
        c.execute(update(User).where(User.id == UUID(claims["sub"])).values(expires_at=func.now()))
    assert client.get("/api/auth/me", headers=auths[0]).status_code == 401


def test_failed_provision_is_atomic(client, engine):
    tables = (User, Profile, Address, Cart)

    def counts(c):
        return [c.scalar(select(func.count()).select_from(t)) for t in tables]

    with engine.begin() as c:
        before = counts(c)
        c.execute(text("ALTER TABLE carts ADD CONSTRAINT test_reject CHECK (false) NOT VALID"))
    try:
        assert client.post("/api/eval/token", json=PREFS).status_code == 503
    finally:
        with engine.begin() as c:
            c.execute(text("ALTER TABLE carts DROP CONSTRAINT test_reject"))
            assert counts(c) == before


def test_malformed_rate_limit_and_missing_auth(client):
    for url in ("/api/addresses", "/api/profile", "/api/auth/me"):
        assert client.get(url).status_code == 401
    url = "/api/eval/token"
    assert client.post(url, content=b"x" * 17000).status_code == 413
    for _ in range(12):
        assert client.post("/api/auth/register", content=b"{").status_code == 422
    assert client.post("/api/auth/register", json={}).status_code == 429
    assert client.post(url, json=PREFS).status_code == 200


def test_invalid_settings(engine, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(ValueError), TestClient(app):
        pytest.fail("invalid signing key accepted")


def test_a_repeated_email_never_changes_the_existing_account(client, engine):
    creds = credentials()
    created = client.post(
        "/api/auth/register", json=creds | PREFS | {"allergens": ["peanut"], "budget": 700}
    )
    assert created.status_code == 201
    login = client.post("/api/auth/login", json=creds)
    auth = bearer(login.json()["token"])
    address = client.post("/api/addresses/simulated", headers=auth).json()
    profile = client.get("/api/profile", headers=auth).json()

    def stored():
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT u.*, p.version FROM users u JOIN user_profiles p ON p.user_id = u.id "
                "WHERE u.normalized_email = :email"
            ), {"email": creds["email"]}).mappings().all()
            return [dict(r) for r in rows], [
                conn.scalar(text(f"SELECT count(*) FROM {table}"))
                for table in ("users", "user_profiles", "profile_allergens")
            ]

    before = stored()
    assert len(before[0]) == 1
    name, domain = creds["email"].split("@")
    others = [
        {"email": email, "password": credentials()["password"], **PREFS, "allergens": ["soy"]}
        for email in (creds["email"], creds["email"].upper(), f"  {name.title()}@{domain.upper()} ")
    ]
    with ThreadPoolExecutor(3) as threads:
        refused = list(threads.map(lambda b: client.post("/api/auth/register", json=b), others))
    for response in refused:
        assert response.status_code == 409 and response.json() == {"error": "conflict"}
    assert stored() == before
    assert client.get("/api/profile", headers=auth).json() == profile
    assert client.get("/api/addresses", headers=auth).json() == [address]
    assert client.post("/api/auth/login", json=creds).status_code == 200
    for other in others:
        body = {"email": other["email"], "password": other["password"]}
        assert client.post("/api/auth/login", json=body).status_code == 401


def test_concurrent_registration_with_different_case_creates_one_account(client, engine):
    creds = credentials()
    name, domain = creds["email"].split("@")
    exact = creds["email"]
    emails = [exact, exact.upper(), f"{name.upper()}@{domain}", f" {exact} "]
    bodies = [{"email": e, "password": credentials()["password"], **PREFS} for e in emails]
    with ThreadPoolExecutor(4) as threads:
        codes = list(threads.map(
            lambda b: client.post("/api/auth/register", json=b).status_code, bodies
        ))
    assert sorted(codes) == [201, 409, 409, 409]
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT count(*) FROM users WHERE lower(normalized_email) = :email"),
            {"email": creds["email"]},
        ) == 1
    # Exactly the winner's password works, for any spelling of the address.
    logins = [
        client.post("/api/auth/login", json={"email": exact.upper(), "password": b["password"]})
        for b in bodies
    ]
    assert [r.status_code for r in logins] == [200 if c == 201 else 401 for c in codes]


def test_ai_consent_follows_one_login_and_nothing_else(client, engine, configure):
    """Consent survives renewal. It ends at withdrawal, expiry and logout, and never spreads."""
    from app.genie.cloudflare import WorkersAI

    configure(engine)
    client.app.state.provider = WorkersAI(engine)
    creds, path = credentials(), "/api/genie/cloudflare-consent"
    assert client.post("/api/auth/register", json=creds | PREFS).status_code == 201

    def login():
        return client.post(
            "/api/auth/login", json=creds, headers={"X-Session-Continuity": "1"}
        ).json()

    def renew(session):
        return client.post(
            "/api/auth/renew", headers={"Authorization": "Session " + session["renewal"]}
        )

    def state(session):
        return client.get("/api/genie", headers=bearer(session["token"])).json()

    def claims(session):
        return jwt.decode(
            session["token"], app.state.secret, algorithms=["HS256"], audience=security.AUDIENCE
        )

    def accept(session):
        body = {"notice": CF_NOTICE, "accepted": True}
        return client.put(path, headers=bearer(session["token"]), json=body).status_code

    laptop, phone = login(), login()
    # The login is named by the server. The secret part is new at every renewal.
    assert claims(laptop)["sid"] != claims(phone)["sid"]
    assert not state(laptop)["ai"] and not state(phone)["ai"]  # Never on by default.
    assert accept(laptop) == 200
    assert state(laptop)["ai"] and not state(phone)["ai"]
    renewed = renew(laptop).json()
    assert claims(renewed)["sid"] == claims(laptop)["sid"]
    assert claims(renewed)["jti"] != claims(laptop)["jti"]
    first, second = (urlsafe_b64decode(s["renewal"]) for s in (laptop, renewed))
    assert first[:16] == second[:16] and first[16:] != second[16:] and len(second) == 48
    assert state(renewed)["ai"] and state(renewed)["ai_status"] == "ready"
    # A replayed or altered credential is refused, so nobody can adopt another login's name.
    assert renew(laptop).status_code == 401
    forged = urlsafe_b64encode(second[:16] + bytes(32)).decode()
    assert renew({"renewal": forged}).status_code == 401
    forged = urlsafe_b64encode(first[:16] + urlsafe_b64decode(phone["renewal"])[16:]).decode()
    assert renew({"renewal": forged}).status_code == 401
    # At most one hour, whatever the login does. The database enforces the same limit.
    with Session(engine) as db:
        row = db.scalar(select(CloudflareConsent).where(
            CloudflareConsent.token_id == cf_consent_key(UUID(claims(laptop)["sid"]))
        ))
        assert row.expires_at - row.accepted_at == timedelta(hours=1)
        late = row.expires_at + timedelta(seconds=1)
        assert not cf_consented(db, row.user_id, row.token_id, late)
        db.execute(update(CloudflareConsent).values(
            accepted_at=row.accepted_at - timedelta(hours=1),
            expires_at=row.expires_at - timedelta(hours=1),
        ))
        db.commit()
    assert not state(renewed)["ai"] and not state(renew(renewed).json())["ai"]
    # Withdrawal covers the whole login, including a token issued before a renewal.
    tablet = login()
    assert accept(tablet) == 200
    later = renew(tablet).json()
    assert state(tablet)["ai"] and state(later)["ai"]
    assert client.delete(path, headers=bearer(later["token"])).status_code == 200
    assert not state(tablet)["ai"] and not state(later)["ai"]
    # Logout ends every login. A new one starts without consent.
    assert accept(later) == 200
    assert client.post("/api/auth/logout", headers=bearer(later["token"])).status_code == 204
    assert renew(later).status_code == 401
    assert not state(login())["ai"]


def test_evaluation_tokens_are_unchanged(client):
    issued = client.post("/api/eval/token", json=PREFS)
    assert list(issued.json()) == ["token"]
    claims = jwt.decode(
        issued.json()["token"], app.state.secret, algorithms=["HS256"], audience=security.AUDIENCE
    )
    assert set(claims) == {"sub", "iss", "aud", "iat", "exp", "jti", "type", "scope", "ver"}
    assert claims["exp"] - claims["iat"] == 3600 and claims["scope"] == "evaluation"

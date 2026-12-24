"""Test-only signer. No runtime service issues or exposes approval assertions."""

import os
import secrets
from datetime import UTC, datetime
from uuid import UUID

import jwt
from sqlalchemy.orm import Session

from app.commerce.checkout import approve
from app.commerce.context import digest, transaction
from app.commerce.contracts import Conflict
from app.models import Confirmation, User

PREFS = {"city": "Pune", "diet": "nonveg", "allergens": []}


class Customer:
    def __init__(self, client, engine, *, regular=False, continuity=False, **values):
        self.client = client
        self.engine = engine
        body = PREFS | values
        if regular:
            login = {
                "email": secrets.token_hex(10) + "@example.org",
                "password": secrets.token_urlsafe(32),
            }
            assert client.post("/api/auth/register", json=body | login).status_code == 201
            options = {"X-Session-Continuity": "1"} if continuity else {}
            result = client.post("/api/auth/login", json=login, headers=options)
            if continuity:
                self.renewal = result.json()["renewal"]
        else:
            result = client.post("/api/eval/token", json=body)
        assert result.status_code == 200
        self.headers = {"Authorization": "Bearer " + result.json()["token"]}
        self.uid = UUID(self.request("GET", "/auth/me").json()["id"])

    def request(self, method, path, **kwargs):
        return self.client.request(method, "/api" + path, headers=self.headers, **kwargs)

    def add(self, dish="D9001", quantity=1, **kwargs):
        return self.request(
            "POST", "/cart/items", json={"dish_id": dish, "quantity": quantity, **kwargs}
        )

    def preview(self, **kwargs):
        return self.request("POST", "/orders/preview", json=kwargs)

    def call(self, fn, *args, at=None, **kwargs):
        with Session(self.engine, expire_on_commit=False) as db:
            user = db.get(User, self.uid)
            options = {} if at is None else {"clock": lambda: at}
            try:
                with transaction(db, user, **options) as ctx:
                    return fn(ctx, *args, **kwargs)
            except Conflict as exc:
                return exc.code

    def assertion(self, code, **override):
        with Session(self.engine) as db:
            row = db.get(Confirmation, code)
            claims = {
                "iss": "twiggy-consent",
                "aud": "order-approval",
                "sub": str(self.uid),
                "jti": row.challenge,
                "confirmation_id": code,
                "snapshot": digest(row.snapshot),
                "stage": 2 if row.state == "first" else 1,
                "iat": int(datetime.now(UTC).timestamp()),
                "exp": int(row.expires_at.timestamp()),
            }
        return jwt.encode(
            claims | override, bytes.fromhex(os.environ["COMMERCE_APPROVAL_KEY"]), algorithm="HS256"
        )

    def consent(self, code):
        return self.call(approve, code, self.assertion(code))

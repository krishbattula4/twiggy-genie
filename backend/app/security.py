import re
import secrets
import time
from collections import OrderedDict
from datetime import UTC, datetime
from threading import BoundedSemaphore, Lock
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .models import User

ISSUER = "twiggy"
AUDIENCE = "twiggy-api"
LIFETIME = {"regular": 900, "evaluation": 3600}
# Fixed at password login. A renewal cannot extend the original session.
SESSION_SECONDS = 2 * 60 * 60
HASHER = PasswordHasher(type=Type.ID, memory_cost=32768, time_cost=2, parallelism=1)
DUMMY = HASHER.hash(secrets.token_urlsafe(32))
HASH_SLOTS = BoundedSemaphore(2)


class Limiter:
    """Bounded process-local fixed windows. Use the direct peer only."""

    def __init__(self):
        self.windows = OrderedDict()
        self.lock = Lock()

    def allow(self, key, limit):
        now = time.monotonic()
        with self.lock:
            start, count = self.windows.pop(key, (now, 0))
            if now - start >= 60:
                start, count = now, 0
            self.windows[key] = start, count + 1
            if len(self.windows) > 4096:
                self.windows.popitem(last=False)
            return count < limit


def session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(session, scope="function")]


def unauthorized():
    return HTTPException(401, headers={"WWW-Authenticate": "Bearer"})


def verify_password(digest: str | None, password: str) -> bool:
    try:
        with HASH_SLOTS:
            HASHER.verify(digest or DUMMY, password)
    except VerificationError:
        return False
    return digest is not None


def token(
    user: User, secret: bytes, issued_at: datetime, *, session_end: int | None = None,
    login: UUID | None = None,
) -> str:
    """`login` names the password login this token belongs to. It grants nothing by itself."""
    now = int(issued_at.timestamp())
    end = now + LIFETIME[user.kind]
    if session_end is not None:
        end = min(end, session_end)
        if end <= now:
            raise unauthorized()
    return jwt.encode(
        {
            "sub": str(user.id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": end,
            "jti": str(uuid4()),
            "type": "access",
            "scope": user.kind,
            "ver": user.auth_version,
            **({"sid": str(login)} if login else {}),
        },
        secret,
        algorithm="HS256",
    )


def principal(request: Request, db: DB) -> User:
    headers = request.headers.getlist("authorization")
    if len(headers) != 1 or len(headers[0]) > 2048 or headers[0][:7].lower() != "bearer ":
        raise unauthorized()
    raw = headers[0][7:]
    if not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", raw, re.ASCII):
        raise unauthorized()
    try:
        claims = jwt.decode(
            raw,
            request.app.state.secret,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={
                "strict_aud": True,
                "require": ["sub", "iss", "aud", "iat", "exp", "type", "ver", "scope", "jti"],
            },
        )
        if claims["type"] != "access" or any(
            type(claims[k]) is not int for k in ("iat", "exp", "ver")
        ):
            raise unauthorized()
        uid = UUID(claims["sub"])
        token_id = UUID(claims["jti"])
        # Signed by us, so a customer cannot claim another login's identity.
        login_id = UUID(claims["sid"]) if "sid" in claims else token_id
    except (jwt.InvalidTokenError, TypeError, ValueError, AttributeError, OverflowError):
        raise unauthorized() from None
    user = db.get(User, uid)
    if (
        user is None
        or user.disabled
        or user.auth_version != claims["ver"]
        or user.kind != claims["scope"]
        or claims["exp"] - claims["iat"] > LIFETIME[user.kind]
        or (user.expires_at and user.expires_at <= datetime.now(UTC))
    ):
        raise unauthorized()
    request.state.token_id = token_id
    request.state.login_id = login_id
    request.state.token_expiry = datetime.fromtimestamp(claims["exp"], UTC)
    return user


Owner = Annotated[User, Depends(principal)]


def regular(owner: Owner):
    if owner.kind != "regular":
        raise HTTPException(403)
    return owner


Member = Annotated[User, Depends(regular)]

import hashlib
import re
import secrets
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .allergens import label, vocabulary
from .commerce.context import city_points
from .commerce.contracts import Conflict
from .commerce.policy import within_catalog_coverage
from .inputs import (
    AddressCreate,
    AddressEdit,
    Credentials,
    Preferences,
    ProfileEdit,
    Registration,
    Spot,
)
from .models import CITIES, Address, Cart, Profile, ProfileAllergen, SessionGrant, User
from .security import (
    DB,
    HASH_SLOTS,
    HASHER,
    LIFETIME,
    SESSION_SECONDS,
    Member,
    Owner,
    token,
    unauthorized,
    verify_password,
)

router = APIRouter(prefix="/api")


def identity(user: User):
    return {"id": user.id, "kind": user.kind, "email": user.normalized_email}


def save_preferences(db: Session, profile: Profile, values: Preferences):
    profile.city, profile.diet = values.city, values.diet
    profile.default_budget_paise = None if values.budget is None else values.budget * 100
    db.add(profile)
    db.flush()
    db.execute(delete(ProfileAllergen).where(ProfileAllergen.user_id == profile.user_id))
    db.add_all(
        ProfileAllergen(user_id=profile.user_id, original_term=term, token=label(term))
        for term in values.allergens
    )


def serialize_profile(db: Session, profile: Profile):
    terms = db.scalars(
        select(ProfileAllergen)
        .where(ProfileAllergen.user_id == profile.user_id)
        .order_by(ProfileAllergen.original_term)
    ).all()
    known = {term.original_term: term.token or label(term.original_term) for term in terms}
    amount = profile.default_budget_paise
    return {
        "user_id": profile.user_id,
        "version": profile.version,
        "city": profile.city,
        "diet": profile.diet,
        "budget": amount // 100 if amount is not None else None,
        "allergens": [t.original_term for t in terms],
        "known_allergens": sorted({token for token in known.values() if token}),
        "unknown_allergens": [term for term, token in known.items() if not token],
    }


def provision(db: Session, user: User, values: Preferences):
    save_preferences(db, Profile(user_id=user.id), values)
    destination = None
    if user.kind == "evaluation":
        address = Address(user_id=user.id, city=values.city, source="simulated", is_default=True)
        db.add(address)
        db.flush()
        destination = address.id
    db.add(Cart(user_id=user.id, destination_id=destination))
    db.flush()


@router.get("/allergens")
def allergens():
    """Public reference data for the profile form. It never receives what a customer typed."""
    return vocabulary()


@router.post("/auth/register", status_code=201)
def register(payload: Registration, db: DB):
    with HASH_SLOTS:
        digest = HASHER.hash(payload.password.get_secret_value())
    with db.begin():
        # A duplicate must not generate a PostgreSQL error containing the email.
        user = db.scalar(
            insert(User)
            .values(kind="regular", normalized_email=payload.email, password_hash=digest)
            .on_conflict_do_nothing(index_elements=[User.normalized_email])
            .returning(User)
        )
        if user is None:
            raise HTTPException(409)
        provision(db, user, payload)
    return identity(user)


@router.post("/auth/login")
def login(payload: Credentials, request: Request, db: DB):
    user = db.scalar(select(User).where(User.normalized_email == payload.email))
    db.commit()  # Release the connection during the expensive password operation.
    if not verify_password(
        user.password_hash if user else None, payload.password.get_secret_value()
    ):
        raise unauthorized()
    if not user or user.disabled:
        raise unauthorized()
    secret = request.app.state.secret
    if user.kind != "regular" or request.headers.getlist("x-session-continuity") != ["1"]:
        return {"token": token(user, secret, datetime.now(UTC))}

    # Serialize with logout after password verification, never during hashing.
    version = user.auth_version
    db.refresh(user, with_for_update=True)
    if user.disabled or user.auth_version != version or user.kind != "regular":
        raise unauthorized()
    now = datetime.now(UTC).replace(microsecond=0)
    db.execute(delete(SessionGrant).where(
        SessionGrant.user_id == user.id, SessionGrant.expires_at <= now,
    ))
    login_id = uuid4()
    renewal = _renewal(login_id)
    db.add(SessionGrant(
        user_id=user.id, auth_version=version, digest=_digest(renewal),
        expires_at=now + timedelta(seconds=SESSION_SECONDS),
    ))
    result = {
        "token": token(user, secret, now, login=login_id),
        "renewal": renewal,
        "expires_in": LIFETIME[user.kind],
    }
    db.commit()
    return result


def _digest(grant: str) -> bytes:
    return hashlib.sha256(grant.encode("ascii")).digest()


def _renewal(login: UUID) -> str:
    """16 bytes naming the login, then 256 random bits that change at every renewal."""
    return urlsafe_b64encode(login.bytes + secrets.token_bytes(32)).decode("ascii")


def _login(grant: str) -> UUID:
    """Read only after the whole credential matched its stored digest."""
    return UUID(bytes=urlsafe_b64decode(grant)[:16])


@router.post("/auth/renew")
def renew(request: Request, db: DB):
    headers = request.headers.getlist("authorization")
    if len(headers) != 1 or not re.fullmatch(r"Session [A-Za-z0-9_-]{64}", headers[0], re.I | re.A):
        raise unauthorized()
    previous = _digest(headers[0][8:])
    # Lock the owner first, as logout does. A concurrent worker must still
    # match the old digest in the UPDATE after the winning transaction commits.
    user = db.scalar(
        select(User).join(SessionGrant).where(SessionGrant.digest == previous)
        .with_for_update(of=User)
    )
    if user is None or user.disabled or user.kind != "regular":
        raise unauthorized()
    now = datetime.now(UTC)
    if user.expires_at and user.expires_at <= now:
        raise unauthorized()
    login_id = _login(headers[0][8:])
    replacement = _renewal(login_id)
    deadline = db.scalar(
        update(SessionGrant)
        .where(
            SessionGrant.user_id == user.id,
            SessionGrant.digest == previous,
            SessionGrant.auth_version == user.auth_version,
            SessionGrant.expires_at > now,
        )
        .values(digest=_digest(replacement))
        .returning(SessionGrant.expires_at)
    )
    if deadline is None:
        raise unauthorized()
    # Still the same login, so its own unexpired consent applies. Keep the original hard stop.
    end = int(deadline.timestamp())
    access = token(user, request.app.state.secret, now, session_end=end, login=login_id)
    seconds = min(LIFETIME[user.kind], end - int(now.timestamp()))
    db.commit()
    return {"token": access, "renewal": replacement, "expires_in": seconds}


@router.get("/auth/me")
def me(owner: Owner):
    return identity(owner)


@router.post("/auth/logout", status_code=204)
def logout(owner: Owner, db: DB):
    db.execute(update(User).where(User.id == owner.id).values(auth_version=User.auth_version + 1))
    db.execute(delete(SessionGrant).where(SessionGrant.user_id == owner.id))
    db.commit()
    return Response(status_code=204)


@router.post("/eval/token")
def evaluate(payload: Preferences, request: Request, db: DB):
    with db.begin():
        issued_at = datetime.now(UTC).replace(microsecond=0)
        user = User(
            kind="evaluation",
            expires_at=issued_at + timedelta(seconds=LIFETIME["evaluation"]),
        )
        db.add(user)
        db.flush()
        provision(db, user, payload)
        issued = token(user, request.app.state.secret, issued_at)
    return {"token": issued}


def locked_profile(db: Session, owner: User):
    return db.get(Profile, owner.id, with_for_update=True)


@router.get("/profile")
def profile(owner: Owner, db: DB):
    # Keep revision and exclusions consistent across the two reads.
    return serialize_profile(db, db.get(Profile, owner.id, with_for_update={"read": True}))


@router.put("/profile")
def edit_profile(payload: ProfileEdit, owner: Member, db: DB):
    row = locked_profile(db, owner)
    if row.version != payload.version:
        raise HTTPException(409)
    if row.city != payload.city:
        clear_default(db, owner)
    row.version += 1
    save_preferences(db, row, payload)
    result = serialize_profile(db, row)
    db.commit()
    return result


def reachable(db: Session, city: str, lat, lng):
    """Whether the city's restaurants deliver to this point, by the same rule checkout uses."""
    return within_catalog_coverage(city_points(db, city), (lat, lng))


def require_reachable(db: Session, values):
    """Say so while the address is being set up, not later at checkout."""
    points = city_points(db, values.city)
    if points and not within_catalog_coverage(points, (values.lat, values.lng)):
        raise Conflict("outside_delivery_area")


def address_info(db: Session, row: Address):
    return {
        "id": row.id,
        "revision": row.revision,
        "city": row.city,
        "source": row.source,
        "address_text": row.address_text,
        "lat": row.lat,
        "lng": row.lng,
        "is_default": row.is_default,
        "coordinates_verified": False,
        # False marks an address saved before coverage was checked during setup.
        "deliverable": row.source == "simulated" or reachable(db, row.city, row.lat, row.lng),
    }


def owned(owner: User):
    return select(Address).where(Address.user_id == owner.id, Address.active)


def find(db: Session, owner: User, address_id: UUID):
    row = db.scalar(owned(owner).where(Address.id == address_id))
    if not row:
        raise HTTPException(404)
    return row


def clear_default(db: Session, owner: User):
    db.execute(
        update(Address)
        .where(Address.user_id == owner.id, Address.is_default)
        .values(is_default=False, revision=Address.revision + 1)
    )


@router.get("/addresses")
def addresses(owner: Owner, db: DB):
    return [address_info(db, row) for row in db.scalars(owned(owner).order_by(Address.created_at))]


@router.get("/addresses/{address_id}")
def address(address_id: UUID, owner: Owner, db: DB):
    return address_info(db, find(db, owner, address_id))


@router.post("/addresses/check")
def check_spot(payload: Spot, owner: Member, db: DB):
    """Answer "do you deliver here?" before anything is saved. The point itself is not kept."""
    if reachable(db, payload.city, payload.lat, payload.lng):
        return {"deliverable": True, "city": payload.city}
    others = (name for name in CITIES if name != payload.city)
    city = next((c for c in others if reachable(db, c, payload.lat, payload.lng)), None)
    return {"deliverable": False, "city": city}


@router.post("/addresses", status_code=201)
def create_address(payload: AddressCreate, owner: Member, db: DB):
    profile = locked_profile(db, owner)
    if payload.city != profile.city:
        raise HTTPException(422)
    require_reachable(db, payload)
    current = db.scalar(owned(owner).where(Address.is_default))
    default = payload.make_default or current is None
    # Saving "Home" again moves Home. It never leaves two addresses with one name.
    name = payload.address_text.casefold()
    row = next((
        a for a in db.scalars(owned(owner).where(
            Address.city == payload.city, Address.source == "user",
        ).order_by(Address.created_at)) if a.address_text.casefold() == name
    ), None)
    if default and current and current is not row:
        clear_default(db, owner)
    if row is None:
        row = Address(
            **payload.model_dump(exclude={"make_default"}), user_id=owner.id, source="user",
            is_default=default,
        )
        db.add(row)
    else:
        row.address_text, row.lat, row.lng = payload.address_text, payload.lat, payload.lng
        row.is_default = default or row.is_default
        row.revision += 1
    db.commit()
    return address_info(db, row)


@router.post("/addresses/simulated", status_code=201)
def simulated_address(owner: Member, db: DB):
    """Select an explicit city simulation, using the same owned destination rules."""
    profile = locked_profile(db, owner)
    row = db.scalar(
        owned(owner).where(Address.city == profile.city, Address.source == "simulated")
        .order_by(Address.created_at).limit(1)
    )
    if row is None:
        clear_default(db, owner)
        row = Address(user_id=owner.id, city=profile.city, source="simulated", is_default=True)
        db.add(row)
    elif not row.is_default:
        clear_default(db, owner)
        row.is_default = True
        row.revision += 1
    db.commit()
    return address_info(db, row)


@router.put("/addresses/{address_id}")
def edit_address(address_id: UUID, payload: AddressEdit, owner: Member, db: DB):
    profile = locked_profile(db, owner)
    row = find(db, owner, address_id)
    if row.revision != payload.revision:
        raise HTTPException(409)
    if payload.city != profile.city:
        raise HTTPException(422)
    if row.source != "user":
        raise HTTPException(422)
    require_reachable(db, payload)
    row.city, row.address_text = payload.city, payload.address_text
    row.lat, row.lng = payload.lat, payload.lng
    row.revision += 1
    db.commit()
    return address_info(db, row)


@router.put("/addresses/{address_id}/default")
def choose_default(address_id: UUID, owner: Member, db: DB):
    profile = locked_profile(db, owner)
    row = find(db, owner, address_id)
    if profile.city != row.city:
        raise HTTPException(409)
    if not row.is_default:
        clear_default(db, owner)
        row.is_default = True
        row.revision += 1
        db.commit()
    return address_info(db, row)


@router.delete("/addresses/{address_id}", status_code=204)
def deactivate(address_id: UUID, owner: Member, db: DB):
    locked_profile(db, owner)
    row = find(db, owner, address_id)
    row.active = row.is_default = False
    row.revision += 1
    db.commit()
    return Response(status_code=204)

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .inputs import (
    AddressCreate,
    AddressEdit,
    Credentials,
    Preferences,
    ProfileEdit,
    Registration,
    label,
)
from .models import Address, Cart, Profile, ProfileAllergen, User
from .security import (
    DB,
    HASH_SLOTS,
    HASHER,
    LIFETIME,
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
    amount = profile.default_budget_paise
    return {
        "user_id": profile.user_id,
        "version": profile.version,
        "city": profile.city,
        "diet": profile.diet,
        "budget": amount // 100 if amount is not None else None,
        "allergens": [t.original_term for t in terms],
        "known_allergens": sorted({t.token for t in terms if t.token}),
        "unknown_allergens": [t.original_term for t in terms if not t.token],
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
    return {"token": token(user, request.app.state.secret, datetime.now(UTC))}


@router.get("/auth/me")
def me(owner: Owner):
    return identity(owner)


@router.post("/auth/logout", status_code=204)
def logout(owner: Owner, db: DB):
    db.execute(update(User).where(User.id == owner.id).values(auth_version=User.auth_version + 1))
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


def address_info(row: Address):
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
    return [address_info(row) for row in db.scalars(owned(owner).order_by(Address.created_at))]


@router.get("/addresses/{address_id}")
def address(address_id: UUID, owner: Owner, db: DB):
    return address_info(find(db, owner, address_id))


@router.post("/addresses", status_code=201)
def create_address(payload: AddressCreate, owner: Member, db: DB):
    profile = locked_profile(db, owner)
    if payload.city != profile.city:
        raise HTTPException(422)
    current = db.scalar(owned(owner).where(Address.is_default))
    if payload.make_default and current:
        clear_default(db, owner)
    row = Address(
        **payload.model_dump(exclude={"make_default"}), user_id=owner.id, source="user",
        is_default=payload.make_default or current is None,
    )
    db.add(row)
    db.commit()
    return address_info(row)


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
    return address_info(row)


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
    row.city, row.address_text = payload.city, payload.address_text
    row.lat, row.lng = payload.lat, payload.lng
    row.revision += 1
    db.commit()
    return address_info(row)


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
    return address_info(row)


@router.delete("/addresses/{address_id}", status_code=204)
def deactivate(address_id: UUID, owner: Member, db: DB):
    locked_profile(db, owner)
    row = find(db, owner, address_id)
    row.active = row.is_default = False
    row.revision += 1
    db.commit()
    return Response(status_code=204)

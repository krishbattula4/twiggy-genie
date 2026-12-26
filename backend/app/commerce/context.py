"""A service call uses a short-lived session and an authenticated principal."""

import hashlib
import json
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..allergens import label
from ..models import Address, Profile, ProfileAllergen, Replay, Restaurant, User
from .contracts import Conflict, Effective
from .policy import medoid, within_catalog_coverage


def utc():
    return datetime.now(UTC)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def city_points(db: Session, city: str) -> tuple:
    """Where the city's restaurants are. Delivery coverage is measured from these."""
    query = (
        select(Restaurant.id, Restaurant.lat, Restaurant.lng)
        .where(Restaurant.city == city)
        .order_by(Restaurant.id)
        .limit(120)
    )
    return tuple(tuple(row) for row in db.execute(query))


class Context:
    def __init__(self, db: Session, owner: User, *, write=True, clock=utc):
        self.db = db
        self.clock = clock
        self.uid = owner.id
        version = owner.auth_version
        account = db.get(User, self.uid, with_for_update={"read": True}, populate_existing=True)
        if (
            not account
            or account.disabled
            or account.auth_version != version
            or (account.expires_at and account.expires_at <= utc())
        ):
            raise Conflict("authentication_required")
        self.profile = db.get(
            Profile,
            self.uid,
            with_for_update={"read": True} if not write else True,
            populate_existing=True,
        )
        terms = db.scalars(select(ProfileAllergen).where(ProfileAllergen.user_id == self.uid)).all()
        # Terms saved before a synonym was reviewed still use it. Unknown terms stay unknown.
        known = {x.original_term: x.token or label(x.original_term) for x in terms}
        self.rules = Effective(
            diet=self.profile.diet,
            allergens=sorted({token for token in known.values() if token}),
            unresolved=sorted(term for term, token in known.items() if not token),
            max_total_paise=self.profile.default_budget_paise,
            max_eta_minutes=None,
        )

    def destination(self, address_id: UUID | None = None):
        query = select(Address).where(
            Address.user_id == self.uid,
            Address.active,
            Address.id == address_id if address_id else Address.is_default,
        )
        address = self.db.scalar(
            query.with_for_update(read=True).execution_options(populate_existing=True)
        )
        if address_id and not address:
            raise Conflict("destination_missing")
        if address and address.city != self.profile.city:
            raise Conflict("city_conflict")
        return address

    def point(self, address: Address | None):
        if not address:
            return None, "missing"
        points = city_points(self.db, address.city)
        if address.source == "user":
            pin = (address.lat, address.lng)
            if not within_catalog_coverage(points, pin):
                return None, "outside_catalog_coverage"
            return pin, "user_unverified"
        return medoid(points), "simulated_city"

    def once(self, operation, key, payload, model, action, *, cache_if=None):
        """The caller holds the profile write lock throughout the transaction."""
        if not key:
            return action()
        fingerprint = digest(payload)
        record = self.db.get(Replay, (self.uid, operation, key))
        if record:
            if record.digest != fingerprint:
                raise Conflict("key_conflict")
            return model.model_validate(record.result)
        result = action()
        if cache_if is not None and not cache_if(result):
            return result
        self.db.add(
            Replay(
                user_id=self.uid,
                operation=operation,
                key=key,
                digest=fingerprint,
                result=result.model_dump(mode="json"),
            )
        )
        self.db.flush()
        return result


@contextmanager
def transaction(db: Session, owner: User, *, clock=utc, read_only=False):
    """Complete the authenticated session's unit of work or roll it all back."""
    try:
        ctx = Context(db, owner, clock=clock, write=not read_only)
        yield ctx
        db.commit()
    except Exception:
        db.rollback()
        raise

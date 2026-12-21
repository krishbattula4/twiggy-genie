"""P3 identity, catalogue and empty-cart schema."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
DIETS = ("veg", "jain", "eggetarian", "nonveg")
LABELS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")


class Base(DeclarativeBase):
    pass


class Resource:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class User(Resource, Base):
    __tablename__ = "users"
    kind: Mapped[str]
    normalized_email: Mapped[str | None] = mapped_column(sa.String(254), unique=True)
    password_hash: Mapped[str | None]
    auth_version: Mapped[int] = mapped_column(default=1)
    disabled: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), index=True)
    __table_args__ = (
        sa.CheckConstraint("auth_version >= 1"),
        sa.CheckConstraint("normalized_email = lower(btrim(normalized_email))"),
        sa.CheckConstraint(
            "(kind='regular' AND normalized_email IS NOT NULL AND password_hash IS NOT NULL "
            "AND expires_at IS NULL) OR (kind='evaluation' AND normalized_email IS NULL "
            "AND password_hash IS NULL AND expires_at IS NOT NULL)"
        ),
    )


class Profile(Base):
    __tablename__ = "user_profiles"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    city: Mapped[str]
    diet: Mapped[str]
    default_budget_paise: Mapped[int | None] = mapped_column(sa.BigInteger)
    version: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        sa.CheckConstraint(f"city IN {CITIES}"),
        sa.CheckConstraint(f"diet IN {DIETS}"),
        sa.CheckConstraint("version >= 1 AND default_budget_paise BETWEEN 100 AND 10000000"),
    )


class Address(Resource, Base):
    __tablename__ = "addresses"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), index=True)
    revision: Mapped[int] = mapped_column(default=1)
    city: Mapped[str]
    address_text: Mapped[str | None] = mapped_column(sa.String(300))
    lat: Mapped[Decimal | None]
    lng: Mapped[Decimal | None]
    source: Mapped[str]
    is_default: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        sa.UniqueConstraint("user_id", "id"),
        sa.Index("one_default", "user_id", unique=True, postgresql_where=sa.text("is_default")),
        sa.CheckConstraint(f"city IN {CITIES}"),
        sa.CheckConstraint("revision >= 1 AND (active OR NOT is_default)"),
        sa.CheckConstraint(
            "(source='simulated' AND address_text IS NULL AND lat IS NULL AND lng IS NULL) OR "
            "(source='user' AND address_text IS NOT NULL AND length(btrim(address_text)) > 0 "
            "AND lat IS NOT NULL AND lng IS NOT NULL AND lat BETWEEN -90 AND 90 "
            "AND lng BETWEEN -180 AND 180)"
        ),
    )


class Allergen(Base):
    __tablename__ = "allergens"
    token: Mapped[str] = mapped_column(primary_key=True)


class ProfileAllergen(Base):
    __tablename__ = "profile_allergens"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("user_profiles.user_id"), primary_key=True)
    original_term: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    token: Mapped[str | None] = mapped_column(sa.ForeignKey("allergens.token"), index=True)


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str]
    cuisine: Mapped[str]
    description: Mapped[str] = mapped_column(deferred=True, deferred_raiseload=True)
    lat: Mapped[Decimal]
    lng: Mapped[Decimal]
    rating: Mapped[Decimal]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]
    __table_args__ = (
        sa.CheckConstraint("id ~ '^R[0-9]{3}$'"),
        sa.CheckConstraint(f"city IN {CITIES}"),
        sa.CheckConstraint("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
        sa.CheckConstraint("rating BETWEEN 0 AND 5 AND price_band BETWEEN 1 AND 4"),
        sa.Index("restaurant_search", "city", "is_open", "cuisine"),
    )


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(sa.ForeignKey("restaurants.id"))
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(JSONB)
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[Decimal]
    __table_args__ = (
        sa.UniqueConstraint("restaurant_id", "id"),
        sa.CheckConstraint("id ~ '^D[0-9]{4}$'"),
        sa.CheckConstraint("veg_type IN ('veg','egg','nonveg') AND spice_level BETWEEN 0 AND 5"),
        sa.CheckConstraint("jsonb_typeof(allergens) = 'array'"),
        sa.CheckConstraint("rating BETWEEN 0 AND 5 AND price > 0 AND prep_minutes > 0"),
        sa.Index("menu_filter", "restaurant_id", "veg_type", "price"),
    )


class DishAllergen(Base):
    __tablename__ = "dish_allergens"
    dish_id: Mapped[str] = mapped_column(sa.ForeignKey("dishes.id"), primary_key=True)
    token: Mapped[str] = mapped_column(sa.ForeignKey("allergens.token"), primary_key=True)
    __table_args__ = (sa.Index("label_lookup", "token", "dish_id"),)


class Cart(Resource, Base):
    __tablename__ = "carts"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), index=True)
    destination_id: Mapped[UUID | None]
    restaurant_id: Mapped[str | None] = mapped_column(sa.ForeignKey("restaurants.id"), index=True)
    state: Mapped[str] = mapped_column(default="active")
    version: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["user_id", "destination_id"], ["addresses.user_id", "addresses.id"]
        ),
        sa.UniqueConstraint("user_id", "id"),
        sa.CheckConstraint("state IN ('active','sealed') AND version >= 1"),
        sa.Index("one_cart", "user_id", unique=True, postgresql_where=sa.text("state='active'")),
    )

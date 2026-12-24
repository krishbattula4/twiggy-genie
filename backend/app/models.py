"""Identity, catalog and commerce persistence."""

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


class SessionGrant(Base):
    __tablename__ = "customer_session_grants"
    digest: Mapped[bytes] = mapped_column(sa.LargeBinary, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"), index=True)
    auth_version: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class Conversation(Base):
    __tablename__ = "genie_sessions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    revision: Mapped[int] = mapped_column(default=0)
    busy_until: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    memory: Mapped[dict] = mapped_column(JSONB, default=dict)
    history: Mapped[list] = mapped_column(JSONB, default=list)
    review: Mapped[dict | None] = mapped_column(JSONB)


class GenieRequest(Base):
    __tablename__ = "genie_requests"
    session_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("genie_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    request_id: Mapped[UUID] = mapped_column(primary_key=True)


class Attempt(Resource, Base):
    __tablename__ = "provider_attempts"
    __table_args__ = (
        sa.Index("provider_attempt_model_time", "model", "created_at"),
        sa.Index("provider_attempt_request", "request_id"),
    )
    request_id: Mapped[UUID]
    model: Mapped[str] = mapped_column(sa.Text)
    reserved: Mapped[int]
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    retry_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class RetainedAttempt(Base):
    __tablename__ = "provider_retained_attempts"
    id: Mapped[UUID] = mapped_column(sa.ForeignKey("provider_attempts.id"), primary_key=True)


class ProviderLedger(Base):
    __tablename__ = "provider_ledger"
    id: Mapped[int] = mapped_column(primary_key=True)
    instance_id: Mapped[UUID]
    lineage_id: Mapped[UUID]
    state: Mapped[str] = mapped_column(sa.Text)
    transfer_id: Mapped[UUID | None]
    destination_id: Mapped[UUID | None]
    source_id: Mapped[UUID | None]
    snapshot_digest: Mapped[str | None] = mapped_column(sa.Text)
    snapshot_count: Mapped[int | None]
    frozen_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    __table_args__ = (
        sa.CheckConstraint("id = 1"),
        sa.CheckConstraint("state IN ('unconfigured','active','frozen','staged')"),
    )

    def accepts_provider(self, pin):
        return bool(
            self.state == "active"
            and self.instance_id == pin
            and self.source_id
            and self.transfer_id
            and self.frozen_at
            and self.snapshot_count
            and self.snapshot_count > 0
            and self.snapshot_digest
        )


class CloudflareConsent(Base):
    __tablename__ = "cloudflare_session_consents"
    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    token_id: Mapped[UUID] = mapped_column(primary_key=True)
    auth_version: Mapped[int]
    notice: Mapped[str] = mapped_column(sa.Text)
    accepted_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class ProviderEligibility(Base):
    # Operator-managed in the permanent ledger, never supplied by a chat/MCP client.
    __tablename__ = "provider_eligibility"
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    token_id: Mapped[UUID]
    adult_verified: Mapped[bool]
    country: Mapped[str] = mapped_column(sa.Text)
    unpaid_consent: Mapped[bool]
    verified_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")
    )
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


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
    constraints: Mapped[dict] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))
    state: Mapped[str] = mapped_column(default="active")
    version: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["user_id", "destination_id"], ["addresses.user_id", "addresses.id"]
        ),
        sa.UniqueConstraint("user_id", "id"),
        sa.CheckConstraint("state IN ('active','sealed') AND version >= 1"),
        sa.UniqueConstraint("user_id", "id", "restaurant_id", name="cart_merchant"),
        sa.Index("one_cart", "user_id", unique=True, postgresql_where=sa.text("state='active'")),
    )


class CartItem(Base):
    __tablename__ = "cart_items"
    user_id: Mapped[UUID]
    cart_id: Mapped[UUID] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str]
    dish_id: Mapped[str] = mapped_column(primary_key=True, index=True)
    quantity: Mapped[int]
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["user_id", "cart_id", "restaurant_id"],
            ["carts.user_id", "carts.id", "carts.restaurant_id"],
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "dish_id"], ["dishes.restaurant_id", "dishes.id"]
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 99"),
    )


class Confirmation(Base):
    __tablename__ = "order_confirmations"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID]
    cart_id: Mapped[UUID]
    cart_version: Mapped[int]
    profile_version: Mapped[int]
    address_id: Mapped[UUID]
    address_revision: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSONB)
    total_paise: Mapped[int] = mapped_column(sa.BigInteger)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    state: Mapped[str]
    challenge: Mapped[str]
    approved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    second_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    __table_args__ = (
        sa.UniqueConstraint("user_id", "id"),
        sa.ForeignKeyConstraint(["user_id", "cart_id"], ["carts.user_id", "carts.id"]),
        sa.ForeignKeyConstraint(["user_id", "address_id"], ["addresses.user_id", "addresses.id"]),
        sa.CheckConstraint("total_paise > 0 AND expires_at > created_at"),
        sa.CheckConstraint("state IN ('pending','first','approved','void','consumed')"),
        sa.CheckConstraint("(state = 'consumed') = (consumed_at IS NOT NULL)"),
        sa.CheckConstraint(
            "state NOT IN ('approved','consumed') OR (approved_at IS NOT NULL "
            "AND (total_paise <= 200000 OR second_at IS NOT NULL))"
        ),
        sa.Index(
            "live_quote",
            "user_id",
            "cart_id",
            unique=True,
            postgresql_where=sa.text("state IN ('pending','first','approved')"),
        ),
        sa.Index("quote_expiry", "expires_at"),
    )


class Order(Resource, Base):
    __tablename__ = "orders"
    user_id: Mapped[UUID]
    confirmation_id: Mapped[str] = mapped_column(unique=True)
    restaurant_id: Mapped[str] = mapped_column(sa.ForeignKey("restaurants.id"))
    snapshot: Mapped[dict] = mapped_column(JSONB)
    total_paise: Mapped[int] = mapped_column(sa.BigInteger)
    schedule: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["user_id", "confirmation_id"],
            ["order_confirmations.user_id", "order_confirmations.id"],
        ),
        sa.UniqueConstraint("user_id", "id", "restaurant_id"),
        sa.UniqueConstraint("user_id", "id"),
        sa.CheckConstraint("total_paise > 0"),
        sa.Index("owner_history", "user_id", "created_at", "id"),
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    user_id: Mapped[UUID]
    order_id: Mapped[UUID] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str]
    dish_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    quantity: Mapped[int]
    unit_paise: Mapped[int] = mapped_column(sa.BigInteger)
    labels: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["user_id", "order_id", "restaurant_id"],
            ["orders.user_id", "orders.id", "orders.restaurant_id"],
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "dish_id"], ["dishes.restaurant_id", "dishes.id"]
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 99 AND unit_paise > 0"),
    )


class StatusEvent(Base):
    __tablename__ = "order_status_history"
    user_id: Mapped[UUID]
    order_id: Mapped[UUID] = mapped_column(primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str]
    occurred_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    __table_args__ = (
        sa.ForeignKeyConstraint(["user_id", "order_id"], ["orders.user_id", "orders.id"]),
        sa.UniqueConstraint("order_id", "status"),
        sa.CheckConstraint(
            "(sequence=0 AND status='PLACED') OR "
            "(sequence=1 AND status IN ('ACCEPTED','CANCELLED')) OR "
            "(sequence=2 AND status='PREPARING') OR "
            "(sequence=3 AND status='OUT_FOR_DELIVERY') OR "
            "(sequence=4 AND status='DELIVERED')"
        ),
    )


class Replay(Base):
    __tablename__ = "commerce_replays"
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    operation: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(sa.String(100), primary_key=True)
    digest: Mapped[str]
    result: Mapped[dict] = mapped_column(JSONB)


class GroupOrder(Resource, Base):
    __tablename__ = "group_orders"
    owner_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"), index=True)
    version: Mapped[int] = mapped_column(default=1)
    data: Mapped[dict] = mapped_column(JSONB)

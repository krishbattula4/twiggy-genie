"""foundation"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    labels = op.create_table(
        "allergens",
        sa.Column("token", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("token"),
    )
    op.bulk_insert(
        labels,
        [
            {"token": t}
            for t in ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")
        ],
    )
    op.create_table(
        "restaurants",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("cuisine", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("lat", sa.Numeric(), nullable=False),
        sa.Column("lng", sa.Numeric(), nullable=False),
        sa.Column("rating", sa.Numeric(), nullable=False),
        sa.Column("open_hours", sa.String(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("price_band", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "city IN ('Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune')"
        ),
        sa.CheckConstraint("id ~ '^R[0-9]{3}$'"),
        sa.CheckConstraint("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
        sa.CheckConstraint("rating BETWEEN 0 AND 5 AND price_band BETWEEN 1 AND 4"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "restaurant_search", "restaurants", ["city", "is_open", "cuisine"], unique=False
    )
    op.create_table(
        "users",
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("normalized_email", sa.String(length=254), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("auth_version", sa.Integer(), nullable=False),
        sa.Column("disabled", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind='regular' AND normalized_email IS NOT NULL "
            "AND password_hash IS NOT NULL AND expires_at IS NULL) OR "
            "(kind='evaluation' AND normalized_email IS NULL "
            "AND password_hash IS NULL AND expires_at IS NOT NULL)"
        ),
        sa.CheckConstraint("auth_version >= 1"),
        sa.CheckConstraint("normalized_email = lower(btrim(normalized_email))"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_email"),
    )
    op.create_index(op.f("ix_users_expires_at"), "users", ["expires_at"], unique=False)
    op.create_table(
        "addresses",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("address_text", sa.String(length=300), nullable=True),
        sa.Column("lat", sa.Numeric(), nullable=True),
        sa.Column("lng", sa.Numeric(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(source='simulated' AND address_text IS NULL "
            "AND lat IS NULL AND lng IS NULL) OR "
            "(source='user' AND address_text IS NOT NULL "
            "AND length(btrim(address_text)) > 0 AND lat IS NOT NULL "
            "AND lng IS NOT NULL AND lat BETWEEN -90 AND 90 "
            "AND lng BETWEEN -180 AND 180)"
        ),
        sa.CheckConstraint(
            "city IN ('Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune')"
        ),
        sa.CheckConstraint("revision >= 1 AND (active OR NOT is_default)"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id"),
    )
    op.create_index(op.f("ix_addresses_user_id"), "addresses", ["user_id"], unique=False)
    op.create_index(
        "one_default", "addresses", ["user_id"], unique=True, postgresql_where=sa.text("is_default")
    )
    op.create_table(
        "dishes",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("restaurant_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("veg_type", sa.String(), nullable=False),
        sa.Column("jain_friendly", sa.Boolean(), nullable=False),
        sa.Column("spice_level", sa.Integer(), nullable=False),
        sa.Column("allergens", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("prep_minutes", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Numeric(), nullable=False),
        sa.CheckConstraint("id ~ '^D[0-9]{4}$'"),
        sa.CheckConstraint("jsonb_typeof(allergens) = 'array'"),
        sa.CheckConstraint("veg_type IN ('veg','egg','nonveg') AND spice_level BETWEEN 0 AND 5"),
        sa.CheckConstraint("rating BETWEEN 0 AND 5 AND price > 0 AND prep_minutes > 0"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("restaurant_id", "id"),
    )
    op.create_index("menu_filter", "dishes", ["restaurant_id", "veg_type", "price"], unique=False)
    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("diet", sa.String(), nullable=False),
        sa.Column("default_budget_paise", sa.BigInteger(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "city IN ('Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune')"
        ),
        sa.CheckConstraint("diet IN ('veg', 'jain', 'eggetarian', 'nonveg')"),
        sa.CheckConstraint("version >= 1 AND default_budget_paise BETWEEN 100 AND 10000000"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "carts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("destination_id", sa.Uuid(), nullable=True),
        sa.Column("restaurant_id", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("state IN ('active','sealed') AND version >= 1"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "destination_id"],
            ["addresses.user_id", "addresses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id"),
    )
    op.create_index(op.f("ix_carts_restaurant_id"), "carts", ["restaurant_id"], unique=False)
    op.create_index(op.f("ix_carts_user_id"), "carts", ["user_id"], unique=False)
    op.create_index(
        "one_cart", "carts", ["user_id"], unique=True, postgresql_where=sa.text("state='active'")
    )
    op.create_table(
        "dish_allergens",
        sa.Column("dish_id", sa.String(), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["token"],
            ["allergens.token"],
        ),
        sa.PrimaryKeyConstraint("dish_id", "token"),
    )
    op.create_index("label_lookup", "dish_allergens", ["token", "dish_id"], unique=False)
    op.create_table(
        "profile_allergens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("original_term", sa.String(length=64), nullable=False),
        sa.Column("token", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["token"],
            ["allergens.token"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.user_id"],
        ),
        sa.PrimaryKeyConstraint("user_id", "original_term"),
    )
    op.create_index(
        op.f("ix_profile_allergens_token"), "profile_allergens", ["token"], unique=False
    )


def downgrade():
    op.drop_index(op.f("ix_profile_allergens_token"), table_name="profile_allergens")
    op.drop_table("profile_allergens")
    op.drop_index("label_lookup", table_name="dish_allergens")
    op.drop_table("dish_allergens")
    op.drop_index("one_cart", table_name="carts", postgresql_where=sa.text("state='active'"))
    op.drop_index(op.f("ix_carts_user_id"), table_name="carts")
    op.drop_index(op.f("ix_carts_restaurant_id"), table_name="carts")
    op.drop_table("carts")
    op.drop_table("user_profiles")
    op.drop_index("menu_filter", table_name="dishes")
    op.drop_table("dishes")
    op.drop_index("one_default", table_name="addresses", postgresql_where=sa.text("is_default"))
    op.drop_index(op.f("ix_addresses_user_id"), table_name="addresses")
    op.drop_table("addresses")
    op.drop_index(op.f("ix_users_expires_at"), table_name="users")
    op.drop_table("users")
    op.drop_index("restaurant_search", table_name="restaurants")
    op.drop_table("restaurants")
    op.drop_table("allergens")

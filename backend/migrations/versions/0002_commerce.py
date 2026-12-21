"""commerce"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "carts",
        sa.Column(
            "constraints", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
    )
    op.create_unique_constraint("cart_merchant", "carts", ["user_id", "id", "restaurant_id"])
    op.create_table(
        "commerce_replays",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("user_id", "operation", "key"),
    )
    op.create_table(
        "cart_items",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cart_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.String(), nullable=False),
        sa.Column("dish_id", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity BETWEEN 1 AND 99"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "dish_id"],
            ["dishes.restaurant_id", "dishes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "cart_id", "restaurant_id"],
            ["carts.user_id", "carts.id", "carts.restaurant_id"],
        ),
        sa.PrimaryKeyConstraint("cart_id", "dish_id"),
    )
    op.create_index(op.f("ix_cart_items_dish_id"), "cart_items", ["dish_id"], unique=False)
    op.create_table(
        "order_confirmations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cart_id", sa.Uuid(), nullable=False),
        sa.Column("cart_version", sa.Integer(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("address_id", sa.Uuid(), nullable=False),
        sa.Column("address_revision", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_paise", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("challenge", sa.String(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("second_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("(state = 'consumed') = (consumed_at IS NOT NULL)"),
        sa.CheckConstraint("state IN ('pending','first','approved','void','consumed')"),
        sa.CheckConstraint(
            "state NOT IN ('approved','consumed') OR (approved_at IS NOT NULL "
            "AND (total_paise <= 200000 OR second_at IS NOT NULL))"
        ),
        sa.CheckConstraint("total_paise > 0 AND expires_at > created_at"),
        sa.ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["addresses.user_id", "addresses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "cart_id"],
            ["carts.user_id", "carts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id"),
    )
    op.create_index(
        "live_quote",
        "order_confirmations",
        ["user_id", "cart_id"],
        unique=True,
        postgresql_where=sa.text("state IN ('pending','first','approved')"),
    )
    op.create_index("quote_expiry", "order_confirmations", ["expires_at"], unique=False)
    op.create_table(
        "orders",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("confirmation_id", sa.String(), nullable=False),
        sa.Column("restaurant_id", sa.String(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_paise", sa.BigInteger(), nullable=False),
        sa.Column("schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("total_paise > 0"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "confirmation_id"],
            ["order_confirmations.user_id", "order_confirmations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("confirmation_id"),
        sa.UniqueConstraint("user_id", "id"),
        sa.UniqueConstraint("user_id", "id", "restaurant_id"),
    )
    op.create_index("owner_history", "orders", ["user_id", "created_at", "id"], unique=False)
    op.create_table(
        "order_items",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.String(), nullable=False),
        sa.Column("dish_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_paise", sa.BigInteger(), nullable=False),
        sa.Column("labels", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("quantity BETWEEN 1 AND 99 AND unit_paise > 0"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "dish_id"],
            ["dishes.restaurant_id", "dishes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "order_id", "restaurant_id"],
            ["orders.user_id", "orders.id", "orders.restaurant_id"],
        ),
        sa.PrimaryKeyConstraint("order_id", "dish_id"),
    )
    op.create_table(
        "order_status_history",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(sequence=0 AND status='PLACED') OR "
            "(sequence=1 AND status IN ('ACCEPTED','CANCELLED')) OR "
            "(sequence=2 AND status='PREPARING') OR "
            "(sequence=3 AND status='OUT_FOR_DELIVERY') OR "
            "(sequence=4 AND status='DELIVERED')"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "order_id"],
            ["orders.user_id", "orders.id"],
        ),
        sa.PrimaryKeyConstraint("order_id", "sequence"),
        sa.UniqueConstraint("order_id", "status"),
    )
    op.execute("""
        CREATE FUNCTION preserve_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'immutable order record';
        END $$""")
    for table in ("orders", "order_items", "order_status_history"):
        op.execute(f"""CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON {table}
                       FOR EACH ROW EXECUTE FUNCTION preserve_receipt()""")
    op.execute("""
        CREATE FUNCTION validate_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.sequence > 0 AND NOT EXISTS (
                SELECT 1 FROM order_status_history
                WHERE order_id = NEW.order_id AND sequence = NEW.sequence - 1
                  AND occurred_at <= NEW.occurred_at AND status <> 'CANCELLED'
            ) THEN RAISE EXCEPTION 'invalid order transition';
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER progression BEFORE INSERT ON order_status_history
                  FOR EACH ROW EXECUTE FUNCTION validate_event()""")


def downgrade():
    op.drop_table("order_status_history")
    op.drop_table("order_items")
    op.drop_index("owner_history", table_name="orders")
    op.drop_table("orders")
    op.drop_index("quote_expiry", table_name="order_confirmations")
    op.drop_index(
        "live_quote",
        table_name="order_confirmations",
        postgresql_where=sa.text("state IN ('pending','first','approved')"),
    )
    op.drop_table("order_confirmations")
    op.drop_index(op.f("ix_cart_items_dish_id"), table_name="cart_items")
    op.drop_table("cart_items")
    op.drop_table("commerce_replays")
    op.drop_constraint("cart_merchant", "carts", type_="unique")
    op.drop_column("carts", "constraints")
    op.execute("DROP FUNCTION validate_event()")
    op.execute("DROP FUNCTION preserve_receipt()")

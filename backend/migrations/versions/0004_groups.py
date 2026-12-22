"""Serialized group aggregates; checkout remains in existing commerce tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "group_orders",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("owner_id", sa.Uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("data", JSONB, nullable=False),
    )
    op.create_index("ix_group_orders_owner_id", "group_orders", ["owner_id"])


def downgrade():
    op.drop_table("group_orders")

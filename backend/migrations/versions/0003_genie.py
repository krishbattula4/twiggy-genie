"""Owner-scoped Genie conversations and a project-wide attempt ledger."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "genie_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("busy_until", sa.DateTime(timezone=True)),
        sa.Column("memory", JSONB, nullable=False),
        sa.Column("history", JSONB, nullable=False),
        sa.Column("review", JSONB, nullable=True),
    )
    op.create_table(
        "genie_requests",
        sa.Column(
            "session_id",
            sa.Uuid,
            sa.ForeignKey("genie_sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("request_id", sa.Uuid, primary_key=True),
    )
    op.create_table(
        "provider_attempts",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("request_id", sa.Uuid, nullable=False),
        sa.Column("reserved", sa.Integer, nullable=False),
        sa.Column("result", JSONB, nullable=False),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("provider_attempts")
    op.drop_table("genie_requests")
    op.drop_table("genie_sessions")

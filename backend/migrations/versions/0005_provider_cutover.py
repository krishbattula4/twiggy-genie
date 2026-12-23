"""Fail-closed provider ledger identity, cutover fences and operator eligibility."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("LOCK TABLE provider_attempts IN ACCESS EXCLUSIVE MODE")
    op.create_table(
        "provider_retained_attempts",
        sa.Column("id", sa.Uuid, sa.ForeignKey("provider_attempts.id"), primary_key=True),
    )
    op.execute("INSERT INTO provider_retained_attempts SELECT id FROM provider_attempts")
    op.create_table(
        "provider_ledger",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("instance_id", sa.Uuid, nullable=False),
        sa.Column("lineage_id", sa.Uuid, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("transfer_id", sa.Uuid),
        sa.Column("destination_id", sa.Uuid),
        sa.Column("source_id", sa.Uuid),
        sa.Column("snapshot_digest", sa.Text),
        sa.Column("snapshot_count", sa.Integer),
        sa.Column("frozen_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("id = 1"),
        sa.CheckConstraint("state IN ('unconfigured','active','frozen','staged')"),
    )
    op.execute("""
        INSERT INTO provider_ledger(id,instance_id,lineage_id,state)
        VALUES (1,gen_random_uuid(),gen_random_uuid(),'unconfigured')
    """)
    op.create_table(
        "provider_eligibility",
        sa.Column("user_id", sa.Uuid, primary_key=True),
        sa.Column("token_id", sa.Uuid, nullable=False),
        sa.Column("adult_verified", sa.Boolean, nullable=False),
        sa.Column("country", sa.Text, nullable=False),
        sa.Column("unpaid_consent", sa.Boolean, nullable=False),
        sa.Column(
            "verified_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    # Table locks and a database trigger fence even pre-P11 writers. No session bypass flag.
    op.execute("""
        CREATE FUNCTION provider_attempt_fence() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE control public.provider_ledger%ROWTYPE;
        BEGIN
            IF TG_OP = 'TRUNCATE' THEN
                RAISE EXCEPTION 'Permanent provider ledger cannot be truncated';
            END IF;
            SELECT * INTO control FROM public.provider_ledger WHERE id=1 FOR SHARE;
            IF control.state IS DISTINCT FROM 'active' THEN
                RAISE EXCEPTION 'Provider ledger is fenced';
            END IF;
            IF control.source_id IS NOT NULL AND TG_OP = 'INSERT' THEN
                IF current_setting('twiggy.provider_ledger', true) IS DISTINCT FROM
                   control.instance_id::text THEN
                    RAISE EXCEPTION 'Unpinned provider writer';
                END IF;
                PERFORM 1 FROM public.provider_eligibility
                    WHERE (user_id::text || ':' || token_id::text)
                        = current_setting('twiggy.provider_owner', true)
                    AND adult_verified AND unpaid_consent AND country='IN'
                    AND verified_at <= clock_timestamp() AND expires_at > clock_timestamp()
                    AND expires_at <= verified_at + interval '1 hour' FOR SHARE;
                IF NOT FOUND THEN RAISE EXCEPTION 'No current provider grant'; END IF;
            END IF;
            IF control.source_id IS NOT NULL AND TG_OP = 'UPDATE' THEN
                IF (OLD.result - 'budget_scope' - 'budget_run') <> '{}'::jsonb
                   OR NEW.result->'budget_scope' IS DISTINCT FROM OLD.result->'budget_scope'
                   OR NEW.result->'budget_run' IS DISTINCT FROM OLD.result->'budget_run' THEN
                    RAISE EXCEPTION 'Permanent provider settlement';
                END IF;
            END IF;
            IF TG_OP <> 'INSERT' AND EXISTS (
                SELECT 1 FROM public.provider_retained_attempts WHERE id=OLD.id
            ) THEN
                RAISE EXCEPTION 'Historical provider attempts are immutable';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER provider_attempt_write_fence
        BEFORE INSERT OR UPDATE OR DELETE ON provider_attempts
        FOR EACH ROW EXECUTE FUNCTION provider_attempt_fence()
    """)
    op.execute("""
        CREATE TRIGGER provider_attempt_truncate_fence
        BEFORE TRUNCATE ON provider_attempts
        FOR EACH STATEMENT EXECUTE FUNCTION provider_attempt_fence()
    """)
    op.execute("""
        CREATE FUNCTION provider_control_fence() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'TRUNCATE' OR TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Provider identity cannot be removed';
            END IF;
            IF OLD.state = 'frozen' OR NEW.instance_id <> OLD.instance_id THEN
                RAISE EXCEPTION 'Provider retirement and identity are permanent';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER provider_control_write_fence
        BEFORE UPDATE OR DELETE ON provider_ledger
        FOR EACH ROW EXECUTE FUNCTION provider_control_fence()
    """)
    op.execute("""
        CREATE TRIGGER provider_control_truncate_fence
        BEFORE TRUNCATE ON provider_ledger
        FOR EACH STATEMENT EXECUTE FUNCTION provider_control_fence()
    """)


def downgrade():
    # Never remove the fence from a used or transferred permanent ledger.
    op.execute(
        "LOCK TABLE provider_attempts, provider_ledger, provider_eligibility "
        "IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM provider_attempts)
               OR EXISTS (SELECT 1 FROM provider_ledger WHERE state <> 'unconfigured')
               OR EXISTS (SELECT 1 FROM provider_eligibility) THEN
                RAISE EXCEPTION 'Cannot downgrade a retained provider ledger';
            END IF;
        END $$
    """)
    op.execute("DROP TRIGGER provider_attempt_write_fence ON provider_attempts")
    op.execute("DROP TRIGGER provider_attempt_truncate_fence ON provider_attempts")
    op.execute("DROP FUNCTION provider_attempt_fence()")
    op.drop_table("provider_eligibility")
    op.drop_table("provider_retained_attempts")
    op.drop_table("provider_ledger")
    op.execute("DROP FUNCTION provider_control_fence()")

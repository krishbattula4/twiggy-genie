"""Separate Cloudflare session consent from operator-managed Gemini grants."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
MODEL = "@cf/openai/gpt-oss-20b"


def upgrade():
    op.execute("LOCK TABLE provider_attempts IN ACCESS EXCLUSIVE MODE")
    op.create_table(
        "cloudflare_session_consents",
        sa.Column(
            "user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("token_id", sa.Uuid, primary_key=True),
        sa.Column("auth_version", sa.Integer, nullable=False),
        sa.Column("notice", sa.Text, nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("provider_attempt_model_time", "provider_attempts", ["model", "created_at"])
    op.create_index("provider_attempt_request", "provider_attempts", ["request_id"])
    # Keep the original function for Gemini, all settlements and historical protections.
    op.execute("DROP TRIGGER provider_attempt_write_fence ON provider_attempts")
    op.execute("""
        CREATE TRIGGER provider_attempt_write_fence BEFORE UPDATE OR DELETE ON provider_attempts
        FOR EACH ROW EXECUTE FUNCTION provider_attempt_fence()
    """)
    op.execute(f"""
        CREATE TRIGGER provider_other_insert BEFORE INSERT ON provider_attempts
        FOR EACH ROW WHEN (NEW.model <> '{MODEL}') EXECUTE FUNCTION provider_attempt_fence()
    """)
    op.execute("""
        CREATE FUNCTION cloudflare_attempt_fence() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE control public.provider_ledger%ROWTYPE;
                principal text := current_setting('twiggy.provider_owner',true);
        BEGIN
            SELECT * INTO STRICT control FROM public.provider_ledger WHERE id=1 FOR SHARE;
            IF control.state <> 'active' THEN RAISE EXCEPTION 'Provider ledger is fenced'; END IF;
            -- The transfer operator copies original rows before setting source_id.
            IF control.source_id IS NULL AND control.transfer_id IS NOT NULL THEN
                RETURN NEW;
            END IF;
            IF control.instance_id::text IS DISTINCT FROM
                    current_setting('twiggy.provider_ledger', true)
               OR control.source_id IS NULL OR control.transfer_id IS NULL
               OR control.frozen_at IS NULL
               OR coalesce(control.snapshot_count,0) < 1
               OR coalesce(control.snapshot_digest,'') = ''
               OR NEW.reserved <> 8192 OR coalesce(NEW.result->>'budget_scope','') NOT IN
                   ('cloudflare-pilot-v1', 'cloudflare-production-v1') THEN
                RAISE EXCEPTION 'Invalid Cloudflare reservation';
            END IF;
            PERFORM 1 FROM public.cloudflare_session_consents c
                JOIN public.users u ON c.user_id=u.id
                WHERE c.user_id = split_part(principal,':',1)::uuid
                AND c.token_id = split_part(principal,':',2)::uuid
                AND c.notice='workers-ai-v1' AND c.accepted_at <= clock_timestamp()
                AND c.expires_at > clock_timestamp()
                AND c.expires_at <= c.accepted_at + interval '1 hour'
                AND u.auth_version=c.auth_version AND NOT u.disabled
                AND (u.expires_at IS NULL OR u.expires_at > clock_timestamp()) FOR SHARE OF c,u;
            IF NOT FOUND THEN RAISE EXCEPTION 'No current Cloudflare consent'; END IF;
            RETURN NEW;
        END $$
    """)
    op.execute(f"""
        CREATE TRIGGER provider_cloudflare_insert BEFORE INSERT ON provider_attempts
        FOR EACH ROW WHEN (NEW.model = '{MODEL}') EXECUTE FUNCTION cloudflare_attempt_fence()
    """)


def downgrade():
    op.execute("LOCK TABLE provider_attempts, cloudflare_session_consents IN ACCESS EXCLUSIVE MODE")
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM cloudflare_session_consents)
                OR EXISTS (SELECT 1 FROM provider_attempts WHERE model='{MODEL}')
                OR EXISTS (SELECT 1 FROM provider_ledger WHERE state <> 'unconfigured') THEN
                RAISE EXCEPTION 'Cannot downgrade an in-use provider ledger';
            END IF;
        END $$
    """)
    for name in (
        "provider_cloudflare_insert",
        "provider_other_insert",
        "provider_attempt_write_fence",
    ):
        op.execute(f"DROP TRIGGER {name} ON provider_attempts")
    op.execute("""
        CREATE TRIGGER provider_attempt_write_fence BEFORE INSERT OR UPDATE OR DELETE
        ON provider_attempts FOR EACH ROW EXECUTE FUNCTION provider_attempt_fence()
    """)
    op.execute("DROP FUNCTION cloudflare_attempt_fence()")
    op.drop_index("provider_attempt_request")
    op.drop_index("provider_attempt_model_time")
    op.drop_table("cloudflare_session_consents")

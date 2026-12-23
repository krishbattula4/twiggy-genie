"""Manual provider-ledger operator. No model calls, catalog access or implicit migrations."""

import argparse
import json
import os
import re
from contextlib import ExitStack
from uuid import UUID

import certifi
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.config import DatabaseSettings
from app.genie import ledger_transfer as transfer


def operator_engine(side):
    # No .env loading or fallback to the commerce DB. Both endpoints are explicit.
    prefix = f"LEDGER_{side.upper()}_"
    values = {k: os.getenv(prefix + k, "") for k in ("HOST", "PORT", "DB", "USER", "PASSWORD")}
    if (
        not all(values.values())
        or os.getenv("PGSERVICE")
        or os.getenv("PGHOSTADDR")
        or "=" in values["DB"]
        or "://" in values["DB"]
    ):
        raise transfer.TransferBlocked
    host = values["HOST"]
    if side == "source":
        if host not in {"localhost", "127.0.0.1"}:
            raise transfer.TransferBlocked
        tls = {
            "sslmode": "disable",
            "hostaddr": "127.0.0.1",
        }  # Existing loopback source; never used for remote.
    else:
        if (
            not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+neon\.tech", host)
            or "-pooler" in host
        ):
            raise transfer.TransferBlocked
        tls = {"sslmode": "verify-full", "sslrootcert": certifi.where()}
    if not values["PORT"].isascii() or not values["PORT"].isdigit():
        raise transfer.TransferBlocked
    port = int(values["PORT"])
    if not 1 <= port <= 65535:
        raise transfer.TransferBlocked
    settings = DatabaseSettings(
        password=values["PASSWORD"],
        user=values["USER"],
        database=values["DB"],
        host=host,
        port=port,
    )
    return create_engine(
        settings.url(),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": 15, **tls},
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "freeze", "copy", "activate"))
    parser.add_argument("--side", choices=("source", "target"), default="source")
    parser.add_argument("--transfer-id", type=UUID)
    parser.add_argument("--destination-id", type=UUID)
    parser.add_argument("--confirm-quiesced", action="store_true")
    args = parser.parse_args(argv)
    if os.getenv("AI_ENABLED", "false").lower() != "false":
        parser.error("Set AI_ENABLED=false for every operator action")
    if args.action != "status" and not args.transfer_id:
        parser.error("An immutable --transfer-id is required")
    if args.action == "freeze" and (not args.destination_id or not args.confirm_quiesced):
        parser.error("Freeze requires --destination-id and --confirm-quiesced")
    try:
        with ExitStack() as stack:

            def engine(side):
                db = operator_engine(side)
                stack.callback(db.dispose)
                return db

            if args.action == "status":
                with engine(args.side).connect() as conn:
                    conn.exec_driver_sql(
                        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                    )
                    state = transfer.control(conn)
                    rows, digest = transfer.snapshot(conn)
                    state = state | {"current_count": len(rows), "current_digest": digest}
            elif args.action == "freeze":
                state = transfer.freeze(
                    engine("source"),
                    args.transfer_id,
                    args.destination_id,
                    quiesced=args.confirm_quiesced,
                )
            else:
                state = getattr(transfer, args.action)(
                    engine("source"), engine("target"), args.transfer_id
                )
        print(json.dumps(state, default=str, sort_keys=True))
        return 0
    except Exception:
        # URLs, passwords, SQL parameters and JSONB payloads must never enter terminal logs.
        print(json.dumps({"error": "ledger_operation_blocked"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

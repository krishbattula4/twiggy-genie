"""Short transactions only. Never hold a pool connection across an external call."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import Attempt, Conversation, GenieRequest

PACIFIC = ZoneInfo("America/Los_Angeles")


class Busy(Exception):
    pass


class Quota(Exception):
    pass


def public(review):
    if review and datetime.fromisoformat(review["quote"]["expires_at"]) > datetime.now(UTC):
        return {"quote": review["quote"], "stage": review["stage"], "action": review["action"]}


def conversation(engine, owner, turn=None, reset=False):
    with Session(engine, expire_on_commit=False) as db, db.begin():
        db.execute(insert(Conversation).values(user_id=owner).on_conflict_do_nothing())
        row = db.scalar(select(Conversation).filter_by(user_id=owner).with_for_update())
        now = datetime.now(UTC)
        busy = bool(row.busy_until and row.busy_until > now)
        if row.review and not public(row.review):
            row.review = None
            row.memory = dict(row.memory, state="EXPIRED")
        if not turn:
            return dict(
                session=str(row.id),
                revision=row.revision,
                busy=busy,
                history=row.history,
                review=public(row.review),
                cards=row.memory.get("cards", []),
                order=row.memory.get("order"),
            )
        if busy or row.id != turn.session or row.revision != turn.revision:
            raise Busy
        if reset:
            db.delete(row)
            return
        if db.get(GenieRequest, (row.id, turn.request_id)):
            raise Busy
        db.add(GenieRequest(session_id=row.id, request_id=turn.request_id))
        row.revision += 1
        row.busy_until = now + timedelta(seconds=60)
        # Burn the old action before any network I/O, including on process death.
        previous, row.review = row.review, None
        return row.memory, previous


def finish(engine, owner, turn, memory, review, record):
    with Session(engine) as db, db.begin():
        row = db.scalar(
            select(Conversation)
            .filter_by(user_id=owner, id=turn.session, revision=turn.revision + 1)
            .with_for_update()
        )
        if row:
            row.busy_until = None
            row.memory, row.review = memory, review
            row.history = row.history[-19:] + [record]


def reserve(engine, request_id, model, tokens, now=None):
    with Session(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(6781306)"))
        now = now or datetime.now(UTC)
        midnight = now.astimezone(PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0)
        rows = db.scalars(select(Attempt)).all()
        recent = [x for x in rows if x.created_at > now - timedelta(minutes=1)]
        if (
            len(rows) >= 40
            or len(recent) >= 12
            or sum(x.created_at >= midnight for x in rows) >= 400
            or sum(max(x.reserved, x.result.get("input") or 0) for x in recent) + tokens > 200000
            or any(x.retry_at and x.retry_at > now for x in rows)
        ):
            raise Quota
        key = uuid4()
        db.add(Attempt(id=key, created_at=now, request_id=request_id, model=model, reserved=tokens))
        return key


def settle(engine, key, result, retry_at):
    with Session(engine) as db, db.begin():
        row = db.get(Attempt, key)
        row.result, row.retry_at = result, retry_at

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from ..models import Order, StatusEvent
from .context import Context
from .contracts import Conflict, Event, Receipt, Timeline, TrackedReceipt


@dataclass(frozen=True)
class Simulation:
    minute_seconds: int = 60
    accept_seconds: int = 15
    prepare_seconds: int = 30
    total_seconds: int | None = None

    def schedule(self, eta):
        if not 0 < self.accept_seconds < self.prepare_seconds < self.minute_seconds:
            raise ValueError("Invalid simulator intervals")
        if self.total_seconds is not None:
            return self._accelerated(eta)
        return {
            "version": 1,
            "ACCEPTED": self.accept_seconds,
            "PREPARING": self.prepare_seconds,
            "OUT_FOR_DELIVERY": eta.prep_minutes * self.minute_seconds,
            "DELIVERED": eta.total_minutes * self.minute_seconds,
        }

    def _accelerated(self, eta):
        # Cancellation and the first stages keep their real length. The rest is shared between
        # cooking and travel as in the estimate, with each always long enough to watch.
        window = self.total_seconds - self.prepare_seconds
        if window < self.prepare_seconds:
            raise ValueError("Invalid simulator intervals")
        ride = round(window * eta.travel_minutes / eta.total_minutes)
        ride = min(window // 2, max(window // 3, ride))
        return {
            "version": 2,
            "ACCEPTED": self.accept_seconds,
            "PREPARING": self.prepare_seconds,
            "OUT_FOR_DELIVERY": self.total_seconds - ride,
            "DELIVERED": self.total_seconds,
        }


# Every new order uses this, whatever the account type. Older orders keep their stored schedule.
ACCELERATED = Simulation(total_seconds=120)


STEPS = ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def receipt(order: Order, events: list[StatusEvent]) -> Receipt:
    return Receipt(
        order_id=order.id,
        placed_at=order.created_at,
        status=events[-1].status,
        events=[Event.model_validate(e) for e in events],
        cart=order.snapshot["cart"],
        destination=order.snapshot["destination"],
    )


def advance(ctx: Context, orders: list[Order], *, cancel=False) -> list[Receipt]:
    """The order rows have already been locked in deterministic order."""
    groups = {o.id: [] for o in orders}
    history = (
        select(StatusEvent)
        .where(StatusEvent.user_id == ctx.uid, StatusEvent.order_id.in_(groups))
        .order_by(StatusEvent.sequence)
    )
    for event in ctx.db.scalars(history):
        groups[event.order_id].append(event)
    now = ctx.clock()
    results = []
    for order in orders:
        events = groups[order.id]
        if events[-1].status != "CANCELLED":
            for status in STEPS[len(events) - 1 :]:
                due = order.created_at + timedelta(seconds=order.schedule[status])
                if now < due:
                    break
                event = StatusEvent(
                    user_id=ctx.uid,
                    order_id=order.id,
                    sequence=len(events),
                    occurred_at=due,
                    status=status,
                )
                events.append(event)
                ctx.db.add(event)
            if cancel and events[-1].status == "PLACED":
                event = StatusEvent(
                    user_id=ctx.uid,
                    order_id=order.id,
                    sequence=1,
                    occurred_at=max(now, order.created_at),
                    status="CANCELLED",
                )
                events.append(event)
                ctx.db.add(event)
        results.append(receipt(order, events))
    ctx.db.flush()
    return results


def timed(ctx: Context, receipts: list[Receipt]) -> list[TrackedReceipt]:
    """Add each order's own stored deadlines for the website. MCP receipts stay unchanged."""
    ids = [item.order_id for item in receipts]
    schedules = dict(
        ctx.db.execute(
            select(Order.id, Order.schedule).where(Order.user_id == ctx.uid, Order.id.in_(ids))
        ).all()
    )
    now = ctx.clock()
    return [
        TrackedReceipt(
            **dict(item),
            simulation=Timeline(
                server_time=now,
                due={
                    status: item.placed_at + timedelta(seconds=schedules[item.order_id][status])
                    for status in STEPS
                },
            ),
        )
        for item in receipts
    ]


def track(ctx: Context, order_id: UUID, *, cancel=False) -> Receipt:
    order = ctx.db.scalar(
        select(Order).where(Order.id == order_id, Order.user_id == ctx.uid).with_for_update()
    )
    if not order:
        raise Conflict("order_missing")
    return advance(ctx, [order], cancel=cancel)[0]


def history(ctx: Context, limit: int = 20, offset: int = 0) -> list[Receipt]:
    orders = ctx.db.scalars(
        select(Order)
        .where(Order.user_id == ctx.uid)
        .order_by(Order.created_at.desc(), Order.id)
        .limit(min(50, max(1, limit)))
        .offset(max(0, offset))
        .with_for_update()
    ).all()
    return advance(ctx, orders)


@dataclass(frozen=True)
class OrderRef:
    """Enough to choose one of the owner's orders. Its contents are read with track_order."""

    id: UUID
    placed_at: datetime
    seconds_left: float
    state: str
    restaurant_id: str
    dishes: frozenset[str]


def references(ctx: Context, limit: int = 20) -> list[OrderRef]:
    """The owner's newest orders. Reads only, so it neither locks nor advances them."""
    orders = ctx.db.scalars(
        select(Order)
        .where(Order.user_id == ctx.uid)
        .order_by(Order.created_at.desc(), Order.id)
        .limit(limit)
    ).all()
    cancelled = set(
        ctx.db.scalars(
            select(StatusEvent.order_id).where(
                StatusEvent.user_id == ctx.uid,
                StatusEvent.order_id.in_([order.id for order in orders]),
                StatusEvent.status == "CANCELLED",
            )
        )
    )
    now = ctx.clock()
    result = []
    for order in orders:
        due = order.created_at + timedelta(seconds=order.schedule["DELIVERED"])
        state = "cancelled" if order.id in cancelled else "active" if now < due else "delivered"
        cart = order.snapshot["cart"]
        result.append(
            OrderRef(
                id=order.id,
                placed_at=order.created_at,
                seconds_left=(due - now).total_seconds(),
                state=state,
                restaurant_id=cart["restaurant"]["id"],
                dishes=frozenset(line["dish"]["id"] for line in cart["lines"]),
            )
        )
    return result

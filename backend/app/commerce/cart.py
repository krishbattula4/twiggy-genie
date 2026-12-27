from uuid import UUID

from sqlalchemy import delete, select, update

from ..models import Cart, CartItem, Confirmation, Dish, Restaurant
from .context import Context
from .contracts import (
    Basket,
    Change,
    Conflict,
    Effective,
    Item,
    Limits,
    Line,
    Merchant,
    Replace,
    Write,
)
from .policy import dish_issues, estimate, intersect, total_issues


def request_limits(existing: dict, new: Limits) -> Limits:
    # Only retain explicit request constraints. Profile constraints are read fresh.
    unrestricted = Effective(
        diet="nonveg", allergens=[], unresolved=[], max_total_paise=None, max_eta_minutes=None
    )
    result = intersect(intersect(unrestricted, Limits.model_validate(existing)), new)
    if result.unresolved:
        raise Conflict("allergen_unknown")
    return Limits(
        diet=result.diet,
        allergens=result.allergens,
        max_total_paise=result.max_total_paise,
        max_eta_minutes=result.max_eta_minutes,
    )


class ActiveCart:
    def __init__(self, ctx: Context, address_id: UUID | None = None):
        self.ctx = ctx
        self.db = ctx.db
        self.address = ctx.destination(address_id)
        self.row = self.db.scalar(
            select(Cart)
            .where(Cart.user_id == ctx.uid, Cart.state == "active")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not self.row:
            raise Conflict("cart_changed")

    def check_version(self, command: Write):
        if command.expected_version is not None and command.expected_version != self.row.version:
            raise Conflict("cart_changed")

    def check_snapshot(self, cart_id: UUID, version: int):
        if self.row.id != cart_id or self.row.version != version:
            raise Conflict("cart_changed")

    def switch_restaurant(self, dish_id: str, restaurant_id: str, quantity: int, limits: Limits):
        dish = self.db.get(Dish, dish_id, with_for_update={"read": True}, populate_existing=True)
        if dish is None:
            raise Conflict("dish_missing")
        if (
            not self.row.restaurant_id or self.row.restaurant_id == restaurant_id
            or dish.restaurant_id != restaurant_id
        ):
            raise Conflict("cart_changed")
        return self.replace_contents({dish_id: quantity}, limits)

    def replace_contents(self, items: dict[str, int], limits: Limits) -> Basket:
        """Import into the locked cart. The caller commits only after every check succeeds."""
        if not items:
            raise Conflict("empty_cart")
        self.db.execute(delete(CartItem).where(
            CartItem.cart_id == self.row.id, CartItem.user_id == self.ctx.uid,
        ))
        self.row.restaurant_id = None
        # Keep the existing request restrictions and use normal add validation.
        for dish_id, quantity in items.items():
            result = self._edit(Change(dish_id=dish_id, quantity=quantity, limits=limits), dish_id)
        return result

    def reorder_items(
        self, restaurant_id: str, items: dict[str, int], mode: str, limits: Limits
    ) -> Basket:
        """Atomically reorder verified items from one restaurant. Caller owns the transaction."""
        if not items:
            raise Conflict("empty_cart")
        for dish_id in sorted(items):
            dish = self.db.get(
                Dish, dish_id, with_for_update={"read": True}, populate_existing=True
            )
            if dish is None:
                raise Conflict("dish_missing")
            if dish.restaurant_id != restaurant_id:
                raise Conflict("different_restaurant")
        if mode == "replace":
            return self.replace_contents(items, limits)
        if self.row.restaurant_id and self.row.restaurant_id != restaurant_id:
            raise Conflict("different_restaurant")
        for dish_id, quantity in items.items():
            result = self._edit(Change(dish_id=dish_id, quantity=quantity, limits=limits), dish_id)
        return result

    def invalidate(self):
        self.db.execute(
            update(Confirmation)
            .where(
                Confirmation.user_id == self.ctx.uid,
                Confirmation.cart_id == self.row.id,
                Confirmation.state.in_(["pending", "first", "approved"]),
            )
            .values(state="void")
        )

    def view(self, extra: Limits | None = None) -> Basket:
        rules = intersect(self.ctx.rules, Limits.model_validate(self.row.constraints))
        if extra:
            rules = intersect(rules, extra)
        lines = []
        issues = []
        restaurant = None
        total = 0
        eta = None
        if self.row.restaurant_id:
            r = self.db.get(
                Restaurant,
                self.row.restaurant_id,
                with_for_update={"read": True},
                populate_existing=True,
            )
            restaurant = Merchant.model_validate(r)
            if not r.is_open:
                issues.append("closed")
            if r.city != self.ctx.profile.city:
                issues.append("city_conflict")
            query = (
                select(CartItem, Dish)
                .join(Dish, Dish.id == CartItem.dish_id)
                .where(CartItem.user_id == self.ctx.uid, CartItem.cart_id == self.row.id)
                .order_by(Dish.id)
                .with_for_update(read=True)
                .execution_options(populate_existing=True)
            )
            for line, dish in self.db.execute(query):
                conflicts = dish_issues(dish, rules)
                issues.extend(conflicts)
                unit = dish.price * 100
                subtotal = unit * line.quantity
                total += subtotal
                lines.append(
                    Line(
                        dish=Item.model_validate(dish),
                        unit_paise=unit,
                        subtotal_paise=subtotal,
                        quantity=line.quantity,
                        blockers=conflicts,
                    )
                )
            if lines:
                target = (
                    self.ctx.point(self.address)
                    if r.city == self.ctx.profile.city
                    else (None, "outside_profile_city")
                )
                eta = estimate(max(x.dish.prep_minutes for x in lines), r, *target)
                issues.extend(total_issues(total, eta, rules))
                if not self.address:
                    issues.append("destination_missing")
        return Basket(
            cart_id=self.row.id,
            version=self.row.version,
            restaurant=restaurant,
            lines=lines,
            total_paise=total,
            constraints=rules,
            blockers=list(dict.fromkeys(issues)),
            eta=eta,
        )

    def edit(self, command: Write, dish_id: str | None = None) -> Basket:
        """Add, swap, set (including zero), remove one, or clear. Caller owns the transaction."""
        if isinstance(command, Change):
            dish_id = command.dish_id
            op = "swap" if command.replace_dish_id else "add"
        elif isinstance(command, Replace):
            if not dish_id:
                raise Conflict("line_missing")
            op = "set"
        else:
            op = "remove" if dish_id else "clear"
        arguments = command.model_dump(mode="json")
        if op == "add":
            # Keep fingerprints of ordinary adds issued before atomic swaps existed.
            arguments.pop("replace_dish_id", None)
        if not arguments.get("also"):
            arguments.pop("also", None)  # The same, for writes issued before several at once.
        payload = [dish_id, arguments]
        return self.ctx.once(
            op, command.idempotency_key, payload, Basket, lambda: self._edit(command, dish_id)
        )

    def _add_all(self, command):
        """Several dishes or none. A refusal raises, and the caller rolls the transaction back."""
        items = {command.dish_id: command.quantity}
        items |= {extra.dish_id: extra.quantity for extra in command.also}
        if command.replace_dish_id or len(items) != len(command.also) + 1:
            raise Conflict("invalid_arguments")
        self.check_version(command)
        for dish_id, quantity in items.items():
            result = self._edit(
                Change(dish_id=dish_id, quantity=quantity, limits=command.limits), dish_id
            )
        return result

    def _edit(self, command, dish_id):
        if isinstance(command, Change) and command.also:
            return self._add_all(command)
        self.check_version(command)
        row = self.row
        key = CartItem.cart_id == row.id
        owned = CartItem.user_id == self.ctx.uid
        quantity = command.quantity if isinstance(command, (Change, Replace)) else 0
        if not dish_id:
            self.db.execute(delete(CartItem).where(key, owned))
        else:
            line = self.db.scalar(select(CartItem).where(key, owned, CartItem.dish_id == dish_id))
            if isinstance(command, Change):
                if command.replace_dish_id:
                    if command.replace_dish_id == dish_id:
                        raise Conflict("invalid_arguments")
                    old_line = self.db.scalar(
                        select(CartItem).where(
                            key, owned, CartItem.dish_id == command.replace_dish_id
                        )
                    )
                    if not old_line:
                        raise Conflict("line_missing")
                dish = self.db.get(Dish, dish_id)
                if not dish:
                    raise Conflict("dish_missing")
                if row.restaurant_id and row.restaurant_id != dish.restaurant_id:
                    raise Conflict("different_restaurant")
                if command.replace_dish_id:
                    self.db.delete(old_line)
                if line:
                    quantity += line.quantity
                else:
                    row.restaurant_id = dish.restaurant_id
                    self.db.flush()
                    line = CartItem(
                        user_id=row.user_id,
                        cart_id=row.id,
                        dish_id=dish_id,
                        restaurant_id=dish.restaurant_id,
                    )
                    self.db.add(line)
            if not line:
                raise Conflict("line_missing")
            if quantity > 99:
                raise Conflict("invalid_quantity")
            if quantity:
                line.quantity = quantity
                limits = request_limits(row.constraints, command.limits)
                row.constraints = limits.model_dump()
            else:
                self.db.delete(line)
        self.db.flush()
        if not self.db.scalar(select(CartItem.dish_id).where(key, owned).limit(1)):
            row.restaurant_id = None
            row.constraints = {}
        row.version += 1
        self.invalidate()
        self.db.flush()
        result = self.view()
        # A missing destination may be fixed later unless there is a deadline.
        # Removal always remains available, including after a profile change.
        if quantity:
            for code in result.blockers:
                if code != "destination_missing":
                    raise Conflict(code)
        return result

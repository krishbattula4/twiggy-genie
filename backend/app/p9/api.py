"""Authenticated group aggregate; all pricing and placement use shared commerce services."""

import copy
import secrets
from datetime import timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..commerce.cart import ActiveCart
from ..commerce.checkout import external_placement, preview
from ..commerce.context import Context, digest, utc
from ..commerce.contracts import CartSnapshot, Change, Conflict, Filters, Limits, Preview
from ..commerce.policy import dish_issues
from ..models import Dish, GroupOrder, Restaurant, User
from ..security import DB, Owner
from .group_policy import GroupPolicyError, combine_group_rules, hash_invite_token
from .time_aware import recommend_for_time

router = APIRouter(prefix="/api")


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: str = Field(max_length=20)
    expected_version: int = Field(ge=1)
    key: str = Field(min_length=8, max_length=64)
    token: str = Field(default="", max_length=64)
    dish_id: str = Field(default="", max_length=5)
    quantity: int = Field(default=1, ge=0, le=99)
    action: str = Field(default="", max_length=43)
    replace_cart: CartSnapshot | None = None


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    budget_paise: int = Field(ge=1, le=10_000_000)


def contexts(db, data):
    result = {}
    for uid in sorted(data["members"]):
        user = db.get(User, UUID(uid))
        if not user:
            raise Conflict("authentication_required")
        result[uid] = Context(db, user)
    return result


def validate(db, data, people):
    owner = people[data["owner"]]
    if any(c.profile.city != owner.profile.city for c in people.values()):
        raise Conflict("city_conflict")
    try:
        rules = combine_group_rules(
            [c.rules for c in people.values()], Limits(max_total_paise=data["budget"])
        )
    except GroupPolicyError as exc:
        raise Conflict(exc.code) from None
    totals = dict.fromkeys(people, 0)
    merchant = None
    aggregate = {}
    for uid, lines in data["members"].items():
        for did, qty in lines.items():
            dish = db.get(Dish, did, with_for_update={"read": True}, populate_existing=True)
            if not dish:
                raise Conflict("dish_missing")
            r = db.get(
                Restaurant,
                dish.restaurant_id,
                with_for_update={"read": True},
                populate_existing=True,
            )
            if not r.is_open or r.city != owner.profile.city:
                raise Conflict("closed" if not r.is_open else "city_conflict")
            issues = dish_issues(dish, rules)
            if issues:
                raise Conflict(issues[0])
            if merchant and merchant != r.id:
                raise Conflict("different_restaurant")
            merchant = r.id
            totals[uid] += dish.price * 100 * qty
            aggregate[did] = aggregate.get(did, 0) + qty
            if aggregate[did] > 99:
                raise Conflict("invalid_quantity")
    for uid, total in totals.items():
        cap = people[uid].rules.max_total_paise
        if cap is not None and total > cap:
            raise Conflict("over_budget")
    # Conservative shared policy also applies the strictest profile cap to the group total.
    if sum(totals.values()) > rules.max_total_paise:
        raise Conflict("over_budget")
    return rules, totals, aggregate


def summary(group, data, people, viewer):
    db = group._sa_instance_state.session
    blocked = False
    try:
        validate(db, data, people)
    except Conflict:
        # A changed catalog or profile must not hide a member's existing basket
        # or prevent recovery. Do not disclose the member or private restriction.
        blocked = True
    totals = dict.fromkeys(data["members"], 0)
    details = {}
    restaurant_id = None
    restaurant_name = None
    for uid, lines in data["members"].items():
        for did, qty in lines.items():
            dish = db.get(Dish, did)
            if dish is None:
                continue
            details[did] = {"name": dish.name, "unit_paise": dish.price * 100}
            totals[uid] += dish.price * 100 * qty
            if restaurant_name is None:
                restaurant_id = dish.restaurant_id
                restaurant_name = db.get(Restaurant, dish.restaurant_id).name
    invite = data.get("invite")
    guest_aliases = {
        uid: f"Guest {i}" for i, uid in enumerate(sorted(set(data["members"]) - {data["owner"]}), 1)
    }
    members = sorted(data["members"].items(), key=lambda item: (item[0] != data["owner"], item[0]))
    return dict(
        id=str(group.id),
        version=group.version,
        owner=viewer == data["owner"],
        state=data["state"],
        blocked=blocked,
        total_paise=sum(totals.values()),
        budget_paise=data["budget"],
        expires_at=data["expires"],
        invitation_expires_at=invite["expires"] if invite and viewer == data["owner"] else None,
        restaurant_id=restaurant_id,
        restaurant_name=restaurant_name,
        item_details=details,
        members=[
            dict(
                alias="Owner" if uid == data["owner"] else guest_aliases[uid],
                self=uid == viewer,
                items=lines,
                subtotal_paise=totals[uid],
            )
            for uid, lines in members
        ],
        review=data.get("public_review") if viewer == data["owner"] and not blocked else None,
        receipt=data.get("receipt") if viewer == data["owner"] else None,
    )


@router.get("/groups")
def list_groups(db: DB, owner: Owner):
    uid = str(owner.id)
    groups = db.scalars(
        select(GroupOrder)
        .where(GroupOrder.data["members"].has_key(uid),
               GroupOrder.data["expires"].astext > utc().isoformat())
        .order_by(GroupOrder.data["expires"].astext.desc())
        .limit(20)
    )
    return [
        {"id": str(group.id), "owner": group.data["owner"] == uid,
         "state": group.data["state"], "expires_at": group.data["expires"]}
        for group in groups
    ]


@router.get("/recommendations/now")
def recommendations(db: DB, owner: Owner, filters: Annotated[Filters, Query()]):
    try:
        result = recommend_for_time(Context(db, owner, write=False), filters)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post("/groups")
def create(payload: Create, db: DB, owner: Owner):
    ctx = Context(db, owner)
    if (
        db.scalar(
            select(func.count()).select_from(GroupOrder).where(GroupOrder.owner_id == owner.id)
        )
        >= 10
    ):
        raise Conflict("group_limit")
    data = dict(
        owner=str(owner.id),
        members={str(owner.id): {}},
        state="OPEN",
        budget=payload.budget_paise,
        expires=(utc() + timedelta(hours=4)).isoformat(),
        invite=None,
        replays={},
    )
    group = GroupOrder(owner_id=owner.id, data=data, version=1)
    db.add(group)
    db.flush()
    result = summary(group, data, {str(owner.id): ctx}, str(owner.id))
    db.commit()
    return result


def load(db, gid):
    group = db.scalar(select(GroupOrder).where(GroupOrder.id == gid).with_for_update())
    if not group or utc().isoformat() >= group.data["expires"]:
        raise HTTPException(404)
    return group


@router.get("/groups/{gid}")
def read(gid: UUID, db: DB, owner: Owner):
    group = load(db, gid)
    if str(owner.id) not in group.data["members"]:
        raise HTTPException(403)
    result = summary(group, group.data, contexts(db, group.data), str(owner.id))
    db.commit()
    return result


@router.post("/groups/{gid}")
def command(gid: UUID, payload: Command, db: DB, owner: Owner):
    try:
        group = load(db, gid)
        data = copy.deepcopy(group.data)
        uid, op = str(owner.id), payload.operation
        if payload.replace_cart is not None and op != "preview":
            raise HTTPException(422)
        if uid not in data["members"] and op != "join":
            raise HTTPException(403)
        if op not in {"join", "item"} and uid != data["owner"]:
            raise HTTPException(403)
        replay_key = digest([uid, payload.key])
        fingerprint_data = payload.model_dump(mode="json")
        if payload.replace_cart is None:
            fingerprint_data.pop("replace_cart")  # Preserve prior replay fingerprints.
        fingerprint = digest(fingerprint_data)
        if replay_key in data["replays"]:
            old = data["replays"][replay_key]
            if old["digest"] != fingerprint:
                raise Conflict("key_conflict")
            return old["result"]
        if op != "join" and group.version != payload.expected_version:
            raise Conflict("cart_changed")
        if len(data["replays"]) >= 100:
            raise Conflict("group_limit")
        if data["state"] != "OPEN" and op not in {"confirm", "unlock"}:
            raise Conflict("group_locked")
        raw = None
        if op == "join":
            if uid in data["members"]:
                raise Conflict("already_member")
            invite = data["invite"]
            if (
                not invite
                or not secrets.compare_digest(hash_invite_token(payload.token), invite["hash"])
                or utc().isoformat() >= invite["expires"]
                or invite["uses"] >= 10
            ):
                raise Conflict("invite_invalid")
            if len(data["members"]) >= 10:
                raise Conflict("group_limit")
            invite["uses"] += 1
            data["members"][uid] = {}
        people = contexts(db, data)
        ctx = people[data["owner"]]
        if op == "unlock":
            if data["state"] != "LOCKED":
                raise Conflict("group_locked")
            data.update(state="OPEN", public_review=None)
            data.pop("challenge", None)
        elif op == "invite":
            raw = secrets.token_urlsafe(32)
            data["invite"] = dict(
                hash=hash_invite_token(raw),
                uses=0,
                expires=(utc() + timedelta(minutes=30)).isoformat(),
            )
        elif op == "revoke":
            data["invite"] = None
        elif op == "item":
            if payload.quantity:
                data["members"][uid][payload.dish_id] = payload.quantity
            else:
                data["members"][uid].pop(payload.dish_id, None)
        elif op not in {"join", "preview", "confirm"}:
            raise HTTPException(422)
        # Unlock/revoke/removal are recovery operations and cannot authorize
        # checkout or increase a contribution. All other operations revalidate.
        if op not in {"unlock", "revoke"} and not (op == "item" and payload.quantity == 0):
            rules, _, aggregate = validate(db, data, people)
            limits = Limits(
                diet=rules.diet, allergens=rules.allergens, max_total_paise=rules.max_total_paise
            )
        live = digest([[u, c.profile.version, c.rules.model_dump()] for u, c in people.items()])
        if op == "preview":
            cart = ActiveCart(ctx)
            if payload.replace_cart:
                cart.check_snapshot(
                    payload.replace_cart.cart_id, payload.replace_cart.expected_version
                )
                cart.replace_contents(aggregate, limits)
            elif cart.view().lines:
                raise Conflict("owner_cart_not_empty")
            else:
                for did, qty in aggregate.items():
                    cart.edit(Change(dish_id=did, quantity=qty, limits=limits))
            quote = preview(ctx, Preview(limits=limits))
            data.update(
                state="LOCKED",
                quote=quote.confirmation_id,
                profiles=live,
                public_review=dict(
                    quote=quote.model_dump(mode="json", exclude={"confirmation_id"}),
                    action=str(uuid4()),
                    stage=1,
                ),
            )
        elif op == "confirm":
            if (
                data["state"] != "LOCKED"
                or data["profiles"] != live
                or payload.action != data["public_review"]["action"]
            ):
                raise Conflict("quote_changed")
            result = external_placement(
                ctx, data["quote"], data.get("challenge"), f"group:{group.id}:{payload.key}"
            )
            if isinstance(result, str):
                data["challenge"] = result
                data["public_review"].update(action=str(uuid4()), stage=2)
            else:
                data.update(
                    state="PLACED", receipt=result.model_dump(mode="json"), public_review=None
                )
        group.version += 1
        result = summary(group, data, people, uid)
        # Never store a raw invite or return it on replay.
        data["replays"][replay_key] = dict(digest=fingerprint, result=result)
        group.data = data
        db.commit()
        return dict(result, invite=raw) if raw else result
    except Exception:
        db.rollback()
        raise

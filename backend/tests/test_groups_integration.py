from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.main import app
from app.models import GroupOrder, User
from mcp_smoke import issue
from mcp_smoke import running as serve

# Every group test connects with production's runtime rights, never as the table owner.
running = partial(serve, restricted=True)


def send(http, headers, group, op, **extra):
    return http.post(
        "/api/groups/" + group["id"],
        headers=headers,
        json=dict(operation=op, expected_version=group["version"], key=str(uuid4()), **extra),
    )


def test_group_isolation_constraints_confirmation_and_replay():
    with running() as http:
        owner = issue(http, budget=3000)
        guest = issue(http, budget=3000)
        outsider = issue(http)
        g = http.post("/api/groups", headers=owner, json={"budget_paise": 300000}).json()
        url = "/api/groups/" + g["id"]
        assert http.get(url, headers=outsider).status_code == 403
        assert http.get("/api/groups", headers=outsider).json() == []
        assert http.get("/api/groups", headers=guest).json() == []
        assert http.get("/api/groups", headers=owner).json()[0]["id"] == g["id"]
        invitation = send(http, owner, g, "invite").json()
        with Session(app.state.engine) as db:
            assert invitation["invite"] not in str(db.get(GroupOrder, g["id"]).data)
        joined = send(http, guest, g, "join", token=invitation["invite"])
        assert joined.status_code == 200, joined.text
        g = joined.json()
        assert not g["owner"] and g["review"] is None
        assert g["invitation_expires_at"] is None
        assert http.get("/api/groups", headers=guest).json()[0]["id"] == g["id"]
        refreshed = http.get(url, headers=owner).json()
        assert [m["alias"] for m in refreshed["members"]] == ["Owner", "Guest 1"]
        assert send(http, guest, g, "preview").status_code == 403
        assert (
            http.post(
                url,
                headers=guest,
                json=dict(
                    operation="item",
                    expected_version=g["version"],
                    key=str(uuid4()),
                    dish_id="D9001",
                    quantity=1,
                    member_id="other-member",
                ),
            ).status_code
            == 422
        )
        assert (
            http.post(
                url,
                headers=guest,
                json=dict(
                    operation="item",
                    expected_version=g["version"],
                    key=str(uuid4()),
                    dish_id="D9001",
                    quantity=1,
                    total_paise=1,
                ),
            ).status_code
            == 422
        )
        bad = send(http, guest, g, "item", dish_id="D9002", quantity=1)
        assert bad.status_code == 409  # catalog peanut conflict
        g = send(http, guest, g, "item", dish_id="D9001", quantity=11).json()
        assert g["total_paise"] == 110000
        assert g["item_details"]["D9001"] == {"name": "Garden", "unit_paise": 10000}
        assert send(http, owner, g, "item", dish_id="D9001", quantity=30).status_code == 409
        g = send(http, owner, g, "item", dish_id="D9001", quantity=10).json()
        assert g["total_paise"] == 210000
        g = send(http, owner, g, "preview").json()
        assert g["review"]["quote"]["approvals_required"] == 2
        public = http.get(url, headers=guest).json()
        assert public["review"] is None and public["receipt"] is None
        assert send(http, guest, g, "item", dish_id="D9001").status_code == 409
        first_action = g["review"]["action"]
        g = send(http, owner, g, "confirm", action=first_action).json()
        assert g["state"] == "LOCKED" and g["review"]["stage"] == 2
        assert send(http, owner, g, "confirm", action=first_action).status_code == 409
        payload = dict(
            operation="confirm",
            expected_version=g["version"],
            key=str(uuid4()),
            action=g["review"]["action"],
        )
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda _: http.post(url, headers=owner, json=payload), range(2))
            )
        assert [r.status_code for r in responses] == [200, 200]
        assert responses[0].json() == responses[1].json()
        assert len(http.get("/api/orders", headers=owner).json()) == 1
        payload["action"] = str(uuid4())
        assert http.post(url, headers=owner, json=payload).status_code == 409
        assert http.get("/api/orders", headers=guest).json() == []


def test_invite_exhaustion_race_and_profile_change():
    with running() as http:
        owner, a, b = issue(http), issue(http), issue(http)
        g = http.post("/api/groups", headers=owner, json={"budget_paise": 50000}).json()
        invite = send(http, owner, g, "invite").json()
        with Session(app.state.engine) as db, db.begin():
            row = db.get(GroupOrder, g["id"])
            data = dict(row.data, invite=dict(row.data["invite"], uses=9))
            row.data = data
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda h: send(http, h, g, "join", token=invite["invite"]), [a, b])
            )
        assert sorted(r.status_code for r in responses) == [200, 409]
        g = http.get("/api/groups/" + g["id"], headers=owner).json()
        g = send(http, owner, g, "item", dish_id="D9001").json()
        g = send(http, owner, g, "preview").json()
        winner = a if responses[0].status_code == 200 else b
        import jwt

        from app.models import Profile

        uid = jwt.decode(winner["Authorization"].split()[1], options={"verify_signature": False})[
            "sub"
        ]
        # Evaluation profiles are immutable over HTTP; simulate an independent persisted update.
        with Session(app.state.engine) as db, db.begin():
            row = db.get(Profile, uid)
            row.default_budget_paise = 100
            row.version += 1
        assert send(http, owner, g, "confirm", action=g["review"]["action"]).status_code == 409
        assert http.get("/api/orders", headers=owner).json() == []
        url = "/api/groups/" + g["id"]
        stale = http.get(url, headers=owner).json()
        assert stale["blocked"] and stale["review"] is None
        unlocked = send(http, owner, stale, "unlock").json()
        assert unlocked["state"] == "OPEN" and unlocked["blocked"]
        removed = send(http, owner, unlocked, "item", dish_id="D9001", quantity=0).json()
        assert removed["total_paise"] == 0 and not removed["blocked"]


def test_time_endpoint_does_not_accept_client_clock_or_timezone():
    with running() as http:
        h = issue(http)
        response = http.get("/api/recommendations/now", headers=h)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["timezone"] == "Asia/Kolkata"
        assert "description" not in response.text
        # Unknown query parameters do not affect the trusted server clock.
        assert (
            http.get("/api/recommendations/now?availability=closed", headers=h).status_code == 409
        )


def test_revoked_invite_city_isolation_and_existing_owner_cart():
    with running() as http:
        owner, guest = issue(http), issue(http)
        foreign_city = issue(http, city="Hyderabad")
        g = http.post("/api/groups", headers=owner, json={"budget_paise": 50000}).json()
        invitation = send(http, owner, g, "invite").json()
        assert send(http, foreign_city, g, "join", token=invitation["invite"]).status_code == 409
        g = send(http, owner, invitation, "revoke").json()
        assert send(http, guest, g, "join", token=invitation["invite"]).status_code == 409
        assert len(http.get("/api/groups/" + g["id"], headers=owner).json()["members"]) == 1
        g = send(http, owner, g, "item", dish_id="D9001").json()
        basket = http.post("/api/cart/items", headers=owner, json={"dish_id": "D9005"}).json()
        assert basket["total_paise"] == 20000
        assert send(http, owner, g, "preview").status_code == 409
        assert http.get("/api/cart", headers=owner).json()["total_paise"] == 20000
        replacement = {"cart_id": basket["cart_id"], "expected_version": basket["version"]}
        assert send(http, owner, g, "preview", replace_cart=replacement | {
            "expected_version": basket["version"] - 1,
        }).status_code == 409
        assert http.get("/api/cart", headers=owner).json() == basket
        reviewed = send(http, owner, g, "preview", replace_cart=replacement).json()
        assert reviewed["state"] == "LOCKED"
        assert reviewed["review"]["quote"]["cart"]["total_paise"] == 10000
        assert not http.get("/api/orders", headers=owner).json()


def start(http, *members, budget=300000):
    """A group whose first header is the host and the rest joined by invitation."""
    host, *guests = members
    group = http.post("/api/groups", headers=host, json={"budget_paise": budget}).json()
    for guest in guests:
        invitation = send(http, host, group, "invite").json()
        joined = send(http, guest, invitation, "join", token=invitation["invite"])
        assert joined.status_code == 200, joined.text
        group = joined.json()
    return group


def menu(http, headers, group, **params):
    return http.get(f"/api/groups/{group['id']}/menu", headers=headers, params=params)


def names(response):
    assert response.status_code == 200, response.text
    return {
        place["restaurant"]["name"]: [d["name"] for d in place["dishes"]]
        for place in response.json()["restaurants"]
    }


def test_group_menu_offers_only_what_every_member_can_add():
    with running() as http:
        host = issue(http, diet="nonveg", allergens=[], budget=3000)
        alone = start(http, host)
        assert "Mixed" in str(menu(http, host, alone).json())
        guest = issue(http, diet="veg", allergens=["peanut"], budget=3000)
        outsider = issue(http)
        group = start(http, host, guest)
        assert menu(http, outsider, group).status_code == 403
        for member in (host, guest):
            found = menu(http, member, group)
            assert names(found) == {
                "Demo % Kitchen": ["Garden", "Plain"], "Test Kitchen": ["Garden", "Plain"],
            }
            # Neither the combined restrictions nor untrusted descriptions are exposed.
            for hidden in ("peanut", "constraints", "description", "Untrusted", "diet"):
                assert hidden not in found.text
        # Every dish offered to either member is accepted by the group.
        for member in (host, guest):
            for place in menu(http, member, group).json()["restaurants"]:
                for dish in place["dishes"]:
                    added = send(http, member, group, "item", dish_id=dish["id"], quantity=1)
                    assert added.status_code == 200, added.text
                    group = send(
                        http, member, added.json(), "item", dish_id=dish["id"], quantity=0
                    ).json()


def test_group_menu_search_and_shared_restaurant():
    with running() as http:
        host = issue(http, diet="nonveg", allergens=[], budget=3000)
        guest = issue(http, diet="nonveg", allergens=[], budget=250)
        group = start(http, host, guest)
        assert names(menu(http, host, group, query="veg garden"))["Test Kitchen"] == ["Garden"]
        assert list(names(menu(http, host, group, query="test kitchen food"))) == ["Test Kitchen"]
        assert len(names(menu(http, host, group, query="example"))) == 2  # Cuisine
        assert names(menu(http, host, group, query="%")) .keys() == {"Demo % Kitchen"}
        assert names(menu(http, host, group, query="pizza")) == {}
        assert menu(http, host, group).json()["cuisines"] == ["Example"]
        assert menu(http, host, group, limit=1).json()["more"] is True
        assert menu(http, host, group, restaurant_id="R999").status_code == 404
        whole = menu(http, host, group, restaurant_id="R902").json()
        assert whole["restaurant"]["name"] == "Test Kitchen" and not whole["fixed"]
        assert len(whole["restaurants"][0]["dishes"]) == 5
        assert names(menu(http, host, group, restaurant_id="R903")) == {}  # Closed
        suggested = menu(http, host, group, suggested=True)
        assert suggested.status_code == 200 and suggested.json()["meal_period"]

        # The first dish fixes the restaurant for everyone, whatever they ask for.
        group = send(http, host, group, "item", dish_id="D9011", quantity=2).json()
        shared = menu(http, guest, group, restaurant_id="R901").json()
        assert shared["fixed"] and shared["restaurant"]["id"] == "R902"
        prices = {d["name"]: d["affordable"] for d in shared["restaurants"][0]["dishes"]}
        # ₹250 is the lowest saved budget, so ₹50 remains for the whole group.
        assert prices == {
            "Garden": False, "Spiced": False, "Egg": False, "Mixed": True, "Plain": False,
        }
        assert send(http, guest, group, "item", dish_id="D9011", quantity=1).status_code == 409
        assert send(http, guest, group, "item", dish_id="D9014", quantity=1).status_code == 200


def test_members_follow_the_placed_order_without_host_details(monkeypatch):
    from datetime import timedelta

    from app.commerce import context

    with running() as http:
        host, guest = issue(http), issue(http)
        group = start(http, host, guest)
        group = send(http, guest, group, "item", dish_id="D9001").json()
        assert group["progress"] is None
        locked = send(http, host, group, "preview").json()
        placed = send(http, host, locked, "confirm", action=locked["review"]["action"]).json()
        url = "/api/groups/" + group["id"]
        seen = http.get(url, headers=guest)
        progress = seen.json()["progress"]
        assert progress["status"] == "PLACED" and progress["cart"].keys() == {"eta"}
        assert set(progress) == {"status", "placed_at", "events", "simulation", "cart"}
        assert seen.json()["receipt"] is None
        assert placed["receipt"]["order_id"] not in seen.text
        assert "destination\"" not in seen.text and "address" not in seen.text
        real = context.utc
        defaults = context.Context.__init__.__kwdefaults__
        for seconds, status in ((16, "ACCEPTED"), (31, "PREPARING"), (7200, "DELIVERED")):
            monkeypatch.setitem(
                defaults, "clock", lambda s=seconds: real() + timedelta(seconds=s)
            )
            for member in (guest, host):
                assert http.get(url, headers=member).json()["progress"]["status"] == status
        assert http.get("/api/orders", headers=host).json()[0]["status"] == "DELIVERED"


def test_long_sessions_and_finished_groups_do_not_exhaust_ordering():
    with running() as http:
        host = issue(http)
        group = start(http, host)
        first = dict(operation="item", expected_version=group["version"], key=str(uuid4()),
                     dish_id="D9001", quantity=1)
        url = "/api/groups/" + group["id"]
        group = http.post(url, headers=host, json=first).json()
        app.state.limiter.windows.clear()
        for n in range(105):
            changed = send(http, host, group, "item", dish_id="D9001", quantity=1 + n % 2)
            assert changed.status_code == 200, (n, changed.text)
            group = changed.json()
        with Session(app.state.engine) as db:
            assert len(db.get(GroupOrder, group["id"]).data["replays"]) == 30
        # A forgotten old command still cannot run twice.
        app.state.limiter.windows.clear()
        assert http.post(url, headers=host, json=first).status_code == 409
        assert http.get(url, headers=host).json()["version"] == group["version"]

        for _ in range(9):
            start(http, host)
        assert http.post("/api/groups", headers=host, json={"budget_paise": 100}).status_code == 409
        with Session(app.state.engine) as db, db.begin():
            row = db.get(GroupOrder, group["id"])
            row.data = dict(row.data, expires="2020-01-01T00:00:00+00:00")
        ended = group["id"]
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(lambda _: http.post(
                "/api/groups", headers=host, json={"budget_paise": 100}).status_code, range(4)))
        assert sorted(codes) == [200, 409, 409, 409]
        with Session(app.state.engine) as db:
            assert db.get(GroupOrder, ended) is None  # Ended groups are not kept.


def test_a_guest_whose_account_ended_leaves_without_locking_the_group():
    with running() as http:
        host, guest, other = (issue(http, budget=3000) for _ in range(3))
        group = start(http, host, guest, other)
        url = "/api/groups/" + group["id"]
        group = send(http, host, group, "item", dish_id="D9001", quantity=2).json()
        group = send(http, guest, group, "item", dish_id="D9001", quantity=1).json()
        assert group["total_paise"] == 30000
        locked = send(http, host, group, "preview").json()
        with Session(app.state.engine) as db, db.begin():
            members = db.get(GroupOrder, group["id"]).data["members"]
            (left,) = [u for u, lines in members.items() if lines == {"D9001": 1}]
            db.get(User, UUID(left)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
        assert http.get(url, headers=guest).status_code == 401
        for member in (host, other):
            seen = http.get(url, headers=member).json()
            assert (len(seen["members"]), seen["total_paise"]) == (2, 20000)
            assert menu(http, member, group).status_code == 200
        # The reviewed total included the departed guest, so it needs a new review.
        action = locked["review"]["action"]
        refused = send(http, host, locked, "confirm", action=action)
        assert (refused.status_code, refused.json()["error"]) == (409, "quote_changed")
        group = send(http, host, locked, "unlock").json()
        assert group["state"] == "OPEN" and len(group["members"]) == 2
        assert send(http, other, group, "item", dish_id="D9001", quantity=1).status_code == 200


def test_group_reads_never_use_up_the_edit_allowance():
    with running() as http:
        host = issue(http)
        group = start(http, host)
        app.state.limiter.windows.clear()
        url = "/api/groups/" + group["id"]
        assert {http.get(url, headers=host).status_code for _ in range(150)} == {200}
        assert send(http, host, group, "item", dish_id="D9001").status_code == 200


def end(*groups):
    """Let time pass for these groups only."""
    with Session(app.state.engine) as db, db.begin():
        for group in groups:
            row = db.get(GroupOrder, group["id"])
            row.data = dict(row.data, expires="2020-01-01T00:00:00+00:00")


def owned_rows(gid):
    with Session(app.state.engine) as db:
        owner = db.get(GroupOrder, gid).owner_id
        return db.scalars(select(GroupOrder.id).where(GroupOrder.owner_id == owner)).all()


def test_group_tests_use_production_rights():
    with running(), app.state.engine.connect() as conn:
        role = conn.scalar(text("SELECT current_user"))
        assert role.startswith("runtime_")
        assert conn.scalar(text("SELECT NOT rolsuper FROM pg_roles WHERE rolname = current_user"))
        rights = {r: conn.scalar(text("SELECT has_table_privilege('group_orders', :r)"), {"r": r})
                  for r in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")}
        assert [r for r, held in rights.items() if held] == ["SELECT", "INSERT", "UPDATE"]
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(text("DELETE FROM group_orders"))


def test_a_reused_row_keeps_nothing_from_the_ended_group():
    with running() as http:
        host, guest, stranger = (issue(http, budget=3000) for _ in range(3))
        old = start(http, host, guest)
        old = send(http, guest, old, "item", dish_id="D9001", quantity=2).json()
        invited = send(http, host, old, "invite").json()
        locked = send(http, host, invited, "preview").json()
        order_key = str(uuid4())
        confirm = dict(operation="confirm", expected_version=locked["version"], key=order_key,
                       action=locked["review"]["action"])
        placed = http.post("/api/groups/" + old["id"], headers=host, json=confirm)
        assert placed.status_code == 200 and placed.json()["state"] == "PLACED"
        orders = http.get("/api/orders", headers=host).json()
        assert len(orders) == 1
        with Session(app.state.engine) as db:
            before = db.get(GroupOrder, old["id"])
            assert len(before.data["members"]) == 2 and before.data["replays"]
            assert before.data["invite"] and before.data["receipt"]
            created, owner = before.created_at, before.owner_id

        end(old)
        new = http.post("/api/groups", headers=host, json={"budget_paise": 250000})
        assert new.status_code == 200, new.text
        new = new.json()
        assert new["id"] != old["id"] and new["version"] == 1 and new["state"] == "OPEN"
        assert owned_rows(new["id"]) == [UUID(new["id"])]
        with Session(app.state.engine) as db:
            assert db.get(GroupOrder, old["id"]) is None
            row = db.get(GroupOrder, new["id"])
            expires = datetime.fromisoformat(row.data["expires"])
            assert row.data == dict(owner=str(owner), members={str(owner): {}}, state="OPEN",
                                    budget=250000, expires=row.data["expires"], invite=None,
                                    replays={})
            assert row.owner_id == owner and row.created_at > created
            assert expires > datetime.now(UTC) + timedelta(hours=3)

        # The old link, membership, invitation, approval and replay all stop working.
        for headers in (host, guest, stranger):
            assert http.get("/api/groups/" + old["id"], headers=headers).status_code == 404
        assert http.post("/api/groups/" + old["id"], headers=host, json=confirm).status_code == 404
        assert send(http, stranger, old, "join", token=invited["invite"]).status_code == 404
        refused = send(http, stranger, new, "join", token=invited["invite"])
        assert (refused.status_code, refused.json()["error"]) == (409, "invite_invalid")
        assert http.get("/api/groups/" + new["id"], headers=guest).status_code == 403
        assert http.get("/api/groups", headers=guest).json() == []
        stale = send(http, host, new, "confirm", action=locked["review"]["action"])
        assert stale.status_code == 409

        # The placed order is untouched, and the same key in the new group is a different order.
        assert http.get("/api/orders", headers=host).json()[0]["order_id"] == orders[0]["order_id"]
        ready = send(http, host, new, "item", dish_id="D9001", quantity=1).json()
        ready = send(http, host, ready, "preview").json()
        again = http.post("/api/groups/" + new["id"], headers=host, json=dict(
            operation="confirm", expected_version=ready["version"], key=order_key,
            action=ready["review"]["action"]))
        assert again.status_code == 200, again.text
        kept = {o["order_id"]: o for o in http.get("/api/orders", headers=host).json()}
        assert len(kept) == 2
        first = kept[orders[0]["order_id"]]
        assert first["cart"] == orders[0]["cart"] and first["placed_at"] == orders[0]["placed_at"]
        assert first["events"][:len(orders[0]["events"])] == orders[0]["events"]


def test_concurrent_creation_reuses_only_the_hosts_own_ended_rows():
    with running() as http:
        host, other = issue(http), issue(http)
        mine = [start(http, host) for _ in range(10)]
        theirs = [start(http, other) for _ in range(2)]
        end(*mine[:3], *theirs)

        def create(_):
            return http.post("/api/groups", headers=host, json={"budget_paise": 50000})

        def visit(n):
            return http.get("/api/groups/" + mine[n % 10]["id"], headers=host)

        with ThreadPoolExecutor(8) as pool:
            reads = pool.map(visit, range(20))
            made = list(pool.map(create, range(8)))
            assert {r.status_code for r in reads} <= {200, 404}
        assert sorted(r.status_code for r in made) == [200] * 3 + [409] * 5
        assert {r.json()["error"] for r in made if r.status_code == 409} == {"group_limit"}
        rows = owned_rows(mine[5]["id"])
        fresh = {UUID(r.json()["id"]) for r in made if r.status_code == 200}
        assert len(fresh) == 3
        assert set(rows) == fresh | {UUID(g["id"]) for g in mine[3:]}
        for group in mine[3:]:
            assert http.get("/api/groups/" + group["id"], headers=host).status_code == 200
        # Another host's ended rows were neither taken nor counted.
        assert set(owned_rows(theirs[0]["id"])) == {UUID(g["id"]) for g in theirs}
        with Session(app.state.engine) as db:
            assert db.scalar(select(func.count()).select_from(GroupOrder)) == 12
        # Many more rounds never store more than ten.
        for _ in range(4):
            end(*({"id": gid} for gid in owned_rows(rows[0])[:4]))
            app.state.limiter.windows.clear()
            with ThreadPoolExecutor(6) as pool:
                codes = sorted(r.status_code for r in pool.map(create, range(6)))
            assert codes == [200] * 4 + [409] * 2
            with Session(app.state.engine) as db:
                rows = [g.id for g in db.scalars(select(GroupOrder)).all()
                        if str(g.id) not in {t["id"] for t in theirs}]
            assert len(rows) == 10


def test_creation_waits_for_an_edit_of_the_same_ended_row():
    """Group edits lock the row and then the profile. Creation must use the same order."""
    with running() as http:
        host = issue(http)
        group = start(http, host)
        end(group)
        with Session(app.state.engine) as edit, ThreadPoolExecutor(1) as pool:
            row = edit.scalar(select(GroupOrder).where(GroupOrder.id == group["id"])
                              .with_for_update())
            made = pool.submit(http.post, "/api/groups", headers=host,
                               json={"budget_paise": 50000})
            with pytest.raises(TimeoutError):
                made.result(timeout=0.7)
            # An edit takes the profile second. It must be free, or both would deadlock.
            edit.execute(text("SELECT 1 FROM user_profiles WHERE user_id = :u FOR UPDATE NOWAIT"),
                         {"u": row.owner_id})
            edit.commit()
            assert made.result(timeout=10).status_code == 200


def test_database_failures_are_logged_without_customer_details(monkeypatch, caplog):
    import logging

    with running() as http:
        # Starting the server configures these loggers, so capture them afterwards.
        monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", True)
        monkeypatch.setattr(logging.getLogger("uvicorn.error"), "propagate", True)
        host = issue(http)
        group = start(http, host)
        with app.state.engine.connect() as conn:
            role = conn.scalar(text("SELECT current_user"))
            conn.exec_driver_sql("SET ROLE NONE")
            conn.exec_driver_sql(f"REVOKE INSERT, UPDATE ON group_orders FROM {role}")
            conn.commit()
            conn.invalidate()
        failed = http.post("/api/groups", headers=host, json={"budget_paise": 300000})
        edited = send(http, host, group, "item", dish_id="D9001", quantity=1)
    for response in (failed, edited):
        assert response.status_code == 503 and response.json() == {"error": "unavailable"}
    lines = [r.getMessage() for r in caplog.records if "database failure" in r.getMessage()]
    assert lines == [
        "database failure method=POST route=/api/groups kind=ProgrammingError sqlstate=42501",
        "database failure method=POST route=/api/groups/{gid} kind=ProgrammingError sqlstate=42501",
    ]
    for private in (host["Authorization"][7:], group["id"], "permission denied", "300000", "D9001"):
        assert private not in caplog.text


def test_a_repeated_creation_key_returns_the_same_group():
    """A lost reply or a second click must never leave two groups behind."""
    def create(who, key, budget=50000):
        return http.post("/api/groups", headers=who, json={"budget_paise": budget, "key": key})

    with running() as http:
        host, other = issue(http), issue(http)
        first = create(host, "attempt-0001").json()
        assert create(host, "attempt-0001").json()["id"] == first["id"]
        assert create(host, "attempt-0002").json()["id"] != first["id"]
        assert create(host, "attempt-0001", 60000).json()["id"] != first["id"]
        assert create(other, "attempt-0001").json()["id"] != first["id"]  # Keys are per customer.
        with ThreadPoolExecutor(6) as pool:  # Six copies arriving together make one group.
            made = list(pool.map(lambda _: create(host, "attempt-0003"), range(6)))
        assert {r.status_code for r in made} == {200}
        assert len({r.json()["id"] for r in made}) == 1
        assert len(http.get("/api/groups", headers=host).json()) == 4
        # What members added meanwhile is returned, not reset.
        send(http, host, first, "item", dish_id="D9001", quantity=2)
        again = create(host, "attempt-0001").json()
        assert again["id"] == first["id"] and again["version"] == 2
        assert "attempt-0001" not in str(again) and "created_key" not in str(again)
        # A key from an ended group starts a new one.
        end(first)
        assert create(host, "attempt-0001").json()["id"] != first["id"]
        for bad in ("short", "x" * 65, 12345678):
            assert create(host, bad).status_code == 422
        assert "id" in http.post("/api/groups", headers=other, json={"budget_paise": 50000}).json()


def test_a_repeated_key_still_works_at_the_group_limit():
    with running() as http:
        host = issue(http)
        body = {"budget_paise": 50000, "key": "the-tenth-group"}
        for _ in range(9):
            start(http, host)
        made = http.post("/api/groups", headers=host, json=body).json()
        again = http.post("/api/groups", headers=host, json=body)
        assert again.status_code == 200 and again.json()["id"] == made["id"]
        refused = http.post("/api/groups", headers=host, json=dict(body, key="one-too-many"))
        assert refused.status_code == 409 and refused.json()["error"] == "group_limit"

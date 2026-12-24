from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy.orm import Session

from app.main import app
from app.models import GroupOrder
from mcp_smoke import issue, running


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

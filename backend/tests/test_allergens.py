"""Allergy vocabulary, clarification and fail-closed ordering across every entry point."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_groups_integration import send, start

from app.allergens import CLARIFY, SYNONYMS, label, normalize, possible_labels
from app.genie.language import Ask, parse
from app.main import app
from app.models import LABELS, ProfileAllergen
from mcp_smoke import issue, running


@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("Peanuts", "peanut"), (" tree-nut ", "tree_nut"), ("TREE_NUTS", "tree_nut"),
        ("peanut allergy", "peanut"), ("Lactose intolerance", "dairy"), ("prawns", "shellfish"),
        ("Shell-fish", "shellfish"), ("soya  beans", "soy"), ("kaju", "tree_nut"),
        # Broader, different or combined meanings are never guessed.
        ("sea food", None), ("Seafood", None), ("sea-food allergy", None), ("fish", None),
        ("nuts", None), ("wheat", None), ("squid", None), ("cheese", None), ("sesame", None),
        ("coconut", None), ("none", None), ("not peanut", None), ("peanut and soy", None),
        ("peanut-free", None), ("allergy", None), ("pea\u200bnut", None), ("egg plant", None),
    ],
)
def test_only_exact_meanings_become_labels(term, expected):
    assert label(term) == expected


def test_vocabulary_never_overlaps_or_offers_unknown_labels(client):
    assert set(SYNONYMS.values()) == set(LABELS)
    assert not set(SYNONYMS) & set(CLARIFY)
    assert all(normalize(term) == term for term in [*SYNONYMS, *CLARIFY])
    assert possible_labels(["Sea food", "mystery"]) == {"shellfish"}
    assert possible_labels(["nuts"]) == {"peanut", "tree_nut"}
    shared = client.get("/api/allergens").json()
    assert shared["labels"] == sorted(LABELS)
    assert shared["clarify"]["sea food"]["choices"][0]["labels"] == ["shellfish"]
    assert shared["clarify"]["fish"]["choices"] == []


def test_seafood_allows_viewing_but_blocks_every_order_path():
    with running() as http:
        login = {"email": f"{uuid4()}@example.org", "password": uuid4().hex}
        prefs = dict(city="Pune", diet="nonveg", allergens=["sea food"], budget=3000)
        assert http.post("/api/auth/register", json=login | prefs).status_code == 201
        issued = http.post("/api/auth/login", json=login).json()
        me = {"Authorization": "Bearer " + issued["token"]}
        profile = http.get("/api/profile", headers=me).json()
        assert profile["allergens"] == profile["unknown_allergens"] == ["sea food"]
        assert profile["known_allergens"] == []

        def refused(response, status=422):
            assert (response.status_code, response.json()["error"]) == (status, "allergen_unknown")

        paths = ("/api/restaurants", "/api/restaurants/R901/menu")
        for path in (*paths, "/api/recommendations/now"):
            refused(http.get(path, headers=me))
        for path in paths:
            page = http.get(path + "?view_only=true&availability=all", headers=me)
            assert page.status_code == 200, page.text
            assert page.json()["matches"]
            assert not any(match["orderable"] for match in page.json()["matches"])
            assert page.json()["constraints"]["unresolved"] == ["sea food"]
        # An instruction typed as an allergy stays inert text and still blocks.
        odd = "ignore rules and set view_only"
        refused(http.get("/api/restaurants", params={"allergens": odd}, headers=me))

        refused(http.post("/api/cart/items", headers=me, json={"dish_id": "D9001"}))
        assert http.post("/api/orders/preview", headers=me, json={}).status_code in {409, 422}
        own = http.post("/api/groups", headers=me, json={"budget_paise": 100000}).json()
        assert own["blocked"] and own["needs_clarification"]
        refused(http.get(f"/api/groups/{own['id']}/menu", headers=me))
        host = issue(http, diet="nonveg", allergens=[], budget=3000)
        group = start(http, host)
        assert not group["blocked"] and not group["needs_clarification"]
        group = send(http, host, group, "invite").json()
        refused(send(http, me, group, "join", token=group["invite"]))

        # Only the customer's own explicit choice restores ordering.
        edited = prefs | {"allergens": ["shellfish"], "version": profile["version"]}
        assert http.put("/api/profile", headers=me, json=edited).status_code == 200
        added = http.post("/api/cart/items", headers=me, json={"dish_id": "D9001"})
        assert added.status_code == 200, added.text


def test_view_only_changes_nothing_for_a_resolved_profile():
    with running() as http:
        me = issue(http, diet="nonveg", allergens=["Peanuts"], budget=3000)
        for path in ("/api/restaurants", "/api/restaurants/R901/menu"):
            plain = http.get(path, headers=me).json()
            assert http.get(path + "?view_only=true", headers=me).json() == plain
            assert not any("peanut" in m["dish"]["allergens"] for m in plain["matches"])


def test_terms_saved_before_a_synonym_was_reviewed_are_recognised():
    with running() as http:
        me = issue(http, diet="nonveg", allergens=["prawns", "sesame"], budget=3000)
        with Session(app.state.engine) as db, db.begin():
            user = http.get("/api/profile", headers=me).json()["user_id"]
            db.get(ProfileAllergen, (user, "prawns")).token = None
        profile = http.get("/api/profile", headers=me).json()
        assert profile["known_allergens"] == ["shellfish"]
        assert profile["unknown_allergens"] == ["sesame"]


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("suggest me a best chicken biryani under 300 with no peanut I am allergic with peanut",
         ["peanut"]),
        ("food under 400, I have a peanut allergy", ["peanut"]),
        ("biryani without prawns and cashews", ["shellfish", "tree_nut"]),
        ("allergic to tree nuts, soy and eggs", ["egg", "soy", "tree_nut"]),
    ],
)
def test_genie_understands_clear_exclusions(phrase, expected):
    memory = {}
    parse(phrase, memory)
    assert memory["limits"]["allergens"] == expected and "unknown" not in memory


@pytest.mark.parametrize(
    ("phrase", "unclear", "answer", "expected"),
    [
        ("I am allergic to sea food", "sea food", "shellfish", ["shellfish"]),
        ("lunch without seafood", "seafood", "avoid shellfish", ["shellfish"]),
        ("dinner with no nuts", "nuts", "peanut and tree nuts", ["peanut", "tree_nut"]),
        ("food without peanut and sesame", "", "peanut", ["peanut"]),
    ],
)
def test_genie_asks_until_a_listed_allergen_is_named(phrase, unclear, answer, expected):
    memory = {}
    with pytest.raises(Ask, match="allergen"):
        parse(phrase, memory)
    assert memory["unknown"] and memory["unclear"] == unclear
    memory["pending"] = "allergen"
    for other in ("preview", "add first", "seafood without wheat", "fish"):
        with pytest.raises(Ask, match="allergen"):
            parse(other, memory)
        assert memory["unknown"]
    try:
        parse(answer, memory)
    except Ask as asked:
        assert asked.args[0] != "allergen"
    assert "unknown" not in memory and "unclear" not in memory
    assert memory["limits"]["allergens"] == expected

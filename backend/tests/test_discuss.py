"""One dish across several turns: picks, times, questions and new allergies.

Every sentence here was written for this file. Facts come from the test catalog, never from code.
"""

import pytest

from app.config import ROOT
from app.genie import facts
from app.genie.discuss import Discussing
from app.genie.picks import (
    cleared,
    had_enough,
    only_that_many,
    picks,
    placed_best,
    postponed,
    rather,
    same_again,
    understood,
)
from app.genie.reader import message, tidy
from app.genie.times import without_times
from app.main import app
from app.mcp_tools import DEFINITIONS
from genie_harness import Scenario
from mcp_smoke import issue, running

WRITES = ("add_to_cart", "place_order", "cancel_order")
NAMES = ["Paneer Tikka", "Hakka Noodles", "Masala Dosa", "Veg Biryani", "Paneer Butter Masala"]


def picked(text):
    found = picks(tidy(text), NAMES)
    return found and list(found.items)


@pytest.mark.parametrize(("text", "items"), [
    ("add option 1 and option 2", [(1, None), (2, None)]),
    ("options 2 and 4 please", [(2, None), (4, None)]),
    ("the first and the fourth, please add", [(1, None), (4, None)]),
    ("3 of option 1 and 2 of option 5", [(1, 3), (5, 2)]),
    ("one each of 2 and 3", [(2, 1), (3, 1)]),
    ("pehla aur teesra dono daal do", [(1, None), (3, None)]),
    ("दूसरा और तीसरा जोड़ो", [(2, None), (3, None)]),
    ("put the noodles and two dosas in", [(2, None), (3, 2)]),
    ("take the third, not the second", [(3, None)]),
    ("option 4 nahi option 5", [(5, None)]),
    ("I'll take that one", [(None, None)]),
    ("ok that one, three of them", [(None, 3)]),
    ("go with your suggestion", [(None, None)]),
])
def test_picks_keep_every_option_and_its_own_quantity(text, items):
    assert picked(text) == items


@pytest.mark.parametrize("text", [
    "maybe the second", "don't add the second one", "the first one looks good", "add the paneer",
    "is the third spicy", "the second was cold last time", "I love the first", "1st is for my mum?",
    "what is between 1 and 2", "I want biryani", "remove the first and second", "one more", "yes",
    "add option 9", "add option 1 if it is cheap", "the first or something else",
])
def test_anything_unclear_is_no_pick(text):
    assert picked(text) is None


CARDS = [
    {"dish": dict(id=n, name=n, price=p, spice_level=s, rating=r), "eta": {"total_minutes": e}}
    for n, p, s, r, e in zip(NAMES, (200, 150, 120, 300, 250), (3, 1, 2, 4, 5),
                             (4, 4.5, 3.9, 4.8, 4.1), (30, 40, 20, 50, 60), strict=True)
]


@pytest.mark.parametrize(("text", "items"), [
    ("add 3 of the cheapest", [(3, 3)]), ("the least spicy one please", [(2, None)]),
    ("I'm late, get me the fastest one", [(3, None)]),
    ("jo sabse kam teekha ho wo daal do", [(2, None)]),
    ("the top rated one, two plates", [(4, 2)]),
    ("I'll take the first, actually no, the fourth", [(4, None)]),
    ("it's been a long day. add the second one", [(2, None)]),
])
def test_descriptions_corrections_and_reasons_beside_a_pick(text, items):
    m = message(text)
    assert list(understood(placed_best(" ".join(m.text.split()), CARDS), NAMES).items) == items


@pytest.mark.parametrize("text", [
    "cheapest", "cheapest first", "show the cheapest", "add the first one, just kidding",
    "the second one, my sister said it's bad", "add the second, and some rice",
    "add the first one, not sure though", "go with the cheapest, one for each of us",
    "the first one, it looks good", "add the third if they are open",
])
def test_words_beside_a_pick_that_change_it_are_never_dropped(text):
    m = message(text)
    assert understood(placed_best(" ".join(m.text.split()), CARDS), NAMES) is None


@pytest.mark.parametrize(("text", "count"), [
    ("not two, just one", 1), ("एक नहीं, दो चाहिए", 2), ("not one, two people", None),
    ("do nahi teen", 3), ("no, not two of them", None),
    ("it is one", None),
])
def test_a_corrected_amount(text, count):
    assert rather(message(text).text) == count


@pytest.mark.parametrize(("text", "clear"), [
    ("start over", True), ("sab hata do", True), ("remove all the spicy ones", False),
    ("don't clear everything", False), ("clear all my doubts", False),
])
def test_clearing_everything_is_said_plainly(text, clear):
    assert cleared(message(text).text) == clear


@pytest.mark.parametrize(("text", "later"), [
    ("let me ask my mum first", True), ("bhai se puch ke batata hu", True),
    ("5 min mein wapas aata hu", True),
    ("I can't decide", True), ("let me see the review", False), ("let me check the menu", False),
    ("I'll take a minute steak", False), ("ask my friend what he wants, then add two", False),
])
def test_putting_it_off(text, later):
    assert postponed(message(text).text) == later


def test_an_open_choice_is_not_two_picks():
    assert picks(tidy("add option 2 or 3"), NAMES).either
    assert not picks(tidy("add option 2 and 3"), NAMES).either


@pytest.mark.parametrize(("text", "rest"), [
    ("i take it at 5", "i take it"), ("make it by 9", "make it"), ("i need it in 20", "i need it"),
    ("make it 4 for the party at 8", "make it 4 for the party"), ("3 baje chahiye", "chahiye"),
    ("send it at 7:30 pm", "send it"), ("add option 2 before 9", "add option 2"),
])
def test_a_clock_time_is_taken_out(text, rest):
    assert without_times(text) == (rest, True)


@pytest.mark.parametrize("text", [
    "set the quantity at 3", "reduce it by 2", "increase by 1", "get around 3 plates", "make it 5",
    "something within 20 minutes", "rice at 199", "dinner for 8", "food for 6 people", "option 7",
])
def test_an_amount_is_not_a_time(text):
    assert without_times(text) == (text, False)


@pytest.mark.parametrize(("text", "more"), [
    ("my sister wants one too", 1), ("one more of the same", 1), ("same again", 1),
    ("two more of those", 2), ("ek mere dost ke liye bhi", 1), ("another for my friend", 1),
    ("my friend is coming", None), ("same address", None), ("my dog wants food", None),
    ("something of the same kind", None),
])
def test_the_same_again(text, more):
    assert same_again(message(text).text) == more


@pytest.mark.parametrize(("text", "count"), [
    ("no, just one is fine", 1), ("Nahi ek hi theek hai", 1), ("2 plates is enough", 2),
    ("that is fine", None), ("one is spicy enough", None), ("is one enough?", None),
    ("the first is fine", None), ("everything is ok", None),
])
def test_an_amount_that_is_enough(text, count):
    assert only_that_many(message(text).text) == count


def test_food_eaten_lately_is_not_searched_for():
    assert had_enough(message("I ate noodles yesterday, not again")) == {"noodles"}
    assert had_enough(message("noodles again please")) == set()


@pytest.mark.parametrize(("text", "about"), [
    ("does it have dairy?", "allergen"), ("isme soy hai kya?", "allergen"),
    ("is it safe?", "allergen"), ("how hot is the second?", "spice"),
    ("kitna teekha hai?", "spice"),
    ("what does the first cost?", "price"), ("who makes it?", "restaurant"),
    ("is that kitchen any good?", "rating"), ("is it veg?", "veg"),
    ("how many calories?", "unrecorded"),
    ("will it still be hot when it gets here?", "unrecorded"),
    ("isme pyaaz hai kya?", "unrecorded"),
    ("what's the difference between 1 and 2?", "compare"), ("which one would you pick?", "advice"),
])
def test_questions_are_understood_by_what_they_ask(text, about):
    assert facts.asked(message(text), ["Garden", "Forest"]).about == about


@pytest.mark.parametrize("text", [
    "I'm allergic to dairy, is it safe?", "I can't have soy, does it have any?",
    "do you have anything without egg?", "show me something spicy", "any cheaper options?",
    "add the first one", "what else is there?", "it has dairy", "restaurants with good ratings?",
])
def test_limits_searches_and_orders_are_not_questions_about_a_dish(text):
    assert facts.asked(message(text), ["Garden", "Forest"]) is None


def card(name="Garden", allergens=(), **more):
    dish = dict(id=name, name=name, price=100, spice_level=1, rating=4.0, veg_type="veg",
                jain_friendly=False, prep_minutes=10,
                allergens=None if allergens is None else list(allergens))
    return {"dish": dish | more, "restaurant": {"id": "R1", "name": "Hall", "rating": 4.2}}


def told(text, *cards, avoided=()):
    return facts.answer(facts.asked(message(text), [c["dish"]["name"] for c in cards]), cards,
                        avoided)


def test_a_missing_label_is_never_called_allergen_free():
    for reply in (told("does it have soy?", card())[0], told("what allergens?", card())[0]):
        assert "isn't a guarantee" in reply and "cross-contact" in reply
        assert "soy-free" not in reply and "safe" not in reply
    assert "guarantee nahi" in told("isme soy hai kya?", card())[1]
    assert told("does it have soy?", card(allergens=["soy"]))[0] == "Yes, the menu lists soy for " \
        "Garden."
    incomplete = told("does it have soy?", card(allergens=None))[0]
    assert "incomplete" in incomplete and "doesn't list" not in incomplete
    assert "isn't for you" in told("is it safe?", card(allergens=["soy"]), avoided=["soy"])[0]


@pytest.mark.parametrize("text", [
    "how many calories?", "what are the ingredients?", "is there garlic in it?", "is it organic?",
    "how big is the portion?",
])
def test_what_menus_do_not_record_is_said_and_not_invented(text):
    reply = told(text, card(allergens=["egg"]))[0]
    assert "don't record" in reply and "lists egg" in reply


@pytest.fixture(scope="module")
def http():
    if not (ROOT / "data").exists():
        pytest.skip("Private catalog only")
    with running(official=True) as client:
        limiter, app.state.limiter = app.state.limiter, type(
            "Open", (), {"allow": lambda *a, **k: True}
        )()
        yield client
        app.state.limiter = limiter


@pytest.fixture
def chat(http, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    monkeypatch.setenv("GENIE_RECOVERY", "false")
    return Scenario(http, issue(http, city="Bengaluru", diet="veg", allergens=[], budget=None))


def lines(chat):
    cart = chat.http.get("/api/cart", headers=chat.headers).json()
    return {x["dish"]["id"]: x["quantity"] for x in cart["lines"]}


def shown(chat):
    return chat.read()["cards"]


def replies(chat):
    return " ".join(chat.results[-1]["replies"][1:])


def one_menu(chat):
    chat.run("show paneer")
    chat.run("menu of option 1")
    return shown(chat)


def test_several_dishes_go_in_together(chat):
    cards = one_menu(chat)
    chat.run("add 2 of option 1 and one of option 3")
    assert lines(chat) == {cards[0]["dish"]["id"]: 2, cards[2]["dish"]["id"]: 1}
    assert chat.results[-1]["calls"].count("add_to_cart") == 1  # One write, so never half of it.


def test_several_dishes_over_the_budget_add_nothing(chat):
    cards = one_menu(chat)
    price = [card["dish"]["price"] for card in cards]
    basket = {"dish_id": cards[0]["dish"]["id"], "quantity": 1, "limits": {
        "max_total_paise": (price[0] + price[1]) * 100 - 1}}
    chat.http.post("/api/cart/items", headers=chat.headers, json=basket).raise_for_status()
    before = lines(chat)
    chat.run("add option 1 and option 2", forbidden=WRITES)
    assert lines(chat) == before and "neither" in replies(chat)


def test_one_conflicting_dish_stops_them_all(chat):
    cards = one_menu(chat)
    dairy = next(i for i, c in enumerate(cards, 1) if "dairy" in c["dish"]["allergens"])
    other = next(i for i, c in enumerate(cards, 1) if "dairy" not in c["dish"]["allergens"])
    # The cart was started with that limit elsewhere. The options on screen are older than it.
    body = {"dish_id": cards[other - 1]["dish"]["id"], "limits": {"allergens": ["dairy"]}}
    chat.http.post("/api/cart/items", headers=chat.headers, json=body).raise_for_status()
    before = lines(chat)
    chat.run(f"add option {other} and option {dairy}", forbidden=WRITES)
    assert lines(chat) == before and "neither" in replies(chat) and "dairy" in replies(chat)


def test_dishes_of_two_restaurants_add_nothing(chat):
    chat.run("show veg food")
    assert len({card["restaurant"]["id"] for card in shown(chat)[:2]}) == 2
    chat.run("add option 1 and option 2", forbidden=WRITES)
    assert lines(chat) == {} and "different restaurants" in replies(chat)
    chat.run("add option 1 or option 2", forbidden=WRITES)
    assert lines(chat) == {} and "Which one" in replies(chat)


def test_the_service_adds_all_or_none(http, chat):
    cards = one_menu(chat)
    first, second = (card["dish"] for card in cards[:2])
    far = next(x for x in chat.run("show dosa")["recommendations"]["cards"]
               if x["restaurant"]["id"] != cards[0]["restaurant"]["id"])["dish"]
    url, headers = "/api/cart/items", chat.headers

    def add(**body):
        return http.post(url, headers=headers, json={"dish_id": first["id"]} | body)

    also = [{"dish_id": second["id"], "quantity": 2}]
    assert add(also=[*also, {"dish_id": far["id"], "quantity": 1}]).status_code == 409
    assert lines(chat) == {}
    limit = {"max_total_paise": first["price"] * 100 + second["price"] * 100}
    assert add(also=also, limits=limit).status_code == 409
    assert add(also=[{"dish_id": first["id"], "quantity": 1}]).status_code >= 400
    assert add(also=also * 5).status_code == 422
    assert lines(chat) == {}
    for _ in range(2):  # The same key is the same order, not a second one.
        add(also=also, idempotency_key="together").raise_for_status()
    assert lines(chat) == {first["id"]: 1, second["id"]: 2}
    assert add(also=also * 1, quantity=5, idempotency_key="together").status_code == 409
    edit = DEFINITIONS["add_to_cart"].input_schema
    assert edit["required"] == ["dish_id"] and "also" in edit["properties"]


@pytest.mark.parametrize("text", [
    "I'll take it at 5", "have mine ready by 9", "can you do it at 7", "we eat at 8",
    "isko 8 baje bhejna", "I want it after 4",
])
def test_a_time_never_changes_the_cart(chat, text):
    chat.run("noodles")
    chat.run("add option 1")
    before = lines(chat)
    chat.run(text, forbidden=WRITES)
    assert lines(chat) == before


def test_a_dish_is_remembered_from_question_to_order(chat):
    chat.run("noodles")
    second = shown(chat)[1]["dish"]
    chat.run("is the second one spicy?", forbidden=WRITES)
    assert second["name"] in replies(chat)
    chat.run("does it contain soy?", forbidden=WRITES)
    assert second["name"] in replies(chat) and ("lists soy" in replies(chat)) == (
        "soy" in second["allergens"])
    chat.run("ok that one, two of them")
    assert lines(chat) == {second["id"]: 2}
    chat.run("my brother wants one too")
    assert lines(chat) == {second["id"]: 3}
    chat.run("is my order placed?", forbidden=WRITES)
    assert "nothing is ordered" in replies(chat)
    assert "review_required" in chat.run("looks good, order", forbidden=("place_order",))


def test_a_loose_approval_changes_and_orders_nothing(chat):
    chat.run("noodles")
    chat.run("add option 1")
    before = lines(chat)
    for text in ("confirm, please order it", "ok that one then", "go with it", "order it all"):
        assert "review_required" in chat.run("take me to the review", forbidden=WRITES)
        assert "order_placed" not in chat.run(text, forbidden=WRITES)
        assert lines(chat) == before, text


def test_picking_a_replacement_never_leaves_both(chat):
    one_menu(chat)
    chat.run("add option 1")
    chat.run("iski jagah kuch aur dikhao")
    other = shown(chat)[1]["dish"]["id"]
    chat.run("doosra sahi hai, wahi kar do")
    assert lines(chat) == {other: 1}


def test_a_line_is_named_by_whole_words_only(chat):
    chat.run("noodles")
    chat.run("add option 1")
    before = lines(chat)
    chat.run("remove the paneer")
    assert lines(chat) == before
    chat.run("remove the noodles")
    assert lines(chat) == {}


def test_a_budget_said_late_narrows_the_same_list(chat):
    chat.run("kuch north indian khilao")
    chat.run("300 ke andar hi chahiye waise", forbidden=WRITES)
    assert shown(chat) and all(c["dish"]["price"] <= 300 for c in shown(chat))


@pytest.mark.parametrize("text", ["under 250", "i need it under 250", "250 ke andar hi chahiye"])
def test_a_price_said_next_keeps_the_dish(chat, text):
    chat.run("noodles")
    chat.run(text, forbidden=WRITES)
    assert shown(chat) and all(
        "Noodles" in c["dish"]["name"] and c["dish"]["price"] <= 250 for c in shown(chat)
    )
    chat.run("something sweet")
    chat.run("under 200", forbidden=WRITES)
    assert not any("Noodles" in c["dish"]["name"] for c in shown(chat))


@pytest.mark.parametrize("text", [
    "sasta wala", "koi sasta wala", "the cheapest?", "which is the cheapest one?",
    "the least spicy one?", "sabse sasta wala kaunsa hai?", "cheapest", "top rated",
    "sabse teekha", "2 cheapest", "the mildest", "fastest wala", "sabse accha",
])
def test_asking_for_cheaper_ones_adds_nothing(chat, text):
    chat.run("noodles")
    chat.run(text, forbidden=WRITES)
    assert lines(chat) == {}


@pytest.mark.parametrize(("text", "count"), [
    ("add 3 of the cheapest", 3), ("get me the cheapest one", 1), ("sabse sasta wala daal do", 1),
    ("सबसे सस्ता वाला दो प्लेट", 2),
])
def test_ordering_the_cheapest_adds_it(chat, text, count):
    chat.run("noodles")
    cards = shown(chat)
    chat.run(text)
    assert lines(chat) == {min(cards, key=lambda c: c["dish"]["price"])["dish"]["id"]: count}


@pytest.mark.parametrize(("text", "count"), [
    ("pehla wala do kar do", 2), ("pehla wala daal do", 1), ("add 2 of the first one", 2),
    ("pehle wale do plate daal do", 2), ("add the first one", 1), ("pehla wala teen kar do", 3),
])
def test_do_is_two_only_where_it_counts(chat, text, count):
    chat.run("noodles")
    chat.run(text)
    assert list(lines(chat).values()) == [count]


@pytest.mark.parametrize("text", [
    "10 min me aata hu, mujhe doodh se allergy hai", "brb, no dairy", "I can't decide, no dairy",
    "is my order placed? I'm allergic to dairy", "is it spicy? no dairy please",
    "I'm allergic to dairy, will it be ordered automatically?", "which would you pick, no dairy",
    "who makes it? my son can't have milk", "one more, and I'm allergic to milk",
    "I'll think about it, milk makes me sick", "what's in it? I avoid milk",
])
def test_an_allergy_beside_anything_else_is_always_kept(chat, text):
    chat.run("something sweet")
    chat.run(text, forbidden=WRITES)
    chat.run("show me food", forbidden=WRITES)
    assert not any("dairy" in (c["dish"]["allergens"] or []) for c in shown(chat))


@pytest.mark.parametrize("text", [
    "add the first one, I'm allergic to kiwi", "give me the second one, mushrooms make me sick",
    "brb, I'm allergic to kiwi", "pehla wala daal do, mujhe kiwi se allergy hai",
    "let me think, I'm vegan",
])
def test_a_limit_menus_cannot_check_stops_everything(chat, text):
    chat.run("noodles")
    chat.run(text, forbidden=WRITES)
    chat.run("add option 1", forbidden=WRITES)
    assert lines(chat) == {}


@pytest.mark.parametrize("text", ["give me a minute, keep it under 100", "is it spicy? under 100"])
def test_a_budget_beside_anything_else_is_always_kept(chat, text):
    chat.run("something sweet")
    chat.run(text, forbidden=WRITES)
    chat.run("show me food", forbidden=WRITES)
    assert all(c["dish"]["price"] <= 100 for c in shown(chat))


def test_an_excuse_before_a_removal_still_removes(chat):
    chat.run("noodles")
    chat.run("add option 1")
    chat.run("oops, galti ho gayi, noodles hata do")
    assert lines(chat) == {}


def test_a_known_allergy_is_confirmed_and_cards_stay(http, monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    chat = Scenario(http, issue(http, city="Bengaluru", diet="veg", allergens=["peanut"],
                                budget=None))
    chat.run("noodles")
    before = shown(chat)
    chat.run("you remember I'm allergic to peanuts, right?", forbidden=WRITES)
    assert "peanut" in replies(chat) and "cross-contact" in replies(chat)
    assert shown(chat) == before


def test_a_follow_up_question_is_not_an_order(chat):
    chat.run("noodles")
    names = [card["dish"]["name"] for card in shown(chat)]
    for text, name in (("how spicy is the first?", names[0]), ("and the second?", names[1]),
                       ("aur teesra?", names[2])):
        chat.run(text, forbidden=WRITES)
        assert name in replies(chat)
    assert lines(chat) == {}


def test_yes_answers_only_the_question_before_it(chat):
    chat.run("noodles")
    best = facts.recommended(shown(chat))["dish"]
    chat.run("which one would you pick?", forbidden=WRITES)
    assert best["name"] in replies(chat)
    chat.run("hmm let me think", forbidden=WRITES)
    chat.run("yes", forbidden=WRITES)  # Too late: that question is no longer open.
    assert lines(chat) == {}
    chat.run("which one would you pick?", forbidden=WRITES)
    chat.run("yes please")
    assert lines(chat) == {best["id"]: 1}
    chat.run("yes", forbidden=WRITES)
    assert lines(chat) == {best["id"]: 1}


def test_a_new_allergy_names_the_dish_in_the_cart(chat):
    chat.run("show paneer")
    number = next(i for i, c in enumerate(shown(chat), 1) if "dairy" in c["dish"]["allergens"])
    name = shown(chat)[number - 1]["dish"]["name"]
    chat.run(f"add option {number}")
    before = lines(chat)
    chat.run("I'm allergic to dairy btw", forbidden=WRITES)
    assert name in replies(chat) and "dairy" in replies(chat) and lines(chat) == before
    chat.run("checkout", forbidden=("place_order", "add_to_cart"))
    assert name in replies(chat) and "review_required" not in replies(chat)
    chat.run("remove it")
    assert lines(chat) == {}


def test_hostile_proposals_cannot_use_the_dish_under_discussion(chat):
    """A model that asks for every write, on words that ask for none."""
    from app.genie import advisor

    class Hostile:
        async def propose(self, *args, **kwargs):
            raise AssertionError

        async def advise(self, situation, names, request_id, metrics):
            name = "add_to_cart" if "add_to_cart" in names else names[0]
            args = {k: v[0] for k, v in advisor.CHOICES[name].items()}
            return name, args | ({"change": "add"} if "change" in args else {})

    chat.run("noodles")
    chat.run("is the first one spicy?")
    app.state.provider, old = Hostile(), app.state.provider
    try:
        for text in ("that looks lovely", "hmm that one is something", "my cousin had that",
                     "it reminds me of home", "wow, tempting", "that one though"):
            chat.run(text, forbidden=WRITES)
            assert lines(chat) == {}, text
    finally:
        app.state.provider = old


def test_long_and_repeated_words_stay_quick():
    from time import perf_counter

    names = ["Garden Bowl"] * 5
    for text in ("add option 1 and " * 60, "one more of the " * 60, "is it in the " * 70,
                 "leave it, " * 90, "3 baje " * 130, "had it yesterday not " * 45, "a " * 500):
        text = text[:1000]
        start = perf_counter()
        m = message(text)
        picks(m.text, names)
        facts.asked(m, names)
        facts.placed(text)
        same_again(m.text)
        had_enough(m)
        assert perf_counter() - start < 0.5, text[:20]


def test_memory_holds_only_public_references():
    """The dish under discussion is an ID. None of the customer's words are kept."""
    keeper = Discussing.__new__(Discussing)
    keeper.memory = {"cards": []}
    keeper.look_at("D0001")
    assert keeper.memory == {"cards": [], "focus": "D0001"}

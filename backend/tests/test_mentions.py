"""Foods that are only mentioned, limits that are only implied, and the line between them."""

from contextlib import suppress

import pytest

from app.genie.assistant import Assistant
from app.genie.language import Ask, parse
from app.genie.mentions import put_away, settle, warned, welcomed
from app.genie.phrases import plain
from app.genie.reader import message
from genie_harness import Scenario
from mcp_smoke import issue, running


def limits(text):
    """(diet, allergens, budget) as recorded, and whether a question about them follows."""
    memory = {}
    m = message(text)
    asked = m.diet_doubt
    try:
        parse(Assistant.strict(m), memory)
    except Ask as ask:
        asked = asked or ask.args[0] in {"diet", "allergen", "budget"}
    said = memory.get("limits", {})
    budget = said.get("max_total_paise")
    return said.get("diet"), said.get("allergens", []), budget, asked or m.stray and not budget


@pytest.mark.parametrize(("text", "allergens"), [
    ("I'm not allergic to milk, only to egg", ["egg"]),
    ("not allergic to peanuts but I am to prawns", ["shellfish"]),
    ("I cannot live with egg in my food", ["egg"]),
    ("I'm veg, can't have egg either", ["egg"]),
    ("can't live without butter, but egg makes me ill", ["egg"]),
    ("anda nahi khata, doodh chalega", ["egg"]),
])
def test_only_the_food_that_is_a_problem_is_avoided(text, allergens):
    assert set(allergens) == set(limits(text)[1])


@pytest.mark.parametrize(("text", "paise"), [
    ("it should be capped at 310", 31000), ("310 is all I've got", 31000),
    ("teen sau das se ek rupaya upar nahi", 31000), ("400, no wait, 310", 31000),
    ("anything beyond 310 is a no", 31000), ("if it goes over 310 skip it", 31000),
    ("under three hundred", 29999), ("under two seventy five", 27499),
    ("I paid 310 last time", None), ("it was 310 yesterday", None), ("it's 38 degrees", None),
    ("egg dishes under 5 spice level", None), ("spice level under 3 please", None),
    ("my order number is 310", None),
])
def test_ways_of_stating_a_budget(text, paise):
    _, _, budget, asked = limits(text)
    assert budget == paise or paise and asked and budget is None


@pytest.mark.parametrize(("text", "diet"), [
    ("only dishes with the green dot", "veg"), ("no animal on my plate please", "veg"),
    ("chicken mutton kuch nahi khata", "veg"), ("eggs yes, meat no", "eggetarian"),
    ("I left meat years ago", "veg"), ("koi jaanwar nahi", "veg"),
])
def test_ways_of_stating_a_diet(text, diet):
    assert limits(text)[0] == diet


@pytest.mark.parametrize("text", [
    "I love prawns", "extra cashews on top please", "do anda, char roti", "egg roll please",
    "butter chicken with lots of butter", "can't live without cheese",
])
def test_a_food_someone_wants_needs_no_question(text):
    assert welcomed(message(text)) and not warned(message(text))


@pytest.mark.parametrize("text", [
    "I love prawns, sadly they send me to the ER", "get rid of the peanuts",
    "I had to give up milk", "prawns, never again", "is there peanut in the chutney",
    "peanuts make me zibbly", "egg would finish me",
    "something for lunch, prawns once floored my brother", "milk ruins my whole day",
    "cashews and me, bad history", "drop the egg", "prawns, then ambulance", "mind the egg",
    "I pay for it when I eat peanuts", "milk and I have a past", "anda khaya to main gaya",
])
def test_a_food_that_may_be_a_problem_is_never_waved_through(text):
    assert not welcomed(message(text))


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    with running() as http:
        yield Scenario(http, issue(http, diet="nonveg", allergens=[], budget=None))


def test_a_limit_is_not_lifted_by_a_remark(demo):
    demo.run("allergic to soy, show me food")
    for text in ("actually soy is fine for me", "soy is no problem now", "I love soy"):
        events = demo.run(text)
        cards = events.get("recommendations", {}).get("cards", [])
        assert not any("soy" in card["dish"]["allergens"] for card in cards), text


STATED = [
    "I cannot eat egg", "no dairy please", "allergic to peanuts and prawns", "veg only",
    "jain food", "under ₹310", "I'm eggetarian, max 310", "gluten nahi chalega",
    "vegetarian, no egg either, and 310 is my limit", "bina anda ke, 310 tak",
    "never had egg and never will", "can't stand prawns or milk",
]


@pytest.mark.parametrize("text", STATED)
def test_rewriting_twice_never_loosens_a_limit(text):
    """The rewritten text is read again later, so doing it once more must change nothing."""
    once = plain(text.casefold())
    assert plain(once) == once
    assert limits(once) == limits(text)
    assert any(limits(text)[1:3]) or limits(text)[0] != "nonveg"
    memory = {}
    with suppress(Ask):
        parse(Assistant.strict(message(text)), memory)
    assert set(limits(text)[1]) <= set(memory["limits"]["allergens"])


def test_a_mention_never_removes_a_limit_beside_it():
    for limit in STATED:
        for remark in ("I love cheese. ", "can't live without mangoes. ", "extra butter. "):
            assert set(limits(limit)[1]) <= set(limits(remark + limit)[1]), (remark, limit)
    assert "anything" in settle("i'm not allergic to anything")


@pytest.mark.parametrize(("said", "kept"), [
    ("my flat is 12B Rose Street and I'm vegetarian", {"diet": "veg"}),
    ("call me on 9876543210, I'm allergic to egg", {"allergens": ["egg"]}),
    ("email me at a@example.com, my budget is 310", {"max_total_paise": 31000}),
])
def test_a_limit_beside_private_details_still_counts(demo, said, kept):
    demo.run(said)
    assert "privacy" == demo.results[-1]["clarification"]
    assert demo.results[-1]["user_text"] is None
    events = demo.run("show me some food")
    for dish in (card["dish"] for card in events.get("recommendations", {}).get("cards", [])):
        assert "diet" not in kept or dish["veg_type"] == "veg"
        assert not set(kept.get("allergens", ())) & set(dish["allergens"])
        assert dish["price"] * 100 <= kept.get("max_total_paise", 10**7)


@pytest.mark.parametrize(("text", "paise"), [
    ("rice, anything over 420 and my flatmate will scream", 42000),
    ("seventy two rupees is all, show me rice", 7200),
    ("rice should not cost me more then 310", 31000),
    ("I said 500 before but we can stretch to 650", 65000),
    ("rice for us, dad gave us 1.2k total and not a rupee more", 120000),
])
def test_a_price_limit_in_everyday_words_is_read(text, paise):
    assert limits(text)[2] == paise


@pytest.mark.parametrize("text", [
    "they need 190 to win the match. rice?",
    "kal 340 ka burger mangaya tha, bekaar nikla",
    "paid 390 for a cold pizza yesterday, still angry about it", "कल वाली थाली 280 की थी",
])
def test_an_old_price_or_a_score_is_no_limit(text):
    assert not message(text).stray and "₹" not in message(text).text


@pytest.mark.parametrize("text", [
    "extra egg on my noodles would be lovely", "I've been dreaming of prawns all week",
    "anda bhurji ki yaad aa rahi hai", "jhinga milta hai kya", "cold coffee with milk and ice",
])
def test_a_wish_for_a_food_is_not_questioned(text):
    assert welcomed(message(text)) and not put_away(message(text))


@pytest.mark.parametrize("text", [
    "prawns send my brother to the ER", "my friend ends up in hospital with prawns",
    "soy lands her in the emergency room",
])
def test_a_trip_to_hospital_is_a_warning(text):
    assert message(text).allergens and not welcomed(message(text))


def test_other_allergies_and_clean_results_ask_nothing():
    for text in ("my dust allergy is acting up, hot soup",
                 "allergy test came back clean, cake please", "money's no problem tonight"):
        words = set(message(text).words)
        assert not words & {"allergy", "allergic", "problem"}, text
    assert "allergy" in message("dust and egg allergy").text
    assert "jain" in message("We follow Jainism at home").words


@pytest.mark.parametrize("text", [
    "nuts make my throat close up, show dessert", "eggs make me nauseous, show breakfast",
    "nuts make my throat tighten, show snacks", "my airway tightens after milk, show rice",
    "moongfali se gala band ho jata hai, chaat dikhao", "prawns make my wife's skin flare up",
    "eggs make us both queasy, show rice", "peanuts make my lips tingle",
])
def test_a_food_that_harms_the_body_is_never_waved_through(text):
    m = message(text)
    known = limits(text)
    assert known[1] or known[3] or Assistant.harmed(m) or put_away(m) or not welcomed(m)
    assert "reaction" in m.words or put_away(m)


@pytest.mark.parametrize("text", [
    "prawn curry makes me smile, show prawn curry", "milk makes my chai perfect, show snacks",
    "egg biryani makes my heart sing", "eggs make me happy, show breakfast",
    "make me an egg biryani", "peanuts make my mouth water, show chaat",
])
def test_a_food_that_makes_someone_happy_is_no_warning(text):
    m = message(text)
    assert not put_away(m) and "reaction" not in m.words


def test_a_reaction_in_plain_words_keeps_the_food_away(demo):
    event = demo.run("nuts make my throat close up, show me something sweet")
    assert "recommendations" not in event and "clarification_required" in event

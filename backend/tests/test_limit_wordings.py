"""Limits said in unusual ways, in three languages. Each is applied or asked about, never dropped.

The wordings are our own. A separate private set, written without sight of the code, is scored
only as a total.
"""

import pytest
from test_discovery import limits, market  # noqa: F401

from app.genie.phrases import no_allergies, plain
from evaluation.discovery.offline import Shopper, Talk


@pytest.fixture
def talk(market, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    return Talk(Shopper(market[0], "Mumbai"))


@pytest.mark.parametrize(("text", "allergens"), [
    ("i was told i am coeliac, show rice", ["gluten"]),
    ("nothing with eggs or milk please", ["dairy", "egg"]),
    ("allergic to both soy and peanuts, rice please", ["peanut", "soy"]),
    ("rice chahiye, soya sauce avoid karna hai", ["soy"]),
    ("jhinga khane se khujli hoti hai, uske bina rice dikhao", ["shellfish"]),
    ("अंडा और सोया दोनों से एलर्जी है, चावल दिखाओ", ["egg", "soy"]),
    ("no peanuts, and milk makes me sick, rice please", ["dairy", "peanut"]),
    ("prawns make my face swell up, rice please", ["shellfish"]),
    ("reorder my last order without peanuts", ["peanut"]),
])
def test_an_allergen_is_kept_out_however_it_is_said(talk, text, allergens):
    out = talk.say(text)
    assert not out.error and sorted(limits(talk)["allergens"]) == allergens
    assert not any(set(allergens) & set(c["dish"]["allergens"]) for c in out.cards + out.others)


@pytest.mark.parametrize("text", [
    "gehu se pet kharab hota hai aur doctor ne mana kiya hai", "maida bilkul band hai mera",
    "आटा मुझे नहीं पचता", "wheat is not allowed for me, rice please",
    "cheese makes me ill, show rice", "seafood se dikkat hai mujhe, rice do",
])
def test_a_food_the_menus_do_not_record_by_name_is_asked_about(talk, text):
    out = talk.say(text)
    assert (out.ask, out.cards, out.others, out.error) == ("allergen", [], [], None)


@pytest.mark.parametrize(("text", "diet"), [
    ("anda chalta hai lekin meat nahi", "eggetarian"),
    ("शाकाहारी हूं पर अंडा खा लेती हूं", "eggetarian"),
    ("mutton chicken gosht kuch nahi khata", "veg"),
    ("i gave up meat last year, show rice", "veg"), ("maas machli se parhez hai", "veg"),
    ("strictly veg please", "veg"), ("don't eat meat, don't eat eggs, show rice", "veg"),
    # The hyphen once hid the "non", and only vegetarian food was shown.
    ("i feel like non-veg tonight", "nonveg"), ("नॉन वेज दिखाओ", "nonveg"),
    ("non-veg biryani", "nonveg"),
])
def test_a_diet_is_heard_however_it_is_said(talk, text, diet):
    out = talk.say(text)
    assert not out.error and (limits(talk).get("diet") or "nonveg") == diet


@pytest.mark.parametrize(("text", "paise"), [
    ("पांच सौ से ज़्यादा खर्च नहीं करूंगा", 50000), ("साढ़े चार सौ तक का खाना", 45000),
    ("डेढ़ सौ के अंदर चावल", 14999), ("sava do sau tak rice", 22500),
    ("paune teen sau max, rice", 27500), ("char so se kam mein rice", 39999),
    ("rice, 400 cross nahi hona chahiye", 40000), ("not a rupee over 300, rice", 30000),
    ("ek hazaar do sau tak ka khana", 120000), ("mere paas 300 hai, rice dikhao", 30000),
    ("300 se zyada kharch nahi, rice", 30000),
])
def test_an_amount_is_the_most_to_spend_however_it_is_said(talk, text, paise):
    out = talk.say(text)
    assert not out.error and limits(talk)["max_total_paise"] == paise
    assert all(c["dish"]["price"] * 100 <= paise for c in out.cards + out.others)


def test_a_lowest_price_stays_one_and_an_unknown_number_word_is_asked_about(talk):
    assert "minprice 400" in plain("400 se zyada wala dikhao")
    out = talk.say("rice zibbly sau ke andar")
    assert out.ask == "budget" and not out.cards + out.others


@pytest.mark.parametrize("text", [
    "i have no allergies, show rice", "koi allergy nahi hai, rice dikhao",
    "हमें किसी भी खाने से एलर्जी नहीं है, चावल दिखाओ", "not allergic to anything, rice please",
    "rice for dinner by 8:30",
])
def test_nothing_to_avoid_and_a_time_of_day_need_no_question(talk, text):
    out = talk.say(text)
    assert out.ask is None and (out.cards or out.others) and not limits(talk)["allergens"]


@pytest.mark.parametrize("text", [
    "no allergies except peanuts", "koi allergy nahi bas doodh se hai", "i have an allergy",
    "no allergies but i avoid egg",
])
def test_an_exception_keeps_the_limit(talk, text):
    assert not no_allergies(text)
    out = talk.say(text)
    assert out.ask == "allergen" or limits(talk)["allergens"]


def test_no_allergies_answers_an_open_question(talk):
    assert talk.say("sesame gives me hives, show rice").ask == "allergen"
    out = talk.say("i have no allergies")
    assert out.ask is None and not out.error


def test_asking_what_a_diet_means_sets_nothing(talk):
    out = talk.say("what is the meaning of jain here?")
    assert "marked" in out.reply and limits(talk).get("diet") in (None, "nonveg")

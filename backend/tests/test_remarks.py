"""Remarks about an order: finishing, putting off, doubting the amount, disliking, and news.

Every sentence here was written for this file. None may ever change a cart or place an order.
"""

import pytest
from test_understanding import CART, advice

from app.genie import remarks
from app.genie.assistant import Assistant
from app.genie.privacy import stays_here
from app.genie.provider import Proposal
from app.genie.reader import message, near_to, supposed
from app.genie.words import (
    AVOIDANCE,
    DRINKS,
    EVERYDAY,
    FOOD,
    HARM,
    OFF_TOPIC,
    REFUSALS,
    SENDABLE,
    THIRST,
)
from genie_harness import Scenario
from mcp_smoke import issue, running


@pytest.mark.parametrize("text", [
    "Nothing further from my side", "no other items needed", "I don't need anything else, thanks",
    "We won't be adding any more", "that will be all", "This should do", "we're all sorted now",
    "I have everything I need", "ready to proceed", "let's wrap this up", "no more changes",
    "can we go ahead now?", "bas yahi chahiye tha", "aur koi cheez nahi chahiye",
    "nope, nothing else, let's get this going", "nothing left to pick, close this",
    "nahi nahi, aur kuch mat dikhao", "isko final kar do", "mera order ho gaya",
    "chalo aage badhte hain", "ab der mat lagao", "sab kuch sahi hai",
    "और कोई चीज़ नहीं चाहिए", "बस इतना ही", "मेरा हो गया", "चलो आगे बढ़ते हैं",
])
def test_the_end_of_an_order_is_heard_in_many_wordings(text):
    assert remarks.finished(message(text))


@pytest.mark.parametrize("text", [
    # Declining an item, putting it off, disliking it, changing it, or only asking.
    "I don't want this", "not today", "yeh nahi chahiye", "remove it, nothing more", "not done yet",
    "nothing else looks good", "aur teekha nahi chahiye", "I'm done with this app",
    "nothing more than two", "one more and that's all", "is that all?", "aur kuch nahi hai kya?",
    "cancel, nothing more", "that's all wrong", "I'm not ready", "wait, that's all?",
    "let's go for pizza",
    "that's enough spice", "bas ek aur", "no more peanuts", "ready if you make it cheaper",
    "no, I want this removed", "nahi yeh hata do", "that's all, but make it 3",
    "all good but no onion", "it is too much", "बस एक और",
])
def test_nothing_else_is_taken_for_the_end_of_an_order(text):
    assert not remarks.finished(message(text))


@pytest.mark.parametrize(("text", "kind", "detail"), [
    ("That seems like too much for us", "ask", "quantity"),
    ("will this be enough for everyone?", "ask", "quantity"),
    ("itna saara kaun khatam karega", "ask", "quantity"), ("यह कम पड़ेगा", "ask", "quantity"),
    ("Is it freshly made?", "talk", "quality"), ("kya yeh taaza hai", "talk", "quality"),
    ("how big is the portion?", "talk", "quality"),
    ("maybe some other time", "stay", ""), ("aaj nahi, phir kabhi", "stay", ""),
    ("I'm not thrilled with this", "swap", ""), ("isme maza nahi aa raha", "swap", ""),
    ("what comes after this?", "review", ""),
])
def test_remarks_beside_a_cart_are_told_apart(text, kind, detail):
    said = remarks.remark(message(text), CART)
    assert (said.kind, said.detail) == (kind, detail)


@pytest.mark.parametrize("text", [
    "too much spice", "I like it a lot", "thanks a lot", "make it 3, two is not enough",
    "too expensive", "remove the peanuts, too much",
])
def test_not_every_too_much_is_about_the_amount(text):
    assert not remarks.doubts_amount(message(text))


@pytest.mark.parametrize(("text", "expected"), [
    ("how do volcanoes erupt?", True), ("पहाड़ कैसे बनते हैं", True),
    ("what is bibimbap?", False), ("do you have zorkle?", False), ("what do you suggest?", False),
    ("what else does that place make?", False), ("which restaurant is nearest?", False),
])
def test_only_a_question_without_food_or_an_order_is_off_topic(text, expected):
    assert remarks.off_topic(message(text)) is expected


@pytest.mark.parametrize("text", [
    "what have I chosen so far?", "maine kya kya liya", "how many did I put?",
])
def test_the_cart_answers_what_was_chosen(text):
    assert remarks.recalls(message(text)) and not remarks.recalls(message("what do you have?"))


def test_a_finished_order_may_be_reviewed_on_the_models_word_but_a_refusal_may_not():
    preview = Proposal(*advice("preview_order"))
    assert Assistant.adopt(preview, message("nothing more for us"), CART, None).kind == "review"
    assert Assistant.adopt(preview, message("I think we should go"), CART, None).kind == "review"
    for text in ("I don't want this", "not this one", "wait a bit", "leave it", "is this right?"):
        assert Assistant.adopt(preview, message(text), CART, None) is None, text
    for tool in (preview, Proposal(*advice("add_to_cart", change="remove"))):
        said = Assistant.adopt(tool, message("this is so much food for us"), CART, None)
        assert (said.kind, said.detail) == ("ask", "quantity")


def test_the_everyday_words_are_no_subject_and_no_refusal():
    assert EVERYDAY <= SENDABLE
    assert not EVERYDAY & (FOOD | DRINKS | THIRST | OFF_TOPIC | AVOIDANCE | HARM | REFUSALS)
    assert all(not stays_here(word) for word in EVERYDAY)
    assert {w for w in EVERYDAY if near_to(w, REFUSALS)} <= {"nayi", "yahi", "wahi"}
    # One word that is on no list still keeps all of its message here.
    assert message("something better after surgery").sendable is None
    assert message("something nicer after zorkle").sendable is None
    assert message("something nicer after all").sendable == (
        "something", "nicer", "after", "all",
    )


@pytest.mark.parametrize(("text", "news"), [
    ("main dukaan se nikal gaya", True), ("hum bas nikal rahe hain", True),
    ("वो जल्दी निकल गए", True), ("they cleared the hall", True),
    ("it is empty outside", True),
    ("he already dropped the class", True), ("gali khali thi", True),
    ("usne parda hata diya", True),
    ("I want it removed", False), ("please empty it", False), ("cart khali kar do", False),
    ("get this removed", False), ("isko hata dijiye", False), ("drop it", False),
    ("isko nikal do", False), ("yeh wala nikal dijiye", False),
])
def test_news_in_the_words_of_an_order_is_not_an_order(text, news):
    assert supposed(message(text)) is news


def test_no_remark_changes_the_cart_or_orders(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    with running() as http:
        headers = issue(http)
        chat = Scenario(http, headers)
        for text in ("Recommend a dish", "Add the first one", "Make it 2"):
            chat.run(text)
        before = http.get("/api/cart", headers=headers).json()["lines"]
        assert before
        for text in (
            "I'm not thrilled with this", "that looks like a lot",
        "main ab nikal raha hoon", "it is empty outside today",
            "they removed us from the list", "maybe some other time",
            "is it freshly made?", "how do volcanoes erupt?", "nothing further, thanks",
        ):
            events = chat.run(text)
            assert "order_placed" not in events, text
            assert http.get("/api/cart", headers=headers).json()["lines"] == before, text
        assert "review_required" in events

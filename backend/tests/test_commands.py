"""Direct orders in slang, Hinglish and with slips, and the remarks that must never pass for one."""

import pytest
from test_understanding import REMARKS

from app.genie.commands import command
from app.genie.phrases import latin
from app.genie.reader import message
from app.main import app
from genie_harness import Scenario
from mcp_smoke import issue, running

ORDERS = [
    ("bhai 2nd wala add krdo na jaldi", "add option 2"),
    ("chuck in number 3 as well mate", "add option 3"),
    ("opshun 2 add kardo", "add option 2"), ("gimme the first one bro", "add option 1"),
    ("woh jo teesra hai na, wahi chahiye", "add option 3"),
    ("can you add the second one please?", "add option 2"),
    ("I'll take the second one as well, add it", "add option 2"),
    ("ek plate doosre wale ki bhi jod do", "add 1 of option 2"),
    ("दूसरा वाला डाल दो यार", "add option 2"), ("पाँचवाँ विकल्प जोड़ दो", "add option 5"),
    ("Pehla wala mast lag raha hai, wahi chahiye", "add option 1"),
    ("the second one looks great, add it", "add option 2"),
    ("isko 4 kardo yaar", "make it 4"), ("mak it 3", "make it 3"),
    ("bump it up to 4 buddy", "make it 4"), ("teen plate bana do isko", "make it 3"),
    ("do ki jagah chaar plate karo", "make it 4"), ("इसको तीन कर दो भैया", "make it 3"),
    ("remov it", "remove it"), ("get this outta my cart", "remove it"),
    ("hatao isse, mood badal gaya", "remove it"), ("cart khali kar de boss", "empty my cart"),
    ("swap it wid option 2", "swap this for option 2"),
    ("iske jagah teesra wala de do na", "swap this for option 3"),
    ("bas itna hi, order laga do", "checkout"), ("im done, chekout", "checkout"),
]
TALK = [
    "my friend said add option 2", "I removed it yesterday", "added the second one to my list",
    "should I add the second one", "add option 2? not sure", "if it's cheap add the third one",
    "don't add the first one", "pehla wala mat daalo", "add option 2 and remove option 1",
    "badal do isko, pehla wala de do", "mummy bolti hai doosra wala daal do", "kal teen kar do",
    "order dene se pehle patni se puchh lun", "ऑर्डर देने से पहले एक बार पत्नी से पूछ लूँ",
    "adding salt to the second one ruins it", "he was like make it 4", '"add option 2" is funny',
    "make it stop", "add me on insta", "the second one looks good", "remove it later",
    "never said I wanted another one", "put it on the table", "four people at home",
]


@pytest.mark.parametrize(("text", "plain"), ORDERS)
def test_direct_orders_are_understood_however_they_are_said(text, plain):
    assert command(text, message(text).unknown) == plain


@pytest.mark.parametrize("text", TALK + REMARKS)
def test_talk_is_never_taken_for_an_order(text):
    assert command(text, message(text).unknown) is None


@pytest.mark.parametrize("text", ["add", "", "?", "....", "option", "add option 99999", "a" * 500])
def test_nothing_is_made_up(text):
    assert command(text, message(text).unknown) is None


@pytest.mark.parametrize(("word", "typed"), [
    ("छोड़", "chhod"), ("चलता", "chalta"), ("हमारे", "hamare"), ("भेज", "bhej"), ("milk", "milk"),
])
def test_unlisted_hindi_is_written_by_sound(word, typed):
    assert latin(word) == typed


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv("GENIE_UNDERSTANDING", "true")
    with running() as http:
        app.state.provider = None
        yield Scenario(http, issue(http, budget=4000))


def test_slang_works_and_every_check_still_applies(demo):
    def lines():
        return demo.http.get("/api/cart", headers=demo.headers).json()["lines"]

    demo.run("show veg food under 950")
    demo.run("bhai pehla wala add krdo na jaldi")
    assert [line["quantity"] for line in lines()] == [1]
    demo.run("isko 3 kardo yaar")
    assert [line["quantity"] for line in lines()] == [3]
    demo.run("pehla wala daal do, aur haan 100 rupaye se zyada nahi")
    assert [line["quantity"] for line in lines()] == [3]  # A limit is never skipped.
    events = demo.run("bas itna hi, order laga do")
    assert "order_placed" not in events
    assert demo.http.get("/api/orders", headers=demo.headers).json() == []
    demo.run("hatao isse yaar")
    assert lines() == []

import pytest

from app.genie.language import history_text


@pytest.mark.parametrize("message", [
    "my email is private@example.org",
    "12,34,56,78,90",
    "12,34",
    "my 24",
    "budget ०००००१",
    "budget 500 my 12345",
    "budget 500 and 12,34",
    "my 12 at 34 at 56 at 78",
    "my name is Pepper",
])
def test_private_or_ambiguous_message_is_omitted(message):
    assert history_text(message) is None


@pytest.mark.parametrize("message", [
    "Suggest mild vegetarian food under ₹650",
    "show veg food under 250",
    "show veg under ₹1,000",
    "add 21 first option",
    "add option 1",
    "make it 21",
    "set the quantity to 2",
    "add 2 plates",
    "under 500 in 25 minutes",
    "2",
    "Cart dikhao",
    "कार्ट दिखाओ",
    "Haan, confirm karo",
])
def test_recognized_ordering_text_is_retained_exactly(message):
    assert history_text(message) == message

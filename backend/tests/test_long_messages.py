"""One long message must never hold up the single server process, whatever word it repeats."""

import re
from time import perf_counter

import pytest

from app.genie import commands, mentions, remarks
from app.genie.reader import _FOODS, Scene, message, read, supposed

LONGEST = 350  # The chat refuses anything longer.
FOODS = sorted(set(mentions._NAMES.replace("\\", "").split("|")) | set(
    re.findall(r"[a-z]+", _FOODS)))
WORDS = """no nahi nope nah nothing aur kuch bas itna have just all that so very empty khali
this that it isko order wala dish cart se hata do ko or and not allergic to without love
nuts eggs pancakes lobsters rolls""".split()
MIXED = ["no , ", "nahi, ", "soy milk ", "eggs and nuts ", "rice hakka tacos ", "peanuts hazelnut ",
         "ya crustaceans ", "this item ", "नहीं ", "अंडे ", "मूंगफली और ", "इसको ", "9 ", "?! "]


def slowest(texts):
    worst = (0.0, "")
    scene = Scene(lines=1, cards=3)
    for unit in texts:
        text = (unit * LONGEST)[:LONGEST - 3] + " zq"
        start = perf_counter()
        m = message(text)
        read(m, scene)
        supposed(m)
        mentions.settle(m.text)
        mentions.put_away(m)
        mentions.welcomed(m)
        mentions.warned(m)
        mentions.reactions(m.text)
        commands.command(text)
        remarks.finished(m)
        remarks.doubts_amount(m)
        remarks.recalls(m)
        remarks.remark(m, scene)
        remarks.off_topic(m)
        worst = max(worst, (perf_counter() - start, unit))
    return worst


@pytest.mark.parametrize("texts", [
    [w + " " for w in WORDS], MIXED, *([w + "s " for w in FOODS[i::4]] for i in range(4)),
], ids=["words", "mixed", "foods1", "foods2", "foods3", "foods4"])
def test_a_repeated_word_is_read_quickly(texts):
    seconds, unit = slowest(texts)
    assert seconds < 2, unit


def test_leaving_out_doubled_names_keeps_every_name():
    names = {n for n in mentions.SYNONYMS.keys() | mentions.CLARIFY.keys()
             if n not in {"none", "no", "nil", "nothing", "na"}}
    assert [n for n in names if not re.fullmatch(mentions._LIST, n)] == []

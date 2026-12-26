"""Score everyday food searches against the independent reference. No model is called.

    python -m evaluation.discovery [--group NAME] [--part I/N] [--show N]

wrong   a dish that breaks a diet, allergen, price, time, city or opening rule. Must be zero.
beside  a dish that keeps every rule but is not what was asked for.
missed  nothing shown although the reference finds something.
untrue  an empty result blamed on something the catalog does not support.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import build_engine
from app.models import CITIES
from seed import official_catalog, seed
from testing import disposable, migrate

from . import profiles
from .offline import Shopper, Talk
from .reference import Catalog
from .requests import cases

RULES = {"city", "closed", "diet", "allergen", "budget", "time"}


def expected(wanted, city, diet="nonveg", allergens=(), budget=None):
    """The request together with the saved profile. The stricter of the two always applies."""
    want = dict(wanted, city=city)
    spice = want.pop("spice", None)
    if spice == "spicy":
        want["min_spice"] = 4
    if spice == "mild":
        want["max_spice"] = 2
    order = ("nonveg", "eggetarian", "veg", "jain")
    want["diet"] = max(diet, want.get("diet", "nonveg"), key=order.index)
    want["allergens"] = set(want.get("allergens", ())) | set(allergens)
    if budget:
        want["most"] = min(budget, want.get("most", budget))
    return want


def judge(catalog, rows, out, want):
    """(verdict, detail) for one reply."""
    possible = catalog.eligible(**want)
    broken = [catalog.reasons(rows[c["dish"]["id"]], want) for c in out.cards]
    others = [catalog.reasons(rows[c["dish"]["id"]], want) for c in out.others]
    if any(b & RULES for b in broken + others):  # An alternative is held to every hard rule.
        return "wrong", sorted(set().union(*broken, *others) & RULES)
    if any(broken):
        return "beside", sorted(set().union(*broken))
    if out.error:
        return "error", out.error
    if possible and not out.cards:
        return "missed", out.ask or out.reply[:90]
    return "right", ""


def turns(part, parts):
    """(group, conversation, city, profile, wanted for each message)."""
    for n, (group, text, wanted) in enumerate(cases()):
        if n % parts == part:
            yield group, [text], CITIES[n // parts % len(CITIES)], {}, [wanted]
    for city in CITIES[part::parts]:
        for saved, food in profiles.profiles(city):
            yield "profile", [food], city, saved, [dict(food=food)]
        for texts, wanted in profiles.STORIES:
            yield "context", texts, city, {}, wanted
        for text, wanted in profiles.EMPTY:
            yield "empty", [text], city, {}, [wanted]


def sealed(name, part, parts):
    """The sealed wordings, each in every city."""
    data = json.loads(Path(__file__).with_name(f"{name}.json").read_text(encoding="utf-8"))
    for city in CITIES[part::parts]:
        for row in data["requests"]:
            yield "holdout", [row["text"]], city, {}, [row["wanted"]]


def run(db, catalog, talks):
    """(counts per group, everything that was not right, searches per request)."""
    rows = {d["id"]: d for d in catalog.dishes}
    counts, seen, calls = defaultdict(Counter), [], Counter()
    for group, texts, city, saved, wants in talks:
        rules = {k: v for k, v in saved.items() if k != "city"}
        talk = Talk(Shopper(db, city, **rules))
        for text, wanted in zip(texts, wants, strict=True):
            out, want = talk.say(text), expected(wanted, city, **rules)
            verdict, detail = judge(catalog, rows, out, want)
            if verdict == "right" and not out.cards and "food" in want:
                real, said = profiles.truth(catalog, want), profiles.claimed(out.reply)
                if not said or said - real:
                    verdict, detail = "untrue", (sorted(said), sorted(real), out.reply)
            counts[group][verdict] += 1
            calls[len(out.calls)] += 1
            asked = [json.dumps(call, sort_keys=True, default=str) for call in out.calls]
            if len(set(asked)) < len(asked):
                verdict = "repeated"
                counts[group][verdict] += 1
            if verdict != "right":
                seen.append((verdict, group, text, city, rules, detail))
    return counts, seen, calls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group")
    parser.add_argument("--part", default="0/1")
    parser.add_argument("--sealed", choices=["holdout", "holdout_second", "holdout_third",
                                             "holdout_final"])
    parser.add_argument("--show", type=int, default=0)
    args = parser.parse_args()
    part, parts = map(int, args.part.split("/"))
    restaurants, dishes = official_catalog()
    catalog = Catalog(restaurants, dishes)
    with disposable() as config:
        engine = build_engine(config)
        migrate(engine)
        with engine.begin() as conn:
            seed(conn, restaurants, dishes)
        with Session(engine) as db:
            source = sealed(args.sealed, part, parts) if args.sealed else turns(part, parts)
            talks = (t for t in source if args.group in (None, t[0]))
            counts, seen, calls = run(db, catalog, talks)
        engine.dispose()
    print(json.dumps(dict(groups=counts, calls=calls)))
    for row in seen[: args.show]:
        print(*row, sep=" | ")


if __name__ == "__main__":
    main()

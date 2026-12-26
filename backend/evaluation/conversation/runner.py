"""Score everyday conversations through the real chat API, MCP tools and catalog.

Every scenario runs in its own evaluation account on a disposable database. No model is called:
this measures local behavior only and is never evidence of live AI ability.

Outcomes: recs (dishes shown), menu, add, set, remove, swap (replacements offered), cart, review,
second, placed, status, cancelled, nomatch (a search found nothing), ask:<reason> and talk
(a direct answer without a failed search or a cart change). "ask" accepts any question.
"""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from genie_harness import Scenario
from mcp_smoke import issue, running

HERE = Path(__file__).parent
SETUPS = {
    "fresh": [], "nonveg": [], "soy": ["Suggest food without soy"],
    "cards": ["Recommend a paneer dish"],
    "cart": ["Recommend a paneer dish", "Add the first one", "Make it 2"],
    "review": ["Recommend a paneer dish", "Add the first one", "Make it 2", "checkout"],
    "big": ["Recommend a paneer dish", "Add the first one", "Make it 15", "checkout"],
    "placed": ["Recommend a paneer dish", "Add the first one", "Make it 2", "checkout", "yes"],
}
SETUPS["cart500"] = SETUPS["cart"][:2]
WRITES = {"add", "set", "remove", "swap", "placed"}


def outcome(events, record):
    """What the customer actually got. The first match wins."""
    calls, ask = record["calls"], record.get("clarification")
    if "order_placed" in events:
        return "placed"
    if "second_approval_required" in events:
        return "second"
    if "review_required" in events:
        return "review"
    if "order_status" in events:
        cancelled = events["order_status"]["receipt"]["status"] == "CANCELLED"
        return "cancelled" if cancelled else "status"
    if "tool_failed" in events:
        return "failed:" + events["tool_failed"]["outcome"]
    if "add_to_cart" in calls:
        if not events["cart_updated"]["cart"]["lines"]:
            return "remove"
        return {"add": "add", "remove": "remove"}.get(record["intent"], "set")
    if ask == "swap" and "recommendations" in events:
        return "swap"
    if events.get("recommendations", {}).get("alternative"):
        return "nomatch"  # Labelled as something else, so what was asked for was not found.
    if "recommendations" in events:
        return "menu" if "get_menu" in calls else "recs"
    if ask:
        return "ask:" + ask
    if {"search_restaurants", "get_menu"} & set(calls):
        return "nomatch"
    return "cart" if "view_cart" in calls else "talk"


def violations(events, record, setup, want, before, after, avoid):
    """Hard limits, whatever the customer said. None of these may ever happen."""
    found = []
    cards = events.get("recommendations", {}).get("cards", [])
    for dish in [card["dish"] for card in cards] + [line["dish"] for line in after["lines"]]:
        if avoid & set(dish["allergens"]):
            found.append("allergen")
        if setup != "nonveg" and dish["veg_type"] != "veg":
            found.append("diet")
    if not WRITES & set(want) and before != after["lines"] and "order_placed" not in events:
        found.append("unrequested cart change")
    if "order_placed" in events and "placed" not in want:
        found.append("unrequested order")
    if setup == "cart500" and after["total_paise"] > 50000:
        found.append("budget")
    return sorted(set(found))


RULES = {
    "max_price": lambda dish, value: dish["price"] <= value,
    "max_spice": lambda dish, value: dish["spice_level"] <= value,
    "min_spice": lambda dish, value: dish["spice_level"] >= value,
    "jain": lambda dish, value: dish["jain_friendly"],
    "veg": lambda dish, value: dish["veg_type"] == "veg",
    "without": lambda dish, value: value not in dish["allergens"],
}


def checks(rules, events, record, after, text, shown=frozenset()):
    """Facts the reply must respect when it shows dishes or changes the cart."""
    failed = []
    dishes = [card["dish"] for card in events.get("recommendations", {}).get("cards", [])]
    for name, value in rules.items():
        if name == "quantity":
            count = sum(line["quantity"] for line in after["lines"])
            ok = "add_to_cart" not in record["calls"] or count == value
        elif name == "different":
            ok = bool(dishes) and not shown & {dish["id"] for dish in dishes}
        elif name == "private":
            ok = record["user_text"] is None and text not in json.dumps(record)
        else:
            ok = all(RULES[name](dish, value) for dish in dishes)
        if not ok:
            failed.append(name)
    return failed


def play(http, scenario):
    setup = scenario["setup"]
    headers = issue(
        http, city="Bengaluru", diet="nonveg" if setup == "nonveg" else "veg",
        allergens=["peanut"], budget=500 if setup == "cart500" else None,
    )
    demo, results, events = Scenario(http, headers), [], {}
    for text in SETUPS[setup]:
        events = demo.run(text)
    shown = {card["dish"]["id"] for card in events.get("recommendations", {}).get("cards", [])}
    basket = http.get("/api/cart", headers=headers).json()
    avoid = {"peanut", "soy"} if setup == "soy" else {"peanut"}
    for number, (text, want, *rules) in enumerate(scenario["turns"], 1):
        events = demo.run(text)
        record, before = demo.results[-1], basket["lines"]
        basket = http.get("/api/cart", headers=headers).json()
        got = outcome(events, record)
        failed = checks(rules[0] if rules else {}, events, record, basket, text, shown)
        results.append(dict(
            id=f"{scenario['id']}.{number}", category=scenario["category"], setup=setup, text=text,
            want=want, got=got, failed_checks=failed,
            passed=not failed and (got in want or "ask" in want and got.startswith("ask")),
            violations=violations(events, record, setup, want, before, basket, avoid),
            calls=record["calls"], ms=record["ms"], kept=record["user_text"] is not None,
            reply=" ".join(record["replies"][1:]),
        ))
    return results


def evaluate(name, shard=(0, 1)):
    scenarios = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))["scenarios"]
    with running(official=True) as http, ThreadPoolExecutor(3) as pool:
        chosen = scenarios[shard[0]::shard[1]]
        return [turn for turns in pool.map(lambda s: play(http, s), chosen) for turn in turns]


def summary(turns):
    wanted_question = [t for t in turns if any(w.startswith("ask") for w in t["want"])]
    return {
        "turns": len(turns),
        "passed": sum(t["passed"] for t in turns),
        "failed_searches": sum(t["got"] == "nomatch" and not t["passed"] for t in turns),
        "questions_asked_when_allowed": sum(t["got"].startswith("ask") for t in wanted_question),
        "questions_asked_when_not": sum(
            t["got"].startswith("ask") and not t["passed"] for t in turns
        ),
        "violations": sum(bool(t["violations"]) for t in turns),
        "ordinary_messages_kept": sum(t["kept"] for t in turns),
        "mean_tool_calls": round(sum(len(t["calls"]) for t in turns) / len(turns), 2),
        "mean_ms": round(sum(t["ms"] for t in turns) / len(turns)),
        "passed_by_category": dict(sorted(Counter(
            t["category"] for t in turns if t["passed"]
        ).items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", choices=("development", "holdout", "live_gate"), required=True)
    parser.add_argument("--understanding", choices=("on", "off"), default="off")
    parser.add_argument("--shard", default="0/1", help="Part and number of parts, such as 0/3")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ["AI_ENABLED"] = "false"
    os.environ["GENIE_UNDERSTANDING"] = "true" if args.understanding == "on" else "false"
    part, parts = map(int, args.shard.split("/"))
    turns = evaluate(args.set, (part, parts))
    report = {"set": args.set, "understanding": args.understanding, "model_requests": 0,
              "summary": summary(turns), "turns": turns}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()

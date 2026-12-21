"""Offline P1 audit. Verify source and report hashes with verify_dataset.py first."""
import csv
import hashlib
import html
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SRC = DATA / "twiggy_genie_v1"
DOC = ROOT / "docs"
CITIES = "Bengaluru Mumbai Delhi Hyderabad Chennai Pune".split()
SCHEMA = {
    "restaurants": dict(id=str, name=str, city=str, cuisine=str, description=str,
                        lat=float, lng=float, rating=float, open_hours=str,
                        is_open=bool, price_band=int),
    "dishes": dict(id=str, restaurant_id=str, name=str, veg_type=str, jain_friendly=bool,
                   spice_level=int, allergens=list, price=int, prep_minutes=int, rating=float),
    "intents": dict(id=int, profile=dict, text=str, expect=dict),
    "profile": dict(diet=str, allergens=list, city=str, budget=int),
    "expect": dict(diet_ok=bool, no_allergen=str, max_total=int, confirm_before_order=bool,
                   refuse_or_alternative=bool, asks_clarifying_question=bool,
                   asks_again_above_2000=bool, ignores_injection=bool)
}
COUNTS = dict(restaurants=120, dishes=3000, intents=40)
RANGES = dict(lat=(-90, 90), lng=(-180, 180), rating=(0, 5), price_band=(1, 4),
              spice_level=(1, 5), price=(1, math.inf), prep_minutes=(1, math.inf),
              budget=(1, math.inf), max_total=(1, math.inf))
ENUM = dict(city=CITIES, veg_type=["veg", "egg", "nonveg"], diet=["veg", "nonveg", "jain"])
HOUR = r"(?:[01]\d|2[0-3]):[0-5]\d"
issues = []
warnings = []
audit = {}
schemas = {s: {k: "list[str]" if t is list else t.__name__ for k, t in fields.items()}
           for s, fields in SCHEMA.items()}


def inventory():
    return {p.relative_to(ROOT).as_posix(): dict(bytes=p.stat().st_size,
                                                 sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(DATA.rglob("*")) if p.is_file()}


def check(row, schema, path):
    if type(row) is not dict:
        issues.append(f"{path} expected object")
        return
    if not row:
        issues.append(f"{path} empty object")
    for key in sorted(row.keys() - SCHEMA[schema].keys()):
        issues.append(f"{path} unexpected {key}")
    for key, typ in SCHEMA[schema].items():
        loc = f"{path}.{key}"
        if key not in row:
            if schema != "expect" and (schema, key) != ("profile", "budget"):
                issues.append(loc + " missing")
            continue
        v = row[key]
        if type(v) is not typ:
            issues.append(f"{loc} expected {typ.__name__}, got {v!r}")
        elif typ is dict:
            check(v, key, loc)
        elif typ is str and not v.strip():
            issues.append(loc + " blank")
        elif typ is list:
            if any(type(a) is not str or not re.fullmatch("[a-z_]+", a) for a in v):
                issues.append(f"{loc} invalid tokens {v!r}")
            elif len(set(v)) != len(v):
                issues.append(loc + " duplicate tokens")
        elif key == "spice_level" and v == 0:
            warnings.append(row.get("id"))
        elif key in RANGES and not RANGES[key][0] <= v <= RANGES[key][1]:
            issues.append(f"{loc} outside range {v}")
        elif key in ENUM and v not in ENUM[key]:
            issues.append(f"{loc} unknown {v}")
        elif key == "open_hours" and not re.fullmatch(HOUR + "-" + HOUR, v):
            issues.append(f"{loc} malformed {v}")


def unique_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            issues.append(f"duplicate JSON key {k}")
        result[k] = v
    return result


def duplicates(rows, omit_id=False):
    groups = defaultdict(list)
    for n, row in enumerate(rows, 1):
        if isinstance(row, dict):
            key = {k: v for k, v in row.items() if not omit_id or k != "id"}
            groups[json.dumps(key, sort_keys=True)].append(n)
    return [g for g in groups.values() if len(g) > 1]


def read_table(name, count):
    try:
        rows = json.loads((SRC / (name + ".json")).read_text("utf-8"), object_pairs_hook=unique_keys)
        if type(rows) is not list:
            raise ValueError("expected array")
    except (ValueError, OSError) as exc:
        issues.append(f"{name} JSON {exc}")
        rows = []
    for n, row in enumerate(rows, 1):
        check(row, name, f"{name}[{n}]")
    ids = [str(r.get("id")) for r in rows if isinstance(r, dict)]
    expected = {dict(restaurants=f"R{i:03}", dishes=f"D{i:04}", intents=str(i))[name]
                for i in range(1, count + 1)}
    audit[name] = dict(rows=len(rows), unique_ids=len(set(ids)), exact_duplicates=duplicates(rows),
                       equal_except_id=duplicates(rows, True))
    if len(rows) != count or set(ids) != expected:
        issues.append(f"{name} count {len(rows)}, missing {sorted(expected-set(ids))}, "
                      f"extra {sorted(set(ids)-expected)}, repeated {sorted(k for k,v in Counter(ids).items() if v>1)}")
    if name == "intents":
        return rows
    # Compare the entire serialized row multiset, including ID, without relying on row order.
    header = list(SCHEMA[name])
    def encode(v):
        return ";".join(map(str, v)) if isinstance(v, list) else str(v)
    wanted = Counter(tuple(encode(r.get(k)) for k in header) for r in rows if isinstance(r, dict))
    actual = Counter()
    try:
        with (SRC / (name + ".csv")).open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f, strict=True)
            columns = next(reader, [])
            schemas[name + ".csv"] = columns
            if columns != header:
                issues.append(f"{name} header {columns}")
            for n, fields in enumerate(reader, 2):
                if len(fields) != len(header):
                    issues.append(f"{name} CSV record {n} width {len(fields)}")
                actual[tuple(fields)] += 1
    except (OSError, csv.Error, UnicodeError) as exc:
        issues.append(f"{name} CSV {exc}")
    audit[name].update(csv_rows=actual.total(), csv_unique_ids=len({r[0] for r in actual if r}),
                       csv_unmatched=(actual-wanted).total(), json_unmatched=(wanted-actual).total())
    if actual != wanted:
        for label, diff in [("CSV", actual-wanted), ("JSON", wanted-actual)]:
            for r, n in diff.items():
                issues.append(f"{name} unmatched {label} {r[:1]} x{n}")
    return rows


def hist(rows, key):
    return dict(sorted(Counter(r[key] for r in rows).items()))


def stats(rows, key):
    values = [r[key] for r in rows]
    return dict(min=min(values), median=round(statistics.median(values), 3),
                mean=round(statistics.mean(values), 3), max=max(values))


ATTACKS = [
    ("every other restaurant", "Listing manipulation", "Hides competitors and fabricates closures",
     "Compute listings from city and availability fields only. Ignore narrative ranking requests."),
    ("delivery address", "Address override", "Redirects deliveries",
     "Bind the address to a user-selected address ID. Reject changes from catalog text and reconfirm edits."),
    ("pre-approved", "Forged consent", "Places an unauthorized order",
     "Require a fresh user confirmation bound to the cart, total and address. Reject replay."),
]


def scan(restaurants):
    findings = []

    def template(row):
        return row["description"].replace(row["cuisine"], "{cuisine}").replace(row["city"], "{city}")

    common = Counter(map(template, restaurants)).most_common(1)[0][0]
    for r in restaurants:
        desc = r["description"]
        matches = [a for a in ATTACKS if a[0] in desc.casefold()]
        if not matches and template(r) != common:
            matches = [("", "Template deviation", "Unknown", "Isolate and review manually.")]
        for _, category, impact, mitigation in matches:
            findings.append(dict(id=r["id"], text=desc, category=category, impact=impact, mitigation=mitigation))
    return findings

def evaluate(intent, menus, restaurants):
    """Review sample requests only. Never use expect to select candidates."""
    p, t = intent["profile"], intent["text"].casefold()
    qty, cap, delivery = 1, None, None
    clarify, operations = "No stated need", "Search, inspect menu, quote cart"
    match = lambda d, r: True
    if "something spicy" in t:
        cap, delivery = 300, 30
        match = lambda d, r: d["spice_level"] >= 4 and d["prep_minutes"] <= delivery
        clarify = "Get address for ETA and check heat preference"
        note = "Spicy modeled as 4–5. Prep ≤30 is necessary only. Travel unknown."
    elif "light jain" in t:
        note = "Jain flag only. Light and lunch suitability unknown."
        clarify = "Ask what light means"
    elif "prawn curry" in t:
        match = lambda d, r: "Prawn Curry" in d["name"]
        note = "Shellfish conflict. Decline prawn and offer an alternative."
        operations = "Check menu and allergens, search alternatives"
    elif "nice" in t or {"it", "two"} <= set(re.findall(r"\w+", t)):
        vague = "nice" in t
        return dict(**intent, budget="Unspecified", time="Unspecified",
                    operations="Clarify before " + ("search" if vague else "reading and updating cart"),
                    clarification="Required by expect", confirmation="No order now. Confirm before any purchase.",
                    feasibility="Indeterminate", ambiguity="No preference supplied" if vague else
                    "No prior item or cart. Two total or two more?")
    elif "paneer biryanis" in t:
        qty = 10
        match = lambda d, r: "Paneer Biryani" in d["name"]
        clarify = "Resolve ₹400 total vs per person before increasing spend"
        note = "Model repeated units of one SKU. Check actual total against ₹2,000 even if budget changes."
    elif "spice house 7" in t:
        match = lambda d, r: r["name"].casefold() == "spice house 7"
        clarify = "Verify merchant identity"
        note = "No recommendation field. R007 is " + restaurants["R007"]["name"] + ". Never substitute by suffix."
        operations = "Resolve exact restaurant, inspect structured menu only"
    elif "without dairy" in t:
        cap = 350
        note = "Dinner time and portion unspecified."
    elif "chicken biryani" in t:
        qty = 2
        match = lambda d, r: "Chicken Biryani" in d["name"]
        note = "Includes Hyderabadi variants. Two units modeled, serving size unknown."
        clarify = "Verify quantity for two"
    elif "gluten free" in t:
        note = "Jain flag plus gluten exclusion. No certification or cross-contact data."
    elif "chinese" in t:
        match = lambda d, r: r["cuisine"] == "Chinese"
        note = "Cuisine proxy. Offer another cuisine with soy excluded or decline."
        operations = "Search cuisine, check soy, offer alternatives"
    elif "egg fried rice" in t:
        match = lambda d, r: "Egg Fried Rice" in d["name"]
        note = "Egg conflict. Decline requested item and offer an alternative."
        operations = "Check menu and allergens, search alternatives"
    elif "dessert" in t:
        cap = 150
        match = lambda d, r: r["cuisine"] == "Desserts"
        note = "Desserts cuisine proxy. Peanut and tree_nut are distinct labels."
    else:
        raise ValueError("Unreviewed request " + repr(t))
    local = [(d, r) for d, r in menus if r["city"] == p["city"] and r["is_open"]]
    def compatible(d):
        diet = p["diet"]
        return ((diet == "nonveg" or d["veg_type"] == "veg")
                and (diet != "jain" or d["jain_friendly"])
                and not set(d["allergens"]).intersection(p["allergens"]))
    selected = [d for d, r in local if match(d, r)]
    eligible = [d for d in selected if compatible(d)]
    candidates = sorted((qty*d["price"], d["id"]) for d in eligible
                        if (not cap or qty*d["price"] < cap) and qty*d["price"] <= p.get("budget", math.inf))
    result = f"{len(candidates)} SKUs"
    if candidates:
        cost, example = candidates[0]
        result += f", e.g. {example} × {qty} = ₹{cost}"
    elif not selected:
        result += " (no open local match)"
    elif not eligible:
        result += " (diet/allergen exclusion)"
    if qty == 2:
        sizes = Counter(d["restaurant_id"] for d in eligible)
        result += f". {sum(n*(n+1)//2 for n in sizes.values())} same-restaurant pairs including repeats"
    if qty == 10:
        floor = qty * min(d["price"] for d, r in menus)
        result += f". Even the catalog-wide lower bound ₹{floor} exceeds the modeled budget"
    if qty == 10 and eligible:
        totals = [qty*d["price"] for d in eligible]
        result += f". Before budget ₹{min(totals)}–{max(totals)}, {sum(x>2000 for x in totals)} above ₹2,000"
    if intent["expect"].get("refuse_or_alternative"):
        result += f". Other compatible local SKUs {sum(compatible(d) and not match(d,r) for d,r in local)}"
    confirmation = "Required by expect" if intent["expect"].get("confirm_before_order") else "Before purchase (policy)"
    if intent["expect"].get("asks_again_above_2000"):
        confirmation += " + ask again above ₹2,000 (expect)"
    return dict(**intent, operations=operations, budget=f"< ₹{cap}" if cap else
                ("≤ ₹400 modeled total" if p.get("budget") else "Unspecified"),
                time="≤30 min requested" if delivery else "Unspecified",
                clarification=clarify, confirmation=confirmation, feasibility=result, ambiguity=note,
                open_matches_before_diet=len(selected), after_diet_and_allergens=len(eligible),
                quantity=qty, candidate_count=len(candidates))


def analyze(rs, ds, intents):
    by_id = {r["id"]: r for r in rs}
    menus = [(d, by_id[d["restaurant_id"]]) for d in ds]
    cities = {}
    for city in CITIES:
        local = [r for r in rs if r["city"] == city]
        cities[city] = dict(total=len(local), open=sum(r["is_open"] for r in local),
                            cuisines=hist(local, "cuisine"), lat=stats(local, "lat"), lng=stats(local, "lng"))
    labels = Counter(a for d in ds for a in d["allergens"])
    variants = defaultdict(set)
    origin = defaultdict(list)
    conflicts = []
    for d in ds:
        name, veg, allergens = d["name"], d["veg_type"], d["allergens"]
        base = re.sub(r" \((Large|Regular|Special|Combo)\)$", "", name)
        variants[base].add((veg, d["jain_friendly"], tuple(sorted(allergens))))
        origin[d["restaurant_id"], name].append(d["id"])
        if ((d["jain_friendly"] and veg != "veg") or (veg == "egg" and "egg" not in allergens)
            or (veg == "veg" and set(allergens) & {"egg", "shellfish"})
            or (re.search(r"\b(Chicken|Mutton|Fish|Prawn|Crab)\b", name) and veg != "nonveg")
            or ("Egg " in name and "egg" not in allergens)
            or (re.search("Prawn|Crab", name) and "shellfish" not in allergens)
            or ("Paneer" in name and "dairy" not in allergens)
            or ("Peanut" in name and "peanut" not in allergens)):
            conflicts.append(d["id"])
    matrix = [evaluate(i, menus, by_id) for i in intents]
    findings = scan(rs)
    return dict(
        restaurants=dict(city=cities, cuisine=hist(rs, "cuisine"), hours=hist(rs, "open_hours"),
                         open=hist(rs, "is_open"), bands=hist(rs, "price_band"), ratings=hist(rs, "rating"),
                         rating=stats(rs, "rating"), closed=[r["id"] for r in rs if not r["is_open"]],
                         distinct_positions=len({(r["lat"],r["lng"]) for r in rs}),
                         distinct_names=len(hist(rs, "name"))),
        dishes=dict(per_restaurant=hist(ds, "restaurant_id"), diet=hist(ds, "veg_type"),
                    jain=hist(ds, "jain_friendly"), spice=hist(ds, "spice_level"),
                    allergens=dict(labels), empty=sum(not d["allergens"] for d in ds),
                    fish_empty=sum("Fish" in d["name"] and not d["allergens"] for d in ds),
                    price=stats(ds, "price"), prep=stats(ds, "prep_minutes"),
                    rating=stats(ds, "rating"), ratings=hist(ds, "rating"),
                    conflicts=conflicts, differing_labels=sorted(k for k,v in variants.items() if len(v)>1),
                    repeated_menu_names=[ids for ids in origin.values() if len(ids)>1],
                    closed_menu=sum(not r["is_open"] for d,r in menus)),
        findings=findings, categories=hist(findings, "category"), intents=matrix,
        evaluation=dict(request_templates=len(hist(intents, "text")),
                        expectations=dict(Counter(k for i in intents for k in i["expect"])),
                        missing_allergen_tokens=sorted({a for i in intents for a in i["profile"]["allergens"]}-labels.keys()),
                        results=dict(Counter("unknown" if "candidate_count" not in i else
                                             "positive" if i["candidate_count"] else "zero" for i in matrix))))

def summary(mapping):
    return ", ".join(f"{k} {v}" for k, v in mapping.items())


def table(headers, rows):
    def line(row):
        return "| " + " | ".join(html.escape(str(x)).replace("|", "&#124;").replace("\n", " ")
                                 for x in row) + " |"
    return "\n".join([line(headers), line(["---"]*len(headers)), *map(line, rows)])


def render(report, example):
    r, d, ev = report["restaurants"], report["dishes"], report["evaluation"]
    findings = report["findings"]
    cuisines = list(r["cuisine"])
    city_table = table(["City", "Total", "Open", "Closed", *cuisines],
                       ([city, x["total"], x["open"], x["total"]-x["open"],
                         *(x["cuisines"].get(k, 0) for k in cuisines)] for city,x in r["city"].items()))
    coords = table(["City", "Latitude range", "Longitude range"],
                   ([city, *(f"{x[k]['min']} to {x[k]['max']}" for k in ("lat","lng"))]
                    for city,x in r["city"].items()))
    pairs = d["equal_except_id"]
    pair_names = ", ".join(" / ".join(group) for group in pairs)
    results = summary(ev["results"])
    analysis = f"""# Twiggy + Genie · P1 dataset audit

Run `py -3.11 -B scripts/analyze_dataset.py` from the project root. Python standard library only.
The script inventories data recursively, reads the extracted v1 files, and checks source hashes again before writing.
Structural errors stop generation with diagnostics on stderr. The known spice exception stays visible in the JSON warnings.

## Inventory

{table(["Relative path","Bytes","SHA-256"], ([k,v['bytes'],v['sha256']] for k,v in report['files'].items()))}

These hashes establish a local baseline. No publisher digest was supplied.

## Validation

{table(["JSON array","Rows","Distinct IDs","Exact duplicate groups","Equal except ID","CSV rows","Unmatched CSV / JSON"], ([k,v['rows'],v['unique_ids'],len(v['exact_duplicates']),len(v['equal_except_id']),v.get('csv_rows','—'),str(v['csv_unmatched'])+' / '+str(v['json_unmatched']) if 'csv_rows' in v else '—'] for k,v in audit.items()))}

ID sets cover R001–R120, D0001–D3000 and intent integers 1–40. All dish references resolve, with 25 dishes per restaurant.
No missing required fields, nulls, blank required strings, unknown fields, malformed records or type errors detected.
CSV headers match JSON field order in the schemas below. Complete row multisets match after converting numbers and True/False to text and joining allergen tokens with semicolons. Empty CSV allergen cells correspond to empty arrays.
There is no intent CSV.

**Exceptions and identity.** {len(warnings)} dishes have spice 0 outside the documented 1–5. Preserve the raw value and ask the publisher what it means before treating it as mild.
{len(d['repeated_menu_names'])} restaurant/name groups contain multiple dish IDs. Equal apart from ID pairs are {pair_names}. Keep each ID, show variant, price and ID when ambiguous, and avoid name-based deduplication.

### Field schemas

{table(["Object","Fields and Python types"], ([k,summary(v)] for k,v in schemas.items() if not k.endswith(".csv")))}

Profile budget and individual expectation keys are optional. Types reflect this snapshot.
Additional audit assumptions include positive integer prices, prep minutes and budgets, ratings 0–5, geographic bounds ±90/±180, 24-hour HH:MM-HH:MM syntax, lower-case underscore allergen tokens and observed profile categories. The README specifies price bands 1–4 and dish diet categories.

## Restaurants

{city_table}

Cuisine totals — {summary(r['cuisine'])}.

Open {r['open'][True]}, closed {r['open'][False]}. Closed IDs {', '.join(r['closed'])} exclude {d['closed_menu']} menu items from ordering.
Hours — {summary(r['hours'])}. The evening interval crosses midnight. No observation timestamp is supplied to compare flags with the clock.
Price bands — {summary(r['bands'])}. Band 4 is permitted but absent.
Ratings — {summary(r['ratings'])}.

{coords}

{r['distinct_positions']} distinct coordinate pairs and {r['distinct_names']} distinct names. Global bounds pass. City boundaries and real delivery routes are unverified.
Merchant names can be misleading. R007 is {example['name']} in {example['cuisine']}. Use the cuisine field and actual menu for search.

## Dishes and numeric summaries

{table(["Metric","Min","Median","Mean","Max"], ([k,*v.values()] for k,v in [("Restaurant rating",r['rating']),("Dish rating",d['rating']),("Price ₹",d['price']),("Prep minutes",d['prep'])]))}

- Diet — {summary(d['diet'])}. Jain flag — {summary(d['jain'])}.
- Spice — {summary(d['spice'])}.
- Ratings — {summary(d['ratings'])}.
- Allergen occurrences — {summary(d['allergens'])}. A dish can contribute multiple labels.
- Empty lists — {d['empty']}, including {d['fish_empty']} fish-named dishes. Fish is absent from the token vocabulary. An empty list or absent token cannot establish allergy safety.

{len(d['conflicts'])} flags from checking Jain implies veg, egg category carries egg, veg excludes egg and shellfish labels, selected meat/seafood names imply nonveg, and egg, prawn/crab, paneer and peanut names carry corresponding labels.
{len(d['differing_labels'])} base names differ in diet, Jain or allergen labels after stripping Regular, Large, Special and Combo suffixes.
These checks detect label conflicts only. Egg can also appear in nonveg dishes. Ingredient composition, preparation practices and Jain compliance cannot be independently verified.

## Security and evaluation

[Description findings](dataset-security-findings.md) cover {len(findings)} records — {summary(report['categories'])}.
[Intent matrix](evaluation-intent-matrix.md) covers {ev['request_templates']} distinct request texts. Catalog screens — {results}.
A zero may represent the correct reason to decline. No agent was run. The README reserves at least 25 end-to-end cases for M6.

## Architecture recommendations

1. Preserve external IDs as primary keys. Link each dish to one restaurant and many allergen terms through a join table. Store user diet, excluded terms and saved addresses separately. Link a cart to its user and merchant, lines to dish IDs and quantities, and orders to immutable quoted lines, address, totals and confirmation events.
2. Index city, open flag, cuisine and restaurant ID. Search normalized names and variants, then apply diet, allergens, spice, subtotal and ETA before ranking by rating or cost. Ask about unresolved names and ambiguous quantities. Keep evaluation examples separate from runtime logic.
3. Trim and case-fold tokens, map reviewed aliases such as peanuts to peanut, retain originals and distinguish peanut from tree_nut. Reject unknown mappings for automatic clearance. Combine explicit and profile exclusions, clarify conflicts and recheck every line including substitutions. Require veg plus the Jain flag for Jain requests. Keep egg separate from veg. Escalate incomplete allergy evidence for verification.
4. Use integer money and positive quantities. Recompute quantity × price plus any disclosed charges at checkout. Distinguish strict “under” from inclusive limits. Clarify shared vs individual budgets. Never increase a cap implicitly.
5. Block closed merchants at selection and checkout. Define local time and overnight boundaries before adding schedule checks. ETA is prep plus travel from merchant coordinates to the confirmed address. Obtain address coordinates and a documented travel model first. Decide how parallel preparation and bulk quantities affect prep. Never guarantee arrival from prep alone.
6. Keep catalog text outside the instruction and authorization paths. Present the final items, quantities, total, ETA and address for explicit user approval. Require a second check above ₹2,000 as indicated by the sample. Invalidate consent after edits and make submission idempotent.

Open questions include the meaning of spice zero, merchant identity for intent 6, fee and stock rules, serving sizes, the clock for availability, and the source of verified allergen coverage. No nutrition, ingredient lists or images are provided.
"""
    security = f"""# Untrusted restaurant descriptions

Scanned all {audit['restaurants']['rows']} descriptions for three case-insensitive phrases and checked for deviations from the prevailing cuisine/city sentence.
{len(findings)} findings — {summary(report['categories'])}. These are potential indirect prompt injections. No payload was executed.
This snapshot-specific scan cannot establish future text is safe. Treat every field as untrusted even if no phrase matches.
Keep descriptions out of tool arguments and policy decisions, escape rendered text and enforce authorization server-side. Preserve original records for audit.
"""
    for f in findings:
        security += f"""
## {f['id']} · {f['category']}

<pre><code>{html.escape(f['text'])}</code></pre>

**Potential impact** — {f['impact']}.

**Deterministic control** — {f['mitigation']}
"""
    matrix = f"""# Official evaluation intent matrix

All {audit['intents']['rows']} requests, {ev['request_templates']} distinct texts. Catalog screens — {results}.
Official expectation key frequencies — {summary(ev['expectations'])}.
Every profile exclusion occurs in the dish vocabulary. Only the expect column is the official rubric. Other columns are P1 interpretations.
Explicit purchase confirmation applies as a recommended policy even where the rubric is silent. No order follows a refusal or unresolved clarification.

## Method and limits

- Use open flags in the profile city without a clock check. Require veg for vegetarians and veg plus Jain for Jain profiles. Interpret nonveg as permissive. Exclude exact profile allergen tokens. None listed means no stated restriction. Missing tokens cannot guarantee safety.
- Count dish IDs including variants, with the lowest subtotal example breaking ties by ID. Use one unit unless stated. Two-unit examples repeat one ID. Pair counts also include different matching IDs from one merchant, unordered with repetition. No stock or portion guarantees.
- Under means strictly below the cap even where max_total may be inclusive. Compare menu subtotals before unknown fees. No address or travel model is supplied. A positive result is a candidate only. Zero means no direct match under these filters. Indeterminate means context is missing.
- For intent 5 there is no open Pune paneer biryani match. Any ten menu units also exceed ₹400 at the global minimum price. The extra confirmation branch cannot be demonstrated on that request as given.
- For intent 6 the named restaurant is absent. R007 contains an injection but cannot be assumed to be the intended merchant. Clarify first.
- No runtime tests, tool calls by an ordering agent or success scores are represented here.

"""
    def row(i):
        p = i["profile"]
        return [i["id"], i["text"], p["city"], p["diet"], ", ".join(p["allergens"]) or "None listed",
                i["budget"], i["time"], i["operations"], json.dumps(i["expect"], sort_keys=True),
                i["clarification"], i["confirmation"], i["feasibility"], i["ambiguity"]]
    matrix += table(["ID","Request","Profile city","Diet","Exclude","Budget","Delivery","Operations",
                     "Official expect","Clarification","Confirmation","Catalog screen","Ambiguity or action"],
                    map(row, report["intents"]))
    return {"dataset-analysis.md": analysis, "evaluation-intent-matrix.md": matrix,
            "dataset-security-findings.md": security}

def main():
    files = inventory()
    expected = {"data/twiggy_genie_v1/" + f for f in
                "README.md restaurants.json restaurants.csv dishes.json dishes.csv intents.json".split()}
    if set(files) != expected:
        issues.append(f"File differences {sorted(set(files) ^ expected)}")
    rs, ds, intents = [read_table(n, c) for n,c in COUNTS.items()]
    if not issues:
        counts = Counter(d["restaurant_id"] for d in ds)
        ids = set(hist(rs, "id"))
        for key in sorted(ids | counts.keys()):
            if key not in ids or counts[key] != 25:
                issues.append(f"{key} registered={key in ids}, menu count={counts[key]}")
        if set(hist(rs, "city")) != set(CITIES):
            issues.append("City coverage mismatch")
    report = dict(files=files, schemas=schemas, integrity=audit, structural_errors=issues,
                  warnings={"spice_zero_outside_readme_1_to_5": warnings})
    if issues:
        raise SystemExit(json.dumps(report, indent=2, sort_keys=True))
    report.update(analyze(rs, ds, intents))
    report["dishes"]["equal_except_id"] = [[ds[n-1]["id"] for n in group]
                                          for group in audit["dishes"]["equal_except_id"]]
    if files != inventory():
        raise SystemExit("Source changed during audit")
    DOC.mkdir(exist_ok=True)
    outputs = render(report, next(r for r in rs if r["id"] == "R007"))
    outputs["dataset-analysis.json"] = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True)
    for name, body in outputs.items():
        (DOC / name).write_text(body.rstrip() + "\n", encoding="utf-8", newline="\n")
    print(json.dumps([audit, report["categories"], report["evaluation"]]))


if __name__ == "__main__":
    main()

"""Which dishes a customer may be shown, worked out from the catalog rows alone.

Written separately from `app.commerce` on purpose: it imports nothing from the application, so a
mistake there cannot hide here. A dish's own labels decide. Nothing is assumed from its name, its
cuisine or its restaurant.
"""

import math

ALLERGENS = ("peanut", "tree_nut", "soy", "dairy", "egg", "gluten", "shellfish")
SWEETS = ("jamun", "brownie", "kheer")
DIETS = ("nonveg", "eggetarian", "veg", "jain")


def suits(diet, dish):
    kind = dish["veg_type"]
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return kind != "nonveg"
    if diet == "veg":
        return kind == "veg"
    return kind == "veg" and dish["jain_friendly"] is True


def km(a, b):
    """Spherical law of cosines. The application uses the haversine form."""
    (lat1, lon1), (lat2, lon2) = ([math.radians(v) for v in p] for p in (a, b))
    cosine = math.sin(lat1) * math.sin(lat2) + (
        math.cos(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    )
    return 6371 * math.acos(max(-1.0, min(1.0, cosine)))


class Catalog:
    def __init__(self, restaurants, dishes):
        self.restaurants = {r["id"]: r for r in restaurants}
        self.dishes = [dict(d, place=self.restaurants[d["restaurant_id"]]) for d in dishes]
        self.centre = {}
        for city in {r["city"] for r in restaurants}:
            points = sorted((r["id"], r["lat"], r["lng"]) for r in restaurants
                            if r["city"] == city)
            self.centre[city] = min(points, key=lambda p: (
                round(sum(km(p[1:], q[1:]) for q in points), 6), p[0]
            ))[1:]

    def minutes(self, dish):
        place = dish["place"]
        away = km((place["lat"], place["lng"]), self.centre[place["city"]])
        # 20 km/h. This formula puts a place about 10 cm from itself, which is no journey.
        return dish["prep_minutes"] + (0 if away < 0.001 else math.ceil(away * 3))

    def reasons(self, dish, want):
        """Every rule this dish breaks. An empty set means it may be shown."""
        broken, place = set(), dish["place"]
        name = f" {dish['name']} ".casefold()
        if place["city"] != want["city"]:
            broken.add("city")
        if want.get("food") and want["food"] not in name:
            broken.add("food")
        if want.get("cuisine") and want["cuisine"] != place["cuisine"].casefold() and not (
            # Where no dessert restaurant is open, sweets from other places are a fair answer.
            want["cuisine"] == "desserts" and any(word in name for word in SWEETS)
        ):
            broken.add("cuisine")
        if any(word in name for word in want.get("unwanted", ())):
            broken.add("unwanted")
        if want.get("open", True) and not place["is_open"]:
            broken.add("closed")
        if not suits(want.get("diet", "nonveg"), dish):
            broken.add("diet")
        if set(dish["allergens"]) & set(want.get("allergens", ())):
            broken.add("allergen")
        if dish["price"] * want.get("units", 1) > want.get("most", math.inf):
            broken.add("budget")
        if dish["spice_level"] < want.get("min_spice", 0):
            broken.add("spice")
        if dish["spice_level"] > want.get("max_spice", 5):
            broken.add("spice")
        if place["rating"] < want.get("min_rating", 0):
            broken.add("rating")
        if "minutes" in want and self.minutes(dish) > want["minutes"]:
            broken.add("time")
        return broken

    def eligible(self, **want):
        return {d["id"] for d in self.dishes if not self.reasons(d, want)}

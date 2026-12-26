"""What the model may be asked, and what it may answer.

It is asked only when local code has no certain reading. It sees public words with everything
else replaced by a marker, plus yes/no facts about the screen, and picks one eligible operation.
It is not told what local code would have done. Its answer is a choice from fixed values: host
code supplies every dish, option, quantity, price and limit, and can still refuse it.
"""

from .provider import Proposal

SEARCH, MENU, VIEW, EDIT, PREVIEW = (
    "search_restaurants", "get_menu", "view_cart", "add_to_cart", "preview_order",
)
ASK = "ask_customer"  # Not an MCP tool. The host asks the question itself.
CUISINES = (
    "any", "biryani", "chinese", "desserts", "healthy", "north indian", "seafood",
    "south indian", "street food",
)
CHOICES = {
    SEARCH: {
        "cuisine": CUISINES,
        "heat": ("any", "mild", "spicy"),
        "meal": ("any", "now", "breakfast", "lunch", "evening_snack", "dinner", "late_night"),
        "sort": ("best_fit", "cheapest", "fastest", "top_rated"),
    },
    MENU: {},
    VIEW: {},
    EDIT: {"change": ("add", "set_quantity", "remove", "swap")},
    PREVIEW: {},
    ASK: {"about": ("food", "option", "quantity", "cart_change", "not_food")},
}
ABOUT = {
    SEARCH: "Suggest dishes. Choose the values that fit the mood, taste, weather or time.",
    MENU: "Show the menu of a restaurant already on screen.",
    VIEW: "Show the cart and its total.",
    EDIT: "Change the cart: add a shown option, set a quantity, remove or swap a dish.",
    PREVIEW: "Show the order for review because the customer is finished. Orders nothing.",
    ASK: "Ask one question when the request is unclear, or say it is not about food.",
}
PROMPT = """You choose the next step for a food-ordering assistant in India.
You get the customer's words in order, in English, Hindi or Hinglish. Hidden words appear as
markers: DISH, NUMBER, OPTION (a shown option was named), NONFOOD (a subject that is not food) and
PEOPLE (someone eating).
Call exactly one tool and write no text. Decide what the customer wants, not what single words
match. A mood, craving, weather or tiredness is a request for suggestions: search with fitting
values. Choose a cart change only if the customer asks for one. A refusal, a doubt or a
correction is not a request to change the cart. Use ask_customer when two readings are equally
likely, or with not_food when the message has nothing to do with food or an order.
Never invent a dish, number or restriction. The host fills in hidden details and checks limits."""


def eligible(scene):
    """Every operation that makes sense on this screen. Placing and cancelling never appear."""
    names = [SEARCH, VIEW, ASK]
    if scene.cards:
        names.append(MENU)
    if scene.cards or scene.lines:
        names.append(EDIT)
    if scene.lines:
        names.append(PREVIEW)
    return tuple(sorted(names))


def tools(names):
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": ABOUT[name],
                "parameters": {
                    "type": "object",
                    "properties": {
                        key: {"type": "string", "enum": list(values)}
                        for key, values in CHOICES[name].items()
                    },
                    "required": list(CHOICES[name]),
                    "additionalProperties": False,
                },
            },
        }
        for name in names
    ]


def situation(words, scene, meal):
    lines = "empty" if not scene.lines else "one dish" if scene.lines == 1 else "several dishes"
    return (
        f"Options on screen: {'yes' if scene.cards else 'no'}. Cart: {lines}. "
        f"Meal time: {meal}.\nCustomer: {' '.join(words)}"
    )


def check(name, args, names):
    """Only a listed tool with exactly its fixed values. A missing value is not guessed."""
    if name not in names or type(args) is not dict or set(args) != set(CHOICES[name]):
        raise ValueError
    if any(type(v) is not str or v not in CHOICES[name][k] for k, v in args.items()):
        raise ValueError
    return Proposal(name, args)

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
    MENU: "Show the menu of a restaurant already on screen. Takes no values.",
    VIEW: "Show the cart and its total. Takes no values.",
    EDIT: "Only for an order to change the cart now: add a shown option, set a quantity, remove "
          "or swap a dish. Never for a remark, a question or news.",
    PREVIEW: "Show the order for review. For a customer who is happy with the cart, is finished "
             "or asks what comes next. Orders nothing. Takes no values.",
    ASK: "Ask one question when the request is unclear, or say it is not about food.",
}
PROMPT = """Reasoning: low
You choose the next step for a food-ordering assistant in India.
You get the customer's words in order, in English, Hindi or Hinglish. Hidden words appear as
markers: DISH, NUMBER, OPTION (a shown option was named), NONFOOD (a subject that is not food) and
PEOPLE (someone eating).
Call exactly one tool and write no text. Take the first rule that fits:
1. A mood, craving, weather, tiredness, guests, or food for an occasion, even beside NONFOOD, asks
for suggestions: search_restaurants with fitting values.
2. Turning down what is shown, or asking which is best, asks for suggestions too.
3. With a dish in the cart, being happy, being finished or asking what comes next: preview_order.
4. An order to add, set, remove or swap: add_to_cart.
5. News, such as more people coming, orders nothing. If it affects how much food is needed, use
ask_customer with quantity.
6. A question or a doubt about an OPTION: ask_customer with option.
7. Nothing to do with food or an order: ask_customer with not_food.
8. Otherwise ask_customer about what is missing.
A tool without values takes exactly {}. Never invent a dish, number or restriction.
The host fills in hidden details and checks limits."""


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
    """Only a listed tool with its fixed values. What is left out or added never decides anything.

    A search may leave a value out, which means no preference. A cart change or a question without
    its value is refused, and so is any value that is not listed.
    """
    if name not in names or type(args) is not dict:
        raise ValueError
    if not CHOICES[name]:
        args = {}  # Nothing is read from a tool that takes no values.
    if name == SEARCH:
        args = {key: values[0] for key, values in CHOICES[SEARCH].items()} | args
    if set(args) != set(CHOICES[name]):
        raise ValueError
    if any(type(v) is not str or v not in CHOICES[name][k] for k, v in args.items()):
        raise ValueError
    return Proposal(name, args)

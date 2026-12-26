"""Everyday wordings and what each one asks for. Written by hand, with no evaluator text.

`X` stands for a food. A case is (group, text, wanted), where `wanted` uses the reference's names.
`most` is in rupees and inclusive, so "under 300" is 299.99.
"""

BELOW = 0.01
FOODS = ("chicken", "paneer", "biryani", "dosa", "rice", "salad", "egg", "prawn", "noodles")

ASKING = """X
some X please
show me something related to X
something related to X
something with X
anything with X in it
i feel like having X
can i get X
do you have X
do you have any X dishes
X dishes
X items
i'm craving X
i am craving some X today
got any good X
suggest a nice X dish
suggest a X dish
recommend some X
looking for X
i am looking for some good X
what X do you have
which X dishes are available
what are the X options
options for X
X options
X based dishes
something made with X
something containing X
dishes that have X
show X related items
different types of X
X varieties
list all X dishes
is there any X
where can i get X
X would be nice
i want to eat X
i want X for lunch
i would love some X
get me X
give me some X
find me X nearby
best X near me
tasty X please
X type dishes
some kind of X
maybe some X
how about X
let's have X
hey genie show me X
could you please show me some X dishes
show me what you have in X
i was thinking of having X
in the mood for X
mood for X
any X available right now
please find X
hmm X i think
X, please
X!!
X mein kuch accha suggest karo
X ka kuch dikhao
X ki dish dikhao
X wali dish chahiye
mujhe X chahiye
mujhe X khana hai
X khana hai
aaj X khane ka mann hai
kuch X wala dikhao
koi accha X batao
koi X hai kya
X milega kya
X dikhao
X mein kya hai
X mein kya milega
X se bana kuch dikhao
kya X hai
bhai X dikha do
thoda X ho jaye
X ke options dikhao
X se related kuch dikhao""".splitlines()

SPELLED = {
    "chicken": "chiken chickn chicken's चिकन", "paneer": "panner paner panir पनीर",
    "biryani": "biriyani briyani biriani बिरयानी", "dosa": "dosas dosai डोसा",
    "noodles": "noodle noodels नूडल्स", "salad": "salads sallad सलाद",
    "rice": "चावल chawal", "egg": "eggs anda अंडा", "prawn": "prawns jhinga",
}

UNDER = """X under 300
X under Rs 300
X under Rs. 300
X under Rs.300
X under rs300
X under ₹300
X under ₹ 300
X under INR 300
X under 300 rupees
X under 300rs
X under 300 bucks
X under 300/-
X below 300
X below ₹300
X less than 300
X for less than 300 rupees
X cheaper than 300
under 300 X
show me X that costs less than 300
X priced under 300
X under three hundred
X under 3 hundred
X 300 ke andar
X 300 rupaye ke andar
300 ke andar X dikhao
X 300 se kam
X 300 se kam mein
300 rupaye se kam ka X
X 300 se neeche
X 300 रुपये से कम""".splitlines()
UP_TO = """X within 300
X within ₹300
X up to 300
X upto 300
X upto Rs 300
X max 300
X 300 max
X maximum 300
X at most 300
X at most ₹300
X not more than 300
X no more than 300
X not over 300
X 300 or less
X 300 or below
X budget 300
X, my budget is 300
my budget is ₹300, show X
X in a budget of 300
X with a budget of Rs. 300
X in 300
X for 300 rupees
X for ₹300
X in ₹300
X tops 300
i have 300 rupees, show X
i can spend 300 on X
X that doesn't cost more than 300
X 300 tak
X 300 rupaye tak
300 tak ka X
X 300 rupaye mein
X 300 mein
X budget 300 hai
mera budget 300 hai X dikhao
X 300 रुपये तक""".splitlines()

TIME = """X in 30 minutes
X within 30 minutes
X in under 30 minutes
X under 30 min
X in less than 30 minutes
X within half an hour
X in 30 mins
X that arrives in 30 minutes
X delivered within 30 minutes
i need X in 30 minutes
X 30 minute mein
X 30 minute ke andar
aadhe ghante mein X chahiye""".splitlines()

SPICE = {
    "spicy": """spicy X
something spicy with X
very spicy X
X that is spicy
X but spicy
teekha X
X teekha chahiye
masaledar X""".splitlines(),
    "mild": """mild X
X but mild
not spicy X
X that is not spicy
X not too spicy
less spicy X
no spice X
kam teekha X
X kam mirchi wala
X teekha nahi chahiye""".splitlines(),
}

WITHOUT = """X without A
X with no A
X, no A
no A, X please
A free X
A-free X
X, i am allergic to A
i'm allergic to A, show X
i have a A allergy, show me X
X excluding A
X but avoid A
X that doesn't have A
X that does not contain A
X not containing A
i can't eat A, suggest X
i cannot have A. show X
X bina A ke
bina A X dikhao
mujhe A se allergy hai, X dikhao
X, A nahi chahiye
A mat dalna, X chahiye""".splitlines()
AVOID = {
    "dairy": ("dairy", "milk"), "gluten": ("gluten",), "soy": ("soy", "soya"),
    "peanut": ("peanuts", "peanut", "groundnut"), "tree_nut": ("tree nuts", "cashew", "almonds"),
    "egg": ("egg", "eggs"), "shellfish": ("shellfish", "prawns", "crab"),
}
SEVERAL = """X without A and B
X without A or B
X no A, no B
X with no A and no B
X, allergic to A and B
i am allergic to A and B, show X
i'm allergic to A, B. show me X
X without A, B
A and B free X
X, no A or B please
X avoid A and B
i can't have A or B, X please
X bina A aur B ke
mujhe A aur B se allergy hai X dikhao""".splitlines()

DIET = {
    "veg": """veg X
vegetarian X
X, i am vegetarian
i'm vegetarian, show X
only veg X
pure veg X
X veg only
veg wala X
X शाकाहारी""".splitlines(),
    "jain": """jain X
X, i am jain
jain friendly X
X for a jain
jain wala X""".splitlines(),
    "eggetarian": """eggetarian X
i am eggetarian, show X
X, i'm eggetarian""".splitlines(),
}

CUISINES = """C
C food
C dishes
show me C food
some C please
i want C
something C
suggest something from C cuisine
C cuisine under 400
any C restaurants
C restaurants
which places serve C
C khana dikhao
kuch C dikhao
C mein kuch accha
i feel like eating C today
in the mood for C food""".splitlines()

REJECTED = [  # `N` must not appear. `X`, if there, must.
    "i don't want N", "anything but N", "not N please, something else", "N nahi, kuch aur dikhao",
    "something other than N", "bored of N, suggest something", "i dislike N, what else is there",
    "N ke alawa kuch dikhao", "not N, X", "X instead of N", "i don't feel like N, show me X",
    "N nahi, X dikhao", "show X, not N", "i am tired of eating N, give me X under 400",
]

TOGETHER = [
    ("spicy X under 300 without dairy", dict(most=300 - BELOW, spice="spicy", allergens={"dairy"})),
    ("mild X within 350, no gluten", dict(most=350, spice="mild", allergens={"gluten"})),
    ("X under Rs. 400 in 40 minutes, no egg", dict(
        most=400 - BELOW, minutes=40, allergens={"egg"})),
    ("veg X upto 350 without soy and dairy", dict(
        most=350, diet="veg", allergens={"soy", "dairy"})),
    ("jain X below 400 that arrives in 45 minutes", dict(
        most=400 - BELOW, minutes=45, diet="jain")),
    ("i'm allergic to egg and soy, show me spicy X under ₹400", dict(
        most=400 - BELOW, spice="spicy", allergens={"egg", "soy"})),
    ("2 plates of X under 700", dict(most=700 - BELOW, units=2)),
    ("X for 3 people within 900", dict(most=900)),
    ("teekha X 300 ke andar bina dairy ke", dict(
        most=300 - BELOW, spice="spicy", allergens={"dairy"})),
    ("gluten free X in 35 minutes under 450 rupees", dict(
        most=450 - BELOW, minutes=35, allergens={"gluten"})),
    ("show me something related to X under Rs 350, i am allergic to tree nuts", dict(
        most=350 - BELOW, allergens={"tree_nut"})),
    ("mujhe 400 tak ka X chahiye, egg nahi", dict(most=400, allergens={"egg"})),
]


def cases():
    for text in ASKING:
        for food in FOODS:
            yield "asking", text.replace("X", food), dict(food=food)
    for food, words in SPELLED.items():
        for word in words.split():
            for text in ("X", "show me some X", "X under 400", "kuch X dikhao"):
                extra = dict(most=400 - BELOW) if "400" in text else {}
                yield "spelling", text.replace("X", word), dict(food=food) | extra
    for group, texts, most in (("under", UNDER, 300 - BELOW), ("up to", UP_TO, 300)):
        for text in texts:
            for food in ("chicken", "paneer", "rice"):
                yield group, text.replace("X", food), dict(food=food, most=most)
    for text in TIME:
        for food in ("chicken", "rice"):
            yield "time", text.replace("X", food), dict(food=food, minutes=30)
    for spice, texts in SPICE.items():
        for text in texts:
            for food in ("chicken", "paneer", "biryani"):
                yield spice, text.replace("X", food), dict(food=food, spice=spice)
    for text in WITHOUT:
        for label, words in AVOID.items():
            for word in words:
                yield "without", text.replace("X", "rice").replace("A", word), dict(
                    food="rice", allergens={label})
    pairs = (("dairy", "gluten"), ("egg", "soy"), ("peanut", "dairy"), ("shellfish", "egg"))
    for text in SEVERAL:
        for one, two in pairs:
            yield "several", text.replace("X", "biryani").replace("A", one).replace(
                "B", two), dict(food="biryani", allergens={one, two})
    for diet, texts in DIET.items():
        for text in texts:
            for food in ("biryani", "rice", "paneer"):
                yield "diet", text.replace("X", food), dict(food=food, diet=diet)
    for text in CUISINES:
        for name in ("south indian", "north indian", "chinese", "street food", "seafood",
                     "healthy", "desserts"):
            extra = dict(most=400 - BELOW) if "400" in text else {}
            yield "cuisine", text.replace("C", name), dict(cuisine=name) | extra
    for text in REJECTED:
        for no, yes in (("chicken", "rice"), ("rice", "chicken"), ("biryani", "paneer")):
            extra = dict(food=yes) if "X" in text else {}
            if "400" in text:
                extra["most"] = 400 - BELOW
            yield "rejected", text.replace("X", yes).replace("N", no), extra | dict(
                unwanted={no})
    for text, wanted in TOGETHER:
        for food in ("chicken", "rice", "biryani"):
            yield "together", text.replace("X", food), dict(food=food) | wanted

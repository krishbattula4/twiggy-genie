"""What may be shown again, saved or sent. Three separate decisions, each closed by default.

- `private` text is hidden from the page, never saved and never sent.
- Saving, in the customer's own history, refuses `personal` text and needs every word to be known
  (`language.history_text`).
- Sending to a model refuses all of that and more (`stays_here`), and needs every word to be on a
  shorter public list exactly as the customer typed it (`sendable_words`).

The message is judged as typed, before any spelling repair, and once more afterwards. A repair can
therefore neither hide a private word nor invent one. No list recognises every private sentence.
"""

import re
import unicodedata

from .words import EVERYDAY, FOOD, MEANINGS, OFF_TOPIC, SENDABLE

_DIGIT = (
    "zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|"
    "shunya|ek|do|teen|chaar|char|paanch|panch|chhe|chhah|saat|aath|nau"
)
_SPELLED = re.compile(rf"\b(?:{_DIGIT})(?:[\s,.-]+(?:{_DIGIT})){{3,}}\b")
_NUMERIC = re.compile(r"(?:\d[\s.,()-]*){6,}")
_AMOUNT = re.compile(r"(?<!\d)\d{1,3}(?:,\d{2,3})+(?!\d)")
_DIRECT = re.compile(
    r"@|https?:|www\.|\b[a-z0-9_-]{24,}\b|\b(?=[a-z]*\d)(?=\d*[a-z])[a-z0-9]{10,}\b"
)
# Subjects whose mention in a statement usually brings the detail with it.
_SUBJECT = re.compile(
    r"\b(pass(?:word|code|port)|pin|otp|cvv|token|secret|api key|bearer|jwt|credentials?|upi|ifsc|"
    r"(?:account|card|phone|mobile|contact) number|aadha{1,2}r|pan card|phone|mobile|whatsapp|"
    r"e-?mail|call me|text me|address|flat|apartment|building|street(?! food)|road|lane|colony|"
    r"landmark|pincode|floor|sector|my name|naam|born|birthday|date of birth|"
    r"i live(?! (?:for|on|without|to)\b)|"
    r"i stay(?! (?:\w+ )?(?:veg|vegetarian|jain|eggetarian|away|hungry|off|within|under|below)\b)|"
    r"i work(?! up\b)|my (?:home|house|office|hostel|room))\b"
    r"|पासवर्ड|फोन|मोबाइल|ईमेल|पता|नाम|ओटीपी"
)
_ASKING = re.compile(
    r"^(?:(?:and|so|ok|okay|hi|hello)\s+)?(?:how|where|what|why|can|could|do|does|is|are|will|"
    r"should|kaise|kya|kahan)\b"
)
# Circumstances that are nobody's business outside this app, even in harmless words.
_PERSONAL = re.compile(
    r"\b(home|house|ghar|office|hotel|hostel|room|school|college|hospital|clinic|doctor|medicine|"
    r"medical|tablets?|pills?|sick|ill|illness|unwell|bimar|fever|bukhar|stomach|pain|pregnan\w*|"
    r"diabet\w*|disease|surgery|blood|cancer|depress\w*|anxi\w*|stress\w*|weight|wife|husband|"
    r"mother|mom|mummy|father|dad|papa|son|daughter|kids?|child|children|baby|brother|sister|"
    r"boyfriend|girlfriend|partner|friends?|dost|family|parents|boss|birthday|anniversary|age|old|"
    r"salary|bank|loan|money|god|pray\w*|temple|mandir|mosque|masjid|church|gurudwara|hindu|"
    r"muslim|islam\w*|christian|sikh|buddhist|religio\w*|ramzan|ramadan|roza|vrat|upvas|fasting|"
    r"navratri|alone|akela|akeli|lonely|sad|cry\w*|life|died?|dying|dead|death|kill\w*|hurt\w*|"
    r"police|legal|vote|political)\b"
    # Ordinary words that together say where somebody is, what they take or how they live.
    r"|\b(?:meet|leave|drop|deliver|wait|come|keep|send)\b.*\b(?:outside|inside|gate|door|near|"
    r"behind|opposite|back|lobby|reception|guard|security|window)\b"
    r"|\b(?:go|going|went|gone|move|moving|stay|staying) (?:out|away|abroad|back)\b"
    r"|\b(?:take|taking|took|on)\b.*\b(?:every|daily)\b"
    r"|\b(?:on|keep|keeping|observ\w*) (?:a |my |the )?fast\b"
)
_NOT = r"(?:not|never|cannot|cant|can't|dont|don't|won't|stop|nahi|nahin|mat|unable|only|allowed)"
_WE = r"(?:i am|i'm|im|i was|i will be|i'll be|we are|we're|we were|we will be|they are|they're|" \
    r"main|hum|no one is|nobody is|nobody|koi)"
# Harmless words can still tell a private story. These shapes describe a person, not an order.
_STORY = re.compile(
    # Feelings, unless they are the kind people have about food.
    r"\bfeel(?:s|ing)?\b(?! (?:like|lazy|hungry|bored|sleepy|adventurous|tired|starved|famished)\b)"
    r"|\b(?:give up|go on|had enough|want out|end it|take it any ?more|(?:finish|done with) "
    r"everything|never want|not (?:okay|ok|good)|theek nahi)\b"
    # Trouble with eating, and rules somebody lives by.
    rf"|\b{_NOT}\b(?: \w+){{0,2}} (?:eat|eating|eaten|chew\w*|swallow\w*|digest\w*|kha\w*)\b"
    r"|\b(?:cannot|cant|can't|can not|not allowed to) (?:have|take|keep|drink|go|stop|get)\b"
    r"|\b(?:eating for|eat(?:ing)? (?:too|very|only|every))\b|\bhad too\b"
    r"|\b(?:eat|eating) less\b|\b(?:be|am|get) (?:lighter|heavier)\b|\blast (?:meal|dinner)\b"
    r"|\bthan i can pay\b|\btoo many\b|\bkeep\b.*\bdown\b"
    r"|\bthrow(?:ing)? up\b|\b(?:until|till|before|after) "
    r"(?:evening|morning|night|dark|sun\w*|we)\b"
    r"|\b(?:my|mera|meri) sugar\b|\bsugar (?:is|badh\w*|high|low|level)\b"
    # Money trouble.
    r"|\b(?:they|we|i|still) owe\b(?!\?)|\bowe (?:me|us|them|others|a)\b"
    r"|\b(?:cannot|not|late|need to|my|mera|meri)\b(?: \w+){0,2} pay\b|\bpay\b.*\b(?:late|back)\b"
    r"|\bleft with\b"
    # Where somebody is, and when.
    rf"|\b{_WE}\b(?: \w+){{0,3}}? (?:out(?! of ideas)|here|in(?! (?:the |a )?(?:mood|hurry))|"
    r"away|over|down|low|late|left|with|back|bahar|yahan|akel\w|saath)\b"
    r"|\b(?:i|we|they) (?:go|leave|come|wait|sleep)\b|\bget back\b|\bcome over\b"
    r"|\b(?:all|every) (?:day|night|evening|morning)\b"
    r"|\bis (?:always |not )?(?:here|in|away|open at)\b"
    # Going without, and wanting things to end.
    r"|\b(?:tired|bored|sick|stop|end|hate)\b(?: \w+){0,2} (?:everything|it all|all of it)\b"
    r"|\ball to stop\b"
    r"|\b(?:have|having|had|got|given?|gave) (?:nothing|no (?:food|meal|dinner|lunch|money))\b"
    r"|\b(?:all the time|our fast|my pay|some help|what others leave|being single)\b"
    r"|\b(?:usko|unko|mujhe) khana (?:mat|chhodo|nahi)\b|\bso (?:no one|nobody|not one)\b"
    r"|\bmakes? me\b"
    # Other people.
    r"|\b(?:he|she|him|his|her|hers|little ones?|(?:other|better) half|mine is|in love|my love|"
    r"left (?:me|us)|you and me|hot night)\b"
    r"|\b(?:love|want|need|miss|with|see|get) (?:you|them|usko)\b(?! to\b)"
    r"|\bstays? with\b|\bi took\b|\bandar nahi\b"
    r"|\bthey (?:do|did|hit|let|took|left|never|will)\b|\brid of them\b"
    r"|\btell (?:them|others|anyone|any one|no one|nobody)\b"
    r"|\b(?:usko|unko|kisi ko)\b.*\bbata\w*\b|\bmat bata\w*\b"
)
_PEOPLE = re.compile(
    r"\b(?:i|i'm|im|i'd|i've|my|me|mine|we|we're|us|our|they|them|their|others|nobody|"
    r"no one|main|mera|meri|mere|mujhe|hum|humein|woh|usko|koi)\b"
)
# What makes a sentence with a person in it about food. Times of day do not: they also say when
# somebody is home.
_ABOUT_FOOD = FOOD.union(*(MEANINGS[name] for name in (
    "hunger", "eat", "suggest", "breakfast", "brunch", "lunch", "evening_snack", "dinner", "cheap",
    "costly", "fast", "rated", "sweet", "spicy", "hot", "mild", "light", "texture", "comfort",
    "cool", "weather", "feeling", "cart", "swap", "seller", "total",
)), {
    "something", "anything", "options", "option", "order", "cook", "craving", "mood", "budget",
    "add", "this", "these", "more", "checkout", "delivery", "hello", "hi", "hey", "thanks",
    "thank", "namaste", "get", "show", "dikhao", "kuch", "wala", "wali", "wale", "first",
    "second", "third", "ready", "hurry", "joining", "last", "usual",
}) - set(
    "morning subah evening shaam sham night raat tonight outside usually owe owed bill help "
    "any paying hold".split()
)
# Said about the options on screen or to Genie.
_ABOUT_THIS = re.compile(
    r"\bany of (?:them|these)\b|\bchanged my mind\b|\bgo ahead\b|\blooks good\b"
    r"|^(?:what|how) (?:do|can|should) i\b|^what (?:am|have) i\b"
)
# The page's own Track and Cancel buttons send an order's number. The service still checks whose
# order it is.
ORDER_NUMBER = re.compile(r"(?<![\w-])[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?![\w-])")
_DIET = re.compile(r"\b(halal|kosher|jain|vegan|veg|vegetarian|non-?veg|eggetarian)\b")
MAX_SENT_WORDS = 16
# Further reasons to keep a message from a model. History has its own rules above: it belongs to
# the customer, while these words would reach another company.
_KEPT_FROM_MODEL = re.compile(
    # Money: having little, owing, waiting for it. Asking for low prices is fine.
    r"\b(?:pay|pays|paid|paying|payday|owe|owed|owes|afford\w*|broke|saving|savings|rent|debt|loan|"
    r"salary|income|wages?|job|udhaar|udhar|karz|paise|paisa|naukri)\b"
    r"|\b(?:only|just|not|too|so) (?:have |got )?(?:a )?(?:little|less|short) (?:left|now|to)\b"
    # Eating: not eating, not wanting to, or being held to something, in either word order.
    r"|\b(?:no|not|never|dont|don't|didn't|cannot|can't|without|skip\w*|stop\w*|nahi|nahin|mat|kam|"
    r"less)\b(?: \w+){0,3} (?:eat\w*|ate|food|meals?|appetite|hungry|hunger|bhook\w*|khan[ae]|"
    r"khaan[ae]|khaya|khaun|breakfast|lunch|dinner)\b"
    r"|\b(?:eat\w*|ate|food|meals?|appetite|bhook\w*|khan[ae]|khaan[ae]|khaya|breakfast|lunch|"
    r"dinner)\b(?: \w+){0,2} (?:nahi|nahin|mat|never|nothing|chhod\w*|band)\b"
    r"|\b(?:pick|picking|picked) at\b|\b(?:on|in) (?:the |a |my )?(?:\w+ )?(?:train|flight|bus|"
    r"plane|car|taxi|cab)\b"
    r"|\bthey (?:give|gave|serve) me\b|\bi (?:eat|ate|skip\w*|can only|am only|only)\b"
    r"|\bonly (?:simple|soft|plain|light|bland|liquid|cold|warm)\b"
    # Anything that has gone on for a while, or happens regularly.
    r"|\b(?:for|since|these|last|past|few|some|many|kai|do|teen|har|every|most)\b(?: \w+)? "
    r"(?:days?|weeks?|months?|years?|nights?|din|hafte|mahine|saal)\b"
    r"|\b(?:always|as usual|these days|again as|hamesha|roz|daily)\b"
    # Handing something over: where, when and to whom.
    r"|\b(?:deliver|bring|leave|drop|put|come|call|ring|knock)\b.*\b(?:when|inside|outside|with|at|"
    r"after|before|by)\b"
    # Being on one's own, or somebody's special occasion.
    r"|\b(?:by myself|on my own|just me|single|first night|hot things|secret\w*|"
    r"without telling)\b"
    # Things ending or not mattering.
    r"|\b(?:sab|all|everything|it)(?: is| hai)? (?:khatam|over|finished|gone)\b|\bnothing matters\b"
    r"|\blast (?:meal|supper|dinner|food|bite)\b"
)
_PARTY = frozenset("person persons people guest guests everyone".split())
_INFLECTED = frozenset({"come", "came"})  # "coming" is on the public list.
# Never sent. What is wanted matters to the model, who wants it does not.
_FIRST_PERSON = frozenset(
    "i im ive id am my me mine myself we us our ours main mera meri mere mujhe hum humein hoon"
    .split()
)


def seen(raw):
    """The message as a reader sees it: one form per letter and nothing invisible."""
    text = unicodedata.normalize("NFKC", raw).casefold().replace("’", "'")
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


def private(raw):
    """Contact details, credentials, identity numbers and addresses. Fails towards hiding."""
    text = seen(raw)
    if _DIRECT.search(text) or _SPELLED.search(text) or _NUMERIC.search(_AMOUNT.sub(" ", text)):
        return True
    if not _SUBJECT.search(text):
        return False
    # "How do I change my address?" names a subject without giving anything away.
    return bool(re.search(r"\d", text)) or not _ASKING.match(text.strip())


def besides_order(raw):
    """The message without a complete order number."""
    return ORDER_NUMBER.sub(" ", raw.casefold())


def private_besides_order(raw):
    """Used to answer and to show a message. Saving and sending refuse the number itself."""
    return private(besides_order(raw))


def personal(raw):
    """Circumstances such as health, family or whereabouts. Not saved, and never sent.

    A sentence about a person is refused unless it is also about food or an order. This cannot
    recognise every private sentence, so the notice still asks people to leave such things out.
    """
    text = seen(raw)
    if private(raw) or _PERSONAL.search(text):
        return True
    if _ASKING.match(text) and re.search(r"\b(?:pay|owe)\b", text):
        return False  # "What do I owe?" asks about the cart.
    return bool(_STORY.search(text)) or bool(_PEOPLE.search(text)) and not (
        _ABOUT_THIS.search(text) or _ABOUT_FOOD & set(re.findall(r"[\w']+", text))
    )


def stays_here(raw, tidied=""):
    """Whether no model may see any of this message, on any path.

    `raw` is what the customer typed. `tidied` is the repaired and romanised form, if there is one:
    it can add a reason to refuse, never remove one.
    """
    return any(
        personal(text) or _KEPT_FROM_MODEL.search(seen(text)) is not None
        for text in (raw, tidied) if text
    )


def sendable_words(raw, tidied, words, typed):
    """The words allowed out, in order, or None when nothing about the message may be sent.

    Every word must be public and typed by the customer. One unknown or repaired word keeps the
    whole message here, because the rest of a sentence can say what the hidden word was about.
    """
    text = seen(raw)
    if stays_here(raw, tidied) or _SUBJECT.search(text) or _DIET.search(text):
        return None
    if len(words) > MAX_SENT_WORDS:  # A long message is a story, not a request.
        return None
    sent = []
    for word, kind in words:
        if word in _FIRST_PERSON:
            continue
        if kind != "option" and word not in typed:
            return None  # A guess about what was meant is not something the customer said.
        # The strict parser's spelling is undone, so the model reads what the customer meant.
        word = {"describe": "about", "dont": "not"}.get(word, word)
        public = kind == "word" and word in SENDABLE or kind == "other" and word in EVERYDAY
        shown = word if public or word in _INFLECTED else (
            "NONFOOD" if word in OFF_TOPIC  # That it isn't food matters. Which subject does not.
            else "PEOPLE" if word in _PARTY
            else {"number": "NUMBER", "dish": "DISH", "option": "OPTION"}.get(kind)
        )
        if shown is None:
            return None
        # Runs of dishes or numbers never reveal how many there were.
        if not (sent and shown == sent[-1]):
            sent.append(shown)
    return tuple(sent) or None

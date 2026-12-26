"""What may be shown again, saved or sent. Three separate decisions, each closed by default.

- `private` text is hidden from the page, never saved and never sent.
- Saving also needs every word to be known (`language.history_text`).
- Sending also needs `sendable_words`, which has its own shorter public list.

A list of safe words does not make every combination safe. Spelled digits, contact details and
personal circumstances are therefore refused for the message as a whole.
"""

import re

from .words import OFF_TOPIC, SENDABLE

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
    r"i live|i stay|i work|my (?:home|house|office|hostel|room))\b"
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
# The page's own Track and Cancel buttons send an order's number. The service still checks whose
# order it is.
_ORDER = re.compile(r"(?<![\w-])[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?![\w-])")
_DIET = re.compile(r"\b(halal|kosher|jain|vegan|veg|vegetarian|non-?veg|eggetarian)\b")
MAX_SENT_WORDS = 16


def private(raw):
    """Contact details, credentials, identity numbers and addresses. Fails towards hiding."""
    text = raw.casefold()
    if _DIRECT.search(text) or _SPELLED.search(text) or _NUMERIC.search(_AMOUNT.sub(" ", text)):
        return True
    if not _SUBJECT.search(text):
        return False
    # "How do I change my address?" names a subject without giving anything away.
    return bool(re.search(r"\d", text)) or not _ASKING.match(text.strip())


def besides_order(raw):
    """The message without a complete order number."""
    return _ORDER.sub(" ", raw.casefold())


def private_besides_order(raw):
    """Used to answer and to show a message. Saving and sending refuse the number itself."""
    return private(besides_order(raw))


def personal(raw):
    """Circumstances such as health, family or whereabouts. Never saved or sent."""
    return private(raw) or bool(_PERSONAL.search(raw.casefold()))


def sendable_words(raw, words):
    """The words allowed out, in order, or None when nothing about the message may be sent."""
    text = raw.casefold()
    if personal(raw) or _SUBJECT.search(text) or _DIET.search(text):
        return None
    if len(words) > MAX_SENT_WORDS:  # A long message is a story, not a request.
        return None
    sent = []
    for word, kind in words:
        # The strict parser's spelling is undone, so the model reads what the customer meant.
        word = {"describe": "about", "dont": "not"}.get(word, word)
        shown = word if kind == "word" and word in SENDABLE else "NONFOOD" if (
            word in OFF_TOPIC  # That it isn't food matters. Which subject it is does not.
        ) else {
            "number": "NUMBER", "dish": "DISH", "option": "OPTION",
        }.get(kind, "OTHER")
        # Runs of unknown words or numbers never reveal how many there were.
        if not (sent and shown == sent[-1]):
            sent.append(shown)
    if 2 * sent.count("OTHER") > len(sent):
        return None  # Mostly unknown: too little to choose from.
    return tuple(sent)

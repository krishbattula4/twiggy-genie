"""Which shown options a message picks: "the first and the third", "ok that one, two of them".

Every word of the message has to be understood before anything is picked. One word that is not
known, a doubt, a condition or a question means there is no pick here, and the other rules decide.
Clock times never count as quantities. Nothing here calls a tool or changes a cart.
"""

import re
from dataclasses import dataclass

from ..allergens import label
from .commands import _ACTION, _DOUBT
from .language import INDEX, TRANSLATE, WORDS
from .words import AVOIDANCE, FOOD, MEDICAL, NUMBERS, ORDINALS

_PLACE = {k: v for k, v in (INDEX | ORDINALS).items()} | {"last": -1, "aakhri": -1, "middle": 0}
_COUNT = {k: v for k, v in (WORDS | NUMBERS).items() if k not in {"do", "pair", "couple"}}
_AND = frozenset("and aur plus with & + , ; . then phir along".split())
_OR = frozenset("or ya / either".split())
_NOT = frozenset("not nahi nahin no except".split())
_MARK = frozenset("option options number numbers item items choice".split())
_UNIT = frozenset("plate plates piece pieces portion portions serving servings".split())
_THAT = frozenset(
    "this that it same wahi wohi vahi yahi usko isko woh yeh ye wo those them yours".split()
)
_GIVE = frozenset(
    "add put take taking get grab give have want choose select pick order send bring include daal "
    "laga lagao daalo dalo dal dedo de dijiye jod jodo rakho rakh lelo le lunga "
    "loonga lungi loongi lenge "
    "chahiye chalega chalegi mangwa manga bhejo bhej go going done".split()
)
# "I want biryani" may ask for a search. "Add the biryani" and "the biryani" mean the one shown.
_TAKING = frozenset(
    "the add put take taking choose select pick daal daalo dalo jod jodo rakho "
    "rakh lelo go wala wali".split()
)
_FILL = frozenset(
    "please pls plz ok okay okie fine cool alright right sure yes yeah yep yup haan ha "
    "ji i me us my we will would ll the a an in into to cart basket for of one ones "
    "wala wali wale wale dish dishes let lets just only sirf bas so well now ab bhai yaar bhaiya "
    "can could you kar karo kardo karna krdo do lo na mein main mujhe hum humein ko hai theek "
    "thik both dono too also as bhi toh to hi really think thanks actually "
    "with chalo hmm hm oh teeno from there these se ho jo ye ke ki ka".split()
)
# "The first one looks good" is praise. It is no order until something asks for it.
_LIKES = frozenset(
    "great nice good looks look sounds sound perfect like love loved accha acha achha "
    "tasty yummy lovely best mast badhiya".split()
)
# "Go with your pick": what Genie itself suggested a moment ago.
_YOURS = re.compile(
    r"\b(?:your|ur|the|aapk[aei]|tumhar[aei]) (?:own )?(?:pick|choice|suggestion|recommendation|"
    r"recommended(?: one)?|favou?rite|pasand)\b|\b(?:whatever|what|the one|jo) (?:you|aapne|tumne) "
    r"(?:said|suggest(?:ed)?|recommend(?:ed)?|picked|pick|bola|kaha|chose)\b"
)


@dataclass(frozen=True)
class Picks:
    """`items` are (option, count or None). An option of None is the dish being talked about."""

    items: tuple = ()
    left: tuple = ()  # Options named only to be left out.
    either: bool = False  # "One or two": the customer has not decided.
    asked: bool = False  # A word asked for it, more than a bare reference.
    instead: bool = False


def _tokens(text):
    text = re.sub(r"\binstead of\b|\brather than\b", " INSTEAD ", text)
    text = re.sub(r"\b(?:one|1|ek) (?:of )?(?:each|every)\b(?: of)?|\bek ek\b", " EACH ", text)
    text = re.sub(r"\bmake (?:that|it)(?: an?)? (?=option\b|number\b)", "take ", text)
    text = re.sub(r"\bgimme\b", "give me", text)
    text = re.sub(r"\b(?:each|every\w*) (?:of us|person|one of us)\b|\bper (?:head|person)\b|"
                  r"\ball of us\b", " PEOPLE ", text)  # How many that is was not said.
    text = re.sub(r"\bas well\b|\balong with\b", " and ", text)
    text = re.sub(r"\ba (?:couple|pair) of\b", "2", text)
    text = re.sub(
        r"\bi(?: would|'d| d)? (?:really )?like (?=the|to|option|number|that|it)\b", "take ", text
    )
    found = re.findall(r"INSTEAD|EACH|YOURS|PEOPLE|\w+|[,;.&+/?]", text)
    return [TRANSLATE.get(w, w) for w in found]


def _names(tokens, names):
    """Runs of words that say the name of one shown dish become ("name", option or None)."""
    cards = [set(re.findall(r"\w+", name.casefold())) for name in names]
    cards = [words | {w[:-1] for w in words if w.endswith("s")} for words in cards]
    known = set().union(*cards) if cards else set()
    result, i = [], 0
    while i < len(tokens):
        run = []
        while i < len(tokens) and tokens[i] in known and tokens[i] not in _FILL | _GIVE | _AND:
            run.append(tokens[i])
            i += 1
        if not run:
            result.append(tokens[i])
            i += 1
            continue
        fits = [n for n, words in enumerate(cards, 1) if set(run) <= words]
        if not set(run) & FOOD and len(fits) != 1:
            result += run
        else:
            result.append(("name", fits[0] if len(fits) == 1 else None, bool(fits)))
    return result


def picks(text, names):
    """What the message picks from the options shown, or None when any word is unclear."""
    tokens = _names(_tokens(_YOURS.sub(" YOURS ", text)), names)
    total = len(names)
    items, left, either, asked, instead = [], [], False, False, False
    count = each = None
    marked = refuse = joined = named = liked = False
    for i, token in enumerate(tokens):
        after = tokens[i + 1] if i + 1 < len(tokens) else ""
        before = tokens[i - 1] if i else ""
        option = None
        if isinstance(token, tuple):
            if token[1] is None:
                return None
            option, named = token[1], True
        elif token == "YOURS":
            option, asked = "that", True
        elif token == "EACH":
            each = 1
            continue
        elif token == "each":
            each, count = count or 1, None
            continue
        elif token == "instead":
            instead = True
            continue
        elif token == "INSTEAD":
            refuse = instead = True
            continue
        elif token in _MARK:
            marked = True
            continue
        elif token in _PLACE:
            place = _PLACE[token]
            option = total if place == -1 else (total + 1) // 2 if place == 0 else place
        elif token.isdecimal() or token in _COUNT:
            value = int(token) if token.isdecimal() else _COUNT[token]
            if token in {"one", "ek"} and (
                before in _THAT or before in {"the", "which"} or before in _PLACE
            ):
                continue
            counts = after in _UNIT | _MARK | {"of", "x"} | _PLACE.keys() or isinstance(
                after, tuple
            )
            if (after in _UNIT or not marked) and items and not joined and items[-1][1] is None:
                items[-1][1] = value  # "The first, two plates"
                continue
            if counts and not (marked and after in _MARK):
                if count is not None or not 1 <= value <= 99:
                    return None
                count = value
                continue
            if marked:
                option = value
            elif count is None and 1 <= value <= 99:
                count = value  # Two bare numbers, or one before "that one". Settled below.
                if after in _AND | _OR and tokens[i + 2 : i + 3] and str(tokens[i + 2]).isdecimal():
                    option, count, marked = value, None, True
            else:
                return None
        elif (
            token == "do"
            and (isinstance(after, tuple) or after in _PLACE or after in _UNIT)
            and (before not in _GIVE | {"kar"})
        ):
            count = 2  # "Do teesra": two of the third.
            continue
        elif token in _UNIT or token == "x":
            continue
        elif token in _AND:
            joined = joined or token not in {".", ","} or bool(items)
            if token in {",", ".", ";"} and items and items[-1][1] is None and _amount(after):
                joined = after not in _UNIT and not _then_that(tokens[i + 1 :])
            continue
        elif token in _OR:
            either = True
            joined = True
            continue
        elif token in {"nahi", "nahin"} and items and not refuse:
            left.append(items.pop()[0])  # Hindi refuses what it has just named.
        elif token in _NOT:
            refuse = True
            continue
        elif token in _THAT:
            if token in {"it", "them", "those", "this"} and items:
                continue
            option = "that"
        elif token in _GIVE:
            if refuse:
                return None  # "Don't add the second one"
            asked = True
            continue
        elif token in _FILL:
            continue
        elif token in _LIKES:
            liked = True
            continue
        else:
            return None
        if option is None:
            continue
        if option != "that" and not 1 <= option <= total:
            return None
        if refuse:
            left.append(option)
            refuse = False
            continue
        same = next((x for x in items if x[0] == option), None)
        if same:
            same[1] = count or same[1]
        else:
            items.append([option, count])
        count, joined = None, False
    if refuse and items and not left:  # "Option two nahi"
        left.append(items.pop()[0])
    if count is not None and not items and asked and not left:
        items, count = [["that", count]], None  # "Give me two", with one dish in question.
    if liked and not asked:
        return None
    if count is not None:
        if len(items) != 1 or items[0][1] is not None:
            return None
        items[0][1] = count
    if len(items) > 1:
        items = [x for x in items if x[0] != "that"]
    if not items or len(items) > 5:
        return None
    if named and len(items) == 1 and not (set(map(str, tokens)) & _TAKING):
        return None  # A dish name alone may as well be a new search.
    return Picks(
        tuple((None if o == "that" else o, n or each) for o, n in items),
        tuple(None if o == "that" else o for o in left),
        either and len(items) > 1,
        asked,
        instead,
    )


def _amount(token):
    return isinstance(token, str) and (token.isdecimal() or token in _COUNT)


def _then_that(rest):
    """ "..., two of them", "..., 2 plates"."""
    return len(rest) > 1 and rest[1] in _UNIT | {"of", "please"} or len(rest) == 1


def mentioned(text, names, bare_numbers=False):
    """Every shown option a message refers to, whatever else it says."""
    found, marked = [], False
    for token in _names(_tokens(text), names):
        if isinstance(token, tuple):
            option = token[1]
        elif token in _PLACE:
            place = _PLACE[token]
            option = len(names) if place == -1 else (len(names) + 1) // 2 if not place else place
        elif token in _MARK:
            marked = True
            continue
        elif token.isdecimal() or token in WORDS and token not in {"one", "do", "ek"}:
            value = int(token) if token.isdecimal() else WORDS[token]
            option = value if marked or bare_numbers else None
        else:
            marked = marked and token in _AND | _OR | {"between"}
            continue
        if option and option not in found and 1 <= option <= len(names):
            found.append(option)
    return found


_SAME = re.compile(
    r"^(?:(?:ok|okay|and|aur|also|actually|haan|yes|please|oh|add|get|give me|daal do) )*(?:"
    r"(?:my|mere|meri|the) \w+ (?:also |bhi |too )?(?:wants?|needs?|will have|would like)"
    r"(?: to have)? (?P<a>\w+)(?: of (?:it|that|those|the same))?(?: (?:too|also|as well))?"
    r"|(?P<b>\w+) (?:more )?of (?:the )?(?:same|that|those|it)(?: (?:again|please|too|one))*"
    r"|(?P<c>\w+)(?: (?:aur|more))? (?:for )?(?:my|mere|meri) \w+(?: ke liye)?(?: "
    r"(?:bhi|too|also))?"
    r"(?: (?:add|daal|chahiye|karo|kar|do|de))*"
    r"|(?:another|one more)(?: one)? for (?:my \w+|me|him|her|them)(?: too)?"
    r"|(?:the )?same (?:again|thing again|one again)|same (?:for|to) (?:my \w+|me)(?: too)?"
    r"|(?:wahi|wohi|yahi) (?:phir se|dobara|ek aur|aur ek)(?: (?:add|daal|de|do|kar|karo))*"
    r")(?: please)?\W*$"
)
_ONE_FOR = re.compile(
    r"((?:\bkar ?do|\bkardo|\bkaro|\bmake it \w+)),? (?:ek|one) (?:for )?(?:my|mere|meri) \w+"
    r"(?: ke liye)?(?: (?:bhi|too))?\W*$"
)


def same_again(text):
    """How many more of the dish just added: "my brother wants one too". None when not said."""
    found = _SAME.match(text)
    if not found:
        return None
    word = next(filter(None, found.groups()), "one")
    if word in {"another", "a", "the", "it", "that", "same", "also", "more", "some"}:
        return 1
    value = int(word) if word.isdecimal() else 2 if word == "do" else _COUNT.get(word)
    return value if value and value <= 20 else None


def spoken(m):
    """The tidied words of a message. Tidying writes "about" as "describe" for the strict parser."""
    return " ".join(m.text.split()).replace("describe", "about")


def without_reason(text):
    """ "Make it two, one for my brother": the total was already said."""
    return _ONE_FOR.sub(r"\1", text)


_ATE = re.compile(
    r"\b(?:had|ate|eaten|eating|khaya|khayi|khaaya|kha(?: \w+)?)\b.*\b(?:yesterday|last night|kal|"
    r"earlier|already|all week|every ?day|today|subah|this morning|before|twice|parso)\b"
    r".*\b(?:not|no|nahi|something else|different|kuch aur|alag|enough)\b"
    r"|\b(?:not|no|nahi) [\w ]{2,30}\b(?:again|phir se|dobara)\b"
)


def had_enough(m):
    """Foods named only because they were eaten lately: "I had pizza yesterday, not that again"."""
    return {w for w in m.dish.split() if w in FOOD} if _ATE.search(m.text) else set()


_ASIDE = re.compile(
    r"^(?:(?:no|not|nahi|na|ok|okay|hmm|oh|actually)[ ,.]+)*(?:leave (?:it|that)|never ?mind|"
    r"forget (?:it|that)|rehne do|chhod[ho]* ?(?:do)?|(?:that |that is |it |it is |its )?too "
    r"(?:many|much)|(?:bahut |thoda )?zyada (?:hai|ho gaya))[ ,.!-]+(?=\w)"
)


def after_aside(text):
    """ "Leave it, just finish the order": what follows the remark, or an empty string."""
    rest = _ASIDE.sub("", text, count=1)
    return rest if rest != text else ""


_ENOUGH = re.compile(
    r"^(?:(?:no|not|nahi|na|actually|sorry|wait|oh|hmm|ok|okay|arre)[ ,.]+)*"
    r"(?:(?:just|only|sirf|bas) )?(\w+)(?: (?:plates?|portions?))?(?: (?:hi|only"
    r"|will|would|is|be))*"
    r" (?:fine|enough|ok|okay|theek|thik|kaafi|kafi|sufficient|do)(?: (?:hai|h|rahega))?\W*$"
)


def only_that_many(text):
    """ "No, just one is fine": the number wanted in all, or None."""
    found = _ENOUGH.match(text)
    if not found:
        return None
    value = int(found[1]) if found[1].isdecimal() else _COUNT.get(found[1])
    return value if value and value <= 20 else None


_TALKED_ABOUT = re.compile(
    r"\b(?:the|that) one (?:that )?(?:we|i|you)(?: (?:were|was|are|am|just|have|had))* "
    r"(?:tal?k\w*|ask\w*|discuss\w*|mention\w*|said|describ\w*)(?: about)?\b"
)
_WHOSE = (
    r"(?:(?:whichever|which ever|jo|the one (?:that|which|with)|the)"
    r"(?: (?:one|has|have|is|hai|with|the))* )?"
)
_AFTER = (
    r"(?: (?:one|wal[aie]|option|dish|price|rating|rated|of (?:them|these|those|the lot)|"
    r"hai|ho))*(?! (?:first|pehle|to|se))"
)
_BEST = tuple(
    (name, re.compile(rf"\b{_WHOSE}(?:{shape})\b{_AFTER}"))
    for name, shape in (
        (
            "mild",
            r"least spicy|mildest|least hot|sabse (?:kam|less) (?:teekh[aie]|spicy|mirch\w*)"
            r"|sabse (?:phik[aie]|halk[aie])",
        ),
        ("hot", r"most spicy|spiciest|hottest|sabse (?:zyada )?(?:teekh[aie]|spicy)"),
        (
            "price",
            r"cheapest|lowest price\w*|least expensive|sabse (?:sast[aie]|cheap)"
            r"|sast[aie](?= wal[aie]\b)",
        ),
        ("time", r"fastest|quickest|soonest|sabse (?:jaldi|fast)(?: (?:aane|wal[aie]))*"),
        (
            "rating",
            r"(?:best|highest|top)(?: |-)(?:rated|rating)|top one|best one(?= )"
            r"|sabse (?:ach?ch?h?[aie]|badhiya)(?: rating)?",
        ),
    )
)


def _rank(name, card):
    dish = card["dish"]
    eta = (card.get("eta") or {}).get("total_minutes")
    return {
        "mild": dish["spice_level"],
        "hot": -dish["spice_level"],
        "price": dish["price"],
        "time": eta if eta is not None else 9999,
        "rating": -(dish.get("rating") or 0),
    }[name]


def placed_best(text, cards):
    """ "The cheapest", "jo sabse kam teekha ho" become the number of that option."""
    text = _TALKED_ABOUT.sub("that one", text)
    if len(text.split()) == 1:
        return text  # "Cheapest" alone asks for a list in that order.
    for name, shape in _BEST:
        if found := shape.search(text):
            ranks = [_rank(name, card) for card in cards]
            number = f" option {ranks.index(min(ranks)) + 1} "
            return " ".join((text[: found.start()] + number + text[found.end() :]).split())
    return text


_CORRECTION = re.compile(
    r"\b(?:actually (?:no|not|scrap that)|(?:no|not|nahi|are nahi) wait|wait (?:no|not)|"
    r"scrap that|sorry|i mean|no no|not not|nahi nahi|on mind)\b[ ,.]*"
)
_CLAUSE = re.compile(r"[,.;!\n]+| - ")
_PRAISE_ONLY = re.compile(r"\b(?:let me|lemme|first|pehle)\b")


def _harmless(rest):
    """Whether what stands beside an order says nothing that could change or doubt it."""
    words = rest.split()
    return not (
        _DOUBT.search(rest)
        or _ACTION.search(rest)
        or _PRAISE_ONLY.search(rest)
        or re.search(r"\d", rest)
        or set(words) & (FOOD | _PLACE.keys() | {"instead"})
        or any(map(label, words))
        or set(words) & (MEDICAL | AVOIDANCE)
        or set(words) & (_COUNT.keys() | {"each", "everyone", "all", "sab"})
    )


def understood(text, names):
    """The picks of a whole message, of its last correction, or of its one clear clause."""
    parts = _CORRECTION.split(text)
    if len(parts) > 1 and parts[-1].strip():  # "Number three, actually no, number two"
        before = parts[0].strip(" ,.")
        last, first = picks(parts[-1], names), picks(before, names) if before else None
        if last and (first or not before):
            return last
        if first:
            return None  # What was picked first was taken back.
    if found := picks(text, names):
        return found
    clauses = [x.strip() for x in _CLAUSE.split(text) if x.strip()]
    if len(clauses) < 2:
        return None
    read = [(clause, picks(clause, names)) for clause in clauses]
    clear = [found for _, found in read if found]
    rest = " . ".join(clause for clause, found in read if not found)
    if len(clear) == 1 and clear[0].asked and _harmless(rest):
        return clear[0]  # "I'm running late, give me the second one"
    return None


def again_in_part(text):
    """The same as `same_again`, with a reason beside it: "one more, my roommate wants in"."""
    clauses = [x.strip() for x in _CLAUSE.split(text) if x.strip()]
    more = [same_again(clause) for clause in clauses]
    rest = " . ".join(c for c, n in zip(clauses, more, strict=True) if not n)
    found = [n for n in more if n]
    return found[0] if len(found) == 1 and (not rest or _harmless(rest)) else None


_MANY = "|".join(sorted((w for w in (_COUNT | {"do": 2}) if w.isascii()), key=len, reverse=True))
_MANY = rf"\d{{1,2}}|{_MANY}"
_NOT_THIS_MANY = re.compile(
    rf"^(?:(?:no|are|arre|nahi|not)[ ,]+)*({_MANY})(?: nahi)?[ ,]+"
    rf"(?:but |just |only |sirf |bas )*({_MANY})"
    r"(?: (?:hi|only|please|chahiye|kar|karo|do|kardo|plates?))*\W*$"
)


def rather(text):
    """ "Not two, just one", "do nahi ek hi chahiye": the second number, or None."""
    if not re.search(r"\b(?:not|nahi)\b", text):
        return None
    found = _NOT_THIS_MANY.match(text)
    if not found or found[1] == found[2]:
        return None
    old, new = (
        int(w) if w.isdecimal() else 2 if w == "do" else _COUNT.get(w) for w in found.groups()
    )
    return new if old and new and new <= 20 else None


_CLEAR = re.compile(
    r"^(?:(?:you know what|ok|okay|actually|please|no|not|just|hmm|chalo|leave it)[ ,.]+)*"
    r"(?:(?:clear|empty|remove|delete|scrap|hata do|hatao) (?:everything|it all|all of (?:it|them)|"
    r"the (?:whole|entire) (?:thing|cart|basket)|all|sab(?: kuch)?)"
    r"|sab(?: kuch)? (?:hata|hatao|nikal|khali)(?: ?(?:do|de|kar do|karo))?"
    r"|(?:let s |lets )?start (?:over|again|afresh)(?: from scratch)?)(?: please)?\W*$"
)
_NO_LONGER = re.compile(
    r"[ ,.]*\b(?:i |we )?(?:dont|do not) (?:want|need|like)(?: (?:it|this|that|them))"
    r"(?: (?:any ?more|now|at all))?(?=\W*$)"
)


def cleared(text):
    return bool(_CLEAR.match(text))


def taken_away(text):
    """ "Take it out, don't want it anymore": the removal without its reason."""
    rest = _NO_LONGER.sub("", text)
    return (
        rest
        if rest != text
        and re.search(
            r"\b(?:remove|delete|take (?:it|this|that) (?:out|off)|hata\w*|nikal\w*)\b", rest
        )
        else ""
    )


_POSTPONED = re.compile(
    r"\b(?:let me|lemme|need to|have to|will|i ll|gotta) (?:\w+ )?"
    r"(?:ask|check with|confirm with|talk to|think|discuss|consult)\b"
    r"|\b(?:ask|asking|check|checking|confirm|talk)(?: (?:with|to))?(?: \w+){1,3} first\b"
    r"|\b(?:be|come|coming|get) (?:right |just )?back\b(?: (?:in|after|later|soon|to))?|\bbrb\b"
    r"|\b(?:ask|check|confirm|talk|discuss)(?: (?:with|to|it with))? (?:him|her|them|everyone|"
    r"(?:the )?others|my \w+)\b"
    r"|\b(?:cannot|dont) decide\b|\bthink about it\b|\bsoch (?:ke|kar) \w+"
    r"|\bgive me (?:a |few |a few |some |\w+ )?(?:min\w*|sec\w*|moment)\b"
    r"|\b(?:aata|aati|aate) (?:hu|hoon|hun|hain)\b|\bwapas aa(?:ta|ti|ke|kar|unga|ungi)\b"
    r"|\bp(?:u|oo)ch+(?: ?(?:ke|kar))? (?:ke |kar )?(?:bat|bol)\w+\b"
    r"|\b(?:leave|keep) (?:it|that|this) (?:there|as it is|as is|in there)\b"
)
_STILL_ASKS = re.compile(
    r"\?|\b(?:add|remove|show|review|checkout|hungry|suggest|recommend|swap|replace|menu|price|"
    r"options|daal|jod|dikha\w*|make it|order (?:it|now|kar)|budget|allerg\w*)\b"
)


def postponed(text):
    """ "Let me ask my wife first", "10 min mein aata hu": nothing is wanted right now."""
    return bool(_POSTPONED.search(text)) and not _STILL_ASKS.search(text)


_MISTAKE = re.compile(
    r"^(?:(?:are|arre|oh|hey|oops|uff)[ ,.!]+)*(?:oops|(?:it was |that was |by "
    r"|my )?(?:a )?mistake|"
    r"galti(?: se| ho)?(?: ga[iy]\w*)?|wrong one)(?: (?:hai|sorry))?[ ,.!-]+(?=\w)"
)


def without_apology(text):
    """"Galti ho gayi, idli hata do": the request after the excuse."""
    return _MISTAKE.sub("", text)

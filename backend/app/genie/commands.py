"""Direct orders in everyday words: "bhai 2nd wala add krdo na", "chuck in number 2 as well mate".

A message is a command only when one whole clause of it is an instruction and nothing else in it
doubts, denies, delays or quotes that instruction. Slang, forms of address and spelling slips do
not matter then, and a remark that merely contains "add" or "two" never fits. The result is the
plain form of the same order, which passes every later check like any other message.
"""

import re

from .language import INDEX
from .language import WORDS as COUNTS
from .phrases import romanised
from .reader import near_to
from .words import KNOWN, NUMBERS, ORDINALS

_SMALL = {k: v for k, v in (COUNTS | NUMBERS | {"ek": 1, "one": 1}).items() if 1 <= v <= 12}
_PLACES = {k: v for k, v in (INDEX | ORDINALS).items() if k.isascii()} | {
    "pehla": 1, "pehli": 1, "pehle": 1, "pahla": 1, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4,
    "5th": 5, "teesra": 3, "tisra": 3, "chautha": 4,
}

# Words that carry no instruction. They may stand anywhere in one.
_FILLER = frozenset(
    "please pls plz plss plis kindly bhai bhaiya bhaisaab bhaisahab bhaiyya yaar yar yr boss bro "
    "broo brother buddy mate man dude guys genie didi sir madam ji na naa da macha machan machi "
    "anna akka guru ustad arre are oye oi hey hi hello ok okay okie dokie okey sure thing cool "
    "alright right chalo chal bas ab abhi now quickly quick fast jaldi fatafat turant only "
    "just actually then so and aur also too well bhi hi toh phir haan han yes yeah yep ya "
    "aiyo ayyo lol thanks".split()
)
# Anything here means the message is not a plain instruction.
_DOUBT = re.compile(
    r"[?\"“”]|\b(?:not|no|never|dont|don't|doesn't|didn't|cannot|can't|won't|shouldn't|isn't|"
    r"nahi|nahin|nai|mat|if|agar|maybe|perhaps|shayad|might|could|would|should|wait|ruko|later|"
    r"baad|before|after|yesterday|kal|said|says|say|told|tells|asked|bola|boli|bolta|"
    r"bolti|kaha|was|were|had|tha|thi|used|think|thinking|soch\w*|wonder\w*|suppose|"
    r"imagine|almost|nearly|instead|unless|until|jab|tab|why|how|what|which|kya|kyun|kaise|kaun|"
    r"kitn\w*|forget|cancel|undo|too (?:much|many)|zyada|joking|kidding|mazaak|example)\b"
)
_TYPOS = {
    "krdo": "kardo", "krdu": "kardo", "karde": "kardo", "krde": "kardo", "krna": "karna",
    "kro": "karo", "kr": "kar", "mak": "make", "mke": "make", "tht": "that", "ths": "this",
    "hav": "have", "ill": "i'll", "im": "i'm", "wid": "with", "wth": "with", "qty": "quantity",
    "qnty": "quantity", "outta": "out of", "lets": "let's", "lemme": "let me", "wanna": "want",
    "gimme": "give me", "dedo": "de do", "lelo": "le lo", "dal": "daal", "isse": "isko",
    "ise": "isko", "usse": "usko", "wo": "woh", "waala": "wala", "waali": "wali", "waale": "wale",
    "opshun": "option", "optn": "option", "opt": "option", "num": "number", "no": "number",
    "thats": "that's", "chekout": "checkout", "checkot": "checkout", "chk": "check",
    "baske": "basket", "secnd": "second", "scnd": "second", "secon": "second", "thrd": "third",
    "vikalp": "option", "vyanjan": "dish", "jodo": "add", "sub": "sab",
    "pce": "piece", "pcs": "pieces", "plt": "plate",
}
_VOCABULARY = frozenset(
    "add put chuck toss throw slide drop stick grab give take include order send bring remove "
    "delete scrap ditch swap replace change exchange make bump increase reduce quantity plate "
    "plates option number basket cart checkout payment first second third fourth fifth pehla "
    "doosra dusra teesra chautha hata hatao nikal nikalo badal khali kardo daalo dish item with "
    "into place three four five".split()
)
_N = r"(?:\d{1,2}|" + "|".join(sorted(_SMALL, key=len, reverse=True)) + ")"
_WHICH = (
    rf"(?:(?P<k>{_N}|do) (?:plates?|pieces?|portions?) (?:of )?)?(?:the )?"
    rf"(?:(?:option|number|dish|item) (?P<n1>{_N}|do)|(?P<n2>{_N}|do) number"
    rf"|(?P<o>{'|'.join(sorted(_PLACES, key=len, reverse=True))}))"
    r"(?: number)?(?: (?:wal[aie]|one|option|dish|item))?(?: k[aei])?"
)
_THE = r"(?:(?:the|that|this|woh|yeh|ye|jo|my) )*"
_CART = r"(?:(?:added )?(?:in|into|to|on|onto)(?: (?:the|my))?(?: (?:cart|basket|order|list))?)"
_KAR = (r"(?:kar ?(?:do|de|dijiye|dijiyega|dena|dein|lo|le|na)|karo|karna(?: hai)?|kijiye|kariye|"
        r"bana (?:do|de|dijiye))")
_DO = r"(?:do|de|dijiye|dijiyega|dena|dein|lo|le|o)"
_GIVE_HINDI = (
    rf"(?:(?:cart mein|cart me|order mein) )?(?:daal {_DO}|daalo|dalo|(?:add|jod|shamil|pakka"
    rf"|final|"
    rf"order|book|select|pack) (?:{_KAR}|{_DO})|rakh {_DO}|rakho|bhej {_DO}|bhejo|de {_DO}|dijiye|"
    rf"dijiyega|thok {_DO}|laga {_DO}|lagao|chahiye|chalega|chalegi|le lo|le aao|lao|la do|"
    rf"mangwa {_DO}|manga {_DO}|mangao|khila {_DO}|add)(?: (?:cart mein|cart me))?"
)
_GIVE = (
    r"(?:(?:i'll|i will|let me|let's|can i|i|we'll|we) )?(?:add|put|chuck|toss|throw|bung|slide|"
    r"pop|stick|get|grab|give|take|have|want|send|include|order|pick|choose|bring|go (?:with|for))"
    r"(?: (?:me|us))?(?: in)?"
)
_IT = (r"(?:(?:it|this|that|isko|usko|yeh|ye|woh|(?:this|that|the|my|yeh|ye|woh|cart)"
       r"(?: (?:wal[aie]|current))? ?(?:dish|item|one|thing|order)?|cart wal[aie](?: dish)?|"
       r"mer[aie] (?:dish|order|item)|jo (?:dish |item )?cart (?:mein|me) hai(?: usko)?))")
_LEAVE = r"(?:(?:from|out of|off|of)(?: (?:the|my))? (?:cart|basket|order))"
_FORMS = [(name, re.compile(rf"(?:{shape})")) for name, shape in (
    ("add", rf"{_GIVE} {_THE}{_WHICH}(?: {_CART})?"),
    ("add", rf"{_THE}{_WHICH} (?:hai )?{_GIVE_HINDI}"),
    ("add", rf"(?:cart mein|cart me) {_THE}{_WHICH} {_GIVE_HINDI}"),
    ("add", rf"{_THE}{_WHICH} (?:add|in)"),
    ("set", r"(?:(?:make|change|set|bump|increase|reduce|raise|i need|i want)"
            r"|(?:keep|bring|take|put)(?= (?:it|this|that|the quantity|quantity)\b))"
            r"(?: (?:it|this|that|the|quantity|plates?))*(?: (?:up|down))?(?: (?:to be|to|as|at))? "
            rf"(?P<c1>{_N})(?: (?:plates?|pieces?|portions?|servings?))?"),
    ("set", rf"(?P<c2>{_N}|do) (?:plates?|pieces?|portions?) {_KAR}(?: (?:isko|usko|it))?"),
    ("set", rf"(?:(?:isko|usko|quantity|plates?|matra) )+(?P<c3>{_N}|do)(?: plates?)? {_KAR}"),
    ("set", rf"(?P<c5>{_N}|do) (?:plates?|pieces?|portions?) (?:rakho|rakh {_DO}|chahiye)"),
    ("set", rf"(?:{_N}|do) (?:ki|ke) (?:jagah|badle) (?P<c6>{_N}|do)(?: plates?)? {_KAR}"),
    ("set", rf"(?P<c4>{_N}) {_KAR}(?: (?:isko|usko|it))?"),
    ("clear", r"(?:empty|clear)(?: (?:the|my|out))* (?:cart|basket)"),
    ("clear", rf"(?:(?:the|my|mera|pura|poora) )*(?:cart|basket) (?:(?:pura|poora) )?(?:khali"
              rf"|clear|empty|saaf) {_KAR}"),
    ("remove", rf"(?:remove|delete|scrap|ditch|get rid of|lose) {_IT}(?: {_LEAVE})?"),
    ("remove", rf"(?:take|get|chuck|throw|toss|kick|pull) {_IT}(?: (?:off|out|{_LEAVE}"
               rf"|out {_LEAVE}))"),
    ("remove", rf"(?:(?:{_IT}|cart se) ){{0,4}}(?:hata|hataa|nikal|nikaal|remove|delete) ?"
               rf"(?:{_DO}|{_KAR})(?: (?:isko|usko|cart se))*"),
    ("swap", rf"(?:swap|replace|change|exchange|switch) {_IT} (?:with|for|to|by) {_THE}{_WHICH}"),
    ("swap", rf"(?:(?:swap|badal|change) {_KAR} )?{_IT} (?:ko )?{_THE}{_WHICH} se"
             rf"(?: (?:badal|swap|change|replace)(?: ?(?:{_KAR}|{_DO}))?)?"),
    ("swap", rf"{_IT} (?:badal|change|replace|swap) ?(?:ke|kar|kar ke|karke) {_THE}{_WHICH} "
             rf"(?:{_KAR}|{_GIVE_HINDI})"),
    ("swap", rf"(?:iske|iski|uske|uski|{_IT} (?:ke|ki)) (?:jagah|badle) {_THE}{_WHICH} "
             rf"(?:{_KAR}|{_GIVE_HINDI})"),
    ("checkout", r"(?:(?:i'm|we're|all) done )?(?:let's |i want to |take me to |go to "
                 r"|proceed to )?"
                 r"(?:checkout|check out|pay|payment|(?:place|finish|complete|confirm|finali[sz]e)"
                 r"(?: (?:the|my|this|it))*(?: order)?)"),
    ("checkout", rf"(?:payment|checkout|bill|order)(?: (?:place|final|confirm|pakka|laga|banao|"
                 rf"bana|pe|par))* (?:{_KAR}|{_DO}|chalo|banao)"),
)]
_NAMED = re.compile(  # "The second one looks great", which only names it
    rf"{_THE}{_WHICH}(?: (?:hai|he|h|dikh|lag|raha|rahi|mast|ach?ch?ha|accha|badhiya|sahi|theek|"
    r"zabardast|looks?|sounds?|seems?|is|very|really|bahut|good|nice|great|perfect|best|tasty))*"
)
_THAT_ONE = re.compile(rf"(?:wahi|wohi|usko|usi ko|woh) {_GIVE_HINDI}|(?:add|take|get) (?:it|that)")


_AGAIN = re.compile(  # "I'll take the second one, add it", "only one plate, reduce it"
    rf"(?:add|reduce|increase|update|change|remove|do) (?:it|this|that)|(?:kam|zyada"
    rf"|{_THAT_ONE.pattern}"
    rf"|cart mein rakho|update) ?(?:{_KAR})?"
)
_ACTION = re.compile(
    r"\b(?:add|put|remove|delete|hata\w*|nikal\w*|swap|replace|change|badal\w*|switch|instead|"
    r"jagah|badle|checkout|order|make|set|increase|reduce|ditch|empty|khali)\b(?! gaya)"
)


def _value(word):
    if word is None:
        return None
    return int(word) if word.isdecimal() else 2 if word == "do" else (
        _SMALL.get(word) or _PLACES.get(word)
    )


def _tidy(clause):
    words = []
    for word in re.findall(r"#?[\w']+", clause):
        word = _TYPOS.get(word.replace("#", "option "), word.replace("#", "option "))
        if len(word) > 3 and not word.endswith(("ed", "ing", "s")) and word not in (
            _VOCABULARY | _FILLER | KNOWN
        ):  # "Remov it" is a slip. "Removed it" tells a story.
            near = near_to(word, _VOCABULARY)
            word = near[0] if len(near) == 1 else word
        words += word.split()
    text = re.sub(r"\b(?:as well|jaldi se|saath mein?|mere liye|go ahead and|(?:list|soochi|suchi) "
                  r"(?:ka|ki|ke|mein se))\b", " ", " ".join(words))
    text = re.sub(r"\balong with this\b", " ", text)
    return " ".join(w for w in text.replace("ek kaam karo", " ").split() if w not in _FILLER)


def _read(clause):
    for name, shape in _FORMS:
        if found := shape.fullmatch(clause):
            groups = found.groupdict()
            which = _value(next((groups[k] for k in ("n1", "n2", "o") if groups.get(k)), None))
            count = _value(next((v for k, v in groups.items() if k[0] in "ck" and v), None))
            return name, which, count
    return None


def command(raw, unknown=()):
    """The order in its plain form, or None when this is not clearly one single instruction."""
    text = romanised(raw)
    text = re.sub(  # "Can you add the second one?" is a polite order, not a question.
        r"^\W*(?:(?:can|could|would|will) (?:you|u)|kya aap)\b(.*?)\?*\s*$", r"\1", text
    )
    text = re.sub(
        r"\bwhat(?:'s| is)? (?:i(?:'ve)? (?:already )?(?:have|got)|in (?:my|the) cart)\b",
        "this", text,
    )
    if _DOUBT.search(re.sub(r"\bno\.? ?(?=\d)", "number ", text)):
        return None
    found, named, rest_of_it = [], None, []
    for part in re.split(r"[,.;!\n]+| - ", text):
        clause = _tidy(part)
        read = _read(clause)
        words = clause.split()
        if not read and len(words) > 2:  # "Machaan add the second one": a form of address.
            for rest, spare in ((words[1:], words[0]), (words[:-1], words[-1])):
                if spare in unknown and (read := _read(" ".join(rest))):
                    break
        if read:
            found.append(read)
        elif match := _NAMED.fullmatch(clause):
            named = _value(next((v for v in match.groupdict().values() if v), None))
        elif named and _THAT_ONE.fullmatch(clause):
            found.append(("add", named, None))
        elif not (found and _AGAIN.fullmatch(clause)):
            rest_of_it.append(clause)
    if _ACTION.search(" . ".join(rest_of_it)):
        return None  # "Badal do isko, pehla wala de do" is a swap in two parts, not an extra dish.
    if len({*found}) != 1:
        return None  # Nothing clear, or two different steps.
    name, which, count = found[0]
    if name in {"add", "swap"} and not which or name == "set" and not count:
        return None
    return {
        "add": f"add {count} of option {which}" if count else f"add option {which}",
        "set": f"make it {count}", "remove": "remove it",
        "clear": "empty my cart", "swap": f"swap this for option {which}", "checkout": "checkout",
    }[name]

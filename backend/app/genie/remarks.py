"""What people say about an order without giving an instruction.

"Nothing more for me", "bas ho gaya", "not today", "that looks like a lot" and "are these fresh?"
all name no dish and no change. Each one is told apart here by its shape, never by a stored
sentence, and leads only to an answer, a question, replacements to choose from, or a review. None
of those changes a cart or places an order.
"""

import re

from .phrases import romanised
from .reader import OPEN, WORD, Reading, tidy
from .words import FOOD, MEANINGS, TOPICS

_SHORT = {
    "thats": "that is", "its": "it is", "im": "i am", "ill": "i will", "ive": "i have",
    "lets": "let us", "let's": "let us", "dont": "do not", "wont": "will not", "cant": "can not",
    "won't": "will not", "can't": "can not", "cannot": "can not", "didnt": "did not",
    "isnt": "is not", "doesnt": "does not", "arent": "are not", "whats": "what is", "me": "mein",
    "hogaya": "ho gaya", "gya": "gaya", "nahin": "nahi", "nai": "nahi", "nhi": "nahi",
    "ye": "yeh", "yehi": "yahi", "jyada": "zyada", "ziada": "zyada", "kafi": "kaafi",
    "ok": "okay", "badhiye": "badho", "badhte": "badho", "badhao": "badho", "badhein": "badho",
    "badhe": "badho", "ise": "iske", "isse": "iske", "mainne": "maine", "kyon": "kyun",
    "age": "aage", "pura": "poora", "thik": "theek", "maja": "maza", "mazaa": "maza",
    "acha": "accha", "achha": "accha", "kuchh": "kuch",
}
_ENDINGS = (("n't", " not"), ("'re", " are"), ("'s", " is"), ("'m", " am"), ("'ll", " will"),
            ("'ve", " have"), ("'d", " would"))


def _plain(m):
    """One spelling per word, a comma for every pause, and "?" kept apart."""
    raw = m.raw.replace("काम", "kaam")  # Its sound is spelled like "kam", which means less.
    text = " ".join(romanised(raw).casefold().replace("\u2019", "'").split())
    out = []
    for word in re.findall(r"[^\W_]+(?:'[^\W_]+)?|[?]|[^\w\s']+", text):
        if not word[0].isalnum():
            out.append("?" if "?" in word else ",")
            continue
        # English "me" is a person. "Isme", "baad me" and the like are Hindi.
        if word == "me" and out and out[-1] in {"for", "to", "from", "give", "let", "show", "with"}:
            out.append(word)
            continue
        word = _SHORT.get(word, word)
        for ending, full in _ENDINGS:
            if word.endswith(ending):
                word = word[: -len(ending)] + full
        out.append(word)
    return " ".join(out).strip(" ,")


_END = (
    r"(?= ?(?:$|,|\?|\b(?:for (?:me|us|now|today|tonight|this|the|my)|from (?:me|us|my|our)|now|"
    r"today|tonight|here|then|thanks|thank|please|bhai|yaar|boss|so|and|to (?:me|us|add|order|"
    r"pick|choose|get)|needed|required|okay|really|chahiye|hai|bas|ab|on (?:my|our)|i think|i am|"
    r"we are|let|you can|just|nicely|perfectly|just fine|well|fine|on this|in (?:this|the|my))\b))"
)
_THINGS = (
    r"(?:food|foods|items?|dish(?:es)?|things?|orders?|additions?|stuff|khana|cheez|cheezein|bhi|"
    r"kuch|koi)"
)
# "Nothing more", "I don't need anything else", "aur kuch nahi", "kuch aur nahi chahiye"
_NO_MORE = re.compile(
    r"\b(?:nothing|no|none|not|nah|nope)\b(?: (?:need|want|require|think|we|i|do|a|any|anything|"
    r"to|add|adding|wanting|needing|order|ordering|have|be|get|getting|looking for)){0,5} "
    rf"(?:more|else|further|extra|other|additional)\b(?: {_THINGS})?{_END}"
    r"|\bno (?:more |other |further )?(?:changes?|additions?|extras?)\b"
    r"|\b(?:nothing|not (?:a thing|anything)) (?:left |more )?to (?:add|change|pick|choose|order)\b"
    r"|\bkuch(?: (?:bhi|aur))? (?:add|order|jodna|badalna)? ?nahi (?:karna|jodna|badalna|mangana)\b"
    r"|\bnot (?:change|add|adding|changing) (?:anything|a thing)\b"
    rf"|\baur(?: (?:{_THINGS}|ab|to|toh|hi|zyada))* nahi\b(?! (?:hai kya|aaya|aa rah\w|mila))"
    r"|\b(?:kuch|koi)(?: bhi)? aur nahi\b(?! hai kya)|\baur (?:kuch )?mat (?:daal|add|jod|"
    r"dikh)\w*\b"
    r"|\biske (?:alawa|siva) (?:aur )?(?:kuch|koi) nahi\b"
    r"|\b(?:ab )?der mat (?:kar\w*|lagao)\b|\bab (?:aur )?(?:sabr|intezaar|wait) nahi\b|"
    r"\bkuch (?:nahi )?(?:badalna|jodna) (?:nahi)?\b"
)
_COMPLETE = re.compile(
    # The order as a whole: "that's all", "this will do", "that covers us"
    r"\b(?:that|this|it|these|those)(?: (?:is|are|will be|would be|should be|about|just|"
    r"pretty much|"
    rf"basically|really|more than))* (?:all|everything|it|enough|sufficient|plenty){_END}"
    r"|\b(?:that|this|it|these)(?: (?:will|should|would|just|about|pretty much))* "
    rf"(?:do|does it|covers? (?:it|us|me|everything|all|everyone)|suffices?|completes? \w+){_END}"
    # The customer: "I'm done", "we are all set", "all sorted here", "ready when you are"
    r"|\b(?:i|we) (?:am|are|think i am|think we are)(?: (?:all|now|pretty much|quite|totally|"
    r"good and|"
    rf"just|finally|about))* (?:done|set|finished|sorted|ready|through|good|covered|settled){_END}"
    r"|\b(?:i|we) (?:am|are)(?: \w+)? (?:happy|satisfied|content|fine|okay|good|pleased) with "
    r"(?:this|it|these|what|everything|my|our|the)\b"
    rf"|\ball (?:done|set|sorted|ready|good|finalised|finalized){_END}|\bgood to go\b"
    r"|\bready (?:to (?:order|go|proceed|pay|check ?out|continue|finish|wrap|confirm|move)|when\w* "
    r"you are)\b"
    r"|\b(?:done|finished|through|finish)(?: with)?(?: (?:my|the|all|all the))? (?:choosing|"
    r"ordering|picking|adding|selecting|browsing|shopping|looking|deciding|order|cart|list|"
    r"selections?|choices?)\b"
    r"|\b(?:have|got|has|picked|chosen|added|selected|gotten)(?: (?:everything|all|what|whatever|"
    r"exactly|just|that|of|it|the things))+ (?:i|we)(?: \w+)? (?:need\w*|want\w*|came)\b"
    rf"|\b(?:have|got|picked|chosen|added|selected) (?:everything|it all){_END}"
    r"|\b(?:everything|all|cart|order|list|selection|basket|this|it|that)(?: (?:in|here|on)(?: "
    r"\w+)?)? (?:is|looks|seems|sounds|feels)(?: (?:all|just|about|pretty|perfectly|quite))* "
    rf"(?:right|correct|complete|in order|final|finalised|finalized|sorted|set|ready){_END}"
    r"|\b(?:everything|all|cart|order|basket)(?: here)? (?:is|looks|seems|sounds)(?: \w+)? "
    rf"(?:good|fine|great|perfect|okay|nice){_END}"
    # Hindi and Hinglish: "bas itna hi", "mera ho gaya", "sab theek hai"
    r"|\bbas(?: (?:bhai|yaar|ab|itna|itne|yahi|mera|hamara|sab|ji|to|toh|hi|abhi|ke liye))* "
    r"(?:itna|itne|yahi|ho gaya|kaafi|enough|done|theek|hai)\b"
    r"|\b(?:itna|itne|yahi)(?: (?:se|hi|sab|to|toh|bas|abhi|ke liye|mein|bhi))* (?:hi|kaafi|bas|"
    r"chahiye|chahiye tha|bahut|kaam (?:chal|ho)\w*|theek|sahi)(?: (?:hai|tha|hoga|rahega|\w*ega|"
    r"jayega))?(?= ?(?:$|,|\b(?:chahiye|bas|hai|ab|aaj|abhi|mere|hamare|bhai|yaar)\b))"
    r"|\b(?:mera|meri|mere|hamara|humara|sab|sabka|order|list|cart|kaam|selection|apna|chunna|"
    r"choose|select)(?: (?:kaam|order|sab|bhi|ab|bas|to|toh|hi|cart|bilkul|ekdum|list|ka|se|kuch|"
    r"karna))* (?:ho gaya|ho gayi|ho chuka|ho chuki|poora|complete|taiyaar|taiyar|ready|theek|sahi|"
    r"set|done|final)\b"
    r"|\b(?:yeh|bilkul|ekdum)(?: (?:bilkul|ekdum|sab|hi|to|toh|bhi))* (?:sahi|theek|perfect|final|"
    rf"done|fix|pakka|set)(?: hai| rahega)?{_END}"
    r"|\b(?:main|hum|ab)(?: (?:bilkul|to|toh|ab|sab))* (?:taiyaar|taiyar|ready|tayyar)\b"
    r"|\b(?:jo|jitna) chahiye tha\b.*\b(?:liya|mil gaya|gaya)\b"
)
_ONWARD = re.compile(
    r"\b(?:wrap|finish|close|seal|round|tie)(?: (?:it|this|things|that|everything|the order|my "
    r"order|our order))?(?: (?:up|off|out))\b|\bfinish (?:it|this|the order|my order|things)\b"
    r"|\b(?:move|take|push|carry|bring|get|keep)(?: (?:it|this|that|things|us|the order|my order|"
    r"me))? (?:on|along|forward|ahead|further|going|moving|rolling|from here|started|"
    r"over the line)\b"
    r"|\b(?:proceed|go ahead|carry on|go on|onwards?)\b|\bnext (?:step|stage|part)\b"
    r"|\bsend (?:it|this|that|the order|my order) (?:through|off|in|across|out|over|on)\b"
    r"|\b(?:lock|book|punch|put) (?:it|this|that|the order|my order) (?:in|through)\b"
    rf"|\blet us (?:go|eat|order|do (?:this|it)|roll|get (?:it|this)|finali[sz]e){_END}"
    r"|\b(?:bat |baat )?aage (?:badh\w*|chal\w*|ka (?:kaam|step|process)|kar\w*|le)\b"
    r"|\b(?:chalo|chaliye|chalein|chal) (?:ab )?aage\b"
    r"|\b(?:pakka|final|confirm|lock|finali[sz]e)(?: hi)? (?:kar|karo|kardo|karna|karein|karte)\b"
    r"|\b(?:mangwa|manga|mangaa|bhij[vw]a|bhej|bula|order kar|order laga|final kar|finalise kar|"
    r"finalize kar|pack kar|pack karwa|khatam kar)(?: \w+)?(?: (?:lete|lo|do|dete|dijiye|lein|"
    r"dein|de|len|den|dena|lena))\b"
)
_CAN_WE = re.compile(r"^(?:\w+ ,? ?){0,3}?\b(?:can|could|shall|should|may) (?:we|you|i)\b")
_NEXT = re.compile(
    r"\bwhat (?:is |will )?(?:happens?|comes?|follows?|next)\b(?: (?:next|now|after(?:wards)?"
    r"(?: this| that)?|from here|then))*(?= ?(?:$|\?|,))"
    r"|\bhow (?:do|does|should|can) (?:i|we|this|it|the rest) (?:go|move|get|work|continue)"
    r"(?: (?:on|from|further|forward|ahead|here|now|next|onwards?))+\b"
    r"|\bhow (?:does|will) the rest (?:work|go|happen)\b"
    r"|\b(?:ab|aage|iske baad|iske aage|phir)(?: (?:aage|iske|baad|to|toh))* kya (?:hota|hoga|hogi|"
    r"karna|karu\w*|karein|kare)\b"
    r"|\b(?:anything|something|what|kuch)(?: is| else)? (?:left|remaining|pending|baki|baaki)\b"
    r"(?: (?:to do|for me|hai|hai kya|karna))*(?= ?(?:$|\?))"
    r"|\b(?:where|what) (?:to|do i|do we)(?: (?:go|click|press|tap|do))+(?: (?:next|now|from here))"
)
_RECALL = re.compile(
    r"\bwhat (?:all )?(?:did|have|am|are|had|do) (?:i|we)(?: \w+)? (?:pick\w*|add\w*|get\w*|got|"
    r"order\w*|choose|chos\w*|tak\w*|select\w*|put|have|having|so far)\b"
    r"|\bwhat (?:i|we) (?:have|am|are|picked|chose|added|selected|took|ordered)\b"
    r"|\bwhat(?: all)? is (?:in|inside) (?:there|it|this|my|the)\b"
    r"|\bhow many (?:did|have|do|had) (?:i|we)\b"
    r"|\b(?:maine|humne|hamne)(?: \w+)? kya(?: kya)? (?:liya|chuna|daala|dala|add|order|select|"
    r"mangaya|manga)\b"
    r"|\bkya kya (?:liya|chuna|daala|dala|add|select|le liya)\b"
    r"|\b(?:isme|iske andar|cart mein|abhi tak)(?: \w+)? kya(?: kya)?(?: (?:hai|rakha|liya|daala|"
    r"add))*(?= ?(?:$|\?))|\bkya kya hai(?: isme)?\b"
    r"|\b(?:did|have|am) i (?:miss|forg\w*|missing|left|missed|leave)\b|\bkuch (?:chhut|chhoot|reh|"
    r"bhool)\w*\b"
)
_LATER = re.compile(
    r"\b(?:not|abhi|aaj)(?: (?:right|just|abhi))* (?:now|today|tonight|yet|nahi|mat)\b"
    r"|\bnot (?:ordering|in the mood|interested|hungry|at the moment|this time|for now)\b"
    r"|\b(?:later|some other (?:time|day)|another (?:time|day)|next time|in a (?:while|bit))\b"
    r"|\b(?:baad mein|phir kabhi|kabhi aur|fir kabhi|thodi der|kal (?:dekh|kar|order|mang)\w*)\b"
    r"|\b(?:rehne|jaane) (?:do|de|dijiye|dete)\b|\bnever mind\b|\bno (?:thanks|thank you)\b"
    r"|\b(?:leave|drop|forget) (?:it|this|that)\b|\bhold (?:on|off|it|that)\b"
    r"|\b(?:give|need|want|take)(?: \w+)? (?:a|some|more|one|few)?(?: more)? ?(?:minutes?|moment|"
    r"second|sec|while|time)\b(?: to (?:think|decide|look))?"
    r"|\b(?:let mein|still|need to|have to|want to|will|main) (?:think\w*|decid\w*|consider\w*)\b"
    r"|\b(?:sochne|soch)(?: \w+)? (?:do|de|rah\w+|ke|kar|loon|lu|lun|lete)\b|\bruko\b|\bwait\b"
    rf"|^(?:okay |no ,? ?|sorry ,? ?)*nothing{_END}|\b(?:kuch|abhi) nahi(?: chahiye)?$"
)
_AMOUNT = re.compile(
    r"\b(?:too|so|very|quite|bit|way|rather|awfully|really) (?:much|many|little|less|few)"
    r"(?= ?(?:$|,|\?|\b(?:for|food|here|now|this|to|of|in|on|i|we|khana|really|maybe)\b))"
    r"|\b(?:a|quite a|an awful|whole) lot(?= ?(?:$|,|\?|\b(?:of (?:food|it|this|stuff)|for|to "
    r"(?:eat|finish)|food|here|now)\b))|\blots of food\b"
    r"|\b(?:enough|sufficient|insufficient|overboard|leftovers?|over ?order\w*|under ?order\w*)\b"
    r"|\b(?:finish|eat|manage|handle|get through)(?: \w+)? (?:all (?:this|that|of|the)|this all|it "
    r"all|this much|so much|everything)\b"
    r"|\b(?:short|less|more) (?:for|than) (?:all|everyone|the|we|i|us|everybody|what)\b"
    r"|\bzyada(?: (?:to|toh|hi|nahi))*(?: (?:ho|hai|lag|mangwa|manga|order|le|khana|na|kar)\w*)"
    r"|\bkam(?: (?:to|toh|hi|na|nahi))* (?:pad|lag|hai|hoga|rahe|reh|ho|na|par)\w*"
    r"|\bkaafi(?: (?:to|toh|nahi))* (?:hai|hoga|rahega|lag|nahi|ho|kam|zyada|khana)\b"
    r"|\bitna (?:saara|sara|sab|khana|zyada|kaun|bahut)\b|\b(?:poora|pura|sab) khatam\b"
    r"|\bpet (?:bhar|nahi bhar)\w*\b|\b(?:bach|bacha) jayega\b"
)
# Said with these, a dislike is for another time rather than for another dish.
_PUT_OFF = re.compile(
    r"\b(?:maybe later|some other (?:time|day)|another (?:time|day)|next time|baad mein|"
    r"phir kabhi|kabhi aur|thodi der (?:baad|mein|bad))\b"
)
_UNHAPPY = re.compile(
    r"\b(?:none|neither|not any|nothing) (?:of|from|in|here)\b|\binme(?:in)? ?(?:se)? (?:kuch|koi) "
    r"(?:bhi )?nahi\b|"
    r"\b(?:boring|bored of|blah|meh|dull|disappoint\w*|regret\w*|bekar|bekaar|bakwas)\b"
    r"|\bnot(?: \w+){0,2} (?:exciting|excited|thrilled|happy|great|appealing|tempting|convinced|"
    r"loving|feeling|fond|impressed|inspiring|sure about)\b"
    r"|\b(?:do|does|did|can) not(?: \w+)? (?:like|feel like|enjoy|fancy|love|want|look|sound|"
    r"excite)"
    r"(?: \w+)? (?:this|it|these|that|them|good|great|nice|right|me)\b"
    r"|\b(?:wrong|bad|poor) (?:choice|pick|idea|dish|one)\b"
    r"|\b(?:something|anything|kuch|koi)(?: \w+)? (?:better|different|nicer|alag|behtar|aur accha|"
    r"tastier|more exciting|more interesting)\b"
    r"|\b(?:different|better|another|other|doosri|dusri|alag) (?:dish|one|option|choice|cheez) "
    r"(?:would|might|could|may|hoti|hota|chahiye|is|sounds?)\b"
    r"|\b(?:pasand|maza|accha|mann|theek|jam|jach)(?: (?:to|toh|kuch|hi|bhi))* nahi(?: (?:aa|"
    r"lag|hai|"
    r"aaya|rah|ho|kar|bhar)\w*)?"
    r"|\bnahi (?:jam|jach|pasand|bhaa)\w*\b|\bdil nahi\b|\bsecond thoughts\b"
)
_QUALITY = re.compile(
    r"\b(?:fresh|freshly|fresher|frozen|stale|taaza|taza|taaja|taja|baasi|basi|hygien\w*|clean|"
    r"cleanly|quality|homemade|handmade|packaged|reheated|preservatives?|organic|portions?|"
    r"servings?|size|sizes|big|bada|badi|taste|tasty|tastes|swad|swaad|swadisht|oily|oil|tel|"
    r"greasy|authentic|made|cooked|banta|bante|banti|bana)\b"
)
# These are said of food by themselves. "How big is the moon?" is not.
_OF_FOOD = re.compile(
    r"\b(?:fresh\w*|frozen|stale|ta+[jz]a|ba+si|hygien\w*|portions?|servings?|homemade|reheated|"
    r"tastes?|tasty|swa+d\w*|oily|greasy)\b"
)
_WANTS = re.compile(
    r"\b(?:something|anything|want|need|show|suggest|give|get|find|recommend|dikha\w*|chahiye|"
    r"mangwa\w*|kuch|please|any)\b"
)
_ASKS = re.compile(
    r"^(?:(?:and|so|but|okay|hey|hi|well|accha|arre|bhai|yaar) ,? ?)*(?:what|which|who|"
    r"whose|when|where|why|how|is|are|am|was|will|would|do|does|did|can|could|has|have|should|kya|"
    r"kaun\w*|kab|kaise|kaisa|kaisi|kyun|kahan|kitn\w+)\b(?! not\b)"
    r"|\?|\b(?:kya|kyun|kaise|kab|kahan|kaun|kaunsa|kaunsi|kitna|kitni|kitne|kisne)\b"
)
_NOT = re.compile(
    r"\b(?:no|not|never|nothing|none|nahi|mat|without|neither|nor|nah|nope|hardly|na)\b"
)
_HOLDS = re.compile(
    r"\b(?:wait|hold|ruko|later|baad mein|yet|if|unless|until|till|before|agar|jab tak|lekin|magar|"
    r"but|except|though|almost|nearly|half|maybe|perhaps|shayad|another|more|also|extra|instead|"
    r"rather|should i|kal|tomorrow|yesterday|was|were|said|told|tha|thi|bola|kaha|when i|he|she|"
    r"they|his|her|cancel\w*|undo|allerg\w*)\b"
)
_ABOUT_ORDER = FOOD.union(*(MEANINGS[name] for name in (
    "hunger", "eat", "breakfast", "brunch", "lunch", "evening_snack", "dinner", "cheap", "costly",
    "rated", "sweet", "spicy", "mild", "texture", "comfort", "cart", "seller", "total", "swap",
    "remove", "place", "when", "about", "suggest", "praise", "more",
)), *TOPICS.values()) - frozenset(
    "find help whatever fine looks sounds like love way late long time bite cold group rest open "
    "tell place usually top dal moment data card inside minutes update".split()
)


def _asks(m, text):
    return m.asking or "?" in m.raw or bool(_ASKS.search(text))


# "Nothing else" and "some other time" replace nothing.
_SWAPPING = MEANINGS["swap"] - {"else", "other", "others", "rather"}


def _numbered(m):
    return m.count is not None or any(kind == "number" for _, kind in m.kinds)


def _settled(m):
    """Nothing in it names food, an option, a number, a taste or a change."""
    return not (
        set(m.words) & FOOD or m.allergens or m.drinks or m.index is not None
        or _numbered(m) or m.stray or m.any(
            "remove", "costly", "cheap", "spicy", "mild", "sweet", "texture", "about",
        ) or set(m.words) & _SWAPPING
    )


_OPENING_NO = re.compile(
    r"^(?:(?:no|nope|nah|nahi)\b[ ,]*+)++(?=(?:nothing|aur|kuch|that|this|i|we|let|bas)\b)"
)


def finished(m):
    """The customer has chosen, in any wording: "nothing more for me", "bas ho gaya", "all set".

    A "no" counts as finishing only where it refuses something further. Any other refusal, doubt,
    condition or wish keeps this from being the end of the order.
    """
    if not _settled(m):
        return False
    text = _plain(m)
    # A "no" of its own at the start only answers whether anything else is wanted.
    text = _OPENING_NO.sub("", text)
    rest, ended = _NO_MORE.subn(" ", text)
    held = _HOLDS.search(re.sub(r"\bmore than\b|\bchahiye tha\b", " ", rest)) or _NOT.search(rest)
    if held or doubts_amount(m) and not ended:
        return False
    if _asks(m, text):  # "Can we proceed?" is a wish to go on. "Is this enough?" is a question.
        return bool(_CAN_WE.search(rest) and _ONWARD.search(rest))
    return bool(ended or _COMPLETE.search(rest) or _ONWARD.search(rest))


def doubts_amount(m):
    """"It looks like a lot", "itna kaun khayega", "will this be enough?" No number is given."""
    if set(m.words) & FOOD or m.allergens or m.index is not None or _numbered(m) or m.any(
        "spicy", "mild", "sweet", "costly", "cheap", "thanks", "light", "fast", "texture",
    ) or set(m.words) & _SWAPPING:
        return False
    text = _plain(m)
    if _NO_MORE.search(text) or not _AMOUNT.search(text):
        return False
    if re.search(r"\b(?:like|love|loved|pasand|better|time|work|fun)\b(?! a lot)", text):
        return "lot" not in text and not re.search(r"\b(?:time|work|fun|better)\b", text)
    # "That is enough" ends an order. "Is that enough?" and "not enough" are about the amount.
    alone = re.search(r"\b(?:enough|sufficient|kaafi)\b", text) and len(_AMOUNT.findall(text)) == 1
    return not alone or _asks(m, text) or bool(
        _NOT.search(text) or re.search(r"\b(?:if|hope|wonder|whether|maybe|shayad|think)\b", text)
    )


def recalls(m):
    """"What did I pick again?" The cart is the answer."""
    return _settled(m) and bool(_RECALL.search(_plain(m)))


def remark(m, scene):
    """A reading for a message local rules were unsure about, or None."""
    text = _plain(m)
    asks = _asks(m, text)
    settled = _settled(m)
    if scene.lines and settled:
        if _NEXT.search(text) and not _NOT.search(text):
            return Reading("review", True)
    if scene.lines and doubts_amount(m):
        return Reading("ask", True, "quantity")
    if asks and _QUALITY.search(text) and not _WANTS.search(text) and not m.allergens and (
        m.index is None and (scene.cards or scene.lines)
        and (not set(m.words) & FOOD or _OF_FOOD.search(text))
    ) and (_OF_FOOD.search(text) or not off_topic(m, text)):
        return Reading("talk", True, "quality")
    if (scene.lines or scene.cards) and not asks and settled and (
        _UNHAPPY.search(text) and not _PUT_OFF.search(text)
    ):
        if scene.lines:
            return Reading("swap", True)
        return Reading("suggest", True, wish=_others())
    if settled and not asks and _LATER.search(text) and not re.search(
        r"\b(?:something|anything|else|instead|show|suggest|dikha\w*|starv\w*|hungry(?! any)|"
        r"bhook\w*)\b", text.replace("not hungry", " ").replace("not really hungry", " ")
    ):
        return Reading("stay", True)
    return None


def _others():
    return OPEN.__class__(others=True)


def off_topic(m, text=None):
    """A question none of whose words has to do with food or an order: "how do planes stay up?"

    The words are taken as typed. A name alone ("what is bibimbap") may be a dish, so it is not one.
    """
    text = text or _plain(m)
    if m.allergens or m.index is not None or not _asks(m, text):
        return False
    words = set(WORD.findall(tidy(m.raw, mend=False))) | set(text.split())
    if words & _ABOUT_ORDER or words & {
        "this", "these", "yeh", "isme", "iske", "it", "have", "genie", "serve", "available",
        "milega",
        "milegi", "special", "option", "options", "deliver", "dish", "suggest", "recommend", "them",
        "app", "work", "inme", "one", "ones", "wala", "wali", "need", "want", "chahiye",
        "something",
        "anything", "kuch", "else", "there", "wale", "paas", "place", "places", "their",
    }:
        return False
    named = re.sub(r"\b(?:what|who) is(?: an?| the)?\b|\bkya (?:hai|hota)\b", " ", text)
    return len([w for w in named.split() if w in m.unknown or w not in _SMALL and w.isalpha()]) >= 2


_SMALL = MEANINGS["question"] | MEANINGS["this"] | frozenset(
    "the a an is are am do does did i you we my your to of in on at for hai hain ka ki ke ko se "
    "mein kya kaise kyun kab main tum aap raha rahi rahe ho hoon can could will would should be "
    "and or so".split()
)


def aside(m, scene, reading):
    """What is left when neither local rules nor the model were sure."""
    if off_topic(m):
        return Reading("talk", False, "off_topic")
    guess = reading and reading.kind == "suggest" and not reading.sure
    if scene.lines and guess and m.unknown and not _asks(m, _plain(m)) and not m.any(
        "hunger", "eat", "suggest", "pick", "texture", "comfort", "cool", "light", "sweet",
        "spicy", "more", "swap",
    ):
        return None  # Somebody's news, with a cart waiting. Asked about, not answered with dishes.
    return reading

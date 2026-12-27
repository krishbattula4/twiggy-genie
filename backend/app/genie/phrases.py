"""One plain spelling for amounts, times and things to avoid, whichever way they were said.

Both readers use this before anything else, so "300 se kam", "Rs. 300 max" and "not more than 300"
all reach the same limit check. A limit that is only half understood must never be dropped quietly:
a phrase is rewritten into a stated limit or left as it was for the parser to ask about.

Every rewrite is stable: applying it twice changes nothing more.
"""

import re
import unicodedata

from ..allergens import CLARIFY, label
from .mentions import reactions, settle
from .privacy import besides_order
from .words import FOOD, GLUE, KNOWN, MEANINGS, ROMAN, TRANSLATE


def _bare(word):
    """Without the dot below: "ज़्यादा" and "ज्यादा" are one word, however they were typed."""
    return unicodedata.normalize("NFKC", word).replace("\u093c", "")


_SCRIPT = {_bare(word): plain for word, plain in (ROMAN | TRANSLATE).items()}
_WORD = re.compile(r"[\u0900-\u097f]+|(?<!\w)[^\W\d_]+(?!\w)")
_THOUSANDS = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s?k\b")
_UNITS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ek": 1, "do": 2, "teen": 3, "chaar": 4, "char": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "a": 1, "dedh": 1.5, "dhai": 2.5, "dhaai": 2.5,
    "tin": 3, "paach": 5, "cheh": 6, "chhah": 6, "sat": 7, "ath": 8, "adhai": 2.5, "derh": 1.5,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90, "pachas": 50, "pachaas": 50, "bees": 20, "pachees": 25,
         "tees": 30, "chalis": 40, "chaalis": 40, "saath": 60, "sattar": 70, "pachattar": 75,
         "assi": 80, "nabbe": 90}
_SCALE = r"(hundred|sau|thousand|hazaar|hazar)"
# "Saadhe teen sau" is 350, "sava sau" 125 and "paune do sau" 175.
_PARTS = {"saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "sade": 0.5, "sava": 0.25, "sawa": 0.25,
          "paune": -0.25, "pone": -0.25}
_PART = re.compile(rf"\b({'|'.join(_PARTS)}) (?:({'|'.join(_UNITS)}) )?{_SCALE}\b")
_SOUND = re.compile(r"\b(teen|tin|chaar|char|paanch|panch|paach|chhe|saat|aath|dhai|dedh) so\b")
_ODD_COUNT = re.compile(r"([^\W\d_][\w\u0900-\u097f]*) (?:sau|hazaar|hazar)\b")
_CLOCK = re.compile(r"\b(?:(?:by|at|around|before|after) )?\d{1,2}:\d\d\b(?: ?(?:am|pm|baje)\b)?")
_HUNDREDS = re.compile(
    rf"\b(\d+|{'|'.join(_UNITS)}) (hundred|sau|thousand|hazaar|hazar)\b"
    rf"(?:(?: and)? ({'|'.join(_TENS)}|\d\d)\b(?! ?(?:min|plate|unit)))?"
)
# "Under two fifty". Only after words that lead up to a price.
_SPOKEN = re.compile(
    r"\b((?:under|below|within|up ?to|than|max|budget(?: of| is)?|at most) (?:₹ ?|rs\.? ?)?)"
    rf"(one|two|three|four|five|six|seven|eight|nine) ({'|'.join(_TENS)})"
    r"(?: (one|two|three|four|five|six|seven|eight|nine))?\b(?! ?min)"
)
_SPOKEN_FIRST = re.compile(  # "Three fifty max"
    rf"\b(one|two|three|four|five|six|seven|eight|nine) ({'|'.join(_TENS)})"
    r"(?= (?:max|tops|or less|or under|at most|tak|rupees|rs|limit|budget|only)\b)"
)
_RUPEES = r"(?:rupees?|rupaye|rupaya|rupiya|rupay|rupaiye|rupya|rs\b\.?|inr|bucks|/\s*-)"
_MINUTES = r"(?:minutes?|mins?|minat|mint)\b"
# Not money: a count of something else follows.
_NOT_MONEY = (
    rf"(?!\d|\s*\.\s*\d|\s*(?:{_MINUTES}|units?|plates?|portions?|servings?|stars?|people|persons?|"
    r"log|k?cal\w*|grams?|gms?|g|km|%)(?:\W|$))"
)
_A = rf"(?:₹\s*)?(\d+){_NOT_MONEY}"
# A bare number counts as money only when it could not be a quantity, a rating or a spice level.
_LIKELY = rf"(?:₹\s*(\d+)|(\d{{3,}}|[5-9]\d)){_NOT_MONEY}"
_NO = r"(?:not|no|nothing|never|cannot|can't|dont|don't|doesn't|does not|do not|shouldn't|" \
    r"isn't|won't)"
_JOINING = r"(?:\s+(?:to|cost|costs|costing|be|go|going|that|is|priced|spend|pay|want|for|a|one|" \
    r"single|even|rupee|penny|paisa|anything)){0,3}"
_OVER = r"(?:more than|over|above|beyond|exceed(?:ing|s)?|greater than|higher than|" \
    r"costlier than|pricier than|past)"
_ENDING = r"(?:\s+(?:ka|ke|ki|mein|me|wala|wali|wale))?\b"
_SIDE = r"(?:under|below|beneath|less than|lower than|cheaper than|within|up ?to|" \
    r"at (?:the )?most|max(?:imum)?(?: of)?|tops|till|until)"

_ONE_MORE = r"(?:(?:₹\s*1|1|ek|one|a|koi|single)(?: bhi| hi)? ?(?:rupees?|rupaye|rupaya|paisa|" \
    r"paise|penny|rs)?|(?:rupee|rupaya|paisa))"
_MONEY = [(re.compile(pattern), result) for pattern, result in [
    # "240 se ek rupaya upar nahi", "not a rupee over 240", "240 and not a rupee more"
    (rf"{_A}\s*se {_ONE_MORE} (?:bhi )?(?:zyada|jyada|upar|badhkar|extra|aage)(?: \w+){{0,2}}? "
     r"(?:nahi|nahin|mat|na)\b(?: (?:dunga|dungi|denge|hai|hona|chahiye|lagna))*",
     r" up to ₹\1 "),
    (rf"\b(?:not|no) (?:even )?(?:a|one|single)?(?: single)? ?(?:rupee|paisa|penny|rupaya) "
     rf"(?:more than|over|above|beyond|past)\s+{_A}", r" up to ₹\1 "),
    (rf"{_A}\s*,?\s*(?:and |but |aur )?(?:not|no) (?:a|one|even a|even one) (?:single )?"
     r"(?:rupee|paisa|penny|rupaya) (?:more|extra|over|above|zyada)\b", r" up to ₹\1 "),
    (rf"\b(?:cap|capped|capping|limit|limited|limiting|restrict|restricted|stick|sticking|max|"
     rf"maxed|maxing)(?: (?:it|this|that|things|myself|me|us|out|the|bill|spend|order|total|my|"
     rf"budget|price|everything))*\s+(?:at|to)\s+{_A}", r" up to ₹\1 "),
    (rf"{_A}\s*(?:is|are|hai|=)\s*(?:all (?:i|we|that)\b(?:'ve|'m| have| can| am)?(?: got| spend| "
     r"spending| afford| pay)?|(?:the |my |our )?(?:most|highest|absolute max|ceiling|upper limit|"
     r"top end)\b(?: (?:i|we)(?:'ll|'d)?(?: can| will| would)?(?: do| spend| pay| go| afford)?)?|"
     r"as (?:high|far|much) as (?:i|we)(?:'ll| can| will)?(?: go| do| spend| pay)?)",
     r" up to ₹\1 "),
    (rf"\b(?:over|above|beyond|past|more than|crosses|crossing)\s+{_A}\s*,?\s*(?:and|then|means|"
     r"matlab|to|toh|&)\s+(?=(?:i|i'm|i'll|my|we|he|she|they|mom|mum|dad|wife|husband|papa|mummy|"
     r"biwi|meri|mera|main)\b)", r" up to ₹\1 . "),
    (rf"\b(?:stretch|go|raise it|push it|extend)(?: (?:it|this|up))* (?:to|till|upto)\s+{_A}",
     r" up to ₹\1 "),
    (rf"\bg(?:ave|iven|ot)(?: (?:me|us))\s+{_A}", r" up to ₹\1 "),
    (rf"{_A}\s*(?:in )?total\b", r" up to ₹\1 "),
    (rf"{_A}\s*,?\s*(?:and |aur )?(?:not|no) (?:a |one |even )*(?:rupee|paisa|penny|single)\b"
     r"(?: \w+){0,2}", r" up to ₹\1 "),
    (rf"\bcost(?:s|ing)?(?: (?:me|us))\s+(?:more|over|above)(?: than)?\s+{_A}",
     r" up to ₹\1 "),
    (rf"\b(?:south|shy|short) of\s+{_A}", r" under ₹\1 "),
    (rf"\b(?:beyond|over|above|past|more than|anything over|anything above)\s+{_A}\s*(?:is|are|"
     r"would be|will be|=)\s*(?:a |an |just |way |simply )*(?:no|no no|no go|nope|too much|"
     r"too costly|too expensive|out|not ok|not okay|not possible|not happening|off limits)\b",
     r" up to ₹\1 "),
    (rf"\b(?:jeb|pocket|wallet|purse|batua|hand|haath|account)(?: (?:mein|me|main|only|has|have|is|"
     rf"with|just|got|sirf|bas))*\s+{_A}(?: (?:hi|only|hai|hain))*", r" up to ₹\1 "),
    (rf"\b(?:has|left with|down to)(?: (?:only|just))*\s+{_LIKELY}", r" up to ₹\1\2 "),
    (rf"{_A}\s*(?:hi|only|bas) (?:hai|hain|bache|bacha|bachi|left|pade)\b(?: (?:mere|mera|hamare) "
     r"(?:paas|pass))?", r" up to ₹\1 "),
    (rf"\b(?:zyada|jyada) se (?:zyada|jyada)\s+{_A}", r" up to ₹\1 "),
    # "Not under 300" may be a lowest price or a mistake. The bare word makes the parser ask.
    (rf"\b(?:{_NO}|mat)(?: (?:show|be|go|keep|it|me|anything|want))* "
     rf"(?:under|below|less than|lower than|cheaper than)\s+{_A}", " budget "),
    # Most specific first. "Not more than 300" must not leave a loose "more than 300".
    (rf"\b{_NO}{_JOINING}\s+{_OVER}\s+{_A}", r" up to ₹\1 "),
    (rf"\b{_SIDE}\s+(?=(?:₹\s*)?\d+{_NOT_MONEY}\s*(?:se (?:kam|neeche|niche|sast[aei])|tak|max)\b)",
     " "),
    (rf"{_A}\s*se (?:zyada|jyada|upar|mehnga)(?: (?!aur\b|dikhao\b)\w+){{0,2}} "
     r"(?:nahi|nahin|mat|na)\b", r" up to ₹\1 "),
    (rf"{_A}\s*(?:is|hai)?\s*(?:(?:my|the|meri|ki) )?(?:limit|ceiling|cap|max|maximum|tops)\b",
     r" up to ₹\1 "),
    (rf"\b(?:limit|ceiling|cap)(?: (?:of|is|hai|it|at|to))*\s+{_A}", r" up to ₹\1 "),
    (rf"\b(?:{_NO}\s+)?(?:cross|crossing|crosses)\s+{_A}", r" up to ₹\1 "),
    (rf"{_A}\s*(?:ko )?(?:cross|paar)\b(?: \w+){{0,2}} (?:nahi|nahin|mat|na|not)\b",
     r" up to ₹\1 "),
    (rf"\bkeep (?:it|this|the (?:bill|total|price|cost|order)) (?:to|at|around|near)\s+{_A}",
     r" up to ₹\1 "),
    (rf"{_A}\s*(?:ke|ka) budget\b(?: (?:mein|me))?", r" up to ₹\1 "),
    (rf"{_A}\s*(?:se|ke) (?:kam|neeche|niche|sast[aei]|andar|under){_ENDING}", r" under ₹\1 "),
    (rf"{_A}\s*(?:max(?:imum)?|tops|at (?:the )?most|or (?:less|below|under|lower|cheaper)|"
     rf"and (?:below|under|less)|tak){_ENDING}", r" up to ₹\1 "),
    (rf"\b(?:costs?|costing|priced?)\s+(?={_SIDE}\s+(?:₹\s*)?\d)", " "),
    (rf"\b(?:under|below|beneath|less than|lower than|cheaper than)\s+{_A}", r" under ₹\1 "),
    (rf"\b(?:within|up ?to|at (?:the )?most|max(?:imum)?(?: of)?|tops|till|until)\s+{_A}",
     r" up to ₹\1 "),
]]
_RANGE = re.compile(
    rf"\b(?:between\s+|from\s+)?{_LIKELY}\s*(?:and|to|se|-|–)\s*(?:up to\s*|under\s*)?{_LIKELY}"
)
_FLOOR = re.compile(rf"\b(?:{_OVER}|at least|minimum(?: of)?|starting (?:from|at))\s+{_LIKELY}")
_ABOVE = re.compile(rf"{_LIKELY}\s*(?:se|ke) (?:zyada|jyada|upar|aage|paar)\b")
# "Yesterday I paid 450" and "the bill came to 640" tell what something cost. No limit is meant,
# unless the message also compares: "I paid 450 last time, keep it lower".
_PAST = re.compile(
    r"\b(?:paid|charged|spent|refund\w*|came to|was|were|cost me|billed|deducted|used to|earlier|"
    r"yesterday|gave|mangaya|mangayi|(?:ka|ki|ke) (?:tha|thi|the)|nikl[aei]|to win|"
    r"(?:last|previous) (?:bill|order|time)|pichl[aei] (?:bill|order|baar)|"
    r"delivery (?:charge|fee)s?|(?:khaya|khayi|liya|liye|mangwaya|diya|diye|lage|laga|kata|kate) "
    r"(?:tha|thi|the)|kat gaye|why is|kyun|how come)\b"
)
_COMPARES = re.compile(
    r"\b(?:under|below|less|lower|cheaper|kam|sast\w*|max\w*|limit|budget|tak|within|over|above|"
    r"beyond|more than|zyada|jyada|upar|andar|only|sirf|bas|this time|is baar|up ?to|"
    r"at most|keep|need|want\w*|chahiye|hoping|thinking|planning|looking|"
    r"(?:around|about)(?= \W?\d)|"
    r"roughly|total|final|stretch\w*|raise\w*|more|not a|sh(?:ould|oud|ud)\w*|can|"
    r"stay|spend|afford|range|cap\w*|min\w*)\b"
)
_HEAT = re.compile(
    r"\b(?:under|below|less than|up to|upto|within|max(?:imum)?|at most) (\d)(?: ?/ ?5)? "
    r"(?=(?:in |on )?(?:spice|spicy|chill?i|heat)\b)"
    r"|(?<=spice )(?:levels? )?(?:is |of )?"
    r"(?:under|below|less than|up to|upto|within|max(?:imum)?|at most) (\d)\b(?!\d| ?rs| ?rupee)"
)
_CORRECTED = re.compile(  # "300, no wait, 240": the later amount is meant.
    rf"(?:₹\s*)?\b\d{{2,6}}(?: ?{_RUPEES})?(?:\s*[,.;-]*\s*\b(?:no|nahi|nahin|na|sorry|wait|"
    r"actually|i mean|i meant|(?:but )?make (?:it|that)|"
    r"(?:but )?let(?:'s| us) (?:say|do|keep it (?:at|to))|rather|nope|matlab|oops|scratch that|"
    r"ruko|nai|arre|"
    r"balki)\b)+\s*[,.;-]*\s*(?=(?:₹\s*)?\d{2,6}\b)"
)
_WEAK = re.compile(
    rf"\b(?:in|for|spend|have|got|only|sirf|bas|paas|sub)\s+{_LIKELY}(?:\s+(?:mein|me|only))?"
    rf"|{_LIKELY}\s+(?:mein|me)\b"
)
MIN_PRICE = re.compile(r"\bminprice (\d+)\b")

_TERM = r"(?:tree nuts?|ground ?nuts?|soy(?:a)? beans?|sea ?foods?|shell ?fish|dairy products|" \
    r"milk products|dry fruits?|[^\W\d_]+)"
_SEP = r"(?:\s*,\s*(?:and\s+|or\s+|aur\s+)?|\s*[&/]\s*|\s+(?:and|or|nor|aur|ya)\s+)"
_LIST = rf"{_TERM}(?:{_SEP}{_TERM})*"
_LISTS = [re.compile(pattern) for pattern in (
    rf"\b(?:bina|bagair)\s+({_LIST})\s+ke\b(?:\s+bina\b)?",
    rf"\b({_LIST})\s+ke\s+(?:bina|bagair)\b",
    rf"\b({_LIST})\s+(?:chhod ?kar|chhod ke|chod ?kar|hata ?kar|hata ke)\b",
    rf"\b(?:jisme|jismein|usme|usmein)\s+({_LIST})\s+(?:na|nahi|nahin)\s+(?:ho|hon|hai)\b",
    rf"\b({_LIST})\s+(?:wali|wala|wale)\s+(?:cheez|cheezein|dish|dishes)\s+(?:nahi|nahin|mat)\b",
    rf"\b(?:free (?:from|of)|(?:with )?none of (?:that|the|those|your)|zero|devoid of)\s+({_LIST})"
    r"(?:\s+stuff)?\b",
    rf"\b({_LIST})[\s-]+intolerant\b",
    rf"\b(?:i have|i've|have|has|got) (?:an? )?({_LIST})\s+(?:allergy|allergies)\b",
    rf"\ballerg(?:y|ies)\s*[:=-]\s*({_LIST})(?=\s*(?:[.;!?]|$))",
    rf"\b({_LIST})\s+(?:se|ki|ka)\s+(?:mujhe\s+|humein\s+)?"
    r"(?:dikkat|pareshani|taklif|takleef|samasya|problem|issue|door|bachna|parhez)\b"
    r"(?:\s+(?:hai|hoti hai|rehna hai|karna hai))?",
    rf"\b({_LIST})\s+(?:se|ki)\s+(?:mujhe\s+|humein\s+)?(?:allergy|allergic)\b(?:\s+hai)?",
    # After the forms with "se", so that word is never taken for the allergen.
    rf"\b({_LIST})\s+(?:allergic|allergy) (?:hoon|hun|hu|hai)\b",
)]
_LEAVING = re.compile(r"\b(?:chh?od ?kar|chh?od ke|hata ?kar|hata ke)\b")
_FREE = re.compile(rf"\b({_LIST})\s*(?:-?\s*free|-\s*less)\b")
_AND_NO = re.compile(r"(?:\s*,\s*|\s+)(?:and|or|nor|aur|&)?\s*(?:with\s+)?(?:no|without)\b(?=\s)")
_NO_TERM = rf"(?:no|without|avoid|excluding)\s+{_TERM}(?:{_SEP}{_TERM})*?"
_WANTED = re.compile(
    rf"\b({_NO_TERM})\s*,\s*(?=({'|'.join(sorted(FOOD, key=len, reverse=True))})\b"
    r"(?:\s+\w+)?\s+(?:please|pls|plz|chahiye|dikhao|under|within|up|for|in|dena|do)\b)"
)
_KEEP_OFF = re.compile(
    rf"\b(?:leave|keep|take) (?:out|off) (?:the |any )?({_TERM})\b"
    rf"|\b(?:keep|leave|take) (?:the |any )?({_TERM}) (?:out|off|away)\b"
    r"(?: (?:of|from)(?: my| the)?)?"
    rf"|\b(?:hold|skip|omit|drop) (?:the |any )?({_TERM})\b|\bnon[ -](dairy)\b"
)
_NO_HEAT = re.compile(
    r"\b(?:no|without|zero|bina|not any) (?:spice|spices|spicy|teekha|tikha)\b(?: ke\b)?"
    r"|\b(?:go )?(?:easy|light|low) on (?:the )?(?:spice|spices|heat)\b"
)


# "Without any egg" and "minus the egg". Meat has its own label on every menu: the diet.
_LEAD = re.compile(r"\b(no|without|minus|sans|avoid|excluding) (?:any |the |all |some )+(?=\w)")
_MEAT = re.compile(
    r"\b(?:no|without|not|dont|don't|do not|never|minus|sans)"
    r"(?: (?:eat|eaten|ate|want|like|any|have|had|touch|touched|animal|been a|be a))* "
    r"(?:meats?|flesh|non ?-?veg)\b(?: (?:for me|please))?|\b(?:meatless|meat ?-?free)\b"
    r"|\b(?:meat|maas|mans|gosht|maans|nonveg|non veg) (?:nahi|nahin|mat|ke bina)\b"
    r"(?: (?:khata|khati|khate|chahiye))?"
)
_BEAST = r"(?:chicken|fish|mutton|seafood|prawns?|beef|pork|lamb)"
_FLESH = r"(?:meats?|flesh|non ?-?veg|maas|maans|mans|gosht)"
_JOINED = r"(?: |, ?| ?- ?| aur | ya | or | and )"
# "Meat machli nahi khata", "gave up meat", "maas se parhez hai". The general word must be there:
# someone who says no to chicken alone may still want mutton.
_GIVEN_UP = re.compile(
    # "Chicken mutton nahi khata" names two and says "I don't eat it", so vegetarian it is.
    rf"\b{_BEAST}(?:{_JOINED}{_BEAST})+(?: (?:kuch|bhi|to|main|hum|bilkul))* (?:nahi|nahin)"
    r"(?: (?:khata|khati|khate)\b(?: (?:hai|hoon|hu|hun|hain))?|(?=\s*(?:[.,;!]|$)))|"
    rf"\b(?:{_BEAST}{_JOINED})*{_FLESH}(?:{_JOINED}(?:{_BEAST}|{_FLESH}))*"
    r"(?: (?:bilkul|bhi|to|toh|wagera|vagera|kuch|ko|se|main|hum|mein|koi|is|are|khana|khaana|"
    r"food|hamare|humare|mere|ghar|yahan|yaha|kabhi|sab|ye|yeh|sabhi))*"
    r" (?:nahi|nahin|mat|band|mana|parhez|chhod\w*|out|off|banned|"
    r"not allowed|a no|no(?! (?:problem|issue|restriction|limit)))\b"
    r"(?: (?:khata|khati|khate|khana|kha|chahiye|hai|hain|hoon|hu|hun|diya|di|pasand|sakta|sakti|"
    r"chalega|dena|rakha|kiya))*"
    rf"|\b(?:left|gave up|given up|giving up|quit|stopped|stop|stay away from|staying away from|"
    rf"avoid|avoiding|anything but|nothing with|allergic to|hate|never touch|not touch|don't touch)"
    rf"(?: (?:eating|the|any|all|having))* {_FLESH}\b"
    # "We don't cook or eat meat at home", "nothing non veg till Thursday", "skipping meat"
    r"|\b(?:no|not|nothing|never|dont|don't|do not|doesn't|won't|cannot|can't|skip\w*|without|"
    r"minus)"
    r"(?: (?!(?:but|mind|only|just|sure|enough|more|too|bad|forget|problems?|issues?|limits?|"
    r"restrictions?|matter|care|veg|vegetarian|wrong|stop|leave)\b)[\w']+){0,3}"
    rf" {_FLESH}\b"
    # "Eggs but not chicken or fish": two animals turned down together
    rf"|\b(?:no|not|neither|never|without|don't eat|dont eat|do not eat|"
    rf"nothing (?:with|like|of|from)) {_BEAST}"
    rf"(?:(?:{_JOINED}| nor )(?:(?:no|not) )?{_BEAST})+\b"
    r"(?! (?:today|now|this time|tonight|again|dish|biryani|curry))"
    rf"|\b(?:bina|bagair) {_FLESH}(?: ke)?\b"
)
_ANIMAL = re.compile(  # "I don't eat animals", "nothing that had a face"
    r"\b(?:no|not|dont|don't|do not|never|nothing|avoid|without)\b(?: [\w']+){0,4} "
    r"(?:animals?|creatures?|living (?:things?|beings?)|jaanwar|janwar|jeev)\b(?! products?)"
    r"|\b(?:koi )?(?:bhi )?(?:jaanwar|janwar|jeev)(?: (?:bhi|ka|ko|wala|kuch))* "
    r"(?:nahi|nahin|mat)\b"
    r"|\b(?:nothing|no food|never|not)\b(?: [\w']+){0,4} (?:had|has|have|with) (?:a |faces?|eyes)"
    r"(?:face|mother|eyes)?\b"
)
# Every packet and menu in India carries a green dot for veg and a red or brown one for non-veg.
_DOT = r"(?:dots?|marks?|symbols?|stickers?|labels?|signs?|circles?|nishan|bindi|tikka mark)"
_GREEN = re.compile(
    rf"\b(?:green|hara|hare|hari)(?: (?:colou?r|rang|wala|wale|wali|ka|ke))* {_DOT}\b"
    r"(?: (?:items?|food|dish|dishes|wala|wale|wali|ka|khana))*"
)
_RED = re.compile(
    r"\b(?:no|not|without|avoid|never)(?: (?:any|the|show|items?|food|with|a))* "
    rf"(?:red|brown|laal|lal) {_DOT}\b(?: (?:items?|food|dish|dishes))*"
    rf"|\b(?:laal|lal|red) (?:wala |wale )?{_DOT}(?: (?:wala|wale|wali|khana|items?))* "
    r"(?:nahi|nahin|mat)\b"
)
_NONVEG = r"non ?-?veg(?:etarian)?"
_AS_WELL = r"(?: ?& ?| (?:(?:ho |bhi )?(?:and|or|aur|ya) ))"
_MIXED = rf"(?:veg(?:etarian)?{_AS_WELL}{_NONVEG}|{_NONVEG}{_AS_WELL}veg(?:etarian)?)"
_EITHER = re.compile(  # "We eat both veg and non-veg", "veg ho ya nonveg sab chalta hai"
    rf"\b(?:both|either|any|all|dono|(?:fine|ok|okay|good|cool) with|eats?) {_MIXED}\b"
    rf"|\b(?:veg {_NONVEG}|{_NONVEG} veg) (?:both|dono|sab|kuch bhi)\b"
    rf"|\b{_MIXED}(?: (?:ho|bhi))? (?:both|dono|sab|sabhi|kuch bhi|anything|either|all|any)\b"
    r"(?: (?:chalta|chalega|chalte|khate|khata|khati|theek|fine|ok|okay|works|is|are|hai|hain))*"
)
_EGG_OK = re.compile(
    r"\beggs? (?:yes|haan|work(?:s)? for me|chal ?jat[aei]|chal jaat[aei]|chalt[aei]|chalenge|"
    r"chalegi|allowed hai|se dikkat nahi)\b(?: (?:hai|hain|mujhe|humein))*|"
    r"\beggs? (?:is |are |to )?(?:ok|okay|fine|allowed|chalega)\b(?: but| and)?"
    r"|\b(?:i )?(?:do )?(?:eat|take|have) eggs?(?: but| and|,)"
    r"|\begg (?:se |ka |ki )?(?:koi )?(?:parhez|allergy|dikkat|problem|issue) nahi\b"
    r"|\b(?:ok|okay|fine|cool|good) with (?:eating )?eggs?\b"
    r"|\begg tak(?: (?:hi|to|toh|limited|theek|chalta|chalega|hu|hoon|hun|hai|sab))*"
    r"|\begg (?:bhi |to |toh )?(?:kha (?:leta|leti|lete|sakta|sakti|sakte)|khata|khati|khate|"
    r"chalta|chal jata|theek|se (?:koi )?(?:problem|dikkat) nahi)\b"
    r"(?: (?:hai|hoon|hu|hun|hain))?(?: (?:par|lekin|magar|but|bas|aur)\b)?"
)
_PURE_VEG = re.compile(r"\b(?:pure |strict |strictly )?(?<!non )(?<!non-)(?:veg|vegetarian)\b")
_REFUSING = re.compile(
    r"\b(?:no|not|never|dont|don't|cannot|can't|nahi)(?: (?!(?:but|lekin|par|and|magar)\b)"
    r"\w+){0,2} $"
)
_REFUSED = re.compile(r"^ ?(?:nahi|nahin|mat|na)\b")
# Nothing to avoid. An allergen or an exception anywhere in the message keeps the question.
_NOBODY = r"(?:nobody|no one|none|not one|neither)(?: (?:of us|of them|in|here|my|our|the|this|" \
    r"at|" \
    r"family|house|home|group|team|table|place|kids|guests|friends|office|among|us|both))*"
_CLEAR = re.compile(
    rf"\b{_NOBODY} (?:is|are|has|have|got|had)(?: (?:any|a|an|known|food|such))* "
    r"allerg(?:ic|y|ies)\b(?: to (?:anything|any food|any))?(?: (?:at all|here))*"
    r"|\b(?:(?:i|we) )?(?:have |has |got |with )?(?:no|zero|not any|without any|"
    r"(?:do not|don't|dont) have any|i've no|we've no)"
    r"(?: (?:dietary|diet|food|eating|such|other|special))* "
    r"(?:restrictions?|(?<=food )(?:issues?|problems?|intolerances?))\b(?: at all)?"
    r"|\b(?:mujhe |humein |hame )?(?:kisi|koi)(?: (?:ko|bhi|cheez|chiz|chij|food|khane|"
    r"tarah|ki|ka))* "
    r"(?:se )?(?:mujhe |humein )?(?:parhez|dikkat|problem|pareshani|"
    r"taklif) (?:nahi|nahin)\b(?: (?:hai|hain))*|"
    r"\b(?:(?:i|we) )?(?:have |has |got |there (?:are|is) )?(?:no|zero|not any|"
    r"(?:do not|don't|dont|doesn't) have(?: an?y?)?)(?: (?:known|food|such|any))* allerg(?:y|ies)\b"
    r"(?: (?:at all|here|to (?:report|worry about|anything|declare)))?"
    r"|\b(?:not|isn't|aren't) allergic to (?:anything|any food|any)\b"
    r"|\b(?:mujhe |humein |hame )?(?:(?:kisi|koi)(?: (?:bhi|cheez|food|khane|tarah|ki|ka))* )"
    r"(?:se )?(?:mujhe |humein )?(?:allergy|allergic) (?:nahi|nahin)\b(?: (?:hai|hain|mujhe))*"
    r"|\b(?:allergy|allergies)(?: (?:wagera|vagera|wagaira|etc|jaisa|to|bhi|mujhe|humein))*"
    r"(?: (?:koi|kuch|kisi ko))* (?:nahi|nahin)\b(?: (?:hai|hain))?(?: koi)?"
    r"|\ballerg(?:y|ies) (?:tests?|results?|report)(?: \w+){0,2} (?:clean|clear|negative|normal)\b"
    r"(?: (?:yay|finally|so|and|nothing to worry(?: about)?))*"
    r"|\b(?:allergy|allergies)\s*[?:=-]+\s*(?:none|no|nil|nope|nothing|nahi|na|zero)\b"
)
_EXCEPT = re.compile(r"\b(?:except|but|only|other than|besides|apart|sirf|bas|siva|sivay|alawa)\b")
_WITH_EGG = re.compile(
    r"\b(?:pure |only )?(?:veg|vegetarian)\b[\s,]*(?:(?:but|and|who|i|also|do|can|food|dishes) )*"
    r"(?:eats?|plus|with|having|takes?) eggs?\b(?: (?:is|are) (?:ok|okay|fine|allowed))?"
)


_LEADING = GLUE | MEANINGS["suggest"] | MEANINGS["pick"] | {"tak", "andar", "please", "minutes"}


def _known(term):
    return bool(label(term)) or term in CLARIFY


def _avoid(match):
    """Everything in the list is avoided. A word nobody knows still stops for a question."""
    if _LEAVING.search(match[0]) and not _known(match[1]):
        return match[0]  # "Chicken chhodkar" turns down a food, not an allergen.
    terms = [t for t in re.split(_SEP, match[1]) if t]
    lead = ""
    while len(terms) > 1 and terms[0].split()[-1] in _LEADING:
        lead = f"{lead} {terms.pop(0)}"  # "400 tak, soy aur egg ke bina": the list starts later.
    if len(terms) > 1 or " " in terms[0]:
        # "Mujhe dairy se allergy hai": only the end of the first part names something.
        words = terms[0].split()
        if not _known(terms[0]) and _known(words[-1]):
            lead, terms[0] = f"{lead} {' '.join(words[:-1])}", words[-1]
    return f" {lead} " + " ".join(f"without {t}" for t in terms) + " . "


def _free(match):
    """"Dairy and gluten free rice". Reads back only as far as the names go on being allergens."""
    parts = re.split(f"({_SEP})", match[1])
    named = []
    while parts and _known(parts[-1]):
        named.insert(0, parts.pop())
        if parts:
            parts.pop()
    if not named:
        return match[0]
    return f" {''.join(parts)} " + " ".join(f"without {t}" for t in named) + " "


def _first(match, *groups):
    return next(match[g] for g in groups if match[g])


def _range(match):
    low, high = int(_first(match, 1, 2)), int(_first(match, 3, 4))
    return f" minprice {low} up to ₹{high} " if low < high else match[0]


def _floor(match):
    """A lowest price, unless the same clause says no to it: "I can't afford more than 300"."""
    clause = re.split(r"[.,;!?]", match.string[:match.start()])[-1]
    refused = re.search(rf"\b(?:{_NO}|nahi|mat)\b(?: [\w']+){{0,5}} ?$", clause) or re.search(
        r"\b(?:refuse|refusing|avoid|hate|stop|without|pay|paying|spend|spending|afford|budget)\b",
        clause,  # Nobody asks to spend at least so much. When in doubt the price is a ceiling.
    ) or re.match(
        r"(?: [\w']+){0,3} (?:forget|skip|no|nope|not|never|nahi|nahin|mat|leave|cancel|reject|"
        r"drop|rehne|chhodo)\b",
        re.split(r"[.;!?]", match.string[match.end():])[0].replace(",", ""),
    )
    kind = "up to ₹" if refused else "minprice "
    return f" {kind}{_first(match, 1, 2)} "


def _above(match):
    """"400 se zyada" is a lowest price, unless the clause says no or speaks of spending."""
    clause = re.split(r"[.,;!?]", match.string[match.end():])[0]
    before = re.split(r"[.,;!?]", match.string[:match.start()])[-1]
    refused = re.search(
        r"\b(?:nahi|nahin|mat|na|no|not|mana|kharch\w*|spend\w*|budget|afford|skip|forget)\b"
        r"|n't\b",
        f"{before} {clause}",
    )
    return f" {'up to ₹' if refused else 'minprice '}{_first(match, 1, 2)} "


def _part(match):
    unit = _UNITS[match[2]] if match[2] else 1
    if match[1].startswith("sa") and _PARTS[match[1]] == 0.5 and not match[2]:
        return match[0]
    scale = 100 if match[3] in {"hundred", "sau"} else 1000
    return str(int((unit + _PARTS[match[1]]) * scale))


def _odd_count(match):
    """A number word nobody here knows, before "sau". Reading only the "sau" would be a guess."""
    if match[1] in KNOWN | FOOD | _UNITS.keys() or label(match[1]):
        return match[0]
    return " budget "


def _hundreds(match):
    value = float(match[1]) if match[1].isdecimal() else _UNITS[match[1]]
    value *= 100 if match[2] in {"hundred", "sau"} else 1000
    rest = match[3]
    return str(int(value) + (0 if not rest else _TENS.get(rest) or int(rest)))


def _spoken(match):  # "Two seventy five" is 275.
    return _UNITS[match[2]] * 100 + _TENS[match[3]] + (_UNITS[match[4]] if match[4] else 0)


def _amounts(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(rf"(?<![\w.])(\d+)({_RUPEES}|{_MINUTES}|hours?\b|hrs?\b)", r"\1 \2", text)
    text = _THOUSANDS.sub(lambda m: str(int(float(m[1]) * 1000)), text)
    text = re.sub(r"\b(?:upto|atmost|under|below|within|max|budget|only)(?=\d)", r"\g<0> ", text)
    text = re.sub(r"\bat ?most\b", "at most", text)
    text = _SPOKEN.sub(lambda m: f"{m[1]}{_spoken(m)}", text)
    text = _SPOKEN_FIRST.sub(lambda m: str(_UNITS[m[1]] * 100 + _TENS[m[2]]), text)
    text = _PART.sub(_part, _SOUND.sub(r"\1 sau", _CLOCK.sub(" ", text)))
    text = _HUNDREDS.sub(_hundreds, text)
    text = re.sub(  # "Seventy five rupees"
        rf"\b({'|'.join(_TENS)})[ -]({'|'.join(_UNITS)}) (?={_RUPEES})",
        lambda m: f"{_TENS[m[1]] + _UNITS[m[2]]} ", text,
    )
    text = re.sub(r"\bmore then\b", "more than", text)
    text = re.sub(r"\b([1-9])000 ([1-9]\d\d)\b", lambda m: str(int(m[1]) * 1000 + int(m[2])), text)
    text = re.sub(rf"\b({'|'.join(_TENS)}) (?={_RUPEES})", lambda m: f"{_TENS[m[1]]} ", text)
    text = _ODD_COUNT.sub(_odd_count, text)
    text = re.sub(r"\b(?:rs|inr|rupees)\s*\.?\s*(?=\d)", "₹", text)
    text = re.sub(rf"(?<![\d.])(?:₹\s*)?(\d+)\s*{_RUPEES}(?=\W|$)", r"₹\1", text)
    text = re.sub(r"\s*(?:<\s*=|≤|=\s*<)\s*(?=₹|\d)", " up to ", text)
    text = re.sub(r"\s*<\s*(?=₹|\d)", " under ", text)
    text = re.sub(r"\bmax(?:imum)? (?:price|budget|total|amount|cost)(?: (?:is|of))?\b", "max",
                  text)
    # Times first, so "under 30 min" is never read as thirty rupees.
    text = re.sub(r"\b(\d+) (?:hours?|hrs?|ghant[ae])\b", lambda m: f"{int(m[1]) * 60} minutes",
                  text)
    text = re.sub(rf"\b\d+\s*(?:-|–|to|se)\s*(\d+)\s*{_MINUTES}", r"\1 minutes", text)
    text = re.sub(
        rf"(?:\b(?:{_NO}{_JOINING}\s+{_OVER}|in|within|by|{_SIDE})\s+)+(\d+)\s*{_MINUTES}",
        r"within \1 minutes", text,
    )
    text = re.sub(
        rf"(?:\bwithin\s+)?(?<!\d)(\d+)\s*{_MINUTES}"
        r"(?:\s+(?:ke andar|se kam|mein|me|tak|max|or less))+\b",
        r"within \1 minutes", text,
    )
    text = re.sub(  # An order, a table or a room is not a price.
        r"\b(?:order|bill|table|room|flight|train|bus|token|invoice|ticket) ?"
        r"(?:(?:number|no\.?|id)(?: is)?|#)\s*:?\s*\d{1,5}\b", " ", text,
    )
    text = re.sub(r"\bat the (?:very |absolute )?(?:most|max|maximum)\b", "at most", text)
    text = re.sub(  # A year, and the "65" in a dish name, are not prices.
        r"\b(in|since|from|year|back in|of) (?:19|20)\d\d\b(?! ?(?:rs|rupe))", r"\1 then", text
    )
    text = re.sub(r"\b(chicken|gobi|paneer|fish|mushroom|prawns?|egg) 65\b", r"\1", text)
    if re.search(r"\b(?:kitn[aei]|kaun|kaisa|kaisi|kya|how many|how big)\b", text):
        # "How many does the 240 one serve?" names a dish by its price.
        text = re.sub(
            rf"\b(?:(?:the|yeh?|this|that|wo|woh) )?{_A}(?:\s*{_RUPEES})? (?:waa?l[aei]|one)\b",
            " yeh ", text,
        )
    text = _HEAT.sub(  # "Under 3 spice level" is heat, not three rupees.
        lambda m: " mild " if int(m[1] or m[2]) <= 3 else " ", text
    )
    text = re.sub(r"\b\d{1,3}(?= (?:more )?(?:to win|runs?|wickets?|overs?)\b)", " ", text)
    text = _CORRECTED.sub(" ", text)
    if _PAST.search(text) and not _COMPARES.search(text):
        text = re.sub(rf"(?<![\w.])(?:₹\s*)?\d{{2,6}}\b{_NOT_MONEY}", " ", text)
    for pattern, result in _MONEY:
        text = pattern.sub(result, text)
    text = _RANGE.sub(_range, text)
    text = _ABOVE.sub(_above, text)
    text = _FLOOR.sub(_floor, text)
    return _WEAK.sub(lambda m: f" up to ₹{_first(m, 1, 2, 3, 4)} ", text)


def _egg_fine(text):
    """The words that say eggs are fine, unless they are being refused."""
    return next((
        m for m in _EGG_OK.finditer(text)
        if not _REFUSING.search(text[:m.start()]) and not _REFUSED.search(text[m.end():])
    ), None)


def _named_allergen(text):
    return any(_known(term) for term in re.findall(r"tree nuts?|ground ?nuts?|[^\W\d_]+", text)
               if term not in {"no", "none", "nothing", "na", "nil"})


def nothing_to_avoid(text):
    """"I have no allergies", with no exception and no allergen anywhere in the message."""
    return bool(_CLEAR.search(text)) and not _EXCEPT.search(text) and not _named_allergen(text)


def _avoided(text):
    if nothing_to_avoid(text):
        text = _CLEAR.sub(" anything ", text)
    # Coeliac disease means gluten and nothing else on these menus.
    text = re.sub(
        r"\b(?:co?eliacs?|celiacs?|siliya?e?[ck]|seliya?[ck]|siliek)(?: disease)?\b",
        "allergic to gluten", text,
    )
    text = re.sub(r"\b(allergic to|allergy to|avoid|without|no) (?:both|either)\b", r"\1", text)
    text = re.sub(
        r"\bdono(?:n)?\b(?= (?:se|ke|ki|nahi|mat|hi|band|mana|hata|bina|avoid)\b)", "", text
    )
    text = re.sub(r"\b(?:pure|shudh|shuddh|strict|strictly) (?=veg|jain)", "", text)
    text = re.sub(  # "Ends up in hospital with prawns", "soy sends them to the ER"
        r"\b(?:ends?|ended|lands?|landed|sends?|sent|puts?|rush\w*|went|goes)(?: \w+){0,4}? "
        r"(?:in|to|at)(?: the)? (?:hospital|er|icu|emergency(?: room)?|a ?and ?e)\b",
        lambda m: m[0] + " allergic reaction ", text,
    )
    text = reactions(text)  # "Nuts make my throat close up"
    text = re.sub(  # Hay fever says nothing about food.
        r"\b(?:dust|pollen|cat|dog|pet|mosquito|dhool|smoke|perfume|penicillin) (?:allergy|"
        r"allergies)\b|\ballerg(?:ic|y) to (?:dust|pollen|cats?|dogs?|pets|perfume|smoke|"
        r"penicillin|mosquitoe?s)\b(?! *(?:,|and|or|aur|&))", " sneezing ", text,
    )
    text = re.sub(  # "Money's no problem" is about money.
        r"\b(money|price|budget|cost)(?:'?s| is)? (?:no|not a|not an) "
        r"(?:problem|issue|trouble|object)\b", r"\1 doesn't matter", text,
    )
    text = settle(text)
    text = _RED.sub(" veg ", _GREEN.sub(" veg ", text))
    text = _EITHER.sub(" nonveg ", text)
    text = _ANIMAL.sub(" veg ", text)
    text = re.sub(  # "Soy sauce avoid karna hai"
        rf"\b({_TERM})( (?:sauce|oil|milk))? avoid (?:kar\w*|krna|kro)\b(?: (?:hai|hoon|hu))?",
        r" without \1 . ", text,
    )
    if _named_allergen(text):  # "Jhinga se dikkat hai, uske bina kuch batao"
        text = re.sub(r"\b(?:uske|iske|unke|inke|us|is) bina\b", " mat ", text)
    text = " ".join(text.split())
    text = re.sub(r"\b(?:jains|jainism|jain dharma?m?|jaini)\b", "jain", text)
    text = re.sub(r"\bnon ?-?vegetarians?\b", "non veg", text)
    text = re.sub(  # "eggfree", "eggless"
        r"\b([a-z]{3,})(?:less|free)\b", lambda m: f"{m[1]} free" if label(m[1]) else m[0], text
    )
    text = re.sub(r"\bveggie\b(?! (?:burger|pizza|bowl|wrap|roll|rice|noodles))", "veg", text)
    text = re.sub(r"\b(?:minus|sans)\b(?= )", "without", _LEAD.sub(r"\1 ", text))
    text = _KEEP_OFF.sub(
        lambda m: f" without {t} . " if _known(t := next(filter(None, m.groups()))) else m[0], text
    )
    egg = _egg_fine(text)
    without = f"{text[:egg.start()]} {text[egg.end():]}" if egg else text
    for meat in (_MEAT, _GIVEN_UP):
        if meat.search(without):
            text = without = meat.sub(" eggetarian " if egg else " veg ", without)
            break
    else:
        if egg and _PURE_VEG.search(without):  # "Veg hoon lekin anda kha leta hoon"
            text = _PURE_VEG.sub(" eggetarian ", without)
    text = _WITH_EGG.sub(" eggetarian ", _NO_HEAT.sub(" mild ", text))
    text = _FREE.sub(_free, text)
    for pattern in _LISTS:
        text = pattern.sub(_avoid, text)
    text = _WANTED.sub(r"\1 . ", text)
    # "No dairy, no egg" and "no dairy and no egg" are two plain exclusions.
    return re.sub(
        rf"(\b(?:no|without)\s+{_TERM}){_AND_NO.pattern}(?=\s+(?:{_TERM}))",
        lambda m: m[1] + " without", text,
    )


def plain(raw):
    """The message with every amount, time and avoided thing in the form the parser knows."""
    text = unicodedata.normalize("NFKC", raw).casefold().replace("’", "'")
    if besides_order(text) != text:
        return " ".join(text.split())  # An order number's digits are never an amount.
    text = romanised(text)
    text = _avoided(" ".join(text.split()))
    text = " ".join(_amounts(" ".join(text.split())).split())
    text = re.sub(r"\bnon ?-? ?veg(?:etarian)?\b", "nonveg", text)  # Never read as "veg".
    return re.sub(r"(?: \.)+(?: ?[,.])*(?= |$)", " .", text).removesuffix(" .")


_CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
    strict=True,
))
_VOWELS = dict(zip("अआइईउऊएऐओऔऑ", "a a i i u u e ai o au o".split(), strict=True))
_MATRAS = dict(zip("ािीुूेैोौॉ", "a i i u u e ai o au o".split(), strict=True))


def latin(word):
    """An unlisted Hindi word the way people type it: "हमारे" is "hamare", "छोड़" is "chhod".

    The silent "a" is left out at the end and between two sounded syllables: "चलता" is "chalta".
    """
    parts = []  # [consonant or "", vowel, whether the vowel was only implied]
    for letter in unicodedata.normalize("NFD", word):
        if letter in _CONSONANTS:
            parts.append([_CONSONANTS[letter], "a", True])
        elif letter in _VOWELS:
            parts.append(["", _VOWELS[letter], False])
        elif letter in _MATRAS and parts:
            parts[-1][1:] = _MATRAS[letter], False
        elif letter == "्" and parts:
            parts[-1][1:] = "", False
        elif letter in "ंँ" and parts:
            parts[-1][1:] = parts[-1][1] + "n", False
        elif letter not in "़ः":
            return word
    if parts and parts[-1][2] and len(parts) > 1:
        parts[-1][1] = ""
    for i in range(len(parts) - 2, 0, -1):
        if parts[i][2] and parts[i][1] and parts[i - 1][1] and parts[i + 1][0] and parts[i + 1][1]:
            parts[i][1] = ""
    return "".join(sound + vowel for sound, vowel, _ in parts)


def romanised(raw):
    """The message in one script. Listed words get their usual spelling, others their sound."""
    text = unicodedata.normalize("NFKC", raw).casefold().replace("’", "'")
    return _WORD.sub(
        lambda m: _SCRIPT.get(_bare(m[0])) or (latin(m[0]) if m[0] >= "ऀ" else m[0]), text
    )


def no_allergies(raw):
    """Whether the customer says there is nothing to avoid, in any of the three languages."""
    text = unicodedata.normalize("NFKC", raw).casefold().replace("’", "'")
    text = _WORD.sub(lambda m: _SCRIPT.get(_bare(m[0]), m[0]), text)
    return nothing_to_avoid(" ".join(text.split()))


__all__ = ["MIN_PRICE", "no_allergies", "plain", "romanised"]

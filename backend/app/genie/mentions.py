"""Food named without a wish to avoid it: "extra cashews", "milk is no problem", "can't live
without eggs", and the opposite inside the same sentence: "not allergic to milk, but to eggs".

Asking about every allergen that is mentioned wears customers out, and people stop reading
questions they do not need. Each rule here must match the whole statement around the allergen.
A contrast ("but", "lekin") or a word nobody knows leaves the message as it was, so it is still
asked about. Nothing here removes an allergen from a profile or from an earlier message.
"""

import re

from ..allergens import CLARIFY, SYNONYMS
from .words import AVOIDANCE, FOOD, HARM, MEDICAL, OFF_TOPIC

_AND = r"(?:\s*,\s*(?:and |or |aur )?|\s+(?:and|or|nor|aur|ya)\s+|\s*[&/]\s*|\s+)"


def _single(names):
    """Leave out "nuts" beside "nut" and "soy milk" beside "soy" and "milk". The pattern of a list
    reads those anyway, and trying each in two ways makes a long list take exponential time."""
    kept = []
    for name in sorted(names, key=lambda w: (len(w), w)):
        one = rf"(?:{'|'.join(kept)})s?"
        if not (kept and re.fullmatch(rf"{one}(?:{_AND}{one})*", name)):
            kept.append(re.escape(name))
    return sorted(kept, key=len, reverse=True)


_NAMES = "|".join(_single(
    (SYNONYMS.keys() | CLARIFY.keys()) - {"none", "no", "nil", "nothing", "na"}
))
_ANY = rf"(?:(?:{_NAMES})s?)"
_LIST = rf"{_ANY}(?:{_AND}{_ANY})*"
_ME = r"(?:(?:mujhe|humein|hame|hamein|hume|main|mein|hum|to|toh|bhi|ab|bilkul|sab) )*"
_NOT = r"(?:nahi|nahin|nai|na)"
_BE = r"(?:(?: (?:hai|hain|hoon|hu|hun|h|hoti|hota|hui|mujhe|humein|abhi|tak|kabhi))*)"
_VERY = r"(?:(?:absolutely|totally|completely|perfectly|really|just|always|all|quite|also|very) )*"

CONTRAST = re.compile(
    r"\b(?:but|though|although|however|except|unless|yet|still|sadly|unfortunately|only if|"
    r"lekin|magar|par|kintu|parantu|warna|afsos|used to|until|till|if|agar|pehle|earlier|once|"
    r"anymore|any more)\b"
)
# "Not allergic to milk, only egg" and "allergic to egg, not milk". The second name decides.
_SWITCH = re.compile(
    rf"\b(?:not|isn't|aren't|never been) (?:at all |really |actually )?allergic to ({_LIST})"
    r"(?:\s*[,.;]?\s*(?:but|just|only|rather|instead|lekin|par|sirf|bas)\b)+"
    r"(?: (?:i|we|he|she|they|am|are|is|i'm|we're|do|very|allergic|get|react|to|the|have|an|"
    rf"allergy|problem|with))* ({_LIST})\b(?! (?:is|are) (?:fine|ok|okay|no))"
)
_NOT_THIS = re.compile(
    rf"\b(allergic to {_LIST})\s*,?\s*(?:and |but )?not (?:to |allergic to )?({_LIST})\b"
)
_SE_SWITCH = re.compile(
    rf"\b({_LIST}) se {_ME}(?:koi )?(?:allergy |dikkat |problem |pareshani |taklif ){_NOT}{_BE}"
    rf"\s*,?\s*(?:lekin|par|magar|bas|sirf|but|only)\s+({_LIST})\s+se{_BE}\b"
)
_FINE = [re.compile(pattern) for pattern in (
    rf"\b(?:i am |i'm |we are |we're |am |are )?not (?:at all |really |actually )?allergic to "
    rf"{_LIST}\b(?: (?:at all|or anything|by the way))*",
    rf"\b(?:i |we )?(?:have |has |had |i've |we've |never |not |ever |any |no |got |there is |"
    rf"zero )*(?:no|never had|never have had|never any|not have|not had|don't have|dont have|"
    rf"zero|never|never had a|never have)(?: (?:a|any|real|big|had|have))* "
    rf"(?:problems?|issues?|troubles?|reactions?|complaints?|allergy|allergies) "
    rf"(?:with|about|eating|having|from|to|drinking|digesting) "
    rf"(?:eating |having |drinking )?{_LIST}\b"
    r"(?: (?:at all|ever|whatsoever|so far))*",
    rf"\b{_LIST} (?:is|are|was|were) {_VERY}(?:fine|ok|okay|no (?:problem|issue|trouble)|"
    r"not (?:a|an) (?:problem|issue|trouble)|safe|allowed|welcome)\b"
    r"(?: (?:with|for|by|to) (?:me|us|all of us|everyone))?(?: (?:to eat|at all|too))*",
    rf"\b{_LIST} (?:does not|do not|doesn't|don't|dont|never|didn't|won't) (?:really |even |ever )?"
    r"(?:bother|affect|hurt|harm|trouble)s?(?: (?:me|us|anyone|my stomach))\b(?: at all)?",
    rf"\b(?:i|we) (?:can|do) (?:easily |happily |definitely |also )?"
    rf"(?:eat|have|handle|take|digest|drink) {_LIST}\b",
    rf"\b{_ME}{_LIST} (?:se|ki|ka) {_ME}(?:(?:koi|kuch|bhi|kisi) )*"
    r"(?:dikkat|problem|allergy|allergic|pareshani|taklif|takleef|samasya|issue|parhez)"
    rf"(?: (?:bhi|to|wagera))* {_NOT}\b{_BE}",
    rf"\b{_ME}{_LIST} (?:(?:sab|sabhi|bhi|to|toh|aaram se|araam se|kuch) )*(?:(?:kha|pee|pi) "
    r"(?:leta|leti|lete|lenge|lunga|lungi|sakta|sakti|sakte)|khata|khati|khate|"
    r"chalega|chalegi|chalenge|chalta|chalti|chalte)\b"
    r"(?! (?:nahi|nahin|nai|na|mat|hi))(?: (?:hoon|hu|hun|hai|hain|h|mujhe|humein|main|hum)\b)*",
)]
_NEEDED = [re.compile(pattern) for pattern in (  # Two refusals that make a wish.
    rf"\b(?:cannot|can't|cant|couldn't|could not|can not|never|won't|don't|dont)(?: \w+){{1,6}} "
    rf"without (?:my |some |an |a |any |the |having |eating )*({_LIST})\b",
    r"\b(?:is|are|feels|feel|seems)(?: \w+)? (?:nothing|incomplete|boring|empty|pointless|no fun|"
    rf"not complete|not the same) without (?:my |some |an |a |any |the )*({_LIST})\b",
    r"\b(?:never|not|can't|cannot|cant)(?: (?:get|be|am|have|had|ever|i|really))* (?:tired|bored|"
    rf"sick|enough) of (?:eating |having )?({_LIST})\b",
    rf"\b({_LIST}) ke (?:bina|bagair) (?:\w+ ){{0,3}}(?:adhoora|adhura|adhoori|adhuri|bekar|"
    r"maza nahi|mazaa nahi|reh nahi|nahi reh|jee nahi|nahi jee|jeena|kya maza|guzara nahi)\b"
    r"(?: (?:aata|sakta|sakti|sakte|hai|hain|hota|paata|paati))*",
)]
_REFUSED_FIRST = re.compile(
    r"(?:cannot|can't|cant|couldn't|could not|can not|never|won't|don't|dont)\b"
)
_ALIVE = re.compile(  # What makes "can't ... without" a wish and not a warning.
    r"\b(?:live|survive|imagine|start|begin|end|function|manage|exist|enjoy|complete|sleep)\b"
)


def _wish(match):
    """"Can't live without eggs" is a wish. "Can't have ... without egg" may be a warning."""
    if " without " in match[0] and _REFUSED_FIRST.match(match[0]) and not _ALIVE.search(match[0]):
        return match[0]
    return f" {match[1]} chahiye "


def settle(text):
    """Drop harmless mentions and keep the real ones. Changes nothing when it is not certain."""
    text = re.sub(r"\bnothing (?:beats|like|better than)\b", " love ", text)
    text = _SWITCH.sub(r" allergic to \2 ", text)
    text = _NOT_THIS.sub(r" \1 ", text)
    text = _SE_SWITCH.sub(r" allergic to \2 ", text)
    if CONTRAST.search(text):
        return text
    for pattern in _NEEDED:
        text = pattern.sub(_wish, text)
    if re.search(r"\b(?:(?:non)?veg|vegetarian|eggetarian|jain|shakahari|meats?|maa?n?s|gosht|"
                 r"mutton|chicken|fish|machh?li)\b", text):
        return text  # "Veg, but egg is fine" names a diet. That is read elsewhere.
    for pattern in _FINE:
        text = pattern.sub(" anything ", text)
    return text


WANTED = re.compile(
    r"(?:\b(?:extra|more|some|lots? of|plenty of|loads? of|add|with|want|wants|need|needs|craving|"
    r"crave|craves|love|loves|like|likes|enjoy|adore|give (?:me|us)|show (?:me|us)|get (?:me|us)|"
    r"send(?: me| us)?|bring(?: me| us)?|have|having|get|eat|eating|order|for|double|find(?: me)?|"
    r"any|suggest|recommend|favou?rite is|mood for)"
    rf"(?: (?:some|extra|more|a|an|the|any|few|plate of|of|really|good|nice|fresh|boiled|fried|two|"
    rf"\d+))* {_LIST})"
    rf"|(?:\b(?:dream(?:ing|t|ed)?|thinking|think) (?:of|about) {_LIST})"
    rf"|(?:\b{_LIST}(?: (?:on|in|with|for) (?:my |the |a )?\w+)? would be (?:so |just |really )?"
    r"(?:heaven\w*|great|nice|good|lovely|perfect|awesome|amazing|divine|bliss)\b)"
    rf"|(?:\b{_LIST}(?: \w+){{0,2}} (?:ki|ka) (?:\w+ ){{0,2}}(?:yaad|talab|tamanna)\b)"
    rf"|(?:\b{_LIST}(?: \w+)? (?:milt[aei]|milega|milegi|mil jaye\w*|mil jaa?ye\w*)\b)"
    rf"|(?:\b{_LIST}(?: (?:is|are|was))? (?:my |our |the )?(?:all[- ]time )?"
    r"(?:favou?rites?|fav|faves?|best|love|life|delicious|yummy|amazing|tasty)\b)"
    rf"|(?:\b{_LIST}(?: (?:ki|ka|ke|wali|wala|wale|khane|khana|peene|masala|curry|chutney|chatni|"
    r"dish|dishes|bhurji|omelette|boil|boiled|fried|sabzi|mithai|to|toh|bahut|bohot|mujhe|humein|"
    r"hume|bhi|extra|zyada|thoda|thodi|thode|thoda sa|zaroor|zarur|jaroor|please|pls|kuch|koi|"
    r"bada|bade|badi|sabse|dil|se))* (?:pasand|chahiye|chahie|chaiye|mann|man|mood|craving|"
    r"khilao|khila|dikhao|dikha|batao|do|dena|de|dedo|dijiye|bhejo|bhej|bhejna|bhejiye|dalo|"
    r"daalo|daal|dal|dalna|daalna|dalwa|dalwana|mangwao|mangao|lao|laao|laana|milega|milegi|"
    r"milenge|achha|accha|acche|achhe|badhiya|extra|zaroor|zarur|jaroor|khaunga|khaungi|"
    r"khayenge|khana hai|favourite|wala|wali|wale)\b)"
)
# Reviewed words that say nothing about harm. With an allergen, any other unknown word is asked
# about. Body parts, reactions, places of care and every word of refusal stay out of this list.
HARMLESS = frozenset(
    # Ordering and cooking
    "oil sells selling sold jisme jismein puff puffs level levels "
    "load loaded topped toppings topping sprinkle sprinkled plate plates portion boil boiled "
    "scrambled poached half roasted roast steamed baked smoked stuffed crushed chopped sliced "
    "whole tadka tadke bhuna bhurji sabzi sabji mithai chutney chatni masaledar homemade crunchy "
    "juicy chunky "
    "chunks saucy smooth thick buttery nutty milky desi style version dish wrap platter combo "
    "starter starters side sides main course serve served pack packed parcel packing "
    # Asking and sending, Hindi and English
    "bhejna bhejo bhej bhejiye bhejwa dalwa dalna daalna dalwana dalwado mangwao mangao mangwana "
    "laana laao maar marke banate banti bante banta banao banwa milta milti milte milegi milenge "
    "karte khaunga khaungi khayenge khaana wahi yahi vahi zaroor zarur jaroor please available "
    "stock deliver delivered popular famous recommend recommended serving choose offer offers "
    # Liking
    "favourite favorite fav fave faves crave craves loves loved likes liked enjoy enjoys adore "
    "adores fan lover lovers prefer prefers jaan dil pasandida tasty tastier tastiest yummy "
    "amazing excellent superb wonderful brilliant heavenly obsessed addicted sounds looks smells "
    "tastes perfect ideal dream mast zabardast lajawab mazedar mazaa maza badhiya ekdum "
    "accha acche achhe achhi acchi waise sahi best bestest wow omg hmm yum "
    # How much and when
    "much bada badi bade double triple tons loads plenty heaps generous enough'n sab sabhi dono "
    "sath saath roz every day daily always today tonight tomorrow morning weekend sunday monday "
    "tuesday wednesday thursday friday saturday sham jaldi quickly asap early late din life meal "
    "bilkul ice cold hot dost dosto dabba katli scoop glass cup bowl "
    "bhurji fry yaad aa aati rahi raha rahe heaven dreaming dreamt morning since "
    "yaha yahan maggi rn noodles fresher lagti lagta lagte gravy bohot bahut would be match win "
    # People and occasions
    "bro dude guys buddy boss team office kids kid wife husband mom mum mummy dad papa mother "
    "father brother sister son daughter family friends friend roommate log logo logon bacche "
    "bacchon bachon bachche party festive birthday anniversary occasion festival diwali holi eid "
    "christmas new year week month special specials season katli le aao aana ghar "
    "around here gym protein workout match goes go with combine pair pairs badly bad so without "
    "tumhare aapke pass paas kaisa kaisi kaise konsa kon ki could which what liye "
    "wale lekar pasand leta leti lete".split()
) - {"enough'n"}
_AWAY = re.compile(
    r"\b(?:off|out|away|down|over|done|finished|leave|left|remove\w*|hata\w*|hold|keep|rid|quit|"
    r"giv(?:e|en|ing) up|gave up|cut|ditch\w*|scrap|ban|ban+ed|no more|drop\w*|lose|less|clear of|"
    r"stop\w*|instead of|rather than|chhod\w*|chod\w*|nikal\w*|bachna|bachao|careful\w*|safe|"
    r"mind|last|line|war|enemy|dushman|finish\w*|regret\w*|pay for|paid for|end of|then|"
    r"(?:when|whenever|if|every time|each time|once) (?:i|we|he|she|they|my \w+|you)|"
    r"(?:khate|khaate|khane|khaane|pite|peete) (?:hi|ke baad|se)|history|darr?|"
    r"main (?:to )?(?:gaya|gayi|gone)|(?:gaya|gayi) main|i'?m gone)\b"
    rf"|\b{_LIST} (?:and|aur|&|versus|vs) (?:i|me|my|main|mera|meri|hum|we)\b"
)
_INSIDE = re.compile(  # "Is there milk in it?" may well be asked for a reason.
    r"\b(?:contain\w*|ingredients?|inside|made (?:of|with|from)|in (?:it|this|that|the)|isme\w*|"
    r"usme\w*|ismein|usmein|there)\b"
)


# "Egg would finish me", "milk ruins my day", "prawns got the better of my brother": the food does
# something to somebody. Every such verb is a possible warning, except the clearly happy ones.
_ACTS = re.compile(
    rf"\b{_LIST} (?P<does>(?:(?!(?:and|or|with|for|to|please|show|give|get|send|bring|find|"
    r"let|tell|suggest|recommend|order|want|need|i|we)\b)"
    r"(?!make (?:me |us )?(?:a|an|some|it|this)\b)\w+ ){1,4}?)"
    r"(?:me|us|him|her|them|my|our|his)\b(?P<then>(?: [\w']+){0,3})"
)
# "Prawn curry makes me smile", "milk makes my chai perfect". Only straight after make or give.
_GLAD = re.compile(
    r"^(?: (?:feel|so|very|really|truly|just|all))*"
    r" (?:happy|happier|smile|grin|drool|hungry|hungrier|nostalgic|crave|strong|stronger|energy|"
    r"joy|life|day|week|evening|mouth water\w*|heart (?:sing|happy|full|melt)|soul (?:sing|happy)|"
    r"full|(?:chai|tea|coffee|curry|dessert|meal|snack|lunch|dinner|breakfast|biryani|dish) "
    r"(?:perfect|better|complete|great|tasty|tastier|special))\b"
)
_CHEER = re.compile(r"\b(?:makes?|made|gives?|gave) $")
_BODY = (
    r"(?:throat|tongue|lips?|mouth|face|cheeks?|skin|eyes?|eyelids?|nose|ears?|chest|lungs?|"
    r"airways?|windpipe|stomach|tummy|belly|gut|insides|hands?|body)"
)
# "Nuts make my throat close up", "my airway tightens after milk", "moongfali se gala band".
_HURTS = re.compile(
    rf"\b(?:makes?|made|making|leaves?|left) (?:(?:my|his|her|our|their|the|[\w']+'s) )"
    rf"(?:\w+ )?{_BODY}\b(?! (?:water|happy|full|sing|smile|glow|warm)\w*)"
    r"|\b(?:throat|airways?|windpipe|chest|gala|gale)(?: \w+)? "
    r"(?:clos\w*|tight\w*|shut\w*|seiz\w*|constrict\w*|narrow\w*|block\w*|band|bandh|jam)\b"
)
_HAPPY = re.compile(
    r"\b(?:happy|smile|smiling|drool\w*|hungry|calls?|calling|cheers?|comforts?|remind\w*|suits?|"
    r"excites?|tempts?|is|are|was|were|on|in|from|at|near)\b"
)


def acts(text):
    return any(
        not _HAPPY.search(found["does"])
        and not (_CHEER.search(found["does"]) and _GLAD.search(found["then"]))
        for found in _ACTS.finditer(text)
    )


def reactions(text):
    """What a food does to a body, marked as a reaction. The menus' own foods only."""
    if not re.search(rf"\b{_ANY}\b", text):
        return text
    return _HURTS.sub(lambda m: m[0] + " allergic reaction ", text)


def put_away(m):
    """"Get rid of the peanuts", "I had to give up milk". Never read as a wish for them."""
    text = " ".join(m.text.split())
    return acts(text) or bool(_AWAY.search(WANTED.sub(" ", text)))


def welcomed(m):
    """Whether the allergens are named with nothing that could mean harm or refusal."""
    text = " ".join(m.text.split())
    words = set(m.words)
    if CONTRAST.search(text) or acts(text) or words & (AVOIDANCE | HARM | MEDICAL | OFF_TOPIC):
        return False
    rest = WANTED.sub(" ", text)
    if (m.question or m.asking) and _INSIDE.search(text):
        return False
    if _AWAY.search(rest):
        return False
    return not [
        w for w in m.unknown
        if w in rest.split() and not {w, w.removesuffix("s")} & (HARMLESS | FOOD)
    ]


_BACK = re.compile(
    r"\b(?:they|them|it|these|those|that|this|usse|isse|unse|inse|khate|khaate|khaya|khayi|"
    r"khane ke baad|khaate hi|iske|uske)\b"
)


def warned(m):
    """"Love prawns, they send me to the ER": a later part about them, in words nobody knows."""
    unknown = set(m.unknown) - HARMLESS
    parts = re.split(r"[,.;:!]+|\b(?:and|but|because|cause|coz|kyunki|aur|sadly|yet)\b", m.text)
    seen = False
    for part in parts:
        if seen and _BACK.search(part) and unknown & set(part.split()):
            return True
        seen = seen or bool(re.search(rf"\b{_ANY}\b", part))
    return False

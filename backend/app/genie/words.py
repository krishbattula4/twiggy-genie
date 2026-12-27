"""Public words grouped by what they mean in a food order.

Two uses, kept apart on purpose. The local reader looks up meanings here. `SENDABLE` is the only
list from which a word may ever leave for Cloudflare. It has no diet, allergen, health, faith,
person, place, contact or amount words, and nothing from the private catalog.
"""

# Devanagari spellings the older translation table does not have. Meanings below use one spelling.
ROMAN = {
    "चलता": "chalta", "चलती": "chalti", "चलते": "chalte", "चलेगा": "chalega", "चलेगी": "chalegi",
    "पसंद": "pasand", "ज़रूर": "zaroor", "भेजना": "bhejna", "भेज": "bhej", "भेजो": "bhejo",
    "साउथ": "south", "नॉर्थ": "north", "sauth": "south", "कैलोरी": "calories",
    "vala": "wala", "vali": "wali", "vale": "wale", "reting": "rating",
    "चटनी": "chutney", "डालना": "dalna", "डलवा": "dalwa", "सूजन": "swelling", "साँस": "saans",
    "फर्क": "fark", "अंतर": "antar", "मतलब": "matlab", "मेरे": "mere", "बड़ा": "bada",
    "लोगों": "logon", "लोगो": "logo", "सब": "sab", "हरा": "hara", "हरे": "hare", "हरी": "hari",
    "निशान": "nishan", "लाल": "laal", "व्रत": "vrat", "उपवास": "upvas", "नवरात्रि": "navratri",
    "अधिकतम": "maximum", "लाओ": "lao", "खिलाओ": "khilao", "मंगवाओ": "mangwao", "जेब": "jeb",
    "जान": "jaan", "जाऊंगा": "jaunga", "होता": "hota", "होती": "hoti", "जानवर": "jaanwar",
    "किसे": "kise", "कहते": "kehte",
    "नंबर": "number", "नम्बर": "number", "प्लेट": "plate", "प्लेटें": "plates", "पक्का": "pakka",
    "जगह": "jagah", "उसकी": "uski", "बदले": "badle",
    "तीसरे": "teesre", "तीसरी": "teesri", "दूसरे": "doosre", "चौथी": "chauthi", "पाँचवाँ": "fifth",
    "पाँचवा": "fifth", "पांचवा": "fifth",
    "पहले": "pehle", "उसे": "usse", "रखिए": "rakho",
    "दिए": "diye", "दिये": "diye", "थे": "the", "लगे": "lage", "था": "tha", "थी": "thi",
    "मम्मी": "mummy",
    "पापा": "papa", "घर": "ghar",
    "ad": "add",
    "भूख": "bhook", "भूखा": "bhook", "खाने": "khane", "खा": "kha", "मन": "mann", "कोई": "koi",
    "क्या": "kya", "अभी": "abhi", "समय": "samay", "नाश्ता": "nashta", "नाश्ते": "nashta",
    "सुबह": "subah", "दोपहर": "dopahar", "लंच": "lunch", "शाम": "shaam", "चाय": "chai",
    "स्नैक": "snack", "रात": "raat", "डिनर": "dinner", "सस्ता": "sasta", "सस्ते": "sasta",
    "महंगा": "mehnga", "जल्दी": "jaldi", "मीठा": "meetha", "मीठी": "meetha", "मिठाई": "mithai",
    "तीखी": "teekha", "तीखा": "teekha", "मिर्च": "mirchi", "फीका": "phika", "हल्का": "halka",
    "चटपटा": "chatpata", "गरम": "garam", "ठंडा": "thanda", "बारिश": "barish", "आज": "aaj",
    "और": "aur", "आधा": "aadha", "सिर्फ": "sirf", "बस": "bas", "निकालो": "nikalo", "खाली": "khali",
    "रहने": "rehne", "दे": "de", "ठीक": "theek", "अच्छा": "accha", "पूरा": "poora",
    "खत्म": "khatam", "हिसाब": "hisaab", "कितनी": "kitni", "इसे": "ise", "वो": "woh",
    "इसकी": "iski",
    "नमस्ते": "namaste", "धन्यवाद": "dhanyavaad", "शुक्रिया": "shukriya", "कौन": "kaun", "सा": "sa",
    "कब": "kab", "कहां": "kahan", "कहाँ": "kahan", "कैसे": "kaise", "देर": "der", "बाकी": "baki",
    "बचा": "bacha", "है": "hai", "हैं": "hain", "हूं": "hoon", "का": "ka", "की": "ki", "को": "ko",
    "से": "se", "मुझे": "mujhe", "बहुत": "bahut", "भी": "bhi", "ही": "hi", "रही": "rahi",
    "रहा": "raha", "लगी": "lagi", "सबसे": "sabse", "मिलेगा": "milega", "हो": "ho", "गया": "gaya",
    "तक": "tak", "नीचे": "neeche", "रुपए": "rupaye", "रुपया": "rupaye", "रु": "rs", "सौ": "sau",
    "मिनट": "minutes", "घंटा": "ghanta", "घंटे": "ghante", "आधे": "aadhe", "ज्यादा": "zyada",
    "ज़्यादा": "zyada", "ना": "na", "या": "ya", "व": "aur", "बजट": "budget",
    # What people must avoid comes first: a word missed here is an allergy missed.
    "एलर्जी": "allergy", "एलर्जिक": "allergic", "अलर्जी": "allergy", "बिना": "bina",
    "बचना": "bachna", "दूर": "door", "परहेज": "parhez", "बगैर": "bina",
    "बग़ैर": "bina", "छोड़कर": "chhodkar", "जिसमें": "jisme", "जिसमे": "jisme", "शाकाहारी": "veg",
    "दूध": "milk", "डेयरी": "dairy", "मूंगफली": "peanut",
    "मूँगफली": "peanut", "अंडा": "egg", "अंडे": "egg", "अण्डा": "egg", "अण्डे": "egg",
    "काजू": "cashew", "बादाम": "almond", "अखरोट": "walnut", "पिस्ता": "pista", "सोया": "soy",
    "सोयाबीन": "soy", "ग्लूटेन": "gluten", "गेहूं": "wheat", "गेहूँ": "wheat", "मैदा": "maida",
    "झींगा": "prawn", "झींगे": "prawn", "केकड़ा": "crab", "मछली": "fish", "मेवे": "nuts",
    "मेवा": "nuts", "दही": "dahi", "घी": "ghee", "मक्खन": "butter",
    "doodh": "milk", "dudh": "milk", "anda": "egg", "ande": "egg", "anday": "egg",
    "jhinga": "prawn", "jheenga": "prawn", "jhinge": "prawn", "jheenge": "prawn",
    "andey": "egg", "moongfali": "peanut", "mungfali": "peanut", 
    "kekda": "crab", "mewa": "nuts", "meve": "nuts",
    "gehu": "wheat", "gehun": "wheat", "bagair": "bina", "alergy": "allergy", "alergic": "allergic",
    "allergie": "allergy", "alergies": "allergies", "allergc": "allergic",
    "परेशानी": "pareshani", "दिक्कत": "dikkat", "तकलीफ": "taklif", "समस्या": "samasya",
    "मांस": "meat", "माँस": "meat", "मीट": "meat", "मांसाहारी": "nonveg", "मांसाहार": "meat",
    "नॉन": "non",
    "वेजिटेरियन": "veg", "प्योर": "pure", "शुद्ध": "pure", "जैनी": "jain",
    "एग": "egg", "मिल्क": "milk", "आटा": "atta", "आटे": "atta", "मैदे": "maida", "नट्स": "nuts",
    "सीफूड": "seafood", "प्रॉन": "prawn", "प्रॉन्स": "prawns", "लैक्टोज": "lactose",
    "बटर": "butter", "क्रीम": "cream", "मलाई": "malai", "चीज": "cheez", "चीजों": "cheez",
    "मना": "mana", "दोनों": "dono", "दोनो": "dono", "डॉक्टर": "doctor", "सूज": "sooj",
    "खुजली": "khujli", "उल्टी": "ulti", "सांस": "saans", "बीमार": "bimar", "किसी": "kisi",
    "इसमें": "isme", "उसमें": "usme", "उसके": "uske", "इसके": "iske",
    "लेकिन": "lekin", "मगर": "magar", "पर": "par", "मैं": "main", "हम": "hum", "हूँ": "hoon",
    "लेता": "leta", "लेती": "leti", "लेते": "lete", "खाता": "khata", "खाती": "khati",
    "खाते": "khate", "सकता": "sakta", "सकती": "sakti", "करना": "karna", "करनी": "karna",
    "खर्च": "kharch", "पैसे": "paise", "पास": "paas", "भीतर": "andar", "अधिक": "zyada",
    "लिमिट": "limit", "मैक्स": "max", "ऊपर": "upar", "डिश": "dish", "डिशेज": "dishes",
    "बताइए": "suggest", "दीजिए": "dijiye", "चाहिये": "chahiye", "देना": "dena",
    "डेढ़": "dedh", "ढाई": "dhai", "साढ़े": "saadhe", "सवा": "sava", "पौने": "paune",
    "पाँच": "paanch", "छह": "chhe", "छः": "chhe", "सात": "saat", "आठ": "aath", "नौ": "nau",
    "बीस": "bees", "पच्चीस": "pachees", "तीस": "tees", "चालीस": "chalis", "पचास": "pachas",
    "साठ": "saath", "सत्तर": "sattar", "पचहत्तर": "pachattar", "अस्सी": "assi", "नब्बे": "nabbe",
    "हजार": "hazaar",
    # Drinks.
    "पीना": "peena", "पीने": "peene", "प्यास": "pyaas", "प्यासा": "pyaasa", "प्यासी": "pyaasi",
    "पानी": "pani", "जूस": "juice", "शरबत": "sharbat", "शर्बत": "sharbat", "छाछ": "chaas",
    "शिकंजी": "shikanji", "ड्रिंक": "drink", "ड्रिंक्स": "drinks",
    # Common foods.
    "चिकन": "chicken", "मुर्गा": "chicken", "मटन": "mutton", "पनीर": "paneer", "बिरयानी": "biryani",
    "बिरियानी": "biryani", "डोसा": "dosa", "इडली": "idli", "सांभर": "sambar", "चावल": "rice",
    "दाल": "dal", "रोटी": "roti", "नान": "naan", "पराठा": "paratha", "पराठे": "paratha",
    "थाली": "thali", "नूडल्स": "noodles", "नूडल": "noodles", "सलाद": "salad", "सूप": "soup",
    "समोसा": "samosa", "पकोड़ा": "pakora", "पकौड़े": "pakora", "चाट": "chaat", "वड़ा": "vada",
    "पाव": "pav", "भाजी": "bhaji", "पोहा": "poha", "उपमा": "upma", "खिचड़ी": "khichdi",
    "पुलाव": "pulao", "छोले": "chole", "राजमा": "rajma", "आलू": "aloo", "गोभी": "gobi",
    "खीर": "kheer", "हलवा": "halwa", "जलेबी": "jalebi", "गुलाब": "gulab", "जामुन": "jamun",
    "केक": "cake", "आइसक्रीम": "icecream", "पिज़्ज़ा": "pizza", "पिज्जा": "pizza",
    "बर्गर": "burger",
    "मोमो": "momo", "रोल": "roll", "मसाला": "masala", "करी": "curry", "लस्सी": "lassi",
    "कॉफी": "coffee", "चाइनीज": "chinese", "वेज": "veg", "नॉनवेज": "nonveg",
    "panner": "paneer", "paner": "paneer", "panir": "paneer", "biriyani": "biryani",
    "briyani": "biryani", "biriani": "biryani", "dosai": "dosa", "chawal": "rice",
    "murgh": "chicken",
    "murga": "chicken", "murgi": "chicken", "machli": "fish", "machhli": "fish",
    "gosht": "meat", "maans": "meat",
    "chiken": "chicken", "chickn": "chicken", "sallad": "salad", "noodels": "noodles",
}

TRANSLATE = {
    "कार्ट": "cart",
    "दिखाओ": "dikhao",
    "दिखाइए": "dikhao",
    "दिखा": "dikha",
    "में": "mein",
    "जोड़ो": "add",
    "जोड़": "add",
    "डालो": "daalo",
    "डाल": "daal",
    "करो": "karo",
    "कर": "kar",
    "वाला": "wala",
    "वाली": "wali",
    "हटाओ": "remove",
    "हटा": "remove",
    "बदलो": "badlo",
    "बदल": "badal",
    "कम": "kam",
    "तीखा": "spicy",
    "चाहिए": "chahiye",
    "शाकाहारी": "veg",
    "जैन": "jain",
    "रुपये": "rupaye",
    "अंदर": "andar",
    "के": "ke",
    "ऑर्डर": "order",
    "खाना": "food",
    "बताओ": "suggest",
    "कुछ": "kuch",
    "दिखाना": "dikhao",
    "नहीं": "nahi",
    "मत": "mat",
    "पहला": "pehla",
    "पहली": "pehli",
    "दूसरा": "dusra",
    "दूसरी": "dusri",
    "तीसरा": "teesra",
    "चौथा": "fourth",
    "पांचवां": "fifth",
    "एक": "ek",
    "दो": "do", "न": "na",
    "तीन": "teen",
    "चार": "chaar",
    "पांच": "five",
    "मेरा": "mera",
    "मेरी": "meri",
    "यह": "yeh",
    "ये": "ye",
    "इसको": "isko",
    "इसका": "iska",
    "कितना": "kitna",
    "कितने": "kitne",
    "प्रीव्यू": "preview",
    "रिव्यू": "review",
    "चेकआउट": "checkout",
    "बिल": "bill",
}
# Only this public vocabulary and placeholders can reach the provider.


def _set(text):
    return frozenset(text.split())


# A word may carry several meanings. The rest of the message decides.
MEANINGS = {name: _set(text) for name, text in {
    "hunger": "hungry hunger starving starved famished appetite bhook bhookh bhukh bhooka bhookha",
    "eat": "eat eating food foods meal meals dish dishes khana khaana khane khaane kha khau khaun "
           "khaye khaao khilao bite dine order cook cooking feast",
    "suggest": "suggest recommend idea ideas surprise pick choose decide help whatever anything "
               "something kuch batao suggestion suggestions options option koi show dikhao browse "
               "find want need craving mood mann",
    "now": "now abhi currently moment waqt hour samay",
    "breakfast": "breakfast nashta naashta nashte naashte morning subah",
    "brunch": "brunch",
    "lunch": "lunch lunchtime dopahar afternoon noon",
    "evening_snack": "snack snacks snacking shaam sham evening munch munchies nibble nibbles",
    "dinner": "dinner dinnertime supper tonight night raat",
    "late_night": "midnight",
    "cheap": "cheap cheaper cheapest sasta saste sasti affordable economical inexpensive lowest",
    "costly": "expensive costly pricey mehnga mehenga mehngi",
    "fast": "fast faster fastest quick quicker quickest quickly jaldi hurry hurried urgent soonest",
    "rated": "best top popular famous favourite favorite usually",
    "sweet": "sweet sweets meetha meethi mitha mithai dessert desserts sugary",
    "spicy": "spicy spicier spiciest teekha teekhi teekhe tikha tikhi tikhe mirchi mirch chilli "
             "chili chillies masaledar fiery",
    "hot": "hot",
    "mild": "mild milder mildest bland phika feeka soothing",
    "light": "light lighter halka halke heavy heavier filling bhaari",
    "texture": "tangy chatpata chatpate khatta sour zesty crunchy crispy crisp fried cheesy creamy "
               "juicy chewy",
    "comfort": "comfort comforting cosy cozy warm warming garam simple homely wholesome",
    "cool": "cold cool cooling chilled thanda thandi refreshing fresh icy",
    "weather": "rain rainy raining monsoon barish baarish weather sunny winter summer outside",
    "feeling": "lazy tired bored bore sleepy celebrate celebrating treat indulge adventurous busy "
               "long day today aaj",
    "more": "more another aur extra again",
    "less": "less fewer kam reduce lower lesser",
    "double": "double twice dugna",
    "half": "half halve halved aadha aadhe",
    "pair": "pair couple",
    "only": "only just single sirf bas",
    "remove": "remove delete drop rid discard scrap scratch empty clear skip hatao hata hatado "
              "nikal nikalo nikaal khali",
    "leave": "leave rehne chhodo chodo chhod rakho",
    "swap": "swap replace exchange trade substitute switch badlo badal jagah instead different "
            "else replacement other others rather",
    "pick": "add have take taking try trying grab get give put want select choose pick pack daalo "
            "daal jod lunga loonga lungi loongi chahiye de dedo lao",
    "praise": "good nice great looks sounds perfect fine lovely tasty yummy theek thik accha acha "
              "achha badhiya mast sahi chalega awesome delicious love like",
    "done": "done finish finished finalise finalize complete completed wrap checkout pay paying "
            "proceed ready khatam everything all enough itna poora ahead aage badho",
    "place": "place submit",
    "total": "total bill owe owed cost costs damage amount sum hisaab hisab paying",
    "howmuch": "much kitna kitne kitni",
    "cart": "cart basket tokri picked chosen",
    "this": "it this that these those them isko ise iska iski isse yeh ye woh usko",
    "negative": "not no don dont never nahi nahin nai nope mat na none nothing neither nor cannot "
                "without anymore stop dislike except alawa siva sivay",
    "hesitate": "wait hold ruko pause later yet mind forget think",
    "greet": "hi hello hey hiya namaste namaskar",
    "thanks": "thanks thank thankyou thx shukriya dhanyavaad dhanyawad cheers helpful bye goodbye "
              "ok okay okey",
    "question": "what which who whose when where why how is are does can could kya kaun kaunsa "
                "kaunsi kab kahan kahaan kaise kyun tell explain",
    "when": "when long arrive arrives arriving arrival reach reaches coming deliver delivery "
            "delivered time minutes der kab aaya aayega pahuncha update way late lagega lagegi "
            "lagenge",
    "left": "left remaining remains bacha bachi bache baki baaki",
    "about": "about describe details detail inside contain contains containing ingredients tell",
    "seller": "serve serves serving sell sells restaurant restaurants kitchen outlet shop makes "
              "menu open rest place",
}.items()}
# Words that only hold a sentence together.
GLUE = _set(
    "waise btw fyi tho though book booked bhaiya didi kindly current currently list item "
    "items pakka dijiye dijiyega "
    "jo usse uski usko uske jagah karu karun karoon kare karein "
    "a an the i am im me my mine we us our you your he she they their of to for from with on in at "
    "by up down over so too very really quite bit little kinda sort kind and or but if then than "
    "as be been being was were will would should shall may might must please pls plz kindly some "
    "any there here hai hain ho tha thi ka ki ke ko se mein main mujhe mera meri mere hum humein "
    "aap aapke apna kar karo karna kardo do dena dijiye wala wali wale bhi hi to toh sa si sakta "
    "sakti sakte hoon hu raha rahi rahe lagi laga lagta par per out has had gets got getting gives "
    "feel feeling looking look genie bahut bohot zyada jyada yaar bhai sir let lets go going thing "
    "things stuff one ones make made makes said milega milegi loon lo sabse hua gaya hogaya meant "
    "also "
    "actually maybe sure able could people everyone having had remind been off hm hmm umm uh ugh "
    "also "
    "oh ah haha many isme usme thak thaka thaki next wanted still changed during ab lot lots"
)
YES = _set("yes yeah yep yup sure haan ha haanji ji confirm confirmed approve approved")
KNOWN = frozenset().union(*MEANINGS.values()) | GLUE | YES

# Never sent, even though the local reader understands them. Amounts, people, accounts and places
# are replaced by a neutral marker or left out.
_LOCAL_ONLY = YES | _set(
    "namaskar bhai sir yaar genie he she they their people everyone minutes cook cooking hour"
)
# Everyday words the local reader has no meaning for but a model can use: they compare, connect or
# judge. Reviewed one by one: none names a person, place, date, body, belief, amount or subject.
# They stay unknown to the local reader, and are never changed into another word.
EVERYDAY = _set(
    "after again already alike along although because better besides both bigger smaller choice "
    "choices choosing compare compared confused confusing continue decided deciding decision did "
    "difference dull each early either exciting expected finally flavour flavours "
    "flavor flavors forgetting forgot full fully fun happen happens happening hoping "
    "interesting kinds like maybe meh missed missing most move moving nicer nicely normal often "
    "ones oily particular plenty portion portions prefer proper properly quality rather "
    "right same saucy see seem seems share since size sizes soggy sound sounded "
    "special spare step still stuck such suit suits surely taste tastes tasted tempting "
    "tough typical unsure variety well while wish wonder wondering wrong yourself "
    "aage aisa aise aisi alag arre bataiye behtar behtareen bilkul chal chalo chalein chaliye "
    "cheez cheezein chuna chunna dekh dekho dekhna dekhte dikhta dikhte dikhaiye doosra "
    "dusre ekdum hoga hogi hota hoti inme inmein itne itni jaise jaisa jaisi jaye jaaye jaldi "
    "kaafi kaisa kaisi kaunse kis kisi kyu lag lage lagti lagte laga lekin lena lete leti le "
    "magar mangwa mangao maza maja mil milta naya nayi naye padega pasand phir fir sach saath "
    "samajh shayad soch socho tareeka thoda thodi thode tum tumhi tumhe waisa waise waisi wahi "
    "yahi zara zaroor"
)
SENDABLE = (KNOWN | EVERYDAY) - _LOCAL_ONLY
HINDI = _set(
    "bhook bhookh bhukh bhooka bhookha khana khaana khane khaane kha khau khaun khaye khaao "
    "khilao kuch batao koi dikhao mann abhi waqt samay nashta naashta nashte naashte subah "
    "dopahar shaam sham raat sasta saste sasti mehnga mehenga mehngi jaldi meetha meethi mitha "
    "mithai teekha teekhi tikha tikhi mirchi mirch phika feeka halka halke bhaari khatta garam "
    "thanda thandi barish baarish aaj aur kam dugna aadha aadhe sirf bas hatao hata hatado nikal "
    "nikalo nikaal khali rehne chhodo chodo chhod rakho badlo badal jagah daalo daal jod lunga "
    "loonga lungi loongi chahiye de dedo lao theek thik accha acha achha badhiya mast sahi "
    "chalega khatam itna poora hisaab hisab kitna kitne kitni tokri isko ise iska iski isse yeh "
    "ye woh usko nahi nahin nai mat ruko kya kaun kaunsa kaunsi kab kahan kahaan kaise kyun der "
    "aaya aayega pahuncha bacha bachi bache baki baaki hai hain ho tha thi ka ki ke ko mein mujhe "
    "mera meri mere hum humein aap aapke apna karo karna kardo dijiye wala wali wale bhi hoon "
    "raha rahi rahe lagi laga bahut bohot zyada jyada yaar bhai milega milegi loon sabse hua gaya "
    "hogaya haan haanji ji dikha pehla pehli dusra doosra dusri teesra ek teen chaar"
)

# Ordinary public names of dishes, ingredients and cuisines. Not taken from the private catalog:
# a word listed here only means "this is food, so search for it".
FOOD = _set(
    "biryani dosa idli sambar paneer rice noodles dal roti paratha naan kulcha thali chicken "
    "mutton fish egg eggs prawn prawns crab lamb curry gravy salad soup masala tikka kebab kebabs "
    "korma kofta samosa pakora chaat vada pav bhaji bhel puri poha upma khichdi pulao manchurian "
    "momo momos pizza burger burgers pasta sandwich sandwiches roll rolls fries sushi ramen taco "
    "tacos burrito lasagna steak hummus falafel shawarma kathi chole bhature rajma aloo gobi "
    "palak methi kheer halwa jalebi gulab jamun rasmalai kulfi icecream cream cake cakes brownie "
    "brownies chocolate custard lassi coffee juice milkshake smoothie tandoori butter makhani "
    "kadai hakka schezwan chettinad hyderabadi dum rava mysore medu lemon jeera dabeli chikki "
    "quinoa millet sprouts oats fruit pancake pancakes waffle waffles omelette toast bread cheese "
    "tofu mushroom corn potato onion tomato spinach veggies chips nachos raita chutney papad "
    "uttapam appam puttu vindaloo bhuna keema haleem seekh malai dhokla thepla misal sabudana "
    "ladoo barfi rasgulla josh rogan coastal grilled combo bowl bowls chinese indian north south "
    "seafood italian mexican thai japanese korean continental lebanese arabic american vietnamese "
    "punjabi gujarati bengali rajasthani maharashtrian mughlai kerala goan andhra kashmiri"
)
# Things to drink. Kept apart from food, so that nobody who is thirsty is shown a curry. None of
# these is in `SENDABLE`: a message about drinks is always read here.
DRINKS = _set(
    "tea chai coffee lassi juice juices shake shakes milkshake milkshakes smoothie smoothies soda "
    "cola coke lemonade sharbat shikanji chaas buttermilk mocktail mocktails water pani thandai "
    "kadha"
)
THIRST = _set(
    "drink drinks drinking beverage beverages thirst thirsty peena peene pyaas pyas pyaasa pyaasi "
    "pyasa pyasi"
)
# What a menu is searched for when no drink is named.
ANY_DRINK = {"": ("tea", "coffee", "juice", "lassi"), "hot": ("tea", "chai", "coffee"),
             "cold": ("juice", "lassi", "soda", "shake")}
SNACKS = _set(
    "chaat puri vada pav dabeli bhel roll rolls samosa samosas pakora pakoras kebab kebabs momo "
    "momos sandwich sandwiches fries nachos chips dhokla chikki popcorn cutlet cutlets"
)
# Joined to a neighbouring dish these are part of its name ("fried rice"). Alone they are not.
MODIFIERS = _set(

    "fried hot chilli chili cold sweet sour crispy creamy cheesy mirchi street healthy"
)
# Requests no food service answers. Unknown words elsewhere still get an honest search or question.
OFF_TOPIC = _set(
    "news cricket football score scores movie movies film films song songs music joke jokes poem "
    "story stories essay homework code coding program python javascript math maths equation "
    "calculate translate translation president minister capital country countries stock stocks "
    "bitcoin crypto flight flights train trains ticket tickets taxi cab game games video videos "
    "politics election horoscope lottery car laptop history geography science gaana gaane"
)
# Help topics, most specific first. The answers live beside the assistant.
TOPICS = {name: _set(text) for name, text in {
    "group": "group together teammates colleagues split sharing",
    "payment": "payment payments card cards cash cod refund refunds wallet credit debit upi real "
               "fake simulated demo charge charged",
    "address": "address addresses location destination",
    "account": "password account login logout signout profile email phone",
    "privacy": "data privacy private store stored storing save saved secure safe",
    "memory": "remember memory",
    "closed": "closed shut",
    "voice": "voice speak mic microphone hindi hinglish english language languages",
}.items()}
# Said with an allergen, these always mean "keep it away from me". Tightening is always safe.
AVOIDANCE = _set(
    "allergic allergy allergies intolerant intolerance react reacts reaction ill sick upset "
    "upsets upsetting "
    "avoid without exclude skip minus sans hate cannot not no dont never nahi nahin mat bina na "
    "mana trouble troubles problem problems issue issues sensitive sensitivity dikkat pareshani "
    "taklif takleef samasya banned hives rash away omit band "
    "swell swells swelling swollen itch itchy itching vomit vomiting anaphylaxis anaphylactic "
    "epipen sooj soojta soojti khujli ulti saans bimar beemar parhez "
)
# Words that refuse, bound or restrict something. A misspelling near one of these is never turned
# into an ordinary word, and nothing is turned into a refusal unless no other word is as close.
REFUSALS = _set(
    "no not never dont cannot without avoid except exclude minus skip nahi nahin mat bina free "
    "allergic allergy allergies intolerant"
)
BOUNDS = _set(
    "under below above over within upto max maximum minimum least most budget limit less more "
    "than tak andar zyada kam"
)
# Said of the body, these mean that something does harm, whether or not the menus know its name.
HARM = _set(
    "allergic allergy allergies intolerant intolerance react reacts reaction ill sick hives rash "
    "upsets upsetting "
    "sensitive sensitivity trouble troubles dikkat pareshani taklif takleef samasya "
    "swell swells swelling swollen itch itchy itching vomit vomiting anaphylaxis anaphylactic "
    "epipen sooj soojta soojti khujli ulti saans bimar beemar"
)
# These do not say so alone. Beside wheat, nuts or cheese they turn a mention into a limit.
MEDICAL = HARM | _set("doctor hospital digest digesting pachta pachti pachte parhez mana avoid")
# Real words one letter away from one of ours. They are not slips, so they stay as typed.
REAL_WORDS = _set(
    "past coast deer dear tear spell smell deal base bass lover thick lather chart sleep hat theme "
    "chose tried meat hoti hota hote band dono maida atta jaan wahi yahi vahi kahi rahi jaana jana "
    "jane jean jeans "
    "khata khati khate dost dosto haal"
) | (EVERYDAY - {"nayi"})
ALLOWANCE = _set("ok okay fine allowed safe alright again back theek")
ORDINALS = {
    "1st": 1, "pehle": 1, "2nd": 2, "dusre": 2, "doosre": 2, "doosri": 2, "3rd": 3, "teesri": 3,
    "teesre": 3, "tisra": 3, "4th": 4, "chautha": 4, "chauthi": 4, "5th": 5, "paanchva": 5,
    "paanchwa": 5, "panchwa": 5, "panchva": 5, "paanchvi": 5, "paanchwi": 5, "chotha": 4,
    "chauthe": 4, "tisri": 3,
}
NUMBERS = {
    "char": 4, "paanch": 5, "panch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "pair": 2, "couple": 2, "single": 1, "dozen": 12,
}

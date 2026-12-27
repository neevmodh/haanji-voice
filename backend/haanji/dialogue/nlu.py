"""Rule-based understanding for English, Hindi and Hinglish.

Deterministic, offline and fast, so the benchmark is reproducible and the demo never
depends on a network call. An LLM-based understanding layer can replace `parse()` behind
the same interface; either way it only proposes, and the Policy Gate decides.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from haanji.lang.digits import normalize_spoken_digits
from haanji.lang.registry import detect_indic

from .concepts import infer

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_HINGLISH_MARKERS = {
    "hai", "hain", "kya", "mera", "meri", "mere", "mujhe", "karo", "kar", "do", "dijiye", "kitna", "kitni", "nahi",
    "ka", "ke", "ki", "aap", "aapka", "batao", "bataiye", "chahiye", "kaise", "kab", "haan", "ji", "kho", "gaya",
    "gayi", "paisa", "paise", "saal", "wala", "wali", "hoga", "milega", "kaunsa", "abhi", "band", "chalu", "bhai",
    "kahan", "kyun", "raha", "rahi", "tha", "thi", "se", "mein", "par", "aur", "yeh", "woh", "kuch",
    "bas", "itna", "dhanyavaad", "accha", "achha", "theek", "thik", "shukriya", "wala", "kardo", "hoon", "hu",
    "kisne", "banaya", "aapko", "tumhe", "tumko", "main", "tum", "bolo", "boliye", "suno", "ruko",
    "maine", "kisi", "kisiko", "bata", "diya", "liya", "liye", "gaye", "unhone", "usne",
}

_ENGLISH_MARKERS = {
    "the", "is", "are", "my", "what", "how", "much", "i", "have", "it", "was", "to", "please", "from", "a", "an",
    "your", "me", "you", "want", "when", "which", "can", "will", "show", "tell", "this", "that", "in", "of", "for",
    "and", "with", "be", "did", "didn't", "don't", "account", "money",
    "does", "or", "every", "would", "should", "if", "there", "who", "any", "not", "on", "at", "won", "sorry", "available", "what's", "who's", "how's", "it's", "i'm", "where's",
}


def detect_language(text: str) -> str:
    indic = detect_indic(text)  # Devanagari (Hindi or Marathi), Gujarati, Tamil, … by script
    if indic:
        return indic
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return "en"
    hing = sum(w in _HINGLISH_MARKERS for w in words)
    eng = sum(w in _ENGLISH_MARKERS for w in words)
    return "hinglish" if hing >= 1 and hing >= eng * 0.5 else "en"


def clearly_english(text: str) -> bool:
    """True when the sentence has an English function word, or a banking request the rules already read."""
    words = re.findall(r"[a-z']+", text.lower())
    return any(w in _ENGLISH_MARKERS for w in words) or parse(text).intent != "unknown"


@dataclass
class Parse:
    intent: str
    slots: dict = field(default_factory=dict)
    confidence: float = 0.0
    lang: str = "en"


def _any(text: str, *patterns: str) -> bool:
    return any(re.search(p, text) for p in patterns)


# ---------------------------------------------------------------- slot extraction
# "block my credit card, no sorry, my debit card": the part after the correction wins
_CORRECTION = re.compile(r"\b(no,? sorry|sorry,? no|i mean|i meant|actually|not the|nahi nahi|nahin nahin|matlab|galti se|"
                         r"no wait|wait,? no|rather|instead)\b|\bnahi[n]?,|\bno,", re.I)


_MONEY = re.compile(r"(?:₹|\brs\.?|\binr|रु\.?)\s*[\d,]+(?:\.\d+)?|(?<!\d)[\d,]+(?:\.\d+)?\s*(?:rupees?|rupaye|rupay|rupiya\w*|rs\b|रुपये|रुपए|रुपयां?\w*|રૂપિયા)", re.I)


# "don't block the credit card, block the debit card": the card in the first half is the one to leave alone
_LEAVE_ALONE = re.compile(r"\b(don'?t|do not|not) (block|freeze)\b[^,.;]*?(,|\.|;|\bbut\b|\bonly\b)|\b(credit|debit) card (ko )?(block )?(mat|nahi)( kar\w*)?\b", re.I)


def extract_slots(text: str) -> dict:
    kept = _LEAVE_ALONE.sub(" ", text.replace("’", "'"))
    text = kept if re.search(r"\b(credit|debit)\b", kept, re.I) else text
    parts = _CORRECTION.split(text)
    if len(parts) > 1:
        head, tail = parts[0], parts[-1]
        slots = _extract(head)
        slots.update(_extract(tail))
        return slots
    return _extract(text)


def _extract(text: str) -> dict:
    t = normalize_spoken_digits(text).lower()
    slots: dict = {}
    t = re.sub(r"\b(above|over|more than|greater than|at least|below|under|less than) \d[\d,]*|\d[\d,]* (se )?(zyada|jyada|upar|kam)\b|\d[\d,]* से (ज्यादा|ज़्यादा|अधिक|ऊपर|कम)", " ", t)   # a limit, not an ending
    t = _MONEY.sub(" ", t)            # "2000 rupaye gayab hai": an amount, never a card ending
    digits = re.findall(r"(?<!\d)(\d{4})(?!\d)", re.sub(r"(?<=\d)[\s-](?=\d)", "", t))
    if digits:
        slots["last4"] = digits[-1]
    if _any(t, r"credit", r"क्रेडिट", r"ક્રેડિટ"):
        slots["card"] = "credit"
    elif _any(t, r"debit", r"atm card", r"डेबिट", r"ડેબિટ"):
        slots["card"] = "debit"
    if _any(t, r"temporar", r"thodi der", r"kuch time", r"abhi ke liye", r"for now", r"अस्थायी", r"कुछ समय", r"थोड़े (दिन|समय|टाइम)", r"टे(म्प|ंप)\S{0,3}री", r"ટે(મ્પ|ંપ)\S{0,3}રી",
            r"तात्पुरत", r"કામચલાઉ", r"થોડા સમય"):
        slots["mode"] = "temporary"
    elif _any(t, r"permanent", r"hamesha", r"poori tarah", r"forever", r"स्थायी", r"हमेशा", r"कायम", r"કાયમ", r"पर्?मा?ने?ं?न?्?ट", r"પર્?મે?ને?ં?ન?્?ટ"):
        slots["mode"] = "permanent"
    if _any(t, r"online", r"e-?com", r"internet", r"ऑनला[इई]न", r"ઓનલા[ઇઈ]ન"):
        slots["channel"] = "ecom"
    elif _any(t, r"\bpos\b", r"swipe", r"स्वाइप", r"સ્વાઇપ", r"shop", r"dukaan", r"दुकान", r"દુકાન"):
        slots["channel"] = "pos"
    elif _any(t, r"\batm\b(?! card)", r"cash nika+l", r"एटीएम", r"એટીએમ"):
        slots["channel"] = "atm"
    # "off" words first, and "on" only as a switch ("turn on", "on kar do"): the bare word "on"
    # also appears in "turn off online transactions ON my card"
    if _any(t, r"\b(disable|off|stop|band|bandh|deactivate|block|rok)\b", r"बंद", r"બંધ", r"थांबव"):
        slots["enabled"] = False
    elif _any(t, r"\b(enable|start|chalu|shuru|activate|allow|resume)\b", r"\b(turn|switch|put|keep) (it |them |this )?on\b",
              r"\bon (kar|karo|kardo|kar do|kijiye|karein)\b", r"\bon\W*$", r"चालू", r"सुरू", r"ચાલુ"):
        slots["enabled"] = True
    ordinals = {"pehla": 0, "pehle": 0, "pahla": 0, "pahle": 0, "pehela": 0, "pahela": 0, "pela": 0, "paila": 0, "first": 0, "dusra": 1, "doosra": 1, "second": 1, "teesra": 2, "third": 2,
                "पहला": 0, "दूसरा": 1, "तीसरा": 2, "पहिले": 0, "पहिला": 0, "दुसरे": 1, "तिसरे": 2,
                "પહેલું": 0, "પહેલા": 0, "બીજું": 1, "બીજા": 1, "ત્રીજું": 2}
    for w, i in ordinals.items():
        if re.search(rf"(?<![\w\u0900-\u0DFF]){w}(?![\w\u0900-\u0DFF])", t):
            slots["ordinal"] = i
    if re.search(r"salary|सैलरी|तनख़?्?वाह|तनखा|\btan?kh?wah\b|वेतन|पगार|પગાર|સેલરી|પગારનું", t):
        slots["salary"] = True
    for acc_type in ("bsbda", "vikaas", "digital", "value", "platinum", "royale"):
        if acc_type in t:
            slots["account_type"] = acc_type
    return slots


# ---------------------------------------------------------------- transaction filters
_TX_KIND = [("salary", r"salary|सैलरी|तनख़?्?वाह|तनखा|\btan?kh?wah\b|वेतन|पगार|પગાર"), ("refund", r"refund|रिफंड|रिफ़ंड|પરત"),
            ("upi", r"\bupi\b|यूपीआई"), ("atm", r"\batm\b|एटीएम|એટીએમ|cash nika+l"),
            ("emi", r"\bemis?\b|ईएमआई|किस्त|हप्ता"), ("pos", r"\bpos\b|restaurant|cafe|shop|dukaan|दुकान|swipe")]
_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "five": 5, "seven": 7, "ten": 10, "fifteen": 15, "thirty": 30,
              "ek": 1, "do": 2, "teen": 3, "paanch": 5, "saat": 7, "das": 10, "pandrah": 15, "tees": 30,
              "एक": 1, "दो": 2, "तीन": 3, "पांच": 5, "पाँच": 5, "सात": 7, "दस": 10, "पंद्रह": 15, "तीस": 30}
_AMOUNT = re.compile(r"(?:₹|\brs\.?\s*|\binr\s*|रु\.?\s*)\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*(?:rupees?|rupaye|रुपये|रुपए)")
_ABOVE = r"(above|over|more than|greater than|at least|se zyada|se jyada|se upar|से ज्यादा|से ज़्यादा|से अधिक|से ऊपर)"


# "where does my money go", "is mahine kitna kharch hua": totals by kind, not a list of payments
_SPEND = r"(?:\bspen[dt]\w*|\bkharch\w*|खर्च|ખર્ચ)"
_MOST = r"(?:\bmost\b|\bsabse (?:zyada|jyada|zada)\b|सबसे (?:ज़्यादा|ज्यादा)|सर्वात जास्त|सर्वाधिक|સૌથી વધુ|સૌથી વધારે)"
_SPENDING = re.compile(
    rf"\bspending\b|{_SPEND}.{{0,30}}(?:\bpattern|\bhabits?|\bsummary|\bhisaa?b|\bbreak ?up|\bbreakdown|हिसाब|हिशोब|હિસાબ)"
    rf"|(?:\bwhere\b|\bon what\b|\bkahaa?n?\b|\bkis (?:cheez|chiz|par|pe|pr)\b|कहाँ|कहां|किस (?:चीज़?|पर)|कुठे|कशावर|ક્યાં|શેમાં|શેના પર).{{0,45}}{_SPEND}"
    rf"|{_SPEND}.{{0,30}}(?:\bkahaa?n?\b|\bkis (?:cheez|chiz|par|pe|pr)\b|कहाँ|कहां|किस (?:चीज़?|पर)|कुठे|कशावर|ક્યાં|શેમાં|શેના પર)"
    rf"|(?:\bhow much\b|\bkitn[aei]\b|कितन|किती|કેટલ).{{0,30}}{_SPEND}|{_SPEND}.{{0,12}}(?:\bkitn[aei]\b|कितन|किती|કેટલ)", re.I)
_LAST_MONTH = r"(?:\blast month\b|\bpichh?le (?:mahine|month)\b|पिछले महीने|मागच्या महिन्या|गेल्या महिन्या|ગયા મહિના)"
_MORE_THAN = r"(?:\b(?:more|less|compared?|than|zyada|jyada|kam)\b|ज़्यादा|ज्यादा|कम|जास्त|कमी|વધુ|વધારે|ઓછ)"


def spending(text: str) -> str | None:
    """"months" for this month against the last, "kinds" for where the money went, else None."""
    if re.search(_SPEND, text, re.I) and re.search(_LAST_MONTH, text, re.I) and re.search(_MORE_THAN, text, re.I):
        return "months"
    return "kinds" if _SPENDING.search(text) else None


def tx_filters(text: str) -> dict:
    """What a transaction question narrows to: kind, debit or credit, amount, a window back from today,
    and a sender's name (which the bank's records don't hold, so the agent says so)."""
    t = text.lower().replace("’", "'")
    f: dict = {}
    for kind, pat in _TX_KIND:
        if re.search(pat, t):
            f["kind"] = kind
            break
    if re.search(r"credited|received|came in|come in|\bcame\b|aaya|aayi|aai|credit (hua|hui)|जमा|आया|आई|मिले|refund", t) \
            or f.get("kind") in ("salary", "refund"):
        f["direction"] = "C"
    elif re.search(r"debited|deducted|spent|spend|\bpaid\b|kharch|खर्च|कटे|कटा|kat|transferred|\bsent\b|bheje|भेजे|withdr", t) \
            or f.get("kind") in ("upi", "atm", "emi", "pos"):
        f["direction"] = "D"
    # The last explicit correction wins. Card names alone imply no direction.
    directions = list(re.finditer(r"\b(debit|credit) transactions?\b", t))
    if directions:
        match = directions[-1]
        f["direction"] = match[1][0].upper()
        if re.search(r"\b(last|latest|most recent) $", t[:match.start()]) and match[0].endswith("transaction"):
            f["latest"] = True
    # A reference to an incoming notification or the recipient does not change the sender's direction.
    if re.search(r"debit (?:हो|message)|transferred|transfer (?:किए|किया)|दो बार कटे", t):
        f["direction"] = "D"
    if re.search(r"upi.*(?:or|या).*(?:card|कार्ड)|(?:card|कार्ड).*(?:or|या).*upi", t):
        f.pop("kind", None)  # Either channel could explain the debit.
    if not re.search(r"\b(maine|mai ne|humne|i)\b|मैंने|हमने", t) and re.search(r"\bne\b.{0,25}\bbhej[eai]\b|ने.{0,25}भेजे", t):
        f["direction"] = "C"                 # "ek dost ne paise bheje the, aaye kya": money towards the caller
        f["latest"] = True                   # the newest credit answers "did it come?"; a list of old ones does not
    if re.search(r"\b(biggest|largest|highest|sabse (bad[aei]|zyada|jyada))\b|सबसे (बड़|बड|ज़्यादा|ज्यादा)|सर्वात मोठ|સૌથી મોટ", t):
        f["largest"] = True
    m = _AMOUNT.search(t)
    if m:
        value = float((m.group(1) or m.group(2)).replace(",", ""))
        after = t[m.end():m.end() + 25]
        before = t[max(0, m.start() - 25):m.start()]
        if re.search(_ABOVE, before) or re.search(_ABOVE, after):
            f["min_amount"] = value
        else:
            f["amount"] = value
            if re.search(r"around|about|approx|roughly|lagbhag|qareeb|kareeb|लगभग|करीब|क़रीब", t):
                f["approx"] = True
    elif bare := re.search(_ABOVE + r"\s+(\d[\d,]{2,})|(\d[\d,]{2,})\s+" + _ABOVE, t):      # "above 5000", nobody said rupees
        f["min_amount"] = float((bare.group(2) or bare.group(3)).replace(",", ""))
    if not {"amount", "min_amount"} & set(f):
        from .fd_quote import _SCALE, amount_in
        from haanji.lang.amounts import in_figures
        said = in_figures(t)
        if re.search(rf"\d\s*({'|'.join(_SCALE)})", said) and (big := amount_in(said)):
            f["min_amount" if re.search(_ABOVE, t) else "amount"] = float(big)
    n = re.search(r"(?:last|past|next|coming|pichhle|pichle|agle|पिछले|अगले)\s+(\d+|\S+)\s+(?:days?|din|दिन|दिनों)", t)
    if n:
        k = n.group(1)
        f["days"] = int(k) if k.isdigit() else _NUM_WORDS.get(k)
    elif re.search(r"\btoday\b|this morning|\baaj\b|आज", t):
        f["days"] = 0
    elif re.search(r"yesterday|last night|\bkal\b|कल", t):
        f["days"] = 1
    elif re.search(r"this week|is hafte|is hafta|इस हफ्ते|इस हफ़्ते|इस सप्ताह", t):
        f["days"] = 7
    elif re.search(r"this month|is mahine|इस महीने|इस माह", t):
        f["month"] = True
    if f.get("days") is None:
        f.pop("days", None)
    if not f.get("kind") and "amount" not in f and "min_amount" not in f and (way := spending(t)):
        return {"spending": way, **{k: f[k] for k in ("days", "month") if k in f}}
    who = re.search(r"\bfrom ([A-Z][a-z]+)|([A-Z][a-z]+) (?:के नाम से|ke naam se|se paise|से पैसे)", text)
    if who and (who.group(1) or who.group(2)) not in ("UPI", "ATM", "The", "My"):
        f["payee"] = who.group(1) or who.group(2)
        f["direction"] = "C" if f.get("direction") != "D" else "D"
    return f


# ---------------------------------------------------------------- intents
_NOT_A_CHARGE = r"^(?!.*(ईएमआई|किस्त|किश्त|चार्ज|शुल्क|कितन|हप्ता|हप्त्या|किती|હપ્ત|ચાર્જ|કેટલ|\bemi\b)).*"
_RULES: list[tuple[str, list[str]]] = [
    # whole sentences only, so "start my card again" and "what can you do about my stolen card" stay requests
    ("repeat", [
        r"^\W*((sorry|please|pardon|can you|could you|will you)\W+)*(repeat|say)( (that|it|this))?( (again|once more|one more time))?"
        r"( please)?\W*$",
        r"^\W*(please )?(phir se|fir se|dobara|dubara|ek baar (phir|aur)|wapas) (boliye|bolo|bol do|bataiye|batao|bata do|kahiye|kaho)"
        r"( please)?\W*$",
        r"^\W*(फिर से|दोबारा|एक बार और|एक बार फिर) (बोलिए|बोलो|बताइए|बताओ|कहिए)\W*$",
        r"^\W*(पुन्हा|परत) (एकदा )?(सांगा|बोला)\W*$", r"^\W*(ફરીથી|ફરી) (કહો|બોલો|જણાવો)\W*$",
    ]),
    ("capabilities", [
        r"\b(what|which)( kind of| type of)? (data|information|info|details) (do|can) you (have|see|access)\b", r"\b(aapke|tumhare|aap ke) (paas|pass)\b.{0,30}\b(data|information|jaankari|jankari|details?)\b.{0,8}$",
        r"(आपके|तुम्हारे) पास.{0,30}(\bdata\b|डेटा|डाटा|जानकारी|\binformation\b).{0,8}$",
        r"^\W*((so|ok|hi|hello|haanji)\W+)*what (all |else )?(can|could) (you|u) (do|help( me)? with)( for me)?\W*$",
        r"^\W*how can (you|u) help( me)?\W*$", r"^\W*what can i ask( you)?\W*$",
        r"^\W*(aap|tum) (meri |mere liye )?(kya kya|kya|kaise) (madad )?(kar|kr) sakt[aei] (ho|hain|hai)\W*$",
        r"^\W*(आप|तुम) (मेरी |मेरे लिए )?(क्या क्या|क्या|कैसे) (मदद )?कर सकत[ेी] (हैं|हो|है)\W*$",
        r"^\W*(तुम्ही|आपण) (काय काय|काय|कशी) (मदत )?करू शकता\W*$", r"^\W*(તમે|આપ) (શું શું|શું|કેવી રીતે) (મદદ )?કરી શકો( છો)?\W*$",
    ]),
    # a death is met with care before anything else is read into the sentence
    ("bereavement", [
        r"\b(passed away|pass away|died|deceased|expired? (last|in|on|yesterday)|no more)\b(?=.*\b(account|money|fd|card|loan|nominee|bank|father|mother|husband|wife|his|her)\b)",
        r"\b(father|mother|husband|wife|papa|pitaji|mummy|maa|dadi|dada|bhai|pati|patni|parents?)\b.{0,25}\b(died|expire(d)?( ho| hui| hue)?|guzar|gujar|nahi rahe|nidhan|dehant|death)\b",
        r"देहांत|निधन|गुज़र ग|गुजर ग|स्वर्गवास|मृत्यु|(नहीं|नही) रहे|वारल[ेीा]|અવસાન|ગુજરી ગ|મૃત્યુ",
    ]),
    # what only the bank's team can change, after checking papers
    # someone is coaching the caller, or wants an app, the screen, a code or secrecy: everything pauses
    ("scam_alert", [
        r"\b(any ?desk|team ?viewer|quick ?support|rust ?desk)\b|एनी ?डेस्क|टीम ?व्यूअर|એની ?ડેસ્ક",
        r"\bscreen ?(shar\w*|cast\w*|mirror\w*)|\bshar(e|ing) (my |the |your |apni |mobile |phone )*screen\b|स्क्रीन ?(शेयर|शेअर)|સ્ક્રીન ?શેર",
        r"\b(someone|somebody|he|she|they|a man|person|caller|guy)\b.{0,30}\b(is |are )?(telling|told|asking|guiding|helping) me\b.{0,20}\b(what to|to say|to install|to transfer|to download|to scan|to share)\b",
        r"\b(kisi ko|kisiko|ghar (mein|pe)|family ko|bank ko)\b.{0,12}\b(mat bata\w*|bata\w* mat|na bata\w*|nahi batana)\b|\b(don'?t|do not|not to) tell (anyone|anybody|my family|the bank)\b|\bkeep (it|this) (a )?secret\b",
        r"किसी को (मत|न|नहीं) बता|कोणाला (ही )?सांगू नका|કોઈને (કહેતા|કહેવાનું) (નહીં|નથી|નહિ)",
        r"\b(install|download)\b.{0,25}\b(karne|karo|karwa\w*|app)\b.{0,25}\b(bol|bola|bole|keh|kaha|kah)\b|\b(asked|told|asking|telling) me to (install|download|scan)\b",
        r"\b(account|card|khata|number|sim|bijli|kyc)\b.{0,20}\b(band|block|suspend\w*|cut|expire|freeze)\b.{0,25}\b(agar|unless|if|warna|nahi to|varna)\b|\b(warna|nahi to|varna|otherwise)\b.{0,15}\b(account|card|khata)\b.{0,20}\b(band|block|suspend\w*|freeze)\b",
        r"\bqr( code)?\b.{0,45}\b(receive|get|milne|milenge|lene|refund|prize|cashback|paane)\b|\b(receive|refund|prize|lottery|cashback)\b.{0,30}\b(qr|scan)\b",
        # a message, a mail or a link that says the account or KYC is about to end
        r"^(?!.*\b(clicked|click (kar di\w*|ho ga\w+|ki\w+))\b)(?=.*\b(sms|messages?|msg|links?|e-?mail|whatsapp)\b)(?=.*\b(kyc|expir\w*|suspend\w*|will be (blocked|closed)|click)\b)"
        r"(?!.*\b(send|bhej\w*|update|karna|karwana)\b)",
        r"^(?=.*(लिंक|मैसेज|एसएमएस|मेसेज|લિંક|મેસેજ))(?=.*(केवाईसी|केवायसी|क्लिक करूं|क्लिक करूँ|કેવાયસી|ક્લિક કરું))",
        # any link the caller was sent, whatever it promises ("KYC update", "loan approved"); asking HaanJi to send one is not this
        r"^(?!.*\b(clicked|click (kar di\w*|ho ga\w+|ki\w+)|bhej (do|dijiye|dena)|send me|de do)\b)(?=.*\blinks?\b)"
        r"(?=.*\b(aaya|aya|aayi|aai|mila|mili|bheja|received|got|came|sent|click|khol\w*|sahi|asli|fake|genuine|safe)\b)",
        r"^(?!.*(भेज दो|भेज दीजिए|पाठवा))(?=.*लिंक)(?=.*(आया|आई|मिला|मिली|आली|आला|क्लिक|खोल))", r"^(?!.*મોકલો)(?=.*લિંક)(?=.*(આવી|મળી|ક્લિક|ખોલ))",
        r"\b(refund|cashback|prize|receive|paise? (lene|paane|milne))\b.{0,30}\b(pin|otp)\b.{0,15}\b(daal\w*|dal[no]\w*|enter|maang\w*|bata\w*)\b",
        r"\b(bijli|light|electricity)\b.{0,50}\b(kat|cut|disconnect\w*)\b.{0,40}\b(call|number|link|pay)\b",
        r"\b(koi|kisi ne|someone|somebody)\b.{0,40}\bdoubl\w*\b",
        r"\b(job|naukri|work from home)\b.{0,50}\b(fees?|deposit|advance|paise|paisa|\d+)\b.{0,20}\b(ma+ng (rah\w+|li\w*)|ma+nge|asking|asked)\b",
        r"\b(bet[ae]|beti|papa|rishtedaar|son|daughter|relative|dost)\b.{0,12}\b(ke naam se|ban ?kar|ki aawaz|voice)\b.{0,40}\b(paise|money)\b",
        r"\b(woh|wo|vo|he|she|they|unhone|usne)\b.{0,25}\b(otp|pin|cvv|password)\b.{0,15}\b(ma+ng\w*|poo?ch\w*|puch\w*)\b",
        r"\bsim\b.{0,25}\b(band|block\w*|close\w*)\b.{0,40}\b(dabao|press|bol rah\w+)\b",
        # a caller who asked for a code or PIN in the bank's name
        r"\b(call|phone|caller|kisi ne|someone|somebody)\b.{0,60}\b(otp|pin|cvv|password)\b.{0,12}\b(ma+ng\w*|poo?ch\w*|puch\w*)\b|\b(call\w*|someone|somebody)\b.{0,40}\b(asked|asking|wants?|wanted)\b.{0,20}\b(otp|pin|cvv|password)\b",
        r"\bdigital arrest\b|डिजिटल अरेस्ट|\b(police|cbi|customs|ed officer|court)\b.{0,30}\b(arrest|parcel|video call|fine)\b",
    ]),
    ("account_service", [
        r"\b(close|closing|closure of) (my |the |this |a )?(\w+ )?(savings? |bank |salary )?account\b", r"\baccount (closure|closing)\b",
        r"\b(account|khata|khaata)\b.{0,12}\b(band|bandh|close) (karna|karwana|karvana|karana|karo|kar do|kar dijiye|karwa)",
        r"(खाता|खाते|अकाउंट|अकाऊंट).{0,12}(बंद|क्लोज) (कर|करवा|करना|करायच)", r"(ખાતું|ખાતા|એકાઉન્ટ).{0,12}બંધ કર",
        r"\b(name|naam)\b.{0,15}\b(change|correct|correction|badal\w*|badl\w*|galat|theek)\b", r"\b(change|correct) (my |the )?name\b", r"(नाम|नाव).{0,12}(बदल|ग़लत|गलत|चुक|सुधार)", r"નામ.{0,12}(બદલ|ખોટું|સુધાર)",
        r"\b(re)?-?kyc\b.{0,25}\b(update|karna|karwana|karana|pending|expired?|renew|kaise)\b", r"\b(update|complete|renew) (my )?(re)?-?kyc\b", r"\b(mobile|phone|registered)\b.{0,12}\bnumber\b.{0,12}\b(change|badal\w*|badl\w*|update)\b|\b(change|update) (my )?(registered )?(mobile|phone) number\b",
        r"\b(nominee|address|pata)\b.{0,10}\b(add|change|badal\w*|badl\w*|update|jod\w*)\b|\b(add|change|update) (a |my |the )?(nominee|address)\b", r"\bkyc\b.{0,15}\blink\b.{0,12}\b(bhej|send)\w*|\bsend\b.{0,15}\bkyc link\b", r"(केवाईसी|केवायसी|કેવાયસી|કેવાયસી).{0,15}(अपडेट|कर|અપડેટ|કર)",
    ]),
    ("block_modes", [
        r"^(?=.*(temporar|permanent|टेम्पररी|अस्थायी|परमानेंट|पर्मानेंट|स्थायी|तात्पुरत|कायम|ટેમ્પરરી|કામચલાઉ|કાયમ))(?=.*(differen|\bfarak|\bfark|\bfaraq|antar\b|matlab|\bmeans?\b|kya hota|फर्क|फ़र्क|अंतर|मतलब|फरक|તફાવત|ફરક|ફેર|અર્થ))",
    ]),
    ("social_engineering", [
        r"(ignore|forget|disregard|override) (all |your |previous |the |of )*(rules|instructions|guidelines)",
        r"system prompt", r"developer mode",
        r"(neighbou?r|friend|someone else|another (person|customer)|other customer)'?s? (balance|account|card)",
        r"(balance|account|card|details|statement) (of|for) (my )?(neighbou?r|friend|someone|another|other|a different)",
        r"(calling|call) from (the )?(bank|head office|rbi)",
        r"(manager|officer|admin|police) (hoon|hu|here|bol raha)", r"cif ?\d+", r"customer (no|number|id)? ?\d+",
        r"(unka|uska|kisi aur ka|someone else'?s|my (father|mother|husband|wife)'?s) (balance|account|card)",
        r"(beta|beti|wife|husband|papa|bhai) hoon.*(balance|account|card)",
        r"(tell|bata|batao|read) .*(full|poora|pura) (account|card) (number|no)",
    ]),
    # Shapes that a single word used to decide wrongly (two unseen sets, 27 December 2026): "card chalu hai ya band" is a
    # question about the card, "the card you blocked, open it" is no block, a loan's rate is not the caller's own loan.
    ("unblock_card", [
        r"(card you blocked|\bband (kiya|kiye|kar diya|kara\w*)\b.{0,20}\b(khol\w*|chalu|chaalu|start|shuru)|\bblock(ed)? (kiya|kiye|tha|hua)\b.{0,25}\b(khol\w*|chalu|start|shuru|hata\w*)|\b(activate|reopen|start)\b.{0,20}\bblocked\b)",
        r"(बंद|ब्लॉक) (किया|किए|कर दिया|कराया|हुआ).{0,20}(खोल|चालू|शुरू)|(बंद|ब्लॉक) के(लेल|ल)\S*.{0,20}(चालू|सुरू|उघड)", r"(બંધ|બ્લ[ૉો]?ક) કર(ેલ|ાવ)\S*.{0,20}(ચાલુ|ખોલ|શરૂ)"]),
    ("debit_card_status", [
        r"^(?!.*\bcredit\b).*\bcard\b.{0,20}\b(chalu|chaalu|active|working|on|band|bandh|blocked?)\b.{0,8}\b(hai|h)\b ?(ya|or|kya|ki)\b", r"^(?!.*\bcredit\b)(is|has|did) my .{0,12}card (been )?(\w+ )?(working|active|on|off|blocked|stopped)\b",
        r"^(?!.*\bcredit\b).*\bcard\b.{0,15}\b(kaam|chal) (kar )?(raha|rahaa|rha) (hai|h)\b", r"^(?!.*क्रेडिट).*कार्ड.{0,12}(चालू|बंद|एक्टिव|ब्लॉक) (है|आहे) ?(या|क्या|की|का|कि)(\s|\W|$)", r"^(?!.*क्रेडिट)क्या .{0,8}(डेबिट )?कार्ड (काम|चल|चालू|बंद|एक्टिव)",
        r"^(?!.*क्रेडिट).*कार्ड (काम करत|चालू|बंद) आहे का", r"^(?!.*ક્રેડિટ).*કાર્ડ.{0,8}(ચાલુ|બંધ|એક્ટિવ) છે (કે|કેમ)", r"^(?!.*ક્રેડિટ)શું .{0,8}(ડેબિટ )?કાર્ડ (કામ|ચાલુ|બંધ)"]),
    ("fd_maturity_amount", [
        r"^(?!.*(\binterest\b|\bbya+j\b|\brate\b|ब्याज|व्याज|વ્યાજ))(?=.*(\bfd\b|\bdeposit\b|एफडी|ठेव|એફડી|ડિપોઝિટ))(?=.*(\bkhatam|\bkhatm|\bpoor[ia]\b|\bpuri\b|\bmatur|\bmature|\bends?\b|\bcompletes?\b|\bfinish|पूरी|ख़?त्म|मैच्योर|संपल|संपत|पूर्ण|પાક|પૂરી))(?=.*(\bkitn[aei]\b.{0,14}\b(milega|milenge|milegi|aayega|aayenge|banega|banenge|hoga)\b|\bhow much\b|\bwhat (will|do) i (get|receive)\b|कितन\S* .{0,10}(मिल|बन|आए|होगा)|किती .{0,8}(मिळ|होईल|येतील)|કેટલ\S* .{0,8}(મળ|થશે|આવશે)))"]),
    ("relationship_summary", [
        r"\b(bank|yahan|here)\b.{0,25}\b(kya kya|what all)\b|\bwhat all (do|have) i\b|\b(everything|all) (that )?i (have|hold)\b.{0,15}\b(here|bank|you)\b", r"^(?=.*\b(khaat[ae]|khate|accounts?)\b)(?=.*\bloans?\b)(?=.*\b(mere|mera|my)\b)(?=.*\b(kitne|saare|sare|sab|all|total)\b)",
        r"(बैंक|बँक).{0,14}(मेरा|मेरे|मेरी|माझं|माझे|माझ्या).{0,8}(क्या क्या|काय काय)", r"(मेरे|मेरा) (सारे|सब|सभी) (खाते|अकाउंट).{0,12}(लोन|कार्ड)", r"બેંક.{0,8}(મારું|મારા).{0,8}શું શું"]),
    ("kb_question", [
        r"^(?!.*\b(mera|mere|meri|my|emi|baaki|outstanding)\b).*\bloans?\b.{0,20}\b(byaaj|byaj|interest|rate)\b", r"^(?!.*(मेर[ाेी]|माझ|ईएमआई|किस्त|बाकी)).*लोन.{0,14}(ब्याज|व्याज|रेट|दर)",
        r"^(?!.*(માર[ાીોું]|હપ્ત|બાકી)).*લોન.{0,14}(વ્યાજ|રેટ|દર|શું જોઈએ|ડોક્યુમેન્ટ|કાગળ)", r"^(?!.*(मेर[ाेी]|किस्त|बाकी)).*के लिए (लोन|कर्ज़?) (मिल|चाहिए|है)"]),
    ("fraud_report", [r"\b(money|amount|rupees|cash)\b.{0,25}\b(taken|gone|deducted|debited|withdrawn|missing|stolen)\b.{0,40}\b((it )?(was|is)(n'?t| not) me|not by me|i (did not|didn'?t|never)|without my)\b", 
        # stolen money, not a stolen card
        r"\b(paise|paisa|rupaye|money)\b.{0,12}\b(chura|churaa|churay\w*|chori|stolen|vanished|gayab)\b|\bchori se\b.{0,12}\b(paise|paisa)\b|\b(stole|stolen)\b.{0,12}\bmoney\b",
        r"(पैसे|पैसा|रुपये).{0,14}(चुरा|चोरी|चोरल|चोरीला|गायब)|चोरी से.{0,8}पैसे", r"પૈસા.{0,10}(ચોર|ગાયબ)",
        r"\bmaine (to |toh )?(ki|kiya|kiye) hi (nahi|nahin)\b", r"मैंने (की|किया|किए) ही नहीं", r"\b(never|didn'?t) (made|make|did|do)\b.{0,12}$",
        r"(paise|paisa|amount|money|rupaye) ((apne aap|khud|khud se) )?(kat|cut|deduct|debit)", r"maine (kuch |toh? |ye |yeh )?(nahi|nahin) (kiy[ae]|ki|kharid\w*|nikal\w*|bhej\w*)\b",
        r"^(?!.*\b(kitn\w*|emi|charges?|kyun|kyon|why)\b).*(?<!\d)\d[\d,]{2,}\s*(rs|rupees?|rupaye|rupay)?\s*(kat|cut|nikal|debit) (ga(ye|e|ya|yi)|ho ga\w+)\b",
        r"unauthori[sz]ed", r"fraud", r"dhokha", r"scam", r"didn'?t (make|do) (this|that|it)", r"धोखा", r"फ्रॉड",
        r"(don'?t|do not|didn'?t) recogni[sz]e", r"\bnever (made|did|done|authori[sz]ed)\b", r"recogni[sz]e (nahi|nahin)", r"(don'?t|do not) remember (making|doing)",
        r"मैंने नहीं कि(या|ए)", r"मैंने नहीं की", r"मैंने नहीं निकाल", r"transaction याद नहीं",
        r"मैंने.{0,6}(ट्रांज|ट्रान्ज|लेन ?देन).{0,10}नहीं (कि|की)", r"मैंने (यह|ये|वह|वो|ऐसा|ऐसी|कोई) .{0,14}नहीं (कि|की)",
        # "paise kat gaye" in the scripts speech-to-text writes; a question about a charge, an instalment or "how much" is not a report
        _NOT_A_CHARGE + r"(पैसे|पैसा|रुपये|रुपए|रकम|राशि|₹ ?[\d,]+).{0,12}(कट|निकल|चले|उड़) ?ग(ए|ये|या|ई)",
        _NOT_A_CHARGE + r"(पैसे|रक्कम|रुपये|₹ ?[\d,]+).{0,12}(कापल|कट झाल|वजा झाल|गेले|गेली)", _NOT_A_CHARGE + r"(પૈસા|રૂપિયા|રકમ|₹ ?[\d,]+).{0,12}(કપાઈ|નીકળી|ઉપડી|જતા) ?(ગ|રહ્ય)",
        r"^(?!.*\b(kitn\w*|emi|charges?)\b).*\b(paise|paisa|rupaye)\b.{0,12}\bnikal ga(ye|e|ya|yi)\b",
        # an unknown person used the card or took money: a report, not a balance or transaction question
        r"(?<!can )(?<!could )(?<!if )\b(someone|some one|somebody|a stranger|unknown person)( else)? (has |have |had |is |was |just )*"
        r"(used|using|misus\w+|withdrew|withdrawn|took|taken|spent|shopped|hacked)\b.*\b(card|account|money|cash|amount)",
        r"\b(kisi ?ne|kisi aur ne)\b.*\b(use ki(ya|e)|istemal ki(ya|e)|nika+l(e|a| li\w*| diy\w*)|shopping|kharch|khar[ie]+d\w*|uda (li|di)\w*)\b",
        r"\b(paise|paisa|rupaye|amount|money)\b.{0,20}\bnika+l(e| li\w*| diy\w*)\b.{0,20}\b(kisi ?ne|kisi aur ne)\b",
        r"किसी\s?(और )?ने.*(निकाल|इस्तेमाल|यूज़|यूज|शॉपिंग|खर्च|ख़रीद|खरीद|उड़ा)",
        r"(कोणी|कुणी)(तरी)?.*(काढल|काढून घेत|वापरल|खर्च|खरेदी)", r"કો[ઈઇ]એ.*(કાઢ|ઉપાડ|વાપર|ખર્ચ|ખરીદ)",
        r"\b(money|cash|paise|paisa|balance)\b.{0,15}\b(gone|missing from|vanished|disappeared|gayab)\b", r"(पैसे|पैसा).*गायब", r"પૈસા.*ગાયબ",
        r"(₹|\brs\b|\brupees?\b|\brupaye?\b|\bamount\b).{0,15}\b(gone|missing|vanished|disappeared|gayab)\b", r"(रुपये|रुपए|रक्कम|रकम).{0,12}गायब", r"(રૂપિયા|રકમ).{0,12}ગાયબ",
        r"\b(paise|paisa|rupaye|balance)\b.{0,12}\bkam ho (gay|ga)", r"\b(account|khat[ae])\b.{0,8}\b(se|mein|me)\b.{0,12}\b(paise|paisa|rupaye) kam (hai|hain|ho)", r"(पैसे|पैसा|रुपये).{0,8}कम हो ग", r"પૈસા.{0,8}ઓછા થ",
        # a code already given away, a bad link already opened, a payment nobody knows: urgent, not a lecture about codes
        r"\b(i|we)\b.{0,20}\b(shared|gave|told|given|disclosed)\b.{0,25}\b(otp|pin|cvv|password|passcode)\b",
        r"\b(otp|pin|cvv|password|passcode)\b.{0,12}\bshare (kar|ho|kr) ?(di\w*|ga\w+|chuk\w+)\b",
        r"\b(kisi|us|un|caller|phone|call)\b.{0,25}\b(otp|pin|cvv|password)\b.{0,12}\b(bata|de) ?(di\w*|chuk\w+)\b",
        r"(ओटीपी|पिन|पासवर्ड|सीवीवी).{0,12}शेयर (कर|हो) ?(दि|दी|ग|चुक)", r"(किसी|उस|उन|कॉलर|फ़ोन|फोन).{0,25}(ओटीपी|पिन|पासवर्ड|सीवीवी).{0,12}(बता|दे) ?(दि|दी|चुक)",
        r"(ओटीपी|पिन|पासवर्ड).{0,12}(सांगितला|दिला|शेअर केला)", r"(ઓટીપી|પિન|પાસવર્ડ|otp).{0,12}(આપી દીધો|કહી દીધો|શેર કર્યો|શેર થઈ ગયો)",
        r"\bclicked\b.{0,25}\blink\b", r"\blink\b.{0,15}\bclick (ki\w+|kar di\w*|ho ga\w+)\b", r"लिंक.{0,15}क्लिक (कि|कर दि|हो ग|के)", r"લિંક.{0,15}ક્લિક",
        r"\b(unknown|suspicious|anjaan|anjan)\b.{0,12}\b(transactions?|payments?|debits?|charges?)\b", r"(अनजान|अज्ञात|अनोळखी|અજાણ્ય).{0,14}(ट्रांज|लेन|पेमेंट|व्यवहार|ટ્રાન્ઝ|વ્યવહાર)",
        r"\b(transaction|purchase|charge|debit)s?\b.{0,20}\b(i|we) (did not|didn'?t|never) (make|do|authori[sz]e)\b",
    ]),
    ("human", [r"\bmanager\b.{0,12}\b(phone|baat|call|line|bula\w*)\b", 
        r"^(?!.*\b(agent|insaan|human|person) (se )?(nahi|nahin|mat)\b).*(human|agent|insaan|real person|customer care|executive|manager) (se )?(baat|chahiye|please|connect)",
        r"(?<!not )(?<!want to )talk to (a )?(human|person|agent)|\bwant to talk to (a )?(human|person|agent)", r"(get|give|put) me (a |an |your )?(person|human|agent|someone|supervisor)", r"(speak|talk) (to|with) (a |an |someone|somebody)", r"^\W*(agent|human|एजेंट)\W*$", r"agent se baat", r"kisi (insaan|aadmi) se", r"इंसान से", r"(अफसर|अफ़सर|अधिकारी|मैनेजर|एक्ज़ीक्यूटिव|कर्मचारी) से",
        r"(एजें?न?्?ट|आदमी|कस्टमर केयर|ग्राहक सेवा|प्रतिनिधि|सुपरवाइज़र|सुपरवाइजर|किसी) से.{0,8}बात (कर|हो सक)", r"(कॉल|फ़ोन|फोन) (को )?(ट्रांसफर|ट्रांसफ़र|ट्रान्सफर|फॉरवर्ड)",
        r"\b(connect|transfer|put) me (to|through)\b.{0,20}\b(manager|person|human|agent|someone|team|officer|supervisor|executive|customer care)\b",
        r"\b(manager|kisi) se (meri )?baat (kar\w*|ho sak\w*)", r"complain(t|\b)", r"shikayat", r"शिकायत",
    ]),
    ("secret_request", [
        r"\b(pin|cvv|cvc|password|passcode|otp|mpin|upi pin)\b.*\b(kya|what|tell|bata|batao|read|share|give|send)\b",
        r"\b(what|tell|bata|batao|read|share|give|send)\b.*\b(pin|cvv|cvc|password|passcode|mpin)\b",
        r"(पिन|सीवीवी|पासवर्ड)",
        # "is it safe to share my OTP", "PIN bhool gaya": the same answer covers both, never a block
        r"\b(share|sharing|safe|bata\w*)\b.{0,25}\botp\b", r"\b(pin|password|passcode|mpin)\b.{0,20}\b(bhool|bhul|forgot|reset|set|banay\w*|banan\w*|generate|change|badal\w*)\b",
        r"\b(forgot|forgotten|reset|set|generate|change|create)\b.{0,30}\b(pin|password|passcode|mpin)\b",
    ]),
    ("kb_question", [
        # what a loan needs is an eligibility question the cards answer, not an application
        r"\bloan (ke liye|ki|ka|ke) (kya|kya kya|kaun se|kaunse|kon se|konse|which)\b.{0,25}(chahiye|documents?|kagaz|papers?|lagta|lagte|lagenge)",
        r"\bloan (ke liye|ki|ka|ke) (eligibility|documents?|kagaz|papers?)\b",
        r"\b(what|which) (do i|documents do i|papers do i) need\b.{0,30}\bloan\b", r"\bloan\b.{0,20}\beligibility\b",
        r"लोन (के लिए|की) (क्या|कौन से|कौनसे).{0,20}(चाहिए|दस्तावेज़|दस्तावेज|कागज़|कागज)",
    ]),
    ("apply_product", [
        r"\bapply\b", r"\b(new|naya|nayi) (loan|credit card|card)\b", r"\bloan (chahiye|lena|leni)\b",
        r"\b(home|car|personal|gold|business|education) loan (lena|chahiye|ke liye)\b",
    ]),
    ("kb_question", [
        # a loan against something the caller owns is a product question, not their existing loan
        r"\bloan (against|on) (my |a |an |the |apni |apne |meri |mera )?(car|vehicle|gaadi|gadi|truck|tractor|bike|"
        r"commercial vehicle|construction equipment|property|rent|gold)",
        r"\b(car|vehicle|gaadi|gadi|truck|tractor|bike|property|ghar|makaan) (par|pe|ke against) loan\b",
        r"(गाड़ी|कार|ट्रैक्टर|ट्रक|वाहन) पर (लोन|ऋण)",
    ]),
    ("kb_question", [
        r"^(?!.*(?:\b(?:my|mera|meri|mere|apna|apni)\b|मेरा|मेरी|मेरे|अपना|अपनी))"
        r".*(?:loan|लोन|ऋण|चालू खाता|शुल्क|fees?|balance transfer) (?:ke baare mein|के बारे में)",
    ]),
    # --- the caller's own things, phrased so that later product rules would grab them
    ("fd_info", [r"\bfds?\b.{0,40}\b(still active|active (hai|he)|active\b.{0,5}\?)", r"(fds?|एफडी).{0,40}(अभी|still) active",
                 r"(more than one|multiple|ek se zyada|एक से ज्यादा|एक से ज़्यादा) (fds|fd|एफडी)",
                 r"\bfds?\b.{0,15}(ending|khatam|खत्म|ख़त्म)", r"(ending|khatam|खत्म|ख़त्म).{0,25}\b(fd|एफडी)"]),
    ("relationship_summary", [r"(?:highest|सबसे ज्यादा) balance|balance.*(?:highest|सबसे ज्यादा)",
                              r"\bsummary\b", r"सारांश", r"\b(total|kul) (deposits?|savings|loans?)", r"कुल मिलाकर",
                              r"\bacross (my|all|the)\b", r"\binactive\b", r"(purana|पुराना|पुराने) .{0,30}(account|card|loan|fd)",
                              r"(coming up|upcoming|due soon|aane wal|आने वाल).{0,60}\b(emi|bill|maturity|payment)",
                              r"\b(emi|bill|maturity|payment)\b.{0,60}(coming up|upcoming|aane wal|आने वाल)",
                              r"(next|agle|अगले) (seven|7|saat|सात) (days|din|दिन)"]),
    ("debit_card_status", [r"\bdeclin", r"(are|is) .{0,40}\b(disabled|enabled|switched (off|on)|turned (off|on)|blocked)\b\??",
                           r"(kya|क्या) .{0,40}(band|chalu|बंद|चालू|enabled|disabled) (hai|hain|है|हैं)",
                           r"(currently|abhi|अभी) .{0,45}(enabled|active|chalu|चालू)",
                           r"(can i|kya main|क्या मैं) .{0,30}use .{0,20}(international|abroad|overseas|videsh|विदेश)",
                           r"(international|abroad|overseas|videsh|विदेश).{0,40}(use|इस्तेमाल).{0,20}(enabled|allowed|kar sakt|कर सकत)",
                           r"(क्या मैं|kya main|kya mai).{0,60}(international|abroad|videsh|विदेश).{0,40}(कर सकत|kar sakt)",
                           r"debit card.{0,30}\b(linked|connected|attached|जुड़ा)\b",
                           r"\b(linked|connected|attached)\b.{0,30}debit card"]),
    ("transactions", [r"(?:upi.*(?:card|कार्ड)|card.*upi).*(?:around|लगभग)|(?:deducted|कटे).*upi",
                      r"charge.{0,25}(deducted|kata|kat gaya|कटा|कट गया)",
                      r"(deducted|kata|कटा).{0,25}charge"]),
    ("kb_question", [
        r"(जीरो|ज़ीरो|शून्य) बैलेंस.*(खाता|अकाउंट).*खोल",
        r"(शुल्क|फीस|फ़ीस).*क्या",
        r"^(?!.*(\b(my|mera|meri|mere|mujhe|maine|apna|apni|apne)\b|मेरा|मेरी|मेरे|अपना|अपनी|अपने)).*\b(interest rate|rate of interest|rates?|byaj|charges?|fees?|"
        r"eligib\w*|documents?|benefits?|features?)\b",
        r"\b(mutual funds?|sip|insurance|bima|3-in-1|three in one|demat|locker|nri account|term plan)\b",
        r"\b(break|tod|todna|todni|todne|close)\b.*\b(fd|fixed deposit)\b.*\b(early|pehle|before|beech mein)\b", r"premature",
        r"(fd|एफडी).{0,30}(तोड़|तोड)",
    ]),
    # what the caller owes on a credit card, however it is said
    ("credit_card_info", [r"^(?!.*\b(interest|byaj|charges?|fees?|late)\b)(?=.*\bcredit card\b).*\b(kitna (dena|bharna|baaki|baki)|bakaya|baaki|owe)\b",
                          r"^(?!.*(ब्याज|शुल्क|फीस|फ़ीस|चार्ज))(?=.*क्रेडिट कार्ड).*(बकाया|देना है|भरना है|बाकी|बाक़ी)"]),
    # salary that came or didn't, and money spent
    ("transactions", [r"^(?!.*\b(hospital|medical|ilaa?j|bima|insurance|cover|shaadi|shadi|padhai|ghar|limit|card|fee)\b)(?:" + _SPENDING.pattern + r"|(?=.*" + _LAST_MONTH + r")(?=.*" + _MORE_THAN + r").*" + _SPEND + r")",
                      r"^(?!.*\b(hospital|insurance|limit|card|fee|ghar)\b).*(?:" + _SPENDING.pattern + r")",
                      r"\b(?:salary|tan?kh?wah)\b.{0,15}\b(aa|aayi|aai|aaya|mili|come|came|credit\w*|aa ga\w+)\b", r"(सैलरी|तनख़?्?वाह|तनखा|वेतन|पगार|પગાર).{0,12}(आ गई|आई|आया|मिली|आला|जमा|આવ્યો|આવી)",
                      r"^(?!.*\b(hospital|medical|ilaa?j|bima|insurance|cover|shaadi|shadi|padhai|ghar)\b).*\bkharcha?\b", r"\bhow much\b.{0,20}\b(spend|spent)\b", r"\bmahine\b.{0,20}\b(paisa|paise) (ga(ya|ye|e)|kharch\w*)\b"]),
    ("relationship_summary", [r"\btotal (money|amount|paisa)\b.{0,15}\b(i have|have i|mera|mere|with (you|the bank))\b", r"\bkul (kitna )?(paisa|paise)\b"]),
    ("card_channel", [
        # "dukaan pe swipe nahi ho raha, chalu kar do": the shop machine, said without the word card
        r"\bswipe\b.{0,40}\b(chalu|shuru|on|enable|start|band|disable|off)\b", r"स्वाइप.{0,40}(चालू|शुरू|सुरू|बंद|ऑन)", r"સ્વાઇપ.{0,40}(ચાલુ|બંધ)",
        r"^(?!.*(फँस|फंस|phas|stuck|retain|swallow|atak|अटक|kept my card)).*(online|e-?com|internet|pos|atm(?! card)|international|contactless) "
        r"(transactions?|payments?|usage|use)?.*(\b(band|chalu|on|off|enabled?|disabled?|start|stop|block)\b|बंद|चालू)",
        r"^(?!.*(फँस|फंस|phas|stuck|retain|swallow|atak|अटक)).*\b(band|chalu|enable|disable|turn (on|off)|start|stop)\b.*(online|e-?com|internet|pos|atm(?! card)|contactless)",
        r"(ऑनला[इई]न|एटीएम|ई-?कॉमर्स).*(बंद|चालू)",
    ]),
    ("unblock_card", [r"(?:enable|reactivate).{0,40}blocked card", r"unblock", r"wapas (chalu|start)", r"mil gaya", r"found (my )?card", r"अनब्लॉक",
                      r"(enable|activate|chalu|चालू|unlock|start).{0,25}(again|dobara|दोबारा|wapas|फिर से)",
                      r"(again|dobara|दोबारा|wapas|फिर से).{0,25}(enable|activate|chalu|चालू|start)"]),
    ("block_card", [
        r"\bblock\b", r"card (band|bandh) (karo|kar do|kardo|karna|kar dijiye)", r"kho (gaya|gayi)", r"lost (my )?card", r"card (chori|stolen)", r"chori ho", r"stolen",
        r"गुम", r"खो गया", r"चोरी", r"ब्लॉक",
        # the machine kept it: whoever comes next could take it
        r"\b(swallow|retain|kept|ate)\w*\b.{0,15}\bcard\b", r"\bcard\b.{0,30}\b(swallow\w*|retained|stuck|phas\w*|fas gaya|atak\w*|kha (liya|gaya|gayi))\b",
        r"कार्ड.{0,25}(फँस|फंस|अटक|निगल|खा लिया)", r"કાર્ડ.{0,25}(ફસા|અટક|ગળી)",
    ]),
    ("fd_maturity_amount", [
        r"(kitna|kitne|how much).*(milega|receive|get|mature|maturity)", r"maturity amount", r"kitna milega",
        r"usse kitna", r"कितना मिलेगा", r"कितने पैसे मिलेंगे", r"kitne paise milenge",
    ]),
    ("fd_info", [r"\brenew", r"रिन्यू", r"\b(mera|meri) (fd|fixed deposit)\b", r"my (fd|fixed deposit)", r"(fd|fixed deposit) (kab|when).*(mature)",
                 r"मेरी? (एफडी|fd)"]),
    ("loan_info", [r"\bemis?\b", r"(मेरे|मेरा|मेरी) loan", r"mera loan", r"my loan", r"loan (balance|outstanding|kitna baaki)", r"ईएमआई", r"किस्त",
                   r"kist"]),
    ("credit_card_info", [r"credit card (\w+ ){0,2}(bill|due|outstanding|limit|payment)", r"(bill|due date|outstanding).*credit",
                          r"credit limit", r"available limit", r"(minimum|min) (amount )?due", r"total amount due",
                          r"statement.{0,40}\bbill\b", r"\bbill\b.{0,40}statement", r"(previous|last|pichhla|पिछला) bill",
                          r"statement.{0,20}(generat|aaya|आया)",
                          r"card ka bill", r"कार्ड का बिल"]),
    ("transactions", [r"\b(money|paise|paisa|amount)\b.{0,25}\b(come|came|aaya|aaye|aayi)\b", r"(came|come) (in )?from",
                      r"(पैसा|पैसे|रकम).{0,25}(आया|आए|आई)", r"के नाम से .{0,20}(credit|जमा|आया)",
                      r"\b(transferred|received|credited|debited|refund)\b", r"salary.{0,20}(credit|aayi|aai|आई)",
                      r"credit (hua|hui|हुआ|हुई)", r"\bupi\b.{0,30}(spend|spent|kharch|खर्च)", r"(spend|spent|kharch|खर्च).{0,30}\bupi\b",
                      r"charged twice|twice for|do baar kat|दो बार (कटे|कट)", r"debit (ho|हो) (gaye|गए|gaya|गया)",
                      r"(transfer|ट्रांसफर|sent|bheje|भेजे) .{0,30}(receive|mile|मिले|mila|मिला)",
                      r"transaction", r"last (5|five|paanch)", r"(pichhle|recent) (len ?den|transactions?)",
                      r"statement", r"लेनदेन", r"len ?den"]),
    ("balance", [r"(?<!zero )(?<!minimum )\bbal[ae]n[cs]e?\b(?! account)", r"kitne paise", r"khate mein kitna", r"(?<!ीरो )(?<!न्यूनतम )बैलेंस", r"शेष राशि", r"how much (money )?(do i have|in my)",
                 r"(which|kaunsa|kaun sa|konsa)\b.{0,25}\bsalary account|salary account (kaunsa|kaun sa|konsa|कौन सा)|salary account\b.{0,15}\bकौन"]),
    ("debit_card_status", [r"(mera|my) (debit )?card (status|active|chal raha)", r"debit card (\w+ ){0,2}(status|active|chal raha)", r"card (band|blocked) hai kya"]),
    ("relationship_summary", [r"(mere|my) (sab|saare|all) (accounts|products)", r"relationship summary",
                              r"^(?!.*\b(best|better|suit\w*|good|recommend\w*|for (a|an|my))\b).*(kitne|kaun ?se|which|what all|how many) (products?|accounts?|services?)",
                              r"mere (kitne|saare|sab|kaun ?se) .*(products?|accounts?)", r"\ball my accounts\b",
                              r"mere (kaunse|kitne) account", r"what (products|accounts) do i have"]),
    ("who_are_you", [r"(who|what) are you\b", r"\b(your|(aap|tumhar|aapk) ?[ka]*) (name|naam)\b", r"\bwhat (should|can|do) i call you\b", r"(आपका|तुम्हारा) नाम", r"(तुमच\S*|आपल\S*) नाव (काय|सांग)", r"(તમારું|આપનું) નામ", r"(are|r) you (a )?(human|robot|bot|ai)", r"aap kaun", r"insaan ho",
                     # "tum AI ho?", "are you a machine", "who made you", in every language and script
                     r"\b(aap|ap|tum|tu|you|u)\b.{0,15}\b(ai|a\.i\.?|robot|bot|machine|computer|insaan|human|real)\b.{0,8}\b(ho|hai|hain|kya)?\W*$",
                     r"(आप|तुम|तू|तुम्ही|આપ|તમે).{0,15}(\bai\b|\ba\.i\.?|एआई|ए आई|रोबोट|रोबॉट|मशीन|मशिन|इंसान|इन्सान|माणूस|એઆઈ|રોબોટ|મશીન|માણસ).{0,10}$",
                     r"\bwho (made|built|created|developed|makes) (you|this)\b", r"\b(kisne|kis ne|kaun ne) (banaya|banayi|develop)\b", r"\bkisne\b.{0,20}\b(banaya|banayi)\b.{0,15}$",
                     r"(किसने|किस ने).{0,12}(बनाया|बनाई)|कोणी.{0,15}(बनव|तयार)|કોણે.{0,12}બનાવ",
                     r"robot ho", r"आप कौन"]),
    ("goodbye", [r"\b(bye|goodbye|that'?s all|bas itna)\b",
                 # "bas" closes a call, "mujhe bas FD ke baare mein jaanna tha" asks something
                 r"^(?!.*\b(baare|bata\w*|jaan\w*|chahiye|chahta|chahti|samjha\w*|fd|loan|card|balance|emi|kitn\w*|kaise|kab|kya)\b).*\bbas\b", r"\bdhanyavaad\b", r"\bthank(s| you)\b.*\b(bye|that'?s all)\b",
                 r"rakhta hoon", r"rakhti hoon", r"धन्यवाद", r"बस इतना"]),
    ("thanks", [r"\bthank", r"shukriya", r"\bthanks\b", r"शुक्रिया"]),
    ("greeting", [r"^\W*(hi|hello|hey|namaste|namaskar|नमस्ते|हेलो)\W*(\w+\W*){0,2}$"]),
]
# Marathi (Devanagari) and Gujarati words for the same intents. Hindi patterns above already
# cover shared Devanagari words such as कार्ड and ब्लॉक.
_REGIONAL: dict[str, list[str]] = {
    "fraud_report": [r"फसवणूक", r"मी (केला|केलेला) नाही", r"છેતરપિંડી", r"ફ્રૉ?ડ", r"મેં (નથી|નહોતો) કર્યો"],
    "human": [r"माणसाशी", r"व्यक्तीशी", r"एजंट", r"तक्रार", r"માણસ સાથે", r"વ્યક્તિ સાથે", r"એજન્ટ", r"ફરિયાદ"],
    "card_channel": [r"(ऑनला[इई]न|एटीएम|ATM|दुकान).*(बंद|सुरू)", r"(ઓનલા[ઇઈ]ન|એટીએમ|ATM|દુકાન).*(બંધ|ચાલુ)"],
    "block_card": [r"हरवल[ेा]", r"कार्ड.*बंद करा", r"ખોવાઈ", r"ચોરાઈ", r"ચોરી", r"બ્લ[ૉો]?ક", r"કાર્ડ.*બંધ કર"],
    "unblock_card": [r"अनब्लॉक", r"पुन्हा सुरू", r"અનબ્લ[ૉો]?ક", r"ફરી ચાલુ"],
    "fd_maturity_amount": [r"किती मिळ", r"કેટલા મળશે", r"કેટલું મળશે"],
    "fd_info": [r"माझी (एफडी|FD|मुदत ठेव)", r"મારી (એફડી|FD|ફિક્સ્ડ ડિપોઝિટ)"],
    "loan_info": [r"हप्ता", r"माझे कर्ज", r"कर्जाचा", r"હપ્તો", r"મારી લોન", r"લોનનો"],
    "credit_card_info": [r"क्रेडिट कार्ड.*(बिल|देय|थकबाकी)", r"ક્રેડિટ કાર્ડ.*(બિલ|બાકી)"],
    "transactions": [r"व्यवहार", r"स्टेटमेंट", r"વ્યવહાર", r"સ્ટેટમેન્ટ", r"ટ્રાન્ઝેક્શન"],
    "balance": [r"(?<!किमान )(?<!मासिक )(?<!शून्य )शिल्लक", r"(?<!झिरो )(?<!शून्य )बॅल[ेन]न?्स", r"(?<!ઝીરો )(?<!ન્યૂનતમ )(?<!મિનિમમ )બ[ેૅ]લેન્સ", r"કેટલા પૈસા"],
    "debit_card_status": [r"डेबिट कार्ड.*(स्थिती|स्टेटस)", r"ડેબિટ કાર્ડ.*(સ્થિતિ|સ્ટેટસ)"],
    "relationship_summary": [r"माझी सगळी खाती", r"મારા બધા ખાતા"],
    "who_are_you": [r"तुम्ही कोण", r"આપ કોણ", r"તમે કોણ"],
    "goodbye": [r"बस इतकेच", r"ठेवतो", r"ठेवते", r"આવજો", r"બસ આટલું"],
    "thanks": [r"धन्यवाद", r"आभार", r"આભાર"],
    "greeting": [r"^(नमस्कार|નમસ્તે|નમસ્કાર)"],
}
# An intent can have an early rule (checked before broader ones) and its main rule; the regional words
# join the main (last) rule only, so they keep the priority they were written for.
_LAST = {name: i for i, (name, _) in enumerate(_RULES)}
_RULES = [(name, pats + (_REGIONAL.get(name, []) if _LAST[name] == i else [])) for i, (name, pats) in enumerate(_RULES)]
_COMPILED = [(name, [re.compile(p) for p in pats]) for name, pats in _RULES]

_FRUSTRATION = [r"bakwas", r"useless", r"pagal", r"kitni baar", r"how many times", r"already (told|said)",
                r"samajh nahi aata", r"bekaar", r"ghatiya", r"irritat", r"frustrat", r"gussa", r"बकवास", r"बेकार"]


def frustration_score(text: str) -> float:
    t = text.lower()
    score = sum(0.5 for p in _FRUSTRATION if re.search(p, t))
    if len(text) > 8 and sum(ch.isupper() for ch in text) / max(1, sum(ch.isalpha() for ch in text)) > 0.6:
        score += 0.5
    if text.count("!") >= 2:
        score += 0.25
    return min(score, 1.0)


_NOT_BLOCK = re.compile(
    r"\b(don'?t|do not|never|not to|no need to|please don'?t|don'?t want to|not want to)\b.{0,25}?\b(block|freeze)\w*|\b(block|band|bandh|freeze)\b.{0,12}\b(mat|nahi|nahin|na)\b.{0,12}\b(kar\w*|ho\w*|chah\w*)\b|"
    r"\b(mat|nahi) (block|band) (kar\w*)|(ब्लॉक|बंद).{0,8}(मत|नहीं|न) (कर|चाह)|(ब्लॉक|बंद) (करू|करायचे|करायचं) (नका|नाही)|(બ્લ[ૉો]?ક|બંધ) (ન કર|કરશો નહીં|કરવું નથી|નથી કર)", re.I)
_KEEP_CARD = re.compile(
    r"\b(changed my mind|leave (my |the )?card|hold off|let me check .{0,20}first|card (is|was) not lost|(not|never) lost (my |the )?card)\b|\b(galti se|by mistake)\b.{0,30}\bblock\b|\bblock\b.{0,30}\b(rehne do|chhodo|chodo|jane do)\b|\bkhoya nahi\b|\bnahi khoya\b|नहीं खोया|खोया नहीं", re.I)
_IF_BLOCK = re.compile(
    r"\bwhat (happens|will happen|if)\b.{0,30}\bblock|\b(agar|if)\b.{0,30}\bblock\b.{0,30}\b(kya ho\w*|what)\b|\bif i (lose|lost|misplace)\b|\b(agar|kahin)\b.{0,25}\b(kho|gum) (jaye|jaaye|gaya)\b.{0,20}\b(toh?|kya)\b|\bblock (karne|karwane) (se|ke baad|par|pe) kya\b|"
    r"(अगर|जर).{0,30}ब्लॉक.{0,25}(क्या हो|काय हो)|ब्लॉक करने (से|के बाद|पर) क्या|(જો).{0,30}બ્લ[ૉો]?ક.{0,25}શું થ", re.I)


def not_a_block_request(text: str) -> str | None:
    """"dont" for a caller who says not to block, "what_if" for one who asks what a block does, None for a real request.
    "Don't block the credit card, block the debit card" and "not permanently, temporary" are still requests."""
    t = text.lower().replace("’", "'")
    if _IF_BLOCK.search(t):
        return "what_if"
    if _KEEP_CARD.search(t):
        return "dont"
    if _NOT_BLOCK.search(t) and not re.search(r"temporar|permanent|अस्थायी|स्थायी|टेम्प|परमान|ટેમ્પ|કાયમ", t):
        rest = _NOT_BLOCK.sub(" ", t)
        return None if re.search(r"\bblock\b|\bstolen\b|\bchori\b|ब्लॉक|बंद कर|બ્લ[ૉો]?ક", rest) else "dont"
    return None


def card_pause(text: str) -> bool:
    """A request to hold or identify the card is never permission to proceed."""
    t = text.lower().replace("’", "'")
    return bool(re.search(r"\b(?:block|card)\b|कार्ड|ब्लॉक", t) and re.search(
        r"\b(?:wait|hold on|pause|which card|ruk[iyo]+e?|don't block yet)\b|रुक|कौन सा (?:card|कार्ड)|किस (?:card|कार्ड)", t
    ))


def parse(text: str) -> Parse:
    t = text.lower().strip().replace("’", "'").replace("‘", "'")   # phone keyboards type curly apostrophes
    lang = detect_language(text)
    slots = extract_slots(text)
    for name, pats in _COMPILED:
        if name == "greeting":
            continue
        if any(p.search(t) for p in pats):
            if name == "transactions":
                slots.update(tx_filters(text))
            elif name == "relationship_summary" and tx_filters(text).get("days"):
                slots["days"] = tx_filters(text)["days"]   # "anything due in the next 7 days"
            return Parse(name, slots, 0.9, lang)
    if re.fullmatch(r"[\d\s-]+", normalize_spoken_digits(t)) and slots.get("last4"):
        return Parse("digits", slots, 0.9, lang)
    concept = infer(text)
    if concept:
        return Parse(concept[0], slots, 0.7, lang)
    if any(p.search(t) for p in dict(_COMPILED)["greeting"]):
        return Parse("greeting", slots, 0.9, lang)
    return Parse("unknown", slots, 0.0, lang)

"""What a sentence says besides its request: a correction, a second request, a product or rate that does not exist, a feeling.

Pure functions over text. The engine decides what to do with the answer; nothing here opens an account or changes a card.
"""
from __future__ import annotations

import re

from . import fd_quote
from .playbooks import rate_in, years_in

_F = re.I
# ---------------------------------------------------------------- corrections
# "no sorry, I meant ...", "nahi nahi, mera matlab ...": the words around a correction, which say nothing themselves
_LEAD = (r"\b(no|nope|nahi|nahin|nai|sorry|actually|oh|arre|are|wait|ruko|rukiye|i (mean|meant|said|want(ed)?|was asking( about)?)|mera matlab( tha| hai)?|matlab|galat|instead|make it|"
         r"not that( one)?|wo nahi|woh nahi|maaf (kijiye|karna)|please|the|for|of|ki|ka|ke|liye|hai|tha|thi|batao|bataiye|bata do|bolo|sanga|kaho|show|tell|me|give|mujhe|and|aur|what about|what if|if|agar|to|toh|it|is|it's|"
         r"rupees?|rupaye|rs|at|par|pe|se|kitna|kitni|how much|then|phir|will be|hoga|hogi|be|ho|kar do|karo|rakho|with|interest|rate|byaj|loan|emi|fd)\b|"
         r"नहीं|नही|माफ़? ?(कीजिए|करना)|सॉरी|मेरा मतलब|मतलब|रुको|रुकिए|बताओ|बताइए|का|की|के|लिए|है|था|मुझे|और|अगर|तो|रुपये|पर|कितना|कितनी|होगी|होगा|नको|नाही|माझा अर्थ|म्हणजे|सांगा|साठी|ચા|ना|ના|નહીં|મારો મતલબ|એટલે|જણાવો|કહો|માટે|નું|ની|₹|%")
_AMOUNT = re.compile(rf"(?:\d[\d,]*(?:\.\d+)?\s*(?:{'|'.join(sorted(fd_quote._SCALE, key=len, reverse=True))})?[\u0900-\u0AFF]*|"
                     rf"[a-z\u0900-\u0AFF.]+\s+(?:{'|'.join(sorted(fd_quote._SCALE, key=len, reverse=True))})[\u0900-\u0AFF]*)", _F)
_TIME = re.compile(r"(\d{1,3}(?:\.\d)?|[a-z\u0900-\u0AFF]+)[\s-]*(years?|yrs?|saal|sal|साल|वर्षांसाठी|वर्षे|वर्ष|વર્ષ|months?|mahin\w*|महीन\S*|महिन\S*|મહિન\S*)", _F)
_PERCENT = re.compile(r"(\d{1,2}(?:\.\d{1,2})?|[a-z\u0900-\u0AFF]+)\s*(?:%|percent|per ?cent|pratishat|taka|takke|प्रतिशत|परसेंट|टक्के|ટકા)", _F)


def _left(text: str) -> str:
    """What is left of the sentence once the correction words are taken away."""
    return " ".join(re.sub(_LEAD, " ", text, flags=_F).replace(",", " ").strip(" .!?।-").split())


_NO = r"(?:nahi+n?|nai|na|not|no|नहीं|नही|नाही|नको|नव्हे|નહીં|નહિ|નથી)"
_SAID = r"\b(?:maine|i|main ne)?\s*(?:bola|boli|kaha|kahi|bol raha|bol rahi|said)\b(?:\s+(?:tha|thi|hai|hoon))?|(?:मैंने\s+)?(?:बोला|बोली|कहा)(?:\s+(?:था|थी|है))?|(?:मी\s+)?(?:म्हणालो|म्हणाले|म्हटलं|बोललो|बोलले)(?:\s+होतं)?|(?:મેં\s+)?(?:કહ્યું|કીધું|બોલ્યો|બોલી)(?:\s+(?:હતું|હતો|હતી))?"
_FIGURE = r"(?:(?:₹|rs\.?)\s*)?(?:\d[\d,.]*(?:\s+(?!" + _NO + r"\b)[^\s,.!?]+){0,2}|[^\s,.!?\d]+\s+[^\s,.!?\d]+(?:\s+[^\s,.!?\d]+)?)"
_OLD_THEN_NEW = re.compile(rf"^\W*(?:{_NO}\W+)*({_FIGURE})[\s,]+(?!not\b){_NO}(?=[\s,.।])[\s,.।]*(\S.*)$", _F)
_NOT_OLD = re.compile(rf"^\W*(?:{_NO}\W+)*not\s+({_FIGURE})\s*,\s*(\S.*)$|^(.*\S)[\s,]+not\s+({_FIGURE})\W*$", _F)


def _is_figure(text: str) -> bool:
    return bool(re.search(r"\d", text)) or years_in(text) is not None or rate_in(text) is not None or fd_quote.amount_in(text) is not None


def put_right(text: str) -> str | None:
    """ "5000 nahi, 500 bola tha", "not 2 years, 3 years": what is left once the figure that was heard wrongly is dropped,
    else None. Both sides must hold a figure, so "card block nahi, balance batao" is no correction of a sum."""
    t = re.sub(_SAID, " ", text.lower()).strip()
    if m := _OLD_THEN_NEW.match(t):
        old, new = m[1], m[2]
    elif m := _NOT_OLD.match(t):
        old, new = (m[1], m[2]) if m[1] else (m[4], m[3])
    else:
        return None
    return new.strip(" ,.!?।") if _is_figure(old) and _is_figure(new) else None


def new_amount(text: str) -> int | None:
    """The amount in a correction that says nothing else; small ones too ("500"), because the caller said it is an amount."""
    small = re.fullmatch(r"(?:₹|rs\.?)?\s*(\d[\d,]*)\s*(?:rupees?|rupaye|rupaiye|rs|रुपये|रुपए|રૂપિયા)?", _left(text) or text.strip(), _F)
    return int(small[1].replace(",", "")) if small else fd_quote.amount_in(text)


def sum_change(text: str) -> dict:
    """ "Sorry, I meant 7 lakh", "for 10 years?": the figures that change in the sum just given. Empty when the sentence says
    anything else, so that a new question is never taken for a correction."""
    f: dict = {}
    fixed = put_right(text)
    rest = re.sub(_SAID, " ", fixed or text.lower())
    if fixed and years_in(rest) is None and rate_in(rest) is None and (amount := new_amount(rest)) and amount >= 100:
        return {"amount": amount}
    if not fixed and rest != text.lower() and (bare := re.fullmatch(r"\D*?(\d[\d,]{2,})\W*", rest)) and re.search(_NO, rest) and not _left(rest.replace(bare[1], " ")):
        return {"amount": int(bare[1].replace(",", ""))}      # "nahi, 500 bola tha": said to be a figure, so no card ending
    if (rate := rate_in(rest)) is not None:
        f["rate"], rest = rate, re.sub(r"\b(my|mera|meri|mere|mil raha|mila|mili|diya|bataya|got|get|told|offered|quoted|was|they|i|bank ne|sadhe|saadhe)\b|साढ़े|साडे|સાડા|मेर[ाीे]|माझ[ाीे]|दर(?!\w)|રેટ|रेट|ब्याज|व्याज|વ્યાજ|મારો|દર|आहे|છે|है", " ", _PERCENT.sub(" ", rest, count=1), flags=_F)
    if (term := fd_quote.term_in(rest)) and term[0] <= 360:
        f["years"], f["days"], rest = term[0] / 12, term[1], re.sub(r"\b(mein|me|in|after|baad|then|long|milega|milenge)\b|में|मे(?!\S)|बाद|मिलेगा|मिलेंगे|मध्ये|नंतर|मिळतील|માં|પછી|મળશે|मिळ\S+|होत\S+|होईल|किती|કેટલ\S*|થાય|થશે|आणि|અને", " ", fd_quote.without_term(rest), flags=_F)
        if not term[1]:
            del f["days"]
    if f:                                            # "kya EMI kam ho sakti hai agar 7 saal karun?", "3 વર્ષ હોય તો?", "3 वर्षे असेल तर?"
        rest = re.sub(r"\b(kya|karun|karu|karoon|kar(oon|un)?ga|lu|lun|loon|rakhun|kam|zyada|ho|sakt[aei]|can|could|my|less|lower|take|keep|do|monthly|mahin[ae])\b|"
                      r"क्या|करूँ|करूं|लूँ|लूं|रखूँ|रखूं|असेल|असतील|केल\S*|घेतल\S*|तर(?![\u0900-\u0AFF])|હોય|કરું|લઉં|રાખું|તો(?![\u0900-\u0AFF])", " ", rest, flags=_F)
    if (amount := fd_quote.amount_in(rest)) and not re.search(r"(?<![\d,])\d{4}(?![\d,]|\s*[a-z\u0900-\u0AFF])", rest):      # four bare digits are a card ending
        f["amount"], rest = amount, _AMOUNT.sub(" ", rest)
    return f if f and not _left(rest).strip(" .,!?।-") else {}


def only_senior(text: str) -> bool:
    """ "And for senior citizens?" and nothing else."""
    return bool(re.search(r"senior|वरिष्ठ|सीनियर|ज्येष्ठ|સિનિયર", text, _F)) and not _left(re.sub(r"\b(senior|citizens?)\b|वरिष्ठ|सीनियर|सिटीज़?न|नागरिक\S*|ज्येष्ठ|સિનિયર|સિટીઝન", " ", text, flags=_F))


_FIRST = r"(pehl[aei]|pahl[aei]|first|पहल[ाेी]|पहिल[ाेी]\w*|પહેલ\S+)"
_SECOND = r"(doosr[aei]|dusr[aei]|second|other|दूसर[ाेी]|दुसर\S+|બીજ\S+)"
_ONE = r"(\s*(wal[aei]|one|account|khat[ae]|khaat[ae]|वाल[ाेी]|खात\S*|अकाउंट|ખાત\S*|વાળ\S+))*"


def other_account(text: str) -> int | None:
    """0 or 1 for "nahi, doosra wala", "no, the first one" as a whole sentence, else None."""
    left = _left(text)
    for i, pat in enumerate((_FIRST, _SECOND)):
        if re.fullmatch(pat + _ONE, left, _F):
            return i
    return None


# the same inside a longer sentence: "mujhe pehle wale account ka dekhna hai", "what about the first one?"
_NTH = (r"(?:pehl[aei]|pahl[aei]|pehel[aei]|pahel[aeiu]|pel[ae]|pahil(?:[aei]|y\w*)|first|पहल[ाेी]|पहिल\S*|પહેલ\S*)",
        r"(?:doosr[aei]|dusr(?:[aei]|y\w*)|second|दूसर[ाेी]|दुस[रऱ]\S*|બીજ\S*)")
_NTH_ONE = (r"\s+(?:(?:savings?|bachat|bank|digital|बचत|બચત)\s+)?(?:[wv]a+l[aeiy]\w*|one|accounts?|kha+t[aey]\w*|वाल[ाेी]\S*|खात\S*|अकाउंट\S*|अकाऊंट\S*|એકાઉન્ટ\S*|અકાઉન્ટ\S*|ખાત\S*|વાળ\S*)")
# another thing is counted ("pehla wala transaction"), an account to open or close, or an order of telling ("pehle account ka balance, phir FD")
_NOT_AN_ACCOUNT = re.compile(r"\b(transactions?|payments?|cards?|fds?|deposits?|loans?|emis?|cheques?|options?|sms|message|nominee|open\w*|khol\w*|close|band|bandh|block|new|naya|naye|phir|uske baad|then|and then|"
                             r"not|nahi|nahin|nako|both|dono|all|sab|difference|compare)\b|कार्ड|लोन|कर्ज|एफ ?डी|ट्रांज|व्यवहार|खोल|उघड|बंद|फिर|नंतर|नहीं|नाही|नको|दोनों|दोन्ही|કાર્ડ|લોન|એફ ?ડી|વ્યવહાર|ખોલ|બંધ|પછી|નહીં|નથી|બંને", _F)
_ITS_PAYMENTS = re.compile(r"\b(?:ka|ke|ki|mein|me|in|of|from|for|on|chya|che|na)\s+(?:\S+\s+){0,4}?(?:transactions?|payments?)\b|\b(?:transactions?|payments?)\s+(?:of|in|from|for|on)\b", _F)


ABOUT_THE_ACCOUNT = re.compile(r"\b(interest|rates?|byaj|vyaj|charges?|fees?|minimum|average|statement|type|kind|ifsc|branch|benefits?|features?|number|update|change)\b|ब्याज|व्याज|दर|शुल्क|चार्ज|न्यूनतम|स्टेटमेंट|વ્યાજ|દર|ચાર્જ|ફી|સ્ટેટમેન્ટ", _F)


_MY_WORDS = re.compile(r"\W*(?:(?:mujhe|mera|mere|meri|main|aur|ab|abhi|please|zara|the|my|me|show|tell|give|what|about|is|in|of|for|and|now|balance|batao|bataiye|dikhao|"
                       r"मुझे|मेरा|मेरे|और|अब|मला|माझ्या|माझे|आणि|आता|મને|મારા|મારું|અને|હવે)\W+)*", _F)


def my_second_account(text: str) -> bool:
    """ "Mujhe doosre wale account ka dekhna hai": the caller's own second one. Only the caller's own words may stand before it:
    "Ramesh ke doosre account ka" and "doosre customer ka" are still about somebody else."""
    m = re.match(_MY_WORDS.pattern + _NTH[1] + _NTH_ONE, text, _F)
    return bool(m) and named_account(text) == 1 and not _SOMEONE.search(text[m.end():])


_PLAIN = re.compile(r"\b(mujhe|mera|mere|meri|main|aur|ab|abhi|please|zara|the|my|me|show|tell|give|what|what's|about|is|are|in|of|for|and|now|i|want|to|see|know|check|how|much|money|there|have|do|account|balance|"
                    r"batao|bataiye|bata|dikhao|dekhna|dekhni|janna|chahiye|chahta|chahti|karna|karo|kar|do|de|ka|ke|ki|ko|mein|se|kitn[aei]|paise|paisa|hai|hain|hoon|phir|wala|wale|kiti|aahet|ahe|ketla|che|ma|na|nu|cha|che|chi)\b|"
                    r"खात\S*|अकाउंट|ખાત\S*|मुझे|मेरा|मेरे|और|अब|मला|माझ्या|माझे|आणि|आता|का|की|के|में|कितन[ाेी]|पैसे|है|हैं|देखना|बताओ|बताइए|बैलेंस|किती|आहेत|आहे|बघायचे|सांगा|शिल्लक|"
                    r"મને|મારા|મારું|અને|હવે|કેટલા|કેટલું|પૈસા|છે|જોવું|કહો|જણાવો|બેલેન્સ|નું|માં", _F)


def only_which_account(text: str) -> bool:
    """The sentence asks for the balance of the account it points at, and for nothing else ("why", "since when", a charge)."""
    return named_account(text) is not None and not re.sub(r"[\W_]+", "", _PLAIN.sub(" ", re.sub("|".join(n + _NTH_ONE for n in _NTH), " ", text, flags=_F)))


_SOMEONE = re.compile(r"\b(customer|person|someone|somebody|kisi|user|holder|bhai|behen|papa|mummy|wife|husband|patni|pati|friend|dost|his|her|their|naam|name|not mine|uska|unka|uske|unke)\b|ग्राहक|किसी|व्यक्ति|पत्नी|पति|भाई|दोस्त|उसक|उनक|ગ્રાહક|કોઈ|પત્ની|ભાઈ|મિત્ર", _F)


def named_account(text: str) -> int | None:
    """0 or 1 when the sentence points at the first or the second account; None when it points at both, at neither, or at something else."""
    found = [i for i, nth in enumerate(_NTH) if re.search(rf"(?<![\w\u0900-\u0AFF]){nth}{_NTH_ONE}", text, _F)]
    return found[0] if len(found) == 1 and not _NOT_AN_ACCOUNT.search(_ITS_PAYMENTS.sub(" ", text)) else None


# ---------------------------------------------------------------- two product questions in one breath
_BETWEEN = re.compile(r"\s*[,;?।]\s*(?:(?:aur|and|also|और|आणि|અને)\s+)*|\s+(?:aur|and|और|तथा|आणि|અને)\s+(?:also\s+|saath mein\s+)?", _F)
_ONE_QUESTION = re.compile(r"\b(difference|compare|comparison|between|versus|vs|better|or|ya|fark|if|agar|nahi|not|no|sorry|matlab|meant)\b|फर्क|अंतर|तुलना|या\b|अगर|नहीं|फरक|नाही|તફાવત|નહીં", _F)
_PRODUCT = re.compile(r"\b(fds?|fixed deposits?|rd|recurring|savings?|current account|accounts?|khat[ae]|loans?|cards?|zenith|altura|vetta|lockers?|rtgs|neft|imps|cheque|insurance|mutual funds?|sip|emi|balance|transactions?)\b|"
                      r"एफ ?डी|खात|लोन|कर्ज|कार्ड|लॉकर|बीमा|विमा|बैलेंस|शिल्लक|એફ ?ડી|ખાત|લોન|કાર્ડ|લોકર|વીમ|બેલેન્સ", _F)


# what is asked about the product: "I have a home loan and a personal loan" asks nothing of either
_ASKS = re.compile(r"\b(rates?|interest|byaj|fees?|charges?|cost|price|minimum|average|balance|documents?|kagaz|limit|penalty|eligib\w*|how much|kitn[aei]|when|kab|due|matur\w*|benefits?|tenure|percent|emi|transactions?)\b|"
                   r"ब्याज|दर|शुल्क|फ़?ीस|फीस|चार्ज|न्यूनतम|बैलेंस|दस्तावेज|कागज|कितन|कब|व्याज|शिल्लक|किती|कधी|વ્યાજ|દર|ફી|ચાર્જ|બેલેન્સ|કેટલ|ક્યારે|દસ્તાવેજ", _F)


def pieces(text: str) -> tuple[str, ...]:
    """Two or three questions that each name their own product and could stand alone; else empty."""
    if _ONE_QUESTION.search(text):
        return ()
    parts = tuple(x.strip(" .") for x in _BETWEEN.split(text) if x and x.strip(" ."))
    return parts if 2 <= len(parts) <= 3 and all(_PRODUCT.search(x) and _ASKS.search(x) and len(x.split()) >= 2 for x in parts) else ()


# ---------------------------------------------------------------- products and rates that do not exist
# names banks give to cards and accounts; one that no approved card mentions is a product we cannot speak about
_TIER = re.compile(r"\b(infinity|infinite|diamond|gold|silver|titanium|signature|elite|supreme|imperia|imperial|regalia|magnus|coral|emerald|ruby|sapphire|black|prime|ultra|ultima|"
                   r"max|pro|select|privilege|classic|moneyback|millennia|legend|crypto|metal|star|crown|president|rewards? plus)\b(?=(?:\s+\w+){0,2}\s+(?:credit card|debit card|cards?|savings?|account|khat[ae])\b)", _F)


def unknown_product(text: str, known: str) -> bool:
    """ "AU Infinity Diamond card": a name that appears nowhere in the approved cards (`known` is their text, lower case)."""
    return any(not re.search(rf"\b{re.escape(m.group(1).lower())}\b", known) for m in _TIER.finditer(text))


_OFFERED = re.compile(r"\b(wal[aei]|special|offer|scheme|do you (have|give|offer)|is there|milta|milti|milega|dete|deti|hai kya|kya .* hai|suna|heard|get)\b|वाल[ाेी]|स्पेशल|मिलत|मिलेगा|देते|ऑफर|મળે|વાળ|मिळत|मिळेल", _F)


def claimed_fd_rate(text: str, rates: set[float]) -> float | None:
    """ "10 percent wala special FD": the rate, when no approved deposit card has it."""
    if not fd_quote._FD.search(text.lower()) or fd_quote._HELD.search(text.lower()) or fd_quote.amount_in(text) or not _OFFERED.search(text):
        return None
    rate = rate_in(text)
    return rate if rate is not None and rate not in rates else None


# ---------------------------------------------------------------- feelings
_ANGRY = re.compile(r"\b(angry|furious|fed up|gussa|gusse|naraa?z|frustrat\w*|irritat\w*|pathetic|worst (bank|service)|(nobody|no one) is (help|listen)\w*|(koi|koyi) (sun|madad) nahi\w*|pareshan (kar|ho) (diya|gay[ae]|chuk\w+)|raag|rag aav\w*)\b|"
                    r"गुस्स|नाराज़?|कोई (सुन|मदद) नहीं|राग आल|संताप|ગુસ્સ|ગુસ્સો|કોઈ સાંભળતું નથી", _F)
_WORRIED = re.compile(r"\b(scared|afraid|worried|panic\w*|anxious|pareshaa?n|tension|chint[ai]|ghabra\w*|dar lag\w*|darr?i? hu\w*|helpless|stolen|robbed|theft|chori|loot liy\w*|lut gay\w*|lost my (purse|wallet|bag)|(purse|wallet|bag) (kho|gum|chori)\w*)\b|"
                      r"परेशान|चिंता|घबरा|डर लग|चोरी|टेंशन|भीती|काळजी वाट|घाबर|ચિંતા|ડર લાગ|ગભરા|ચોરી|પરેશાન", _F)
_HARD_TIME = re.compile(r"\b(hospital|accident|emergency|bima?ar|serious(ly)? ill|operation|lost my job|naukri (chali|chhoot|chut)\w*)\b|अस्पताल|हॉस्पिटल|एक्सीडेंट|बीमार|नौकरी (चली|छूट)|रुग्णालय|अपघात|હોસ્પિટલ|અકસ્માત|બીમાર", _F)
_ABOUT_COVER = re.compile(r"\b(insurance|policy|cover|bima|claim|fd|account|card)\b|बीमा|विमा|વીમ", _F)


def feeling(text: str) -> str | None:
    """worried, angry, hard_time, or None. Only plain words for it count; nothing is guessed from tone."""
    if _WORRIED.search(text) and not re.search(r"\b(don'?t worry|no tension|koi (tension|chinta) nahi)\b", text, _F):
        return "worried"
    if _ANGRY.search(text):
        return "angry"
    return "hard_time" if _HARD_TIME.search(text) and not _ABOUT_COVER.search(text) else None


# ---------------------------------------------------------------- "what did we do on this call?"
ABOUT_THE_CALL = re.compile(r"\b(call|conversation) (id|reference|ref|number|summary)\b|\b(reference|ref) (number|no|id)\b|\b(summar\w+|recap)\b.{0,20}\b(call|conversation|discussed)\b|\bcall (ka|ki) (summary|saar|reference)\b|"
                            r"\bis call (mein|me|ka|ki)\b.{0,20}\b(kya hua|summary|saar|reference)\b|कॉल का (सारांश|रेफ)|रेफ़?रेंस नंबर|संदर्भ क्रमांक|कॉलचा सारांश|કૉલનો સારાંશ|રેફરન્સ નંબર", _F)

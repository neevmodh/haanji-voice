"""What each specialist asks before it answers: at most two short questions, then a calculation or an approved card.

A playbook is data (`PLAYBOOKS`) and the engine runs every one of them with the same function (`Dialogue._play`). Nothing here
decides an action: a playbook can only ask, compute, or speak an approved card. Blocking, switching and saving a lead still
go through the Policy Gate.

"Just tell me" and "I don't know" are answers too: the specialist then says what it can without the missing fact.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from haanji.kb.store import NOT_SOLD

from . import fd_quote

_F = re.I
_ACCOUNT = r"\b(accounts?|khat[ae]|savings?|bachat)\b|खात[ाे]|अकाउंट|बचत|ખાત[ુાું]|બચત"
_WHICH = r"\b(which|best|suggest|recommend|konsa|kaunsa|kaun ?s[ai]|konsi|theek rahega|sahi rahega|accha rahega)\b|कौन ?स[ाी]|कोणत[ेा]|अच्छा रहेगा|ठीक रहेगा|सही रहेगा|કયું|કયો"
_WANT = r"\b(chahiye|chaiye|lena|leni|lelu|lena hai|need|want|looking for|kharidna|banana|buy|purchase|karwana|karvana|karna|karni)\b|चाहिए|लेना|लेनी|खरीदना|ख़रीदना|बनाने|करवाना|हवे|हवा|हवी|पाहिजे|घ्यायच|જોઈએ|લેવી|લેવો|ખરીદવ"
_BUSINESS = r"\b(business|vyapar|vyapaar|karobar|dhandha|dukaan|dukan|shop|firm|company|traders?|stock)\b|व्यापार|व्यवसाय|बिज़नेस|बिजनेस|दुकान|धंधा|ધંધ|વ્યવસાય|બિઝનેસ|દુકાન"
_LOAN = r"\bloans?\b|\bemi\b|लोन|कर्ज|ऋण|ईएमआई|લોન|ઈએમઆઈ"
_FD = r"\bfds?\b|fixed deposit|एफ ?डी|फिक्स्ड डिपॉ|मुदत ठेव|એફ ?ડી|ફિક્સ્ડ ડિપોઝિટ"
# a question a card answers by itself, or something the caller already has: no playbook for it
_PLAIN_QUESTION = re.compile(r"\b(documents?|kagaz|papers?|eligib\w*|co.?applicant|benefits?|nominee|tax|break|premature|todn?\w*|tod|status|statement|online|"
                             r"foreclos\w*|prepay\w*|close|transfer|proof|cibil|credit score)\b|दस्तावेज|कागज|पात्र|तोड़|मोड|દસ્તાવેજ|તોડ", _F)
_HELD = re.compile(r"\b(my|mera|meri|mere|mujhe apn[aie]|apn[aie]|existing|agli|next|outstanding|baaki)\s+(\w+\s+){0,2}(loan|emi|fd|deposit|card|policy|insurance|account|khata)\b|"
                   r"(मेर[ाीे]|माझ[ाीे]|માર[ાીોુ]ં?)\s", _F)


@dataclass(frozen=True)
class Playbook:
    opens: tuple[str, ...]          # every pattern must be in the sentence
    needs: tuple[tuple[str, str], ...]   # (fact, the template that asks for it), in order
    not_for: str = r"(?!)"
    facts_first: bool = False       # speak the approved card before the first question


# the order matters: a named product is tried before a general wish
PLAYBOOKS: dict[str, Playbook] = {
    "home_loan": Playbook((r"\b(home|house|housing|ghar|makaan|makan|flat)\b|होम|घर|गृह|मकान|હોમ|ઘર|મકાન", _LOAN, _WANT + r"|\bemis?\b|ईएमआई|ઈએમઆઈ"),
                          (("amount", "loan_ask_amount"), ("years", "loan_ask_years"), ("rate", "loan_ask_rate")), facts_first=True),
    "loans": Playbook((r"\b(car|bike|scooty|scooter|gaadi|gadi|vehicle|two.?wheeler|personal|gold|sona|sone)\b|कार|बाइक|गाड़ी|गाडी|पर्सनल|गोल्ड|सोन|કાર|બાઇક|ગાડી|પર્સનલ|ગોલ્ડ|સોન",
                       _LOAN, _WANT + r"|\bemis?\b|ईएमआई|ઈએમઆઈ"),
                      (("amount", "loan_ask_amount"), ("years", "loan_ask_years"), ("rate", "loan_ask_rate")), facts_first=True),
    "business": Playbook((_BUSINESS, _ACCOUNT + "|" + _LOAN + r"|\b(money|paisa|paise|fund)\b|पैस|પૈસ"), (("keep", "business_ask"),),
                         not_for=r"\b(secretar\w*|professionals?|doctors?|chartered|architects?|lawyers?)\b", facts_first=True),
    "deposits": Playbook((_FD, r"\b(karna|karni|karwani|karvani|kholna|kholni|banwani|open|start|put|invest|jama|lagana|lagane|rakhna|rakhne)\b|करनी|करना|कराय|जमा|खोलनी|रखन|ठेव|કરવી|કરાવવી|ખોલવી|જમા"),
                         (("amount", "fd_ask_amount"), ("years", "fd_quote_ask"))),
    "credit_card": Playbook((r"credit card|क्रेडिट कार्ड|ક્રેડિટ કાર્ડ", _WANT + r"|\b(pakka|guarantee\w*|approve\w*|mil ja\w*|mil sak\w*|get)\b|पक्का|मिल जा|मिल सक|મળી|મળશે|मिळेल"),
                            (("fee", "credit_ask"),), not_for=r"\b(bill|due|fees?|charges?|late|block|limit|payment|reward|lounge|jaldi|upgrade)\b|बिल|फीस|शुल्क|ब्लॉक|ફી"),
    "insurance": Playbook((r"\b(insurance|bima|beema)\b|बीमा|विमा|इंश्योरेंस|વીમ", _WANT + r"|\b(batao|bataiye|kaunsa|which)\b"), (("cover", "insurance_ask"),)),
    "investments": Playbook((r"\b(invest\w*|nivesh|paisa lagana|paise lagane|paisa lagaana)\b|निवेश|गुंतवणूक|રોકાણ|पैसा लगाना|पैसे लगाने", _WANT + r"|\b(kahan|where|kaise|how|lagana|lagane)\b|कहाँ|कहां|कुठे|ક્યાં|लगान"),
                            (("route", "invest_ask"),), not_for=_FD + r"|share|stock|demat|शेयर|डीमैट|શેર"),
    "savings": Playbook((_ACCOUNT, _WHICH), (("keep", "savings_ask"),), not_for=_BUSINESS + r"|\bcards?\b|कार्ड|કાર્ડ|\b(secretar\w*|professionals?|doctors?|chartered|current|demat|3.?in.?1|nri|rate|interest|byaj)\b|करंट|चालू|ब्याज|व्याज|વ્યાજ|કરંટ"),
}
_COMPILED = {sid: (tuple(re.compile(p, _F) for p in pb.opens), re.compile(pb.not_for, _F)) for sid, pb in PLAYBOOKS.items()}
# requests a playbook may take over: the rules read a product word in them, not a wish to see the caller's own data
STARTS_FROM = {"unknown", "kb_question", "apply_product", "loan_info", "fd_info", "credit_card_info", "balance"}
# while a question is open, these readings may still be the answer to it ("balance zyada nahi rakh sakta")
MAY_BE_AN_ANSWER = STARTS_FROM | {"digits", "thanks", "greeting", "fd_maturity_amount"}
_APPLY = re.compile(r"\bapply\b|\bapplication\b|आवेदन|अप्लाई|अर्ज|અરજી", _F)


_OPENING = re.compile(r"\b(khol\w*|open\w*)\b|खोल|उघड|ખોલ", _F)


def has_question(text: str) -> bool:
    """ "Home loan ke liye co-applicant?": a wish for a product, but one a card answers by itself."""
    return bool(_PLAIN_QUESTION.search(text))


def start(text: str, intent: str) -> str | None:
    """The specialist whose playbook this sentence opens; None when a card or the caller's own data answers it."""
    if intent not in STARTS_FROM or _APPLY.search(text) or _PLAIN_QUESTION.search(text) or _HELD.search(text) or NOT_SOLD.search(text):
        return None
    little = bool(_LITTLE.search(text))
    if little and _OPENING.search(text) and re.search(_ACCOUNT, text, _F) and not re.search(_BUSINESS, text, _F):
        return "savings"
    if intent == "balance" and not little:
        return None                              # "which account has more balance" is about the caller's own money
    for sid, (opens, not_for) in _COMPILED.items():
        if all(p.search(text) for p in opens) and not not_for.search(text):
            return sid
    return None


_EACH_MONTH = re.compile(r"\b(emis?|kist\w*|kisht\w*|hapt\w*|instal?l?ments?|monthly|per month|every month|a month|mahine (ka|ki|mein)|har mahine)\b|ईएमआई|किस्त|किश्त|हप्त|ઈએમઆઈ|હપ્ત|हर महीने|दर महिन|દર મહિન", _F)


def sum_asked(text: str, intent: str) -> str | None:
    """ "EMI on 10 lakh for 5 years at 11 percent": every number is in the sentence, so it is a sum, not the caller's own loan."""
    if intent in STARTS_FROM and re.search(r"\bemis?\b|ईएमआई|किस्त|ઈએમઆઈ|हप्ता", text, _F) and not _HELD.search(text) and (
            fd_quote.amount_in(text) and rate_in(text) and years_in(text)):
        return "loans"
    # "5 lakh loan at 11% for 60 months": with the loan, the sum, the rate and the time all named, only the instalment is left to say
    if intent in STARTS_FROM and re.search(_LOAN, text, _F) and not _HELD.search(text) and not _PLAIN_QUESTION.search(text) and (
            fd_quote.amount_in(text) and rate_in(text) and years_in(text)):
        return "loans"
    # "45 lakh ka ghar ka loan, 18 saal, kist kitni?": the loan, the sum and the time are named, so it can be worked out
    if intent in STARTS_FROM and re.search(_LOAN, text, _F) and _EACH_MONTH.search(text) and not _HELD.search(text) and fd_quote.amount_in(text) and years_in(text):
        return next((sid for sid in ("home_loan", "loans") if _COMPILED[sid][0][0].search(text)), None)
    return None


# ---------------------------------------------------------------- reading the facts out of a sentence
_SKIP = re.compile(r"\b(just tell|you (tell|decide)|(seedha|direct) bata\w*|bas bata\w*|aap (hi )?bata\w*|jo (accha|theek) ho|kuch bhi|any(thing)?|"
                   r"(pata|maloom|malum) nahi|nahi (pata|maloom)|don'?t know|not sure|no idea)\b|पता नहीं|मालूम नहीं|आप ही बता|सीधे बता|माहीत नाही|माहिती नाही|ખબર નથી|તમે જ કહો", _F)
_LITTLE = re.compile(r"(nahi|nahin|not|can'?t|cannot|zyada nahi|kam|zero|low|नहीं|ज़ीरो|शून्य|कम|नाही|નહીં|નથી|ઓછું).{0,25}(rakh|keep|maintain|balance|रख|बैलेंस|ठेव|शिल्लक|રાખ|બેલેન્સ)|"
                     r"(balance|rakh\w*|keep|बैलेंस|रख|शिल्लक|ठेव|બેલેન્સ|રાખ).{0,25}(nahi|not|zero|नहीं|नाही|નહીં|નથી)|^\W*(zero|kuch nahi|nothing|शून्य|कुछ नहीं|काही नाही|કંઈ નહીં)\W*$", _F)
_HALF = r"(?:(sadhe|saadhe|साढ़े|साडे|સાડા)\s+)?"
_RATE = re.compile(_HALF + r"(\d{1,2}(?:\.\d{1,2})?|[a-z\u0900-\u0AFF]+)\s*(?:%|percent|per ?cent|pratishat|taka|takke|प्रतिशत|फीसदी|परसेंट|टक्के|ટકા)", _F)
_PERIOD = re.compile(r"(\d{1,3}(?:\.\d)?|[a-z\u0900-\u0AFF]+)[\s-]*(years?|yrs?|saal|sal|साल|वर्ष|वर्षे|વર્ષ|months?|mahin\w*|महीन\w*|महिन\w*|મહિન\w*)", _F)
_HEALTH = re.compile(r"\b(health|hospital|medical|mediclaim|ilaaj|ilaj|treatment|bimari|operation|swasthya)\b|हेल्थ|अस्पताल|हॉस्पिटल|इलाज|बीमारी|आरोग्य|रुग्णालय|હેલ્થ|હોસ્પિટલ|સારવાર|આરોગ્ય", _F)
_LIFE = re.compile(r"\b(life|term|family|parivaar|parivar|kuch ho jaye|death|jeevan|bachch\w*|if something happens)\b|लाइफ|टर्म|परिवार|जीवन|कुछ हो जा|कुटुंब|જીવન|પરિવાર|ટર્મ", _F)
_SIP = re.compile(r"\b(sip|mutual|funds?)\b|म्यूचुअल|म्युच्युअल|एसआईपी|મ્યુચ્યુઅલ|એસઆઈપી", _F)
_SHARES = re.compile(r"\b(shares?|stocks?|demat|trading|3.?in.?1|three.?in.?one)\b|शेयर|शेअर|डीमैट|શેર|ડીમેટ", _F)
_LOW_FEE = re.compile(r"\b(low|kam|bina|without|no|free|zero|sasta|less)\b|कम|बिना|सस्ता|कमी|ઓછી|વગર", _F)
_PREMIUM = re.compile(r"\b(premium|high|zyada|best|top|benefits?|fayde|travel)\b|प्रीमियम|ज़्यादा|ज्यादा|फायदे|જાસ્તી|વધારે|પ્રીમિયમ|जास्त", _F)
_SALARY = re.compile(r"\b(salary|income|kamai|kamata|earn|tankhwah|pagaar)\b|सैलरी|वेतन|तनख्वाह|कमाई|पगार|પગાર", _F)


def _number(token: str) -> float | None:
    try:
        return float(token)
    except ValueError:
        return fd_quote.UNITS.get(token.lower())


def _bare(text: str) -> float | None:
    """A number given as the whole answer: a digit anywhere, a number word only at the start ("bata do" is not 2).
    A number with a unit is not one: "20 saal" is not a rate of 20 percent, and "30 lakh" is not 30 years."""
    if _PERIOD.search(text) or fd_quote.amount_in(text):
        return None
    if m := re.search(r"(?<![\d,.])\d{1,2}(?:\.\d{1,2})?(?![\d,])", text):
        return float(m.group())
    m = re.match(r"\W*" + _HALF + r"([a-z\u0900-\u0AFF]+)", text.lower())
    v = _number(m.group(2)) if m and len(text.split()) <= 4 else None
    return v + 0.5 if v is not None and m.group(1) else v


def rate_in(text: str, bare: bool = False) -> float | None:
    m = _RATE.search(text)
    v = _number(m.group(2)) if m else None
    if v is not None and m.group(1):
        v += 0.5
    if v is None and bare:                       # the answer to "what rate were you told?"
        v = _bare(text)
    return v if v is not None and 1 <= v <= 40 else None


def years_in(text: str) -> float | None:
    if (term := fd_quote.term_in(text)) and term[0] and not term[1]:      # "2 saal 6 mahine" is two and a half years
        return term[0] / 12 if term[0] <= 360 else None
    m = _PERIOD.search(text)
    v = _number(m.group(1)) if m else None
    if v is None:
        return None
    years = v / 12 if re.match(r"m|मह|મહ", m.group(2), _F) else v
    return years if 0 < years <= 30 else None


def read(sid: str, text: str, waiting: str | None = None) -> dict:
    """The facts this specialist can use from one sentence. `waiting` is the fact it asked for last."""
    f: dict = {}
    if _SKIP.search(text):
        f["skip"] = True
    amount = fd_quote.amount_in(text)
    if sid in ("savings", "business"):
        if _LITTLE.search(text):
            f["keep"] = 0
        elif amount and not _SALARY.search(text) and (waiting == "keep" or re.search(r"rakh|keep|maintain|रख|ठेव|રાખ", text, _F)):
            f["keep"] = amount
        elif waiting == "keep" and (m := re.search(r"(?<!\d)\d{1,3}(?!\d)", text)):
            f["keep"] = int(m.group())
    elif sid in ("home_loan", "loans"):
        if amount:
            f["amount"] = amount
        if (rate := rate_in(text, waiting == "rate")) is not None:
            f["rate"] = rate
        years = years_in(text)
        if years is None and waiting == "years" and not f.get("rate"):
            years = n if (n := _bare(text)) and n <= 30 else None
        if years:
            f["years"] = years
    elif sid == "deposits":
        if amount:
            f["amount"] = amount
        term = fd_quote.term_in(text if not text.strip(" .").isdigit() or waiting != "years" else f"{text.strip(' .')} saal")
        if term is not None:
            f["years"], f["term"] = term[0] / 12 + term[1] / 365, term
        if fd_quote.senior_in(text):
            f["senior"] = True
    elif sid == "insurance":
        kind = "health" if _HEALTH.search(text) else "life" if _LIFE.search(text) else None
        if kind:
            f["cover"] = kind
    elif sid == "investments":
        route = "sip" if _SIP.search(text) else "shares" if _SHARES.search(text) else None
        if route:
            f["route"] = route
    elif sid == "credit_card":
        if re.search(r"\b(pakka|guarantee\w*|approve\w*|mil ja\w*)\b|पक्का|मिल जा", text, _F):
            f["promise"] = f["skip"] = True
        elif waiting or re.search(r"\bfees?\b", text, _F):
            fee = "low" if _LOW_FEE.search(text) else "high" if _PREMIUM.search(text) else None
            if fee:
                f["fee"] = fee
    return f


def rupees(value) -> int | None:
    """A figure as a card stores it: "25,000", "1 lakh"."""
    text = str(value)
    return fd_quote.amount_in(text) or (int(text) if text.isdigit() else None)


def fits(card: dict, names: tuple[tuple[str, str], ...], keep: int) -> tuple[str, int] | None:
    """The account with the highest average balance the caller can keep, from the approved card's own figures."""
    value = card.get("value")
    if not isinstance(value, dict):
        return None
    options = [(name, need) for key, name in names if (need := rupees(value.get(key, ""))) and need <= keep]
    return max(options, key=lambda o: o[1]) if options else None


SAVINGS = (("vikaas", "vikaas"), ("value_u", "value"), ("platinum", "platinum"), ("royale", "royale"))
CURRENT = (("basic", "basic"), ("platinum", "platinum_business"), ("royale", "royale_business"))
# the approved cards a loan playbook speaks first, by what the caller named
LOAN_CARDS = ((r"\bgold\b|\bson[ae]\b|गोल्ड|सोन|ગોલ્ડ|સોન", ("gold_loan",)),
              (r"\bpersonal\b|पर्सनल|પર્સનલ", ("personal_loan_rate", "personal_loan_basics", "personal_loan")),
              (r"\b(car|bike|scooty|scooter|gaadi|gadi|vehicle|two.?wheeler)\b|कार|बाइक|गाड़ी|गाडी|કાર|બાઇક|ગાડી", ("vehicle_loan", "vehicle_loan_rate")))
BY_WEIGHT = re.compile(r"\b\d+\s*(gram|gm|g|tola)\w*\b|ग्राम|तोला|ગ્રામ|તોલા", _F)
PICK = re.compile(r"\b(best|sabse|zyada return|highest|konsa|kaunsa|which|top|safe|guarantee\w*|risk\w*)\b|सबसे|कौन ?सा|सुरक्षित|कोणता|કયો|સૌથી", _F)

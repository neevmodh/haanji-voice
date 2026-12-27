"""Questions that name a product and what they want to know about it, whatever words lie between.

The search in `store.py` compares sentences with the cards' own phrases. That works for the phrases somebody wrote down, and
fails for the next caller: "15 din ki fd ka rate" got the one-year rate, "interest if I don't pay my credit card in full"
got a fixed deposit. A route says it as two ideas (product and question) in every language, and names the one card about it.
A route never writes an answer. When the knowledge file has no such card, the search goes on as before; `NO_CARD` means
the bank's file covers a neighbour of this question and not the question, so the honest answer is "I don't know"."""
from __future__ import annotations

import re

NO_CARD = "-"
_F = re.I
_FD = r"(\bfds?\b|\bfixed deposits?\b|\bdeposits?\b|एफ ?डी|मुदत ठेव|फिक्स्ड डिपॉ|એફ ?ડી|ફિક્સ્ડ ડિપોઝિટ)"
_ACCOUNT = r"(\baccounts?\b|\bkhat[ae]\b|\bsavings?\b|खात|अकाउंट|ખાત|એકાઉન્ટ)"
_CREDIT = r"(\bcredit card\b|\bcard (ka )?bill\b|क्रेडिट कार्ड|ક્રેડિટ કાર્ડ)"
_LOAN = r"(\bloans?\b|\bkarz\w*|लोन|कर्ज|ऋण|લોન)"
_COST = r"(\bcharges?\b|\bfees?\b|\bcost\w*|\bkitn[aei]\b|\bhow much\b|शुल्क|फीस|फ़ीस|चार्ज|कितन|किती|ચાર્જ|કેટલ)"
_MONTHS_SHORT = r"\b[1-6] ?(months?|mahin\w*)\b|(?<!\d)[1-6] ?(महीन|महिन|મહિન)"
_DAYS_SHORT = r"\b([7-9]|[1-9]\d|1[0-7]\d) ?-?(days?|din)\b|(?<!\d)([7-9]|[1-9]\d|1[0-7]\d) ?(दिन|दिवस|દિવસ)"
_CHILD = r"(\b(my|mer[aei]|apn[aei]) (\w+ ){0,3}(son|daughter|child|children|kids?|bet[aei]|bachch\w*|bacch\w*)\b|\b\d{1,2} ?-?(year|yr|saal)s?[ -](old|ke|ki|ka) (son|daughter|child|kid|bet[aei]|bachch\w*|bacch\w*)\b|(बेटे|बेटी|बच्च)\S* (के लिए|का)|मुला(साठी|चे)|मुलीसाठी|(દીકરા|દીકરી|બાળક)\S* માટે)"


def _all(*parts: str, no: str = r"(?!)") -> tuple[tuple[re.Pattern, ...], re.Pattern]:
    return tuple(re.compile(p, _F) for p in parts), re.compile(no, _F)


# (what the sentence must hold, what it must not; the card). The first match wins.
_ROUTES: list[tuple[tuple, str]] = [
    (_all(r"\b(repo|crr|slr) rate\b|रेपो रेट|રેપો રેટ"), NO_CARD),                              # the RBI's own rates
    (_all(r"\b(interest|tds|balance) certificate\b"), NO_CARD),
    (_all(_CREDIT, r"\b(foreign|international|forex|abroad|videsh|currency)\b|विदेश|વિદેશ", no=r"\b(off|band|chalu|enable\w*|disable\w*)\b"), "credit_card_forex"),
    (_all(_CREDIT, r"\b(interest|byaj|penalty|late|revolving|cash (nika\w*|withdraw\w*|advance))\b|ब्याज|जुर्मान|लेट|व्याज|વ્યાજ",
          no=r"\bannual\b|\bemi\b|\bzenith\b"), "credit_card_charges"),
    (_all(r"\b(card|debit)\b", r"\b(charges?|fees?|cost\w*|markup)\b", r"\b(abroad|foreign|international|videsh|overseas)\b", no=r"\b(credit|annual)\b"), "debit_card_forex"),
    (_all(r"\b(lost|new|naya|replac\w*|damaged?|duplicate|dusra|doosra|block)\b", r"\bcard\b", r"\b(charges?|fees?|cost\w*)\b", no=r"\bcredit\b|\bannual\b|\bsaal"), "debit_card_fees"),
    (_all(_ACCOUNT, r"\bdebit card\b", r"\b(comes?|free|with|saath|milta|milega|get)\b", no=r"\b(my|mera|lounge|fees?|charges?|link\w*)\b"), "debit_card_by_account"),
    (_all(_ACCOUNT, r"\b(documents?|kagaz\w*|papers?|kyc)\b|दस्तावेज|कागज|कागदपत्र|દસ્તાવેજ", no=_LOAN + r"|\b(current|business|nri|nre|nro|my|mera|mere|update)\b"), "account_opening_documents"),
    (_all(_CHILD, _ACCOUNT, no=r"\b(balance|statement|transaction)\b|\b(hoon|hun|hu)\b|बैलेंस"), "kids_savings"),
    (_all(r"\b(bina|without|no|zero)\b|बिना|बगैर", r"\bbalance\b|बैलेंस", _ACCOUNT, no=r"\b(my|mera|mere|kitna|current|business)\b"), "savings_zero_balance"),
    (_all(r"\b(women|woman|mahila|ladies)\b|महिला|મહિલા", _ACCOUNT, no=_LOAN), "women_savings"),
    (_all(r"\b(nri|nre|nro)\b|एनआरआई|એનઆરઆઈ", _FD), "nri_deposits"),
    (_all(r"\b(nri|nre|nro)\b|एनआरआई|એનઆરઆઈ", _ACCOUNT, no=r"\b(interest|rate|platinum|royale|world|premium|minimum)\b"), "nri_savings"),
    (_all(_FD, _DAYS_SHORT + "|" + _MONTHS_SHORT, no=r"\b(my|mera|meri|mere|saal|years?|premature|break|tod\w*|matur\w*|nr[eio]|recurring)\b|मेर[ाीे]|साल|वर्ष|વર્ષ|\bfcnr\b|\bdollar"), "fd_rate_short"),
    (_all(r"\bsenior\b|वरिष्ठ|सीनियर|સિનિયર|ज्येष्ठ", r"\bemis?\b|ईएमआई|किस्त|ઈએમઆઈ|हप्ता", no=_FD), NO_CARD),        # no approved card about it
    (_all(_LOAN, r"\b(against|on|par|pe)\b.{0,12}" + _FD), "fd_premature"),          # the card about an overdraft on a deposit
    (_all(_FD, r"\b(online|how|kaise)\b|कैसे|ऑनलाइन|कशी|કેવી રીતે", r"\b(open|start|book|kar\w*|khol\w*)\b|कर|खोल|उघड|ખોલ", no=r"\b(break|tod\w*|close|premature|renew)\b|तोड़"), "fd_basics"),
    (_all(r"\bsenior\b|वरिष्ठ|सीनियर|સિનિયર", r"\b(2|two|do) (years?|saal)\b|(दो|2) साल|(બે|2) વર્ષ|(दोन|2) वर्ष"), "fd_rate_general_2y"),
    (_all(r"\bsenior\b|वरिष्ठ|सीनियर|સિનિયર", r"\b(3|three|teen) (years?|saal)\b|(तीन|3) साल|(ત્રણ|3) વર્ષ|(तीन|3) वर्ष"), "fd_rate_general_3y"),
    (_all(r"\b(paisa|paise|money|funds?)\b|पैस", r"\b(chahiye|need)\b|चाहिए", r"\b(ghar|house|home|flat)\b|घर"), "home_loan_rate"),
    (_all(r"\b(paisa|paise|money|funds?)\b|पैस", r"\b(chahiye|need)\b|चाहिए", r"\b(shaadi|shadi|wedding|marriage|medical|emergency|travel|trip)\b|शादी"), "personal_loan_rate"),
    (_all(r"\b(gold|sona|sone|tola)\b|सोन[ाेे]|गोल्ड|સોન|ગોલ્ડ", _LOAN + r"|\b(gram|gm|tola)\b|ग्राम|ગ્રામ"), "gold_loan"),
    (_all(r"\b(scooty|scooter|bike|two.?wheeler|car|gaadi|gadi)\b", _LOAN, r"\b(ke liye|for|chahiye|need|want|milega|possible)\b", no=r"\b(my|mera|meri|mere|against|emi|par|pe)\b"), "vehicle_loan"),
    (_all(r"गृह ?कर्ज", r"व्याज|दर"), "home_loan_rate"),
    (_all(_LOAN, r"\b(pre-?pay\w*|foreclos\w*|(close|closing|band) .{0,12}(early|jaldi)|(early|jaldi) (close|band|closure))\b", no=r"\b(home|gold|vehicle|car|business|amount)\b"), "personal_loan_foreclosure"),
    (_all(r"\b(rtgs|neft|imps)\b", _COST), "faq_transfer_charges"),
    *[(_all(rf"\b{name}\b", r"\b(minimum|average|amb|required?|maintain|rakhna|rakhni)\b", r"\b(balance|amb)\b", no=r"\bmy\b|\bmera\b|\bmere\b|\bcurrent\b|\bbusiness\b|\bworld\b"), f"{name}_savings")
      for name in ("royale", "platinum", "vikaas")],
    (_all(r"\b(average|minimum)\b.{0,12}\bbalance\b", r"\b(penalty|below|kam ho)\b"), "savings_variants"),
]
_CRORE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:crores?|करोड़|करोड|कोटी|કરોડ)", _F)


def card_for(query: str) -> str | None:
    """The id of the card this question is about, `NO_CARD`, or None when no route says."""
    q = query.replace("’", "'")
    if re.search(_FD, q, _F) and (m := _CRORE.search(q)) and not re.search(r"\b(my|mera|meri|mere|nr[eio])\b", q, _F):
        return "fd_bulk" if 1 <= float(m[1]) < 3 else NO_CARD          # the approved sheet stops below 3 crore
    return next((card for (need, no), card in _ROUTES if all(p.search(q) for p in need) and not no.search(q)), None)


OTHER_BANK = re.compile(r"\b(hdfc|sbi|icici|axis bank|kotak|pnb|canara|yes bank|idfc|indusind|bank of baroda|bob|union bank|bandhan|equitas|ujjivan|bajaj|muthoot|post office|paytm)\b|एचडीएफसी|एसबीआई|आईसीआईसीआई|એચડીએફસી|એસબીઆઈ", _F)
_ABOUT_OFFER = re.compile(_FD + r"|\b(milta|milti|compare\w*|rates?|interest|byaj|charges?|fees?|offer\w*|pays?|better|accha|achha)\b|ब्याज|दर|व्याज|વ્યાજ|રેટ|रेट", _F)
_MOVE = re.compile(r"\b(transfer|takeover|take over|shift|move|switch|from)\b|ट्रांसफर", _F)


def about_another_bank(query: str) -> bool:
    """What another bank pays or charges: HaanJi has no approved source for that, and AU's own rate would answer a different
    question. Money sent to or from that bank, and moving a loan here, are the caller's own business."""
    return bool(OTHER_BANK.search(query) and _ABOUT_OFFER.search(query) and not _MOVE.search(query))


# A look-alike below an exact phrase must at least be about the same kind of thing. "World cup" is not Platinum World,
# "not working at the shop" is not a business loan, "part of my card bill" is not a deposit.
_SUBJECT = {
    "deposits": re.compile(_FD + r"|\b(rd|recurring|interest|byaj|returns?|rates?|invest\w*|nivesh|jama|fcnr|dollar|saal ke liye|bach\w*)\b|ब्याज|व्याज|વ્યાજ|आरडी|आवर्ती|જમા|जमा|ठेव|निवेश|બચત|बचत|सेव", _F),
    "loans": re.compile(_LOAN + r"|\b(lon|laon|emi|borrow\w*|finance|udhaar|udhar|lend\w*|credit line|overdraft|working capital|cibil|mortgage)\b|ईएमआई|ઈએમઆઈ|उधार", _F),
    "cards": re.compile(r"\b(cards?|zenith|altura|vetta|lit|ixigo|rupay|visa|lounge|forex|markup)\b|कार्ड|કાર્ડ|लाउंज|લાઉન્જ", _F),
    "insurance": re.compile(r"\b(insur\w*|bima|beema|cover|policy|term|mediclaim|hospital\w*|premium|health|life)\b|बीमा|विमा|इंश्योरेंस|વીમ|हेल्थ", _F),
    "current": re.compile(r"\b(current|business|shop|dukaan|dukan|compan(y|ies)|firm|trad(e|er|ers|ing)|professionals?|vyapar\w*|karobar|dhandha|od|merchant|startup|chalu)\b|"
                          r"चालू|करंट|बिज़नेस|बिजनेस|व्यापार|व्यवसाय|दुकान|ચાલુ|કરંટ|ધંધ|વ્યવસાય|બિઝનેસ|દુકાન", _F),
}
_SUBJECT["eligibility"] = _SUBJECT["loans"]
_NRI = re.compile(r"\b(nr[eio]s?|abroad|overseas|videsh|platinum|royale|premium|foreign)\b|एनआरआई|विदेश|એનઆરઆઈ|વિદેશ", _F)


def same_subject(query: str, card: dict) -> bool:
    if card["id"].startswith("nri_") and card.get("category") == "savings":
        return bool(_NRI.search(query))
    need = _SUBJECT.get(card.get("category", ""))
    return need is None or bool(need.search(query))

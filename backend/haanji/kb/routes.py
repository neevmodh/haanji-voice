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
    (_all(r"\bcompany secretar(y|ies)\b", _ACCOUNT, no=r"\b(current|business|offers?|movie|zomato|bookmyshow)\b"), "professional_programs"),
    (_all(r"\bstudent\b", _ACCOUNT, no=_LOAN), NO_CARD),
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
    (_all(_LOAN, r"\b(against|on|par|pe)\b.{0,12}" + _FD), "fd_overdraft|fd_premature"),          # an overdraft on a deposit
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


# Questions about the bank's own rules that sound like a request about the caller's record: "what happens if I pay my personal
# loan EMI late" is not "show my loan". The card answers them at once, with no identity check and no model.
_IF = r"(\bif\b|\bwhat happens\b|\bagar\b|\bto kya\b|\bkya hoga\b|\b(hone|karne|bharne) par\b|\bpenalty\b|\bcharges?\b|\bfees?\b|अगर|क्या होगा|(करने|होने|भरने) पर|जुर्मान|चार्ज|शुल्क|जर\b|काय होईल|જો\b|શું થશે|ચાર્જ)"
_LATE = r"(\b(late|miss|skip|delay\w*|bounce\w*|overdue)\b|\bder se\b|\b(nahi|na) (bhar|de|pay)\w*|लेट|देर|मिस|नहीं (भर|दे)|उशिर|चुकल|મોડ[ીોું]|ચૂક[ીેા])"
_EMI = r"(\bemis?\b|\bkist\w*|\binstall?ments?\b|\bloan\b|ईएमआई|किस्त|हप्त|લોન|હપ્ત|ઈએમઆઈ)"
_HOW = r"(\bhow\b|\bkaise\b|कैसे|कसा|कसे|कशी|કેવી રીતે|કઈ રીતે)"
_RATE = r"(\b(rate|interest|byaj|percent)\b|ब्याज|व्याज|दर\b|रेट|વ્યાજ|દર\b)"
_ALREADY = r"\b(was i|did i|have i|charged me|kat[aei]? (gaya|hai|liya)|mera kitna|already (paid|charged)|was (any|there|a)|(been|was) (added|charged)|added to|lag[aie] (hai|tha|thi|gaya|gayi))\b|कट गय|कटा है|लग[ाी] (है|था|थी)|लगल|લાગ્યો|લાગી છે"
_HOME = r"(\bhome loans?\b|\bhouse loan\b|होम लोन|गृह ?कर्ज|હોમ લોન)"
_PRODUCT_ROUTES: list[tuple[tuple, str]] = [
    (_all(r"\broyale\b", r"\b(family|wife|husband|parents?|mother|father|parivar|biwi|mummy|papa)\b|परिवार|पत्नी|कुटुंब|પરિવાર"), "royale_family"),
    (_all(r"\b(difference|compare\w*|instead of|vs|versus|better|fark|farak)\b|अंतर|फर्क|फरक|તફાવત|ફરક", r"\b(royale)\b.*\b(platinum|value)\b|\b(platinum|value)\b.*\b(royale|platinum|value)\b", no=r"\bcards?\b|\bworld\b"), "savings_compare"),
    (_all(r"\bmutual funds?\b|म्यूचुअल फंड|म्युच्युअल फंड|મ્યુચ્યુઅલ ફંડ", r"\b(redeem\w*|withdraw\w*|nika\w*|wapas|wapis|take (my |the )?money out)\b|निकाल|वापस|काढ|ઉપાડ|પાછ"), "mutual_fund_redeem"),
    (_all(r"\broyale world\b", r"\b(balance|minimum|need|kitna|kitne)\b|बैलेंस|બેલેન્સ"), "royale_world"),
    (_all(r"\btax\b|टैक्स|ટેક્સ", r"\b(kids?|child|children|son|daughter|bachch\w*|bet[aei])\b|बच्च|મુલા|બાળક", r"\b(account|interest|khat[ae]|byaj)\b|खात|ब्याज|ખાત"), "kids_tax"),
    (_all(_LOAN, _ACCOUNT, r"\bzero[ -]balance\b|ज़ीरो बैलेंस|जीरो बैलेंस|ઝીરો બેલેન્સ", r"\b(car|vehicle|home|house|gaadi)\b|होम|कार|गाड़ी|હોમ|કાર"), "aarambh_savings"),
    (_all(_FD, r"\b(every month|monthly|har mahine|quarterly|auto.?renew\w*|renew\w*)\b|हर महीने|दर महिन|દર મહિને|रिन्यू|રિન્યૂ", no=r"\b(rate|kitna|how much|this|yeh?|meri|mera)\b|यह|मेर[ीा]|\bdeposit (every|monthly)\b|\brecurring\b"), "fd_payout_renewal"),
    (_all(_FD, r"\b(without breaking|(tod\w*|break) (nahi|na|bina)|bina tod\w*|nahi tod\w*|(don't|do not) want to break)\b|तोड़े बिना|बिना तोड़|न मोडता|તોડ્યા વગર|તોડ્યા વિના"), "fd_overdraft"),
    (_all(_HOME, r"\b(shift|transfer|move|switch|renovat\w*|repair|top.?up|plot|construct\w*|banwa\w*)\b|ट्रांसफर|मरम्मत|ટ્રાન્સફર", no=r"\b(emi|outstanding|money|paise)\b"), "home_loan_types"),
    (_all(r"\bpersonal loan\b|पर्सनल लोन|પર્સનલ લોન", r"\b(pay ?off|repay|close|clear|finish|band)\b|बंद|બંધ", r"\b(early|jaldi|before time|pehle|penalty|charges?)\b|जल्दी|पहले|चार्ज|વહેલ"), "personal_loan_foreclosure"),
    (_all(_FD, r"\b(take|get|withdraw)\b.{0,25}\b(out|money)\b|\bwithdraw\w*\b", r"\b(before|early)\b"), "fd_premature"),
    (_all(r"\bgold loan\b|गोल्ड लोन|ગોલ્ડ લોન", r"\b(close|foreclos\w*|band|pay ?off)\b|बंद|બંધ", r"\b(charges?|penalty|fees?)\b|चार्ज|ચાર્જ", no=_ALREADY), "gold_loan_charges"),
    (_all(r"\b(salary|income|earn)\b|वेतन|सैलरी|પગાર", r"\b(which|kaun ?s[aie]|konsa)\b|कौन ?स[ाी]|कोणत|કયું", _ACCOUNT, r"\bsuit\w*\b"), "savings_variants"),
    (_all(r"\bminimum balance\b|मिनिमम बैलेंस|न्यूनतम बैलेंस", r"\b(supposed to|need to|have to|must|required|rakhna|maintain)\b|रखना|रखनी|maintain", no=r"\b(did|have) i\b|मैंने|\bmaine\b|\b(current|business|nri|nre|nro|royale|platinum|value|vikaas|kisan|swadesh|women|senior|digital|kids|ivy|eternity)\b|" + _ALREADY), "savings_variants"),
    (_all(r"\bgold loan\b|गोल्ड लोन|ગોલ્ડ લોન", _HOW, r"\bapply\b|अप्लाई|आवेदन|अर्ज|અરજી"), "gold_loan_documents"),
    (_all(_HOME, r"\btax\b|टैक्स|कर सवलत|ટેક્સ"), "home_loan_repayment"),
    (_all(_LOAN, r"\b(shops?|salon|kirana|dukaa?n|unregistered|not registered|restaurant|dairy|poultry)\b|दुकान|किराणा|દુકાન", no=r"\b(gold|home|car|vehicle|personal|my loan|emi)\b"), "business_loan_eligibility"),
    (_all(r"\b(kisan|farmers?)\b|किसान|शेतकरी|ખેડૂત", _ACCOUNT + r"|\bkhate\b", r"\b(balance|who|eligib\w*|kaun|open|khol\w*|rakhna)\b|बैलेंस|कौन|शिल्लक|બેલેન્સ|કોણ"), "kisan_eligibility"),
    (_all(r"\bkisan\b|किसान|કિસાન", r"\b(fees?|charges?|cost|costs)\b|चार्ज|शुल्क|फीस|फ़ीस|ચાર્જ|ફી"), "kisan_eligibility"),
    (_all(r"\bswadesh\b|स्वदेश|સ્વદેશ", r"\b(balance|minimum|who|eligib\w*|kaun|open|khol\w*|rakhna)\b|बैलेंस|कौन|शिल्लक|બેલેન્સ|કોણ"), "swadesh_eligibility"),
    (_all(r"\bvikaas\b|विकास", _ACCOUNT + r"|\bkhate\b", r"\b(maximum|limit|credit|credited)\b|लिमिट", no=r"\bcredit card\b"), "vikaas_credit_limit"),
    (_all(r"\bvikaas\b|विकास", _ACCOUNT + r"|\bkhate\b", r"\b(cash|charges?|fees?)\b|चार्ज|शुल्क|फीस"), "vikaas_charges"),
    (_all(r"\bbalance\b|बैलेंस|शिल्लक|બેલેન્સ", r"\b(kam|below|less|short\w*|(don't|not|can't|nahi) (maintain|keep|rakh\w*|rakha)|non.?maintenance)\b|कम|ઓછ|कमी", _IF, r"\b(kat\w*|charges?|penalty|happens?|lagega|hoga|fees?)\b|कट|चार्ज|शुल्क|ચાર્જ|જુર્માન",
          no=_ALREADY + r"|\bcurrent\b|\b(zero|no) balance\b"), "balance_shortfall_charge"),
    (_all(r"\b(current|business) account\b|करंट अकाउंट|चालू खात|કરંટ એકાઉન્ટ|ચાલુ ખાત", r"\b(documents?|papers?|kagaz\w*|kyc)\b|दस्तावेज|कागद|कागज|દસ્તાવેજ"), "current_account_documents"),
    (_all(r"\bhealth (insurance|cover|policy)\b|हेल्थ इंश्योरेंस|હેલ્થ ઇન્શ્યોરન્સ", r"\b(more cover|extra cover|top.?up|increase|badha\w*|already have)\b"), "health_top_up"),
    (_all(r"\b(tractors?|trucks?|commercial vehicles?|three.?wheelers?|auto.?rickshaw)\b|ट्रैक्टर|ट्रॅक्टर|ट्रक|ટ્રેક્ટર|ટ્રક", _RATE), "vehicle_loan_other_rates"),
    (_all(r"\b(home|ghar|doorstep)\b|घर|ઘર", r"\b(collect|pick ?up|pick|come|lene|deliver\w*)\b|लेने|घ्यायला|લેવા", r"\b(cash|che(que|ck)s?|paisa|paise)\b|कैश|पैस|પૈસા|ચેક|चेक", no=_LOAN), "doorstep_banking"),
    (_all(r"\bpersonal loan\b|पर्सनल लोन|પર્સનલ લોન", _HOW, r"\b(apply|le|lu|loon|lena|get|milega)\b|अप्लाई|आवेदन|अर्ज|અરજી|लें|ले\b"), "personal_loan_apply"),
    (_all(r"\bnoc\b|\bno objection\b|एनओसी|એનઓસી|\bhypothecation\b", no=r"\b(home|personal|gold|business)\b"), "vehicle_loan_closure"),
    (_all(_EMI, _LATE, _IF, no=_ALREADY + r"|\bbalance\b|\bdue date\b|\b(na|not) (ho|to)\b|\bcredit card\b|क्रेडिट|ક્રેડિટ|\bcard\b"), "loan_late_payment"),
    (_all(r"\bnre\b|एनआरई|એનઆરઈ", r"\bnro\b|एनआरओ|એનઆરઓ", r"\b(difference|fark|farak|vs|versus|better)\b|फर्क|अंतर|फरक|તફાવત|ફરક"), "nre_nro_difference"),
    (_all(r"\bnr[ieo]\b|एनआरआई|એનઆરઆઈ", r"\b(brother|sister|father|mother|wife|husband|family|operate|mandate|bhai)\b|भाई|परिवार|ભાઈ", _ACCOUNT), "nri_mandate_holder"),
]
# the same after the caller's own record was read out: "can I break it early?", "and if I pay late?"
_AFTER = {
    "deposit": [(_all(r"\b(loan|overdraft|borrow)\b|लोन|कर्ज|લોન", r"\b(it|this|that|is|us|uspe|ispe|against|par|pe)\b|इस|उस|यावर|આના|એના"), "fd_overdraft|fd_premature"),
                (_all(r"\b(break|tod\w*|tud\w*|withdraw|close|premature\w*|early|beech mein|pehle)\b|तोड़|मोड|तुड़|તોડ|વહેલ|जल्दी", no=r"\bmatur\w*|\bkab\b|\bwhen\b|\bhow much\b|\bkitn\w*|कितन|किती|કેટલ|\b(yes|haan)\b"), "fd_premature")],
    "loan": [(_all(_LATE, no=_ALREADY), "loan_late_payment")],
    "card": [(_all(_LATE, no=_ALREADY), "credit_card_charges")],
}


def product_for(query: str, after: str = "") -> str | None:
    """The card about the bank's own rule this question asks for, or None. `after`: whose record was read out just before
    ("deposit", "loan", "card"), for a question that only says "it"."""
    q = query.replace("’", "'")
    if len(q.split()) > 26:
        return None
    routes_ = [*_PRODUCT_ROUTES, *(_AFTER.get(after, ()) if len(q.split()) <= 12 else ())]
    return next((card for (need, no), card in routes_ if all(p.search(q) for p in need) and not no.search(q)), None)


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

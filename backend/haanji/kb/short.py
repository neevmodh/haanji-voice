"""The one fact a caller asked for, in one sentence, instead of the whole approved card.

"What is the annual fee of the Zenith Plus card?" is answered with that fee, not with every card's. Each entry names an
approved card, the words that ask for one of its facts, and that fact. The figures always come from the card itself, so a
short answer can say nothing the full one does not. When no entry fits, the full card is read as before."""
from __future__ import annotations

import re

_F = re.I
# what speech-to-text makes of the card names on a phone line ("Genis Plus", "Janit Plus", "Genit Plus" on 25 December)
_MISHEARD = [(re.compile(p, _F), r) for p, r in (
    (r"\b(z|j|g|s)[aei]n+[aei](th?|ts?|s|d|ck?)h?e?\b(?= (plus|card|credit)\b)", "zenith"), (r"\bzenith ?\+", "zenith plus"),
    (r"\b[zjgs][aeiy]{1,2}[nlmr]{1,2}[aeiy]{1,2}(?:[a-z]{1,2})?\b(?= plus\b(?: (?:credit|card)\b|\W*$))", "zenith"),       # "Gelip Plus", 29 December
    (r"(ज़|ज़|ज|झ)[ेै]न[िी][थतटस]", "zenith"), (r"[ઝજ][ેૅ]નિ[થટસ]", "zenith"), (r"(?<=zenith )(प्लस|પ્લસ)", "plus"),
    (r"\b(coal|cold|goal|gol|coll?)\b(?= loan\b)", "gold"),
    (r"\b(al+t(u|oo|o)r+a|alto ra)\b|अल्टूरा|ऑल्टुरा|आल्टुरा", "altura"), (r"(?<=altura )(प्लस|પ્લસ)", "plus"),
    (r"\b(vet+a|weta)(?= (card|credit))|वेट्टा", "vetta"), (r"\broyal\b(?! (challenge|enfield))|रॉयल|રોયલ", "royale"), (r"प्लैटिनम|प्लेटिनम|પ્લેટિનમ", "platinum"))]


def heard(text: str) -> str:
    """The sentence with misheard product names put right. Only used to look things up, never shown."""
    for pat, name in _MISHEARD:
        text = pat.sub(name, text)
    return text


_FEE = r"\b(annual|yearly|joining|saalana|salana|fees?|charges?|cost|price)\b|सालाना|फीस|फ़ीस|शुल्क|चार्ज|वार्षिक|फी(?![क-ह])|ફી|ચાર્જ|વાર્ષિક"
_RATE = r"\b(interest|rates?|byaj|percent)\b|ब्याज|व्याज|વ્યાજ|दर\b|रेट|इंटरेस्ट|દર|રેટ"
_AMB = r"\b(amb|a\.?m\.?b|minimum|average|maintain|kam se kam|balance)\b|न्यूनतम|मिनिमम|बैलेंस|शिल्लक|બેલેન્સ|ન્યૂનતમ"
_LOUNGE = r"\blounge\b|लाउंज|લાઉન્જ"
_LOCKER = r"\blockers?\b|लॉकर|લોકર"
_SENIOR = r"\bsenior\b|बुजुर्ग|वरिष्ठ|सीनियर|સિનિયર|ज्येष्ठ|\b(dadi|dada|nani|nana)\b"
_NONE = r"(?!)"

# shapes of a sentence: {n} is what was asked about, {v} the approved figure
_SAY = {
    "fee": ("The annual fee for {n} is ₹{v}.", "{n} ki saalana fee ₹{v} hai.", "{n} की सालाना फ़ीस ₹{v} है।", "{n} ची वार्षिक फी ₹{v} आहे.", "{n} ની વાર્ષિક ફી ₹{v} છે."),
    "fee_tax": ("The annual fee for {n} is ₹{v} plus tax.", "{n} ki saalana fee ₹{v} plus tax hai.", "{n} की सालाना फ़ीस ₹{v} और टैक्स है।", "{n} ची वार्षिक फी ₹{v} अधिक कर आहे.", "{n} ની વાર્ષિક ફી ₹{v} વત્તા ટેક્સ છે."),
    "amb": ("{n} needs an average monthly balance of ₹{v}.", "{n} mein ₹{v} ka average monthly balance chahiye.", "{n} में ₹{v} का औसत मासिक बैलेंस चाहिए।", "{n} मध्ये ₹{v} सरासरी मासिक शिल्लक हवी.", "{n} માં ₹{v} સરેરાશ માસિક બેલેન્સ જોઈએ."),
    "is": ("{n} is ₹{v}.", "{n} ₹{v} hai.", "{n} ₹{v} है।", "{n} ₹{v} आहे.", "{n} ₹{v} છે."),
    "pct": ("{n} is {v} percent.", "{n} {v} percent hai.", "{n} {v} प्रतिशत है।", "{n} {v} टक्के आहे.", "{n} {v} ટકા છે."),
    "rate": ("{n} earns {v} percent a year.", "{n} par {v} percent saalana byaj milta hai.", "{n} पर {v} प्रतिशत सालाना ब्याज मिलता है।", "{n} वर वार्षिक {v} टक्के व्याज मिळते.", "{n} પર વાર્ષિક {v} ટકા વ્યાજ મળે છે."),
    "upto": ("Interest on {n} goes up to {v} percent a year, depending on your profile.", "{n} ka byaj aapki profile ke hisaab se {v} percent saalana tak hai.", "{n} का ब्याज आपकी प्रोफ़ाइल के हिसाब से {v} प्रतिशत सालाना तक है।", "{n} चे व्याज तुमच्या प्रोफाइलनुसार वार्षिक {v} टक्क्यांपर्यंत आहे.", "{n} નું વ્યાજ આપની પ્રોફાઇલ પ્રમાણે વાર્ષિક {v} ટકા સુધી છે."),
}
_LANGS = ("en", "hinglish", "hi", "mr", "gu")


def _n(en: str, hinglish: str | None = None, hi: str | None = None, mr: str | None = None, gu: str | None = None) -> tuple:
    return (en, hinglish or en, hi or hinglish or en, mr or hi or hinglish or en, gu or hinglish or en)


def _own(en, hinglish, hi, mr=None, gu=None) -> tuple:
    return (en, hinglish, hi, mr or hi, gu or hi)


_CC_NO = r"\b(interest|revolving|forex|foreign|markup|cash|late|overlimit|abroad|international)\b|ब्याज|विदेश"
_FEES = [("altura plus", "altura_plus", "Altura Plus card"), ("altura", "altura", "Altura card"), ("vetta", "vetta", "Vetta card")]

# (cards it is on, words that must be there, words that must not, shape or own sentence, name, field)
_FACTS: list[tuple] = [
    # credit cards
    (("zenith_plus_card",), (r"zenith plus", r"forex|foreign|markup|abroad|videsh|विदेश"), _NONE, "pct", _n("The foreign currency markup on the Zenith Plus card", "Zenith Plus card par foreign currency markup", "Zenith Plus कार्ड पर विदेशी मुद्रा मार्कअप", "Zenith Plus कार्डवर परकीय चलन मार्कअप", "Zenith Plus કાર્ડ પર ફોરેન કરન્સી માર્કઅપ"), "forex"),
    (("zenith_plus_card", "credit_card_fees"), (r"zenith plus", _FEE + r"|kitn|how much"), _CC_NO, "fee_tax", _n("the Zenith Plus credit card", "Zenith Plus credit card", "Zenith Plus क्रेडिट कार्ड", "Zenith Plus क्रेडिट कार्ड", "Zenith Plus ક્રેડિટ કાર્ડ"), ("fee", "zenith_plus")),
    (("zenith_plus_card", "credit_card_fees"), (r"zenith(?! plus)", _FEE + r"|kitn|how much"), _CC_NO + r"|zenith plus", "fee", _n("the Zenith credit card", "Zenith credit card", "Zenith क्रेडिट कार्ड", "Zenith क्रेडिट कार्ड", "Zenith ક્રેડિટ કાર્ડ"), ("zenith",)),
    *[(("credit_card_fees",), (name, _FEE + r"|kitn|how much"), _CC_NO, "fee", _n("the " + label, label, label.replace("card", "कार्ड"), label.replace("card", "कार्ड"), label.replace("card", "કાર્ડ")), key) for name, key, label in _FEES],
    (("credit_card_fees",), (r"\b(lit|ixigo)\b",), _CC_NO, _own("That card is lifetime free, with no annual fee.", "Yeh card lifetime free hai, koi saalana fee nahi.", "यह कार्ड लाइफ़टाइम फ़्री है, कोई सालाना फ़ीस नहीं।", "हे कार्ड लाइफटाइम फ्री आहे, वार्षिक फी नाही.", "આ કાર્ડ લાઇફટાઇમ ફ્રી છે, કોઈ વાર્ષિક ફી નથી."), None, None),
    (("credit_card_fees",), (_FEE,), _CC_NO + r"|\b(all|list|every|sab|saare|which|cheapest|lowest|sasta|compare|kaun)\b", _own("It depends on the card, from ₹{altura} to ₹{zenith} a year. Which card do you want to know about?", "Card ke hisaab se saalana ₹{altura} se ₹{zenith} tak hai. Aapko kaunse card ki fee jaanni hai?", "कार्ड के हिसाब से सालाना ₹{altura} से ₹{zenith} तक है। आपको कौन से कार्ड की फ़ीस जाननी है?", "कार्डनुसार वार्षिक ₹{altura} ते ₹{zenith} आहे. आपल्याला कोणत्या कार्डची फी हवी आहे?", "કાર્ડ પ્રમાણે વાર્ષિક ₹{altura} થી ₹{zenith} સુધી છે. આપને કયા કાર્ડની ફી જાણવી છે?"), None, None),
    (("credit_card_charges",), (r"\blate\b|लेट|देर|der se|उशिर|મોડ",), _NONE, _own("The late payment charge is {late} percent of the total due, from ₹{late_min} to ₹{late_max}.", "Late payment charge total due ka {late} percent hai, ₹{late_min} se ₹{late_max} tak.", "देर से भुगतान का शुल्क कुल बकाया का {late} प्रतिशत है, ₹{late_min} से ₹{late_max} तक।", "उशिरा पेमेंटचे शुल्क एकूण थकबाकीच्या {late} टक्के आहे, ₹{late_min} ते ₹{late_max}.", "મોડી ચુકવણીનો ચાર્જ કુલ બાકીના {late} ટકા છે, ₹{late_min} થી ₹{late_max} સુધી."), None, None),
    (("credit_card_charges",), (r"\bcash\b|कैश|नकद|કેશ|રોકડ",), _NONE, _own("Cash withdrawal on a credit card costs {cash} percent or ₹{cash_min}, whichever is higher. It is free on Zenith Plus and Traverse (NRI).", "Credit card se cash nikalne par {cash} percent ya ₹{cash_min} lagta hai, jo zyada ho. Zenith Plus aur Traverse (NRI) par yeh free hai.", "क्रेडिट कार्ड से नकद निकालने पर {cash} प्रतिशत या ₹{cash_min} लगता है, जो ज़्यादा हो। Zenith Plus और Traverse (NRI) पर यह मुफ़्त है।", "क्रेडिट कार्डने रोख काढल्यास {cash} टक्के किंवा ₹{cash_min}, जे जास्त असेल ते लागते. Zenith Plus आणि Traverse (NRI) वर हे मोफत आहे.", "ક્રેડિટ કાર્ડથી રોકડ ઉપાડવા પર {cash} ટકા અથવા ₹{cash_min}, જે વધુ હોય તે લાગે છે. Zenith Plus અને Traverse (NRI) પર આ મફત છે."), None, None),
    (("credit_card_charges",), (_RATE + r"|revolv|part|minimum",), _NONE, _own("On most cards, unpaid dues are charged {rev} percent a month, which is {rev_pa} percent a year.", "Zyada tar cards par baaki rakam par {rev} percent mahina byaj lagta hai, yaani {rev_pa} percent saalana.", "ज़्यादातर कार्ड पर बकाया रकम पर {rev} प्रतिशत महीना ब्याज लगता है, यानी {rev_pa} प्रतिशत सालाना।", "बहुतेक कार्डांवर थकबाकीवर महिन्याला {rev} टक्के व्याज लागते, म्हणजे वार्षिक {rev_pa} टक्के.", "મોટાભાગના કાર્ડ પર બાકી રકમ પર મહિને {rev} ટકા વ્યાજ લાગે છે, એટલે વાર્ષિક {rev_pa} ટકા."), None, None),
    *[(("credit_card_other_fees",), (words,), no, "fee", _n("the " + label, label, label.replace("card", "कार्ड"), label.replace("card", "कार्ड"), label.replace("card", "કાર્ડ")), key) for words, no, label, key in (
        (r"\bxcite (ace|ultra)\b", _NONE, "Xcite Ace or Ultra card", "xa"), (r"\bxcite\b", r"\b(ace|ultra)\b", "Xcite card", "x"),
        (r"\babc pro\b", _NONE, "ABC Pro card", "pro"), (r"\btraverse\b", _NONE, "Traverse card", "tr"), (r"\bspont\b", _NONE, "SPONT card", "sp"))],
    # debit cards
    (("debit_card_fees",), (r"\b(replac\w*|duplicate|damaged?|lost|toot|naya|new)\b|नया|नवीन|નવું",), _NONE, "is", _n("A replacement debit card", "Naya replacement card", "नया रिप्लेसमेंट कार्ड", "नवीन रिप्लेसमेंट कार्ड", "નવું રિપ્લેસમેન્ટ કાર્ડ"), "replace"),
    (("debit_card_fees",), (r"\bclassic\b|क्लासिक",), _NONE, "fee", _n("the RuPay Classic debit card", "RuPay Classic debit card", "RuPay Classic डेबिट कार्ड", None, "RuPay Classic ડેબિટ કાર્ડ"), "classic"),
    (("debit_card_fees",), (r"\bplatinum\b",), _NONE, "fee", _n("the Platinum debit card", "Platinum debit card", "Platinum डेबिट कार्ड", None, "Platinum ડેબિટ કાર્ડ"), "platinum"),
    (("debit_card_fees",), (r"\broyale\b",), _NONE, "fee", _n("the Royale debit card", "Royale debit card", "Royale डेबिट कार्ड", None, "Royale ડેબિટ કાર્ડ"), "royale"),
    # what must be kept in an account
    (("royale_savings",), (_AMB,), _LOUNGE + "|" + _LOCKER, "amb", _n("The Royale Savings Account", "Royale Savings Account", "Royale सेविंग्स खाते", "Royale सेव्हिंग्स खात्या", "Royale સેવિંગ્સ ખાતા"), "amb"),
    (("platinum_savings",), (_AMB,), _LOUNGE + "|" + _LOCKER, "amb", _n("The Platinum Savings Account", "Platinum Savings Account", "Platinum सेविंग्स खाते", "Platinum सेव्हिंग्स खात्या", "Platinum સેવિંગ્સ ખાતા"), "amb"),
    (("value_savings",), (_AMB,), _LOCKER, _own("The Value Savings Account needs an average monthly balance of ₹{urban} in urban branches, or ₹{core} in core branches.", "Value Savings Account mein urban branch par ₹{urban}, ya core branch par ₹{core} ka average monthly balance chahiye.", "Value सेविंग्स खाते में शहरी शाखा पर ₹{urban}, या कोर शाखा पर ₹{core} का औसत मासिक बैलेंस चाहिए।", "Value सेव्हिंग्स खात्यात शहरी शाखेत ₹{urban}, किंवा कोअर शाखेत ₹{core} सरासरी मासिक शिल्लक हवी.", "Value સેવિંગ્સ ખાતામાં શહેરી શાખામાં ₹{urban}, અથવા કોર શાખામાં ₹{core} સરેરાશ માસિક બેલેન્સ જોઈએ."), None, None),
    (("royale_savings", "platinum_savings"), (_LOCKER,), _AMB, "pct", _n("The locker rent discount", "Locker rent par chhoot", "लॉकर किराये पर छूट", "लॉकर भाड्यावर सूट", "લોકર ભાડા પર છૂટ"), "locker"),
    (("platinum_savings",), (_FEE,), _AMB, "fee", _n("the Platinum Debit Card with this account", "is account ke Platinum Debit Card", "इस खाते के Platinum डेबिट कार्ड", "या खात्याच्या Platinum डेबिट कार्ड", "આ ખાતાના Platinum ડેબિટ કાર્ડ"), "fee"),
    # savings interest
    (("savings_interest_rate",), (r"\b(high\w*|best|most|max\w*|sabse|zyada|jyada|more)\b|ज़्यादा|ज्यादा|सबसे|जास्त|વધુ|સૌથી",), _NONE, _own("The part of your savings above ₹{up3} lakh earns {r4} percent a year, and the part above ₹{up4} crore earns {r5} percent.", "Savings mein ₹{up3} lakh se upar ki rakam par {r4} percent, aur ₹{up4} crore se upar {r5} percent saalana byaj milta hai.", "सेविंग्स में ₹{up3} लाख से ऊपर की रकम पर {r4} प्रतिशत, और ₹{up4} करोड़ से ऊपर {r5} प्रतिशत सालाना ब्याज मिलता है।", "सेव्हिंग्समधील ₹{up3} लाखांवरील रकमेवर वार्षिक {r4} टक्के, आणि ₹{up4} कोटींवरील रकमेवर {r5} टक्के व्याज मिळते.", "સેવિંગ્સમાં ₹{up3} લાખથી ઉપરની રકમ પર વાર્ષિક {r4} ટકા, અને ₹{up4} કરોડથી ઉપરની રકમ પર {r5} ટકા વ્યાજ મળે છે."), None, None),
    # fixed deposits: the tenure asked for, for the person it is for
    (("fd_rate_general_1y",), (), _SENIOR, "rate", _n("A 1 year fixed deposit", "1 saal ke FD", "1 साल की एफडी", "1 वर्षाच्या एफडी", "1 વર્ષની એફડી"), "exact"),
    (("fd_rate_senior_1y",), (), _NONE, "rate", _n("For senior citizens, a 1 year fixed deposit", "Senior citizens ko 1 saal ke FD", "वरिष्ठ नागरिकों को 1 साल की एफडी", "ज्येष्ठ नागरिकांना 1 वर्षाच्या एफडी", "સિનિયર સિટીઝનને 1 વર્ષની એફડી"), "exact"),
    (("fd_rate_general_2y",), (_SENIOR,), _NONE, "rate", _n("For senior citizens, a 2 year fixed deposit", "Senior citizens ko 2 saal ke FD", "वरिष्ठ नागरिकों को 2 साल की एफडी", "ज्येष्ठ नागरिकांना 2 वर्षांच्या एफडी", "સિનિયર સિટીઝનને 2 વર્ષની એફડી"), "senior"),
    (("fd_rate_general_2y",), (), _SENIOR, "rate", _n("A 2 year fixed deposit", "2 saal ke FD", "2 साल की एफडी", "2 वर्षांच्या एफडी", "2 વર્ષની એફડી"), "exact"),
    (("fd_rate_general_3y",), (r"\b(3|three|teen|tin|36)\b|तीन|ત્રણ", _SENIOR), _NONE, "rate", _n("For senior citizens, a 3 year fixed deposit", "Senior citizens ko 3 saal ke FD", "वरिष्ठ नागरिकों को 3 साल की एफडी", "ज्येष्ठ नागरिकांना 3 वर्षांच्या एफडी", "સિનિયર સિટીઝનને 3 વર્ષની એફડી"), "senior"),
    (("fd_rate_general_3y",), (r"\b(3|three|teen|tin|36)\b|तीन|ત્રણ",), _SENIOR, "rate", _n("A 3 year fixed deposit", "3 saal ke FD", "3 साल की एफडी", "3 वर्षांच्या एफडी", "3 વર્ષની એફડી"), "rate"),
    (("fd_rate_short",), (r"\b(6|six|chhe|che|chah) ?(months?|mahin\w*)|(6|छह|छः|सहा|છ) ?(महीन|महिन|મહિન)",), _SENIOR, "rate", _n("A 6 month fixed deposit", "6 mahine ke FD", "6 महीने की एफडी", "6 महिन्यांच्या एफडी", "6 મહિનાની એફડી"), "m6"),
    (("fd_rate_short",), (r"\b(3|three|teen|tin) ?(months?|mahin\w*)|\b90 ?(days?|din)|(3|तीन|ત્રણ) ?(महीन|महिन|મહિન)",), _SENIOR, "rate", _n("A 3 month fixed deposit", "3 mahine ke FD", "3 महीने की एफडी", "3 महिन्यांच्या एफडी", "3 મહિનાની એફડી"), "m3"),
    # loans
    (("personal_loan_rate",), (r"processing|प्रोसेसिंग",), _RATE, _own("The processing fee on a personal loan is up to {fee} percent, at least ₹{min_fee}.", "Personal loan ki processing fee {fee} percent tak hai, kam se kam ₹{min_fee}.", "पर्सनल लोन की प्रोसेसिंग फ़ीस {fee} प्रतिशत तक है, कम से कम ₹{min_fee}।", "पर्सनल लोनची प्रोसेसिंग फी {fee} टक्क्यांपर्यंत आहे, किमान ₹{min_fee}.", "પર્સનલ લોનની પ્રોસેસિંગ ફી {fee} ટકા સુધી છે, ઓછામાં ઓછી ₹{min_fee}."), None, None),
    (("personal_loan_rate",), (_RATE,), r"processing", _own("Personal loan interest is about {from} to {upto} percent a year, depending on your profile.", "Personal loan ka byaj aapki profile ke hisaab se lagbhag {from} se {upto} percent saalana hai.", "पर्सनल लोन का ब्याज आपकी प्रोफ़ाइल के हिसाब से लगभग {from} से {upto} प्रतिशत सालाना है।", "पर्सनल लोनचे व्याज तुमच्या प्रोफाइलनुसार वार्षिक सुमारे {from} ते {upto} टक्के आहे.", "પર્સનલ લોનનું વ્યાજ આપની પ્રોફાઇલ પ્રમાણે વાર્ષિક આશરે {from} થી {upto} ટકા છે."), None, None),
    (("personal_loan_basics",), (r"\b(age|umar|umr)\b|उम्र|वय|ઉંમર",), _NONE, _own("You must be at least {age} when you apply, and at most {age_end} when the loan ends.", "Apply karte waqt umar kam se kam {age} saal, aur loan khatam hone tak zyada se zyada {age_end} saal honi chahiye.", "आवेदन के समय उम्र कम से कम {age} साल, और लोन ख़त्म होने तक ज़्यादा से ज़्यादा {age_end} साल होनी चाहिए।", "अर्ज करताना वय किमान {age} वर्षे, आणि कर्ज संपेपर्यंत जास्तीत जास्त {age_end} वर्षे असावे.", "અરજી વખતે ઉંમર ઓછામાં ઓછી {age} વર્ષ, અને લોન પૂરી થાય ત્યાં સુધી વધુમાં વધુ {age_end} વર્ષ હોવી જોઈએ."), None, None),
    (("home_loan_rate",), (r"processing|प्रोसेसिंग",), _RATE, _own("The processing fee on a home loan is up to {fee} percent.", "Home loan ki processing fee {fee} percent tak hai.", "होम लोन की प्रोसेसिंग फ़ीस {fee} प्रतिशत तक है।", "गृहकर्जाची प्रोसेसिंग फी {fee} टक्क्यांपर्यंत आहे.", "હોમ લોનની પ્રોસેસિંગ ફી {fee} ટકા સુધી છે."), None, None),
    (("home_loan_rate",), (_RATE,), r"processing", "upto", _n("a home loan", "Home loan", "होम लोन", "गृहकर्जा", "હોમ લોન"), "upto"),
    (("vehicle_loan",), (r"\b(two.?wheeler|bike|scooter|scooty)\b|बाइक|स्कूटर|दुचाकी|બાઇક|સ્કૂટર",), r"\bcar\b", "upto", _n("a two-wheeler loan", "Two-wheeler loan", "दोपहिया लोन", "दुचाकी कर्जा", "ટુ-વ્હીલર લોન"), "two_wheeler"),
    (("vehicle_loan",), (r"\b(used|old|purani|second.?hand)\b|पुरानी|जुनी|જૂની",), _NONE, "upto", _n("a used car loan", "Purani car ke loan", "पुरानी कार के लोन", "जुन्या कारच्या कर्जा", "જૂની કારની લોન"), "used_car"),
    (("vehicle_loan",), (r"\b(new|nayi|nai|naya) (car|gaadi|gadi)\b|नई (कार|गाड़ी|car)|नवीन (कार|गाडी)|નવી (કાર|ગાડી)",), _NONE, "upto", _n("a new car loan", "Nayi car ke loan", "नई कार के लोन", "नव्या कारच्या कर्जा", "નવી કારની લોન"), "new_car"),
    (("gold_loan",), (_RATE,), _NONE, "upto", _n("a gold loan", "Gold loan", "गोल्ड लोन", "सोनेतारण कर्जा", "ગોલ્ડ લોન"), "upto"),
    *[(("vehicle_loan_other_rates",), (words,), _NONE, _own(
        f"{en} loan rates go up to {{{n}}} percent a year for a new one and {{{u}}} percent for a used one, depending on your profile.",
        f"{en} loan ka byaj naye par {{{n}}} percent aur purane par {{{u}}} percent saalana tak hai, aapki profile ke hisaab se.",
        f"{hi} लोन का ब्याज नए पर {{{n}}} प्रतिशत और पुराने पर {{{u}}} प्रतिशत सालाना तक है, आपकी प्रोफ़ाइल के हिसाब से।",
        f"{mr} कर्जाचे व्याज नव्यासाठी {{{n}}} टक्के आणि जुन्यासाठी {{{u}}} टक्के वार्षिकपर्यंत आहे, आपल्या प्रोफाइलनुसार.",
        f"{gu} લોનનું વ્યાજ નવા માટે {{{n}}} ટકા અને જૂના માટે {{{u}}} ટકા વાર્ષિક સુધી છે, આપની પ્રોફાઇલ મુજબ."), None, None) for words, en, hi, mr, gu, n, u in (
        (r"\btractors?\b|ट्रैक्टर|ट्रॅक्टर|ટ્રેક્ટર", "Tractor", "ट्रैक्टर", "ट्रॅक्टर", "ટ્રેક્ટર", "tn", "tu"),
        (r"\b(trucks?|commercial)\b|ट्रक|ટ્રક", "Commercial vehicle", "कमर्शियल गाड़ी के", "व्यावसायिक वाहन", "કોમર્શિયલ વાહન", "cn", "cu"),
        (r"\b(auto|rickshaws?|three.?wheelers?)\b|ऑटो|रिक्शा|रिक्षा|રિક્ષા", "Three-wheeler", "तिपहिया", "तीनचाकी", "થ્રી-વ્હીલર", "wn", "wu"))],
    # charges and rents
    (("faq_locker",), (r"\b(extra large|xl)\b",), _NONE, _own("Yearly rent for an extra large locker is up to ₹{xl}, depending on the branch.", "Extra large locker ka saalana kiraya branch ke hisaab se ₹{xl} tak hai.", "एक्स्ट्रा लार्ज लॉकर का सालाना किराया शाखा के हिसाब से ₹{xl} तक है।", "एक्स्ट्रा लार्ज लॉकरचे वार्षिक भाडे शाखेनुसार ₹{xl} पर्यंत आहे.", "એક્સ્ટ્રા લાર્જ લોકરનું વાર્ષિક ભાડું શાખા પ્રમાણે ₹{xl} સુધી છે."), None, None),
    (("faq_locker",), (r"\b(large|big|bada)\b|बड़ा|मोठ|મોટ",), _NONE, _own("Yearly rent for a large locker is up to ₹{large}, depending on the branch.", "Bade locker ka saalana kiraya branch ke hisaab se ₹{large} tak hai.", "बड़े लॉकर का सालाना किराया शाखा के हिसाब से ₹{large} तक है।", "मोठ्या लॉकरचे वार्षिक भाडे शाखेनुसार ₹{large} पर्यंत आहे.", "મોટા લોકરનું વાર્ષિક ભાડું શાખા પ્રમાણે ₹{large} સુધી છે."), None, None),
    (("faq_locker",), (r"\b(medium)\b|मीडियम|मध्यम",), _NONE, _own("Yearly rent for a medium locker is up to ₹{medium}, depending on the branch.", "Medium locker ka saalana kiraya branch ke hisaab se ₹{medium} tak hai.", "मीडियम लॉकर का सालाना किराया शाखा के हिसाब से ₹{medium} तक है।", "मध्यम लॉकरचे वार्षिक भाडे शाखेनुसार ₹{medium} पर्यंत आहे.", "મધ્યમ લોકરનું વાર્ષિક ભાડું શાખા પ્રમાણે ₹{medium} સુધી છે."), None, None),
    (("faq_locker",), (r"\b(small|chh?ota)\b|छोटा|लहान|નાન",), _NONE, _own("Yearly rent for a small locker is up to ₹{small}, depending on the branch.", "Chhote locker ka saalana kiraya branch ke hisaab se ₹{small} tak hai.", "छोटे लॉकर का सालाना किराया शाखा के हिसाब से ₹{small} तक है।", "लहान लॉकरचे वार्षिक भाडे शाखेनुसार ₹{small} पर्यंत आहे.", "નાના લોકરનું વાર્ષિક ભાડું શાખા પ્રમાણે ₹{small} સુધી છે."), None, None),
    (("faq_transfer_charges",), (r"\brtgs\b|आरटीजीएस",), r"\b(neft|imps)\b", "is", _n("The RTGS charge", "RTGS ka charge", "RTGS का शुल्क", "RTGS चे शुल्क", "RTGS નો ચાર્જ"), "rtgs"),
    (("faq_transfer_charges",), (r"\bneft\b|एनईएफटी",), r"\b(rtgs|imps)\b", _own("Sending by NEFT costs ₹{neft_low} up to ₹{lakh} lakh, and ₹{neft_high} above that.", "NEFT bhejne par ₹{lakh} lakh tak ₹{neft_low}, aur usse upar ₹{neft_high} lagta hai.", "NEFT भेजने पर ₹{lakh} लाख तक ₹{neft_low}, और उससे ऊपर ₹{neft_high} लगता है।", "NEFT पाठवल्यास ₹{lakh} लाखापर्यंत ₹{neft_low}, आणि त्यावर ₹{neft_high} लागतात.", "NEFT મોકલવા પર ₹{lakh} લાખ સુધી ₹{neft_low}, અને તેથી વધુ પર ₹{neft_high} લાગે છે."), None, None),
    (("faq_cheque_book",), (r"\bbounc\w*|बाउंस|બાઉન્સ",), _NONE, _own("If a cheque you gave bounces, the charge is ₹{first} the first time and ₹{after} after that.", "Aapka diya hua cheque bounce ho to pehli baar ₹{first} aur uske baad ₹{after} lagta hai.", "आपका दिया चेक बाउंस हो तो पहली बार ₹{first} और उसके बाद ₹{after} लगता है।", "आपण दिलेला चेक बाउन्स झाल्यास पहिल्यांदा ₹{first} आणि नंतर ₹{after} लागतात.", "આપે આપેલો ચેક બાઉન્સ થાય તો પહેલી વાર ₹{first} અને પછી ₹{after} લાગે છે."), None, None),
]
_COMPILED = [(cards, [re.compile(p, _F) for p in need], re.compile(no, _F), shape, name, field) for cards, need, no, shape, name, field in _FACTS]
# the caller wants the whole story
_ALL = re.compile(r"\b(details?|benefits?|features?|everything|about|baare|explain|full|sab kuch|compare|difference)\b|जानकारी|फायदे|फ़ायदे|बारे|माहिती|વિશે|માહિતી", _F)


def short(card: dict, query: str) -> dict | None:
    """The same card with a one-sentence `say` when the query asks for a single fact on it; None to read the full card."""
    q = heard(query)
    if _ALL.search(q) and not re.search(_FEE + "|" + _RATE, q, _F):
        return None
    values = card["value"] if isinstance(card["value"], dict) else {}
    for cards, need, no, shape, name, field in _COMPILED:
        if card["id"] not in cards or not all(p.search(q) for p in need) or no.search(q):
            continue
        if isinstance(shape, tuple):
            words = shape
        else:
            key = next((k for k in ((field,) if isinstance(field, str) else field) if k in values), None)
            if key is None:
                continue
            words = tuple(s.replace("{n}", n).replace("{v}", "{" + key + "}") for s, n in zip(_SAY[shape], name))
        if any(k not in values for k in re.findall(r"\{(\w+)\}", words[0])):
            continue
        return {**card, "say": dict(zip(_LANGS, words))}
    return None


_CARD_NAME = re.compile(r"\b(zenith( plus)?|altura( plus)?|vetta|lit|ixigo)\b", _F)


def same_question(before: str, text: str) -> str | None:
    """"Only for Zenith Plus" after a question about card fees: that question again, for the card now named."""
    now = _CARD_NAME.search(heard(text))
    if not before or not now or len(text.split()) > 24:
        return None
    return f"{_CARD_NAME.sub('', heard(before)).strip(' .?!')} {now.group(0)}"


# one fact about the caller's own loan, card or deposit: (template, words that ask for it)
_OWN = {
    "loan_info": (
        ("loan_left", r"\b(left|remaining|baa?ki|bach[ie])\b.*\b(emis?|installments?|kist\w*|months?)\b|\b(emis?|installments?|kist\w*)\b.*\b(left|remaining|baa?ki|bach[ie])\b|(ईएमआई|किस्त|EMI).*(बाकी|बची)|EMI.*(શિલ્લક|બાકી)"),
        ("loan_due", r"\b(when|kab|date|tar[ie]+kh)\b|कब|तारीख|कधी|ક્યારે|તારીખ"),
        ("loan_balance", r"\b(outstanding|loan (balance|amount)|total loan|principal)\b|loan.*\b(left|remaining|baa?ki)\b|(लोन|कर्ज).*(बाकी|बकाया)|લોન.*બાકી"),
        ("loan_emi", r"\b(emi|installment|kist)\b|ईएमआई|किस्त|हप्ता|હપ્તો")),
    "credit_card_info": (
        ("card_limit", r"\blimit\b|लिमिट|सीमा|मर्यादा|લિમિટ|મર્યાદા"),
        ("card_due_date", r"\b(when|kab|date|tar[ie]+kh)\b|कब|तारीख|कधी|ક્યારે|તારીખ"),
        ("card_dues", r"\b(outstanding|dues?|bill|baa?ki|owe|how much|kitna)\b|बकाया|बिल|बाकी|कितना|थकबाकी|બિલ|બાકી")),
    "fd_info": (
        ("fd_date", r"\b(when|kab|date|tar[ie]+kh|matur\w*)\b|कब|तारीख|कधी|ક્યારે|તારીખ"),
        ("fd_own_rate", r"\b(rate|interest|byaj|percent)\b|ब्याज|व्याज|रेट|વ્યાજ"),
        ("fd_amount", r"\b(balance|amount|how much|kitn[ai])\b|बैलेंस|कितना|कितनी|शिल्लक|किती|બેલેન્સ|કેટલ")),
}
_OWN_ASKS = {i: tuple((k, re.compile(p, _F)) for k, p in facts) for i, facts in _OWN.items()}


_PAID = re.compile(r"\b(paid|bhar[ie]?|chuk[aei]|de di)\b|भर|चुक|भरल|ભર", _F)


def own_fact(intent: str, text: str) -> str | None:
    """The template with only the fact asked for, or None for the whole picture (two facts, or none, were named)."""
    if _ALL.search(text):
        return None
    asked = [k for k, p in _OWN_ASKS.get(intent, ()) if p.search(text)]
    if "loan_emi" in asked and len(asked) > 1:
        asked.remove("loan_emi")              # "when is my EMI due": the word EMI names the thing, not the fact
    if intent == "credit_card_info" and "card_dues" in asked and len(asked) > 1:
        asked.remove("card_dues")
    if intent == "fd_info" and "fd_amount" in asked and len(asked) > 1:
        asked.remove("fd_amount")
    if "loan_left" in asked and "loan_balance" in asked:
        asked.remove("loan_balance")
    if asked == ["loan_left"] and _PAID.search(text):
        return "loan_paid_left"               # "how many have I paid, and how many are left": both numbers
    return asked[0] if len(asked) == 1 else None

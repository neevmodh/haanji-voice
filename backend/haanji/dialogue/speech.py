"""Speaking numbers the way Indian callers say them.

₹250000 is written "₹2,50,000" and spoken "two lakh fifty thousand rupees",
"do lakh pachaas hazaar rupaye" or "दो लाख पचास हज़ार रुपये". Card endings are read
digit by digit. Values always come from system data, never from the language model.
"""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

LANGS = ("en", "hinglish", "hi")

_HI_ROMAN = """shunya ek do teen chaar paanch chhah saat aath nau das gyaarah baarah terah chaudah pandrah solah
satrah athaarah unnees bees ikkees baaees teis chaubees pachchees chhabbees sattaees atthaees untees tees iktees
battees taintees chauntees paintees chhattees saintees adtees untaalees chaalees iktaalees bayaalees taintaalees
chavaalees paintaalees chhiyaalees saintaalees adtaalees unchaas pachaas ikyaavan baavan tirpan chauvan pachpan
chhappan sattaavan atthaavan unsath saath iksath baasath tirsath chaunsath painsath chhiyaasath sadsath adsath
unhattar sattar ikhattar bahattar tihattar chauhattar pachhattar chhihattar satattar athattar unyaasi assi ikyaasi
bayaasi tiraasi chauraasi pachaasi chhiyaasi sattaasi atthaasi navaasi nabbe ikyaanave baanave tiraanave
chauraanave pachaanave chhiyaanave sattaanave atthaanave ninyaanave""".split()

_HI_DEVA = """शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस
सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास
इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ
उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी
तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानबे बानबे तिरानबे चौरानबे पंचानबे छियानबे
सत्तानबे अट्ठानबे निन्यानबे""".split()

assert len(_HI_ROMAN) == 100 and len(_HI_DEVA) == 100

_EN_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
            "sixteen seventeen eighteen nineteen").split()
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()

_SCALES = {
    "en": [(10**7, "crore"), (10**5, "lakh"), (1000, "thousand"), (100, "hundred")],
    "hinglish": [(10**7, "crore"), (10**5, "lakh"), (1000, "hazaar"), (100, "sau")],
    "hi": [(10**7, "करोड़"), (10**5, "लाख"), (1000, "हज़ार"), (100, "सौ")],
}
_RUPEES = {"en": "rupees", "hinglish": "rupaye", "hi": "रुपये"}
_PAISE = {"en": "paise", "hinglish": "paise", "hi": "पैसे"}
_AND = {"en": "and", "hinglish": "aur", "hi": "और"}
_MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "hinglish": "January February March April May June July August September October November December".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
}


def _below_100(n: int, lang: str) -> str:
    if lang == "hinglish":
        return _HI_ROMAN[n]
    if lang == "hi":
        return _HI_DEVA[n]
    if n < 20:
        return _EN_ONES[n]
    tens, ones = divmod(n, 10)
    return _EN_TENS[tens] + ("-" + _EN_ONES[ones] if ones else "")


def number_words(n: int, lang: str = "en") -> str:
    if n < 0:
        return ("minus " if lang != "hi" else "ऋण ") + number_words(-n, lang)
    if n < 100:
        return _below_100(n, lang)
    parts = []
    for value, name in _SCALES[lang]:
        if n >= value:
            q, n = divmod(n, value)
            parts.append(f"{number_words(q, lang)} {name}")
    if n:
        parts.append(_below_100(n, lang))
    return " ".join(parts)


def _to_decimal(amount) -> Decimal:
    return Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_inr(amount) -> str:
    """Indian digit grouping: 1234567.5 -> '₹12,34,567.50'."""
    d = _to_decimal(amount)
    sign = "-" if d < 0 else ""
    rupees, paise = divmod(abs(d) * 100, 100)
    s = str(int(rupees))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"{sign}₹{s}" + (f".{int(paise):02d}" if paise else "")


def _regional(lang: str) -> bool:
    return lang not in _SCALES


def spoken_amount(amount, lang: str = "en") -> str:
    if _regional(lang):
        return format_inr(amount)  # the regional TTS voice reads ₹2,50,000 in its own language
    d = _to_decimal(amount)
    rupees, paise = int(abs(d)), int((abs(d) * 100) % 100)
    text = f"{number_words(rupees, lang)} {_RUPEES[lang]}"
    if paise:
        text += f" {_AND[lang]} {number_words(paise, lang)} {_PAISE[lang]}"
    return ("minus " if d < 0 else "") + text


def spoken_digits(digits: str, lang: str = "en") -> str:
    """'4521' -> 'four five two one' / 'chaar paanch do ek'."""
    if _regional(lang):
        return " ".join(ch for ch in digits if ch.isdigit())  # '4 5 2 1': read digit by digit
    return " ".join(_below_100(int(ch), lang) for ch in digits if ch.isdigit())


def spoken_date(iso: str, lang: str = "en") -> str:
    d = date.fromisoformat(iso)
    if lang not in _MONTHS:
        from haanji.lang.packs import load_packs
        months = load_packs().get(lang, {}).get("months")
        if months:
            return f"{d.day} {months[d.month - 1]} {d.year}"
        lang = "en"
    return f"{d.day} {_MONTHS[lang][d.month - 1]} {d.year}"

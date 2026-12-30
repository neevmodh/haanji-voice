"""Details by SMS: when a caller asks for them, and what the message says.

A list of payments is hard to keep in mind; a message stays on the phone. The message is built here, by the gate's side, from
the same minimal view that the spoken answer uses and with the same approved sentences. The dialogue layer only names what to
send. It cannot supply words, and it cannot name a phone number: a message goes to the registered number or nowhere.
"""
from __future__ import annotations

import re
from datetime import date

from haanji.dialogue import fd_quote
from haanji.dialogue.calc import emi_estimate
from haanji.dialogue.speech import format_inr, spoken_date
from haanji.dialogue.templates import card_label, say, word
from haanji.lang.digits import normalize_spoken_digits

MAX_MESSAGES = 3
ACCOUNT_VIEWS = ("get_transactions", "get_balance", "get_fixed_deposit", "get_loan", "get_credit_card")   # verified callers only

# ------------------------------------------------------------------ hearing the request
_SMS = r"\bs\.? ?m\.? ?s\b\.?|\btext messages?\b|\bmessages?\b|\bmsgs?\b|\bmesse?j\b|एसएमएस|एस एम एस|म[ैेॅ]सेज|संदेश|એસએમએસ|એસ એમ એસ|મેસેજ|સંદેશ"
_OTHER_WAY = r"\bwhats ?app\b|\be-?mail\b|वॉट्सऐप|वॉट्सएप|व्हाट्सएप|व्हाट्सऐप|व्हॉट्सॲप|ई-?मेल|વોટ્સએપ|વૉટ્સએપ|ઈ-?મેલ|ઇમેઇલ"
_SEND = (r"\bsend\b|\bforward\b|\bbhej(?:o|na|iye|iyega|ie|iega)?\b(?: ?(?:do|dijiye|dijie|de|dein|dena|sakt\w+))?|"
         r"भेज(?:ो|ना|िए|िये|िएगा)?(?![\u0900-\u097F])(?: ?(?:दो|दीजिए|दीजिये|दे|दें|देना|सकत\S+))?|"
         r"पाठव(?:ा|ून द्या|शील का)?(?![\u0900-\u097F])|મોકલ(?:ો|ી આપો|ી દો|જો)?(?![\u0A80-\u0AFF])")
_DO = (r"\bkar(?: ?(?:do|dijiye|dijie|de|dein|dena|sakt\w+)|o|iye|na)\b|\bk(?:ar)?i?jiye\b|"
       r"कर(?: ?(?:दो|दीजिए|दीजिये|दे|दें|देना|सकत\S+)|ो|िए|िये|ना|ा)(?![\u0900-\u097F])|कीजिए|कीजिये|કર(?:ો|ી આપો|ી દો|જો)(?![\u0A80-\u0AFF])")
_ME = r"\b(?:sms|text|message|msg|whats ?app|e-?mail) (?:me|it|them|that|this)\b"
_WAY, _OTHER = re.compile(f"{_SMS}|{_OTHER_WAY}|{_ME}", re.I), re.compile(_OTHER_WAY, re.I)
SENDS, _ORDER = re.compile(_SEND, re.I), re.compile(f"{_SEND}|{_DO}|{_ME}", re.I)
# a message that came or did not come, an alert service, a promotion, money to be sent: not a request for details
_NOT_THIS = re.compile(r"\b(did (?:you|u)|have you|aaya|aya|aayi|aaye|mila|mili|received?|got|came|come|nahi|nahin|not|don'?t|didn'?t|mat|alerts?|banking|link|otp|code|paise|paisa|money|"
                       r"rupees?|rupaye|upi|transfer|raha|rahi|rahe|bola|kaha|charges?|stop|band)\b|₹|आया|आई|मिला|नहीं|मत|अलर्ट|ओटीपी|कोड|पैसे|रुपये|रहा|रही|बंद|आला|आले|नाही|नको|"
                       r"આવ્યો|નથી|નહીં|ઓટીપી|પૈસા|રૂપિયા|બંધ", re.I)
_SECRET = re.compile(r"\b(m?pin|cvv|pass ?words?|passcode)\b|पिन|पासवर्ड|सीवीवी|પિન|પાસવર્ડ", re.I)
_PEOPLE = (r"wife|husband|patni|pati|biwi|papa|pita|mummy|maa|mother|father|bhai|behen|brother|sister|son|daughter|beta|beti|friend|dost|"
           r"पत्नी|पति|पापा|पिता|मम्मी|माँ|भाई|बहन|बेटे|बेटी|दोस्त|बायको|नवऱ्या|भावा|बहिणी|मित्रा|પત્ની|પતિ|પપ્પા|મમ્મી|ભાઈ|બહેન|દીકર|મિત્ર")
_ELSEWHERE = re.compile(rf"\b(?:doosr\w*|dusr\w*|dusar\w*|alag|another|different|other|new|naya|naye|someone|kisi (?:aur|ko)|uske|unke|his|her|their)\b.{{0,18}}\b(?:number|no|mobile|phone)\b|"
                        rf"(?<![\w\u0900-\u0AFF])(?:{_PEOPLE})|(?:दूसरे|दुसरे|किसी और|अलग|नए|दुसऱ्या|वेगळ्या|नवीन|બીજા|અલગ|નવા)\S*.{{0,18}}(?:नंबर|नम्बर|मोबाइल|क्रमांक|फोन|નંબર|મોબાઇલ|ફોન)", re.I)
_LONG_NUMBER = re.compile(r"\d(?:[\s-]?\d){7,}")
_FILLER = set("""mujhe mujhko muze yeh ye yah isko ise iska iski iske inko woh wo usko sab sabhi saari sari poora poori puri detail details jaankari jankari info information
please plz haan ha han ji ok okay the this it that these those them me my mere mera meri to on by via as a an and aur bhi par pe per ko ka ke ki se mein kya can could you aap would will i want
number phone mobile registered hain hai ho ab abhi now zara just all same yahi wahi bas in also de do dena na so via through karke
मुझे मुझको यह ये इसको इसे इसका इसकी इसके सब सभी सारी पूरी पूरा डिटेल डिटेल्स जानकारी प्लीज़ प्लीज कृपया हाँ हां जी मेरे मेरा मेरी पर को का के की से में क्या आप नंबर फ़ोन फोन मोबाइल रजिस्टर्ड है हैं अब अभी भी और एक ही वही यही ज़रा
मला हे ही हा ते ती याची याचे याचा सगळे सर्व माहिती कृपया माझ्या माझा माझी वर ला चा ची चे का तुम्ही आपण क्रमांकावर नंबरवर फोनवर एक आणि पण
aa mane મને આ એ તે આની આનું બધું બધી વિગત વિગતો માહિતી કૃપા કરીને મારા મારી મારું પર ને નો ની નું શું તમે આપ નંબર ફોન મોબાઇલ એક અને પણ""".split())


def rest(text: str) -> str:
    """What is left of the sentence without "send it by SMS": the question itself, or nothing."""
    out = re.sub(rf"{_ME}|(?:\b(?:pe|par|on|by|via|ko|ka)\b|पर|से|ने|પર|થી)?\s*(?:{_SEND}|{_DO})", " ", _WAY.sub(" ", text) if not re.search(_ME, text, re.I) else text, flags=re.I)
    out = re.sub(r"\s+", " ", _WAY.sub(" ", out)).strip(" ,.?!।")
    out = re.sub(r"\s+(?:by|via|on|as|to|pe|par|pr|पर|વર)$", "", out, flags=re.I)
    words = re.findall(r"[\w\u0900-\u0DFF']+", out.lower())
    return "" if all(w in _FILLER for w in words) else out


def read(text: str) -> str | None:
    """None, or what the caller wants: "send", "elsewhere" (to another number or person), "other_way" (WhatsApp, email), "secret"."""
    order, way, number = _ORDER.search(text), _WAY.search(text), _LONG_NUMBER.search(normalize_spoken_digits(text))
    if not order or not (way or SENDS.search(text)) or _NOT_THIS.search(text):
        return None
    if way and _SECRET.search(text):
        return "secret"
    if number or _ELSEWHERE.search(text):
        return "elsewhere"
    if way:
        return "other_way" if _OTHER.search(text) else "send"
    return "send" if not rest(text) else None        # "bhej do", "send it to me": only when nothing else is in it


_GOT = (r"\b(?:aa ?ya|aayi|aaye|aa ga(?:ya|yi)|mil(?:a|i| ga(?:ya|yi))?|received?|got|get|came|come|arrived?|reached)\b|आया|आयी|आई|आ गया|मिला|मिल गया|"
        r"आला|आले|मिळाल|આવ્યો|આવી ગયો|મળ્યો|મળી ગયો")
_NO = r"\b(?:nahi|nahin|nai|not|didn'?t|haven'?t|hasn'?t|no|abhi tak)\b|नहीं|नही|नाही|નથી|નહીં"
_CAME, _NOT = re.compile(_GOT, re.I), re.compile(_NO, re.I)


def arrival(text: str, just_sent: bool) -> str | None:
    """After a message was sent: "missing" ("SMS nahi aaya"), "here" ("haan, mil gaya"), or None. Without the word SMS only
    straight after sending, and only in a short sentence."""
    if not _CAME.search(text) or not (_WAY.search(text) or (just_sent and len(text.split()) <= 5)):
        return None
    return "missing" if _NOT.search(text) else "here" if len(text.split()) <= 6 else None


# ------------------------------------------------------------------ writing the message
_ADDRESS = re.compile(r"[\w.+-]+@[\w.-]+")
# what no message of details may hold, whatever a record or a card says: a link, a secret with its digits, a full number
_NEVER = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|in|co|net|org|ly|me|io)\b|\b(?:otp|pin|cvv|password|code)\b\D{0,20}\d{3,}|(?:ओटीपी|पिन|पासवर्ड|कोड)\D{0,20}\d{3,}|\d(?:[\s-]?\d){7,}", re.I)


def allowed(body: str) -> bool:
    return not _NEVER.search(body)


def _plain(description: str) -> str:
    """A payment's description without the full number or payment address that banks sometimes put in it."""
    return _LONG_NUMBER.sub(lambda m: "xx" + re.sub(r"\D", "", m[0])[-4:], _ADDRESS.sub("UPI", description))


PART = 120                  # one SMS holds 160 plain letters; a Twilio trial account puts 38 of its own in front
_PLAIN_LANG = {"en": "en", "hinglish": "hinglish", "hi": "hinglish"}      # Marathi and Gujarati callers read English
_PLAIN_CHARS = str.maketrans({"₹": "Rs.", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "\u00a0": " ", "•": "-"})


def compose_plain(what: str, view: dict, lang: str, kb=None) -> str | None:
    """The same message for a real phone, in plain letters only. One "₹" or Hindi letter would cut an SMS from 160 letters
    to 70, and a trial account refuses a long message."""
    lang = _PLAIN_LANG.get(lang, "en")
    if what == "get_transactions":
        rows = view.get("transactions") or []
        lines = [f'{date.fromisoformat(t["date"]):%d %b} {"+" if t["type"] == "C" else "-"}{format_inr(t["amount"])} {_plain(t["description"])}' for t in rows]
        body = "\n".join([f'A/c {view["account_last4"]}, last {len(rows)}:', *lines]) if rows else None
    else:
        body = compose(what, view, lang, kb)
    return body.translate(_PLAIN_CHARS).encode("ascii", "ignore").decode() if body else None


def parts(body: str, size: int = PART) -> list[str]:
    """The message as single SMS, cut between lines or words, never inside one: "1/2 ...", "2/2 ..."."""
    out, room = [""], size - 4
    for line in body.split("\n"):
        for i, w in enumerate(line.split(" ")):
            joined = out[-1] + ("\n" if i == 0 else " ") + w if out[-1] else w
            keep_line = i == 0 and len(line) <= room and len(out[-1]) + 1 + len(line) > room      # a payment stays in one piece
            if out[-1] and (len(joined) > room or keep_line):
                out.append(w)
            else:
                out[-1] = joined
    return out if len(out) == 1 else [f"{n}/{len(out)} {p}" for n, p in enumerate(out, 1)]


def compose(what: str, view: dict, lang: str, kb=None) -> str | None:
    """The message, or None when there is nothing to send. Every number is from `view`; every sentence is an approved one."""
    if what == "get_transactions":
        rows = view.get("transactions") or []
        lines = [f'{spoken_date(t["date"], lang)}: {"+" if t["type"] == "C" else "-"}{format_inr(t["amount"])} {_plain(t["description"])}' for t in rows]
        return "\n".join([say("sms_tx", lang, digits=view["account_last4"]), *lines]) if rows else None
    if what == "get_balance":
        return say("balance", lang, acc_type=view["account_type"], digits=view["account_last4"], amount=format_inr(view["balance"]))
    if what == "get_fixed_deposit":
        return say("fd_matured" if view.get("matured") else "fd", lang, amount=format_inr(view["fd_balance"]), rate=view["interest_rate"],
                   date=spoken_date(view["maturity_date"], lang)) if view.get("has_fd") else None
    if what == "get_loan":
        return say("loan", lang, loan_type=view["loan_type"], emi=format_inr(view["emi_amount"]), date=spoken_date(view["emi_due_date"], lang),
                   paid=view["emis_paid"], left=view["emis_left"], balance=format_inr(view["loan_balance"])) if view.get("has_loan") else None
    if what == "get_credit_card":
        return say("credit_card", lang, card_type=card_label(view["card_type"], "credit"), digits=view["last4"], outstanding=format_inr(view["outstanding"]),
                   date=spoken_date(view["due_date"], lang), available=format_inr(view["available"])) if view.get("has_credit_card") else None
    if what == "receipt":
        d = view["detail"]
        if view["tool"] == "block_card":
            return say("done_block", lang, digits=d["last4"], status_word=word(d["status"], lang), ref=view["ref_id"])
        if view["tool"] == "unblock_card":
            return say("done_unblock", lang, digits=d["last4"], ref=view["ref_id"])
        return say("done_channel", lang, channel=word(d["channel"], lang), onoff=word("on" if d["enabled"] else "off", lang), digits=d["last4"], ref=view["ref_id"])
    if what == "card":
        card = kb.by_id(str(view.get("id"))) if kb else None
        return kb.render(card, lang) if card else None
    if what == "emi":
        amount, years, rate = (float(view[k]) for k in ("amount", "years", "rate"))
        return say("emi_quote", lang, amount=format_inr(amount), years=f"{years:g}", rate=f"{rate:g}", emi=format_inr(emi_estimate(amount, rate, years)))
    if what == "fd_quote":
        amount, months, days = int(view["amount"]), round(float(view["years"]) * 12), int(view.get("days", 0))
        found = fd_quote.rate_for(kb, months, days, bool(view.get("senior"))) if kb else None
        key, length = fd_quote.sentence(months, days, lang)
        return say(key, lang, amount=format_inr(amount), rate=str(found[0]), **length,
                   total=format_inr(fd_quote.grown(amount, found[0], months, days))) if found else None
    return None

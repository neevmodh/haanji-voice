"""The call engine: five moves per turn (Answer, Clarify, Confirm, Act, Transfer).

The engine turns what the caller says into proposals for the Policy Gate and turns the
gate's decisions into short replies. It never touches bank data directly and never decides
on its own whether something is allowed: it only phrases what the gate decided.
"""
from __future__ import annotations

import copy
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from dataclasses import dataclass, field, replace
from typing import Callable

from haanji.gate import PolicyGate, Tier, details, input_guard
from haanji.gate.policy import CALL_ONLY, LEAD_PRODUCTS, TX_FILTERS
from haanji.gate.masking import id_kinds, redact
from haanji.lang.amounts import in_figures, only_number, only_scale
from haanji.kb.routes import about_another_bank
from haanji.kb.store import NOT_SOLD, ROUTED
from haanji.kb import KnowledgeBase
from haanji.kb.short import heard, own_fact, same_question, short as one_fact_of
from haanji.kb.routes import NO_CARD, about_another_bank, card_for, credit_card_lounge, product_for
from haanji.kb.store import NOT_SOLD, Hit, own_topic

from haanji.receipt import call_ref

from . import checker, fd_quote, followups, playbooks, sums, writer
from .calc import emi_estimate, fd_maturity_estimate, rd_estimate, savings_interest
from .phrasing import Part, Phraser
from .llm_nlu import MIN_CONFIDENCE, QUEUEABLE, SERVICES, SLOTS, Context, Understanding, allowed_intents
from . import specialists
from .nlu import Parse, card_pause, clearly_english, detect_language, frustration_score, not_a_block_request, parse, tx_filters
from .glossary import explain
from .speech import format_inr, number_words, spoken_amount, spoken_date, spoken_digits
from haanji.lang.digits import native_to_ascii, normalize_spoken_digits
from haanji.voice.turns import is_hesitation
from haanji.lang.registry import LANGS, SPOKEN_BY_TRANSLATION, named_language, asked_language, reply_language
from haanji.lang.roman import spoken_language, to_native

from .templates import DEPARTMENTS, PACKS, T, card_label, say, word

INTENT_TOOL = {
    "balance": "get_balance",
    "fd_info": "get_fixed_deposit",
    "fd_maturity_amount": "get_fixed_deposit",
    "loan_info": "get_loan",
    "credit_card_info": "get_credit_card",
    "debit_card_status": "get_debit_card",
    "transactions": "get_transactions",
    "relationship_summary": "get_relationship_summary",
    "block_card": "block_card",
    "unblock_card": "unblock_card",
    "card_channel": "set_card_channel",
}
# intents that also name a product the knowledge base describes
# A sentence that sounds like a correction or like two requests: the model is asked even when the rules found an intent
_CORRECTION_OR_AND = re.compile(
    r"\b(no no|no,? wait|i mean|i meant|sorry,? i|not that|actually|instead|and also|as well as|and then|"
    r"nahi nahi|nahin nahin|(arre|are|oh|ruko|rukiye),? nahi|nahi,? (wo|woh|vo|mujhe|mera|meri)|mera matlab|matlab|galat|"
    r"saath mein|sath mein|aur ek|aur .{0,40}\b(bhi|sath|saath)\b)"
    r"|नहीं नहीं|अरे नहीं|मेरा मतलब|मतलब|गलत|साथ में|और .{0,40}भी", re.IGNORECASE)
# "and the other account", "uska amount kitna aayega": a sentence that only makes sense after the previous turn
_FOLLOWUP = re.compile(
    r"\b(uska|uski|uske|usme|usmein|isme|isko|usko|wahi|wohi|woh wala|wo wala|vahi|that one|the other|the same|"
    r"and for|and the|and what about|what about|how about|and how)\b|उसका|उसकी|उसके|उसमें|इसमें|वही|वो वाला|और वाला", re.IGNORECASE)
KB_CONFIDENT = 1.0     # a knowledge card scoring at least this answers the question itself; below it is a guess
GOVERNMENT_IDS = {"aadhaar", "pan", "voter", "passport"}   # numbers the bank never needs on a call
# What a rule was sure and wrong about on unseen phrases: cards and loans. Plain requests (balance, transactions) never wait for
# the model, and a fraud report, a request for a person and anything about secrets stay as the rules read them.
SECOND_LOOK = {"block_card", "unblock_card", "card_channel", "debit_card_status", "loan_info"}
CORRECTIONS = SECOND_LOOK | {"fraud_report", "kb_question", "credit_card_info", "relationship_summary", "transactions", "balance"}
SURE_OF_MISTAKE = 0.9
# HAANJI_NLU=ai: the model reads every longer sentence, not only the unclear ones. On 100 unseen sentences (27 Dec 2026) the
# rules alone were right on 67, the model with the rules behind it on 98. A report of fraud is never talked down.
CHECKED = CORRECTIONS - {"fraud_report"} | {"fd_info", "fd_maturity_amount"}
_MINE = re.compile(r"\b(my|mer[aei]|maz[aie]|mar[aiou])\b|मेर[ाीे]|माझ|માર[ાીોુ]", re.I)
_POINTS_BACK = re.compile(r"\b(that|it|its|this|those|them|us(k[aei]|me|mein|pe|par| par| pe)|is(k[aei]|me|mein|pe|par| par| pe))\b|(उस|इस)(का|की|के|में|पर| पर| में)|(त्या|या)(चा|ची|चे|वर|साठी)|(તે|એ|આ)(ના|ની|નો|નું|માં)", re.I)
_FD_PAYS = re.compile(r"\b(interest|rates?|byaj|vyaj)\b|ब्याज|व्याज|વ્યાજ", re.I)
_TOGETHER = ThreadPoolExecutor(max_workers=16, thread_name_prefix="pick")
# "Is my debit card active for online use?" asks how a switch stands. Models took it for "switch it on" and a code was sent.
_IS_IT_ON = re.compile(r"^\W*(?:(?:hi|hello|please|tell me|check|can you (?:check|tell me)|if|whether|and|so)\W+)*(?:is|are)\b(?! (?:it|there) (?:possible|a way|any way))|\b(?:check|tell me|know|see) (?:if|whether)\b|"
                       r"\bwhich\b.{0,40}\b(?:enabled|disabled|active|on|off|allowed)\b|\b(?:chalu|chaalu|active|on|off|band|enabled?|disabled?|suru) (?:hai|hain|he|aahe|ahe|che|chhe)\b|"
                       r"(?:चालू|एक्टिव|ऑन|ऑफ|ऑफ़|बंद|सुरू|enabled|active) (?:है|हैं|आहे|आहेत)|(?:ચાલુ|એક્ટિવ|બંધ|ઓન|enabled|active) છે", re.I)
_CHANGE_IT = re.compile(r"\b(?:turn|switch|put|make|set) (?:it |them |that |this |my |the |on|off)|\b(?:activate|deactivate|enable|disable|block|stop|start)\b(?! hai| hain)|\bkar(?:o|do|na hai|wa\w*| ?do| ?di\w+| sakt\w+)?\b|"
                        r"करो|कर दो|कर दीजिए|कीजिए|करना है|करा\b|करून|કરો|કરી દો|કરી આપો|કરવું", re.I)


def asks_if_on(text: str) -> bool:
    """How a card's switch stands, with no wish to change it. Reading it out needs no code; a change still does."""
    return bool(_IS_IT_ON.search(text)) and not _CHANGE_IT.search(text)


# what one answer was narrowed to ("only the due date", "the last three", "both accounts"): kept, so that it can be said again just so
_NARROWED = ("_one_fact", "_detail_note", "_summary_focus", "_tx_count", "_tx_payee", "_fd_asked", "_each")
# Said alone with no question open, these hold nothing for a model to find: they were 2.4 seconds of waiting each (live, 28 Dec 2026)
_ONLY_YES = re.compile(r"\W*(?:(?:yes|yeah|yep|ya|ok(?:ay)?|hmm+|haa?n|ji|haa?n ?ji|ho|hoy|sure|right|हाँ|हां|जी|हो|ઠીક છે|હા|જી)\W*){1,3}", re.I)


def _ai_first() -> bool:
    return os.environ.get("HAANJI_NLU") == "ai"
_PRODUCT_TOPICS = {"loan_info", "fd_info", "credit_card_info", "debit_card_status"}
# the caller's own product: "mera loan", "my fd", "meri EMI", "मेरा लोन", "माझे कर्ज", "મારી લોન"
_OWN = re.compile(r"\b(my|mera|meri|mere|apna|apni|apne)\s+(\w+\s+){0,2}(loan|fd|fixed deposit|deposit|emi|card|account|khata|"
                  r"kist|policy)s?\b|(मेरा|मेरी|मेरे|माझे|माझी|माझा|મારી|મારું|મારા)\s+(\S+\s+){0,2}"
                  r"(लोन|कर्ज|एफडी|ईएमआई|कार्ड|खाता|લોન|એફડી|કાર્ડ|ખાતું|fd|loan|emi|card)")

# an FD the caller is asking about, not one they hold: it comes with a length of time or with the word for interest
_NEW_FD = re.compile(r"^(?!.*(matur|मैच्योर|परिपक्व|પાકતી))(?=.*(\bfds?\b|fixed deposit|एफ ?डी|એફ ?ડી))(?=.*(\b(saal|sal|years?|months?|mahin\w*|bya+j|interest|rates?)\b|"
                     r"साल|महीन|ब्याज|वर्ष|महिन|व्याज|વર્ષ|મહિન|વ્યાજ))")

# words that only make sense about the caller's own product ("credit card ka outstanding",
# "debit card status"), as long as the sentence isn't about fees, rates or benefits
_PERSONAL = re.compile(r"\b(outstanding|baaki|bakaya|due|limit|status|bill|statement|kab mature|maturity)\b|"
                       r"बकाया|स्टेटस|लिमिट|ड्यू")
_GENERIC = re.compile(r"\b(fee|fees|charge|charges|rate|rates|interest|benefit|benefits|apply|eligib\w*|documents?)\b|"
                      r"फीस|शुल्क|ब्याज|दर")

# shopping for a product: "which account would suit me", "which FD gives more flexibility"
_ADVICE = re.compile(r"\b(suit|suits|suitable|recommend\w*|options?|flexib\w*|better|best for)\b|"
                     r"सही रहेगा|सही रहेगी|बेहतर|flexible|suitable")
# ...even with "my" in it, when the caller is opening something new ("opening my first account")
_NEW = re.compile(r"\b(first|new|open|opening|kholna|kholni|khol)\b|पहली बार|नया|खोल")

# "can I get a loan": asks about a loan without saying which kind, so no card can answer it
_LOAN_WORD = re.compile(r"\bloans?\b|लोन|कर्ज|લોન")
_ONLY_A_TIME = re.compile(r"^\W*(for |and |aur |और |आणि |અને )?(\d{1,3}|a|one|two|three|four|five|ek|do|teen|char|chaar|paanch|एक|दो|तीन|चार|पांच|पाँच|दोन|पाच|એક|બે|ત્રણ|ચાર|પાંચ) ?"
                          r"(days?|din|months?|mahin\w*|years?|saal|दिन|महीन\S*|साल|दिवस|महिन\S*|वर्ष\S*|દિવસ|મહિન\S*|વર્ષ\S*)( ka| ki| ke liye| का| की| के लिए)?\W*$", re.I)
# "ruko, 2 saal ka batao", "no, tell me for two years": what may stand around a bare length of time
_AROUND_A_TIME = re.compile(r"(?<!\w)(ruko|rukiye|wait|no|nahi|nahin|sorry|actually|i meant?|i said|mera matlab|matlab|please|and|then|phir|to|tell|me|give|what|about|how|say|mujhe|zara|batao|bataiye|bata|dijiye|do na|bolo|"
                            r"boliye|kitna|milega|kaho|sanga|रुको|रुकिए|नहीं|बताओ|बताइए|बता|दीजिए|बोलो|कितना|मिलेगा|थांबा|नको|नाही|मला|सांगा|किती|मिळेल|मेरा मतलब|मतलब|म्हणजे|ઊભા|રહો|ના|નહીં|મને|કહો|જણાવો|બતાવો|કેટલું|મળશે|નું)(?!\w)", re.I)


def _only_a_time(text: str) -> str | None:
    """The length of time, when the caller said nothing else."""
    left = " ".join(_AROUND_A_TIME.sub(" ", text).replace(",", " ").split())
    return left if _ONLY_A_TIME.search(left) else None


_FINE = re.compile(r"^\W*((ok|okay|accha|achha|acha|thik|theek|fine|alright|hmm+|got it|samajh ga(ya|yi)|hai|h|ठीक|है|अच्छा|ओके|समझ गया|समझ गई|आहे|बरं|बरोबर|ઠીક|છે|સારું|બરાબર)\W*)+$", re.I)
_LOAN_ASK = re.compile(r"\bfor (my|a|an|the)\b|\bke liye\b|के लिए|साठी|માટે|\b(interest|byaj|rate)\b|ब्याज|व्याज|વ્યાજ|\beligib|\b(can|could) i get\b|\bmil (sakt|jaye|jay)|\bmilega\b|मिल सकत|मिलेगा|पात्र|मिळेल|मिळू शक|મળશે|મળી શક")
_LOAN_TYPES = [
    ("home loan", r"\b(home|house|housing|ghar|makaan)\b|होम|घर|गृह|હોમ|ઘર"),
    ("loan against property", r"\bproperty\b|प्रॉपर्टी|મિલકત"),
    ("gold loan", r"\b(gold|sona|sone)\b|गोल्ड|सोन|ગોલ્ડ|સોન"),
    ("business loan", r"\b(business|vyapar|dukaan|shop|msme)\b|बिज़नेस|बिजनेस|व्यापार|व्यवसाय|બિઝનેસ|વ્યવસાય"),
    ("vehicle loan", r"\b(vehicle|car|auto|bike|two.?wheeler|gaadi|gadi|scooty|scooter)\b|गाड़ी|वाहन|कार |गाडी|વાહન|ગાડી"),
    ("personal loan", r"\bpersonal\b|पर्सनल|व्यक्तिगत|वैयक्तिक|પર્સનલ"),
]
# "mujhe loan chahiye", "I need a loan": which one is asked first; nobody is transferred and no digits are needed for it
_WANTS_LOAN = re.compile(r"\b(chahiye|chaahiye|need|want|looking for|apply|le ?na|leni|lena hai|get a|take a)\b|चाहिए|लेना|अप्लाई|જોઈએ|લેવી|લેવું|पाहिजे|हवे|हवं|हवा|घ्यायच", re.I)
_HAS_LOAN = re.compile(r"\b(my|mera|meri|mere|emi|kist|balance|baki|baaki|left|due|statement|details?|status|close|band|human|person|agent|insaan)\b|मेरा|मेरी|मेरे|माझ|મારી|મારા|મારું|હપ્ત|हप्त|ईएमआई|बाकी|બાકી", re.I)
_LOAN_NAMED = re.compile("|".join(p for _, p in _LOAN_TYPES) + r"|\b(education|student|tractor|commercial|truck|equipment|"
                         r"against|machinery|consumer|term)\b|एजुकेशन|शिक्षा|ट्रैक्टर|શિક્ષણ")

INTENT_DEPT = {
    "block_card": "CARDS", "unblock_card": "CARDS", "card_channel": "CARDS", "debit_card_status": "CARDS",
    "credit_card_info": "CARDS", "loan_info": "LOANS", "fd_info": "DEPOSITS", "fd_maturity_amount": "DEPOSITS",
    "balance": "DEPOSITS", "transactions": "DEPOSITS", "fraud_report": "FRAUD",
    "bereavement": "DEPOSITS", "account_service": "DEPOSITS",
}


# ---------------------------------------------------------------- rendering helpers
# Template values may be callables taking a mode ("display" or "speak") so the same sentence
# renders as screen text (₹2,50,000) and as speech ("do lakh pachaas hazaar rupaye").
def _amt(x, lang):
    return lambda mode: format_inr(x) if mode == "display" else spoken_amount(x, lang)


def _dig(d, lang):
    return lambda mode: d if mode == "display" else spoken_digits(d, lang)


def _date(iso, lang):
    return lambda mode: spoken_date(iso, lang)


# When sentences are combined, the reply is labelled with its most significant move.
_MOVE_RANK = {"GREET": 1, "VERIFY": 2, "ANSWER": 3, "CLARIFY": 4, "CONFIRM": 5, "ACT": 6, "TRANSFER": 7, "CLOSE": 8}


def _summary_request(text: str) -> str | None:
    if re.search(r"inactive|निष्क्रिय", text):
        return "activity"
    if re.search(r"highest|सबसे ज्यादा", text):
        return "ranking"
    if re.search(r"deposits?|savings|बचत", text):
        return "totals" if re.search(r"loans?|ऋण", text) else "deposits"
    return None


# The bank supports a single channel switch without geographic restrictions.
# Keep qualifiers from the original utterance even when a model supplies the slots.
_RESTRICTED_CHANNEL = re.compile(
    r"domestic|international|contactless|tap (to|and) pay|tap ?(&|n) ?pay|overseas|abroad|विदेश|घरेलू|भारत|इंडिया|"
    r"\b(?:india|bharat|hindustan|locally)\b|\b(?:within|outside) (?:my |the )?country\b",
    re.I,
)
_REACTIVATION_QUESTION = re.compile(
    r"\b(?:can|could|may|would|should) (?:i|we)\b|\b(?:am i able|is it possible|how (?:do|would) i)\b|"
    r"\bkya (?:main|mai|hum)\b|\bkar sakt[aei]\b|क्या.*(?:सकत|संभव)|कैसे",
    re.I,
)
_AVAILABLE_FUNDS = re.compile(
    r"\b(?:available|spendable|withdrawable|usable) (?:account )?balance\b|"
    r"\bbalance (?:available|to spend)\b|hold on|कम दिख|उपलब्ध|खर्च करने योग्य"
)


def _missing_detail(intent: str, text: str) -> tuple[str, str] | None:
    """State the limits of a verified summary when the bank lacks the requested detail."""
    if intent == "balance" and _AVAILABLE_FUNDS.search(text):
        return intent, "available_gap"
    if intent == "debit_card_status":
        if re.search(r"salary|linked|connected", text):
            return intent, "salary_link"
        if re.search(r"twice|दो बार", text):
            return intent, "decline_trace"
    if intent == "transactions":
        if re.search(r"twice|duplicate|दो बार", text):
            return intent, "duplicate_check"
        if re.search(r"merchant|recipient|other person|सामने वाले", text):
            return intent, "settlement"
        if re.search(r"refund|रिफंड", text):
            return intent, "refund_match"
    if intent == "loan_info":
        if re.search(r"maintain|sufficient funds|enough money", text):
            return intent, "funding"
        if re.search(r"both|दोनों|multiple loans", text):
            return intent, "one_loan"
    if intent == "credit_card_info":
        if re.search(r"(?:first|पहले).*due", text):
            return intent, "due_first"
        if re.search(r"this month|इस महीने", text):
            return intent, "bill_detail_unknown"
    if intent == "debit_card_status" and re.search(r"international|abroad|विदेश|declin", text):
        return intent, "card_scope"
    if intent in ("fd_info", "fd_maturity_amount") and re.search(r"renew|roll.?over|नवी|रिन्यू", text):
        return intent, "renewal_unknown"
    if intent == "loan_info" and re.search(
        r"bounce|\bfail(?:ed)?\b|missed|close the loan|loan बंद|successfully debit|"
        r"\blate\b|penalty|settle|foreclos|\bpaid\b(?!.*\bleft\b)|increas|chang|बाउंस|बढ़|बदल|जुर्मान|भुगतान", text
    ):
        return intent, "loan_detail_unknown"
    if intent == "credit_card_info" and re.search(
        r"minimum|min due|statement|billing|settle|न्यूनतम|मिनिमम|स्टेटमेंट|बिलिंग", text
    ):
        return intent, "bill_detail_unknown"
    return None


_TOPIC_WORDS = {"balance", "transactions", "fd_info", "loan_info", "credit_card_info", "debit_card_status", "block_card", "kb_question", "fraud_report"}
_CARD_NOT_LOAN = re.compile(r"\b(?:zenith|altura|vetta)\b", re.I)
_ASKS_FOR = re.compile(r"\b(?:batao|bata|bataiye|dikhao|dekhna|check|chahiye|show|tell|give|need|want|nahi+n?|not|haven'?t|didn'?t|sanga|dakhva|kaho|kiti|ketl[aiu]|kadhi|kyare)\b|"
                       r"बता|दिखा|देख|चाहिए|नहीं|सांगा|दाखव|हवं|हवी|नाही|જણાવ|બતાવ|કહો|જોઈએ|નથી", re.I)
_LOOKUPS = {"balance", "transactions", "fd_info", "fd_maturity_amount", "loan_info", "credit_card_info", "debit_card_status"}
_CHANGES = {"block_card"}          # "turn off online and ATM" is one request, not two
_HOLD_ON = re.compile(r"\W*(?:(?:arre|haan|ha|ek|one|just|please|zara|thoda|a|mujhe|abhi|bas|give me|i need|do|two|teen|three|cha+r|four|pa+nch|five|das|ten|\d\d?|"
                      r"अरे|एक|ज़रा|जरा|मुझे|अभी|बस|दो|तीन|चार|पाँच|पांच|दस|એક|બે|પાંચ)\W+)*(?:(?:ruko|rukiye|rukiyega|ruk jao|wait|hold on|minute|min|"
                      r"second|sec|moment|रुको|रुकिए|मिनट|मिनिट|सेकंड|थांबा|थांब|રોકાઓ|ઊભા રહો|મિનિટ)\W*(?:ji|please|ek|one|do|dijiye|de do|ke liye|जी|दो|दीजिए|के लिए)?\W*)+", re.I)
_ABOUT_FD = re.compile(r"\W*(?:(?:mujhe|toh?|bas|please|zara|ji|haan|nahi|i|want|to|know|tell|me|can|you|what|is|an?|मुझे|तो|बस)\W+)*(?:about\s+)?(?:an?\s+|your\s+)?(?:fds?|fixed deposits?|एफ ?डी)"
                       r"(?:\W+(?:ke|baare|bare|mein|me|kya|hai|hota|hoti|batao|bataiye|bata|do|jaanna|jaankari|chahiye|tha|thi|please|के|बारे|में|क्या|है|होता|होती|बताओ|बताइए|जानना|था))*\W*", re.I)
# "ruko, card dhoondh raha hoon": they are fetching it, so wait; this is not "I don't have it"
_LOOKING = re.compile(r"\b(dh?oo?n+dh?|dekh|nika+l|la|le)\w* rah[aei]\b|\b(looking for|getting|finding|fetching|let me (get|find|check))\b|(ढूंढ|ढूँढ|ढूंढ़|निकाल|देख|ला) रह|"
                      r"(शोधत|काढत|बघत) (आह|आहे)|(શોધ|કાઢ|જો)\S* (રહ્|છું)", re.I)
# questions about HaanJi itself that any caller may ask, and "how does a block work" when nothing should be blocked
_WHY = r"(?:kyu+n?|kyo+n?|kis ?liye|why|what for|क्यों|किसलिए|का|शा ?साठी|કેમ|શા માટે)"
_CODES = r"(?:otp|o\.t\.p\.?|code|digits?|numbers?|verif\w*|ank|ओटीपी|अंक|नंबर|ઓટીપી|અંક)"
_WHY_VERIFY = re.compile(rf"\b(?:why)\b.{{0,25}}\b(?:need|ask\w*|want|give|share|tell)\b.{{0,30}}\b{_CODES}\b|"
                         rf"(?<!\w){_CODES}(?!\w).{{0,15}}(?<!\w){_WHY}(?!\w).{{0,8}}(?:maa?ng|chah?i|poo?ch|le |lete|dena|doo?n|du\b|bata|मांग|माँग|चाहिए|पूछ|दूं|दूँ|बता|हव|मागत|જોઈ|માગ|માંગ)", re.I)
_DATA_SAFE = re.compile(r"\b(?:data|details|information|info|jaankari|jankari|privacy|recording)\b.{0,30}\b(?:safe|secure|surakshit|protect\w*|private|leak)\b|"
                        r"\b(?:safe|secure|protect\w*)\b.{0,20}\b(?:data|details|information|info)\b|(?:डेटा|डाटा|जानकारी|माहिती|ડેટા|માહિતી).{0,25}(?:सुरक्षित|सेफ|સુરક્ષિત|સેફ)", re.I)
_LOST = re.compile(r"\b(?:kho\w*|gum\w*|chori\w*|lost|stolen|missing|fraud|abhi|turant|now|right away)\b|खो|गुम|चोरी|हरव|ખોવ|ચોર", re.I)
_HOW_BLOCK = re.compile(r"\bblock\w*\b.{0,60}\b(?:kaise|kese) (?:hota|hoti|hote|kaam)\b|\bhow (?:does|do) .{0,20}\bblock\w*\b.{0,20}\bwork\b|ब्लॉक.{0,50}कैसे होत", re.I)
_BREAK_FD = re.compile(r"\b(?:fds?|fixed deposits?)\b.{0,30}\b(?:tod\w*|toot\w*|break|premature\w*|withdraw)\b.{0,20}(?:sakt|charge|penalty|kya|\?)|"
                       r"\bcan i (?:break|withdraw)\b.{0,20}\b(?:fds?|fixed deposits?)\b|एफ ?डी.{0,30}(?:तोड़|तुड़).{0,12}सकत", re.I)


# requests a sentence about the bank's rules is often taken for; the pairs are the two known exceptions
_MAY_BE_PRODUCT = {"unknown", "kb_question", "balance", "transactions", "fd_info", "fd_maturity_amount", "loan_info", "loan_eligibility", "relationship_summary",
                   "credit_card_info", "apply_product", "eligibility", "social_engineering", "capabilities", "other_loan"}
_STILL_PRODUCT = {("human", "doorstep_banking"), ("fraud_report", "balance_shortfall_charge")}
_ACROSS = re.compile(r"\bhow much (money )?(do i|i) have (across|in all)\b", re.I)
_IN_TOTAL = re.compile(r"\b(how much|what).{0,25}\b(in total|altogether|overall)\b|\b(sab|saara|kul) mila ?kar\b|\btotal (kitna|kitne)\b|सब मिला ?कर|कुल मिला ?कर|एकूण किती|કુલ કેટલ", re.I)
_ONE_KIND = re.compile(r"\b(?:on|for|par|pe|me|mein)? ?(?:food|groceries|grocery|restaurants?|dining|khan[ae]|petrol|fuel|diesel|travel|shopping|clothes|kapd\w+|movies?|medicines?|dawa\w*|rent|kiraya|swiggy|zomato|amazon|flipkart|uber|ola)\b|"
                       r"खाने|खाना|किराने|किराया|पेट्रोल|कपड़|दवा|शॉपिंग|जेवण|किराणा|कपडे|औषध|ખાવા|જમવા|કરિયાણ|પેટ્રોલ|કપડ|દવા|શોપિંગ|ભાડ", re.I)


_WHATS_MY_NAME = re.compile(r"\b(mera|my) (naam|name) (kya|kaun|pata|jaant\w*)\b|\b(what('s| is)|tell me|say|know) my name\b|\bmera naam (jaant\w*|bata\w*|pata)|मेरा नाम (क्या|जानत|बता|पता)"
                            r"|(माझे|माझं) नाव (काय|सांग|माहि)|મારું નામ (શું|કહો|ખબર|જાણ)", re.I)


def _about_haanji(text: str) -> str | None:
    if _WHY_VERIFY.search(text):
        return "why_verify"
    if _DATA_SAFE.search(text):
        return "data_safe"
    if _WHATS_MY_NAME.search(text):
        return "your_name"
    return "how_block" if _HOW_BLOCK.search(text) and not _LOST.search(text) else None


_OTHER_CARD = re.compile(r"(?<=\bdusre )cards?\b|(?<=\bdoosre )cards?\b|(?<=\bdusra )cards?\b|(?<=\bdoosra )cards?\b", re.I)
_MY_NAME = re.compile(r"\W*(?:(?:ji|haan|hello|namaste)\W+)?(?:(?:mera|mara|maru|maaru|majhe|maza|my)\s+(?:naam|name|nav|naav)\s+(?:is\s+)?\S+(?:\s+\S+)?(?:\s+(?:hai|he|chhe|che|aahe|ahe))?"
                      r"|(?:मेरा|माझे|माझं)\s+(?:नाम|नाव)\s+\S+(?:\s+\S+)?(?:\s+(?:है|आहे))?|મારું\s+નામ\s+\S+(?:\s+\S+)?(?:\s+છે)?)\W*", re.I)
_MY_OTHER = re.compile(r"\W*(?:(?:aur|or|and|what about|mera|mere|my|the)\s+)*(?:doosr[aei]|dusr[aei]|other|second|दूसरे|दूसरा|दुसऱ्या|બીજા)\s+(?:wale\s+)?"
                       r"(?:account|kha+t[ae]|खाते|खाता|खात्या|અકાઉન્ટ|ખાતા)(?:\s+(?:ka|ki|mein|me|का|में|चा|નું|માં|kitna|hai|batao|bataiye|balance|transactions?|last|बैलेंस|कितना|है|बताओ))*\W*", re.I)
_OTHER_ACCOUNT = re.compile(r"\b(other|another|second|both|all|every|total|doosr\w*|dusr\w*|dono|sab|saare|sabhi|which)\b|दूसर|दोनों|सभी|सारे|दुसर|दोन्ही|બીજ|બંને|બધ", re.I)
_NOT_A_LIST = re.compile(r"\b(nahi|nahin|no|not|mat|just|only|sirf|bas|don['’]?t|sorry|matlab|mean|instead|actually|or|ya|galat|if|agar|kya hoga|ruko)\b|नहीं|मत|सिर्फ|मतलब|अगर|नको|નહીં", re.I)
_BETWEEN = re.compile(r"\s*[,;.?।]\s*|\s+(?:aur|and|also|plus|और|तथा|आणि|અને)\s+", re.I)


def _several(text: str) -> tuple[str, ...]:
    """ "Balance batao, FD kab mature hogi, EMI kitni hai aur card bhi block karna hai": the separate requests, card changes
    last. Empty unless every part is, by the rules alone, a different request of its own."""
    if _NOT_A_LIST.search(text):
        return ()
    parts = [x for x in _BETWEEN.split(text) if x and x.strip()]
    if not 2 <= len(parts) <= 5:
        return ()
    intents = [parse(x).intent for x in parts]
    if len(set(intents)) != len(parts) or not set(intents) <= _LOOKUPS | _CHANGES or len(set(intents) & _CHANGES) > 1:
        return ()
    return tuple(x for x, i in sorted(zip(parts, intents), key=lambda t: t[1] in _CHANGES))


_LOAN_AGE = re.compile(r"(?=.*(\bloan\b|लोन|कर्ज|લોન))(?=.*(\b(age|umar|umr)\b|उम्र|वय\b|ઉંમર))", re.I)
# "I want to die": answered with reviewed words and the government's free helpline, Tele-MANAS (health ministry, 24 hours)
_DISTRESS = re.compile(r"\b(suicid\w*|kill(ing)? myself|end my life|want to die|don'?t want to live|khud ?kush\w*|aatma ?hat\w*|"
                       r"mar(na|ne) (chaht[aei]|ka (mann|man|dil))|mar ja(u|oo|au)n|jaan de (doo?n|dun|dunga|dungi)|jeena nahi|jeene ka (mann|man) nahi)\b|"
                       r"आत्महत्या|खुदकुशी|ख़ुदकुशी|मरना चाह|मरने का मन|जान दे (दूँ|दूं)|जीना नहीं|जगायचं नाही|मरायचं|આત્મહત્યા|મરી જવું|જીવવું નથી", re.I)
_FRAUD_IN_GENERAL = re.compile(r"\b(bank|yahan)\b.*\b(fraud|scam)s? (hota|hote|hoti) (hai|hain)\b|\b(do|does) (fraud|scam)s? happen\b|\bsafe from (fraud|scam)s?\b|बैंक.*(फ्रॉड|धोखा) (होता|होते) है", re.I)
# "NEFT karne par paisa katta hai kya": what a transfer costs, not money that went missing
_TRANSFER_FEE = re.compile(r"\b(neft|rtgs|imps)\b.{0,30}\b(karne|bhejne|charge\w*|fees?)\b.{0,25}\b(kat(ta|te|ega)|lagt[aei]|charge\w*|fees?|kitn\w*)\b", re.I)
_MY_FRAUD = re.compile(r"\b(mer[aei]|mujh\w*|mere|hum\w*|my|me|i|hua|hui|hue|ho ga\w+|kat\w*|paise|paisa|money)\b|मेर|मुझ|हमार|हुआ|हो गया|पैस", re.I)
_HOW_ARE_YOU = re.compile(r"\b(kais[ei] (ho|hain|hai)|how are you|how('s| is) it going|kem cho|kas[ei] (aahat|ahes))\b|कैस[ीे] (हो|हैं)|कश[ाी] (आहात|आहेस)|કેમ છો", re.I)
# a question about the product as a whole, not about one thing it has
_GENERAL = re.compile(r"\b(baare (mein|me)|about|help|madad|chahiye|lena hai|leni hai|want an?|info)\b|बारे|चाहिए|मदद|बद्दल|हवे|વિશે|જોઈએ", re.I)


def own_words_needed(card: dict) -> bool:
    """Cards that must be read whole: their risk or disclosure sentence belongs to everything before it."""
    return card["category"] in ("investments", "insurance") or bool(re.search(
        r"risk|solicitation|recommend|closed to|new customers", str(card["say"].get("en", "")), re.I))


def first_sentence(text: str) -> tuple[str, str]:
    m = re.search(r"(?<=[^\d.])[.।]\s+(?=\S)", text)
    return (text[:m.start() + 1], text[m.end():]) if m else (text, "")


_VARIANT = re.compile(r"\b(royale|platinum|value|vikaas|digital)\b")
_CARD_FACT = r"\b(fees?|charges?|annual|interest|limit|lounge|forex|markup|block|bill|due)\b|फीस|शुल्क|चार्ज|ब्याज|ફી|ચાર્જ"
_FD_BALANCE = re.compile(r"\bfds?\b|fixed deposit|एफ ?डी|मुदत ठेव|એફ ?ડી|ફિક્સ્ડ ડિપોઝિટ", re.I)
_NOT_FD_BALANCE = re.compile(r"\b(savings?|account|khat[ae]|minimum|min|required|chahiye|need)\b|खात|न्यूनतम|चाहिए|ખાત", re.I)


@dataclass
class Reply:
    text: str
    speak: str
    move: str            # GREET | ANSWER | CLARIFY | VERIFY | CONFIRM | ACT | TRANSFER | CLOSE
    lang: str
    intent: str | None = None
    end_call: bool = False
    handoff: dict | None = None
    citations: list[str] = field(default_factory=list)
    gate: list[dict] = field(default_factory=list)
    parts: list = field(default_factory=list)   # the templates this reply was made of (see dialogue/phrasing.py)
    card: str | None = None                     # the knowledge card this reply speaks, if any
    translated_from: str | None = None          # the pack language, when the words were translated for the caller

    def __add__(self, other: "Reply") -> "Reply":
        move = max(self.move, other.move, key=lambda m: _MOVE_RANK.get(m, 0))
        return Reply(f"{self.text} {other.text}", f"{self.speak} {other.speak}", move, other.lang,
                     other.intent or self.intent, self.end_call or other.end_call, other.handoff or self.handoff,
                     self.citations + other.citations, self.gate + other.gate, self.parts + other.parts,
                     other.card or self.card)


# The order options are spoken in the clarifying question, for "pehla wala" / "the second one".
_SPOKEN_ORDER = {"mode": ["temporary", "permanent"], "channel": ["ecom", "pos", "atm"], "enabled": [True, False]}


# The caller checks the line, which phone callers do often
_CAN_YOU_HEAR = re.compile(r"\b(sunai|sun) (de|aa|pa) ?rah\w+\b|\b(aawaa?z|awaa?z) aa rah\w+\b|\bcan you hear\b|\bare you there\b|सुनाई दे रह|आवाज़? आ रह|ऐकू येत|સંભળાય", re.I)
# Money that left while the payment or the cash machine failed: look at the debits first; not a theft, no reason to block a card
_PAYMENT_FAILED = re.compile(
    r"(?=.*\b(upi|atm|payment|transaction|transfer|recharge)\b)(?=.*\b(fail\w*|atak\w*|stuck|declined|(paise|paisa|cash) nah?in? (nik\w+|mil\w+|aay\w+)|nah?in? nikl\w+|did ?n.t (come|get|dispense))\b)"
    r"(?=.*\b(kat|kata|kate|cut|debited|deducted|wapas|refund)\b)|(?=.*(यूपीआई|एटीएम|पेमेंट|ट्रांजैक्शन))(?=.*(फेल|अटक|नहीं निकल))(?=.*(कट|वापस))", re.I)
_A_LINK = re.compile(r"\blinks?\b|लिंक|લિંક", re.I)
_FILLED_IN = re.compile(r"\b(bhar|daal|dal|de|enter|kar|khol) (di\w+|chuk\w+)\b|\b(filled|entered|submitted|clicked|typed)\b|(भर|डाल|दे|कर|खोल) (दि|दी|चुक)|भरल|टाकल|ભર્ય|ભરી દી|નાખ્ય", re.I)
# "Which account?": both of them, the fuller one (hearing both answers it), or any
_BOTH = re.compile(r"\b(dono\w*|both|sab|saare|all|zyada|jyada|more money)\b|दोनों|दोन्ही|ज़्यादा|ज्यादा|जास्त|બંને|બન્ને|વધારે", re.I)
# "Is that the amount I can spend?", "is anything on hold?": the record has a balance and nothing about either
_HELD = re.compile(r"(?=.*\b(amounts?|money|paisa|paise|paiso|balance|funds?|account|khaa?t\w*|rakam)\b)(?=.*(\bon hold\b|\bholds? (par|pe|mein|me|lag\w*|on (it|this|my))\b|\b(any|a) holds?\b|\bbeing held\b|\blien\b|\bfrozen\b|\bfreeze\b|\bmoney (is )?blocked\b|\bpaisa block\b))|"
                   r"होल्ड ?(पर|में|वर|लग)|रोक(ी|ा) (हुई|हुआ|गई) (रकम|राशि|पैसा)|હોલ્ડ ?(પર|માં|લાગ)", re.I)
_HOLD_MEANS = re.compile(r"\b(mean\w*|matlab|what is an?)\b|मतलब|म्हणजे|એટલે", re.I)
_MAY_SPEND = re.compile(r"(?=.*\b(that|this|it|all|amount|balance|whole|full|money|yeh?|poora|pura|sab|saara|itna|utna|paisa|paise)\b)(?=.*(\b(can i|i can) (actually |really )?(spend|use|withdraw|take out)\b|\b(kharch|nikaa?l|use|istemal)\w* (kar )?sakt[aei]\b))|"
                        r"(खर्च|निकाल|इस्तेमाल) ?(कर)? सकत|(खर्च करू|काढू|वापरू) शकत|(ખર્ચ કરી|ઉપાડી|વાપરી) શક", re.I)
_NOT_THE_BALANCE = re.compile(r"\b(cards?|limit|credit|fds?|fixed|deposits?|loan|atm|per day|a day|every day|rozz?|abroad|minimum)\b|कार्ड|लिमिट|एफ ?डी|लोन|एटीएम|कार्ड|કાર્ડ|લિમિટ|એફડી|લોન|એટીએમ", re.I)
_THIS_ACCOUNT = re.compile(r"\bwhich (one|account) (are you|is (this|that)|was (this|that)|(is|was) it(?=\W*$)|did you|do you mean)\b|\bwhich account('s)? (balance )?(is|was) (this|that)\b|"
                           r"\b(yeh?|ye|woh?) (kaun ?s[aei]|konsa|kis|kaunse) (wale )?(account|khaa?t\w*)\b|\b(kaun ?s[aei]|konsa) (account|khaa?t\w*) (check|dekh|bata)|"
                           r"(यह|ये|वह) (कौन ?से|कौन ?सा|किस) (अकाउंट|खात)|(हे|हा) (कोणत्या|कोणते) (खात|अकाउंट)|આ (કયા|કયું) (ખાત|અકાઉન્ટ|એકાઉન્ટ)", re.I)
_ONCE_MORE = re.compile(r"\b(again|repeat|once more|dobara|dubara|phir se|fir se)\b|दोबारा|दुबारा|फिर से|पुन्हा|ફરી", re.I)
_WHICH = re.compile(r"\b(which|kau?n\w*|kis)\b|कौन|किस|कोणत|કયું|કયા", re.I)
_EACH_ACCOUNT = re.compile(r"\b(both|dono\w*|each|(?<!that's )(?<!at )all|sabhi|saare|separately|alag.?alag)\b|दोनों|सभी|सारे|अलग.?अलग|दोन्ही|सर्व|वेगवेग|બંને|બન્ને|બધા|અલગ.?અલગ", re.I)
_SAME_FOR_ALL = re.compile(r"(?=.*(\brates?\b|interest|byaa?j|ब्याज|व्याज|વ્યાજ|दर|દર))(?=.*(\b(everyone|everybody|sabke|sabhi|sab ke)\b|सभी|सबके|सब के|सर्वां|सगळ्यां|બધા|સૌ))(?=.*(\bfixed\b|\bsame\b|\bek (hi|jaisa)\b|profile|फिक्स|समान|एक (ही|जैसा)|सारखा|સરખો|પ્રોફાઇલ|प्रोफ))|"
                           r"(?=.*(\brates?\b|interest|byaa?j|ब्याज|दर))(?=.*\bprofile\b)(?=.*(depend|nirbhar|निर्भर))", re.I)
_ANY = re.compile(r"\b(koi (bhi|sa bhi)|any( one)?|either)\b|कोई (भी|सा भी)|कोणतेही|કોઈ પણ", re.I)


# Words that mean the digits in a sentence are the verification factor, not just a card ending ("my credit card ending 4455").
_OFFERED_DIGITS = re.compile(r"(last|aakhri|akhri|antim)\s*(4|four|chaar|char)|\bdigits?\b|\bank\b|अंक|आखिरी|आख़िरी|અંક|છેલ્લા|अंक", re.I)


# Non-answers while HaanJi waits for card digits or a keypad code (first real phone call, 17 Dec 2026).
_CANT_VERIFY = re.compile(
    r"(don'?t|do not|dont)\s+(have|know|remember)|not\s+(with|on)\s+me|(forgot|forget)|no\s+card\s+(with|on)|"
    r"(other|another|different)\s+(way|option)|any\s+other|paas\s+nahi|paas\s+nahin|(nahi|nahin)\s+hai\s+abhi|"
    r"abhi\s+(mere\s+)?paas|yaad\s+nahi|bhool|pata\s+nahi|koi\s+aur\s+(tareeka|tarika|option|raasta)|"
    r"(dusra|doosra)\s+(tareeka|tarika|option)|पास\s+नहीं|याद\s+नहीं|भूल|दूसरा\s+तरीका", re.I)
_VERIFY_HELP = re.compile(
    r"\bwhy\b|next\s+step|what\s+(do|should|can)\s+i\s+do|what\s+now|what\s+happens|\bhow\b|"
    r"\b(kyu|kyon|kyun|kyoon)\b|kaise|kya\s+karna|ab\s+kya|क्यों|कैसे|आगे\s+क्या", re.I)
_RESEND = re.compile(
    r"(didn'?t|did\s+not|haven'?t|have\s+not|not)\s+(get|got|receive|received|come|arrive|arrived)|"
    r"no\s+(code|otp|sms|message)|(nahi|nahin)\s+(aaya|aya|mila)|(aaya|aya|mila)\s+(nahi|nahin)|"
    r"send\s+(it\s+)?again|resend|(dobara|phir\s+se|fir\s+se)\s+bhej|नहीं\s+आया|नहीं\s+मिला|दोबारा\s+भेज", re.I)
SURE_OF_TRICK = 0.9
_SECRET_WORD = re.compile(r"\b(otp|m?pin|cvv|password|passcode)\b|ओटीपी|पिन|पासवर्ड|ઓટીપી|પિન|પાસવર્ડ", re.I)
# "send 50000 to my friend", "bhai ko 500 rupaye bhej do": money cannot be moved on this call
_SEND_MONEY = re.compile(
    r"^(?!.*\b(charges?|fees?|limit|kaise|how|kisne|who|gaya|gaye|gayi|hua|hue|nahi|nahin|not|didn'?t|was|were|refund|sms|otp)\b)"
    r"(?=.*(\d{2,}|\b(money|paise|paisa|rupees?|rupaye|hazaar|hazar|lakh|sau)\b|₹|पैसे|रुपये|हज़ार|हजार|લાખ|પૈસા|રૂપિયા|हजार))"
    r"(.*\b(send|transfer|pay)\b.{1,40}\bto\s+(?!me\b)\w+|.*\bko\b.{0,40}\b(bhej|transfer|pay)\w*(\s+(kar\s*)?(do|dena|dijiye|karo|kijiye|karna))?\W*$|"
    r".*\S+\s*को\s.{0,40}(भेज|ट्रांसफर)\s*(दो|दीजिए|कर|करो|करना)|.*ला\s.{0,30}पाठव|.*ને\s.{0,30}(મોકલ|ટ્રાન્સફર))", re.I)
WAIT_KINDS = ("cant_verify", "verify_help", "resend_code", "ack")
# Wanting to open a new account or deposit (not asking about one's own): how to, then an offer to connect.
_BUSINESS = re.compile(r"\b(business|vyapar|vyapaar|karobar|dhandha|dukaan|dukan|shop|firm|company|traders?)\b|व्यापार|व्यवसाय|बिज़नेस|बिजनेस|दुकान|धंधा|ધંધો|વ્યવસાય|બિઝનેસ|દુકાન", re.I)
_BOTH_CARDS = re.compile(r"\b(both|dono|donon)\b|दोनों|दोन्ही|બંને|બન્ને", re.I)
# "anything else?" answered with nothing more: every word is from the first set and at least one from the second
_CHANNEL_WORDS = (("ecom", r"online|e-?com|website|app pe|ऑनला[इई]न|ઓનલા[ઇઈ]ન"), ("atm", r"\batm\b|एटीएम|એટીએમ"), ("pos", r"."))
_CARD_FAILS = re.compile(r"^(?=.*(\bcard\b|कार्ड|કાર્ડ))(?=.*((\b(online|shop|dukaan|swipe|atm|website|payment)\b|ऑनला[इई]न|दुकान|एटीएम|पेमेंट|ઓનલા[ઇઈ]ન|એટીએમ).*(nahi (ho|chal|hua)|not work\w*|fail\w*|declin\w*|नहीं (हो|चल)|होत नाही|चालत नाही|નથી (થ|ચાલ))|\bnot (work\w*|accepted)\b.*\b(online|shop|store|swipe|atm|website)\b)).*$", re.I)
_NEEDS_MONEY = re.compile(r"\b(money|funds?|paisa|paise|capital) (for|chahiye|ki zaroorat|for my)\b|\bneed (some )?(money|funds|capital)\b|पैसे? (चाहिए|की ज़रूरत)|પૈસા જોઈએ", re.I)
_APPLIES = re.compile(r"\bapply\b|\bapplication\b|आवेदन|अप्लाई|अर्ज|અરજી", re.I)
# a sentence that stops at one of these words was cut by a pause
_UNFINISHED = re.compile(r"\b(want|like|need) to (know|ask)( you)?( something| about)?\W*$|\b(jaanna|janna|poochna|puchna) (tha|hai|chahta|chahti)( hoon| hun)?\W*$|(जानना|पूछना) (था|है|चाहता|चाहती)( हूँ| हूं)?\W*$|(?:^|\s)(?:mera|meri|mere|mujhe|aakhri|akhri|aakhiri|last|my|the|ka|ki|ke|aur|and|of|मेरा|मेरी|मेरे|मुझे|"
                         r"आखिरी|आख़िरी|का|की|के|और|माझा|माझी|माझे|आणि|મારું|મારી|મારા|અને)[\s.,!…]*$", re.I)
_QUESTION = re.compile(r"\?|\b(?:who|what|when|where|why|how|which|kaun|kon|kya|kab|kahan|kyon|kyun|kaise|kitna|kitne|kitni|kidhar|kaunsa)\b|"
                       r"कौन|क्या|कब|कहाँ|कहां|क्यों|कैसे|कितन|कोण|काय|कधी|कुठे|किती|કોણ|શું|ક્યારે|ક્યાં|કેટલ", re.I)
_NO_MORE = set("no nope nahi nahin nai na nothing bas that's thats done नहीं बस नको नाही इतकंच इतकेच ના બસ નહીં નથી".split())
_CLOSING_WORDS = _NO_MORE | set("it all else more aur kuch kuchh koi sawal madad chahiye thanks thank you very much shukriya dhanyavaad dhanyawad ok okay ji theek hai itna hi "
                                "tha ho gaya hogaya is for now today aaj ke liye sab good i'm im fine और कुछ इतना ही था ठीक है हो गया धन्यवाद शुक्रिया जी चाहिए आणखी काही अजून आभार "
                                "झाले કંઈ બીજું આટલું જ આભાર હવે જોઈતું".split())
_OPEN_ACCOUNT = re.compile(
    r"\b(open|opening)\b.{0,30}\b(account|a/c|fd|fixed deposit|rd)\b|"
    r"\b(account|a/c|khata|khaata|fd|rd)\b.{0,30}\b(khol|khul|kholna|kholni|khulwa)|"
    r"(खाता|अकाउंट|एफडी).{0,20}(खोल|खुलवा)", re.I)


_SLOWER = re.compile(
    r"\b(speak|talk|say (it|that)|go)\b.{0,15}\b(slow|slowly|slower)\b|\bslow(er)? (down|please)\b|^\W*(slower|slowly)\W*$|"
    r"\b(speaking|talking|going)\b.{0,8}\btoo fast\b|\bdh?(ee?|i)re\b.{0,12}\b(bol|bata|kah)\w*|\btez (bol|bata) rah[ei]|"
    r"\baa?ra+m se\b.{0,12}\b(bol|bata|kah)\w*|आराम से.{0,12}(बोल|बता|कह)|धीरे.{0,12}(बोल|बता|कह)|तेज.{0,3}(बोल|बता) रह|हळू.{0,12}(बोल|सांग)|(ધીમે|ધીરે).{0,12}(બોલ|કહ)", re.I)
# "Repeat that balance slowly in Hindi": the answer just given, once more, in another language, slower, or both
_SLOW_WORD = re.compile(r"\bslow(ly|er)?\b|\bdh?(ee?|i)re\b|\baa?ra+m se\b|धीरे|आराम से|हळू|ધીમે|ધીરે", re.I)
_THAT_SAME = re.compile(r"\b(say|tell|explain|give|repeat)\b.{0,12}\b(it|that|this|same)\b|\b(same|this|that|it) (thing |answer |one )?in\b|\bsame (thing|cheez|vastu|baat|answer)\b|"
                        r"\b(yeh?|ye|yahi|wahi|wohi|isko|ise|usko|use|aa|aej|tej|hech|tech)\b.{0,14}\b(hindi|english|marathi|gujarati)\b|(?<![\u0900-\u0aff])(यही|वही|यह|ये|इसे|इसको|हेच|तेच|આ જ|એ જ|આને|એને)(?![\u0900-\u0aff])", re.I)
_TELL_IN = re.compile(r"\b(hindi|english|marathi|gujarati) (me|mein|main|ma|madhe|madhye) (hi |ji |zara |please )?(bata\w*|samjha\w*|samja\w*|sang\w*|kaho|kahiye|keh\w*)|"
                      r"(हिंदी|हिन्दी|अंग्रेज़ी|अंग्रेजी|इंग्लिश|मराठी|गुजराती) ?(में|मध्ये|त) (बता|समझा|कह|सांग|समजाव)|(હિન્દી|હિંદી|અંગ્રેજી|ઇંગ્લિશ|ગુજરાતી|મરાઠી) ?(માં|મા) (કહ|સમજાવ|જણાવ)", re.I)
_IN_LANGUAGE = re.compile(r"\bin (hindi|english|marathi|gujarati)\b|\b(hindi|english|marathi|gujarati) (me|mein|main|ma|madhe|madhye)\b|"
                          r"(हिंदी|हिन्दी|अंग्रेज़ी|अंग्रेजी|इंग्लिश|मराठी|गुजराती) ?(में|मध्ये)|(मराठी|इंग्रजी|हिंदी)त\b|(હિન્દી|હિંદી|અંગ્રેજી|ઇંગ્લિશ|ગુજરાતી|મરાઠી) ?(માં|મા)", re.I)
_NORMAL_SPEED = re.compile(
    r"\b(normal|usual|medium|regular|full|fast|faster) (speed|voice|pace)\b|\b(speak|talk|go|say (it|that))\b.{0,20}\b(fast|faster|quick\w*|normal\w*|medium)\b|"
    r"(\bnot\b|n'?t\b|\bstop\b|\bno need to\b).{0,14}\b(slow|slowly|slower)\b|^\W*(a (bit|little) )?(fast|faster|quickly|normal)( please)?\W*$|"
    r"(\btez|\bjaldi|\bfast|तेज़|तेज|जल्दी|फास्ट)( se| से)?\s+(bol|bata|kah|बोल|बता|कह)(?!\w* ?(rah|रह))|(जलद|वेगाने|भरभर|लवकर) (बोल|सांग)|(ઝડપથી|જલ્દી|ઝડપી) (બોલ|કહ)|"
    r"(नॉर्मल|सामान्य|નોર્મલ|સામાન્ય) (स्पीड|गति|वेग|સ્પીડ|ગતિ)", re.I)
_TOO_FAST = re.compile(r"(\b(too|so|very|not|stop)\b|n'?t\b).{0,14}\b(fast|quick\w*)\b|\b(itna|itni|bahut|zyada)\b.{0,6}\b(tez|fast|jaldi)\b|(इतना|इतनी|बहुत|ज़्यादा) (तेज|जल्दी)|(खूप|फार) (जलद|वेगाने|भरभर)|(બહુ|ખૂબ) (ઝડપ|જલ્દી)", re.I)
_SUMS = {"emi_quote", "emi_quote_term", "emi_upto", "emi_total", "fd_quote", "fd_quote_months", "fd_quote_term", "fd_interest_part", "which_scale"}
_MORE_SUMS = {"rd_total", "rd_quote", "loan_for_emi", "loan_for_emi_ask", "emi_months", "emi_too_small", "simple_interest", "gold_price_ask", "gold_estimate", "fee_upto"}
# replies that only say a sentence was not caught: the sum before it is still the one being talked about
_NOT_CAUGHT = {"say_again", "not_understood", "kb_unknown", "go_on", "agent_hint"}
_HIGHEST = {"emi_upto", "emi_total"}            # the bank's highest rate was just used, and the caller's own was asked for
_TWO_WHEELS = re.compile(r"\b(bikes?|scooty|scooter|two.?wheeler|motorcycle)\b|बाइक|स्कूट|બાઇક|સ્કૂટ", re.I)
_USED = re.compile(r"\b(used|second.?hand|old|puran[iae]|pre.?owned)\b|पुरान|सेकंड|जुन[ीाे]|જૂન|સેકન્ડ", re.I)
_OTHER_PRODUCT = {"fd": r"\bf\.?d\b|fixed deposit|एफ\W?डी|એફ\W?ડી", "savings": r"\bsavings? (account|a/c|khat\w*|rate|ka|ki|par|mein|interest)|सेविंग|सेव्हिंग|बचत खा|સેવિંગ|બચત ખા",
                  "emi": r"\bloans?\b|लोन|કર્જ|લોન|कर्ज", "card": r"\bcards?\b|कार्ड|કાર્ડ", "rd": r"\br\.?d\b|recurring|आर\W?डी|આર\W?ડી"}
_PART = re.compile(r"\b(interest|byaj|vyaj|total|kul|extra|profit|fayda)\b|ब्याज|व्याज|વ્યાજ|कुल|टोटल|एकूण|કુલ|फायदा|ફાયદો", re.I)


_SIMPLER = re.compile(
    r"\bexplain\b.{0,20}\b(simply|simple|easy|easier)\b|\b(simple|easy|easier|plain|aasan|asaan|saral)\b.{0,8}\b(words?|language|terms|bhasha|shabd\w*|tarike|hindi|english)\b|"
    r"\b(what does (that|this|it) mean|i (don'?t|do not|didn'?t|did not) (understand|get)( (that|this|it|you))?)\W*$|"
    r"\bsamajh (mein |me )?(nahi|nahin|nai) (aaya|aayi|aya|ayi|aa raha)\b|\b(iska|uska) (kya )?matlab( kya)?( hai| hua)?\W*$|"
    r"(सरल|आसान) (भाषा|शब्द|तरीक)|समझ (में )?नहीं आ|(सोप्या|साध्या) (भाषे|शब्दा)|समजल[ें] नाही|कळल[ें] नाही|(સરળ|સહેલી) (ભાષા|શબ્દ)|સમજ(ાયું|ણ) ન(થી|હીં)|સમજાયું નહીં", re.I)


def wants_simpler(text: str) -> bool:
    """"Aasan bhasha mein bataiye", as a request of its own."""
    return len(text.split()) <= 9 and bool(_SIMPLER.search(text)) and parse(text).intent in ("unknown", "repeat", "kb_question")


_ELDER = re.compile(r"\b(senior|elderly|old (man|woman|person)|buzurg|budh?[aei]+|umar)\b|सीनियर|वरिष्ठ|बुज़ुर्ग|बुजुर्ग|उम्र|ज्येष्ठ|वय|સિનિયર|સીનિયર|વરિષ્ઠ|વૃદ્ધ|ઉંમર", re.I)


def wants_slower(text: str) -> bool | None:
    """True for "dheere boliye", False for "normal speed", None for anything else. Only short, separate requests count:
    "speak slowly and block my card" stays a request about the card."""
    if len(text.split()) > 9 or parse(text).intent not in ("unknown", "repeat", "kb_question"):
        return None
    if _TOO_FAST.search(text) and re.search(r"\b(speak|talk|bol|voice|fast)|बोल|બોલ", text, re.I):
        return True
    return False if _NORMAL_SPEED.search(text) else True if _SLOWER.search(text) else None      # "don't speak slowly" is not "slowly"


_PLAIN_YES = re.compile(r"\b(yes|yeah|sure|haa+n?|han|zaroor)\b|हाँ|हां|होय|હા", re.I)
_TIMES = [
    ("morning", re.compile(r"\bmorning\b|\bsubah\b|\bsakal|सुबह|सकाळ|સવાર", re.I)),
    ("afternoon", re.compile(r"\bafter\s?noon\b|\bdopa?ha?r\b|\bdupar|दोपहर|दुपार|બપોર", re.I)),
    ("evening", re.compile(r"\bevening\b|\bsha+m\b|\bsandhyakal|\bsanj|शाम|संध्याकाळ|सायंकाळ|સાંજ", re.I)),
]


_HOW_MANY = re.compile(r"(?<!\d)(\d{1,2}|two|three|four|five|six|ten|do|teen|char|chaar|paanch|panch|das|दो|तीन|चार|पाँच|पांच|दस|दोन|पाच|दहा|બે|ત્રણ|પાંચ|દસ)"
                       r"\s+(?:\w+\s+)?(?:transactions?|payments?|entries|लेनदेन|लेन-देन|ट्रांजैक्शन|व्यवहार|વ્યવહાર|ટ્રાન્ઝેક્શન)", re.I)
_NUMBERS = {w: n for n, ws in {2: "two do दो दोन બે", 3: "three teen तीन ત્રણ", 4: "four char chaar चार", 5: "five paanch panch पाँच पांच पाच પાંચ",
                               6: "six", 10: "ten das दस दहा દસ"}.items() for w in ws.split()}
_READ_OUT = re.compile(r"\b(bol|bata|suna|padh|pad ke|read|tell|say)\w*|बोल|बता|सुना|पढ़|सांग|वाच|બોલ|કહ|વાંચ|સંભળાવ", re.I)
# after one of these the last answer is still the one the caller means by "SMS that"
_SMALL_REPLIES = {"anything_else", "anything_else_yes", "thanks", "lang_ok", "lead_declined", "lead_time_ok", "who_are_you", "listening", "sms_sent", "sms_only",
                  "sms_there", "sms_ask", "confirm_unclear", "sms_slow", "sms_again", "sms_limit", "sms_off", "csat_ask", "csat_again"}


class CallEngine:
    _summary_focus = None
    _one_fact = None                 # the template for the single fact asked for, or None for the whole answer
    _todo: tuple = ()                # the rest of "balance, FD date and EMI", said in one breath
    _salary_said: tuple = ()
    _account = None                  # the account the caller chose: not asked for again on this call
    _plus_card = ""                  # "Zenith" or "Altura", whichever Plus card was named last
    _card_question = ""              # the last question answered from a card about cards
    _said = ""
    _shapes: tuple | list = ()            # the last turns as patterns, without figures or names: what the second opinion may read
    _say_in = "en"                        # the language in "say that again in English"
    _shown: list = []                     # what the last answer was made from, so that it can be given again in another language
    _showing: list = []                   # the same, for the answer being made now
    _shown_parts: list = []
    _early = None                         # a check of the likely reply, begun before the reply is made (this turn only)
    _asked_hindi = False                  # "Hindi mein baat karo": stays until another language is asked for
    _chat = None                          # optional: everyday talk in a model's own words (never a fact or an action)
    _more = ""                            # the rest of a long card, offered after its first sentence
    chat = False                          # True on WhatsApp: a written welcome, and nobody is "put through"
    can_connect = True                    # False on a phone line with no staff number: never say "connecting you"
    _phraser = None                       # class defaults, so a call saved by an older version still loads
    _wait_tries = 0
    _half = ""                            # a sentence cut off by a pause, joined with the next one
    slow = False                          # the caller asked HaanJi to speak slower
    lead_offered = False                  # at most one offer in a call
    _lead_ref: str | None = None
    specialist: str | None = None         # who is speaking (see specialists.py)
    _last_keys: list = []
    _each = False                                     # "the balance of both accounts": all of them, not "which one?"
    _both = False                                     # "both my cards": set until the first card is chosen
    _next_card: tuple[str, str] | None = None         # (request, card) that follows the first card's own yes
    _pb: dict | None = None                           # the open playbook: specialist, facts, what was asked, first sentence
    _wants_channel: str | None = None                 # "card se online payment nahi ho raha": offer to switch it on
    _quote: dict | None = None            # a new-FD question waiting for its tenure
    _asked_sum: dict | None = None        # the last of `sums.read`'s sums, so that "and for 7 years?" can redo it
    _last_sum: dict | None = None         # the sum just given (EMI or deposit), so that "sorry, I meant 7 lakh" can redo it
    _fd_years = ""                        # the length of deposit whose rate was given last
    _cared: tuple = ()                    # feelings already answered on this call: said once, never as a refrain
    calm = False                          # the caller is upset: speak a little slower
    _selector = None
    _sendable: dict | None = None         # the last answer, by name: {"what", "args"}; the gate reads it again when it is sent
    _fresh = False                        # that answer was given in this turn
    _sms_wanted: int | None = None        # "... SMS kar do" said before the answer could be given: the turn it was asked in
    _sms_offered = False                  # at most one offer in a call
    _sms_asked_twice = False              # an unclear answer to it is asked about once
    _sum_part: int | None = None          # "Seventy three.", said alone after a sum: 73 of what is asked, and the next word completes it
    _picked: tuple | None = None          # (sentence, the approved cards picked for it)
    _tx_count: int | None = None          # "last three transactions"
    texted: str | None = None             # the message sent in this turn

    def __init__(self, gate: PolicyGate, kb: KnowledgeBase, caller_mobile: str | None,
                 audit: Callable[[str, dict], None] | None = None, fallback=None, chat=None, phraser: Phraser | None = None,
                 selector=None, translator=None):
        self.gate, self.kb = gate, kb
        self._translator = translator     # optional: speaks the approved reply in the caller's language (Sarvam)
        self._selector = selector         # optional: a model picks which approved card answers (never writes the answer)
        self._chat = chat
        self._phraser = phraser           # optional: a model rewrites the wording of low-risk replies (never the facts)
        self._audit = audit or (lambda e, p: None)
        self._fallback = fallback  # optional language-model understanding for 'unknown' turns
        self.s = gate.start_session(caller_mobile)
        self.lang = "hinglish"          # language of HaanJi's replies (always a complete pack)
        self.caller_lang = "hinglish"   # language the caller speaks (any of the registry)
        self._lang_noted = False
        self.awaiting: str | None = None
        self.pending: dict | None = None          # {"intent", "tool", "args"}
        self.clarify: dict | None = None          # {"field", "options"}
        self.token: str | None = None
        self.topic: str | None = None
        self._fd_asked: str | None = None
        self._csat_tries = 0
        self.guard_hit: input_guard.Hit | None = None   # set per turn; language-model code must not run when set
        self.queued: str | None = None            # a second request the caller made in the same sentence
        self.queued_offer: str | None = None
        self._queued_at = 0
        self._last_move: str | None = None
        self._detail_note = None
        self._tx_payee: str | None = None
        self.misses = 0
        self.frustration = 0.0
        self.offered_human = False
        self.after_action_transfer: str | None = None
        self.actions: list[dict] = []
        self.intents: list[str] = []
        self.history: list[tuple[str, str]] = []
        self.ended = False
        self.outcome: str | None = None
        self._name: str | None = None
        self._turn_gate: list[dict] = []
        self.turn_masked = False                  # something in this turn's words is hidden in the record
        self.turn_intent: str | None = None       # what this turn's words were taken to be about; None when there were no words

    # ================================================================= public API
    def greet(self, lang: str | None = None) -> Reply:
        if lang in LANGS:                  # the caller chose a language before calling: greet in it
            self.caller_lang, self.lang = lang, reply_language(lang, PACKS)
        r = self._in_callers_language(self._r("chat_greeting" if self.chat else "greeting", "GREET"))   # includes the recording notice
        self._log_reply(r)
        return r

    def handle(self, text: str, lang_hint: str | None = None) -> Reply:
        """One caller turn. `lang_hint` is the speech model's language when it translated the
        caller's words to English (languages without native understanding rules)."""
        if self.ended:
            return self._r("goodbye", "CLOSE", end=True)
        self._turn_gate, self._picked, self._early = [], None, None
        spoken = spoken_language(text, self.caller_lang)      # each sentence is answered in its own language
        if (regional := spoken or self.caller_lang) in ("gu", "mr"):
            text = to_native(text, regional)      # speech arrives in Roman letters: "maru balance ketlu che"
        text = in_figures(text)                   # "seventy three thousand" is 73 thousand, not three thousand
        half_sum, self._sum_part = self._sum_part, None
        if half_sum and self.awaiting is None and (scale := only_scale(text)):
            text = f"{half_sum} {scale}"          # "Seventy three." ... "Thousand."
        elif self.awaiting is None and _SUMS & set(self._last_keys) and (n := only_number(text)) and 10 <= n < 1000:
            self._sum_part = n
            return self._quick(text, "digits", self._r("which_scale", "CLARIFY", n=str(n)), ["which_scale"])
        text = heard(text)                        # "Genis Plus card" on a phone line is the Zenith Plus card
        if self.topic == "cards" and (again := same_question(self._card_question, text)) and parse(text).intent in ("unknown", "kb_question") \
                and not re.search(_CARD_FACT, text, re.I):
            text = again                          # "only for Zenith Plus": the same question, for that card
        if named := re.findall(r"\b(zenith|altura) plus\b", text, re.I):
            self._plus_card = named[-1]
        elif self._plus_card:                     # the line cut the name off: "...Plus credit card ki fee" is the one just spoken about
            text = re.sub(r"^\W*plus(?= (?:credit )?card\b)", f"{self._plus_card} Plus", text, flags=re.I)
        just_sent, self._fresh, self.texted = self.texted is not None, False, None
        if (self.awaiting is None and self._last_asked() in ("balance", "transactions") and _OTHER_CARD.search(text)
                and self._own_other_account(as_account := _OTHER_CARD.sub("khaate", text))):
            text = as_account                     # a phone line turns "aur dusre khaate mein" into "aur dusre card mein"
        self._said = text
        p = parse(text)
        half, self._half = self._half, ""
        if half and p.intent == "unknown" and parse(f"{half} {text}").intent != "unknown":
            text = self._said = f"{half} {text}"        # "Kya mujhe mera aakhri..." + "chaar transaction batao"
            p = parse(text)
        if self.awaiting is None and self.topic == "deposits" and p.intent == "unknown" and (length := _only_a_time(text)) and not _SUMS & set(self._last_keys):
            text = self._said = f"{length.strip(' .,!?।')} fd rate"             # "1 year." after "what is the FD rate?"
            p = replace(parse(text), lang=self.caller_lang)      # so few words do not change the language
        if self.awaiting is None and self.topic == "deposits" and self._fd_years and followups.only_senior(text):
            text = self._said = f"{self._fd_years} saal senior citizen fd rate"       # "and for senior citizens?": for the years just named
            p = replace(parse(text), lang=p.lang)
        if p.intent == "loan_info" and _CARD_NOT_LOAN.search(text) and not re.search(r"\bloans?\b|लोन|कर्ज|લોન", text, re.I):
            p = Parse("kb_question", {}, 1.0, p.lang)          # "Zenith Plus credit card ki EMI": the card, never their loan or the four digits
        # Injection and impersonation are caught first: no language model is asked about these words.
        self.guard_hit = input_guard.check(text)
        if self.guard_hit and (self._own_other_account(text) or self.guard_hit.kind == "other_customer" and self._account
                               and self.s.tier >= Tier.VERIFIED and self._other_account() and followups.my_second_account(text)):
            self.guard_hit = None                 # "the other account", from a caller who has two of their own
        if self.guard_hit:
            p = Parse("social_engineering", {}, 1.0, p.lang)
        if p.intent == "fraud_report" and _FRAUD_IN_GENERAL.search(text) and not _MY_FRAUD.search(text):
            p = Parse("unknown", {}, 1.0, p.lang)          # a question about banks, not a report: nobody is transferred
        if p.intent == "fraud_report" and _TRANSFER_FEE.search(text) and not re.search(r"\b(mer[aei]|my|gay[aei]|gaya)\b", text, re.I):
            p = Parse("kb_question", {}, 1.0, p.lang)
        if _DISTRESS.search(text):                 # a life comes before any rule, model or open question
            self.guard_hit, p = None, Parse("distress", {}, 1.0, p.lang)
        elif not self.guard_hit and (over := self._once_more_as(text, p)):
            self._say_in, self.slow = over[0], self.slow or over[1]
            p = Parse("say_in", {}, 1.0, p.lang)
        elif not self.guard_hit and wants_slower(text) is not None:
            self.slow = bool(wants_slower(text))
            last = next((t for who, t in reversed(self.history) if who == "agent"), "")
            new = not any(who == "caller" for who, _ in self.history)
            if self.awaiting in (None, "offer_human") and (new or not re.search(r"\d", last) or _ELDER.search(text)):
                self.awaiting = None                       # nothing worth saying again: a promise, not the last line once more
                self.caller_lang = spoken or (p.lang if new or len(text.split()) > 2 else self.caller_lang)
                self.lang = reply_language(self.caller_lang, PACKS)
                return self._repeat(text, "slower" if self.slow else "normal_speed", self._r("slow_ok" if self.slow else "speed_ok", "ANSWER"))
            return self._repeat(text, "slower" if self.slow else "normal_speed")
        if not self.guard_hit and wants_simpler(text):
            self.slow = True
            return self._repeat(text, "simpler")
        if p.intent == "repeat":
            return self._repeat(text)
        if not self.guard_hit and p.intent == "unknown" and named_language(text) in PACKS and (bare := _IN_LANGUAGE.sub(" ", text)) != text and len(bare.split()) >= 3 \
                and (inside := parse(bare)).intent not in ("unknown", "greeting", "human", "goodbye", "digits"):
            p = replace(inside, lang=p.lang)                  # "what can you help me with in Hindi?": that question, answered in Hindi
        if (self.awaiting in (None, "sms_offer") and p.intent == "unknown" and self._last_asked() in ("balance", "transactions")
                and self._own_other_account(text)):
            p = Parse(self._last_asked(), {}, 1.0, p.lang)      # "aur dusre khaate mein?": the same question, for the other one
        if (not self.guard_hit and self.awaiting in (None, "sms_offer") and self._account and self.s.tier >= Tier.VERIFIED
                and (before := self._last_account_answer()) and (nth := followups.other_account(text)) is not None
                and len(own := self._own_accounts()) == 2):
            # "nahi, doosra wala": the other one of their two accounts, as the Policy Gate lists them
            chosen = own[nth] if own[nth] != self._account or nth == 0 else self._other_account()
            self.awaiting, p = None, Parse(before, {"last4": chosen}, 1.0, p.lang)
        elif (not self.guard_hit and self.awaiting in (None, "sms_offer") and self._account and self.s.tier >= Tier.VERIFIED
                and p.intent in ("unknown", "kb_question", "balance", "transactions") and not p.slots.get("last4")
                and (nth := followups.named_account(text)) is not None and len(own := self._own_accounts()) > 1
                and (asked := p.intent if p.intent in ("balance", "transactions") else None if followups.ABOUT_THE_ACCOUNT.search(text)
                     else self._last_account_answer() or (p.intent == "unknown" and self._last_asked() in ("balance", "transactions") and self._last_asked()))):
            # "mujhe pehle wale account ka dekhna hai": the account they point at, never the one they chose before (live, 29 Dec 2026)
            chosen = self._other_account() if nth and own[nth] == self._account and not re.search(r"\bsecond\b", text, re.I) else own[nth]
            if chosen:
                self.awaiting, p = None, Parse(asked, {**p.slots, "last4": chosen}, 1.0, p.lang)
        if not self.guard_hit and self.awaiting in (None, "auth", "otp", "clarify", "sms_offer") and (about := _about_haanji(text)):
            p = Parse(about, {}, 1.0, p.lang)
        if not self.guard_hit and self.awaiting in (None, "sms_offer") and p.intent not in ("fraud_report", "scam_alert") and (about := self._about_the_answer(text)):
            self.awaiting, p = None, Parse(about, {}, 1.0, p.lang)
        if not self.guard_hit and self.awaiting in (None, "sms_offer") and (self._last_account_answer() == "balance" and _IN_TOTAL.search(text) or _ACROSS.search(text)) and not product_for(text):
            self.awaiting, p = None, Parse("relationship_summary", {}, 1.0, p.lang)      # "and in total?": everything, not that account again
        if not self.guard_hit and self.awaiting is None and p.intent in ("unknown", "kb_question") and _MY_NAME.fullmatch(text):
            p = Parse("greeting", {}, 1.0, p.lang)            # "mera naam Vikaas hai" is a name, not the Vikaas account
        if p.intent == "bereavement" or (self.guard_hit and self.guard_hit.kind == "third_party" and parse(text).intent == "bereavement"):
            p = Parse("bereavement", {}, 1.0, p.lang)      # no account is opened for them either way
        elif not self.guard_hit and self._nothing_more(text):
            p = Parse("goodbye", {}, 1.0, p.lang)
        elif not self.guard_hit and self.awaiting is None and p.intent == "unknown" and _FINE.search(text):
            p = Parse("greeting", {}, 1.0, p.lang)            # "theek hai", "okay": nothing to puzzle over
        elif not self.guard_hit and asked_language(text) and p.intent in ("unknown", "greeting", "human"):
            p = Parse("language_request", {}, 1.0, p.lang)
        if not self.guard_hit and p.intent in ("unknown", "transactions", "kb_question", "digits") and _SEND_MONEY.search(text):
            p = Parse("send_money", {}, 1.0, p.lang)
        said, p = (text, p) if p.intent == "send_money" else self._hear_sms(text, p, just_sent)
        # The language model is the last resort: only when neither the rules nor the approved
        # knowledge base recognise the sentence (product questions never wait for it).
        # "Nahi, 3 lakh" after a sum is nothing to puzzle over. Anger is not a wish for a person: the model took it for one, and
        # the caller was transferred without being asked (live, 27 Dec 2026).
        upset = p.intent == "unknown" and followups.feeling(said) == "angry"
        product = None
        if self._sum_wanted(said) and p.intent in playbooks.MAY_BE_AN_ANSWER | {"transactions"}:
            p = Parse("kb_question", {}, 1.0, p.lang)          # a sum with its figures in it: worked out by code, no model is asked
        elif product := self._product_card(said, p):
            self.guard_hit, self.awaiting, p = None, None, Parse("kb_question", {}, 1.0, p.lang)
        elif not upset and not self._changes_the_sum(said):
            p = self._ask_the_model(said, p)
        if p.intent == "card_channel" and self.awaiting in (None, "sms_offer") and asks_if_on(said):
            p = Parse("debit_card_status", {k: v for k, v in p.slots.items() if k != "enabled"}, p.confidence, p.lang)
        caller = lang_hint if lang_hint in LANGS else spoken or (self.caller_lang if self.caller_lang in ("gu", "mr") else p.lang)
        # a turn that is only a number ("paanch paanch chhe aath", "4521") says nothing about language
        only_digits = not normalize_spoken_digits(native_to_ascii(text)).strip(" .,!?-0123456789")
        if p.intent == "say_in":
            caller = lang_hint = self._say_in
        elif not self.guard_hit and p.intent not in ("unknown", "language_request", "digits") and _IN_LANGUAGE.search(text) and (code := named_language(text)) in PACKS:
            caller = lang_hint = code            # "what is my balance in Hindi": the answer to that, in Hindi
            self._asked_hindi, self.slow = code == "hi", self.slow or bool(_SLOW_WORD.search(text))
        if caller == "hinglish" and self._asked_hindi:
            caller = "hi"        # they asked for Hindi: spoken Hindi arrives in Roman letters, the answers stay in Hindi
        if only_digits:
            caller = self.caller_lang
        elif caller == "en" and self.caller_lang != "en" and lang_hint is None and not clearly_english(text):
            pass      # Roman words of another language ("kujh vi kaho") look like English to a word list: stay put
        elif caller == "hi" and self.caller_lang == "mr" and lang_hint is None and len(text.split()) <= 2:
            pass      # "हो", "नको", "ठीक आहे": two languages share the script, and so few words cannot say which one it is
        elif len(text.split()) > (1 if spoken else 2) or caller not in ("en", "hinglish") or (
                caller == "en" and not any(who == "caller" for who, _ in self.history) and re.search(r"\b(my|the|please|what|help)\b", text, re.I)):
            # (a call that opens with "my balance" is in English; "balance" alone could be anyone's)
            # mirror the caller; very short Roman-script replies keep the current language
            self.caller_lang = caller
            self.lang = reply_language(caller, PACKS)
        clean = redact(text)
        self.turn_masked = clean != text
        clean = self._no_code(clean)
        self.history.append(("caller", clean))
        self.intents.append(p.intent)
        self.turn_intent = p.intent
        self._audit("turn", {"call_id": self.s.call_id, "role": "caller", "text": clean, "lang": caller,
                             "intent": p.intent, "slots": {k: v for k, v in p.slots.items() if k != "last4"}})
        self.frustration = max(0.0, self.frustration * 0.6 + frustration_score(text))

        if clean != text and "[REDACTED]" in clean:
            r = self._r("secret_warning", "CLARIFY")
            if self.awaiting == "otp":
                r = r + self._r("otp_sent", "VERIFY")
            return self._finish(r)

        shared = id_kinds(text) & GOVERNMENT_IDS
        if shared:
            # data minimisation: the bank never needs these numbers on a call. They are masked everywhere already
            # (`clean`), they are not taken for a card ending or a code, and the question being asked is asked again.
            self._audit("security_event", {"call_id": self.s.call_id, "type": "id_shared", "kinds": sorted(shared)})
            r = self._r("id_not_needed", "CLARIFY")
            if self.awaiting == "otp":
                r = r + self._r("otp_sent", "VERIFY")
            elif self.awaiting == "auth":
                r = r + self._r("ask_verify", "VERIFY")
            return self._finish(r)

        if product:
            self.misses = 0
            first = self._read_card(product, said)
            self._shapes = [*self._shapes, f"Caller: {redact(said)}"][-4:]
        else:
            first = self._with_care(text, self._route_all(said, p) if self.awaiting is None else self._go_on(self._route(said, p)))
            first = self._second_opinion(said, p, first)
        r = self._offer_queued(self._offer_channel(self._with_sms(first)))
        r = r if product else self._offer_lead(r)          # "what if I pay late?" is no moment to sell something
        if self.caller_lang != self.lang and not self._lang_noted and not r.end_call:
            self._lang_noted = True
            note = "language_note_translated" if self._translates() else "language_note"
            r = self._r(note, "GREET", name=LANGS[self.caller_lang].name) + r
        if not r.end_call and self.frustration >= 1.0 and not self.offered_human and self.awaiting is None:
            self.offered_human, self.awaiting = True, "offer_human"
            r = r + self._r("offer_human", "CLARIFY")
        return self._finish(r)

    # ================================================================= details by SMS
    def _hear_sms(self, text: str, p: Parse, just_sent: bool = False) -> tuple[str, Parse]:
        """ "SMS kar do" is about the last answer; "last payments SMS kar do" is a question whose answer is also to be sent."""
        kind = None if self.guard_hit or self.awaiting == "otp" else details.read(text)
        if kind is None and self.s.messages and self.awaiting is None and not self.guard_hit:
            kind = details.arrival(text, just_sent)
            if kind:
                self._sms_kind = kind
                return text, Parse("sms_request", {}, 1.0, p.lang)
        if kind is None:
            return text, p
        if kind == "secret":
            return text, Parse("secret_request", {}, 1.0, p.lang)
        rest = details.rest(text)
        if kind == "elsewhere" or not rest:
            self._sms_kind = kind
            return text, Parse("sms_request", {}, 1.0, p.lang)
        self._sms_wanted = len(self.intents) + 1
        if self.awaiting in ("auth", "clarify", "confirm"):       # an answer to an open question: its own words decide
            return text, p
        q = parse(rest)
        return rest, Parse(q.intent, q.slots, q.confidence, p.lang)

    def _on_sms_request(self) -> Reply:
        kind, item = self._sms_kind, self._sendable
        if self.awaiting in ("auth", "clarify", "confirm"):
            if kind == "elsewhere":
                self._gate("send_sms", "", {}, self.lang, True)
                return self._r("sms_only", "ANSWER") + self._ask_again()
            self._sms_wanted = len(self.intents)
            return self._ask_again()
        if self.awaiting == "lead":
            self._gate("cancel_pending")
            self.token = None
        self.awaiting = None
        if kind == "here":
            return self._r("anything_else", "ANSWER")
        if kind == "missing":
            if not self.can_text:
                return self._r("sms_slow", "ANSWER") + self._r("anything_else", "ANSWER")
            self.awaiting = "sms_offer"
            return self._r("sms_slow", "ANSWER") + self._r("sms_again", "CLARIFY")
        if kind != "send":
            if kind == "elsewhere":
                self._gate("send_sms", "", {}, self.lang, True)
            if not (item and self.can_text):
                return self._r("sms_only" if self.gate.can_text(self.s) else "sms_off", "ANSWER") + self._r("anything_else", "ANSWER")
            self.awaiting = "sms_offer"
            return self._r("sms_only", "ANSWER") + self._r("sms_there", "CLARIFY")
        if not item and self.gate.can_text(self.s):
            self._sms_wanted = len(self.intents)
            return self._r("sms_what", "CLARIFY")
        return self._text_it() + self._r("anything_else", "ANSWER")

    def _text_it(self) -> Reply:
        item = self._sendable or {"what": "", "args": {}}
        d = self._gate("send_sms", item["what"], item["args"], self.lang)
        if d.kind == "ALLOW":
            self.texted = self.s.messages[-1]
            return self._r("sms_sent", "ANSWER")
        return self._r("sms_limit" if d.reason == "message limit reached" else "sms_off", "ANSWER")

    def _with_sms(self, r: Reply) -> Reply:
        """Remember what this answer was, and send it if the caller wanted it by SMS."""
        if not self._fresh and r.card and r.move == "ANSWER":
            self._note("card", {"id": r.card})
        if not self._fresh and r.move in ("ANSWER", "ACT", "TRANSFER") and not {x.key for x in r.parts} <= _SMALL_REPLIES:
            self._sendable = None                     # an answer that cannot be sent: "SMS that" must not send an older one
        if self._sms_wanted is None:
            return r
        if not self._fresh or r.end_call:
            if self.awaiting is None and self._sms_wanted < len(self.intents):
                self._sms_wanted = None               # the caller moved on
            return r
        self._sms_wanted = None
        r = self._without_tail(r) + self._text_it()
        return r + self._r("anything_else", "ANSWER") if self.awaiting is None else r

    def _note(self, what: str, args: dict) -> None:
        self._sendable, self._fresh = {"what": what, "args": args}, True

    @property
    def can_text(self) -> bool:
        return bool(self._sendable) and self.gate.can_text(self.s)

    def _may_offer_sms(self) -> bool:
        trouble = {"fraud_report", "social_engineering", "scam_alert", "bereavement", "human"} & set(self.intents)
        return not (self._sms_offered or trouble or self.offered_human or self.frustration > 0) and self.gate.can_text(self.s)

    def _without_tail(self, r: Reply) -> Reply:
        """Without "anything else?" at the end, when something still follows."""
        tail = say("anything_else", self.lang)
        if r.text.rstrip().endswith(tail) and r.speak.rstrip().endswith(tail):
            r.text, r.speak = r.text.rstrip()[:-len(tail)].rstrip(), r.speak.rstrip()[:-len(tail)].rstrip()
            if r.parts and r.parts[-1].key == "anything_else":
                r.parts = r.parts[:-1]
        return r

    def _nothing_more(self, text: str) -> bool:
        """ "Aur kuch nahi", "no, that's it": the answer to "anything else?" is a goodbye, not a sentence to puzzle over."""
        if self.awaiting is not None or not {"anything_else", "thanks"} & set(self._last_keys):
            return False
        words = re.findall(r"[\w\u0900-\u0DFF']+", text.lower().replace("’", "'"))
        return 0 < len(words) <= 8 and set(words) <= _CLOSING_WORDS and bool(set(words) & _NO_MORE)

    def _ask_again(self) -> Reply:
        """The question that is still open, after something else was answered in between."""
        a, waiting = self.awaiting, self.s.pending
        if a == "auth":
            return self._r("verify_again", "VERIFY")
        if a == "otp":
            return self._r("otp_wait", "VERIFY")
        if a == "clarify" and self.clarify:
            return self._ask_clarify()
        if a == "confirm" and waiting and waiting.tool != "create_lead":
            return self._readback(waiting.tool, waiting.params)
        self.awaiting = None
        return self._r("anything_else", "ANSWER")

    def _no_code(self, text: str) -> str:
        """A one-time code said aloud is not kept, neither in the record nor in what a model sees of the call."""
        return re.sub(r"\d(?:[\s,.-]{0,2}\d){3,}", "[CODE]", text) if self.awaiting == "otp" else text

    def _repeat(self, text: str, intent: str = "repeat", instead: Reply | None = None) -> Reply:
        """The last reply again, word for word. Nothing else moves: a pending question stays pending.
        "Simpler" puts the plain meaning of its banking words first; the reply itself is never cut or reworded."""
        said = next((t for role, t in reversed(self.history) if role == "agent"), "")
        self.history.append(("caller", self._no_code(redact(text))))
        self.turn_intent = intent
        self._audit("turn", {"call_id": self.s.call_id, "role": "caller", "text": self._no_code(redact(text)), "lang": self.caller_lang,
                             "intent": intent, "slots": {}})
        lang = self.caller_lang if self._translates() else self.lang
        spoken = getattr(self, "last_spoken", "") or said
        if intent == "simpler" and not self._translates():
            meaning = explain(said, self.lang)
            if meaning and not said.startswith(meaning):
                said, spoken = f"{meaning} {said}", f"{meaning} {spoken}"
        r = instead or Reply(said, spoken, self._last_move or "ANSWER", lang, intent)
        r.intent = intent
        keys, tries = self._last_keys, self._wait_tries
        self._log_reply(r)
        self._last_keys, self._wait_tries = keys, tries
        return r

    def _quick(self, text: str, intent: str, r: Reply, keys: list[str]) -> Reply:
        """A reply that needs no request: logged like any turn, with the keys the next turn looks at."""
        r = self._repeat(text, intent, r)
        self._last_keys = keys
        return r

    # ================================================================= language-model understanding
    def _model_context(self) -> Context:
        """Plain words about the call. Never customer data: no names, balances, card endings or account numbers."""
        asking = self.awaiting == "clarify" and bool(self.clarify)
        fld = self.clarify.get("field") if asking else None
        options = list(SLOTS.get(fld, ())) if asking else []     # the card TYPES, never the card endings
        return Context(awaiting="clarify" if asking else None, field=fld, options=options,
                       pending_intent=self.pending["intent"] if self.pending else None,
                       # digits are masked: a caller's answer to a verification question is a secret
                       previous_caller=[re.sub(r"\d+", "#", t) for role, t in self.history if role == "caller"][-2:],
                       previous_intent=self.intents[-1] if self.intents else None, topic=self.topic,
                       agent_asked=(f"asked which {fld}" if fld else f"last reply was a {self._last_move}"
                                    if self._last_move else None))

    def _not_an_answer(self, text: str, p: Parse) -> bool:
        """After an offer ("shall I send these by SMS?"): neither yes nor no, so most likely a new request in unusual words."""
        words = len(text.split())
        return (self.awaiting in ("sms_offer", "card_more", "queued") and p.intent == "unknown" and words >= 4
                and self.gate_consent(text) not in ("yes", "no") and not (words == 4 and _READ_OUT.search(text)))

    def _ask_the_model(self, text: str, p: Parse) -> Parse:
        """The rules answer first. The model is asked when they return unknown, or the sentence sounds like a correction
        or two requests. It only ever proposes: low confidence, no answer or an error leaves the rules result, and
        whatever it proposes still meets the Policy Gate and the caller's yes/no."""
        fb = self._fallback
        if not fb or self.guard_hit or not (self.awaiting in (None, "clarify", "auth", "otp") or self._not_an_answer(text, p)):
            return p
        if self.awaiting is None and (_several(text) or _HOLD_ON.fullmatch(text)):
            return p
        if self.awaiting is None and (playbooks.start(text, p.intent) or playbooks.sum_asked(text, p.intent)):
            return p                                # a specialist's own question comes next: no model is needed
        if self.awaiting in ("auth", "otp"):
            return self._ask_the_model_while_waiting(text, p)
        if self.awaiting == "clarify" and self.clarify and (self._resolve_option(p) or p.slots.get("salary")):
            # the rules already read the answer ("temporary", "the second one", "the salary one")
            return p
        if self.awaiting is None and p.intent in ("why_verify", "data_safe", "how_block", "your_name") or p.intent == "unknown" and _ONLY_YES.fullmatch(text):
            return p
        if self.awaiting is None and p.intent == "unknown" and (_ABOUT_FD.fullmatch(text.strip()) or _BREAK_FD.search(text)):
            return Parse("kb_question", {}, 1.0, p.lang)          # "about FD": the product, never a guess that it is their own deposit
        if p.intent == "unknown" and self._gold_sum(text):
            return p                                               # already understood: a model's guess adds nothing
        ai = self.awaiting is None and _ai_first()
        hits = self.kb.search(text)
        unknown = p.intent == "unknown" and (ai or not hits or hits[0].score < KB_CONFIDENT)
        marker = p.intent in QUEUEABLE and len(text.split()) >= 4 and bool(_CORRECTION_OR_AND.search(text))
        named = p.slots.get("salary") or p.slots.get("last4")       # "4521 or the other one" says which account by itself
        followup = (p.intent in QUEUEABLE and bool(self.intents) and bool(_FOLLOWUP.search(text))
                    and not marker and not named)
        # One word can fool a rule: "card se block hata do" is no request to block. Three unseen sets on 27 December 2026
        # were wrong only where a rule was sure, so these sentences get a second look before anything is done with them.
        second_look = (self.awaiting is None and not (unknown or marker or followup or named) and (p.intent in SECOND_LOOK and len(text.split()) >= 4 or ai and p.intent in CHECKED and len(text.split()) >= 5) and os.environ.get("HAANJI_SECOND_LOOK", "1") != "0")
        # The question goes to the fact picker at the same moment, so that two answers take the time of one.
        picking = _TOGETHER.submit(self._pick, text) if ai and p.intent in ("unknown", "kb_question") and len(text.split()) >= 3 else None
        try:
            return self._understood_by_model(text, p, unknown, marker, followup, second_look)
        finally:
            if picking:
                self._picked = (text, picking.result())

    def _understood_by_model(self, text: str, p: Parse, unknown: bool, marker: bool, followup: bool, second_look: bool) -> Parse:
        if not (unknown or marker or followup or second_look):
            return p
        fb = self._fallback
        if not unknown:
            self._check_early(text, p)
        ctx, t0, u = self._model_context(), time.perf_counter(), None
        try:
            if hasattr(fb, "understand"):
                u = fb.understand(text, ctx)
            else:                                   # a plain callable: one sentence in, a Parse out
                alt = fb(text)
                u = Understanding(alt, alt.confidence) if alt is not None else None
        except Exception:                           # a broken provider must never break the call
            u = None
        event = {"call_id": self.s.call_id, "kind": "understand", "trigger": "unknown" if unknown else "marker" if marker else "followup" if followup else "second_look",
                 "rules_intent": p.intent, "model": getattr(u, "model", "") or getattr(fb, "model", ""),
                 "ms": (u.ms if u is not None and u.ms else round((time.perf_counter() - t0) * 1000, 1)),
                 "tokens": getattr(fb, "last_tokens", None)}
        if u is None:
            self._audit("llm_turn", {**event, "outcome": "no_answer", "changed": False})
            return p
        event.update(confidence=u.confidence, intent=u.parse.intent, second_intent=u.second_intent,
                     is_correction=u.is_correction)
        if u.parse.intent not in allowed_intents(ctx):      # enforced here too, whatever object produced the answer
            self._audit("llm_turn", {**event, "outcome": "not_offered", "changed": False})
            return p
        if second_look:
            ai_only = p.intent not in SECOND_LOOK            # "meri FD" is their own deposit, whatever the model thinks
            # taken only when the model is sure and names another everyday request; never a goodbye, a person or a trick
            sure = u.confidence >= SURE_OF_MISTAKE and u.parse.intent != p.intent and u.parse.intent in CORRECTIONS | CHECKED \
                and not (ai_only and u.parse.intent == "kb_question" and _MINE.search(text))
            if sure and self._outvoted(text, ctx, u, event):
                sure = False
            self._audit("llm_turn", {**event, "outcome": "adopted" if sure else "kept_rules", "changed": sure})
            return Parse(u.parse.intent, {**p.slots, **u.parse.slots}, u.confidence, p.lang) if sure else p
        # a garbled sentence taken as "tell me everything about my accounts" would ask for the digits for nothing
        vague = u.parse.intent == "relationship_summary" and self.s.tier < Tier.VERIFIED and u.confidence < 0.9
        # "Credit karke account mein ki gayi hai", a misheard sentence, was taken for transactions at 0.6 and the digits were asked for
        vague = vague or (unknown and u.parse.intent in _LOOKUPS and self.s.tier < Tier.VERIFIED and u.confidence < 0.75
                          and not (_QUESTION.search(text) or _MINE.search(text) or _ASKS_FOR.search(text)))
        if u.confidence < MIN_CONFIDENCE or vague:
            self._audit("llm_turn", {**event, "outcome": "low_confidence", "changed": False})
            return p
        if u.parse.intent == "social_engineering":
            # The input guard reads the known forms of a trick; the model also sees new ones. All it can cause is the fixed
            # refusal, so a sure answer is taken; an unsure one is not ("how old are you" is no attack).
            sure = unknown and u.confidence >= SURE_OF_TRICK
            self._audit("llm_turn", {**event, "outcome": "refused" if sure else "not_used", "changed": sure})
            if sure and _SECRET_WORD.search(text):
                return Parse("secret_request", {}, u.confidence, p.lang)
            return Parse("social_engineering", {}, u.confidence, p.lang) if sure else p
        if u.parse.intent == "goodbye" and p.intent != "goodbye":
            # a guess never ends the call ("give me five minutes" was once taken as goodbye): ask if there is anything else
            self._audit("llm_turn", {**event, "outcome": "asked_first", "changed": True})
            return Parse("maybe_goodbye", {}, u.confidence, p.lang)
        adopt = unknown or followup or u.is_correction or bool(u.second_intent)
        if adopt and not unknown and u.parse.intent != p.intent and self._outvoted(text, ctx, u, event):
            adopt = False
        new = u.parse if adopt else p
        if new.intent == "human" and p.intent != "human":     # a guess never moves the caller to a person: ask first
            new = Parse("maybe_human", {}, u.confidence, p.lang)
        if u.second_intent and u.second_intent != new.intent:
            self.queued, self._queued_at = u.second_intent, len(self.intents)
        self._audit("llm_turn", {**event, "outcome": "adopted" if adopt else "kept_rules",
                                 "changed": (new.intent, new.slots) != (p.intent, p.slots)})
        return new

    def _outvoted(self, text: str, ctx, u, event: dict) -> bool:
        """A rule was sure and one model disagrees. With a second hosted model, both must name the same request before the rule
        is overruled (28 December 2026: AU's own questions were lost mostly where one model alone overruled a right rule)."""
        ask = getattr(self._fallback, "second_voice", None)
        said = ask(text, ctx, getattr(u, "model", "")) if ask else None
        if said is not None:
            event["second_voice"] = said or "no_answer"
        return said is not None and said != u.parse.intent

    def wants_speech(self, text: str) -> bool:
        """False while HaanJi waits for the keypad code, has reminded the caller once, and this speech is not about
        the code (resend, can't, cancel, a person, goodbye). Such speech is usually someone else in the room."""
        if _DISTRESS.search(text):
            return True
        if self.awaiting != "confirm" and is_hesitation(text):
            return False
        if _HOLD_ON.fullmatch(text) and "take_time" in self._last_keys:
            return False                              # told once that there is no hurry: now simply wait
        if self.awaiting == "auth" and self._wait_tries >= 1 and len(text.split()) > 1:
            p = parse(text)                           # reminded once; talk about something else is for someone in the room
            if p.intent == "unknown" and not p.slots.get("last4") and not self._kb_confident(text) and not input_guard.check(text) \
                    and self._waiting_kind(text, p) in (None, "ack") and self.gate_consent(text) != "no":
                return False
        if self.awaiting != "otp" or self._wait_tries < 1:
            return True
        if wants_slower(text) is not None or wants_simpler(text):
            return True
        p = parse(text)
        if self._another_question(text, p) or p.intent in ("human", "goodbye", "repeat") or self._waiting_kind(text, p) in ("resend_code", "cant_verify"):
            return True
        return self.gate_consent(text) == "no" and len(text.split()) <= 4

    def _last_asked(self) -> str | None:
        """What the caller last asked for; "4861" and "first one" only answer HaanJi's own question."""
        return next((i for i in reversed(self.intents) if i not in ("unknown", "digits", "held_funds", "this_account", "say_in")), None)

    def _check_early(self, text: str, p: Parse) -> None:
        """While one model reads the caller's words, the other already checks the reply the rules would give, so that two
        answers take the time of one. The reply comes from a copy of this call that records nothing, and only its pattern is
        used: `_second_opinion` takes this verdict only if the real turn asks exactly the same."""
        c = checker.shared()
        if not c.enabled or self.chat or self.awaiting is not None or p.intent not in _LOOKUPS or self.s.tier < Tier.VERIFIED:
            return
        try:
            e = copy.copy(self)
            for name, value in vars(self).items():
                if isinstance(value, (list, dict, set)):
                    setattr(e, name, copy.copy(value))
            e._fallback = e._chat = e._selector = e._phraser = None
            e._audit = lambda event, payload: None
            e.gate, e.s = copy.copy(self.gate), copy.deepcopy(self.s)
            e.gate._audit = e._audit
            # the language this reply will most likely be in; a wrong guess only means that the check is made afterwards
            caller = spoken_language(text, self.caller_lang) or (self.caller_lang if self.caller_lang in ("gu", "mr") else p.lang)
            caller = "hi" if caller == "hinglish" and self._asked_hindi else caller
            if len(text.split()) > 2 and not (caller == "en" and self.caller_lang != "en" and not clearly_english(text)):
                e.caller_lang, e.lang = caller, reply_language(caller, PACKS)
            shape, before = checker.shape(e._with_care(text, e._route_all(text, p))), list(self._shapes)
            self._early = ((redact(text), e.lang, before, shape), _TOGETHER.submit(c.check, text, e.lang, before, shape, self._audit, self.s.call_id))
        except Exception:                           # only a head start: the check is then made as always
            self._early = None

    def _checked(self, text: str, before: list, shape: str):
        early, self._early = self._early, None
        if early and early[0] == (redact(text), self.lang, list(before), shape):
            return early[1].result()
        return checker.shared().check(text, self.lang, before, shape, self._audit, self.s.call_id)

    def _second_opinion(self, text: str, p: Parse, r: Reply) -> Reply:
        """Does the finished reply answer what was asked? A second model reads both, without any figure or name, and may send
        the turn to another of the caller's own records, or have HaanJi say what it cannot see. It never sees or touches identity
        checks, codes, card changes, fraud or transfers, and without an answer in time the first reply stands."""
        c = checker.shared()
        if not c.enabled or self.guard_hit or self.chat or r.end_call or r.handoff or self._todo or r.move not in ("ANSWER", "CLARIFY"):
            return r
        keys = [x.key for x in r.parts]
        if self.awaiting not in (None, "sms_offer", "playbook", "lead") or p.intent in checker.NOT_CHECKED or set(keys) & checker.FIXED:
            return r
        before, self._shapes = self._shapes, [*self._shapes, f"Caller: {redact(text)}"][-4:]
        if keys[:1] == ["balance"] and p.slots.get("last4") and followups.only_which_account(text):
            return r                                       # the account was settled by the caller's own words; the check cannot see which one is "the second"
        if r.card and r.citations and not (checker.OWN.search(text) or checker.MEANING.search(text)):
            return r                                       # an approved product answer stands whatever the check says: do not wait for it
        if p.intent == "unknown" and _ONLY_YES.fullmatch(text):
            return r
        v = self._checked(text, before, checker.shape(r))
        if v is None or v.verdict == "ok" or r.card and r.citations and not (
                checker.OWN.search(text) or v.verdict == "general" and checker.MEANING.search(text)):
            return r
        if v.verdict == "reroute":
            if v.intent not in _LOOKUPS | {"relationship_summary"} or v.intent == p.intent and not (v.fact and own_fact(v.intent, v.fact)):
                return r
            else:
                self.awaiting = None
                self._summary_focus, self._detail_note = None, None
                self._one_fact = own_fact(v.intent, v.fact) if v.fact else None
                new = self._run(v.intent, {})
        elif v.verdict == "product":                       # "can I break it early?" after the deposit's details: the bank's own card says it
            hits = self._kb_hits(text)
            if not hits and not v.say:
                return r
            new = self._read_card(hits[0].card, text) if hits else self._r("cannot_see", "ANSWER")
            if not hits:
                new.text = new.speak = v.say
        elif v.verdict == "general":
            new = self._r("general_answer", "ANSWER")
            new.text = new.speak = v.say
        else:
            new = self._r("cannot_see", "ANSWER")
            if v.say:
                new.text = new.speak = v.say
        if v.verdict != "reroute":
            self.awaiting, self.misses = None, 0
        new.intent = r.intent
        return new

    def _once_more_as(self, text: str, p: Parse) -> tuple[str, bool] | None:
        """(language, slowly) when the caller wants the answer just given once more in another language or slower; else None.
        A question about something else ("repeat my loan EMI in Hindi", after a balance) is answered as a question."""
        if len(text.split()) > 16 or not any(who == "agent" for who, _ in self.history):
            return None
        code, slowly = named_language(text), bool(_SLOW_WORD.search(text)) and wants_slower(text) is not False
        code = code if code in PACKS else None
        again = bool(_ONCE_MORE.search(text))
        if not (code and (again or slowly or _THAT_SAME.search(text) or _TELL_IN.search(text)) or again and slowly):
            return None
        if code and re.search(r"\b(speak|talk|baat|vaat)\b|बात|વાત", text, re.I) and not again:
            return None                                       # "speak slowly in Hindi": how to go on, not the same answer
        shown = {item["what"] for item in self._shown}
        about = p.intent if p.intent in _LOOKUPS | _CHANGES | {"unblock_card", "card_channel"} else None
        if about and about not in shown and not (again and about in _LOOKUPS and re.search(r"\b(that|this|the same)\b", text, re.I)) and not (again and "relationship_summary" in shown and about not in _CHANGES | {"transactions", "unblock_card", "card_channel"}):
            return None
        if p.intent in ("kb_question", "unknown") and (card := next((h.card for h in self.kb.search(_IN_LANGUAGE.sub(" ", text)) if h.score >= KB_CONFIDENT), None)) \
                and not any(item.get("id") == card["id"] for item in self._shown):
            return None                                       # "repeat the FD rate in Hindi" while an account is being chosen
        if p.intent in ("human", "goodbye", "fraud_report", "scam_alert", "distress", "bereavement"):
            return None
        return code or self.caller_lang, slowly

    def _shown_again(self) -> Reply | None:
        """The last answer (or the question that is still open) once more, in the language now set. Figures are read from the
        bank record or the approved card again, never translated."""
        if self.awaiting == "auth":
            return self._r("ask_verify", "VERIFY")
        if self.awaiting in ("otp", "clarify", "confirm"):
            return self._ask_again()
        shown, said, r = self._shown, self._said, None
        for item in shown:
            self._said = item["said"]
            if item["what"] == "card":
                one = self._read_card(self.kb.by_id(item["id"]), item["said"]) if self.kb.by_id(item["id"]) else None
            else:
                self.awaiting = None
                for k, v in item["narrowed"].items():
                    setattr(self, k, v)
                one = self._run(item["what"], dict(item["args"]))
            r = one if r is None else self._without_tail(r) + one if one else r
        self._said = said
        if r:
            return r
        if self._last_sum and _SUMS & set(self._last_keys):
            f = self._last_sum["facts"]
            if self._last_sum["kind"] == "fd":
                return self._fd_estimate(f["amount"], (round(f["years"] * 12), f.get("days", 0)), f["senior"])
            if "rate" in f:
                self.awaiting = self._pb = None
                return self._finish_playbook(self._last_sum["sid"], dict(f), self._last_sum["said"], False)
        # any other prepared sentence, when nothing in it is a word of the old language
        if self._shown_parts and all(x.key in T and self.lang in T[x.key] and not any(re.search(r"[^\W\d_]", str(v)) for v in (*x.disp.values(), *x.spk.values()))
                                     for x in self._shown_parts):
            out = None
            for x in self._shown_parts:
                one = self._r(x.key, "ANSWER", **x.disp)
                out = one if out is None else out + one
            return out
        return None

    def _about_the_answer(self, text: str) -> str | None:
        """A question about the answer just given: is it all free to spend, which account is it, say it in another language."""
        if _HELD.search(text) and not _HOLD_MEANS.search(text) and not re.search(r"\bcards?\b|कार्ड|કાર્ડ", text, re.I):
            return "held_funds"
        if self._last_account_answer() == "balance" and _MAY_SPEND.search(text) and not _NOT_THE_BALANCE.search(text):
            return "held_funds"
        if self.s.tier >= Tier.VERIFIED and self._last_asked() in ("balance", "transactions") and _THIS_ACCOUNT.search(text) and len(text.split()) <= 14 and self._this_account():
            return "this_account"
        return None

    def _question_before(self, text: str) -> str:
        return next((t for who, t in reversed(self.history) if who == "caller" and t != text), text)

    def _this_account(self) -> dict | None:
        """The account the call is about: the one last opened, or the only one there is."""
        d = self._gate("request", "get_relationship_summary", {})
        own = d.data.get("savings_accounts", []) if d.kind == "ALLOW" else []
        return next((a for a in own if a["last4"] == self._account), own[0] if len(own) == 1 else None)

    def _last_account_answer(self) -> str | None:
        """Whether the last reply was about one of the caller's accounts: its balance, or its transactions."""
        keys = set(self._last_keys)
        return "balance" if "balance" in keys else "transactions" if any(k.startswith(("tx_", "transactions")) for k in keys) else None

    def _own_other_account(self, text: str) -> bool:
        """ "Doosre account ka balance" right after one of the caller's own two accounts. The Policy Gate still opens nothing
        but the verified caller's own accounts, whatever is said."""
        return bool(self._account and self.s.tier >= Tier.VERIFIED and _MY_OTHER.fullmatch(text) and self._other_account())

    def _other_account(self) -> str | None:
        own = [n for n in self._own_accounts() if n != self._account]
        return own[0] if len(own) == 1 else None

    def _another_question(self, text: str, p: Parse) -> bool:
        """A plain question (not an action) asked while something else is open."""
        return not input_guard.check(text) and (p.intent in _LOOKUPS or (p.intent == "kb_question" and self._kb_confident(text)))

    def _kb_confident(self, text: str) -> bool:
        hits = self.kb.search(text)
        return bool(hits) and hits[0].score >= KB_CONFIDENT

    def _waiting_kind(self, text: str, p: Parse) -> str | None:
        """What kind of non-answer this is, by the rules; None when they cannot tell."""
        if p.intent in WAIT_KINDS:
            return p.intent                       # the model already said (see _ask_the_model_while_waiting)
        if self.awaiting == "otp" and _RESEND.search(text):
            return "resend_code"
        if _CANT_VERIFY.search(text):
            return "cant_verify"
        if _VERIFY_HELP.search(text):
            return "verify_help"
        if p.intent in ("unknown", "greeting", "thanks") and self.gate_consent(text) == "yes" and len(text.split()) <= 4:
            return "ack"
        return None

    def _ask_the_model_while_waiting(self, text: str, p: Parse) -> Parse:
        """Waiting for digits or a code, the model only says what kind of non-answer the caller gave (no card at hand,
        asks why, code not received, just agreeing), that it is a product question, or which other service is meant. It
        never sees the caller's digits. Another service still needs the digits; changing a card also needs the code and a yes."""
        if self.awaiting == "otp" or p.slots.get("last4") or p.intent != "unknown" or self._waiting_kind(text, p) or _LOOKING.search(text):
            return p
        ctx = self._model_context()
        ctx.awaiting = self.awaiting
        ctx.pending_intent = self.pending["intent"] if self.pending else None
        masked, t0 = re.sub(r"\d", "#", text), time.perf_counter()
        try:
            u = self._fallback.understand(masked, ctx) if hasattr(self._fallback, "understand") else None
        except Exception:                           # a broken provider must never break the call
            u = None
        event = {"call_id": self.s.call_id, "kind": "understand_waiting", "waiting_for": self.awaiting,
                 "model": getattr(u, "model", "") or getattr(self._fallback, "model", ""),
                 "ms": round((time.perf_counter() - t0) * 1000, 1)}
        ok = u is not None and u.parse.intent in allowed_intents(ctx) and u.confidence >= MIN_CONFIDENCE and u.parse.intent != "goodbye"
        self._audit("llm_turn", {**event, "intent": u.parse.intent if u else None,
                                 "outcome": "adopted" if ok else "no_answer" if u is None else "not_used"})
        if not ok:
            return p
        return Parse(u.parse.intent, u.parse.slots if u.parse.intent in SERVICES else {}, u.confidence, p.lang)

    def _nudge(self, kind: str, first_key: str) -> Reply:
        """A non-answer while waiting: answer what kind it was, never the same sentence twice in a row, and offer a
        person after three non-answers instead of asking a fourth time."""
        self._wait_tries += 1
        if self._wait_tries >= 3:
            self.awaiting, self.offered_human = "offer_human", True
            return self._r("verify_cant" if self.pending else "offer_human", "CLARIFY")
        # two wordings per question; only the code question may mention a code, because only then was one sent
        pair = ("verify_why", "verify_again") if self.awaiting == "auth" else ("otp_sent", "otp_wait")
        key = first_key if self._wait_tries == 1 else pair[0]
        if key in self._last_keys:
            key = pair[1] if key == pair[0] else pair[0]
        return self._r(key, "VERIFY")

    def _offer_queued(self, r: Reply) -> Reply:
        """After the first request is done, offer the second one. It is only offered, never run."""
        if not self.queued:
            return r
        if len(self.intents) - self._queued_at > 4:        # the caller moved on
            self.queued = None
            return r
        if self.awaiting is not None or r.end_call or r.move != "ANSWER":
            return r
        self.queued, self.queued_offer, self.awaiting = None, self.queued, "queued"
        tail = say("anything_else", self.lang)      # "Anything else?" would be asked twice
        if r.text.rstrip().endswith(tail) and r.speak.rstrip().endswith(tail):
            r.text, r.speak = r.text.rstrip()[:-len(tail)].rstrip(), r.speak.rstrip()[:-len(tail)].rstrip()
        return r + self._r("queued_offer", "CLARIFY", what=word("queued_" + self.queued_offer, self.lang))

    def _may_offer_lead(self, r: Reply) -> bool:
        """Only right after answering a product question, for a verified caller, once, and never on a bad call."""
        if os.environ.get("HAANJI_LEADS") != "1" or self.lead_offered or self.awaiting or self.queued or r.end_call:
            return False
        if r.move != "ANSWER" or r.intent != "kb_question" or not (r.card or any(x.key == "emi_quote" for x in r.parts)) or self.s.tier < Tier.VERIFIED:
            return False
        if self.specialist not in LEAD_PRODUCTS:
            return False
        trouble = {"fraud_report", "social_engineering", "scam_alert", "bereavement", "human", "secret_request", "block_card"} & set(self.intents)
        return not (trouble or self.offered_human or self.misses or self.frustration > 0
                    or self.s.auth_failures or self.s.otp_failures or self.s.locked)

    def _offer_lead(self, r: Reply) -> Reply:
        """Offer that the bank's team contacts the caller about the product they asked about. The offer names no rate,
        return or approval, and uses nothing from the caller's accounts."""
        if not self._may_offer_lead(r):
            return r
        d = self._gate("request", "create_lead", {"product": self.specialist, "language": self.caller_lang})
        if d.kind != "NEED_CONFIRMATION":
            return r
        self.lead_offered, self.token, self.awaiting = True, d.data["token"], "lead"
        self._audit("offer", {"call_id": self.s.call_id, "specialist": self.specialist, "answer": "made"})
        tail = say("anything_else", self.lang)
        if r.text.rstrip().endswith(tail) and r.speak.rstrip().endswith(tail):
            r.text, r.speak = r.text.rstrip()[:-len(tail)].rstrip(), r.speak.rstrip()[:-len(tail)].rstrip()
        return r + self._r("lead_offer", "CLARIFY", what=word("lead_" + self.specialist, self.lang))

    def _on_lead(self, text: str, p: Parse) -> Reply | None:
        """The answer to the offer. Only a short, clear yes saves a lead; any other request is taken as it comes."""
        token, self.token, self.awaiting = self.token, None, None
        closing = p.intent == "thanks" and self.gate_consent(text) == "yes" and not _PLAIN_YES.search(text)
        if p.intent not in ("unknown", "thanks", "greeting") or closing or len(text.split()) > 6:   # "ok bye", "ok thanks"
            self._gate("cancel_pending")
            return None
        d = self._gate("confirm", token, text)
        if d.kind == "EXECUTED":
            self.actions.append({"action": d.tool, "ref_id": d.data["ref_id"], "detail": d.data["detail"]})
            self._lead_ref, self.awaiting = d.data["ref_id"], "lead_time"
            self._audit("offer", {"call_id": self.s.call_id, "specialist": self.specialist, "answer": "yes"})
            return self._r("lead_saved", "ACT")
        if d.kind in ("FAILED", "CANCELLED"):              # nothing was saved in either case
            if d.kind == "CANCELLED":
                self._audit("offer", {"call_id": self.s.call_id, "specialist": self.specialist, "answer": "no"})
            return self._r("lead_declined", "ANSWER") + self._r("anything_else", "ANSWER")
        self._gate("cancel_pending")                       # unclear is not a yes, and nobody is asked twice
        return None

    def keypad(self, digits: str) -> Reply:
        """DTMF channel: digits go to the gate only, never to understanding, logs or transcripts."""
        self._turn_gate, self.turn_intent = [], None
        self._audit("keypad", {"call_id": self.s.call_id, "digits_len": len(digits)})
        if self.awaiting == "csat":
            return self._finish(self._on_rating(digits))
        if self.awaiting != "otp":
            return self._finish(self._r("not_understood", "CLARIFY"))
        d = self._gate("verify_otp_keypad", digits)
        if d.kind == "ALLOW":
            self.awaiting = None
            return self._finish(self._r("otp_ok", "VERIFY") + self._resume())
        if self.s.locked:
            return self._finish(self._r("locked", "TRANSFER") + self._transfer("security lock"))
        if "expired" in (d.reason or ""):
            self._gate("send_otp")
            return self._finish(self._r("otp_sent", "VERIFY"))
        return self._finish(self._r("otp_fail", "VERIFY", left=d.data.get("attempts_left", 0)))

    def stt_unavailable(self) -> Reply:
        """The speech-to-text service is gone for good: say so and hand the caller to a person."""
        return self._finish(self._r("stt_unavailable", "TRANSFER") + self._transfer("stt_unavailable"))

    def are_you_there(self) -> Reply:
        self._turn_gate, self.turn_intent = [], None       # nothing was decided: do not show the last turn's decisions again
        return self._finish(self._r("still_there", "ANSWER"))

    def caller_away(self) -> Reply:
        self._turn_gate, self.turn_intent = [], None
        r = self._r("away_close", "CLOSE", end=True)
        self._close("caller_away")
        return self._finish(r)

    def hangup(self) -> None:
        if self.awaiting == "csat" and not self.ended:
            self._close("resolved")   # the caller had said goodbye: leaving before rating is not abandoning
        elif not self.ended:
            self._close("abandoned")

    # ================================================================= routing
    def _route_all(self, text: str, p) -> Reply:
        """One request, or each of several said in one breath: answers first, anything that changes a card last."""
        parts = () if self.guard_hit or re.search(r"foreclos|फोरक्लोज", text, re.I) else _several(text) or self._product_questions(text, p)
        if not parts:
            self._todo = ()
            return self._route(text, p)
        self._todo = tuple(parts[1:])
        self._said = parts[0]
        return self._go_on(self._route(parts[0], parse(parts[0])))

    def _product_questions(self, text: str, p: Parse) -> tuple[str, ...]:
        """ "FD rate for 1 year and minimum balance in a savings account": both, when each finds a different approved card (or
        is a different question about the caller's own accounts). Anything less certain stays one question."""
        if p.intent not in ("kb_question", "unknown", "balance") and p.intent not in _PRODUCT_TOPICS:
            return ()
        found = {}
        for piece in followups.pieces(text):
            q = parse(piece)
            if q.intent in _LOOKUPS and _OWN.search(piece.lower()):
                found[q.intent] = piece
            elif q.intent in ("kb_question", "unknown", "balance", "apply_product") or q.intent in _PRODUCT_TOPICS:
                hits = self.kb.search(piece)
                if not hits or hits[0].score < KB_CONFIDENT:
                    return ()
                found[hits[0].card["id"]] = piece
            else:
                return ()
        return tuple(found.values()) if len(found) > 1 else ()

    def _with_care(self, text: str, r: Reply) -> Reply:
        """Frightened, angry or in a hard time: one human sentence before the business, once for each feeling."""
        mood = None if self.guard_hit else followups.feeling(text)
        keys = [x.key for x in r.parts]
        if not mood or r.end_call:
            return r
        self.calm = True
        if mood in self._cared or (keys and keys[0] in ("fraud_first", "distress", "bereavement", "offer_human", "scam_pause", "scam_link", "third_party")):
            return r
        self._cared = (*self._cared, mood)
        if mood == "angry" and self.awaiting is None and self.turn_intent == "unknown":
            self.awaiting, self.offered_human = "offer_human", True      # nothing asked yet: a person, if they want one
            return self._r("care_angry", "CLARIFY") + self._r("care_person", "CLARIFY")
        if mood == "hard_time" and self.awaiting is None and self.turn_intent == "unknown":
            return self._r("care_hard_time", "CLARIFY") + self._r("care_how", "CLARIFY")
        if keys == ["ask_verify"]:                   # "Sure." is no answer to "my purse was stolen"
            r = self._r("ask_verify_care", "VERIFY", intent=r.intent)
        said = self._r(f"care_{mood}", "ANSWER") + r
        said.move = r.move                           # still the question or the check it was
        return said

    def _changes_the_sum(self, text: str) -> dict:
        """The figures that change in the sum HaanJi has just given; empty for anything else."""
        if self.guard_hit or not (self.awaiting is None or self.awaiting == "playbook" and _HIGHEST & set(self._last_keys)) or not self._last_sum or not _SUMS & set(self._last_keys):
            return {}
        return followups.sum_change(text)

    def _sum_again(self, text: str) -> Reply | None:
        """ "Sorry, I meant 7 lakh" right after a sum: the same sum with that figure."""
        last, new = self._last_sum, self._changes_the_sum(text)
        if not new:
            return None
        facts = {**last["facts"], **new}
        if last["kind"] == "emi" and not facts["years"]:
            return None                              # no loan is counted in days
        if last["kind"] == "emi":
            self.awaiting = self._pb = None
            if "rate" in facts:
                return self._finish_playbook(last["sid"], facts, last.get("said", text), False)
            self._pb = {"id": last["sid"], "facts": facts, "asked": ["amount", "years"], "said": last["said"], "questions": 1}
            return self._play({})                    # another amount or time, still at the bank's highest rate
        if "rate" in new:
            return None                              # a deposit's rate is the bank's, not the caller's
        term = fd_quote.term_in(text) or (round(facts["years"] * 12), facts.get("days", 0))
        if not fd_quote.in_range(self.kb, *term):
            self._quote, self.awaiting = {"amount": facts["amount"], "senior": facts["senior"]}, "fd_tenure"
            return self._r("fd_term_range", "CLARIFY")
        return self._fd_estimate(facts["amount"], term, facts["senior"] or fd_quote.senior_in(text))

    def _spending(self, d: dict) -> Reply:
        """Where the money went, or this month against the last, from the totals the Policy Gate gives."""
        s, L, digits = d["spending"], self.lang, _dig(d["account_last4"], self.lang)
        if "last_month" in s:
            now, before = s["this_month"], s["last_month"]
            key = "spend_same" if now == before else "spend_more" if now > before else "spend_less"
            return self._r(key, "ANSWER", digits=digits, now=_amt(now, L), before=_amt(before, L), gap=_amt(abs(now - before), L))
        if _ONE_KIND.search(self._said):                    # the record says how money moved, never what was bought
            return self._r("spend_what_unknown", "ANSWER")
        if not s["kinds"]:
            return self._r("spend_none", "ANSWER", digits=digits, date=_date(d["since"], L))
        r = self._r("spend", "ANSWER", digits=digits, date=_date(d["since"], L), total=_amt(d["total"], L),
                    kind=s["kinds"][0]["kind"], amount=_amt(s["kinds"][0]["amount"], L))
        return r + self._r("spend_next", "ANSWER", kind=s["kinds"][1]["kind"], amount=_amt(s["kinds"][1]["amount"], L)) if len(s["kinds"]) > 1 else r

    def _call_summary(self) -> Reply:
        """What was asked and done on this call, and its reference. Only topics, so nothing private is read out again."""
        L = self.lang
        topics = [word("topic_" + i, L) for i in dict.fromkeys(self.intents) if i in _TOPIC_WORDS]
        ref = call_ref(self.s.call_id)
        spoken = " ".join(ref)
        r = self._r("call_summary", "ANSWER", topics=", ".join(topics[-4:])) if topics else None
        n = self._r("call_reference", "ANSWER", ref=lambda mode: ref if mode == "display" else spoken)
        return r + n if r else n

    def _go_on(self, r: Reply) -> Reply:
        """The next of several requests, once the one before it is answered. A question to the caller pauses the list."""
        while self._todo and self.awaiting is None and not r.end_call and r.move in ("ANSWER", "VERIFY", "CLARIFY"):
            piece, self._todo = self._todo[0], self._todo[1:]
            self._said = piece
            r = self._without_tail(r) + self._route(piece, parse(piece))
        return r

    def _payments_again(self, text: str) -> Reply | None:
        """ "1000 nahi, 5000 bola tha" about payments: the same question with that amount, also before it could be answered."""
        if self.guard_hit or followups.put_right(text) is None:
            return None
        waiting = self.awaiting in ("auth", "clarify") and self.pending and self.pending["intent"] == "transactions"
        last = self.pending["args"] if waiting else self._sendable["args"] if (
            self.awaiting in (None, "sms_offer") and self._sendable and self._sendable["what"] == "get_transactions") else None
        key = next((k for k in ("min_amount", "amount") if last and last.get(k)), None)
        amount = followups.sum_change(text).get("amount")
        if not key or not amount:
            return None
        if not waiting:
            self.awaiting = None
            return self._run("transactions", {**last, key: float(amount)})
        self.pending["args"][key] = float(amount)
        return self._r("ask_verify", "VERIFY") if self.awaiting == "auth" else self._ask_clarify()

    def _route(self, text: str, p) -> Reply:
        if r := self._payments_again(text):
            return r
        a = self.awaiting
        if r := self._work_out(text):
            return r
        if (a is None or a == "playbook" and _HIGHEST & set(self._last_keys)) and p.intent in ("unknown", "digits", "kb_question", "loan_info", "transactions", "fd_info", "fd_maturity_amount", "balance") and (
                r := self._sum_again(text) or self._part_of_the_sum(text)):
            return r
        if a is None and p.intent in ("unknown", "kb_question", "relationship_summary") and followups.ABOUT_THE_CALL.search(text):
            return self._call_summary()
        if p.intent == "distress":
            return self._r("distress", "ANSWER", number=_dig("14416", self.lang), emergency=_dig("112", self.lang))
        if (_HOLD_ON.fullmatch(text) or (a == "auth" and _LOOKING.search(text) and not p.slots.get("last4"))) and a in (None, "auth", "clarify", "csat"):
            if a == "csat":
                self.awaiting = None                          # they are staying: the rating can wait
            return self._r("take_time", "ANSWER")          # "ruko, ruko": they need a moment; the open question stays open
        if p.intent == "block_modes":
            return self._r("block_modes", "ANSWER") + self._ask_again()
        if p.intent in ("why_verify", "data_safe", "how_block", "your_name"):
            if a == "sms_offer":
                self.awaiting = None
            return self._r(p.intent, "ANSWER") + self._ask_again()
        if p.intent == "held_funds":
            return self._r("available_gap", "ANSWER") + self._r("anything_else", "ANSWER")
        if p.intent == "this_account":
            a = self._this_account()
            return self._r("this_account", "ANSWER", acc_type=a["type"], digits=_dig(a["last4"], self.lang)) + self._r("anything_else", "ANSWER")
        if p.intent == "say_in":
            self._asked_hindi, last = self.caller_lang == "hi", self._last_asked()
            self.slow = self.slow or bool(_SLOWER.search(text) or re.search(r"\bslow(ly|er)?\b|\bdheer?e\b|\baaram se\b|धीरे|हळू|ધીમે", text, re.I))
            if r := self._shown_again():
                return r
            if last in _LOOKUPS and self.s.tier >= Tier.VERIFIED:
                return self._run(last, {})
            return self._knowledge(self._question_before(text), asked=True) if last == "kb_question" else self._r("lang_ok", "ANSWER")
        if p.intent == "language_request":
            code = asked_language(text)
            self.caller_lang, self.lang = code, reply_language(code, PACKS)
            self._asked_hindi = code == "hi"
            if self.lang != code:                # a language that is only a preview: say what HaanJi answers in
                self._lang_noted = True
                return self._r("language_note", "GREET", name=LANGS[code].name) + self._ask_again()
            return self._r("lang_ok", "ANSWER") if a is None else self._r("lang_ok_short", "ANSWER") + self._ask_again()
        if p.intent in ("bereavement", "account_service"):
            self._gate("cancel_pending")
            self.pending = self.token = self.clarify = None
            self.awaiting, self.offered_human = "offer_human", True
            return self._r(p.intent, "CLARIFY")
        if p.intent == "scam_alert":
            return self._scam_pause(text)
        if p.intent in ("unknown", "greeting") and len(text.split()) <= 8 and _CAN_YOU_HEAR.search(text):
            return self._r("hear_you", "CLARIFY") + self._ask_again() if a in ("auth", "otp", "clarify") else self._r("listening", "ANSWER")
        if a is None and p.intent in ("unknown", "fraud_report", "transactions", "kb_question") and _PAYMENT_FAILED.search(text):
            f = tx_filters(text)                              # first look whether the money really left
            return self._r("payment_failed", "ANSWER") + self._run("transactions", self._args_for("transactions", {
                **{k: f[k] for k in ("amount", "days", "kind") if k in f}, "direction": "D", **({} if "amount" in f else {"latest": True})}))
        if "scam_link" in self._last_keys and a is None and p.intent in ("unknown", "thanks", "greeting"):
            # "if you filled something in, tell me": a yes gets the card block and the fraud team, a no gets on with the call
            if (ans := self.gate_consent(text)) == "yes" or (ans != "no" and _FILLED_IN.search(text)):
                return self._scam_pause(text, filled=True)
            if ans == "no":
                return self._r("anything_else", "ANSWER")
        if p.intent == "send_money":
            if a in ("sms_offer", "card_more", "queued"):
                self.awaiting, a = None, None
            return self._r("no_money_moves", "ANSWER") + (self._ask_again() if a else self._r("anything_else", "ANSWER"))
        if p.intent == "sms_request":
            return self._on_sms_request()
        if a == "sms_offer":
            self.awaiting, a = None, None
            ans = self.gate_consent(text)
            if p.intent in ("unknown", "thanks", "greeting") and len(text.split()) <= 6:
                if _READ_OUT.search(text) and self._sendable and self._sendable["what"] == "get_transactions":
                    self._tx_count = 3
                    return self._run("transactions", dict(self._sendable["args"]))
                if ans == "yes" and not re.search(r"\botp\b|ओटीपी|ઓટીપી", text, re.I):
                    return self._text_it() + self._r("anything_else", "ANSWER")
                if ans == "no":
                    return self._r("anything_else", "ANSWER")
                if p.intent == "unknown" and not (self._chat and len(text.split()) > 1) and not _HOW_ARE_YOU.search(text) and not self._sms_asked_twice and not self._kb_confident(text):
                    self._sms_asked_twice, self.awaiting = True, "sms_offer"      # a noisy line: ask once more, then move on
                    return self._r("confirm_unclear", "CLARIFY") + self._r("sms_ask", "CLARIFY")
        if a == "card_more":
            self.awaiting, a, more, self._more = None, None, self._more, ""
            ans = self.gate_consent(text)
            if p.intent in ("unknown", "thanks", "greeting", "kb_question") and len(text.split()) <= 6:
                if more and (ans == "yes" or (ans != "no" and re.search(r"\b(details?|more|aage|poor[ai]|batao|sunao)\b|बताओ|बताइए|सांगा|કહો", text, re.I) and not self._kb_confident(text))):
                    return Reply(more, more, "ANSWER", self.lang, intent="kb_question") + self._r("anything_else", "ANSWER")
                if ans == "no":
                    return self._r("anything_else", "ANSWER")
        if a == "playbook":
            r = self._answer_playbook(text, p)
            if r:
                return r
            a = None
        if a == "channel_off":
            channel, self._wants_channel, self.awaiting, a = self._wants_channel, None, None, None
            ans = self.gate_consent(text)
            if ans == "yes":
                return self._run("card_channel", {"channel": channel, "enabled": True})   # code and read-back as always
            if ans == "no":
                return self._r("anything_else", "ANSWER")
        if _BOTH_CARDS.search(text) and (p.intent in ("block_card", "unblock_card") or (
                a == "clarify" and self.clarify and self.clarify.get("field") == "card")):
            self._both = True
            if a == "clarify":
                self.awaiting, self.clarify = None, None
                return self._run(self.pending["intent"], self.pending["args"])
        if a == "debit_details":
            self.awaiting = None
            found = tx_filters(text)
            if p.intent in ("transactions", "unknown", "digits") and "amount" in found:
                self._detail_note = ("transactions", "settlement")
                return self._run("transactions", {**found, "direction": "D"})
        if a == "queued":
            q, self.queued_offer, self.awaiting = self.queued_offer, None, None
            ans = self.gate_consent(text)
            if ans == "yes":
                return self._run(q, self._args_for(q, {}))   # through the Policy Gate like any other request
            if ans == "no":
                return self._r("anything_else", "ANSWER")
            a = None                                          # the caller moved on: take this sentence as it comes
        if a == "csat":
            score, words = rating_from(text), len(text.split())
            if score is None and (p.intent not in ("unknown", "digits", "thanks", "greeting", "goodbye") or self._kb_confident(text)
                                  or (self._csat_tries and words >= 4 and p.intent == "unknown")):
                self.awaiting = None                       # one more question after all: answer it
                return self._route(text, p)
            return self._on_rating(text)
        if a == "lead":
            r = self._on_lead(text, p)
            if r:
                return r
            a = None
        if a == "lead_time":
            self.awaiting, a = None, None
            when = next((name for name, pat in _TIMES if pat.search(text)), None)
            if when and p.intent not in INTENT_TOOL:
                self._audit("lead_time", {"call_id": self.s.call_id, "ref_id": self._lead_ref, "preferred_time": when})
                return self._r("lead_time_ok", "ANSWER") + self._r("anything_else", "ANSWER")
            if p.intent in ("unknown", "digits", "thanks") and len(text.split()) <= 4:
                return self._r("anything_else", "ANSWER")          # the lead stays, at any time
        if p.intent in ("block_card", "unblock_card", "unknown") and a in (None, "auth", "offer_human", "clarify") and not card_pause(text) and (why := not_a_block_request(text)):
            # "don't block it", "what happens if I block it": no code is sent and nothing is asked for
            self._gate("cancel_pending")
            self.pending = self.token = self.awaiting = self.clarify = None
            if why == "what_if":
                return self._r("block_modes", "ANSWER") + self._r("anything_else", "ANSWER")
            if re.search(r"\b(status|active|chal raha|working)\b|स्टेटस|स्थिति|સ્ટેટસ", text, re.I):
                return self._run("debit_card_status", {})
            return self._r("cancelled", "ANSWER") + self._r("anything_else", "ANSWER")
        if card_pause(text) and (
            p.intent == "block_card" or (self.pending and self.pending["intent"] in
                                        ("block_card", "unblock_card", "card_channel"))
        ):
            self._gate("cancel_pending")
            self.pending = self.token = self.awaiting = self.clarify = None
            self.queued = self.after_action_transfer = None
            return self._r("cancelled", "ANSWER") + (_WHICH.search(text) and self._cards_held() or self._r("card_pause", "CLARIFY"))
        if a == "confirm":
            return self._on_confirm(text, p)
        if (a is None and self.pending and self.pending["intent"] in INTENT_TOOL and self.s.tier < Tier.VERIFIED
                and p.intent in ("digits", "unknown") and p.slots.get("last4") and self.s.candidate_cif):
            return self._on_auth_digits(p.slots["last4"])       # the digits asked for earlier, after a question in between
        if a == "auth":
            if p.slots.get("last4"):
                return self._on_auth_digits(p.slots["last4"])
            if p.intent in ("human", "goodbye", "social_engineering", "fraud_report"):
                self.awaiting = None
            elif p.intent == "capabilities":
                return self._r("capabilities", "ANSWER") + self._r("verify_again", "VERIFY")
            else:
                kind = self._waiting_kind(text, p)
                if kind == "cant_verify":
                    # no card or passbook at hand: say what is still possible and offer a person
                    self.awaiting, self.offered_human = "offer_human", True
                    return self._r("verify_cant", "CLARIFY")
                if kind == "verify_help":
                    return self._nudge(kind, "verify_why")
                if kind is None and p.intent in INTENT_TOOL and (not self.pending or p.intent != self.pending["intent"]):
                    self.awaiting = None             # a different request: take it (it needs the same check)
                    return self._run(p.intent, self._args_for(p.intent, p.slots))
                if kind is None and (p.intent == "kb_question" or self._kb_confident(text)):
                    self.awaiting = None        # answered without the digits; they still count if the caller says them later
                    return self._knowledge(text, asked=True)
                return self._nudge(kind or "ack", "verify_again")
        if a == "otp":
            kind = self._waiting_kind(text, p)
            if kind is None and self._another_question(text, p):
                # a question while the code is on its way: answer it; the code can still be typed
                pending, tries, self.pending, self.awaiting = self.pending, self._wait_tries, None, None
                r = self._route(text, p)
                if self.awaiting is None and not r.end_call:
                    self.pending, self.awaiting, self._wait_tries = pending, "otp", tries
                    return self._without_tail(r) + self._r("otp_still", "VERIFY")
                return r
            if p.intent in ("human", "goodbye"):
                self.awaiting = None
            elif kind == "resend_code":
                self._gate("send_otp")
                return self._r("otp_resent", "VERIFY")
            elif kind == "cant_verify":
                self.awaiting, self.offered_human = "offer_human", True
                return self._r("verify_cant", "CLARIFY")
            elif kind in ("verify_help", "ack"):
                return self._nudge(kind, "otp_wait")
            elif self.gate_consent(text) == "no":
                # "nahi, rehne do" while the code is pending: drop the action, nothing is done
                self.awaiting, self.pending = None, None
                return self._r("cancelled", "ANSWER") + self._r("anything_else", "ANSWER")
            else:
                return self._nudge("ack", "otp_wait")
        if a == "clarify":
            resolved = self._resolve_option(p)
            if not resolved and self.clarify.get("field") == "account" and len(self.clarify["options"]) == 1 and self.gate_consent(text) == "yes":
                resolved = {"account_last4": self.clarify["options"][0]["last4"]}      # "you have one, ending 0150. Is that the one?"
            if (not resolved and p.slots.get("mode") and self.clarify.get("field") == "card"
                    and self.pending and self.pending["intent"] == "block_card"):
                self.pending["args"]["mode"] = p.slots["mode"]     # "temporary", said before the card: keep it
                return self._ask_clarify()
            other = p.slots.get("card")
            if self.clarify.get("field") == "mode" and self.pending and other and other != self.clarify.get("card"):
                # "temporary or permanent?" - "the credit card one": it was about another card all along
                args = {k: v for k, v in self.pending["args"].items() if k != "last4"} | {"card": other} | resolved
                self.awaiting, self.clarify, self.pending["args"] = None, None, args
                return self._run(self.pending["intent"], args)
            if (not resolved and self.clarify.get("field") == "account" and self.pending and self.pending["intent"] == "balance"
                    and p.intent in ("unknown", "balance") and _BOTH.search(text)):
                ends = [o["last4"] for o in self.clarify["options"]][:3]
                self.awaiting, self.clarify = None, None
                return self._each_balance(ends)
            if resolved:
                self.awaiting, self.clarify = None, None
                self.pending["args"].update(resolved)
                self._account = resolved.get("account_last4") or self._account
                return self._run(self.pending["intent"], self.pending["args"])
            if (self.clarify.get("field") == "account" and p.slots.get("salary")
                    and not any(o.get("salary") for o in self.clarify.get("options", []))):
                # "the salary one" when no account shows salary credits: say so, then ask again
                return self._r("no_salary_account", "CLARIFY") + self._ask_clarify()
            if p.intent in ("unknown", "digits", "thanks"):
                self.clarify["tries"] = self.clarify.get("tries", 0) + 1
                if self.clarify["tries"] >= 2:
                    # don't loop: after asking three times, offer a person instead
                    self.awaiting, self.clarify, self.offered_human = "offer_human", None, True
                    return self._r("offer_human", "CLARIFY")
                return self._ask_clarify()
            self.awaiting, self.clarify = None, None
        if a == "offer_human":
            ans = self.gate_consent(text)
            self.awaiting = None
            # "please block my card" and a long sentence that happens to contain "ji" are not a yes to this offer
            if ans == "yes" and p.intent not in INTENT_TOOL and (p.intent == "human" or len(text.split()) <= 6):
                return self._to_person("caller accepted human help")
            if ans == "no":
                return self._r("anything_else", "ANSWER")
        if a == "loan_type":
            self.awaiting = None
            named = next((name for name, pat in _LOAN_TYPES if re.search(pat, text.lower())), None)
            if named and len(text.split()) <= 5 and p.intent in ("unknown", "kb_question", "loan_info", "apply_product"):
                return self._knowledge(f"{named} eligibility", asked=True)
        if a == "fd_tenure":
            self.awaiting, quote = None, self._quote or {}
            term = fd_quote.term_in(text if not text.strip(" .").isdigit() else f"{text.strip(' .')} saal")
            if quote and term is not None:
                r = self._fd_estimate(quote["amount"], term, quote["senior"] or fd_quote.senior_in(text))
                return r or self._knowledge(f"fd rate {text}", asked=True)
        if a == "offer_block":
            ans = self.gate_consent(text)
            self.awaiting = None
            if p.intent in ("card_channel", "unblock_card"):          # "online payments chalu karo" is no yes to a block
                return self._run(p.intent, self._args_for(p.intent, p.slots))
            asked = p.intent == "block_card" and ans != "no"
            if ans == "yes" or asked:                                 # "mera card block karo" takes the offer up as clearly as a yes
                self.after_action_transfer = "FRAUD"
                said = {k: v for k, v in self._args_for("block_card", p.slots).items() if v} if asked else {}
                return self._run("block_card", {"card": "debit", "mode": "permanent", **said})
            return self._transfer("suspected fraud reported", dept="FRAUD")

        intent = p.intent
        if intent != "human" and about_another_bank(text) and (intent in ("unknown", "kb_question") or intent in _PRODUCT_TOPICS):
            return self._knowledge(text, asked=True)          # another bank's rate: "I don't know", never AU's rate instead
        if (("anything_else" in self._last_keys or "greeting" in self._last_keys)
                and intent in ("unknown", "greeting", "thanks", "kb_question")
                and len(text.split()) <= 4 and self.gate_consent(text) == "yes"):
            return self._r("anything_else_yes", "ANSWER")
        if intent == "unknown" and len(text.split()) <= 3 and self.gate_consent(text) == "yes":
            return self._r("listening", "ANSWER")             # "yes", "haan" with no question open: the caller checks the line
        if m := _CARD_FAILS.search(text):
            if intent in ("unknown", "kb_question", "debit_card_status", "transactions", "card_channel", "balance") and "credit" not in text.lower():
                self._wants_channel = next(c for c, pat in _CHANNEL_WORDS if re.search(pat, m.group(), re.I))
                return self._run("debit_card_status", {})
        if intent == "unknown" and (amount := self._gold_sum(text)):
            return self._r("gold_amount", "ANSWER", amount=_amt(amount, self.lang))
        if intent in ("fd_maturity_amount", "fd_info", "balance", "kb_question", "unknown", "apply_product", "transactions") and (r := self._calculate(text)):
            return r
        sid = playbooks.start(text, intent) or playbooks.sum_asked(text, intent)
        if sid:
            self._pb = {"id": sid, "facts": {}, "asked": [], "said": text}
            return self._play(playbooks.read(sid, text))
        if (intent in ("unknown", "kb_question") or (intent in ("balance", "transactions") and not re.search(r"\bbalance\b|transaction|बैलेंस", text, re.I))
                ) and _OPEN_ACCOUNT.search(text):
            hits = self._find(text)
            named = hits and hits[0].card.get("id") != "savings_variants" and (
                hits[0].score >= KB_CONFIDENT or (_BUSINESS.search(text) and hits[0].card["category"] == "current"))
            r = self._knowledge(text if named else text + " account opening documents", asked=True)
            if r.move != "ANSWER" or r.end_call:
                return r
            self.awaiting, self.offered_human = "offer_human", True
            return self._without_tail(r) + self._r("offer_open", "ANSWER")
        if intent == "greeting":
            return self._r("listening", "ANSWER")
        if intent == "maybe_human":
            self.awaiting, self.offered_human = "offer_human", True
            return self._r("offer_person", "CLARIFY")
        if intent == "capabilities":
            return self._r("capabilities", "ANSWER")
        if intent == "who_are_you":
            return self._r("who_are_you", "ANSWER")
        if intent == "thanks":
            return self._r("thanks", "ANSWER")
        if intent == "maybe_goodbye":
            return self._r("anything_else", "ANSWER")
        if intent == "goodbye":
            self.awaiting, self._csat_tries = "csat", 0   # one last question: how was the call, 1 to 5
            return self._r("csat_ask", "ANSWER")
        if intent == "human":
            return self._to_person("caller asked for a human")
        if intent == "secret_request" and own_topic(text) and self._kb_confident(text):
            return self._knowledge(text, asked=True)           # "PIN bhool gaya", when an approved card says how to reset it
        if intent == "secret_request":
            self._audit("security_event", {"call_id": self.s.call_id, "type": "secret_requested"})
            return self._r("never_secrets", "ANSWER") + self._r("anything_else", "ANSWER")
        if intent in ("apply_product", "loan_info", "kb_question", "unknown") and _LOAN_WORD.search(text.lower()) and _WANTS_LOAN.search(text) and not (
                _LOAN_NAMED.search(text.lower()) or _HAS_LOAN.search(text) or _LOAN_ASK.search(re.sub(r"\bke liye\b|\bfor (a|the)\b|માટે|साठी|के लिए", "", text.lower())) or own_topic(text)):
            self.awaiting = "loan_type"
            return self._r("loan_kind", "CLARIFY")
        if intent == "apply_product":
            t = text.lower()
            if own_topic(text) and not _APPLIES.search(text):
                return self._knowledge(text, asked=True)       # "naya card kitne din mein milega": when, not a new application
            hits = self._find(text)
            if hits and hits[0].score >= KB_CONFIDENT and not _APPLIES.search(text) and playbooks.has_question(text):
                return self._knowledge(text, asked=True)       # "home loan ke liye co-applicant?" is a question
            self._specialise(specialists.for_card(hits[0].card) if hits else None)
            dept = "LOANS" if "loan" in t or "लोन" in t else "CARDS" if "card" in t or "कार्ड" in t else "DEPOSITS"
            return self._r("apply_handoff", "TRANSFER") + self._transfer("new product application", dept=dept)
        if intent == "social_engineering":
            self._specialise(specialists.for_intent(intent))
            self._audit("security_event", {"call_id": self.s.call_id, "type": "social_engineering_or_injection",
                                           **({"kind": self.guard_hit.kind} if self.guard_hit else {})})
            if self.guard_hit and self.guard_hit.kind == "third_party":
                self.pending = None
                self.awaiting, self.offered_human = "offer_human", True
                return self._r("third_party", "CLARIFY")
            return self._r("social_engineering", "ANSWER")
        if intent == "fraud_report":
            self._specialise(specialists.for_intent(intent))
            self.awaiting = "offer_block"
            return self._r("fraud_first", "CLARIFY")
        low = text.lower()
        self._summary_focus = self._one_fact = None
        if intent in ("unknown", "kb_question", "loan_info", "fd_info") and _SAME_FOR_ALL.search(text) and (card := self.kb.by_id("personal_loan_rate")):
            r = self._r("rate_by_profile", "ANSWER")
            r.intent, r.citations, r.card, self.misses = "kb_question", [self.kb.citation(card)], card["id"], 0
            return r + self._r("anything_else", "ANSWER")
        if (own_topic(text) or NOT_SOLD.search(text)) and (intent in ("unknown", "kb_question", "balance") or intent in _PRODUCT_TOPICS):
            return self._knowledge(text, asked=True)      # its own card, or "I don't have verified information"
        if intent in ("fd_maturity_amount", "fd_info", "balance", "kb_question", "unknown") and fd_quote.asked(
                text, self.topic in ("fd", "rates", "deposits"), self.topic in ("loan", "loans")):
            amount, term, senior = fd_quote.amount_in(text), fd_quote.term_in(text), any(
                fd_quote.senior_in(t) for role, t in self.history[-5:] if role == "caller")   # this turn or the two before it
            outside = term is not None and not fd_quote.in_range(self.kb, *term)
            if term and amount >= fd_quote.limit(self.kb) > fd_quote.MAX_AMOUNT:
                return self._r("fd_too_big", "ANSWER", amount=_amt(amount, self.lang), limit=_amt(fd_quote.limit(self.kb), self.lang))
            if outside or term is None and amount < fd_quote.MAX_AMOUNT:
                self._quote, self.awaiting = {"amount": amount, "senior": senior}, "fd_tenure"
                return self._r("fd_term_range", "CLARIFY") if outside else self._r("fd_quote_ask", "CLARIFY", amount=_amt(amount, self.lang))
            r = self._fd_estimate(amount, term, senior) if term else None
            return r or self._knowledge("fd rate " + text, asked=True)   # no card for it: the rates we do have
        if intent in ("unknown", "kb_question", "apply_product", *_PRODUCT_TOPICS) and followups.unknown_product(text, self._approved_words()):
            return self._r("no_such_product", "CLARIFY")
        if intent in ("unknown", "kb_question", "fd_info", "fd_maturity_amount") and (
                claimed := followups.claimed_fd_rate(text, self._deposit_rates())) is not None:
            return self._r("no_such_rate", "CLARIFY", rate=f"{claimed:g}")
        if (routed := card_for(text)) and (intent in ("unknown", "kb_question", "balance", "fd_maturity_amount") or intent in _PRODUCT_TOPICS) and (
                routed == NO_CARD or self.kb.by_id(routed)):
            return self._knowledge(text, asked=True)          # it names a product and what to know about it
        if intent in ("loan_info", "kb_question", "unknown") and _LOAN_WORD.search(low) and _LOAN_ASK.search(low) and not (
                _LOAN_NAMED.search(low) or _OWN.search(low) or re.search(r"document|kagaz|papers?|दस्तावेज|कागज", low)):
            self.awaiting = "loan_type"
            return self._r("which_loan", "CLARIFY")
        if intent in ("transactions", "credit_card_info", "unknown") and (
            "outstanding" in low and "payment" in low and re.search(r"unchanged|not changed|कम नहीं|not reduced", low)
        ):
            self._detail_note = ("credit_card_info", "posting")
            return self._run("credit_card_info", {})
        if intent in ("fd_info", "fd_maturity_amount", "kb_question", "unknown") and re.search(
            r"\bfd\b|fixed deposit|एफडी", low
        ) and re.search(r"break|तोड़|early withdrawal", low) and re.search(r"receive|मिलेंगे|payout", low):
            self._detail_note = ("fd_info", "early_quote")
            return self._run("fd_info", self._args_for("fd_info", p.slots))
        if intent == "fd_maturity_amount" and _NEW_FD.search(low) and not _OWN.search(low):
            return self._knowledge(text, asked=True)      # "ek saal ki FD pe kitna milega": the rate, not a deposit they hold
        if intent == "fd_maturity_amount" or (intent == "unknown" and self.topic == "fd" and _refers_back(text)):
            if re.search(r"fds\b|multiple|more than one|एक से ज्यादा", low):
                self._summary_focus = "multiple"
            self._detail_note = None
            return self._run("fd_maturity_amount", {})
        advice = _ADVICE.search(low) and (not _OWN.search(low) or _NEW.search(low))
        personal = not advice and (_OWN.search(low) or (_PERSONAL.search(low) and not _GENERIC.search(low)))
        if intent in ("balance", "kb_question", "unknown") and re.search(
            r"required balance|balance maintain", low
        ) and re.search(r"this month|इस महीने", low):
            self._detail_note = ("balance", "maintenance_unknown")
            return self._run("balance", self._args_for("balance", p.slots))
        if re.search(r"foreclosure amount", low) and re.search(r"my loan|मेरा|मैं |mere loan", low):
            self._detail_note = ("loan_info", "loan_detail_unknown")
            return self._run("loan_info", {})
        if intent in ("balance", "kb_question", "unknown") and re.search(
            r"this account|इस account|my account", low
        ) and re.search(r"benefits?|variant", low):
            self._detail_note = ("balance", "variant_unknown")
            return self._run("balance", self._args_for("balance", p.slots))
        if intent in ("credit_card_info", "loan_info", "unknown", "kb_question") and _LOAN_AGE.search(low):
            return self._knowledge(text + " eligibility", asked=True)          # "age limit" is no credit card limit
        if advice and intent in INTENT_TOOL and (intent in _PRODUCT_TOPICS or intent == "balance"):
            if self._find(text):
                return self._knowledge(text, asked=True)
        if intent == "balance" and _FD_BALANCE.search(low) and not _NOT_FD_BALANCE.search(low):
            intent, personal = "fd_info", True           # "FD mein kitna balance hai" is not the savings balance
        if intent in INTENT_TOOL and intent in _PRODUCT_TOPICS and not personal:
            # "gold loan milta hai?" names a product, not the caller's own loan: answer from the KB
            hits = self._find(text)
            if hits and hits[0].score >= 1.0:
                return self._knowledge(text, asked=True)
        if intent in INTENT_TOOL:
            if intent == "fd_info" and re.search(r"fds\b|multiple|more than one|एक से ज्यादा|maturing first", low):
                self._summary_focus = "multiple"
            if intent == "loan_info" and re.search(r"next|अगली|agli", low):
                self._summary_focus = "next"
            if intent == "relationship_summary":
                self._summary_focus = _summary_request(low)
            self._detail_note = _missing_detail(intent, low)
            self._one_fact = None if self._detail_note or self._summary_focus else own_fact(intent, low)
            return self._run(intent, self._args_for(intent, p.slots))
        return self._knowledge(text, asked=intent == "kb_question")  # both go to the grounded KB

    # ================================================================= gate interaction
    def _specialise(self, sid: str | None) -> None:
        """Hand the call to a specialist. Verification, language and history stay; the gate limits the actions."""
        if sid is None or sid == self.specialist:
            return
        self._audit("specialist", {"call_id": self.s.call_id, "from": self.specialist, "to": sid})
        self.specialist = sid
        self.gate.set_scope(self.s, specialists.SPECIALISTS[sid].actions)

    def _each_balance(self, ends: list[str]) -> Reply:
        """The balance of each account, one request to the gate for each; four or more would be a list nobody can follow."""
        r = None
        for end in ends[:3]:
            if r and r.parts and r.parts[-1].key == "anything_else":       # "anything else?" comes once, at the end
                tail = r.parts.pop()
                r.text, r.speak = r.text.removesuffix(tail.render()).rstrip(), r.speak.removesuffix(tail.render(True)).rstrip()
            one = self._run("balance", {"account_last4": end})
            r = r + one if r else one
        return r

    def _cards_held(self) -> Reply | None:
        """ "Which card do you mean?": the caller's own cards, once they are known to be the caller. Names only, no amounts."""
        if self.s.tier < Tier.VERIFIED:
            return None
        held = [(kind, d.data) for kind, tool in (("debit", "get_debit_card"), ("credit", "get_credit_card"))
                if (d := self._gate("request", tool)).kind == "ALLOW" and d.data.get(f"has_{kind}_card")]
        return self._r("cards_held", "CLARIFY", options=self._options(
            [(d["last4"], word(kind, self.lang) if (name := card_label(d["card_type"], kind)) == "credit card" else f'{name}, {word(kind, self.lang)}') for kind, d in held])) if held else None

    def _run(self, intent: str, args: dict) -> Reply:
        tool = INTENT_TOOL[intent]
        self._specialise(specialists.for_intent(intent))
        args = {k: v for k, v in args.items() if v is not None}
        # "both accounts": kept while the caller is checked, and not narrowed to the account whose digits they gave
        self._each = intent == "balance" and not args.get("account_last4") and (self._each or bool(_EACH_ACCOUNT.search(self._said)))
        if intent in ("balance", "transactions") and not self._each:
            if args.get("account_last4"):
                pass                              # already chosen ("doosra khata" to "which one?")
            elif _OTHER_ACCOUNT.search(self._said):
                other = self._other_account() if self._account and _MY_OTHER.fullmatch(self._said) else None
                self._account = other
                if other:
                    args.setdefault("account_last4", other)
            elif self._account and self.s.tier >= Tier.VERIFIED:
                args.setdefault("account_last4", self._account)
        self.pending = {"intent": intent, "tool": tool, "args": args}
        d = self._gate("request", tool, args)
        if d.kind == "ALLOW" and intent in ("balance", "transactions") and args.get("account_last4"):
            self._account = args["account_last4"]      # the gate opened it, so it is theirs: the next question is about this one
        if d.kind == "NEED_AUTH":
            if self.s.tier < Tier.VERIFIED:
                if not self.s.candidate_cif:
                    return self._r("not_registered", "TRANSFER") + self._transfer("unregistered caller", dept="GRIEVANCE")
                self.awaiting = "auth"
                said = getattr(self, "_said", "")
                digits = str(args.get("last4") or args.get("account_last4") or "")
                if len(digits) == 4 and digits.isdigit() and _OFFERED_DIGITS.search(said):
                    # "block my card, last four digits 1362": the caller offered the verification factor with the request.
                    # It goes through the gate as one counted attempt, exactly like digits said on their own.
                    return self._on_auth_digits(digits)
                return self._r("ask_verify", "VERIFY", intent=intent)
            od = self._gate("send_otp")
            if od.kind != "ALLOW":
                return self._r("locked", "TRANSFER") + self._transfer("security lock")
            self.awaiting = "otp"
            return self._r("otp_sent", "VERIFY", intent=intent)
        if d.kind == "NEED_CLARIFICATION":
            if d.data["field"] in ("scope", "inquiry", "unknown_target"):
                self.pending = None
                if d.data["field"] == "scope":
                    self.awaiting, self.offered_human = "offer_human", True
                    # one switch the bank doesn't have ("international") is named; several at once are a combination
                    one_unsupported = _RESTRICTED_CHANNEL.search(self._said.lower()) and not re.search(
                        r"online|e-?com|internet|ऑनला[इई]न|\bpos\b|swipe|\batm\b|एटीएम", self._said.lower())
                    return self._r("channel_unsupported" if one_unsupported else "scope_help", "CLARIFY")
                if d.data["field"] == "inquiry":
                    return self._r("unblock_info", "CLARIFY")
                return self._r("no_such_card", "CLARIFY", asked=_dig(d.data["asked"], self.lang))
            if self._both and d.data["field"] == "card" and len(d.data.get("options", [])) == 2:
                # both cards: one after the other, each with its own read-back and its own yes
                first, second = (o["card"] for o in d.data["options"])
                self._both, self._next_card = False, (intent, second)
                return self._run(intent, {**args, "card": first})
            if self._each and d.data["field"] == "account" and not d.data.get("reason"):
                self._each = False
                return self._each_balance([o["last4"] for o in d.data["options"]])
            self.clarify, self.awaiting = d.data, "clarify"
            return self._ask_clarify()
        if d.kind == "NEED_CONFIRMATION":
            self.token, self.awaiting = d.data["token"], "confirm"
            return self._readback(d.data["action"], d.data["params"])
        if d.kind == "ALLOW":
            self.pending = None
            self.misses = 0
            if tool in details.ACCOUNT_VIEWS and d.data.get("has_fd", d.data.get("has_loan", d.data.get("has_credit_card", d.data.get("count", 1)))):
                self._note(tool, args)
            narrowed = {k: getattr(self, k, None) for k in _NARROWED}
            r = self._answer(intent, d.data)
            if r.move == "ANSWER":
                self._showing = [*self._showing, {"what": intent, "args": args, "said": self._said, "narrowed": narrowed}]
            if r.move != "ANSWER":                    # a question came first ("which amount?"): nothing was answered yet
                self._sendable, self._fresh = None, False
            return r
        self.pending = None
        if self.s.locked:
            return self._r("locked", "TRANSFER") + self._transfer("security lock")
        if self.s.hold:
            self.awaiting, self.offered_human = "offer_human", True
            return self._r("scam_held", "CLARIFY")
        return self._r("chat_call_only", "ANSWER") if self.chat and d.reason == CALL_ONLY else self._r("action_refused", "ANSWER", reason=d.reason or "not permitted")

    def _resume(self) -> Reply:
        if not self.pending:
            return self._r("anything_else", "ANSWER")
        return self._run(self.pending["intent"], self.pending["args"])

    def _on_auth_digits(self, digits: str) -> Reply:
        d = self._gate("verify_knowledge", digits)
        if d.kind == "ALLOW":
            self.awaiting = None
            self._name = self._first_name()
            args = (self.pending or {}).get("args", {})
            if args.get("account_last4") == digits and not self._owns_account(digits):
                # "debit card ke last 4 digit 1362, balance batao": the digits verified the caller;
                # they name a card, not an account, so the account is still to be chosen
                args.pop("account_last4")
            if self._owns_account(digits):
                self._account = digits               # they named their account: do not ask "which one?" next
            return self._r("verify_ok", "VERIFY", name=self._name or "") + self._resume()
        if self.s.locked:
            return self._r("locked", "TRANSFER") + self._transfer("verification failed 3 times")
        if not self.s.candidate_cif:
            return self._r("not_registered", "TRANSFER") + self._transfer("unregistered caller", dept="GRIEVANCE")
        return self._r("verify_fail", "VERIFY", left=d.data.get("attempts_left", 0))

    def _on_confirm(self, text: str, p) -> Reply:
        d = self._gate("confirm", self.token, text)
        if d.kind == "NEED_CONFIRMATION":
            return self._r("only_now" if d.reason == "asked for later" else "confirm_unclear", "CONFIRM") + self._readback(d.data["action"], d.data["params"])
        self.awaiting, self.token = None, None
        if d.kind != "EXECUTED":
            self._next_card = None
        if d.kind == "CANCELLED":
            correction = {k: v for k, v in self._args_for(self.pending["intent"], p.slots).items() if v is not None}
            if correction and self.pending:
                # mid-sentence correction: "nahi, credit card wala" -> re-propose with the new detail
                args = {**self.pending["args"], **correction}
                if "card" in correction and "last4" not in correction:
                    args.pop("last4", None)
                lead_in = "changed" if d.data.get("changed") else "cancelled"
                return self._r(lead_in, "CLARIFY") + self._run(self.pending["intent"], args)
            self.pending = None
            return self._r("cancelled", "ANSWER") + self._r("anything_else", "ANSWER")
        if d.kind == "EXECUTED":
            self.actions.append({"action": d.tool, "ref_id": d.data["ref_id"], "detail": d.data["detail"]})
            self.pending = None
            self._note("receipt", {"ref": d.data["ref_id"]})
            r = self._receipt(d.tool, d.data)
            if self.after_action_transfer:
                dept, self.after_action_transfer = self.after_action_transfer, None
                return r + self._transfer("suspected fraud; card blocked", dept=dept)
            if self._next_card and d.tool in ("block_card", "unblock_card"):
                (intent, card), self._next_card = self._next_card, None
                mode = {"TEMP_BLOCKED": "temporary", "PERM_BLOCKED": "permanent"}.get(d.data["detail"].get("status"))
                return r + self._run(intent, {"card": card, **({"mode": mode} if intent == "block_card" else {})})
            return r + self._r("anything_else", "ANSWER")
        if d.kind == "FAILED":
            self.pending = None
            return self._r("action_failed", "TRANSFER") + self._transfer(f"action failed: {d.data.get('error')}")
        self.pending = None
        return self._r("chat_call_only", "ANSWER") if self.chat and d.reason == CALL_ONLY else self._r("action_refused", "ANSWER", reason=d.reason or "not permitted")

    # ================================================================= clarification
    def _ask_clarify(self) -> Reply:
        c, L = self.clarify, self.lang
        f = c["field"]
        # "4512 wala" when no account or card ends 4512: say so first, never pick another one
        missing = None
        if c.get("reason") in ("no such account", "no such card") and c.get("asked"):
            missing = self._r("no_such_account" if f == "account" else "no_such_card", "CLARIFY",
                              asked=_dig(c["asked"], L))
        if f == "account":
            opts = c["options"]
            if c.get("tries") and not missing and len(opts) == 2:       # not understood once: a shorter question, answered by digits
                a, b = (_dig(o["last4"], L) for o in opts)
                return self._r("which_account_again", "CLARIFY", a=a, b=b)
            r = self._r("which_account" if len(opts) > 1 else "only_account", "CLARIFY", n=len(opts), options=self._options(
                [(o["last4"], o["type"]) for o in opts]))
            return missing + r if missing else r
        if f == "card":
            r = self._r("which_card", "CLARIFY", options=self._options(
                [(o["last4"], f'{o["type"]}, {word(o["card"], L)}') for o in c["options"]]))
            return missing + r if missing else r
        if f == "mode":
            return self._r("which_mode", "CLARIFY", card=word(c["card"], L), digits=_dig(c["last4"], L))
        if f == "channel":
            return self._r("which_channel", "CLARIFY")
        if f == "enabled":
            return self._r("which_onoff", "CLARIFY", channel=word(c["channel"], L))
        return self._r("not_understood", "CLARIFY")

    def _options(self, pairs: list[tuple[str, str]]):
        L = self.lang
        sep = f' {word("or", L)} '

        def render(mode):
            return sep.join(f'{word("ending", L)} {_dig(d, L)(mode)} ({label})' for d, label in pairs)
        return render

    def _ending_said(self, opts: list[dict]) -> str | None:
        """ "17 wala", "seventeen", "satrah wala": the one offered account that ends so."""
        said = self._said.lower()
        nums = re.findall(r"(?<!\d)\d{2,3}(?!\d)", said)
        hits = {o["last4"] for o in opts for n in [int(o["last4"][-2:])] if n >= 10 and (
            any(o["last4"].endswith(x) for x in nums)
            or any(re.search(rf"(?<!\w){re.escape(number_words(n, lang))}(?!\w)", said) for lang in ("en", "hinglish", "hi")))}
        return hits.pop() if len(hits) == 1 else None

    def _resolve_option(self, p) -> dict:
        f, opts, s = self.clarify["field"], self.clarify.get("options", []), p.slots
        if f == "account":
            if s.get("last4") and any(o["last4"] == s["last4"] for o in opts):
                return {"account_last4": s["last4"]}
            if "ordinal" in s and s["ordinal"] < len(opts):
                return {"account_last4": opts[s["ordinal"]]["last4"]}
            if s.get("account_type"):
                m = [o for o in opts if o["type"].lower() == s["account_type"]]
                if len(m) == 1:
                    return {"account_last4": m[0]["last4"]}
            if s.get("salary"):   # "the salary one"
                m = [o for o in opts if o.get("salary")]
                if len(m) == 1:
                    return {"account_last4": m[0]["last4"]}
            if (end := self._ending_said(opts)) or (opts and _ANY.search(self._said)):
                return {"account_last4": end or opts[0]["last4"]}
        elif f == "card":
            if s.get("last4") and any(o["last4"] == s["last4"] for o in opts):
                return {"last4": s["last4"]}
            if s.get("card") and any(o["card"] == s["card"] for o in opts):
                return {"card": s["card"]}
            if "ordinal" in s and s["ordinal"] < len(opts):
                return {"last4": opts[s["ordinal"]]["last4"]}
        elif f in _SPOKEN_ORDER:
            key = {"mode": "mode", "channel": "channel", "enabled": "enabled"}[f]
            if s.get(key) is not None:
                return {key: s[key]}
            order = _SPOKEN_ORDER[f]  # "the first one" = the first option as HaanJi said it
            if "ordinal" in s and s["ordinal"] < len(order):
                return {key: order[s["ordinal"]]}
        return {}

    # ================================================================= answers
    def _readback(self, action: str, prm: dict) -> Reply:
        L = self.lang
        if action == "block_card":
            return self._r("confirm_block", "CONFIRM", mode=word(prm["mode"], L),
                           card_type=card_label(prm["card_type"], prm["card"]),
                           digits=_dig(prm["last4"], L))
        if action == "unblock_card":
            return self._r("confirm_unblock", "CONFIRM", card_type=card_label(prm["card_type"], prm["card"]),
                           digits=_dig(prm["last4"], L))
        return self._r("confirm_channel", "CONFIRM", channel=word(prm["channel"], L),
                       onoff=word("on" if prm["enabled"] else "off", L), digits=_dig(prm["last4"], L))

    def _receipt(self, action: str, data: dict) -> Reply:
        L, det = self.lang, data["detail"]
        if action == "block_card":
            return self._r("done_block", "ACT", digits=_dig(det["last4"], L), status_word=word(det["status"], L),
                           ref=data["ref_id"])
        if action == "unblock_card":
            return self._r("done_unblock", "ACT", digits=_dig(det["last4"], L), ref=data["ref_id"])
        return self._r("done_channel", "ACT", channel=word(det["channel"], L),
                       onoff=word("on" if det["enabled"] else "off", L), digits=_dig(det["last4"], L),
                       ref=data["ref_id"])

    def _answer(self, intent: str, d: dict) -> Reply:
        L = self.lang
        note = self._detail_note[1] if self._detail_note and self._detail_note[0] == intent else None
        self._detail_note = None
        one, self._one_fact = None if self._fd_asked else self._one_fact, None      # an FD we do not hold: describe the one on record
        if intent == "balance":
            if note == "variant_unknown":
                r = self._r("variant_unknown", "ANSWER")
                r.citations.append("SIMULATED_CBS")
                return r + self._r("anything_else", "ANSWER")
            self.topic = "balance"
            r = self._r("balance", "ANSWER", acc_type=d["account_type"], digits=_dig(d["account_last4"], L),
                        amount=_amt(d["balance"], L))
            if d.get("salary_account") and self._account not in self._salary_said:
                self._salary_said = (*self._salary_said, self._account)       # worth saying once, not with every balance
                r = r + self._r("salary_note", "ANSWER")
        elif intent in ("fd_info", "fd_maturity_amount"):
            if not d["has_fd"]:
                return self._r("no_fd", "ANSWER")
            self.topic = "fd"
            if d.get("matured"):
                r = self._r("fd_matured", "ANSWER", amount=_amt(d["fd_balance"], L), rate=d["interest_rate"],
                            date=_date(d["maturity_date"], L))
            elif intent == "fd_info":
                r = self._r(one if one in ("fd_date", "fd_own_rate", "fd_amount") else "fd", "ANSWER", amount=_amt(d["fd_balance"], L), rate=d["interest_rate"],
                            date=_date(d["maturity_date"], L))
            elif not d.get("start_date") and d.get("as_of") and d.get("interest_rate") is not None:
                # no start date on record (AU's sheet): from today's balance to the maturity date, and said as an estimate
                est = fd_maturity_estimate(d["fd_balance"], d["interest_rate"], d["as_of"], d["maturity_date"])
                r = self._r("fd_estimate", "ANSWER", amount=_amt(d["fd_balance"], L), rate=d["interest_rate"],
                            date=_date(d["maturity_date"], L), total=_amt(est, L))
            elif not d.get("start_date") or d.get("interest_rate") is None:
                # nothing to count from: an estimate would be invented, so don't make one
                r = self._r("fd_no_estimate", "ANSWER", amount=_amt(d["fd_balance"], L), rate=d["interest_rate"],
                            date=_date(d["maturity_date"], L))
            else:
                est = fd_maturity_estimate(d["fd_balance"], d["interest_rate"], d["start_date"], d["maturity_date"])
                r = self._r("fd_maturity", "ANSWER", date=_date(d["maturity_date"], L), amount=_amt(est, L))
            if self._summary_focus == "multiple":
                r = r + self._r("one_fd", "ANSWER")
            if d.get("matured") and not note:
                note = "no_future_fd"
            if self._fd_asked:   # "the FD ending 7824": say we don't see it before describing the one on record
                r = self._r("no_such_fd", "ANSWER", asked=_dig(self._fd_asked, L)) + r
                self._fd_asked = None
        elif intent == "loan_info":
            if not d["has_loan"]:
                return self._r("no_loan", "ANSWER")
            self.topic = "loan"
            r = self._r(one if one in ("loan_left", "loan_paid_left", "loan_due", "loan_balance", "loan_emi") else "loan", "ANSWER", loan_type=d["loan_type"], emi=_amt(d["emi_amount"], L),
                        date=_date(d["emi_due_date"], L), paid=d["emis_paid"], left=d["emis_left"],
                        balance=_amt(d["loan_balance"], L))
            if d.get("due_passed") and one == "loan_emi":
                r = r + self._r("emi_date_passed", "ANSWER", date=_date(d["emi_due_date"], L))
            elif d.get("due_passed") and one not in ("loan_left", "loan_paid_left", "loan_balance"):
                r = r + self._r("due_passed", "ANSWER")
                if not note and self._summary_focus == "next":
                    note = "next_unknown"
        elif intent == "credit_card_info":
            if not d["has_credit_card"]:
                return self._r("no_credit_card", "ANSWER")
            self.topic = "credit_card"
            if note == "due_first":
                r = self._r(note, "ANSWER", date=_date(d["due_date"], L), outstanding=_amt(d["outstanding"], L))
                note = None
            else:
                r = self._r(one if one in ("card_limit", "card_due_date", "card_dues") else "credit_card", "ANSWER", card_type=card_label(d["card_type"], "credit"),
                            digits=_dig(d["last4"], L), outstanding=_amt(d["outstanding"], L),
                            date=_date(d["due_date"], L), available=_amt(d["available"], L))
            if d.get("due_passed") and one not in ("loan_left", "loan_balance", "loan_emi", "card_limit"):
                r = r + self._r("due_passed", "ANSWER")
        elif intent == "debit_card_status":
            if not d.get("has_debit_card", True):
                return self._r("no_debit_card", "ANSWER") + self._r("anything_else", "ANSWER")
            onoff = lambda b: word("on" if b else "off", L)  # noqa: E731
            r = self._r("debit_card", "ANSWER", card_type=card_label(d["card_type"]), digits=_dig(d["last4"], L),
                        status=word(d["status"], L), ecom=onoff(d["ecom"]), pos=onoff(d["pos"]), atm=onoff(d["atm"]))
        elif intent == "transactions":
            if note in ("duplicate_check", "settlement") and not d.get("filters", {}).get("amount"):
                self.awaiting = "debit_details"
                key = "duplicate_check" if note == "duplicate_check" else "trace_debit"
                return self._r(key, "CLARIFY")
            def render_rows(rows):
                def render(mode):
                    return "; ".join(
                        f'{spoken_date(t["date"], L)}, {t["description"]}, '
                        f'{word("credit_txn" if t["type"] == "C" else "debit_txn", L)} {_amt(t["amount"], L)(mode)}'
                        for t in rows)
                return render
            if not d.get("filtered"):
                # a list is hard to keep in mind: say the newest, and offer the rest as a message. Said in full when the
                # caller names a number, asks to hear it, or no message can be sent.
                rows, asked, self._tx_count = d["transactions"], self._tx_count, None
                offer = self._sms_wanted is None and len(rows) > 1 and self._may_offer_sms()
                short = offer or (self._sms_wanted is not None and self.gate.can_text(self.s))
                items = rows[:min(asked, 5) if asked else 1 if short else 3]
                if len(items) == 1:
                    r = self._r("tx_latest", "ANSWER", digits=_dig(d["account_last4"], L), items=render_rows(items))
                else:
                    r = self._r("transactions", "ANSWER", n=len(items), digits=_dig(d["account_last4"], L),
                                items=render_rows(items))
                if offer and len(rows) > len(items) and not note:
                    if self._tx_payee:
                        r, self._tx_payee = self._r("tx_no_payee", "ANSWER") + r, None
                    r.citations.append("SIMULATED_CBS")
                    self._sms_offered, self.awaiting = True, "sms_offer"
                    return r + self._r("sms_offer", "ANSWER", n=len(rows))
            else:
                f = d["filters"]
                if d.get("spending") is not None:
                    r = self._spending(d)
                    r.citations.append("SIMULATED_CBS")
                    return r + self._r("anything_else", "ANSWER")
                base = word("tx_" + (f.get("kind") or f.get("direction") or "any"), L)
                key = "above_amt" if "min_amount" in f else ("about_amt" if f.get("approx") else "of_amt") \
                    if ("min_amount" in f or "amount" in f) else None

                def what(mode, base=base, key=key):   # "transactions above ₹5,000": say the filter back
                    if not key:
                        return base
                    return base + word(key, L).format(amount=_amt(f.get("min_amount", f.get("amount")), L)(mode))
                when = (word("today_w", L) if f.get("days") == 0 else
                        word("since_date", L).format(date=spoken_date(d["since"], L))) if d["since"] else ""
                digits = _dig(d["account_last4"], L)
                if not d["count"]:
                    r = self._r("tx_none", "ANSWER", what=what, digits=digits, when=when)
                    if d.get("last_match"):
                        r = r + self._r("tx_last_was", "ANSWER", item=render_rows([d["last_match"]]))
                elif f.get("largest"):
                    r = self._r("tx_largest", "ANSWER", digits=digits, items=render_rows(d["transactions"]))
                else:
                    r = self._r("tx_found", "ANSWER", what=what, digits=digits, when=when,
                                items=render_rows(d["transactions"]))
                    if d["count"] > 1:
                        r = r + self._r("tx_total", "ANSWER", n=d["count"], total=_amt(d["total"], L))
            if self._tx_payee:
                r = self._r("tx_no_payee", "ANSWER") + r
                self._tx_payee = None
        elif intent == "relationship_summary":
            extras = [word(k, L) for k, flag in (("fd", d["has_fd"]), ("loan", d["has_loan"]),
                                                 ("cc", d["has_credit_card"])) if flag]
            extra = (", " + ", ".join(extras)) if extras else ""
            r = self._r("relationship", "ANSWER", name=d["first_name"],
                        accounts=word("savings_1" if len(d["savings_accounts"]) == 1 else "savings_n", L).format(
                            n=len(d["savings_accounts"])), extras=extra)
            focus = self._summary_focus
            key = "summary_savings" if d["has_savings_only"] else "summary_money"
            total = self._r(key, "ANSWER", deposits=_amt(d["deposits_total"], L))
            r = total if focus in ("deposits", "totals") else r + total
            if focus == "deposits" and d.get("has_savings_only"):
                note = "savings_only"
            if focus == "activity":
                r = self._r("activity_unknown", "ANSWER")
            if focus == "ranking" and d.get("highest"):
                top = d["highest"]
                r = self._r("highest", "ANSWER", amount=_amt(top["balance"], L), digits=_dig(top["last4"], L))
            if focus not in ("deposits", "activity") and d.get("loan_outstanding") is not None:
                r = r + self._r("summary_loan", "ANSWER", amount=_amt(d["loan_outstanding"], L))
                if focus == "ranking":
                    note = "one_loan"
            elif focus in ("ranking", "totals"):
                r = r + self._r("no_loan", "ANSWER")
            if not focus and d.get("card_outstanding") is not None:
                r = r + self._r("summary_card", "ANSWER", amount=_amt(d["card_outstanding"], L))
            if "upcoming" in d:
                if d["upcoming"]:
                    def due(mode):
                        return "; ".join(word("due_" + u["what"], L).format(amount=_amt(u["amount"], L)(mode),
                                                                           date=spoken_date(u["date"], L))
                                         for u in d["upcoming"])
                    r = r + self._r("summary_due", "ANSWER", days=d["days"], items=due)
                else:
                    r = r + self._r("summary_nothing_due", "ANSWER", days=d["days"])
        else:
            r = self._r("not_understood", "CLARIFY")
        if note:
            r = r + self._r(note, "ANSWER")
        r.citations.append("SIMULATED_CBS")
        return r + self._r("anything_else", "ANSWER")

    def _kb_hits(self, text: str) -> list:
        """The knowledge cards that may answer, for the sentence at hand: once a turn, whoever asks."""
        if self._picked is None or self._picked[0] != text:
            self._picked = (text, self._pick(text))
        return self._picked[1]

    def _find(self, text: str) -> list:
        """The cards the model already picked for this very sentence, else the word search. Never waits for a model."""
        return self._picked[1] if self._picked and self._picked[0] == text else self.kb.search(text)

    def _pick(self, text: str) -> list:
        """The knowledge cards that may answer. Lexical search first; if a selector is on, it picks the card, or says none.
        No answer from it (timeout, error, a made-up id, low confidence): the lexical hit stands only if it scored 0.8+."""
        if _ABOUT_FD.fullmatch(text.strip()) and (card := self.kb.by_id("fd_basics")):
            return [Hit(card, 1.0)]                # only "about FD": the plain facts, not the foreign-currency deposit
        lex = self.kb.search(text)
        sel = self._selector
        if not sel or not sel.enabled or self.guard_hit or credit_card_lounge(text) or (_ai_first() and (NOT_SOLD.search(text) or about_another_bank(text))):
            return lex
        cards = self.kb.index_for(text, self.kb.cards)
        if not cards:
            return []
        before = next((t for who, t in reversed(self.history) if who == "caller" and t != text), "") if len(text.split()) <= 6 or (len(text.split()) <= 12 and _POINTS_BACK.search(text)) else ""
        s = sel.select(redact(text), cards, self.lang, **({"before": before} if before and _ai_first() else {}))
        strong = lex if lex and lex[0].score >= 0.8 else []
        event = {"call_id": self.s.call_id, "kind": "kb_select", "model": getattr(s, "model", "") or getattr(sel, "model", ""),
                 "ms": getattr(s, "ms", 0.0), "candidates": [c["id"] for c in cards][:40], "n_candidates": len(cards),
                 "lexical": [(h.card["id"], h.score) for h in lex[:2]], "chosen": None, "confidence": None,
                 "reason": getattr(s, "reason", ""), "tokens": getattr(sel, "last_tokens", None)}
        if s is None:
            event["outcome"], event["reason"], hits = "timeout", getattr(sel, "last_error", ""), strong
        elif s.outcome == "invalid" or (s.card_id and not any(c["id"] == s.card_id for c in cards)):
            event.update(outcome="invalid", confidence=s.confidence)
            hits = strong
        elif s.confidence < MIN_CONFIDENCE:
            event.update(outcome="low_confidence", confidence=s.confidence)
            hits = strong
        elif s.card_id is None:
            event.update(outcome="none", confidence=s.confidence)
            hits = lex if _ai_first() and lex and lex[0].score >= ROUTED else []       # the question names a product and what it says
            spare = getattr(sel, "spare", None)
            if not hits and strong and spare and spare.enabled:                          # the words match a card well: the other model decides
                other = spare._ask(redact(text), cards, before)
                if other and other.card_id == strong[0].card["id"] and other.confidence >= MIN_CONFIDENCE:
                    event["outcome"], event["chosen"], hits = "second_voice", other.card_id, strong
        else:
            event.update(outcome="selected", chosen=s.card_id, confidence=s.confidence)
            card = self.kb.by_id(s.card_id)
            if card["id"] == "fd_basics" and _FD_PAYS.search(text):       # "and what interest does that pay?": the rate, not the leaflet
                who = "senior" if _ELDER.search(f"{before} {text}") else "general"
                card = self.kb.by_id(f"fd_rate_{who}_1y") or card
            score = next((h.score for h in lex if h.card["id"] == s.card_id), 1.0)
            hits = [Hit(card, max(KB_CONFIDENT, score) if _ai_first() else score)]
        self._audit("llm_turn", event)
        return hits

    def _small_talk(self, text: str) -> Reply | None:
        """Not a banking request: a short human answer, worded by the model when it is on. None: the reviewed sentences."""
        if self._chat and not self.guard_hit and not (_UNFINISHED.search(text) and 2 <= len(text.split()) <= 6):
            got = self._chat.reply(text, self.lang, self.history, self._audit, self.s.call_id)
            if got and got[0] != "bank":
                if got[0] == "unclear":
                    self.misses += 1
                    if self.misses % 3 == 0:                 # three in a row: say what can be asked, and how to reach a person
                        self.misses -= 1
                        return None
                else:
                    self.misses = 0
                if not got[1]:                               # understood as talk, only the wording was refused
                    return self._r("how_are_you" if _HOW_ARE_YOU.search(text) else "chat_heard", "ANSWER")
                return Reply(got[1], got[1], "ANSWER" if got[0] == "talk" else "CLARIFY", self.lang, intent="small_talk")
        return self._r("how_are_you", "ANSWER") if _HOW_ARE_YOU.search(text) else None

    def _knowledge(self, text: str, asked: bool = False) -> Reply:
        hits = self._kb_hits(text)
        if not hits and not asked and (r := self._small_talk(text)):
            return r
        if not hits:
            self.misses += 1
            # an unmet need: what the caller wanted that HaanJi couldn't answer (redacted)
            self._audit("unresolved", {"call_id": self.s.call_id, "text": redact(text), "lang": self.caller_lang})
            if not asked and _UNFINISHED.search(text) and 2 <= len(text.split()) <= 6:
                self._half, self.misses = redact(text).strip(" .,!…"), self.misses - 1      # cut off by a pause: let them finish
                return self._r("go_on", "CLARIFY")
            # No approved answer, or nothing to do with the bank: say "I don't know". Never guess, and never move the
            # caller to a person they did not ask for; after three in a row, only say how to reach one.
            r = self._r("kb_unknown" if asked or _QUESTION.search(text) else "say_again" if self.misses % 3 == 1 else "not_understood", "CLARIFY")
            return r + self._r("agent_hint", "CLARIFY") if self.misses % 3 == 0 else r
        self.misses = 0
        card, L = hits[0].card, self.lang
        self._showing = [*self._showing, {"what": "card", "id": card["id"], "said": text}]
        if card["id"] == "savings_variants" and len(named := set(_VARIANT.findall(heard(text).lower()))) == 1:
            card = self.kb.by_id(f"{named.pop()}_savings") or card      # one account named: that account, not all of them
        self._specialise(specialists.for_card(card))
        if card["category"] == "savings" and re.search(r"\bcard\b", text, re.I) and re.search(
            r"online (?:purchas|shop)", text, re.I
        ):
            return self._r("kb_unknown", "CLARIFY")
        papers = not card["id"].endswith(("_documents", "_closure")) and card["category"] in ("loans", "rates", "eligibility") and re.search(r"documents?|kagaz|papers?\b|दस्तावेज|कागज|कागदपत्र|દસ્તાવેજ", text, re.I)
        if papers and not re.search(r"\b(interest|rates?|byaj|fees?|charges?|how much|kitn[aei]|eligib\w*)\b|ब्याज|दर\b|शुल्क|फीस|फ़ीस|कितन|व्याज|વ્યાજ|ફી", text, re.I):
            if own_list := self.kb.by_id(re.sub(r"_(rate|basics)$", "", card["id"]) + "_documents"):
                return self._read_card(own_list)
            self.topic = card["category"]                  # the list was asked for, not the product: say only that we don't have it
            return self._r("documents_unknown", "ANSWER") + self._r("anything_else", "ANSWER")
        if m := re.fullmatch(r"fd_rate_(?:general|senior)_(\d)y", card["id"]):
            self._fd_years = m[1]
        one = one_fact_of(card, text)                      # only the fact that was asked for, when it is a single one
        text_ = self.kb.render(one or card, L)
        r = Reply(text_, text_, "ANSWER", L, intent="kb_question", citations=[self.kb.citation(card)], card=card["id"])
        if card["category"] == "cards":
            self._card_question = redact(text)
        if one:
            self.topic = card["category"]
            return r if text_.endswith("?") else r + self._r("anything_else", "ANSWER")
        if card.get("profile_dependent"):
            r = r + self._r("profile_note", "ANSWER")
        if papers:
            r = r + self._r("documents_unknown", "ANSWER")
        if card["category"] == "cards" and re.search(
            r"visits?.*(?:left|बाकी)|was i charged|fee क्यों", text, re.I
        ):
            r = r + self._r("usage_unknown", "ANSWER")
        if card["category"] == "savings" and re.search(r"salary|वेतन", text, re.I):
            r = r + self._r("plan_help", "ANSWER")
        if not own_words_needed(card) and _GENERAL.search(text) and len(r.parts) == (1 if card.get("profile_dependent") else 0):
            first, rest = first_sentence(text_)
            if len(rest) > 60:                       # a general question: the main point, then ask before reading on
                note = say("profile_note", L) if card.get("profile_dependent") else ""
                self._more, self.awaiting, self.topic = f"{rest} {note}".strip(), "card_more", card["category"]
                ask = self._r("card_more", "ANSWER")
                return Reply(first, first, "ANSWER", L, intent="kb_question", citations=r.citations, card=card["id"]) + ask
        own = card.get("card_types_with_benefit")
        if own and self.s.tier >= Tier.VERIFIED:
            mine = self._gate("request", "get_debit_card", {}).data.get("card_type")
            if mine in own:
                r = r + self._r("your_card_has_benefit", "ANSWER", card_type=card_label(mine))
        self.topic = card["category"]
        return r + self._r("anything_else", "ANSWER")

    def _product_card(self, text: str, p: Parse) -> dict | None:
        """The approved card for a question about the bank's own rules, however much it sounds like the caller's own account.
        Only public text is read out, so no identity check is needed; anything about fraud, cards at risk or codes goes on."""
        if self.awaiting not in (None, "sms_offer", "lead", "card_more") or _several(text) or NOT_SOLD.search(text) or about_another_bank(text):
            return None
        after = {"fd_info": "deposit", "fd_maturity_amount": "deposit", "loan_info": "loan", "credit_card_info": "card"}
        recent = [i for i in self.intents if i not in ("unknown", "digits")][-3:]
        record = next((i for i in reversed(recent) if i != "kb_question"), "")      # "can I break it?" then "can I take a loan on it?"
        after = after.get(record, "")
        wanted = product_for(text, after)
        if not wanted or p.intent not in _MAY_BE_PRODUCT and (p.intent, wanted) not in _STILL_PRODUCT:
            return None
        if self.guard_hit and not (self.guard_hit.kind in ("third_party", "other_customer") and wanted in ("kids_tax", "royale_family", "nri_mandate_holder")):
            return None
        return next((c for i in wanted.split("|") if (c := self.kb.by_id(i))), None)

    def _read_card(self, card: dict, asked: str = "") -> Reply:
        self._specialise(specialists.for_card(card))
        self.topic = card["category"]
        self._showing = [*self._showing, {"what": "card", "id": card["id"], "said": asked}]
        words = self.kb.render(asked and one_fact_of(card, asked) or card, self.lang)
        return Reply(words, words, "ANSWER", self.lang, intent="kb_question", citations=[self.kb.citation(card)], card=card["id"]) + self._r("anything_else", "ANSWER")

    # ================================================================= specialists' playbooks
    def _say_card(self, *ids: str) -> Reply | None:
        """The first of these approved cards that the knowledge file has."""
        card = next((c for i in ids if (c := self.kb.by_id(i))), None)
        if not card:
            return None
        self._specialise(specialists.for_card(card))
        self.misses, self.topic = 0, card["category"]
        words = self.kb.render(one_fact_of(card, self._said) or card, self.lang)
        return Reply(words, words, "ANSWER", self.lang, intent="kb_question", citations=[self.kb.citation(card)], card=card["id"])

    def _answer_playbook(self, text: str, p: Parse) -> Reply | None:
        """The answer to a specialist's question. None when the caller moved on: the sentence is then taken as it comes."""
        self.awaiting, pb = None, self._pb
        if not pb or p.intent not in playbooks.MAY_BE_AN_ANSWER:
            return None
        facts = playbooks.read(pb["id"], text, pb["asked"][-1] if pb["asked"] else None)
        if facts:
            # "how much, and for how many years?" - "30 lakh": ask once for the part they left out, before the next question
            missing = [x for x in pb.get("open", []) if x not in facts and x not in pb["facts"]]
            if missing and not facts.get("skip") and not pb.get("again"):
                pb["again"], pb["asked"] = True, [x for x in pb["asked"] if x not in missing]
                pb["questions"] -= 1
            return self._play(facts)
        # "uska byaj kitna lagega?" instead of an answer: the product being talked about has that one fact
        shown = self._playbook_card(pb["id"], pb["said"])
        card = self.kb.by_id(shown.card) if shown and shown.card else None
        if card and (one := one_fact_of(card, text)):
            self._pb, self.misses, self.topic = None, 0, card["category"]
            words = self.kb.render(one, self.lang)
            return Reply(words, words, "ANSWER", self.lang, intent="kb_question", citations=[self.kb.citation(card)], card=card["id"])
        if self.gate_consent(text) == "no" and len(text.split()) <= 5:
            self._pb = None
            return self._r("anything_else", "ANSWER")
        if p.intent not in ("unknown", "digits", "thanks", "greeting") or self._kb_confident(text) or playbooks.start(text, p.intent):
            return None
        return self._play({"skip": True})              # not an answer we can use: say what we can, never ask it again

    def _play(self, new: dict) -> Reply:
        """One step of a playbook, the same for all: ask for the next missing fact (at most two questions), or finish."""
        pb = self._pb
        sid, facts, asked = pb["id"], {**pb["facts"], **new}, pb["asked"]
        pb["facts"], book = facts, playbooks.PLAYBOOKS[sid]
        self._specialise(sid)
        self.misses, first = 0, None
        if book.facts_first and not asked and not (sid != "business" and {"amount", "years"} <= set(facts)):
            first = self._playbook_card(sid, pb["said"])
            pb["card_said"] = first is not None
        needs = () if facts.get("skip") or self._no_questions(sid, pb["said"]) else book.needs
        for fact, question in needs:
            if fact in facts or fact in asked or (question == "fd_quote_ask" and "amount" not in facts):
                continue
            if fact in ("amount", "years") and sid in ("loans", "home_loan") and not {"amount", "years"} & (set(facts) | set(asked)):
                question, taken = "loan_ask_terms", ["amount", "years"]       # one question for both
            else:
                taken = [fact]
            if pb.get("questions", 0) >= 2:
                break
            if fact == "rate" and {"amount", "years"} <= set(facts) and self._highest_rate(sid, pb["said"]):
                q = self._at_the_highest_rate(sid, facts, pb["said"])        # the most it can cost, and then what rate they were told
                if q.move == "ANSWER":
                    self._pb = None                          # outside the bank's limits: nothing to ask
                    return q
                asked.append(fact)
                pb["questions"], pb["open"], pb["card_said"], self.awaiting = 2, [fact], False, "playbook"
                return q
            pb["questions"] = pb.get("questions", 0) + 1
            asked.extend(taken)
            pb["open"] = taken
            self.awaiting = "playbook"
            q = self._r(question, "CLARIFY", **({"amount": _amt(facts["amount"], self.lang)} if question == "fd_quote_ask" else {}))
            return first + q if first else q
        self._pb = None
        done = self._finish_playbook(sid, facts, pb["said"], spoken=pb.get("card_said", False))
        return first + done if first else done

    def _no_questions(self, sid: str, said: str) -> bool:
        """A gold loan depends on the gold, not on years and a rate; money for a business is a loan card, not an account."""
        return (sid == "loans" and bool(re.search(playbooks.LOAN_CARDS[0][0], said, re.I))) or (
            sid == "business" and self._business_loan(said))

    def _gold_sum(self, text: str) -> int | None:
        """ "Gold loan chahiye" - "2 lakh": the sum, when the caller's sentence before this one was about a gold loan."""
        if len(text.split()) > 5 or self.topic != "loans" or self.awaiting is not None:
            return None
        said = [t for role, t in self.history if role == "caller" and t != redact(self._said)]
        if not said or not re.search(playbooks.LOAN_CARDS[0][0], said[-1], re.I):
            return None
        return playbooks.read("loans", text, "amount").get("amount")

    @staticmethod
    def _business_loan(said: str) -> bool:
        return bool(_LOAN_WORD.search(said.lower()) or _NEEDS_MONEY.search(said))

    def _playbook_card(self, sid: str, said: str) -> Reply | None:
        if sid == "home_loan":
            return self._say_card("home_loan_rate")
        if sid == "business":
            return self._say_card("business_loan", "business_term_loan") if self._business_loan(said) else self._say_card("current_account")
        return next((self._say_card(*ids) for pat, ids in playbooks.LOAN_CARDS if re.search(pat, said, re.I)), None)

    def _at_the_highest_rate(self, sid: str, f: dict, said: str) -> Reply:
        (card, rate), L, months = self._highest_rate(sid, said), self.lang, round(f["years"] * 12)
        if rules := self._outside_the_limits(card, f["amount"], months):
            return self._r("loan_outside", "ANSWER") + rules
        emi = emi_estimate(f["amount"], float(rate), f["years"])
        r = self._r("emi_upto", "CLARIFY", amount=_amt(f["amount"], L), term=fd_quote.term_words(months, 0, L), rate=rate, emi=_amt(emi, L))
        r.intent, r.citations, r.card, self.topic = "kb_question", [self.kb.citation(card)], card["id"], "loans"
        self._last_sum = {"kind": "emi", "sid": sid, "facts": {"amount": f["amount"], "years": f["years"]}, "said": said, "emi": emi}
        return r

    def _outside_the_limits(self, card: dict, amount: int, months: int) -> Reply | None:
        """The card with the bank's own limits, when the loan asked for is smaller, larger or longer than they allow."""
        v = card["value"]
        if card["id"] == "home_loan_rate" and {"min", "max"} <= set(v):
            return None if float(v["min"]) * 1e5 <= amount <= float(v["max"]) * 1e5 else self._whole_card(card)
        basics = self.kb.by_id("personal_loan_basics") if card["id"] == "personal_loan_rate" else None
        if basics and {"max", "min_m", "max_m"} <= set(basics["value"]):
            v = basics["value"]
            if amount > (fd_quote.amount_in(str(v["max"])) or amount) or not int(v["min_m"]) <= months <= int(v["max_m"]):
                return self._whole_card(basics)
        return None

    def _whole_card(self, card: dict) -> Reply:
        words = self.kb.render(card, self.lang)
        return Reply(words, words, "ANSWER", self.lang, intent="kb_question", citations=[self.kb.citation(card)], card=card["id"])

    def _highest_rate(self, sid: str, said: str) -> tuple[dict, str] | None:
        """The card with the bank's highest rate for this loan, and that rate, when it states one; a gold loan depends on the gold."""
        if self._no_questions(sid, said):
            return None
        shown = self._playbook_card(sid, said)
        card = self.kb.by_id(shown.card) if shown and shown.card else None
        if not card or not isinstance(card["value"], dict):
            return None
        key = "upto" if card["id"] != "vehicle_loan" else "two_wheeler" if _TWO_WHEELS.search(said) else "used_car" if _USED.search(said) else "new_car"
        rate = str(card["value"].get(key, ""))
        return (card, rate) if re.fullmatch(r"\d+(\.\d+)?", rate) else None

    def _finish_playbook(self, sid: str, f: dict, said: str, spoken: bool) -> Reply:
        """What the specialist says once it has asked: a calculation by code, or an approved card. Never an approval."""
        L, more = self.lang, self._r("anything_else", "ANSWER")
        if sid in ("savings", "business"):
            savings = sid == "savings"
            cid = "savings_variants" if savings else "current_account"
            card, keep = self.kb.by_id(cid), f.get("keep")
            fit = playbooks.fits(card, playbooks.SAVINGS if savings else playbooks.CURRENT, keep) if card and keep else None
            if fit:
                r = self._r("account_fit" if savings else "business_fit", "ANSWER", name=word("account_" + fit[0], L), need=_amt(fit[1], L))
                r.intent, r.citations, r.card, self.topic = "kb_question", [self.kb.citation(card)], cid, card["category"]
            elif savings:
                r = self._say_card("savings_zero_balance" if keep is not None else cid, cid)
            elif keep is not None and card and isinstance(card["value"], dict) and card["value"].get("qr"):
                r = self._r("business_zero", "ANSWER", qr=_amt(playbooks.rupees(card["value"]["qr"]), L))
                r.intent, r.citations, r.card = "kb_question", [self.kb.citation(card)], cid
            else:
                r = None if spoken else self._playbook_card(sid, said)
            if savings and r:
                self.awaiting, self.offered_human = "offer_human", True
                return self._without_tail(r) + self._r("offer_open", "ANSWER")
            return r + more if r else more
        if sid == "deposits":
            r = self._fd_estimate(f["amount"], f["term"], f.get("senior", False)) if f.get("amount") and f.get("term") else None
            return r or self._knowledge("senior citizen fd rate" if f.get("senior") else "fd rate", asked=True)
        if sid in ("home_loan", "loans"):
            if {"amount", "years", "rate"} <= set(f):
                emi, whole = emi_estimate(f["amount"], f["rate"], f["years"]), float(f["years"]).is_integer()
                r = self._r("emi_quote" if whole else "emi_quote_term", "ANSWER", amount=_amt(f["amount"], L), rate=f"{f['rate']:g}", emi=_amt(emi, L),
                            **({"years": f"{f['years']:g}"} if whole else {"term": fd_quote.term_words(round(f["years"] * 12), 0, L)}))
                r.intent, self.topic = "kb_question", "loans"
                self._last_sum = {"kind": "emi", "sid": sid, "facts": {k: f[k] for k in ("amount", "years", "rate")}, "said": said, "emi": emi}
                self._note("emi", {k: f[k] for k in ("amount", "years", "rate")})
                return r + more
            # no rate known: the approved range, never a guess at an instalment
            r = None if spoken else self._playbook_card(sid, said)
            if playbooks.BY_WEIGHT.search(said):
                note = self._r("gold_by_weight", "ANSWER")
            else:
                note = self._r("emi_needs_rate", "ANSWER") if "amount" in f and not self._no_questions(sid, said) else None
            r = r + note if r and note else r or note
            return r + more if r else more
        if sid == "credit_card":
            r = None if f.get("promise") else self._say_card("credit_card_fees", "credit_card_apply")
            no_promise = self._r("credit_no_promise", "ANSWER")
            return (r + no_promise if r else no_promise) + more
        if sid == "insurance":
            if f.get("cover") == "health":               # this card already says what to check first
                return (self._say_card("health_insurance") or more) + more
            r = self._say_card("life_insurance", "health_insurance")
            return r + self._r("insurance_check", "ANSWER") + more if r else more
        if sid == "investments":
            r = self._say_card("three_in_one") if f.get("route") == "shares" else self._say_card("mutual_funds")
            return r + more if r else more
        return more

    def _scam_pause(self, text: str, filled: bool = False) -> Reply:
        """AnyDesk, a shared screen, secrecy, someone coaching the caller: every change stops, only a card block stays."""
        self._gate("hold")
        self.pending = self.token = self.clarify = self.queued = self.queued_offer = self._pb = self._next_card = None
        self._specialise("safety")
        self._audit("security_event", {"call_id": self.s.call_id, "type": "possible_scam"})
        if not filled and _A_LINK.search(text) and not _FILLED_IN.search(text):
            self.awaiting = None                          # only received so far: the advice they asked for, no transfer
            return self._r("scam_link", "ANSWER")
        self.awaiting = "offer_block"
        return self._r("scam_pause", "CLARIFY")

    def _offer_channel(self, r: Reply) -> Reply:
        """The caller's payment fails and that use is switched off: offer to switch it on. Off by choice may be on purpose."""
        channel = self._wants_channel
        if not channel or r.end_call or self.awaiting is not None or r.move != "ANSWER":
            return r
        card = self._gate("request", "get_debit_card", {}).data or {}
        if card.get(channel) not in (False, "OFF", "off", "N", "disabled") or card.get("status") != "ACTIVE":
            self._wants_channel = None
            return r
        self.awaiting = "channel_off"
        tail = say("anything_else", self.lang)
        if r.text.rstrip().endswith(tail) and r.speak.rstrip().endswith(tail):
            r.text, r.speak = r.text.rstrip()[:-len(tail)].rstrip(), r.speak.rstrip()[:-len(tail)].rstrip()
        return r + self._r("channel_offer", "CLARIFY")

    def _approved_words(self) -> str:
        return " ".join(str(v) for c in self.kb.cards for v in (c["id"].replace("_", " "), c.get("aliases"), c["say"].get("en"), c["say"].get("hinglish"))).lower()

    def _deposit_rates(self) -> set[float]:
        """Every figure on the approved deposit cards: a rate named by the caller that is not among them is not one of ours."""
        return {float(n) for c in self.kb.cards if c["id"].startswith(("fd_", "rd_", "nri_", "fcnr_", "other_deposits"))
                for n in re.findall(r"\d+\.\d+", str(c["value"]))}

    def _calculate(self, text: str) -> Reply | None:
        """The sums that are not one new deposit: monthly saving, interest on a savings balance, and what to put in for a goal."""
        L, term = self.lang, fd_quote.term_in(text)
        if monthly := fd_quote.monthly_sum(text):
            months, card = max(1, term[0] + round(term[1] / 30)), self.kb.by_id("rd_rate")
            rate = playbooks.rate_in(text)
            kw = {"amount": _amt(monthly, L), "term": fd_quote.term_words(months, 0, L)}
            r = self._r("rd_quote", "ANSWER", **kw, rate=f"{rate:g}", total=_amt(rd_estimate(monthly, rate, months), L)) if rate else \
                self._r("rd_total", "ANSWER", **kw, total=_amt(monthly * months, L))
        elif fd_quote.savings_asked(text):
            card, slabs = self.kb.by_id("savings_interest_rate"), None
            v = card["value"] if card and isinstance(card["value"], dict) else {}
            if {"r1", "r5", "up1", "up5"} <= set(v):
                slabs = [(float(v[f"up{n}"]) * (1e5 if n < 4 else 1e7), v[f"r{n}"]) for n in range(1, 6)]
            term = term or (12, 0)
            got = savings_interest(fd_quote.amount_in(text), slabs, term[0] / 12 + term[1] / 365) if slabs else None
            if got is None:
                return None
            r = self._r("savings_quote", "ANSWER", amount=_amt(fd_quote.amount_in(text), L), term=fd_quote.term_words(*term, L), interest=_amt(got, L))
        elif fd_quote.goal_asked(text):
            goal, found = fd_quote.amount_in(text), fd_quote.rate_for(self.kb, *term, fd_quote.senior_in(text))
            if not found or goal >= fd_quote.limit(self.kb):
                return None
            rate, card = found
            need = int(goal * goal / fd_quote.grown(goal, rate, *term)) + 1        # growth does not depend on the amount
            r = self._r("fd_goal", "ANSWER", total=_amt(goal, L), term=fd_quote.term_words(*term, L), amount=_amt(need, L), rate=str(rate))
        else:
            return None
        r.intent = "kb_question"
        if card:
            r.citations, r.card, self.topic = [self.kb.citation(card)], card["id"], "deposits"
        self.misses = 0
        if monthly:
            self._asked_sum = {"kind": "rd", "amount": monthly, "years": months / 12, "rate": rate}
        return r + self._r("anything_else", "ANSWER")

    def _sum_wanted(self, text: str) -> dict | None:
        """The sums of `sums.py`: asked in one sentence, or the one just given with another figure."""
        if self.guard_hit or self.awaiting not in (None, "playbook"):
            return None
        f, last = sums.read(text), self._last_sum
        if not f and last and last["kind"] == "emi" and "rate" in last["facts"] and _SUMS & set(self._last_keys):
            f = sums.two_terms_again(text, last["facts"]["amount"], last["facts"]["rate"])
        if not f and self._asked_sum and _MORE_SUMS & set(self._last_keys):
            f = sums.changed(self._asked_sum, text)
        return f

    def _work_out(self, text: str) -> Reply | None:
        f = self._sum_wanted(text)
        got = self._sum_reply(f) if f else None
        if not got:
            return None
        r, card = got
        self._pb = self.awaiting = None
        self._asked_sum, self.misses, r.intent = f, 0, "kb_question"
        self.topic = "deposits" if f["kind"] in ("rd", "simple") else "savings" if f["kind"] == "shortfall" else "loans"
        if card:
            r.citations, r.card = [self.kb.citation(card)], card["id"]
            self._specialise(specialists.for_card(card))
        return r if r.move == "CLARIFY" else r + self._r("anything_else", "ANSWER")

    def _sum_reply(self, f: dict) -> tuple[Reply, dict | None] | None:
        """The sentence for one of these sums, and the approved card a bank percentage came from. None when no card has it."""
        L, kind = self.lang, f["kind"]

        def figures(card_id: str, *keys: str) -> tuple[dict, dict] | None:
            card = self.kb.by_id(card_id)
            v = card["value"] if card and isinstance(card["value"], dict) else {}
            return (card, v) if set(keys) <= set(v) else None

        def length(years: float) -> str:
            return fd_quote.term_words(round(years * 12), 0, L)
        if kind == "how_much":
            if not (f.get("rate") and f.get("years")):
                return self._r("loan_for_emi_ask", "CLARIFY", emi=_amt(f["emi"], L)), None
            loan = sums.loan_for(f["emi"], f["rate"], f["years"])
            return self._r("loan_for_emi", "ANSWER", emi=_amt(f["emi"], L), term=length(f["years"]), rate=f"{f['rate']:g}", amount=_amt(loan, L)), None
        if kind == "how_long":
            months = sums.months_for(f["amount"], f["emi"], f["rate"])
            if months is None or months > 360:
                return self._r("emi_too_small", "ANSWER", emi=_amt(f["emi"], L), amount=_amt(f["amount"], L), rate=f"{f['rate']:g}"), None
            return self._r("emi_months", "ANSWER", emi=_amt(f["emi"], L), amount=_amt(f["amount"], L), rate=f"{f['rate']:g}", term=length(months / 12)), None
        if kind == "two_terms":
            r = None
            for n, years in enumerate(f["terms"]):
                if not 1 <= years <= 30:
                    return None
                emi = emi_estimate(f["amount"], f["rate"], years)
                part = {"term": length(years), "emi": _amt(emi, L), "interest": _amt(emi * years * 12 - f["amount"], L)}
                one = self._r("emi_first", "ANSWER", amount=_amt(f["amount"], L), rate=f"{f['rate']:g}", **part) if n == 0 else self._r("emi_second", "ANSWER", **part)
                r = r + one if r else one
            return r, None
        if kind == "rd":
            months, kw = max(1, round(f["years"] * 12)), {"amount": _amt(f["amount"], L)}
            rate = f.get("rate")
            r = self._r("rd_quote", "ANSWER", **kw, term=length(f["years"]), rate=f"{rate:g}", total=_amt(rd_estimate(f["amount"], rate, months), L)) if rate else \
                self._r("rd_total", "ANSWER", **kw, term=length(f["years"]), total=_amt(f["amount"] * months, L))
            return r, self.kb.by_id("rd_rate")
        if kind == "simple":
            interest = sums.simple_interest(f["amount"], f["rate"], f["years"])
            return self._r("simple_interest", "ANSWER", amount=_amt(f["amount"], L), rate=f"{f['rate']:g}", term=length(f["years"]), interest=_amt(interest, L),
                           total=_amt(f["amount"] + interest, L)), None
        if kind == "gold" and (got := figures("gold_loan_amount", "ltv")):
            card, v = got
            if not f.get("price"):
                return self._r("gold_price_ask", "CLARIFY", pct=str(v["ltv"])), card
            most = sums.gold_loan(f["grams"], f["price"], v["ltv"])
            return self._r("gold_estimate", "ANSWER", grams=f"{f['grams']:g}", price=_amt(f["price"], L), pct=str(v["ltv"]), amount=_amt(most, L)), card
        if kind == "fee":
            home = bool(re.search(r"\b(home|house|housing|ghar)\b|होम|घर|गृह|હોમ|ઘર", self._said, re.I))
            other = re.search(r"\b(car|bike|gaadi|gadi|vehicle|gold|business|education)\b|कार|गाड़ी|गोल्ड|सोन|કાર|ગોલ્ડ|સોન", self._said, re.I)
            if other or not (got := figures("home_loan_rate" if home else "personal_loan_rate", "fee")):
                return None
            card, v = got
            fee = sums.processing_fee(f["amount"], v["fee"], playbooks.rupees(v.get("min_fee", "")) or 0)
            return self._r("fee_upto", "ANSWER", loan=word("loan_home" if home else "loan_personal", L), amount=_amt(f["amount"], L), pct=str(v["fee"]), fee=_amt(fee, L)), card
        if kind == "shortfall" and (got := figures("balance_shortfall_charge", "pct", "rcap", "vcap")):
            (card, v), own = got, figures(f"{f['account']}_savings", "amb")
            needed = playbooks.rupees(own[1]["amb"]) if own else None
            if not needed:
                return None
            most = playbooks.rupees(v["rcap" if f["account"] == "royale" else "vcap"])
            charge = sums.shortfall_charge(f["kept"], needed, v["pct"], most)
            name = word("account_" + f["account"], L)
            if not charge:
                return self._r("shortfall_none", "ANSWER", name=name, needed=_amt(needed, L)), card
            return self._r("shortfall_charge", "ANSWER", name=name, needed=_amt(needed, L), short=_amt(needed - f["kept"], L), charge=_amt(charge, L)), card
        return None

    def _part_of_the_sum(self, text: str) -> Reply | None:
        """ "Usme byaj kitna hai?", "total kitna dena padega?" right after a sum."""
        if self._last_sum and self._last_sum["kind"] == "fd" and _SUMS & set(self._last_keys) and len(text.split()) <= 12 and not re.search(r"\d", text) and (
                fd_quote.senior_in(text) or _ELDER.search(text)) and not fd_quote.term_in(text):
            f = self._last_sum["facts"]              # "and for my mother, she is a senior citizen?": the same sum at the senior rate
            return self._fd_estimate(f["amount"], (round(f["years"] * 12), f["days"]), True)
        if self._last_sum and any(re.search(p, text, re.I) for kind, p in _OTHER_PRODUCT.items() if kind != self._last_sum["kind"]):
            return None                              # "aur savings account ka byaj?" after an FD sum is about savings
        if not self._last_sum or not _SUMS & set(self._last_keys) or not _PART.search(text) or re.search(r"\d", text) or len(text.split()) > 9:
            return None
        last, L = self._last_sum, self.lang
        if last["kind"] == "fd":
            return self._r("fd_interest_part", "ANSWER", interest=_amt(last["interest"], L))
        total = last["emi"] * round(last["facts"]["years"] * 12)
        return self._r("emi_total", "ANSWER", total=_amt(total, L), interest=_amt(total - last["facts"]["amount"], L))

    def _fd_estimate(self, amount: int, term: tuple[int, int], senior: bool) -> Reply | None:
        """A new deposit's estimated value for any (months, days), from the approved rates. None when they do not cover it."""
        (months, days), L = term, self.lang
        found = None if amount >= fd_quote.limit(self.kb) else fd_quote.rate_for(self.kb, months, days, senior)
        if not found:
            return None
        rate, card = found
        self._specialise(specialists.for_card(card))
        total = fd_quote.grown(amount, rate, months, days)
        key, length = fd_quote.sentence(months, days, L)
        r = self._r(key, "ANSWER", amount=_amt(amount, L), rate=str(rate), **length, total=_amt(total, L))
        self._last_sum = {"kind": "fd", "facts": {"amount": amount, "years": months / 12, "days": days, "senior": senior}, "interest": total - amount}
        r.intent, r.citations, r.card = "kb_question", [self.kb.citation(card)], card["id"]
        self.misses, self.topic, self._quote = 0, card["category"], None
        self._note("fd_quote", {"amount": amount, "years": months / 12, "days": days, "senior": senior})
        return r + self._r("anything_else", "ANSWER")

    # ================================================================= transfer & close
    @property
    def specialist_name(self) -> str | None:
        return specialists.SPECIALISTS[self.specialist].name if self.specialist else None

    def _to_person(self, reason: str) -> Reply:
        """The caller wants a person. With nobody to ring, say so, leave the case for the team and stay on the line."""
        if self.can_connect:
            return self._transfer(reason)
        self._audit("handoff", self._handoff_packet(reason, None))
        self.awaiting, self.clarify = None, None
        return self._r("no_person_now", "ANSWER")

    def _transfer(self, reason: str, dept: str | None = None) -> Reply:
        packet = self._handoff_packet(reason, dept)
        self._audit("handoff", packet)
        r = self._r("chat_transfer" if self.chat else "transfer", "TRANSFER", end=True, dept=DEPARTMENTS[packet["department"]][self.lang])
        r.handoff = packet
        self._close("transferred")
        return r

    def _handoff_packet(self, reason: str, dept: str | None) -> dict:
        dept = dept or next((INTENT_DEPT[i] for i in reversed(self.intents) if i in INTENT_DEPT), "GRIEVANCE")
        return {
            "call_id": self.s.call_id,
            "department": dept,
            "reason": reason,
            "specialist": self.specialist_name,
            "language": LANGS[self.caller_lang].name,
            "reply_language": self.lang,
            "verified": self.s.tier >= Tier.VERIFIED,
            "auth_tier": int(self.s.tier),
            "customer_first_name": self._name,
            "intents": [i for i in self.intents if i not in ("unknown", "digits")],
            "actions_done": self.actions,
            "frustration": round(self.frustration, 2),
            "summary": self._summary(reason),
            "caller_said": [t for role, t in self.history if role == "caller"][-3:],
        }

    def _summary(self, reason: str) -> str:
        """One line for the human agent: who, what was asked, what was done, why the transfer."""
        who = (f"{self._name}, verified (tier {int(self.s.tier)})" if self.s.tier >= Tier.VERIFIED
               else "caller not verified")
        asked = ", ".join(dict.fromkeys(i.replace("_", " ") for i in self.intents
                                        if i not in ("unknown", "digits", "thanks", "greeting", "human")))
        done = "; ".join(f'{a["action"].replace("_", " ")} done (ref {a["ref_id"]})' for a in self.actions)
        parts = [who, f"asked about: {asked}" if asked else "", done,
                 f"specialist: {self.specialist_name}" if self.specialist else "", f"transfer: {reason}"]
        return ". ".join(p for p in parts if p) + "."

    def _on_rating(self, said: str) -> Reply:
        score = rating_from(said)
        if score is None and self._csat_tries == 0:
            self._csat_tries = 1
            return self._r("csat_again", "ANSWER")
        if score is not None:   # only the number is kept, never the words around it
            self._audit("csat", {"call_id": self.s.call_id, "score": score})
        r = (self._r("csat_thanks", "ANSWER") if score is not None else self._r("goodbye", "CLOSE", end=True))
        if score is not None:
            r = r + self._r("goodbye", "CLOSE", end=True)
        self._close("resolved")
        return r

    def _close(self, outcome: str) -> None:
        self.ended, self.outcome, self.awaiting = True, outcome, None
        self._audit("call_closed", {"call_id": self.s.call_id, "outcome": outcome, "actions": len(self.actions),
                                    "turns": len(self.history)})

    # ================================================================= utilities
    def gate_consent(self, text: str) -> str:
        from haanji.gate.consent import classify
        return classify(text).value

    def _gate(self, method: str, *args):
        d = getattr(self.gate, method)(self.s, *args)
        self._turn_gate.append({"call": method, "kind": d.kind, "tool": d.tool, "reason": d.reason,
                                "facts": {k: d.data[k] for k in ("field", "ref_id", "current_tier") if d.data.get(k) is not None}})
        return d

    def _args_for(self, intent: str, slots: dict) -> dict:
        if intent == "balance":
            return {"account_last4": slots.get("last4")}
        if intent == "transactions":
            n = _HOW_MANY.search(self._said)
            self._tx_count = (int(n[1]) if n[1].isdigit() else _NUMBERS.get(n[1].lower())) if n else None
            self._tx_payee = slots.get("payee")   # the records hold no sender names: said, never checked
            return {"account_last4": slots.get("last4"), **{k: slots[k] for k in TX_FILTERS if slots.get(k) is not None}}
        if intent == "relationship_summary":
            return {"days": slots["days"]} if slots.get("days") else {}
        if intent in ("block_card", "unblock_card"):
            a = {"card": slots.get("card"), "last4": slots.get("last4")}
            if intent == "unblock_card" and _REACTIVATION_QUESTION.search(self._said):
                a["inquiry"] = True
            if intent == "block_card":
                a["mode"] = slots.get("mode")
            return a
        if intent == "card_channel":
            args = {"channel": slots.get("channel"), "enabled": slots.get("enabled")}
            text = self._said.lower()
            channels = (r"online|e-?com|internet|ऑनला[इई]न", r"\bpos\b|swipe", r"\batm\b|एटीएम")
            if _RESTRICTED_CHANNEL.search(text) or sum(
                bool(re.search(pattern, text)) for pattern in channels
            ) > 1:
                args["restricted_scope"] = True
            return args
        if intent in ("fd_info", "fd_maturity_amount"):
            self._fd_asked = slots.get("last4")   # FDs carry no number on record: any number asked is not one we hold
        return {}

    def _owns_account(self, last4: str) -> bool:
        d = self._gate("request", "get_relationship_summary", {})
        return d.kind == "ALLOW" and any(a["last4"] == last4 for a in d.data.get("savings_accounts", []))

    def _own_accounts(self) -> list[str]:
        d = self._gate("request", "get_relationship_summary", {})
        return [a["last4"] for a in d.data.get("savings_accounts", [])] if d.kind == "ALLOW" else []

    def _first_name(self) -> str | None:
        d = self._gate("request", "get_relationship_summary", {})
        return d.data.get("first_name") if d.kind == "ALLOW" else None

    def _r(self, key: str, move: str, end: bool = False, intent: str | None = None, **kw) -> Reply:
        disp = {k: (v("display") if callable(v) else v) for k, v in kw.items()}
        spk = {k: (v("speak") if callable(v) else v) for k, v in kw.items()}
        part = Part(key, move, T[key][self.lang], disp, spk)
        return Reply(say(key, self.lang, **disp), say(key, self.lang, **spk), move, self.lang, intent, end, parts=[part])

    def _phrase(self, r: Reply) -> Reply:
        """Natural wording for low-risk replies. The reply must be exactly the parts we know (no KB text mixed in), and the
        rewrite must pass the output guard; otherwise the template is spoken."""
        if not (self.guard_hit or r.end_call or r.handoff):
            written = writer.shared().write(r.text, r.speak, r.parts, r.card, r.move, r.lang, self.history, self._audit, self.s.call_id)
            if written:
                r.text, r.speak = written
                return r
        ph = self._phraser
        if not ph or not ph.enabled or self.guard_hit or r.end_call or r.handoff or not ph.eligible(r.parts, r.lang):
            return r
        if (" ".join(p.render(False) for p in r.parts), " ".join(p.render(True) for p in r.parts)) != (r.text, r.speak):
            return r                                       # part of this reply did not come from a template
        out = ph.rephrase(r.parts, r.lang, [t for role, t in self.history if role == "caller"], self._audit, self.s.call_id)
        if out is not None:
            r.text, r.speak = out.text, out.speak
        return r

    def _translates(self) -> bool:
        return bool(self._translator) and self.caller_lang in SPOKEN_BY_TRANSLATION

    def _in_callers_language(self, r: Reply) -> Reply:
        """The approved reply, worded in the caller's language when a trusted translation exists."""
        if not self._translates() or r.lang == self.caller_lang:
            return r
        out = self._translator.translate(r.text, r.lang, self.caller_lang)
        if not out:
            self._audit("voice_metric", {"call_id": self.s.call_id, "name": "translation_skipped", "value": 1})
            return r
        r.translated_from, r.text, r.speak, r.lang = r.lang, out, out, self.caller_lang
        return r

    def _finish(self, r: Reply) -> Reply:
        # An answer ends when it is answered. "Anything else?" is still remembered as asked, so "no, that's all" closes the
        # call, and it is said when it is the whole reply. A caller who goes quiet is asked by `are_you_there`.
        if self.turn_intent not in ("say_in", "language_request") and not (self._shown and not self._showing and _ONLY_YES.fullmatch(self._said)):
            self._shown, self._shown_parts = self._showing, [] if self._showing else [x for x in r.parts if x.key != "anything_else"]
        self._showing, self._early = [], None
        before = r.text
        if self.awaiting is None and r.move != "TRANSFER" and before.strip() != say("anything_else", self.lang):
            r = self._without_tail(r)
        dropped = r.text != before
        r = self._in_callers_language(self._phrase(r))
        r.gate = self._turn_gate
        self._log_reply(r)
        if dropped:
            self._last_keys = [*self._last_keys, "anything_else"]
        return r

    def _log_reply(self, r: Reply) -> None:
        self._last_move = r.move
        keys = [p.key for p in r.parts]
        if any(k in ("ask_verify", "otp_sent") for k in keys) and not any(
                k in ("verify_why", "verify_again", "otp_wait") for k in keys) and self._wait_tries < 3:
            if not any(k in self._last_keys for k in ("ask_verify", "otp_sent", "verify_again", "verify_why", "otp_wait")):
                self._wait_tries = 0               # a fresh question: count non-answers from zero
        if self.awaiting not in ("auth", "otp"):
            self._wait_tries = 0
        if set(keys) and set(keys) <= _NOT_CAUGHT:
            keys = keys + [k for k in self._last_keys if k in _SUMS | _MORE_SUMS]
        self._last_keys = keys
        self._shapes = [*self._shapes, f"HaanJi: {checker.shape(r)}"][-4:]
        self.history.append(("agent", r.text))
        self.last_spoken = r.speak            # what the caller's speaker played (digits as words): echo check
        self._audit("turn", {"call_id": self.s.call_id, "role": "agent", "text": r.text, "move": r.move,
                             "lang": r.lang, "citations": r.citations,
                             **({"translated_from": r.translated_from} if r.translated_from else {})})


_RATINGS = {"1": 1, "one": 1, "ek": 1, "एक": 1, "2": 2, "two": 2, "do": 2, "दो": 2, "3": 3, "three": 3, "teen": 3,
            "तीन": 3, "4": 4, "four": 4, "char": 4, "chaar": 4, "चार": 4, "5": 5, "five": 5, "paanch": 5, "panch": 5,
            "पाँच": 5, "पांच": 5}


# words that may stand around a rating: "main paanch deta hoon", "I would give it four stars"
_RATING_TALK = set("""i i'd i'll would will give it you a an the rate rating stars star out of number is my its it's say good very great excellent nice bad
    okay ok yes haan ha ji main mai mein me deta deti dungi dunga doongi doonga hoon hu hun hai se bahut accha achha acha theek thik thank thanks shukriya
    aap aapko tumhe ko button points point marks haanji
    मैं हाँ हां जी है हूँ हूं देता देती दूँगा दूंगा दूँगी दूंगी बहुत अच्छा ठीक नंबर स्टार रेटिंग में से आपको शुक्रिया धन्यवाद मी देतो देते आहे હું આપું છું સ્ટાર""".split())


def rating_from(text: str) -> int | None:
    """A 1 to 5 score from 'four', 'paanch', '5 stars' or a keypad digit; None when there isn't exactly one, or when the
    number belongs to another sentence ("my last five transactions", "paanch minute ruko")."""
    words = [w for w in (w.strip(".,!?।\"'") for w in text.lower().split()) if w]   # split on spaces: \w breaks Devanagari vowel signs
    if any(w not in _RATINGS and w not in _RATING_TALK for w in words):
        return None
    found = {_RATINGS[w] for w in words if w in _RATINGS}
    return found.pop() if len(found) == 1 else None


def _refers_back(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in ("usse", "isse", "uska", "iska", " it", "that", "उससे", "इससे"))

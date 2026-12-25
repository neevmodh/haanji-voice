"""Concept-level understanding: the second stage after the precise rules.

Callers rarely say the textbook phrase. "Someone stole my wallet with my card in it" is a
block request, and "money got cut and I didn't do it" is a fraud report, though neither
contains "block" or "fraud". This stage finds small concepts (CARD, LOSS, DEDUCTED, NOT_ME…)
in any of the supported languages, tolerates speech-to-text misspellings ("ballance",
"blok"), and maps concept combinations to intents. It runs only when no precise rule
matched, and like every understanding stage it only proposes: the Policy Gate decides.
"""
from __future__ import annotations

import re

_B = r"\wऀ-෿"

# Each concept: words (Roman script, fuzzy-matched) and patterns (any script, exact).
CONCEPTS: dict[str, tuple[list[str], list[str]]] = {
    "CARD": (["card", "kard", "debit", "credit", "rupay"], [r"कार्ड", r"કાર્ડ"]),
    "BLOCK": (["block", "blok", "blocked", "freeze", "band", "bandh", "deactivate"], [r"ब्लॉक", r"બ્લ[ૉો]?ક"]),
    "WALLET": (["wallet", "purse", "bag", "batua"], [r"पर्स", r"बटुआ", r"पाकीट", r"પાકીટ", r"પર્સ"]),
    "LOSS": (["lost", "lose", "stole", "stolen", "steal", "chura", "churaya", "chori", "gum", "missing",
              "misplaced", "gayab", "kho", "khoya", "snatched"],
             [r"can'?t find", r"not able to find", r"nahi mil (raha|rahi)", r"चोरी", r"चुरा", r"खो", r"गुम",
              r"गायब", r"हरव", r"चोरीला", r"ખોવા", r"ચોરા", r"ચોરી"]),
    "MONEY": (["money", "paise", "paisa", "pese", "pesa", "paisay", "rupees", "rupaye", "amount", "funds"],
              [r"पैसे", r"पैसा", r"रुपये", r"पैसे", r"પૈસા"]),
    "DEDUCTED": (["deducted", "debited", "cut", "kat", "kata", "kaat", "nikal", "nikaal", "nikle", "nikla", "gaye",
                  "charge", "charged", "withdrawn", "transferred", "took", "taken", "stole", "withdrew"],
                 [r"कट", r"निकल", r"कापले", r"कापून", r"કપા", r"કાપ", r"ઉપડ"]),
    "NOT_ME": (["recognise", "recognize", "unknown"],
               [r"(didn'?t|did not|never) (do|did|make|made|authori[sz]e|authori[sz]ed)", r"not authori[sz]ed by me",
                r"without (my )?(permission|consent|knowledge)", r"not (done|made) by me", r"don'?t recogni[sz]e", r"nahi kiya",
                r"nahin kiya", r"kuch nahi kiya", r"नहीं किया", r"केले नाही", r"केलं नाही", r"કર્યું નથી", r"નથી કર્યું",
                r"wasn'?t me"]),
    "PERSON": (["someone", "person", "human", "agent", "sahab", "sahib", "officer", "executive", "adhikari",
                "insaan", "staff", "representative"],
               [r"customer (service|care|support)", r"अधिकारी", r"व्यक्ति", r"इंसान", r"माणस", r"व्यक्ती",
                r"વ્યક્તિ", r"માણસ", r"અધિકારી"]),
    "SPEAK": (["speak", "talk", "baat", "connect", "transfer"], [r"बात", r"बोलायचे", r"બોલવું", r"વાત"]),
    "LOAN": (["loan", "emi", "emy", "kisht", "kist", "installment", "instalment"],
             [r"लोन", r"किस्त", r"ईएमआई", r"कर्ज", r"हप्ता", r"લોન", r"હપ્તો"]),
    "DUE": (["due", "dew", "pay", "payment", "bill", "minimum", "deadline"],
            [r"kab tak", r"भरनी", r"भरना", r"देय", r"ભરવા"]),
    "CREDIT": (["credit"], [r"क्रेडिट", r"ક્રેડિટ"]),
    "HISTORY": (["transactions", "transaction", "payments", "history", "statement", "recent", "spent", "kata",
                 "kya kya"],
                [r"where did my money go", r"लेनदेन", r"व्यवहार", r"વ્યવહાર", r"last mein"]),
    "FD": (["fd", "deposit"], [r"fixed deposit", r"एफडी", r"मुदत ठेव", r"એફડી"]),
    "MATURE": (["mature", "maturing", "maturity", "poori", "puri", "khatam"], [r"पूरी", r"मैच्योर", r"पूर्ण", r"પાક"]),
    "HOW_MUCH": (["kitna", "kitne", "kitni", "kitnay"], [r"how much", r"कितन", r"किती", r"કેટલ"]),
    "ACCOUNT": (["account", "khata", "khate", "khaate", "savings"], [r"खात", r"ખાત"]),
    "BALANCE": (["balance", "ballance", "balanse", "baalance"], [r"बैलेंस", r"शिल्लक", r"बॅलन्स", r"બેલેન્સ"]),
    "REAL": (["robot", "bot"], [r"\b(machine|computer)s?\b(?!ry)", r"real person", r"insaan ho", r"human being", r"इंसान हो"]),
    "YOU": (["you", "aap", "tum"], [r"talking to", r"आप", r"तुम्ही"]),
}

# (intent, concepts that must all be present), most specific first
COMBOS: list[tuple[str, tuple[str, ...]]] = [
    ("fraud_report", ("DEDUCTED", "NOT_ME")),
    ("fraud_report", ("MONEY", "NOT_ME")),
    ("block_card", ("CARD", "LOSS")),
    ("block_card", ("WALLET", "LOSS")),
    ("block_card", ("CARD", "BLOCK")),
    ("human", ("PERSON", "SPEAK")),
    ("credit_card_info", ("CREDIT", "CARD", "DUE")),
    ("loan_info", ("LOAN",)),
    ("fd_info", ("FD", "MATURE")),
    ("who_are_you", ("REAL", "YOU")),
    ("who_are_you", ("REAL",)),
    ("transactions", ("HISTORY",)),
    ("balance", ("BALANCE",)),
    ("balance", ("MONEY", "HOW_MUCH")),
    ("balance", ("MONEY", "ACCOUNT")),
]


def _lev(a: str, b: str, cap: int) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _fuzzy_hit(token: str, word: str) -> bool:
    if token == word:
        return True
    if len(word) < 5 or len(token) < 4 or " " in word:   # short words must match exactly
        return False
    if token in ("gaya", "gaye", "gayi"):                # "went": not a misheard "gayab" (missing), so "card aa gaya" is no loss
        return False
    if token[0] != word[0] and {token[0], word[0]} not in ({"c", "k"}, {"b", "v"}, {"p", "f"}):
        return False                                     # "story" is not a misheard "history"
    return _lev(token, word, 2) <= (1 if len(word) < 7 else 2)


# Product names that contain concept words but are questions about a product, not the caller's
# own money: "zero balance account", "minimum balance", "credit card benefits".
_PRODUCT_PHRASES = re.compile(r"(zero|minimum|min|no minimum|न्यूनतम|मिनिमम|शून्य|\S*ीरो|झिरो|ઝીરો|મિનિમમ|ન્યૂનતમ|किमान)\s*(bal\w*|बैलेंस|बॅलन्स|શિલ્લક|બેલેન્સ|शिल्लक)")


def concepts_in(text: str) -> set[str]:
    t = _PRODUCT_PHRASES.sub(" ", text.lower())
    tokens = re.findall(r"[a-z]+", t)
    found = set()
    for name, (words, patterns) in CONCEPTS.items():
        if any(re.search(p, t) for p in patterns):
            found.add(name)
            continue
        for w in words:
            if " " in w:
                if re.search(rf"(?<![{_B}]){re.escape(w)}(?![{_B}])", t):
                    found.add(name)
                    break
            elif any(_fuzzy_hit(tok, w) for tok in tokens):
                found.add(name)
                break
    return found


def infer(text: str) -> tuple[str, set[str]] | None:
    found = concepts_in(text)
    if re.search(r"\b(agent|insaan|human|person)\b (se )?(nahi|nahin|mat)\b", text.lower()):
        found.discard("PERSON")                          # "not an agent, I want to talk to you"
    for intent, need in COMBOS:
        if all(c in found for c in need):
            return intent, found
    return None

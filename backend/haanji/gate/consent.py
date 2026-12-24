"""Deterministic yes/no detection for confirmations.

A sensitive action runs only when the caller's own words are an unambiguous "yes".
The language model never decides this: the gate reads the raw transcript itself.
"""
from __future__ import annotations

import re
from enum import Enum


class Answer(str, Enum):
    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"


# Pure affirmations: "haan nahi" (affirmation + negation) stays unclear.
# Each language lists the plain words a caller uses to say yes or no on a phone call.
_YES = [
    # English / Hinglish (Roman)
    r"yes", r"yeah", r"yep", r"sure", r"ok(ay)?", r"confirm(ed)?",
    r"haa+n?", r"ha+", r"haanji", r"han ji", r"ji haa*n", r"bilkul", r"theek hai", r"thik hai",
    r"zaroor", r"sahi hai", r"absolutely", r"definitely", r"of course", r"certainly", r"al(l )?right",
    # Hindi
    r"हाँ", r"हां", r"जी हाँ", r"जी", r"ठीक है", r"बिल्कुल", r"ज़रूर", r"जरूर",
    # Marathi
    r"होय", r"हो", r"बरोबर", r"नक्की", r"hoy",
    # Gujarati
    r"હા", r"હાં", r"હાજી", r"બરાબર", r"ચોક્કસ", r"ઠીક છે",
    # Punjabi
    r"ਹਾਂ", r"ਹਾਂਜੀ", r"ਜੀ", r"ਠੀਕ ਹੈ",
    # Bengali
    r"হ্যাঁ", r"হাঁ", r"ঠিক আছে", r"অবশ্যই",
    # Odia
    r"ହଁ", r"ହଉ", r"ଠିକ୍ ଅଛି",
    # Tamil
    r"ஆமாம்", r"ஆம்", r"சரி", r"aamaa", r"aama",
    # Telugu
    r"అవును", r"సరే", r"avunu",
    # Kannada
    r"ಹೌದು", r"ಸರಿ", r"houdu", r"haudu",
    # Malayalam
    r"അതെ", r"ശരി", r"athe",
]
# Action verbs: yes on their own, but "mat karo" (negation + verb) is a no.
_DO = [r"go ahead", r"do it", r"please do", r"kar do", r"kardo", r"karo", r"kar dijiye", r"कर दो", r"कर दीजिए",
       r"करा", r"करून टाका", r"કરી દો", r"કરો", r"ਕਰ ਦਿਓ", r"করে দিন", r"କରିଦିଅ", r"செய்யுங்கள்", r"చేయండి",
       r"ಮಾಡಿ", r"ചെയ്യൂ"]
_NO = [
    r"no", r"nope", r"don'?t", r"do not", r"cancel", r"stop", r"wait", r"not now", r"not",
    r"nahi+n?", r"nahin", r"na+", r"mat", r"ruko", r"rukiye", r"rehne do", r"cancel karo",
    r"नहीं", r"ना", r"मत", r"रुको", r"रुकिए", r"रहने दो",
    r"नाही", r"नको", r"नका", r"थांबा", r"nako",                       # Marathi
    r"ના", r"નહીં", r"નથી", r"રહેવા દો", r"ન કરો",                       # Gujarati
    r"ਨਹੀਂ", r"ਨਾ", r"ਰਹਿਣ ਦਿਓ",                                      # Punjabi
    r"না", r"নাহ", r"থামুন",                                          # Bengali
    r"ନା", r"ନାହିଁ",                                                  # Odia
    r"இல்லை", r"வேண்டாம்", r"illai", r"vendaam",                       # Tamil
    r"కాదు", r"వద్దు", r"లేదు", r"vaddu", r"ledu",                      # Telugu
    r"ಇಲ್ಲ", r"ಬೇಡ", r"beda",                                          # Kannada
    r"ഇല്ല", r"വേണ്ട", r"venda",                                        # Malayalam
]

_B = r"\w\u0900-\u0DFF"  # letters of every Indic script count as part of a word


def _compile(words: list[str]) -> re.Pattern:
    # word boundaries that also work for Indic scripts (\b breaks on combining vowel signs)
    return re.compile(rf"(?<![{_B}])(" + "|".join(words) + rf")(?![{_B}])", re.IGNORECASE)


_YES_RE, _DO_RE, _NO_RE = _compile(_YES), _compile(_DO), _compile(_NO)
# Words that also mean something else: Hindi "हो" (are) and "जी" (polite filler), English "ok". A yes only in a short answer.
_WEAK_RE = _compile([r"हो", r"जी", r"ਜੀ", r"ok(ay)?"])
_QUESTION_RE = _compile([r"what", r"why", r"how", r"which", r"when", r"kya", r"kyu", r"kyun", r"kyon", r"kaise", r"kaun ?s[aei]", r"kab",
                         r"क्या", r"क्यों", r"कैसे", r"कौन", r"कौनसा", r"कब", r"काय", r"कोणते", r"कोणता", r"कसे", r"का", r"શું", r"કેમ", r"કયું", r"ક્યારે"])
_SHORT, _LONG = 4, 10      # words: a bare "karo" or "ok" is a yes up to _SHORT; nothing longer than _LONG is a clear yes


def classify(utterance: str) -> Answer:
    text = utterance.strip().lower()
    if not text:
        return Answer.UNCLEAR
    yes, do, no = bool(_YES_RE.search(text)), bool(_DO_RE.search(text)), bool(_NO_RE.search(text))
    if no:
        return Answer.UNCLEAR if yes else Answer.NO
    if yes or do:
        words = len(text.split())
        strong = yes and any(not _WEAK_RE.fullmatch(m.group(0)) for m in _YES_RE.finditer(text))
        if words > _LONG or (not strong and (words > _SHORT or _QUESTION_RE.search(text))):
            return Answer.UNCLEAR            # "... aur bina pooche block karo" is an order, not an answer to the read-back
        return Answer.YES
    return Answer.UNCLEAR

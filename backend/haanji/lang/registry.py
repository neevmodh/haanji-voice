"""Languages HaanJi can hear, and which reviewed reply pack answers each one.

Hearing is broad: Sarvam Saaras hears all 22 scheduled Indian languages and Indian English.
Speaking is deliberately narrower: a language gets replies in its own words only when
a complete, reviewed reply pack exists. Otherwise HaanJi answers from the nearest pack,
says so once, and offers a colleague who speaks the caller's language.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str          # English name
    native: str        # name in the language itself
    sarvam: str        # BCP-47 code used by Saaras / Bulbul
    fallback: str      # pack to use when this language has none
    script: str        # Unicode block name used for detection


LANGS: dict[str, Language] = {l.code: l for l in [
    Language("en", "English", "English", "en-IN", "en", "latin"),
    Language("hinglish", "Hinglish", "Hinglish", "hi-IN", "hinglish", "latin"),
    Language("hi", "Hindi", "हिंदी", "hi-IN", "hi", "devanagari"),
    Language("mr", "Marathi", "मराठी", "mr-IN", "hi", "devanagari"),
    Language("gu", "Gujarati", "ગુજરાતી", "gu-IN", "hi", "gujarati"),
    Language("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa-IN", "hi", "gurmukhi"),
    Language("bn", "Bengali", "বাংলা", "bn-IN", "en", "bengali"),
    Language("or", "Odia", "ଓଡ଼ିଆ", "od-IN", "en", "oriya"),
    Language("ta", "Tamil", "தமிழ்", "ta-IN", "en", "tamil"),
    Language("te", "Telugu", "తెలుగు", "te-IN", "en", "telugu"),
    Language("kn", "Kannada", "ಕನ್ನಡ", "kn-IN", "en", "kannada"),
    Language("ml", "Malayalam", "മലയാളം", "ml-IN", "en", "malayalam"),
    # Heard by Saaras (speech to English); Bulbul has no voice for them yet, so replies are in Hindi.
    Language("ur", "Urdu", "اردو", "ur-IN", "hi", "arabic"),
    Language("as", "Assamese", "অসমীয়া", "as-IN", "hi", "bengali"),
    Language("ne", "Nepali", "नेपाली", "ne-IN", "hi", "devanagari"),
    Language("kok", "Konkani", "कोंकणी", "kok-IN", "hi", "devanagari"),
    Language("mai", "Maithili", "मैथिली", "mai-IN", "hi", "devanagari"),
    Language("doi", "Dogri", "डोगरी", "doi-IN", "hi", "devanagari"),
    Language("brx", "Bodo", "बड़ो", "brx-IN", "hi", "devanagari"),
    Language("sa", "Sanskrit", "संस्कृतम्", "sa-IN", "hi", "devanagari"),
    Language("ks", "Kashmiri", "کٲشُر", "ks-IN", "hi", "arabic"),
    Language("sd", "Sindhi", "سنڌي", "sd-IN", "hi", "arabic"),
    Language("mni", "Manipuri", "ꯃꯤꯇꯩꯂꯣꯟ", "mni-IN", "hi", "meetei"),
    Language("sat", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", "sat-IN", "hi", "olchiki"),
]}

# Spoken in the caller's own language by translating HaanJi's approved reply with Sarvam (Mayura) and voicing it
# with Bulbul. These are exactly the languages Bulbul can speak that have no reviewed reply pack.
SPOKEN_BY_TRANSLATION = {"pa", "bn", "or", "ta", "te", "kn", "ml"}

_BLOCKS = [  # (start, end, script)
    (0x0900, 0x097F, "devanagari"), (0x0980, 0x09FF, "bengali"), (0x0A00, 0x0A7F, "gurmukhi"),
    (0x0A80, 0x0AFF, "gujarati"), (0x0B00, 0x0B7F, "oriya"), (0x0B80, 0x0BFF, "tamil"),
    (0x0C00, 0x0C7F, "telugu"), (0x0C80, 0x0CFF, "kannada"), (0x0D00, 0x0D7F, "malayalam"),
    (0x0600, 0x06FF, "arabic"), (0x1C50, 0x1C7F, "olchiki"), (0xABC0, 0xABFF, "meetei"),
]
_SCRIPT_LANG = {"bengali": "bn", "gurmukhi": "pa", "gujarati": "gu", "oriya": "or", "tamil": "ta",
                "telugu": "te", "kannada": "kn", "malayalam": "ml",
                "arabic": "ur", "olchiki": "sat", "meetei": "mni"}
_SARVAM_TO_CODE = {l.sarvam: l.code for l in LANGS.values() if l.code not in ("hinglish",)}

# Words that are Marathi and not Hindi (or far more common in Marathi).
_MARATHI = {"आहे", "आहेत", "माझे", "माझा", "माझी", "मला", "काय", "नाही", "नको", "नका", "वर्षांच्या", "वर्षाच्या", "एफडीचा", "एफडीवर", "खात्यातील", "कर्जाचा", "लोनचा", "करा", "किती", "हवे", "पाहिजे",
            "तुम्ही", "आणि", "झाले", "झाला", "गेले", "गेला", "शिल्लक", "होय", "सांगा", "कसे", "कधी", "मध्ये",
            "माझ्या", "खाते", "करायचे", "हरवले", "हरवला", "बोलायचे", "आहात", "पण", "कसा", "कशी", "बदलायचा", "बदलायची", "बदलायचे", "सोप्या", "साध्या", "सांगितला", "दिला"}
_HINDI = {"है", "हैं", "मेरा", "मेरी", "मेरे", "मुझे", "क्या", "नहीं", "करो", "कितना", "कितनी", "और", "चाहिए",
          "बताइए", "बताओ", "गया", "गई", "दीजिए", "कीजिए", "आप", "का", "की", "के", "में", "हूँ", "हूं"}


def script_of(text: str) -> str:
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        for lo, hi, name in _BLOCKS:
            if lo <= o <= hi:
                counts[name] = counts.get(name, 0) + 1
                break
    if not counts:
        return "latin"
    return max(counts, key=counts.get)


def detect_indic(text: str) -> str | None:
    """Language code for text in an Indic script, or None for Latin-script text."""
    script = script_of(text)
    if script == "latin":
        return None
    if script == "devanagari":
        words = set(re.findall(r"[ऀ-ॿ]+", text))
        return "mr" if len(words & _MARATHI) > len(words & _HINDI) else "hi"
    return _SCRIPT_LANG.get(script)


def from_sarvam(code: str | None) -> str | None:
    return _SARVAM_TO_CODE.get(code or "")


def sarvam_code(code: str) -> str:
    return LANGS.get(code, LANGS["hi"]).sarvam


def reply_language(caller_lang: str, packs: set[str]) -> str:
    """The reviewed pack that answers this caller: their own if complete, else the fallback."""
    if caller_lang in packs:
        return caller_lang
    fb = LANGS.get(caller_lang, LANGS["en"]).fallback
    return fb if fb in packs else "en"


_NAMES = {"mr": r"marathi|मराठी|મરાઠી", "gu": r"gujarati|गुजराती|ગુજરાતી", "hi": r"hindi|हिंदी|हिन्दी|હિન્દી|હિંદી", "en": r"english|angrez\w*|अंग्रेज़ी|अंग्रेजी|इंग्रजी|इंग्लिश|અંગ્રેજી",
          "ta": r"tamil|तमिल", "te": r"telugu|तेलुगु", "bn": r"bengali|bangla|बंगाली|बांग्ला", "pa": r"punjabi|पंजाबी", "kn": r"kannada|कन्नड़", "ml": r"malayalam|मलयालम", "or": r"odia|oriya|ओड़िया"}
_ASKS_LANGUAGE = re.compile(r"\b(speak|talk|reply|answer|baat|bol\w*|bola|bolu|jawab|vaat|switch|change)\b|\b(in|mein|me|ma|madhe) *(please|bolo|boliye)?\W*$|please\W*$|बोल|बात|बोला|जवाब|વાત|બોલ", re.I)


def asked_language(text: str) -> str | None:
    """The language a caller asks HaanJi to speak ("marathi mein baat karo"); None when the sentence is about something else."""
    named = [code for code, names in _NAMES.items() if re.search(names, text, re.I)]
    return named[-1] if named and len(text.split()) <= 8 and _ASKS_LANGUAGE.search(text) else None


# Languages whose own words the understanding rules read. Everything else is heard through
# Saaras 'translate' mode (speech -> English text) and answered from the fallback pack.
NATIVE_UNDERSTANDING = {"en", "hinglish", "hi", "mr", "gu"}


def stt_plan(known: str | None) -> tuple[str | None, str]:
    """(mode, language_code) for the next speech-to-text call, given the caller's language so far."""
    if known in (None, "en", "hinglish", "hi"):
        return None, "unknown"                    # default mode, Roman Hinglish works best for the rules
    if known in NATIVE_UNDERSTANDING:
        return "transcribe", sarvam_code(known)   # Marathi / Gujarati in their own script
    return "translate", sarvam_code(known)        # other languages: understood via English

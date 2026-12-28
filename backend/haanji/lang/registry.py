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
_MARATHI = {"त्यावर", "त्याचा", "त्याची", "त्याचे", "मिळेल", "मिळते", "मिळतं", "मिळतो", "ठेवून", "दागिने", "झाला", "झाली", "झाले", "केले", "मोडली", "आहे", "आहेत", "माझे", "माझा", "माझी", "मला", "काय", "नाही", "नको", "नका", "वर्षांच्या", "वर्षाच्या", "एफडीचा", "एफडीवर", "खात्यातील", "कर्जाचा", "लोनचा", "करा", "किती", "हवे", "पाहिजे",
            "तुम्ही", "आणि", "झाले", "झाला", "गेले", "गेला", "शिल्लक", "होय", "सांगा", "कसे", "कधी", "मध्ये",
            "माझ्या", "खाते", "करायचे", "हरवले", "हरवला", "बोलायचे", "आहात", "पण", "कसा", "कशी", "बदलायचा", "करण्यासाठी", "आली", "आला", "बदलायची", "बदलायचे", "सोप्या", "साध्या", "सांगितला", "दिला"}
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
        said = re.findall(r"[ऀ-ॿ]+", text)
        words = set(said[:-1] if said and said[-1] == "का" else said)       # "... आहे का?": at the end it is the Marathi question word
        marathi = len(words & _MARATHI) + sum(len(w) > 4 and w.endswith("साठी") for w in words)
        return "mr" if marathi > len(words & _HINDI) else "hi"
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


_NAMES = {"mr": r"marathi|मराठी|મરાઠી", "gu": r"gujarati|गुजराती|ગુજરાતી", "hi": r"hindi|हिंदी|हिन्दी|હિન્દી|હિંદી", "en": r"english|angrez\w*|अंग्रेज़ी|अंग्रेजी|इंग्रजी|इंग्लिश|અંગ્રેજી|[ઇઈ]ંગ્લિશ",
          "ta": r"tamil|तमिल", "te": r"telugu|तेलुगु", "bn": r"bengali|bangla|बंगाली|बांग्ला", "pa": r"punjabi|पंजाबी", "kn": r"kannada|कन्नड़", "ml": r"malayalam|मलयालम", "or": r"odia|oriya|ओड़िया"}
_ASKS_LANGUAGE = re.compile(r"\b(speak|talk|reply|answer|baat|bol\w*|bola|bolu|jawab|vaat|switch|change)\b|\b(in|mein|me|ma|madhe) *(please|bolo|boliye)?\W*$|please\W*$|बोल|बात|बोला|जवाब|વાત|બાત|બોલ", re.I)


def named_language(text: str) -> str | None:
    """The one language a sentence names, whatever it is asking."""
    named = [code for code, names in _NAMES.items() if re.search(names, text, re.I)]
    return named[0] if len(named) == 1 else None


def asked_language(text: str) -> str | None:
    """The language a caller asks HaanJi to speak ("marathi mein baat karo"); None when the sentence is about something else."""
    named = [code for code, names in _NAMES.items() if re.search(names, text, re.I)]
    if named and (len(text.split()) <= 8 and _ASKS_LANGUAGE.search(text) or _WANTS_IT.search(text)):
        return named[-1]
    return "hinglish" if not named and _NOT_THIS.search(text) else None


# "I want a proper Hindi response", at any length
_L = r"(?:hindi|english|marathi|gujarati|tamil|telugu|bengali|bangla|punjabi|kannada|malayalam|odia|oriya)"
_WANTS_IT = re.compile(rf"\b(want|need|give me|prefer|only)\b[^.?!]*\b{_L} (response|reply|replies|answer|language|only|me|mein)\b|"
                       rf"\b{_L} (me|mein|main) (hi )?(baat|bol\w*|jawab|batao|bataiye|chahiye)\b|\b(speak|talk|reply|answer|respond)\b[^.?!]*\bin {_L}\b", re.I)
# "I don't want this language", "yeh kaunsi bhasha hai", with no language named: back to everyday Hindi
_NOT_THIS = re.compile(r"\b(don'?t|do not|not|nahi|mat|stop|why|which|what|kaun ?s[ai]|kya)\b[^.?!]*\b(this|ye|yeh|is|are you) ?(speaking )?(language|bhasha|zabaan|zuban)\b|"
                       r"\bwhich language (are you|is this)\b|\b(ye|yeh) (kaun ?si|konsi|kya) (bhasha|language)\b|(ये|यह) (कौन ?सी|क्या) भाषा", re.I)


_HINDI_ROMAN = set("""hai hain hoon hu ho mera meri mere mujhe mujhko aap aapka aapki aapke aapko kya kyun kyon kitna kitni kitne kaise kaisa kab kahan batao bataiye
    bata nahi nahin haan karo karna kar dijiye chahiye ka ki ke mein se aur abhi raha rahi wala wali lagegi lagega gaya gayi tha thi""".split())


def trusted_guess(guess: str | None, roman: str) -> str | None:
    """The speech service's language guess for one sentence, or None when the words do not bear it out.

    Four digits were once heard as Odia, and the whole call turned Odia. A new regional language needs at least four words,
    or three with a Marathi or Gujarati word among them, that are neither plain English nor plain Hindi. `roman`: the words in Roman letters."""
    if guess in (None, "en", "hi", "hinglish"):
        return None
    if script_of(roman) != "latin":
        return guess if sum(any(c.isalpha() for c in w) for w in roman.split()) >= 2 else None
    words = re.findall(r"[a-z']+", roman.lower())
    if guess in ("mr", "gu") and len(words) >= 3 and set(words) & _REGIONAL_ROMAN:
        return guess
    if len(words) < 4 or sum(w in _HINDI_ROMAN for w in words) >= 2 or sum(w in _ENGLISH_ROMAN for w in words) >= 2:
        return None
    return guess


_ENGLISH_ROMAN = set("""the my is are i i'm you your what which how when where why who show tell give want need please can could do does did of for in on to
    last only and not don't this that it with was have has much many speak""".split())
# Marathi and Gujarati words that show the language even beside English banking words ("maru balance ketlu che")
_REGIONAL_ROMAN = set("""maru mari mara mane che chhe ketlu ketla ketli shu su tamaru tamari joiye karvu karjo majha majhe majhi mazha mazhe mazhi mala aahe ahe
    kiti kay kaay tumhi sanga pahije nako hava karaycha""".split())


# Languages whose own words the understanding rules read. Everything else is heard through
# Saaras 'translate' mode (speech -> English text) and answered from the fallback pack.
NATIVE_UNDERSTANDING = {"en", "hinglish", "hi", "mr", "gu"}


ANSWERED = ("en", "hinglish", "hi", "gu", "mr")       # the only languages HaanJi talks in: English, Hindi, Gujarati, Marathi


def other_language(sarvam_guess: str | None, text: str) -> str | None:
    """A language HaanJi does not talk in, when both the speech service and the words say so; else None."""
    from haanji.lang.roman import spoken_language
    guess = from_sarvam(sarvam_guess)
    if guess in ANSWERED or not trusted_guess(guess, text) or spoken_language(text, "") in ANSWERED:
        return None
    return guess


def stt_plan(known: str | None) -> tuple[str | None, str]:
    """(mode, language_code) for the next speech-to-text call, given the caller's language so far."""
    if known in (None, "en", "hinglish", "hi"):
        return None, "unknown"                    # default mode, Roman Hinglish works best for the rules
    if known in NATIVE_UNDERSTANDING:
        return "transcribe", sarvam_code(known)   # Marathi / Gujarati in their own script
    return "translate", sarvam_code(known)        # other languages: understood via English

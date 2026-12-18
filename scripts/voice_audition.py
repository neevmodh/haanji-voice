"""Generate a local, self-contained listening sheet from synthetic prompts (#55, #103)."""
from __future__ import annotations

import argparse
import re
import sys
from copy import copy
from html import escape
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from haanji.config import load_env  # noqa: E402
from haanji.voice.sarvam import SPEAKERS, SarvamError, SarvamVoice  # noqa: E402

# Draft prompts for listening, independent of customer records and the live knowledge base.
LINES = {
    "en": ("Welcome to AU Small Finance Bank. I'm HaanJi. How can I help?",
           "Your account ending 0753 has a balance of ₹4,38,249.",
           "Please enter the OTP on your keypad. Don't read it aloud."),
    "hinglish": ("AU Small Finance Bank में welcome. मैं HaanJi हूँ। How can I help?",
                 "आपके account के last four digits 0753 हैं। Balance है ₹4,38,249.",
                 "Please OTP keypad पर enter कीजिए। इसे बोलकर मत बताइए।"),
    "hi": ("AU Small Finance Bank में आपका स्वागत है। मैं HaanJi हूँ। कैसे मदद करूँ?",
           "आपके खाते के आख़िरी चार अंक 0753 हैं। इसमें ₹4,38,249 हैं।",
           "कृपया OTP कीपैड पर डालें। इसे बोलकर न बताएं।"),
    "mr": ("AU Small Finance Bank मध्ये आपले स्वागत आहे. मी HaanJi आहे. काय मदत करू?",
           "आपल्या खात्याचे शेवटचे चार अंक 0753 आहेत. खात्यात ₹4,38,249 शिल्लक आहेत.",
           "कृपया OTP कीपॅडवर टाका. तो मोठ्याने सांगू नका."),
    "gu": ("AU Small Finance Bank માં આપનું સ્વાગત છે. હું HaanJi છું. શું મદદ કરું?",
           "આપના ખાતાના છેલ્લા ચાર અંક 0753 છે. ખાતામાં ₹4,38,249 છે.",
           "કૃપા કરીને OTP કીપેડ પર દાખલ કરો. તે બોલીને ન કહેશો."),
    "bn": ("AU Small Finance Bank-এ স্বাগতম। আমি HaanJi। কীভাবে সাহায্য করতে পারি?",
           "আপনার অ্যাকাউন্টের শেষ চারটি অঙ্ক 0753। ব্যালেন্স ₹4,38,249।",
           "অনুগ্রহ করে কিপ্যাডে OTP লিখুন। মুখে বলবেন না।"),
    "te": ("AU Small Finance Bank కి స్వాగతం. నేను HaanJi. మీకు ఎలా సహాయం చేయగలను?",
           "మీ ఖాతా చివరి నాలుగు అంకెలు 0753. మీ ఖాతాలో ₹4,38,249 ఉన్నాయి.",
           "దయచేసి కీప్యాడ్‌లో OTP నమోదు చేయండి. బయటకు చెప్పకండి."),
    "kn": ("AU Small Finance Bank ಗೆ ಸ್ವಾಗತ. ನಾನು HaanJi. ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?",
           "ನಿಮ್ಮ ಖಾತೆಯ ಕೊನೆಯ ನಾಲ್ಕು ಅಂಕೆಗಳು 0753. ಖಾತೆಯಲ್ಲಿ ₹4,38,249 ಇದೆ.",
           "ದಯವಿಟ್ಟು ಕೀಪ್ಯಾಡ್‌ನಲ್ಲಿ OTP ನಮೂದಿಸಿ. ಅದನ್ನು ಜೋರಾಗಿ ಹೇಳಬೇಡಿ."),
    "ml": ("AU Small Finance Bank-ലേക്ക് സ്വാഗതം. ഞാൻ HaanJi ആണ്. എങ്ങനെ സഹായിക്കാം?",
           "നിങ്ങളുടെ അക്കൗണ്ടിന്റെ അവസാന നാല് അക്കങ്ങൾ 0753. ബാലൻസ് ₹4,38,249.",
           "ദയവായി OTP കീപാഡിൽ നൽകുക. അത് ഉറക്കെ പറയരുത്."),
    "or": ("AU Small Finance Bank କୁ ସ୍ୱାଗତ। ମୁଁ HaanJi। କିପରି ସାହାଯ୍ୟ କରିପାରିବି?",
           "ଆପଣଙ୍କ ଖାତାର ଶେଷ ଚାରି ଅଙ୍କ 0753। ବାଲାନ୍ସ ₹4,38,249।",
           "ଦୟାକରି OTP କିପ୍ୟାଡରେ ଦିଅନ୍ତୁ। ଏହାକୁ ଜୋରରେ କୁହନ୍ତୁ ନାହିଁ।"),
    "pa": ("AU Small Finance Bank ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ। ਮੈਂ HaanJi ਹਾਂ। ਕੀ ਮਦਦ ਕਰਾਂ?",
           "ਤੁਹਾਡੇ ਖਾਤੇ ਦੇ ਆਖਰੀ ਚਾਰ ਅੰਕ 0753 ਹਨ। ਖਾਤੇ ਵਿੱਚ ₹4,38,249 ਹਨ।",
           "ਕਿਰਪਾ ਕਰਕੇ OTP ਕੀਪੈਡ ਉੱਤੇ ਭਰੋ। ਇਸ ਨੂੰ ਉੱਚੀ ਆਵਾਜ਼ ਵਿੱਚ ਨਾ ਬੋਲੋ।"),
    "ta": ("AU Small Finance Bank உங்களை வரவேற்கிறது. நான் HaanJi. எப்படி உதவலாம்?",
           "உங்கள் கணக்கின் கடைசி நான்கு இலக்கங்கள் 0753. இருப்புத் தொகை ₹4,38,249.",
           "தயவுசெய்து OTP எண்ணை கீபேடில் உள்ளிடுங்கள். அதை வாய்விட்டுச் சொல்ல வேண்டாம்."),
}
TERMS = "UPI. EMI. FD. IFSC. RuPay Classic. RuPay Platinum. Visa Gold. Royale Debit. Vikaas. BSBDA."


def personas(voice):
    # The provider includes available speaker IDs in its invalid-speaker response.
    r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=voice._headers(),
                   json={"text": "hi", "language_code": "hi-IN", "model": voice.tts_model, "speaker": "zzz"},
                   timeout=30)
    if r.status_code not in (400, 422):
        raise SystemExit(f"Speaker discovery failed (HTTP {r.status_code}). Try --per-language 1.")
    names = sorted(set(re.findall(r"\b[a-z]+_[a-z]+_[a-z]+\b", r.text)))
    if not names:
        raise SystemExit("No speaker list returned. Try --per-language 1.")
    return names


def generate(voice, languages, names, limit, preview=False):
    parts = ['<!doctype html><meta charset="utf-8"><title>HaanJi voice audition</title>',
             '<style>body{font:16px system-ui;margin:2rem}section{border-top:1px solid #aaa}'
             'article{display:inline-grid;vertical-align:top;width:320px;padding:12px}'
             'audio{width:100%}strong{color:#075}</style><h1>HaanJi voice audition</h1>',
             '<p>Draft prompts • synthetic data • listen for clarity, warmth and consistency across languages.</p>',
             f'<p>{escape(voice.tts_model)} · Dictionary {"configured" if voice.dict_id else "off"}</p>']
    if preview:
        parts.append("<strong>Offline preview. No audio generated.</strong>")
    failures = attempts = 0
    for lang in languages:
        current = voice.speaker_for(lang)
        tag = "enhi" if lang == "hinglish" else lang
        others = [n for n in names if n != current and n.split("_")[1] == tag][:limit - 1]
        parts.append(f'<section><h2>{lang}</h2>')
        if not preview and len(others) < limit - 1:
            parts.append("<p>Fewer alternatives available than requested.</p>")
        for name in [current, *others]:
            candidate = copy(voice)
            candidate.speaker_override = name
            label = "<strong>Current</strong>" if name == current else "Candidate"
            parts.append(f"<article><h3>{label} · {escape(name)}</h3>")
            for line in (*LINES[lang], TERMS):
                parts.append(f"<p>{escape(line)}</p>")
                if preview:
                    continue
                attempts += 1
                try:
                    audio = candidate.synthesize(line, lang).audio_b64
                except (SarvamError, httpx.HTTPError):
                    failures += 1
                    parts.append("<b>Clip failed</b>")
                else:
                    parts.append(f'<audio controls preload="none" src="data:audio/mpeg;base64,{escape(audio)}"></audio>')
            parts.append("</article>")
        parts.append("</section>")
    return "".join(parts), attempts, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", nargs="?", default="voice-audition.html")
    parser.add_argument("--language", choices=SPEAKERS, action="append", help="Repeat to select languages")
    parser.add_argument("--per-language", type=int, default=4, help="Maximum voices including current")
    parser.add_argument("--preview", action="store_true", help="Show scripts offline without audio")
    args = parser.parse_args()
    if args.per_language < 1:
        parser.error("--per-language must be positive")
    load_env()
    voice = SarvamVoice()
    languages = list(dict.fromkeys(args.language or SPEAKERS))
    print(f"Up to {len(languages) * args.per_language * 4} synthesis requests in a live run.", flush=True)
    if not args.preview and not voice.enabled:
        parser.error("Set SARVAM_API_KEY locally or use --preview")
    names = [] if args.preview or args.per_language == 1 else personas(voice)
    page, attempts, failures = generate(voice, languages, names, args.per_language, args.preview)
    Path(args.out).write_text(page, encoding="utf-8")
    print(f"Wrote {args.out}. Generated {attempts - failures} clips. Failed {failures}.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

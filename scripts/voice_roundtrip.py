"""Live voice round trip (needs SARVAM_API_KEY): Sarvam speaks a caller line in each language
with a different stock voice, and the audio goes through HaanJi's real voice turn
(speech-to-text -> engine -> text-to-speech). Run: uv run python scripts/voice_roundtrip.py"""
import sys, base64, os, time, json
sys.path.insert(0, "backend")
os.environ.setdefault("HAANJI_LEDGER", "/tmp/haanji_voice_roundtrip.sqlite")
from haanji.config import load_env; load_env()
from fastapi.testclient import TestClient
from haanji import api
from haanji.voice.sarvam import SarvamVoice
v = SarvamVoice()
c = TestClient(api.app)
CALLER_VOICES = {"hinglish": ("hi", "amit_hi_conversational"), "en": ("en", "dev_en_conversational"),
                 "hi": ("hi", "kabir_hi_conversational"), "gu": ("gu", "bhavik_gu_conversation"),
                 "mr": ("mr", "nilesh_mr_conversation"), "ta": ("ta", "aravind_ta_ads"),
                 "te": ("te", "pooja_te_conversation"), "bn": ("bn", "arnab_bn_conversation")}
LINES = [
    ("hinglish", "Senior citizen ke liye ek saal ki FD ka rate kya hai?"),
    ("en", "What documents do I need to open a savings account?"),
    ("hi", "मेरा डेबिट कार्ड खो गया है, उसे ब्लॉक कर दीजिए।"),
    ("gu", "સિનિયર સિટીઝન માટે એફડી દર શું છે?"),
    ("mr", "खाते उघडण्यासाठी कोणती कागदपत्रे लागतात?"),
    ("ta", "மூத்த குடிமக்களுக்கு ஒரு வருட FD வட்டி விகிதம் என்ன?"),
    ("te", "సీనియర్ సిటిజన్లకు ఒక సంవత్సరం FD వడ్డీ రేటు ఎంత?"),
    ("bn", "সিনিয়র সিটিজেনদের জন্য এক বছরের FD সুদের হার কত?"),
]
for lang, line in LINES:
    code, spk = CALLER_VOICES[lang]
    v.speaker_override = spk
    audio = base64.b64decode(v.synthesize(line, code).audio_b64)
    v.speaker_override = ""
    api.voice = v
    cid = c.post("/api/calls", json={"customer_index": 0}).json()["call_id"]
    t0 = time.perf_counter()
    r = c.post(f"/api/calls/{cid}/speak", files={"audio": ("turn.mp3", audio, "audio/mpeg")})
    wall = (time.perf_counter() - t0) * 1000
    if r.status_code != 200:
        print(lang, "ERROR", r.status_code, r.text[:200]); continue
    j = r.json()
    print(f"[{lang}] heard: {j['heard']}\n      -> {j['move']}: {j['text'][:150]}\n      timings {j['timings_ms']} wall {wall:.0f} ms, audio {'yes' if j.get('audio_b64') else 'NO'}")

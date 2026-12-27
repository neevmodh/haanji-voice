"""HaanJi on WhatsApp: a message or a voice note comes in through Twilio or straight from Meta, and the same engine answers it.

A written question gets a written answer. A voice note gets the answer in writing and as a voice note. Facts, sums and an
account after the usual check work as on a call; a card is never changed here (the Policy Gate refuses it, see CALL_ONLY).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import httpx

from haanji.voice.elevenlabs import ElevenLabsVoice, speaks_first
from haanji.voice.sarvam import SarvamError, hear

MAX_NOTE_BYTES = 2_000_000
PER_MINUTE = 15                      # messages from one number; each may cost speech and AI credits
VOICE_KEEP_S = 600.0                 # Twilio collects a voice reply within seconds; after this the link is dead
_MEDIA_HOST = re.compile(r"https://(api|media)(\.[a-z0-9-]+)*\.twilio\.com/")
_HELLO = re.compile(r"\W*(hi+|hello|hey|namaste|namaskar|start|join\s+\S+(\s\S+)?|नमस्ते|नमस्कार|હેલો|નમસ્તે)\W*", re.I)
TYPES = {"opus": ("ogg", "audio/ogg"), "mp3": ("mp3", "audio/mpeg")}


class Chats:
    """Which call each number is on, what was already answered, and the voice replies waiting for Twilio."""

    def __init__(self):
        self._lock = threading.Lock()
        self.call_of: dict[str, str] = {}
        self._answers: dict[str, str | None] = {}        # message id -> the reply sent; None while it is being made
        self._hits: dict[str, list[float]] = {}
        self._voices: dict[str, tuple[float, bytes, str]] = {}

    def first_time(self, sid: str) -> bool:
        """Twilio repeats a message it got no reply to: it must not be answered, or acted on, twice."""
        with self._lock:
            if sid in self._answers:
                return False
            while len(self._answers) >= 500:
                self._answers.pop(next(iter(self._answers)))
            self._answers[sid] = None
            return True

    def answered(self, sid: str, xml: str) -> None:
        with self._lock:
            self._answers[sid] = xml

    def answer(self, sid: str) -> str | None:
        return self._answers.get(sid)

    def admit(self, number: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self._lock:
            recent = [t for t in self._hits.get(number, []) if now - t < 60]
            if len(recent) >= PER_MINUTE:
                return False
            self._hits[number] = recent + [now]
            return True

    def keep_voice(self, audio: bytes, codec: str, now: float | None = None) -> str:
        now = time.time() if now is None else now
        ext, kind = TYPES[codec]
        name = f"{secrets.token_urlsafe(24)}.{ext}"
        with self._lock:
            self._voices = {k: v for k, v in self._voices.items() if now - v[0] < VOICE_KEEP_S}
            self._voices[name] = (now, audio, kind)
        return name

    def voice(self, name: str, now: float | None = None) -> tuple[bytes, str] | None:
        now = time.time() if now is None else now
        at, audio, kind = self._voices.get(name, (0.0, b"", ""))
        return (audio, kind) if audio and now - at < VOICE_KEEP_S else None


def is_hello(text: str) -> bool:
    return bool(_HELLO.fullmatch(text))


def twiml(text: str | None = None, voice_url: str | None = None) -> str:
    """WhatsApp shows no words beside a voice note, so the words are a message of their own."""
    body = f"<Message><Body>{escape(text)}</Body></Message>" if text else ""
    if voice_url:
        body += f"<Message><Media>{escape(voice_url)}</Media></Message>"
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'


def fetch_note(url: str, client: httpx.Client | None = None) -> bytes | None:
    """The caller's voice note, from Twilio only: our Twilio key is never sent to another address."""
    if not _MEDIA_HOST.match(url):
        return None
    sid, token = os.environ.get("TWILIO_ACCOUNT_SID", ""), os.environ.get("TWILIO_AUTH_TOKEN", "")
    own = client or httpx.Client(timeout=httpx.Timeout(6.0, connect=3.0))
    try:
        # the file itself is on another host; httpx drops the key when it follows a redirect there
        with own.stream("GET", url, auth=(sid, token), follow_redirects=True) as r:
            if r.status_code != 200:
                return None
            data = b""
            for piece in r.iter_bytes():
                data += piece
                if len(data) > MAX_NOTE_BYTES:
                    return None
            return data or None
    except httpx.HTTPError:
        return None
    finally:
        if client is None:
            own.close()


def listen(voice, audio: bytes, content_type: str) -> tuple[str, str | None]:
    """The words of a voice note and the language hint; no words when nothing was understood."""
    kind = content_type.split(";")[0].strip() or "audio/ogg"
    ext = {"audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/amr": "amr", "audio/aac": "aac", "audio/mp4": "m4a"}.get(kind, "ogg")
    try:
        stt, hint = hear(voice, audio, f"note.{ext}", kind)
        return stt.transcript.strip(), hint
    except SarvamError:
        return "", None


def speak(voice, text: str, lang: str) -> tuple[bytes, str] | None:
    """The answer as sound: ogg/opus from Zara, which WhatsApp shows as a voice note; an mp3 from the spare voice."""
    try:
        if speaks_first() and (zara := ElevenLabsVoice()).enabled:
            try:
                r = zara.synthesize(text, lang, codec="opus")
                return base64.b64decode(r.audio_b64), "opus"
            except (SarvamError, httpx.HTTPError):
                pass
            finally:
                zara.close()
        r = voice.synthesize(text, lang)
        return (base64.b64decode(r.audio_b64), "mp3") if r.codec == "mp3" else None
    except SarvamError:
        return None


GRAPH = "https://graph.facebook.com/v27.0"
_META_MEDIA = re.compile(r"https://([a-z0-9-]+\.)*(fbsbx\.com|whatsapp\.net|facebook\.com)/")
OLD_S = 600                          # Meta repeats an undelivered message for days: one this old is no longer waited for


class MetaError(Exception):
    """What Meta refused, without the number, the words or the key."""


@dataclass
class Meta:
    """Meta's own WhatsApp Cloud API. All four settings are needed; without them the address answers 503."""
    token: str = field(repr=False)
    phone_id: str
    secret: str = field(repr=False)
    verify: str = field(repr=False)
    client: httpx.Client | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> "Meta | None":
        got = [os.environ.get(k, "").strip() for k in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")]
        return cls(*got) if all(got) else None

    def signed(self, raw: bytes, header: str) -> bool:
        want = "sha256=" + hmac.new(self.secret.encode(), raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(want.encode(), header.encode())

    def messages(self, raw: bytes, now: float | None = None) -> list[dict]:
        """The new messages to our number. Read and delivery receipts, other numbers and old repeats are left out."""
        now, out = time.time() if now is None else now, []
        try:
            values = [c["value"] for e in json.loads(raw).get("entry", []) for c in e.get("changes", []) if c.get("field") == "messages"]
            for v in values:
                if v.get("metadata", {}).get("phone_number_id") != self.phone_id:
                    continue
                for m in v.get("messages", []):
                    number = re.sub(r"\D", "", m.get("from", ""))
                    if not 8 <= len(number) <= 15 or now - int(m.get("timestamp", now)) > OLD_S:
                        continue
                    if m["type"] in ("reaction", "system", "unsupported"):
                        continue
                    sound = m.get("audio", {}) if m["type"] == "audio" else {}
                    out.append({"id": m["id"], "number": f"+{number}", "text": m.get("text", {}).get("body", "") if m["type"] == "text" else "",
                                "kind": sound.get("mime_type", "audio/ogg") if sound else "", "media": sound.get("id", "")})
        except (ValueError, KeyError, TypeError, AttributeError):
            return []
        return out

    def _ask(self, method: str, url: str, **kw) -> httpx.Response:
        own = self.client or httpx.Client(timeout=httpx.Timeout(10.0, connect=3.0))
        try:
            r = own.request(method, url, headers={"Authorization": f"Bearer {self.token}"}, **kw)
        except httpx.HTTPError as err:
            raise MetaError(type(err).__name__) from None
        finally:
            if self.client is None:
                own.close()
        if r.status_code >= 300:
            try:
                code = r.json()["error"]["code"]        # 190: the key has expired; 131030: not on the test number's list
            except (ValueError, KeyError, TypeError):
                code = "?"
            raise MetaError(f"http {r.status_code}, code {code}")
        return r

    def fetch(self, media_id: str) -> bytes | None:
        if not re.fullmatch(r"\d{1,40}", media_id):
            return None
        try:
            info = self._ask("GET", f"{GRAPH}/{media_id}").json()
            if not _META_MEDIA.match(info.get("url", "")) or int(info.get("file_size", 0)) > MAX_NOTE_BYTES:
                return None                             # our key goes to Meta only
            data = self._ask("GET", info["url"]).content
            return data if 0 < len(data) <= MAX_NOTE_BYTES else None
        except (MetaError, ValueError):
            return None

    def _send(self, number: str, kind: str, body: dict) -> None:
        self._ask("POST", f"{GRAPH}/{self.phone_id}/messages", json={
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": number.lstrip("+"), "type": kind, kind: body})

    def send_text(self, number: str, text: str) -> None:
        self._send(number, "text", {"body": text})

    def send_voice(self, number: str, audio: bytes, codec: str) -> None:
        ext, mime = TYPES[codec]
        kept = self._ask("POST", f"{GRAPH}/{self.phone_id}/media", data={"messaging_product": "whatsapp"},
                         files={"file": (f"reply.{ext}", audio, "audio/ogg; codecs=opus" if codec == "opus" else mime)}).json()
        self._send(number, "audio", {"id": kept["id"], **({"voice": True} if codec == "opus" else {})})

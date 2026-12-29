"""Phone line adapter (Twilio Media Streams protocol).

A phone call arrives as an 8 kHz mu-law stream. Sarvam's realtime speech-to-text accepts that
format directly and its text-to-speech can answer in it, so no transcoding is needed: this
module only translates between the carrier's JSON messages and `StreamSession` events.

  POST /telephony/twilio/voice   -> TwiML that connects the call to our WebSocket
  WS   /telephony/twilio/stream  -> media in, media out, keypad digits (DTMF) for the OTP

The caller's number is used only to look the customer up. It is never spoken or logged.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
from xml.sax.saxutils import escape, quoteattr

MAX_DTMF = 8
TTS_FORMAT = {"codec": "mulaw", "sample_rate": 8000}
STT_FORMAT = {"encoding": "linear16", "sample_rate": 16000}   # the line is 8 kHz mu-law; it is upsampled before recognition


def _mulaw_sample(b: int) -> int:
    b = ~b & 0xFF
    t = (((b & 0x0F) << 3) + 0x84) << ((b & 0x70) >> 4)
    return (0x84 - t) if b & 0x80 else (t - 0x84)


_MULAW = [_mulaw_sample(i) for i in range(256)]


def mulaw8k_to_pcm16k(data: bytes) -> bytes:
    """8 kHz mu-law (a phone line) to 16 kHz 16-bit little-endian PCM, doubling the rate by linear interpolation.
    Sarvam's guide says upsampling to 16 kHz usually recognises better than feeding 8 kHz."""
    import struct
    out, prev = [], None
    for b in data:
        cur = _MULAW[b]
        if prev is not None:
            out.append((prev + cur) // 2)
        out.append(cur)
        prev = cur
    return struct.pack(f"<{len(out)}h", *out)


def valid_signature(auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    """Twilio request signature: HMAC-SHA1 of the URL plus the sorted form fields."""
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    want = base64.b64encode(hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(want, signature or "")


STREAM_TOKEN_TTL_S = 120


def stream_token(secret: str, now: float | None = None) -> str:
    """A short-lived token the webhook puts in the TwiML, so only a stream Twilio was told about can start a call.
    `<expiry>.<HMAC-SHA256 of the expiry under the Twilio auth token>`."""
    import time
    exp = str(int((time.time() if now is None else now) + STREAM_TOKEN_TTL_S))
    return f"{exp}.{hmac.new(secret.encode(), b'stream' + exp.encode(), hashlib.sha256).hexdigest()}"


def valid_stream_token(secret: str, token: str, now: float | None = None) -> bool:
    import time
    exp, _, mac = (token or "").partition(".")
    if not exp.isdigit() or not mac:
        return False
    want = hmac.new(secret.encode(), b"stream" + exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, mac) and int(exp) >= (time.time() if now is None else now)


def twiml(stream_url: str, caller: str, token: str = "", reach: str = "") -> str:
    # Twilio does not pass a query string on the stream URL, so the token travels as a <Parameter>.
    # `caller` is who the bank thinks is calling (a demo customer in demo mode); `reach` is the phone actually on the
    # line, where the one-time code is texted.
    tok = f"<Parameter name=\"token\" value={quoteattr(token)}/>" if token else ""
    rch = f"<Parameter name=\"reach\" value={quoteattr(reach)}/>" if reach else ""
    return ('<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
            f"<Stream url={quoteattr(stream_url)}><Parameter name=\"from\" value={quoteattr(caller)}/>{rch}{tok}"
            "</Stream></Connect></Response>")


def _twilio_post(account_sid: str, auth_token: str, path: str, data: dict, client=None) -> dict:
    import httpx
    own = client is None
    client = client or httpx.Client(timeout=20)
    try:
        r = client.post(f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/{path}", data=data,
                        auth=(account_sid, auth_token))
        r.raise_for_status()
        return r.json()
    finally:
        if own:
            client.close()


def send_sms(account_sid: str, auth_token: str, from_number: str, to_number: str, body: str, client=None) -> str:
    """Text one message (the call's one-time code). Returns the message SID."""
    return _twilio_post(account_sid, auth_token, "Messages.json",
                        {"To": to_number, "From": from_number, "Body": body}, client)["sid"]


TRANSFER_FALLBACK = ("Maaf kijiye, abhi hamari team ka koi saathi uplabdh nahi hai. Hum aapko jald hi call back "
                     "karenge. Dhanyavaad.")


def transfer_call(account_sid: str, auth_token: str, call_sid: str, *, care: str, caller_id: str, whisper_url: str,
                  after_url: str = "", client=None) -> None:
    """Move the live call off the AI stream and ring the customer-care number. The agent first hears a short
    summary (`whisper_url`). Afterwards Twilio asks `after_url` what to do, so that the caller is told in their own language when
    nobody answered, and never after a talk that did take place. Without one, the apology below is spoken."""
    after = f" action={quoteattr(after_url)}" if after_url else ""
    xml = ('<?xml version="1.0" encoding="UTF-8"?><Response>'
           f"<Dial callerId={quoteattr(caller_id)} timeout=\"25\"{after}>"
           f"<Number url={quoteattr(whisper_url)}>{escape(care)}</Number></Dial>"
           f"<Say language=\"hi-IN\">{escape(TRANSFER_FALLBACK)}</Say></Response>")
    _twilio_post(account_sid, auth_token, f"Calls/{call_sid}.json", {"Twiml": xml}, client)


def was_answered(form: dict[str, str]) -> bool:
    """Whether the caller and the agent were really put through (Twilio's report after a `<Dial>`)."""
    bridged = form.get("DialBridged", "").lower()
    return bridged == "true" if bridged else form.get("DialCallStatus") in ("completed", "answered")


def after_transfer_twiml(answered: bool, words: str = "", lang: str = "en", audio_url: str = "") -> str:
    """After an answered transfer the call simply ends. Otherwise the caller hears `audio_url` (HaanJi's own voice), or the
    words in Twilio's voice."""
    if answered:
        inside = ""
    elif audio_url:
        inside = f"<Play>{escape(audio_url)}</Play>"
    else:
        inside = f'<Say language="{"en-IN" if lang == "en" else "hi-IN"}">{escape(words)}</Say>'
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{inside}<Hangup/></Response>'


def whisper_twiml(summary: str) -> str:
    """What the customer-care agent hears before the caller is put through."""
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            f"<Say language=\"en-IN\">{escape('HaanJi transfer. ' + summary + '. Connecting the caller now.')}</Say>"
            "</Response>")


def place_call(account_sid: str, auth_token: str, from_number: str, to_number: str, server: str,
               client=None, record: bool = False) -> str:
    """Ask Twilio to ring `to_number` and connect it to HaanJi at `server` (a demo test call). Returns the call SID.

    The person who answers talks to HaanJi exactly as an inbound caller would; the voice webhook identifies them by
    the number called."""
    import httpx
    if not server.startswith("https://"):
        raise ValueError("server must be an https:// address Twilio can reach")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Calls.json"
    data = {"To": to_number, "From": from_number, "Url": server.rstrip("/") + "/telephony/twilio/voice",
            "Method": "POST"}
    if record:   # both sides on separate channels; HaanJi's greeting already says the call is recorded
        data.update(Record="true", RecordingChannels="dual")
    own = client is None
    client = client or httpx.Client(timeout=20)
    try:
        r = client.post(url, data=data, auth=(account_sid, auth_token))
        r.raise_for_status()
        return r.json()["sid"]
    finally:
        if own:
            client.close()


def caller_number(form: dict) -> str:
    """The customer's side of the call: the caller for an inbound call, the person called for a test call we placed."""
    return form.get("To", "") if form.get("Direction", "").startswith("outbound") else form.get("From", "")


def mobile_from_e164(number: str) -> str | None:
    digits = "".join(c for c in number if c.isdigit())
    return digits[-10:] if len(digits) >= 10 else None


LAST_WORDS_S = 20.0      # longest wait for the closing sentence to play before the line drops or moves


class TwilioBridge:
    """Turns StreamSession events into Twilio messages and Twilio events into session calls."""

    def __init__(self, ws_send, hangup, transfer=None, close_after: float = 0.5, playing=None):
        self._ws_send, self._hangup = ws_send, hangup      # async callables
        self._transfer = transfer                          # async (summary) -> None; rings a person, or None
        self._close_after = close_after
        self.playing = playing                             # () -> bool: is the caller still hearing HaanJi?
        self.stream_sid: str | None = None
        self.dtmf = ""
        self._pending_close: asyncio.Task | None = None

    async def send(self, ev: dict) -> None:
        """The `send` given to StreamSession."""
        kind = ev.get("type")
        if kind == "audio" and ev.get("audio_b64") and self.stream_sid:
            await self._ws_send({"event": "media", "streamSid": self.stream_sid, "media": {"payload": ev["audio_b64"]}})
            if ev.get("mark") is not None:   # Twilio echoes this once the audio before it has played
                await self._ws_send({"event": "mark", "streamSid": self.stream_sid, "mark": {"name": f"seq-{ev['mark']}"}})
        elif kind == "stop" and self.stream_sid:
            await self._ws_send({"event": "clear", "streamSid": self.stream_sid})   # drop audio already queued at the carrier
        elif kind == "ended":
            to_person = ev.get("outcome") == "transferred" and self._transfer is not None
            self._pending_close = asyncio.create_task(self._close_later(ev.get("summary", "") if to_person else None))

    @staticmethod
    def played(mark: dict) -> int | None:
        """The sentence mark in a `mark` event Twilio sent back, or None if it isn't one of ours."""
        name = str((mark or {}).get("name", ""))
        return int(name[4:]) if name.startswith("seq-") and name[4:].isdigit() else None

    async def _close_later(self, transfer_summary: str | None = None) -> None:
        waited = 0.0                             # let the last sentence finish before the line drops or moves
        while self.playing is not None and self.playing() and waited < LAST_WORDS_S:
            await asyncio.sleep(0.1)
            waited += 0.1
        await asyncio.sleep(self._close_after)
        if transfer_summary is not None:
            try:
                await self._transfer(transfer_summary)
                return                           # Twilio now runs the <Dial>; the stream ends by itself
            except Exception:                    # noqa: BLE001 - a failed transfer falls back to hanging up
                pass
        await self._hangup()

    def digit(self, d: str) -> str | None:
        """Collect keypad presses. Returns the full code on '#' or when long enough, else None."""
        if d == "#" or len(self.dtmf) + 1 >= MAX_DTMF:
            code = self.dtmf + (d if d.isdigit() else "")
            self.dtmf = ""
            return code if len(code) >= 4 else None
        if d.isdigit():
            self.dtmf += d
        return None

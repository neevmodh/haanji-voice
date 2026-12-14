"""#52: HaanJi counts as speaking until the audio has played, not until it was sent."""
import asyncio
import base64
from types import SimpleNamespace

from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession
from haanji.voice.telephony import TwilioBridge


class Tts:
    def __init__(self, nbytes=8000, codec="mulaw"):
        self.nbytes, self.codec = nbytes, codec

    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(b"x" * self.nbytes).decode(), codec=self.codec)


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def make(tts=None):
    rt = Runtime.create()
    e = rt.new_call(None)
    out, clock = [], Clock()

    async def send(m):
        out.append(m)
    return rt, out, clock, StreamSession(e, tts or Tts(), send, rt.ledger, clock=clock)


def marks(out):
    return [m["mark"] for m in out if m["type"] == "audio" and m.get("mark") is not None]


def test_speaking_stays_true_after_the_last_chunk_is_sent():
    async def go():
        rt, out, clock, s = make()
        await s.greet()
        return s, out
    s, out = asyncio.run(go())
    assert marks(out) and s.speaking          # everything sent, nothing acknowledged yet


def test_a_caller_talking_over_audio_that_is_still_playing_interrupts():
    async def go():
        rt, out, clock, s = make()
        await s.greet()
        out.clear()
        await s.on_partial("ruko ruko")
        return s, out
    s, out = asyncio.run(go())
    assert out == [{"type": "stop"}] and not s.speaking


def test_acknowledging_every_mark_ends_speaking():
    async def go():
        rt, out, clock, s = make()
        await s.greet()
        for m in marks(out)[:-1]:
            s.on_played(m)
        still = s.speaking
        s.on_played(marks(out)[-1])
        return still, s.speaking
    still, after = asyncio.run(go())
    assert still and not after


def test_played_all_clears_everything():
    async def go():
        rt, out, clock, s = make()
        await s.greet()
        s.on_played("all")
        return s.speaking
    assert asyncio.run(go()) is False


def test_a_lost_mark_heals_after_the_estimated_duration_plus_a_second():
    async def go():
        rt, out, clock, s = make(Tts(nbytes=16000))        # 2 s of mu-law at 8 kB/s per sentence
        await s.greet()
        n = len(marks(out))
        clock.t += 2 * n + 0.5
        early = s.speaking
        clock.t += 1.6
        return early, s.speaking
    early, late = asyncio.run(go())
    assert early and not late


def test_later_sentences_queue_behind_earlier_ones():
    async def go():
        rt, out, clock, s = make(Tts(nbytes=8000))         # 1 s each
        await s.greet()
        return len(marks(out)), s
    n, s = asyncio.run(go())
    assert n >= 1 and max(s._marks.values()) - min(s._marks.values()) >= (n - 1) * 1.0 - 1e-6


def test_barge_in_logs_how_many_sentences_were_cut():
    async def go():
        rt, out, clock, s = make()
        await s.greet()
        n = len(marks(out))
        await s.on_partial("ek minute")
        return rt, n
    rt, n = asyncio.run(go())
    cut = [ev["payload"]["value"] for ev in rt.ledger.events() if ev["payload"].get("name") == "tts_cancelled"]
    assert cut == [n] and n >= 1
    assert any(ev["payload"].get("name") == "barge_in_server_ms" for ev in rt.ledger.events())


def test_the_filler_is_not_tracked_as_speech():
    async def go():
        rt, out, clock, s = make()
        await s._filler()
        return s.speaking, out
    speaking, out = asyncio.run(go())
    assert not speaking and out and out[0].get("mark") is None


def test_text_only_fallback_has_no_mark():
    from haanji.voice.sarvam import SarvamError

    class Down:
        def synthesize(self, *a, **k):
            raise SarvamError("down")

    async def go():
        rt, out, clock, s = make(Down())
        await s.greet()
        return s.speaking
    assert asyncio.run(go()) is False


def test_twilio_gets_one_mark_per_sentence_and_the_echo_is_understood():
    sent = []

    async def ws_send(m):
        sent.append(m)

    async def hang():
        pass

    async def go():
        b = TwilioBridge(ws_send, hang)
        b.stream_sid = "MZ1"
        await b.send({"type": "audio", "audio_b64": "AAA", "codec": "mulaw", "mark": 7})
        return b
    b = asyncio.run(go())
    assert sent == [{"event": "media", "streamSid": "MZ1", "media": {"payload": "AAA"}},
                    {"event": "mark", "streamSid": "MZ1", "mark": {"name": "seq-7"}}]
    assert b.played({"name": "seq-7"}) == 7 and b.played({"name": "other"}) is None

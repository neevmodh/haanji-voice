"""Call manners the team asked for after a real phone call on 25 December 2026."""
import asyncio
import base64

from haanji.runtime import Runtime
from haanji.dialogue.engine import _HOLD_ON, _MY_OTHER, _several
from haanji.voice.sarvam import SarvamError
from haanji.voice.stream import StreamSession
from tests.test_stream import FakeTts, make


def test_several_requests_in_one_breath_with_the_card_change_last():
    got = _several("Card bhi block karna hai, balance batao, FD kab mature hogi aur EMI kitni hai")
    assert len(got) == 4 and "block" in got[-1]


def test_a_correction_or_a_condition_is_not_a_list():
    for text in ("balance nahi, EMI batao", "agar card block karoon aur balance dekhna ho", "balance batao", "balance aur balance"):
        assert _several(text) == ()


def test_ruko_is_only_ruko():
    assert _HOLD_ON.fullmatch("Ruko, ruko, ruko.") and _HOLD_ON.fullmatch("ek minute ji")
    assert not _HOLD_ON.fullmatch("ruko card block mat karo")


def test_the_other_account_is_not_someone_elses():
    assert _MY_OTHER.fullmatch("doosre account ka balance")
    assert not _MY_OTHER.fullmatch("doosre customer ke account ka balance") and not _MY_OTHER.fullmatch("mere bhai ka account")


def test_ruko_and_room_talk_while_waiting_for_digits():
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.handle("mera balance batao")
    assert "ruko" not in e.handle("ruko ruko").text.lower() and e.awaiting == "auth"
    assert not e.wants_speech("ruko")
    e.handle("bhai darwaza band karo zara")
    assert not e.wants_speech("arre woh gaadi hata do yaar")
    assert e.wants_speech("mere paas card nahi hai") and e.wants_speech("agent se baat karao") and e.wants_speech("4521")


def test_answers_do_not_end_with_anything_else():
    _, e, _, _ = make()
    assert "madad karoon" not in e.handle("senior citizen ke liye ek saal ka FD rate kya hai").text
    assert e._nothing_more("aur kuch nahi")


class Pieces(FakeTts):
    def __init__(self, breaks=False):
        super().__init__()
        self.breaks = breaks

    def pieces(self, text, lang, pace=None):
        def go():
            yield b"\xff" * 1600
            if self.breaks:
                raise SarvamError("dropped")
            yield b"\xfe" * 800
        return go()


def say(tts):
    async def go():
        _, e, out, _ = make()

        async def send(ev):
            out.append(ev)
        s = StreamSession(e, tts, send, tts_format={"codec": "mulaw", "sample_rate": 8000})
        await s._say("Aapka balance", "hinglish", track=True)
        return [m for m in out if m["type"] == "audio"], s
    return asyncio.run(go())


def test_a_phone_sentence_is_sent_while_it_is_made():
    audio, s = say(Pieces())
    assert [len(base64.b64decode(m["audio_b64"])) for m in audio] == [1600, 800]
    assert len(s._marks) == 1
    s.on_played(audio[-1]["mark"])
    assert not s.speaking


def test_a_broken_stream_says_the_whole_sentence_again():
    tts = Pieces(breaks=True)
    audio, _ = say(tts)
    assert tts.said == ["Aapka balance"] and len(audio) == 2

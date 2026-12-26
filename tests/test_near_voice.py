"""A television in the room is not the caller (heard on a web call, 26 December 2026)."""
import array
import math

from haanji.voice.near import GAP_PHONE_DB, KEEP_BLOCKS, NearVoice, level_db


def tone(db: float, ms: int) -> list[bytes]:
    a = 10 ** (db / 20) * 32768 * math.sqrt(2)
    block = array.array("h", (int(a * math.sin(i * 0.2)) for i in range(640))).tobytes()
    return [block] * (ms // 40)


def play(n: NearVoice, blocks: list[bytes]) -> float:
    """Share of these blocks that still carry sound."""
    out = [n(b) for b in blocks]
    return sum(any(o) for o in out) / len(out)


def test_level_is_measured_in_decibels():
    assert abs(level_db(tone(-22, 40)[0]) + 22) < 0.5
    assert level_db(b"") == -100.0


def test_a_quieter_voice_behind_the_caller_becomes_silence():
    n = NearVoice()
    assert play(n, tone(-22, 1200)) == 1.0
    play(n, tone(-36, 40 * KEEP_BLOCKS))                # the soft end of the caller's last word
    assert play(n, tone(-36, 12000)) == 0.0
    assert n.dropped > 100


def test_the_caller_is_heard_again_at_once_with_the_soft_start_of_the_word():
    n = NearVoice()
    play(n, tone(-22, 1200) + tone(-60, 2000))
    out = n(tone(-22, 40)[0])
    assert len(out) > 1280 and any(out)


def test_everything_passes_until_someone_has_spoken():
    assert play(NearVoice(), tone(-45, 200)) == 1.0


def test_a_caller_who_speaks_a_little_softer_is_still_heard():
    n = NearVoice()
    play(n, tone(-22, 1200) + tone(-60, 1000))
    assert play(n, tone(-29, 1200)) == 1.0


def test_one_shout_does_not_shut_the_caller_out():
    n = NearVoice()
    play(n, tone(-24, 1500) + tone(-10, 600) + tone(-60, 1000))
    assert play(n, tone(-24, 1200)) == 1.0


def test_a_caller_who_moves_away_is_let_in_again():
    n = NearVoice()
    play(n, tone(-22, 1200) + tone(-60, 1000))
    play(n, tone(-33, 12000))
    assert play(n, tone(-33, 1000)) == 1.0


def test_silence_keeps_its_length_so_the_end_of_a_turn_is_still_noticed():
    n = NearVoice()
    play(n, tone(-22, 1200) + tone(-60, 1000))
    assert len(n(tone(-60, 40)[0])) == 1280


def test_a_phone_line_sends_half_blocks_and_nothing_is_lost():
    n = NearVoice(GAP_PHONE_DB)
    whole = b"".join(tone(-25, 1200))
    out = b"".join(n(whole[i:i + 640]) for i in range(0, len(whole), 640))
    assert out == whole


def test_the_phone_is_gentler_with_a_soft_caller_and_still_drops_a_far_voice():
    web, phone = NearVoice(), NearVoice(GAP_PHONE_DB)
    for n in (web, phone):
        play(n, tone(-24, 1200) + tone(-60, 1000))
    assert play(web, tone(-35, 1000)) == 0.0 and play(phone, tone(-35, 1000)) == 1.0
    play(phone, tone(-42, 40 * KEEP_BLOCKS))
    assert play(phone, tone(-42, 4000)) == 0.0

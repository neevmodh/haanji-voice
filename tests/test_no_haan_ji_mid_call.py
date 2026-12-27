"""The caller asked for it (27 December 2026): HaanJi says the name in the welcome, not "haan ji" all through the call."""
import re

import pytest

from haanji.dialogue.chat import without_haan_ji
from haanji.dialogue.templates import T, say

HAAN_JI = re.compile(r"\bhaan ?ji\b|हाँ,? ?जी|हां,? ?जी|હા,? ?જી|(^|\s)हो जी", re.I)


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "mr", "gu"])
@pytest.mark.parametrize("key", ["filler", "filler_2", "filler_3", "opener", "opener_2", "opener_3"])
def test_no_waiting_line_or_opening_says_it(key, lang):
    assert not HAAN_JI.search(say(key, lang))


def test_no_reviewed_reply_says_it_except_as_the_name():
    found = [(k, t) for k, by in T.items() for t in by.values() if isinstance(t, str) and HAAN_JI.search(t.replace("HaanJi", ""))]
    assert found == []


@pytest.mark.parametrize("said, spoken", [
    ("Haanji, bilkul sahi keh rahi hain aap.", "Bilkul sahi keh rahi hain aap."),
    ("Haan ji, boliye.", "Boliye."),
    ("Achha! Ji haan, sun rahi hoon.", "Achha! sun rahi hoon."),
    ("हाँ जी, बोलिए।", "बोलिए।"),
    ("Main HaanJi hoon.", "Main HaanJi hoon."),
    ("HaanJi hoon main.", "HaanJi hoon main."),
    ("Haan, jitna chahein boliye.", "Haan, jitna chahein boliye."),
    ("Haanji.", "Haanji."),
])
def test_it_is_taken_out_of_what_the_model_writes(said, spoken):
    assert without_haan_ji(said) == spoken

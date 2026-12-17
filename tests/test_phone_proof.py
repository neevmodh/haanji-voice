"""Proof of real phone calls for a public repository: Twilio's record of each call, the turns, the speed, and no
customer data (names, card endings, reference numbers and phone numbers are masked)."""
import httpx

from haanji.voice.proof import mask, render_proof
from haanji.voice.telephony import place_call


def test_place_call_can_ask_twilio_to_record_the_whole_call():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(201, json={"sid": "CA1"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        place_call("AC1", "s", "+15550001111", "+919812345678", "https://h.example", client=c, record=True)
    body = dict(httpx.QueryParams(seen[0].content.decode()))
    assert body["Record"] == "true" and body["RecordingChannels"] == "dual"


def test_mask_hides_names_card_endings_references_and_phone_numbers_but_keeps_rates():
    t = mask("Dhanyavaad Anjali ji. Card ending 3257 blocked, reference BLK-88213. Call +919812345678. Rate 6.85 percent.",
             names={"Anjali", "Sharma"})
    assert "Anjali" not in t and "3257" not in t and "88213" not in t and "9812345678" not in t
    assert "6.85" in t and "[name] ji" in t


CALL = {"sid": "CA8dd74f44f8fc7ca8a96729ee2ec12fd1", "start_time": "Thu, 17 Dec 2026 18:01:05 +0000",
        "end_time": "Thu, 17 Dec 2026 18:02:29 +0000", "duration": "84", "status": "completed",
        "direction": "outbound-api", "to": "+919812345678"}
EVENTS = [
    {"ts": "2026-12-17T18:01:11+00:00", "event": "session_started", "payload": {"call_id": "CALL-1"}},
    {"ts": "2026-12-17T18:01:11+00:00", "event": "turn", "payload": {"call_id": "CALL-1", "role": "agent", "text": "Namaste!"}},
    {"ts": "2026-12-17T18:01:12+00:00", "event": "latency", "payload": {"call_id": "CALL-1", "first_audio_ms": 562}},
    {"ts": "2026-12-17T18:01:33+00:00", "event": "turn", "payload": {"call_id": "CALL-1", "role": "caller", "text": "mera card kho gaya"}},
    {"ts": "2026-12-17T18:02:05+00:00", "event": "turn", "payload": {"call_id": "CALL-1", "role": "agent", "text": "Dhanyavaad Anjali ji, card 3257"}},
    {"ts": "2026-12-17T18:02:05+00:00", "event": "latency", "payload": {"call_id": "CALL-1", "first_audio_ms": 284}},
    {"ts": "2026-12-17T18:02:05+00:00", "event": "otp_delivery", "payload": {"call_id": "CALL-1", "status": "sent"}},
]


def test_render_proof_lists_each_real_call_with_twilio_facts_turns_and_speed():
    md = render_proof([CALL], EVENTS, names={"Anjali"})
    assert "CA8dd74f" in md and "84 s" in md and "completed" in md
    assert "mera card kho gaya" in md and "[name] ji" in md
    assert "Anjali" not in md and "3257" not in md and "9812345678" not in md
    assert "423 ms" in md                                  # median of 562 and 284
    assert "SMS code sent" in md


def test_a_twilio_call_that_never_reached_haanji_is_listed_as_such():
    short = {**CALL, "sid": "CAffff", "start_time": "Thu, 17 Dec 2026 10:00:00 +0000",
             "end_time": "Thu, 17 Dec 2026 10:00:11 +0000", "duration": "11"}
    md = render_proof([short], EVENTS, names=set())
    assert "did not reach HaanJi" in md


def test_knowledge_answers_are_withheld_because_the_cards_are_private():
    ev = EVENTS + [{"ts": "2026-12-17T18:02:10+00:00", "event": "turn",
                    "payload": {"call_id": "CALL-1", "role": "agent", "move": "ANSWER", "citations": ["fd_rates"],
                                "text": "Senior citizens ko 1 saal ke FD par 6.85 percent milta hai"}},
                   {"ts": "2026-12-17T18:02:12+00:00", "event": "turn",
                    "payload": {"call_id": "CALL-1", "role": "agent", "move": "CLARIFY", "citations": [],
                                "text": "Vikaas ₹1,000 aur Platinum ₹25,000"}}]
    md = render_proof([CALL], ev, names=set())
    assert "6.85" not in md and "₹" not in md and "Platinum" not in md
    assert md.count("answer from an approved knowledge card") == 2

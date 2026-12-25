"""Replies that are not the asked-for answer, while HaanJi waits for card digits or a one-time code.
Found on the first real phone call (17 Dec 2026): every such reply got the same verification prompt, nine times."""
from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.llm_nlu import Understanding
from haanji.dialogue.nlu import Parse
from haanji.runtime import Runtime


def _call(lang_line="my debit card is lost, block it"):
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    r = e.handle(lang_line)
    assert e.awaiting == "auth", r.text
    return rt, c, e


def _keys(r):
    return [p.key for p in r.parts]


def _to_otp():
    rt, c, e = _call()
    r = e.handle(c["debit_card"]["last4"])
    assert e.awaiting == "otp", r.text
    return rt, c, e


def test_no_card_at_hand_offers_another_way_instead_of_asking_again():
    rt, c, e = _call()
    r = e.handle("I don't have my card with me right now")
    assert "verify_cant" in _keys(r) and e.awaiting == "offer_human"
    r = e.handle("yes please")
    assert r.move == "TRANSFER"


def test_hindi_no_card_at_hand():
    rt, c, e = _call("mera debit card kho gaya block karo")
    r = e.handle("abhi mere paas card nahi hai")
    assert "verify_cant" in _keys(r)


def test_asking_why_or_what_next_is_explained():
    rt, c, e = _call()
    r = e.handle("so what are the next steps?")
    assert "verify_why" in _keys(r) and e.awaiting == "auth"
    r = e.handle("any other option?")
    assert "verify_cant" in _keys(r) or "verify_why" in _keys(r)


def test_a_bare_yes_gets_a_short_nudge_and_never_the_same_sentence_twice_in_a_row():
    rt, c, e = _call()
    texts = [e.handle(w).text for w in ("yes", "okay", "haan ji")]
    assert all(a != b for a, b in zip(texts, texts[1:]))
    assert e.awaiting == "offer_human"          # after three non-answers a person is offered, not a fourth prompt


def test_a_product_question_while_verifying_is_answered_and_the_digits_still_count_later():
    rt, c, e = _call()
    r = e.handle("what is the FD rate for senior citizens for 1 year?")
    assert r.move == "ANSWER" and "verify_again" not in _keys(r) and e.awaiting is None
    assert e.handle(c["debit_card"]["last4"]).parts[0].key == "verify_ok"


def test_a_new_request_while_verifying_is_taken_with_the_digits_still_needed():
    rt, c, e = _call()
    r = e.handle("actually tell me my balance")
    assert e.awaiting == "auth" and e.pending["intent"] == "balance"


def test_no_code_received_sends_a_new_one():
    rt, c, e = _to_otp()
    first = rt.sms_outbox[e.s.call_id]
    r = e.handle("I didn't get any code")
    assert "otp_resent" in _keys(r) and e.awaiting == "otp"
    assert rt.sms_outbox[e.s.call_id] != first or len(e._turn_gate) and e._turn_gate[0]["call"] == "send_otp"


def test_a_bare_yes_while_waiting_for_the_code_explains_what_to_do():
    rt, c, e = _to_otp()
    r = e.handle("okay")
    assert "otp_wait" in _keys(r) and e.awaiting == "otp"


def test_yes_after_anything_else_invites_the_next_question():
    rt, c, e = _call()
    e2 = rt.new_call(c["mobile"])
    e2.greet()
    e2.handle("what is the FD rate for senior citizens for 1 year?")
    r = e2.handle("haan ji")
    assert "anything_else_yes" in _keys(r)


class _Model:
    """A stand-in language model: records what it was shown and answers one fixed intent."""
    def __init__(self, intent):
        self.intent, self.seen = intent, []

    def understand(self, text, ctx):
        self.seen.append((text, ctx))
        return Understanding(Parse(self.intent, {}, 0.9, "en"), 0.9)


def test_the_model_reads_replies_the_rules_cannot_and_never_sees_digits():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"])
    m = _Model("cant_verify")
    e = rt.new_call(c["mobile"], fallback=m)
    e.greet()
    e.handle("my debit card is lost, block it")
    r = e.handle("it's sitting in the drawer at home, 12 km away")
    assert "verify_cant" in _keys(r)
    text, ctx = m.seen[-1]
    assert ctx.awaiting == "auth" and not any(ch.isdigit() for ch in text)


def test_the_model_cannot_pick_an_action_while_verifying():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"])
    e = rt.new_call(c["mobile"], fallback=_Model("unblock_card"))
    e.greet()
    e.handle("my debit card is lost, block it")
    r = e.handle("hmm the thing over there")
    assert e.awaiting in ("auth", "offer_human") and r.move != "ACT"


def test_wanting_to_open_an_account_gets_how_to_and_an_offer_to_connect_not_a_balance_table():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(iter(rt.bank._customers.values()))
    e = rt.new_call(c["mobile"])
    e.greet()
    r = e.handle("Mujhe apna savings account kholna hai, yahi bank mein.")
    assert "offer_open" in _keys(r) and e.awaiting == "offer_human"
    assert e.handle("haan").move == "TRANSFER"


def test_common_english_ways_of_saying_yes_are_a_yes_and_negated_ones_are_not():
    from haanji.gate.consent import Answer, classify
    for w in ("Absolutely.", "Definitely", "of course", "Certainly!", "alright", "all right", "yes please"):
        assert classify(w) == Answer.YES, w
    for w in ("absolutely not", "definitely not", "of course not"):
        assert classify(w) != Answer.YES, w


def test_absolutely_accepts_the_offer_of_a_person():
    rt, c, e = _call()
    e.handle("Actually I don't know my last four digits")
    assert e.awaiting == "offer_human"
    assert e.handle("Absolutely.").move == "TRANSFER"


def test_yes_right_after_the_greeting_invites_the_question():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    r = e.handle("Yes.")
    assert "anything_else_yes" in _keys(r)

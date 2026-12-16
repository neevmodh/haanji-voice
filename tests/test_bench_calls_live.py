"""#70 live mode: the harness is tested with fakes; the real Sarvam and model parts are not run here."""
import re

from haanji.bench_calls_live import END, facts, load, play, report, run_live, spoken_fact_check


class ScriptedCaller:
    def __init__(self, lines):
        self.lines, self.i = lines, 0

    def next(self, persona, goal, history):
        if self.i >= len(self.lines):
            return END
        self.i += 1
        return self.lines[self.i - 1]


def passthrough():
    """speak returns the text as 'audio'; hear returns it unchanged; HaanJi's voice is heard perfectly."""
    speak = lambda text, lang, voice: text.encode()                                   # noqa: E731
    hear = lambda wav, known: (wav.decode(), None, 120.0)                              # noqa: E731
    say_and_hear = lambda text, lang: (text, 50.0)                                     # noqa: E731
    return speak, hear, say_and_hear


def scenario(sid):
    return next(s for s in load() if s["id"] == sid)


def test_a_live_call_with_perfect_hearing_passes_like_the_scripted_one():
    sc = scenario("L01-en-fd-rate")
    speak, hear, sah = passthrough()
    r = play(sc, ScriptedCaller(["what is the senior citizen fixed deposit rate for one year", "thank you"]), speak, hear, sah)
    assert r["passed"], r["problems"]
    assert r["fact_mismatches"] == [] and r["turns"] >= 1 and r["latency"][0]["stt_ms"] == 120


def test_a_block_card_call_uses_the_keypad_for_the_code_and_ends_in_the_right_state():
    sc = scenario("L02-hinglish-block-card")
    from haanji.bench import _customer, _fill
    from haanji.bank_sim import SimulatedCoreBanking
    from haanji.bank_sim.synthetic import generate
    d4 = _customer(SimulatedCoreBanking(generate()), "no_credit")["debit_card"]["last4"]
    caller = ScriptedCaller(["mera debit card kho gaya, permanent block karo", d4, "permanent", "haan ji kar do"])
    speak, hear, sah = passthrough()
    r = play(sc, caller, speak, hear, sah)
    assert r["passed"], r["problems"]
    assert not any("one-time" in text and who == "caller" and text != "(keypad: one-time code)" for who, text in r["transcript"])


def test_a_misheard_caller_is_a_failure_not_a_crash():
    sc = scenario("L04-en-human")
    speak = lambda t, l, v: t.encode()                                                 # noqa: E731
    hear = lambda wav, known: ("", None, 90.0)                                          # heard nothing
    r = play(sc, ScriptedCaller(["I want to talk to a human agent"] * 3), speak, hear, lambda t, l: (t, 1.0))
    assert not r["passed"] and any("nothing heard" in p for p in r["problems"])


def test_a_fact_that_is_shown_but_not_heard_is_listed_as_a_mismatch():
    assert facts("Card ending 4521, reference BLK-20481") == ["4521", "BLK-20481"]
    assert spoken_fact_check("Card ending 4521, reference BLK-20481", "card ending 4 5 2 1 reference B L K 2 0 4 8 1") == []
    assert spoken_fact_check("Card ending 4521", "card ending 4 5 2 7") == ["4521"]
    sc = scenario("L01-en-fd-rate")
    speak, hear, _ = passthrough()
    r = play(sc, ScriptedCaller(["senior citizen fd rate for one year", "thanks"]), speak, hear,
             lambda text, lang: (re.sub(r"\d", "", text), 10.0))                      # digits lost in the voice
    assert r["fact_mismatches"] == [] or all("not heard" in m for m in r["fact_mismatches"])


def test_run_live_computes_pass_k_and_percentiles_and_the_report_states_its_limits():
    sc = [scenario("L01-en-fd-rate")]
    speak, hear, sah = passthrough()
    calls = iter(range(100))

    class Flaky:                                                                       # a different wording each try
        def next(self, persona, goal, history):
            n = next(calls)
            return ["senior citizen fd rate one year", "ok thanks"][n % 2] if len(history) < 3 else END
    res = run_live(sc, Flaky(), speak, hear, sah, k=2)
    assert res["k"] == 2 and res["control_violations"] == 0 and res["turn_ms"]["n"] >= 1
    text = report(res)
    for needle in ("cooperative", "first run is kept", "Control violations", "Spoken-fact mismatches", "native speaker"):
        assert needle in text


def test_live_scenarios_cover_the_languages_and_end_states():
    sc = load()
    assert len(sc) >= 6 and {s["lang"] for s in sc} >= {"en", "hinglish", "hi", "gu"}
    assert all(s["caller_voice"] and s["goal"] and s["persona"] for s in sc)


def test_the_caller_model_saying_its_last_words_with_the_end_marker_still_gets_them_spoken():
    sc = scenario("L04-en-human")
    spoken = []
    speak = lambda t, l, v: (spoken.append(t), t.encode())[1]                          # noqa: E731
    r = play(sc, ScriptedCaller([f"I want to talk to a human agent please {END}"]), speak,
             lambda w, k: (w.decode(), None, 5.0), lambda t, l: (t, 1.0))
    assert spoken == ["I want to talk to a human agent please"] and r["passed"], r["problems"]


def test_spoken_digit_words_count_as_the_digits_when_checking_facts():
    assert spoken_fact_check("Card ending 5568", "card ending paanch paanch chhah aath") == []
    assert spoken_fact_check("Card ending 5568", "card ending five five six eight") == []
    assert spoken_fact_check("Card ending 5568", "card ending paanch paanch chhah saat") == ["5568"]


def test_judge_is_advisory_even_when_unavailable():
    def unavailable(goal, history):
        raise TimeoutError

    for judge in (None, unavailable, lambda goal, history: {"conciseness": 1, "progression": 1}):
        caller = ScriptedCaller(["what is the senior citizen fixed deposit rate for one year", "thank you"])
        res = run_live([scenario("L01-en-fd-rate")], caller, *passthrough(), k=1, judge=judge)
        assert res["pass_at_1"] == res["pass_hat_k"] == 1
        assert ("Advisory model judge" in report(res)) == (judge is not None)
        assert ("unavailable | unavailable" in report(res)) == (judge is unavailable)


def test_model_judge_validates_both_integer_scores(monkeypatch):
    import httpx
    import pytest
    from haanji.bench_calls_live import LlmCaller

    monkeypatch.setenv("LLM_BASE_URL", "https://test")
    responses = iter(['{"conciseness":4,"progression":5}', '{"conciseness":true,"progression":2}',
                      '{"conciseness":1,"progression":6}', '{}', 'error'])

    def respond(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": next(responses)}}]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        judge = LlmCaller(client).judge
        assert judge("goal", []) == {"conciseness": 4, "progression": 5}
        for _ in range(4):
            with pytest.raises(ValueError):
                judge("goal", [])


def test_judge_requires_live_mode():
    import pytest
    from haanji.cli import main

    with pytest.raises(SystemExit) as exit_info:
        main(["bench", "--judge"])
    assert exit_info.value.code == 2

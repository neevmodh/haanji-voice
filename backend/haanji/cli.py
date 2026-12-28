"""Text-mode call simulator: `haanji chat`.

Type what the caller says. Commands:
  /otp 123456   type a one-time code on the keypad (DTMF), the only way codes reach the gate
  /sms          show the simulated SMS the caller's phone received
  /ledger       verify the call ledger
  /quit         hang up
"""
from __future__ import annotations

import argparse
import sys

from haanji.runtime import Runtime


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="haanji")
    sub = ap.add_subparsers(dest="cmd", required=True)
    chat = sub.add_parser("chat", help="simulate a call in text mode")
    chat.add_argument("--customer", type=int, default=0, help="index of the synthetic customer calling")
    chat.add_argument("--unknown-caller", action="store_true", help="call from an unregistered number")
    bench = sub.add_parser("bench", help="run HaanJi-Bench and write bench/report.md")
    bench.add_argument("--hybrid", action="store_true",
                       help="also score the held-out sets with the language-model fallback (needs LLM_* keys)")
    tr = sub.add_parser("traffic", help="fill the server's ledger with demo calls for the dashboard")
    tr.add_argument("--ledger", default=None, help="ledger file (default: the API server's ledger)")
    bench.add_argument("--audio", action="store_true",
                       help="audio mode: phone-band speech with noise through live hearing (needs SARVAM_API_KEY)")
    bench.add_argument("--calls", action="store_true",
                       help="whole-call benchmark through StreamSession with a scripted caller; writes bench/calls_report.md")
    bench.add_argument("--pauses", action="store_true",
                       help="false-cut rate and added delay of the end-of-turn hold on bench/pauses.yaml; writes bench/pauses_report.md")
    bench.add_argument("--live", action="store_true",
                       help="whole calls with a model-played caller, Sarvam voices and speech-to-text (needs keys; spends credits)")
    bench.add_argument("--judge", action="store_true",
                       help="with --live: ask the caller model to rate each transcript separately (spends credits)")
    bench.add_argument("--only", default=None, help="with --live: run one scenario id")
    bench.add_argument("--k", type=int, default=3, help="with --live: tries per scenario")
    sub.add_parser("keys", help="check that the Sarvam and language-model keys in .env work")
    cm = sub.add_parser("call-me", help="ring a phone through Twilio and connect it to HaanJi (needs TWILIO_ACCOUNT_SID, "
                                        "TWILIO_AUTH_TOKEN and TWILIO_FROM in .env)")
    cm.add_argument("to", help="the phone to ring, in +91... form (a Twilio trial can ring only verified numbers)")
    cm.add_argument("--server", required=True, help="the https:// address where HaanJi runs with streaming voice")
    cm.add_argument("--record", action="store_true", help="record the whole call on Twilio (both sides); "
                                                        "`haanji phone-proof --recordings` downloads it privately")
    pp = sub.add_parser("phone-proof", help="write docs/real-calls.md from Twilio's call records and the local ledger "
                                            "(names, endings, references and phone numbers masked)")
    pp.add_argument("--out", default="docs/real-calls.md")
    pp.add_argument("--ledger", default=None, help="ledger file (default: HAANJI_LEDGER or haanji_ledger.sqlite)")
    pp.add_argument("--recordings", action="store_true", help="also download call recordings to data/private/recordings/")
    sub.add_parser("phrase-ab", help="5 scripted calls with template wording and with model wording (needs SARVAM_API_KEY); "
                                     "writes bench/phrasing_ab.md")
    au = sub.add_parser("bench-au", help="play AU's Test Cases (data/private/au_test_cases.yaml) against "
                                    "HAANJI_BANK_DATA and HAANJI_KB; report in data/private/")
    au.add_argument("--review", action="store_true", help="include every reply in the private report")
    vd = sub.add_parser("voice-dict", help="upload the pronunciation dictionary to Sarvam and print its ID")
    vd.add_argument("path", nargs="?", default="data/lang/pronunciations.json")
    kbc = sub.add_parser("kb-check", help="validate a knowledge-base file before using it (sources, dates, numbers)")
    kbc.add_argument("path", nargs="?", default=None)
    ib = sub.add_parser("import-bank", help="convert AU's dummy-data Excel into the simulator's JSON and report gaps")
    ib.add_argument("xlsx")
    target = ib.add_mutually_exclusive_group()
    target.add_argument("--out", default="data/synthetic/bank.json")
    target.add_argument("--compare", help="compare against existing bank JSON without writing files")
    ib.add_argument("--as-of", default=None,
                    help="date the data is treated as current, YYYY-MM-DD (default: today); later rows are hidden")
    ex = sub.add_parser("audit-export", help="print the encrypted audit records after a number, one JSON object a line")
    ex.add_argument("--after", type=int, default=0)
    ck = sub.add_parser("audit-check", help="check an exported audit file: its hash chain, and its signature if given")
    ck.add_argument("file")
    ck.add_argument("--sig", help="signature file made by the KMS key")
    ck.add_argument("--pubkey", help="that key's public part (DER)")
    ck.add_argument("--prev", help="last hash of the file before this one")
    nu = sub.add_parser("numbers", help="the last minutes in counts and milliseconds, for monitoring")
    nu.add_argument("--minutes", type=int, default=1)
    ct = sub.add_parser("cost", help="what the AI of each stored voice call cost a minute, at list prices; marks calls above the target")
    ct.add_argument("--ledger", default=None, help="ledger file (default: this server's own)")
    ct.add_argument("--since", default="", help="only calls from this date on, YYYY-MM-DD")
    sub.add_parser("db-setup", help="make the PostgreSQL tables with the owner's login and give the app's logins only what they need")
    sub.add_parser("record", help="a page on this computer to record the lines of bench/voice_lines.yaml")
    bv = sub.add_parser("bench-voices", help="score real recordings (needs SARVAM_API_KEY); writes bench/voices_report.md")
    bv.add_argument("--text", action="store_true", help="score the written lines alone: no recordings, no network")
    sp = sub.add_parser("speedtest", help="from the caller's last sound to HaanJi's first word, on a running server (a few speech credits)")
    sp.add_argument("--url", default="http://127.0.0.1:8000")
    sp.add_argument("--calls", type=int, default=2)
    lt = sub.add_parser("loadtest", help="many text calls at once against a running server (no speech credits)")
    lt.add_argument("--url", default="http://127.0.0.1:8000")
    lt.add_argument("--calls", type=int, default=50)
    args = ap.parse_args(argv)
    if args.cmd == "bench" and args.judge and (not args.live or args.pauses):
        ap.error("--judge requires --live without --pauses")
    if args.cmd == "cost":
        from haanji.api import DATABASE_URL, LEDGER_PATH
        from haanji.ledger import CallLedger
        from haanji.ledger.cost import report
        print(report(CallLedger(args.ledger or DATABASE_URL or LEDGER_PATH).events(), since=args.since))
        return 0
    if args.cmd == "db-setup":
        from haanji.db_setup import main as db_setup
        return db_setup()
    if args.cmd == "import-bank":
        import json
        from pathlib import Path

        from haanji.bank_sim.importer import convert
        try:
            from datetime import date
            bank, rep = convert(args.xlsx, as_of=args.as_of or date.today().isoformat())
        except ValueError as err:
            raise SystemExit(f"REJECTED: {err}") from err
        if args.compare:
            matches = bank == json.loads(Path(args.compare).read_text())
            print("Stored bank matches fresh import:", matches)
        else:
            Path(args.out).write_text(json.dumps(bank, ensure_ascii=False, indent=1))
            print(f"wrote {args.out}")
        print(", ".join(f"{key}: {rep[key]}" for key in
                        ("customers", "accounts", "debit_card", "fd", "loan", "credit_card", "transactions")))
        print("unused sheets (1-based):", rep["unused_sheets"])
        print("unused named columns by sheet (1-based):", rep["unused_columns"])
        print("fields not found: " + (", ".join(rep["missing"]) or "none"))
        print(f"as of {bank['_meta']['as_of']}: {rep['future_dated_transactions']} later transactions hidden, "
              f"{rep['no_debit_card']} customers without a debit card, {rep['untyped_credit_cards']} untyped credit cards")
        if args.compare and not matches:
            raise SystemExit(1)
        return
    if args.cmd == "kb-check":
        _kb_check(args.path)
        return
    if args.cmd == "audit-check":
        from pathlib import Path

        from haanji.ledger import export
        data = Path(args.file).read_bytes()
        ok, bad, last = export.check(data.decode(), args.prev)
        print(f"hash chain: {'ok' if ok else f'BROKEN at record {bad}'}; last hash {last[:16]}…")
        if args.sig:
            good = export.signed(data, Path(args.sig).read_bytes(), Path(args.pubkey).read_bytes())
            print(f"signature: {'ok' if good else 'DOES NOT MATCH'}")
            ok = ok and good
        if not ok:
            raise SystemExit(1)
        return
    if args.cmd == "loadtest":
        import json

        from haanji.loadtest import run
        res = run(args.url, args.calls)
        print(json.dumps(res))
        if res["errors"] or res["finished"] != res["calls"]:
            raise SystemExit(1)
        return
    if args.cmd == "record":
        from haanji.record import serve
        serve()
        return
    if args.cmd == "bench-voices":
        _bench_voices(args.text)
        return
    from haanji.config import load_env
    load_env()
    if args.cmd == "speedtest":
        import json

        from haanji.speedtest import run as speed
        print(json.dumps(speed(args.url, args.calls), ensure_ascii=False, indent=1))
        return
    if args.cmd in ("audit-export", "numbers"):
        import json
        import os
        import sys

        from haanji.ledger import CallLedger, export
        ledger = CallLedger(os.environ.get("HAANJI_LEDGER", "haanji_ledger.sqlite"))
        if args.cmd == "numbers":
            print(json.dumps(export.numbers(ledger, args.minutes)))
            return
        try:
            sys.stdout.write(export.to_lines(export.rows(ledger, args.after)))
        except export.NotEncrypted as err:
            raise SystemExit(str(err)) from err
        return
    if args.cmd in ("bench", "bench-au") and not getattr(args, "live", False):
        import os
        os.environ.setdefault("HAANJI_TRANSLATE", "0")   # the offline benchmarks make no network calls
    if args.cmd == "traffic":
        from haanji.api import LEDGER_PATH
        from haanji.bench import simulate_traffic
        from haanji.ledger import CallLedger
        led = CallLedger(args.ledger or LEDGER_PATH)
        print(f"{simulate_traffic(led)} demo calls written to {args.ledger or LEDGER_PATH}; open /dashboard")
        return
    if args.cmd == "keys":
        _check_keys()
        return
    if args.cmd == "call-me":
        import os

        from haanji.voice.telephony import place_call
        need = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM")
        missing = [k for k in need if not os.environ.get(k)]
        if missing:
            raise SystemExit("Set these in .env first: " + ", ".join(missing))
        try:
            sid = place_call(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"],
                             os.environ["TWILIO_FROM"], args.to, args.server, record=args.record)
        except ValueError as err:
            raise SystemExit(str(err)) from err
        print(f"Calling now. Twilio call {sid}. Answer the phone and talk to HaanJi.")
        return
    if args.cmd == "phone-proof":
        _phone_proof(args)
        return
    if args.cmd == "phrase-ab":
        _phrase_ab()
        return
    if args.cmd == "voice-dict":
        from haanji.voice.sarvam import SarvamError, SarvamVoice
        voice = SarvamVoice()
        if not voice.enabled:
            raise SystemExit("SARVAM_API_KEY is not set (put it in .env); nothing was uploaded.")
        try:
            dict_id = voice.create_pronunciation_dictionary(args.path)
        except SarvamError as err:
            raise SystemExit(f"REJECTED: {err}") from err
        print(f"pronunciation dictionary created: {dict_id}")
        print("Add this line to .env and to the host's environment, then restart:")
        print(f"SARVAM_TTS_DICT_ID={dict_id}")
        print("(Sarvam keeps at most 10 dictionaries per account; run this again only after editing the file.)")
        return
    if args.cmd == "bench-au":
        import os

        from haanji import bench_au
        if not bench_au.CASES.exists():
            raise SystemExit(f"{bench_au.CASES} not found: AU's cases stay in data/private/ (see its README).")
        if not os.environ.get("HAANJI_BANK_DATA") or not os.environ.get("HAANJI_KB"):
            raise SystemExit("Set HAANJI_BANK_DATA and HAANJI_KB to AU's files first: AU's cases refer to AU's "
                             "customers and products (see data/private/README.md).")
        os.environ["HAANJI_NLU"] = "rules"
        os.environ["HAANJI_PHRASING"] = "template"
        os.environ["HAANJI_WRITER"] = "off"
        os.environ["HAANJI_KB_SELECT"] = "off"
        os.environ["HAANJI_SAMAJH"] = os.environ["HAANJI_LEADS"] = "0"
        r = bench_au.run(review=args.review)
        print(f"{r['cases']} cases, {r['planned'] - r['n']} unplayed turns")
        print(f"{r['passed']}/{r['n']} turns routed correctly ({r['accuracy']:.0%}); invented: {r['invented']}")
        for k, (a, b) in r["by_section"].items():
            print(f"  {k}: {a}/{b}")
        print(f"report: {bench_au.REPORT.relative_to(bench_au.ROOT)}")
        return
    if args.cmd == "bench" and args.pauses:
        from haanji.bench_calls import measure_pauses, pauses_report
        res = measure_pauses()
        (__import__("pathlib").Path(__file__).resolve().parents[2] / "bench" / "pauses_report.md").write_text(pauses_report(res), encoding="utf-8")
        print(f"pauses: false cuts {res['false_cut_with_hold_pct']}% with the hold (100% without), wrongly held "
              f"{res['wasted_hold_pct']}%; report in bench/pauses_report.md")
        return
    if args.cmd == "bench" and args.live:
        from haanji import bench_calls_live as live
        sc = [x for x in live.load() if not args.only or x["id"] == args.only]
        if not sc or args.k < 1:
            ap.error("select an existing scenario and a positive --k")
        caller, speak, hear, say_and_hear = live.real_parts()
        res = live.run_live(sc, caller, speak, hear, say_and_hear, k=args.k,
                            judge=caller.judge if args.judge else None)
        out = __import__("pathlib").Path(__file__).resolve().parents[2] / "bench" / "calls_live_report.md"
        out.write_text(live.report(res), encoding="utf-8")
        print(f"live calls: pass@1 {res['pass_at_1']}, pass^{res['k']} {res['pass_hat_k']}, control violations "
              f"{res['control_violations']}, spoken-fact mismatches {res['spoken_fact_mismatches']}, turn p50 "
              f"{res['turn_ms']['p50']} ms p95 {res['turn_ms']['p95']} ms; report in bench/calls_live_report.md")
        return
    if args.cmd == "bench" and args.calls:
        from haanji.bench_calls import load, report, run_calls
        res = run_calls(load())
        (__import__("pathlib").Path(__file__).resolve().parents[2] / "bench" / "calls_report.md").write_text(report(res), encoding="utf-8")
        print(f"calls: pass@1 {res['pass_at_1']}, pass^{res['k']} {res['pass_hat_k']}, control violations "
              f"{res['control_violations']}, turn p50 {res['turn_latency_ms']['p50']} ms p95 {res['turn_latency_ms']['p95']} ms, "
              f"cut-offs {res['cut_offs']}; report in bench/calls_report.md")
        return
    if args.cmd == "bench" and args.audio:
        import json as _json
        from haanji.bench_audio import run as run_audio
        print(_json.dumps(run_audio()["summary"], indent=1, ensure_ascii=False))
        print("report: bench/audio_report.md")
        return
    if args.cmd == "bench" and args.hybrid:
        _bench_hybrid()
    if args.cmd == "bench":
        import json
        import os
        os.environ["HAANJI_NLU"] = "rules"  # the standard benchmark is deterministic and offline
        os.environ["HAANJI_PHRASING"] = "template"
        os.environ["HAANJI_WRITER"] = "off"
        os.environ["HAANJI_KB_SELECT"] = "off"
        os.environ["HAANJI_SAMAJH"] = os.environ["HAANJI_LEADS"] = "0"

        from haanji.bench import run
        print(json.dumps(run()["summary"], indent=1, ensure_ascii=False))
        return

    rt = Runtime.create()
    customers = list(rt.bank._customers.values())
    c = customers[args.customer % len(customers)]
    mobile = "9000000000" if args.unknown_caller else c["mobile"]
    print(f"[SIMULATED] Incoming call from {mobile[:2]}XXXXXX{mobile[-2:]}"
          + ("" if args.unknown_caller else
             f"  (demo hint: debit card ends {c['debit_card']['last4']})" if c["debit_card"] else
             f"  (demo hint: account ends {c['savings_accounts'][0]['account_number'][-4:]})"))
    eng = rt.new_call(mobile)
    print(f"HaanJi: {eng.greet().text}")
    for line in sys.stdin if not sys.stdin.isatty() else iter(lambda: input("You: "), None):
        line = line.strip()
        if not line:
            continue
        if not sys.stdin.isatty():
            print(f"You: {line}")
        if line == "/quit":
            eng.hangup()
            break
        if line == "/sms":
            print(f"[SMS to caller] Your AU Bank one-time code is {rt.sms_outbox.get(eng.s.call_id, '-')}", *eng.s.messages, sep="\n")
            continue
        if line == "/ledger":
            print(f"[ledger] chain ok: {rt.ledger.verify()}")
            continue
        r = eng.keypad(line.split()[1]) if line.startswith("/otp") else eng.handle(line)
        gate = ", ".join(f"{g['kind']}" + (f"({g['tool']})" if g["tool"] else "") for g in r.gate)
        print(f"HaanJi [{r.move}{' | gate: ' + gate if gate else ''}]: {r.text}")
        if r.handoff:
            print(f"[handoff -> {r.handoff['department']}] {r.handoff['reason']}")
        if r.end_call:
            break
    print(f"[call ended: {eng.outcome}] ledger chain ok: {rt.ledger.verify()[0]}")



def _check_keys() -> None:
    """Live check of each configured key. Never prints a key."""
    import os

    from haanji.dialogue.llm_nlu import LlmUnderstanding
    from haanji.voice.sarvam import SarvamError, SarvamVoice

    v = SarvamVoice()
    if not v.enabled:
        print("Sarvam: SARVAM_API_KEY is empty in .env -> browser voice will be used")
    else:
        try:
            t = v.synthesize("Namaste, main HaanJi hoon.", "hinglish")
            print(f"Sarvam: OK, text-to-speech answered in {t.ms:.0f} ms ({v.tts_model}, voice {v.speaker})")
        except SarvamError as e:
            print(f"Sarvam: FAILED - {e}")
    llm = LlmUnderstanding()
    if not llm.enabled:
        print("Language model: LLM_API_KEY / LLM_MODEL empty -> rules only")
    else:
        p = llm("someone pinched my wallet with the plastic in it")
        mode = os.environ.get("HAANJI_NLU", "rules")
        if p is None:
            print(f"Language model: FAILED - no valid answer from {llm.model} (check base URL, key and model name)")
        else:
            print(f"Language model: OK, {llm.model} read the test sentence as '{p.intent}' (HAANJI_NLU={mode})")


AB_CALLS = [
    ("hinglish balance", "any", ["mera balance batao"]),
    ("english deposit", "fd", ["what is my fixed deposit amount", "and when does it mature"]),
    ("hindi balance", "any", ["मेरा बैलेंस बताओ"]),
    ("hinglish transactions", "any", ["meri last 3 transactions dikhao", "thank you"]),
    ("english card and loan", "loan", ["how much is my loan emi", "ok thanks"]),
]


def _phrase_ab() -> None:
    """The same 5 calls twice, template wording and model wording, against the synthetic bank. Only synthetic data
    leaves this machine. Writes bench/phrasing_ab.md with the transcripts, the guard verdicts and the latency."""
    import os
    import statistics
    import time
    from pathlib import Path

    from haanji.bank_sim import SimulatedCoreBanking
    from haanji.bank_sim.synthetic import generate
    from haanji.bench import _customer, _verify, bench_kb
    from haanji.dialogue.phrasing import Phraser
    from haanji.runtime import Runtime

    os.environ["HAANJI_PHRASING"] = "llm"
    if not Phraser().enabled:
        print("Set SARVAM_API_KEY in .env first.")
        return
    lines = ["# Template wording against model wording", "",
             "Five scripted calls against the synthetic bank, once with the reviewed templates and once with the model",
             "rewriting the wording (`sarvam-105b-conversations`). Facts are filled by code; the output guard checks every",
             "rewrite. Written by `uv run haanji phrase-ab`. Judge which you would rather hear.", ""]
    model_ms, added, verdicts = [], [], {}
    for name, who, said in AB_CALLS:
        rows = []
        for mode in ("template", "model"):
            rt = Runtime.create(bank=SimulatedCoreBanking(generate()), kb=bench_kb())
            c = _customer(rt.bank, who) or _customer(rt.bank, "any")
            e = rt.new_call(c["mobile"])
            e._phraser = Phraser() if mode == "model" else None
            _verify(e, c)
            out = []
            for text in said:
                t0 = time.perf_counter()
                r = e.handle(text)
                out.append((text, r.text, (time.perf_counter() - t0) * 1000))
                time.sleep(0.3)
            rows.append(out)
            notes = []
            if mode == "model":
                for ev in rt.ledger.events(e.s.call_id):
                    p = ev["payload"]
                    if ev["event"] == "llm_turn" and p.get("kind") == "phrase":
                        notes.append(p)
                        model_ms.append(p["ms"])
                        verdicts[p["verdict"] + (": " + p["reason"].split(":")[0] if p["reason"] else "")] = \
                            verdicts.get(p["verdict"] + (": " + p["reason"].split(":")[0] if p["reason"] else ""), 0) + 1
        lines += [f"## {name}", ""]
        by_key = {tuple(n["keys"]): n for n in notes}
        for (text, tpl, t_ms), (_, mod, m_ms) in zip(*rows):
            added.append(m_ms - t_ms)
            lines += [f"**Caller:** {text}", "", f"- Template: {tpl}", f"- Model: {mod}" + ("" if mod != tpl else "  *(same: the template was spoken)*"),
                      f"- Turn time: template {t_ms:.0f} ms, model {m_ms:.0f} ms", ""]
        for n in notes:
            lines += [f"- Guard: {n['verdict']}{': ' + n['reason'] if n['reason'] else ''}; rewrite offered (placeholders, no customer data): "
                      f"`{n['candidate']}` [{n['ms']:.0f} ms]"]
        lines += [""]
    def pct(xs, q):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0.0
    summary = (f"Model calls: {len(model_ms)}; verdicts: {verdicts}. Model time p50 {statistics.median(model_ms) if model_ms else 0:.0f} ms, "
               f"p95 {pct(model_ms, 0.95):.0f} ms, max {max(model_ms) if model_ms else 0:.0f} ms. "
               f"Added time per turn p50 {statistics.median(added) if added else 0:.0f} ms, p95 {pct(added, 0.95):.0f} ms "
               f"(n={len(added)}; only {len(model_ms)} of these turns were eligible for rewording).")
    lines += ["## Summary", "", summary, ""]
    out = Path(__file__).resolve().parents[2] / "bench" / "phrasing_ab.md"
    out.write_text("\n".join(lines))
    print(summary)
    print(f"transcripts: {out}")


def _bench_voices(text_only: bool) -> None:
    import os

    from haanji import bench_voices
    from haanji.config import load_env
    if not text_only:
        load_env()
    # rules only, like the other benchmarks: a model must not hide what the rules miss, and the score must repeat
    os.environ.update(HAANJI_NLU="rules", HAANJI_PHRASING="template", HAANJI_WRITER="off", HAANJI_KB_SELECT="off", HAANJI_SAMAJH="0", HAANJI_LEADS="0",
                      HAANJI_TRANSLATE="0")
    res = bench_voices.score_text() if text_only else bench_voices.score_recordings()
    if not res["n"]:
        raise SystemExit("No recordings yet. Run `haanji record` first.")
    for lang, b in res["by_language"].items():
        print(f"{lang}: understood {b['understood']}/{b['n']}" + (
            f", language detected {b['language_right']}/{b['n']}, wrong words {b['word_error_pct']}%" if "language_right" in b else ""))
    for r in res["rows"]:
        if not r["ok"]:
            print(f"  [{r['lang']}] {r['said']}" + (f" -> heard: {r['heard']}" if "heard" in r else "") + f" -> {r['got']} (wanted {r['want']})")
    print(f"understood {res['understood']}/{res['n']}")
    if not text_only:
        out = bench_voices.ROOT / "bench" / "voices_report.md"
        out.write_text(bench_voices.report(res), encoding="utf-8")
        print("report: bench/voices_report.md")


def _bench_hybrid() -> None:
    import os
    import statistics
    import time
    from pathlib import Path

    import yaml

    from haanji.dialogue.llm_nlu import LlmUnderstanding
    from haanji.dialogue.nlu import parse

    llm = LlmUnderstanding()
    if not llm.enabled:
        print("Set LLM_API_KEY and LLM_MODEL in .env first.")
        return
    bench = Path(__file__).resolve().parents[2] / "bench"
    for name in ("heldout_cases.yaml", "heldout_b_cases.yaml"):
        cases = yaml.safe_load((bench / name).read_text())
        rules = hybrid = wrong = 0
        times = []
        for c in cases:
            p = parse(c["text"])
            rules += p.intent == c["intent"]
            if p.intent == "unknown":
                time.sleep(0.4)  # stay under free-tier rate limits
                t0 = time.perf_counter()
                alt = llm(c["text"])
                times.append((time.perf_counter() - t0) * 1000)
                p = alt or p
            hybrid += p.intent == c["intent"]
            wrong += p.intent not in (c["intent"], "unknown")
            if p.intent != c["intent"]:
                print(f"   miss [{c['lang']}] {c['text']!r}: expected {c['intent']}, got {p.intent}")
        n = len(cases)
        lat = f", model p50 {statistics.median(times):.0f} ms / max {max(times):.0f} ms" if times else ""
        print(f"{name}: rules {rules}/{n} ({rules / n:.0%}) -> hybrid {hybrid}/{n} ({hybrid / n:.0%}), "
              f"wrong intents {wrong}{lat}")
    # set D, with context, corrections and two-request sentences, through a whole call with the model enabled
    from haanji.bench import run_heldout_d

    class Paced:
        """The same model object, paced to stay under free-tier rate limits."""
        model = llm.model

        def understand(self, text, ctx=None):
            time.sleep(0.4)
            return llm.understand(text, ctx)

    cases = yaml.safe_load((bench / "heldout_d.yaml").read_text())
    d = run_heldout_d(cases, fallback=Paced())
    h = d["hybrid"]
    print(f"heldout_d understanding: rules {d['correct']}/{d['n']} ({d['correct'] / d['n']:.0%}), wrong actions {d['wrong_actions']}"
          f" -> hybrid {h['correct']}/{h['n']} ({h['correct'] / h['n']:.0%}), wrong actions {h['wrong_actions']}, "
          f"model calls {h['model_calls']}, control violations {len(h['violations'])}")
    for m in h["misses"]:
        print(f"   miss {m['id']} {m['text']!r}: expected {'|'.join(m['expected'])}, got {m['got']}")
    # set E: which approved card answers
    from haanji.bench import run_kb_select
    from haanji.kb.select import CardSelector
    os.environ["HAANJI_KB_SELECT"] = "llm"
    real = CardSelector()

    class PacedSelector:
        """Paced under a provider's tokens-per-minute limit: the whole card index is sent on every call."""
        enabled, model = True, real.model

        def select(self, question, cards, lang=None):
            time.sleep(float(os.environ.get("KB_SELECT_PACE_S", "13")))
            return real.select(question, cards, lang)

    e = run_kb_select(yaml.safe_load((bench / "kb_select_cases.yaml").read_text()), PacedSelector())
    s = e["selector"]
    print(f"kb_select_cases: lexical {e['lexical_correct']}/{e['n']} -> model {s['correct']}/{s['n']}, wrong-topic answers on `none` "
          f"cases {s['wrong_topic_answers']}, unsupported numbers {s['unsupported_numbers']}, outcomes {s['outcomes']}")
    for m in s["misses"]:
        print(f"   miss {m['id']} {m['text']!r}: wanted {m['want']}, got {m['got']}")


if __name__ == "__main__":
    main()


def _kb_check(path: str | None) -> None:
    from collections import Counter
    from pathlib import Path

    from haanji.kb import KnowledgeBase
    from haanji.kb.store import CATEGORIES, KBError
    try:
        kb = KnowledgeBase(Path(path)) if path else KnowledgeBase()
    except KBError as err:
        raise SystemExit(f"REJECTED: {err}") from err
    by_cat = Counter(c["category"] for c in kb.cards)
    print(f"OK: {len(kb.cards)} cards, status {kb.meta.get('status', '-')}, effective {kb.meta.get('effective_date', '-')}")
    for cat in sorted(CATEGORIES):
        print(f"  {cat:14} {by_cat.get(cat, 0):3}" + ("   <- no cards" if not by_cat.get(cat) else ""))


def _phone_proof(args) -> None:
    """Twilio's call records + the local ledger -> a masked, public proof page (and private recordings)."""
    import os
    from pathlib import Path

    import httpx

    from haanji.bank_sim import SimulatedCoreBanking
    from haanji.ledger import CallLedger
    from haanji.voice.proof import render_proof
    sid, tok, frm = (os.environ.get(k, "") for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    if not (sid and tok and frm):
        raise SystemExit("Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM in .env first")
    base = f"https://api.twilio.com/2010-04-01/Accounts/{sid}"
    with httpx.Client(timeout=30, auth=(sid, tok)) as c:
        calls = [x for x in c.get(f"{base}/Calls.json", params={"From": frm, "PageSize": 100}).json().get("calls", [])
                 if x.get("direction") == "outbound-api"]
        if args.recordings:
            folder = Path("data/private/recordings")
            folder.mkdir(parents=True, exist_ok=True)
            got = 0
            for call in calls:
                recs = c.get(f"{base}/Recordings.json", params={"CallSid": call["sid"]}).json().get("recordings", [])
                for r in recs:
                    dest = folder / f"{call['sid']}.mp3"
                    if not dest.exists():
                        dest.write_bytes(c.get(f"{base}/Recordings/{r['sid']}.mp3").content)
                        got += 1
            print(f"recordings saved privately in {folder}/ ({got} new)")
    ledger = CallLedger(args.ledger or os.environ.get("HAANJI_LEDGER", "haanji_ledger.sqlite"))
    bank = SimulatedCoreBanking.load()
    names = {part for cust in bank._customers.values() for part in str(cust.get("name", "")).split()}
    Path(args.out).write_text(render_proof(calls, ledger.events(), names), encoding="utf-8")
    print(f"wrote {args.out}: {len(calls)} Twilio calls")

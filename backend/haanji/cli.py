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
    sub.add_parser("bench", help="run HaanJi-Bench and write bench/report.md")
    args = ap.parse_args(argv)
    if args.cmd == "bench":
        import json

        from haanji.bench import run
        print(json.dumps(run()["summary"], indent=1, ensure_ascii=False))
        return

    rt = Runtime.create()
    customers = list(rt.bank._customers.values())
    c = customers[args.customer % len(customers)]
    mobile = "9000000000" if args.unknown_caller else c["mobile"]
    print(f"[SIMULATED] Incoming call from {mobile[:2]}XXXXXX{mobile[-2:]}"
          + ("" if args.unknown_caller else f"  (demo hint: debit card ends {c['debit_card']['last4']})"))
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
            print(f"[SMS to caller] Your AU Bank one-time code is {rt.sms_outbox.get(eng.s.call_id, '-')}")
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


if __name__ == "__main__":
    main()

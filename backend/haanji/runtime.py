"""Wiring: one place that connects the simulated bank, the gate, the KB and the ledger."""
from __future__ import annotations

import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from haanji.bank_sim import CallBank, SimulatedCoreBanking
from haanji.dialogue.engine import CallEngine
from haanji.gate.lockout import Lockouts
from haanji.gate import PolicyGate, details
from haanji.kb import KnowledgeBase
from haanji.ledger import CallLedger
from haanji.ledger.calls import CallBook


MAX_VISITORS = 500          # copies of the demo records kept in memory; the oldest goes first


def phone_details() -> bool:
    return os.environ.get("HAANJI_PHONE_DETAILS_SMS", "1") != "0"


@dataclass
class Runtime:
    bank: SimulatedCoreBanking
    kb: KnowledgeBase
    ledger: CallLedger
    sms_outbox: dict = field(default_factory=dict)   # simulated SMS: call_id -> last OTP sent to the phone
    # real SMS for phone calls: call_id -> the phone on the line, and a sender (to, body) -> None, e.g. Twilio
    sms_route: dict = field(default_factory=dict)
    sms_sender: Callable[[str, str], None] | None = None
    lockouts: Lockouts = field(default_factory=Lockouts)   # failed checks, remembered across calls
    visitor_banks: dict = field(default_factory=dict)   # demo visitor -> their own copy of the simulated records
    book: CallBook | None = None                        # one row per call, beside the ledger

    def __post_init__(self):
        self.book = self.book or CallBook(self.ledger)

    def bank_for(self, visitor: str | None) -> CallBank:
        """A demo caller's own copy of the simulated bank. The same visitor (one open page, or one phone number) finds
        their changes again on the next call; nobody else sees them."""
        if not visitor:
            return CallBank(self.bank)
        if visitor not in self.visitor_banks:
            while len(self.visitor_banks) >= MAX_VISITORS:
                self.visitor_banks.pop(next(iter(self.visitor_banks)))
            self.visitor_banks[visitor] = CallBank(self.bank)
        return self.visitor_banks[visitor]

    def _deliver_otp(self, s, code: str) -> None:
        """Keep the code for the simulated inbox and, on a phone call, text it to the phone on the line. The code and
        the number are never logged; a failed text never breaks the call (the caller can ask to be transferred)."""
        self.sms_outbox[s.call_id] = code
        to, sender = self.sms_route.get(s.call_id), self.sms_sender
        if not (to and sender):
            return
        body = (f"HaanJi demo: {code} is your one-time code for this call. Never share it. "
                "Simulated bank, not AU Small Finance Bank.")

        def send() -> None:
            try:
                sender(to, body)
                status = "sent"
            except Exception as err:          # noqa: BLE001 - network, auth or carrier refusal alike
                status = f"failed: {type(err).__name__}"
            self.ledger.append("otp_delivery", {"call_id": s.call_id, "channel": "sms", "status": status})
        threading.Thread(target=send, daemon=True).start()

    def _deliver_sms(self, s, body: str) -> None:
        """Details asked for by SMS. The web page shows them itself (simulated). On a phone call they are texted to the phone on
        the line; the phone provider then holds a copy, so HAANJI_PHONE_DETAILS_SMS=0 turns it off."""
        to, sender = self.sms_route.get(s.call_id), self.sms_sender
        if not (to and sender and phone_details()):
            return
        texts = details.parts(f"HaanJi demo, simulated bank.\n{body}")

        def send() -> None:
            try:
                for part in texts:
                    sender(to, part)
                status = "sent"
            except Exception as err:          # noqa: BLE001 - network, auth or carrier refusal alike
                status = f"failed: {type(err).__name__}"
            self.ledger.append("sms_delivery", {"call_id": s.call_id, "status": status, "texts": len(texts)})
        threading.Thread(target=send, daemon=True).start()

    @classmethod
    def create(cls, ledger_path: str | Path = ":memory:", bank: SimulatedCoreBanking | None = None,
               kb: KnowledgeBase | None = None, lockouts: Lockouts | None = None) -> "Runtime":
        return cls(bank or SimulatedCoreBanking.load(), kb or KnowledgeBase(), CallLedger(ledger_path), lockouts=lockouts or Lockouts())

    def new_call(self, caller_mobile: str | None, fallback=None, translator=None, bank=None,
                 callers: tuple[str, ...] = (), texts: bool | str = True, card_changes: bool = True) -> CallEngine:
        gate = PolicyGate(bank or self.bank, audit=self.ledger, otp_delivery=self._deliver_otp,
                          lockouts=self.lockouts, callers=callers, texts=texts, kb=self.kb, sms_delivery=self._deliver_sms, card_changes=card_changes)
        if fallback is None:
            from haanji.dialogue.fallback import build
            fallback = build()
        from haanji.dialogue.chat import Chat
        from haanji.dialogue.phrasing import Phraser
        from haanji.kb.select import CardSelector
        phraser, selector, chat = Phraser(), CardSelector(), Chat()
        if translator is None and os.environ.get("HAANJI_OTHER_LANGUAGES") == "1":      # off: English, Hindi, Marathi and Gujarati only
            from haanji.lang.translate import shared
            t = shared()
            translator = t if t.enabled else None
        return CallEngine(gate, self.kb, caller_mobile, audit=self.ledger, fallback=fallback,
                          phraser=phraser if phraser.enabled else None, chat=chat if chat.enabled else None, selector=selector if selector.enabled else None,
                          translator=translator)

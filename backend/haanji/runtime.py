"""Wiring: one place that connects the simulated bank, the gate, the KB and the ledger."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from haanji.bank_sim import SimulatedCoreBanking
from haanji.dialogue.engine import CallEngine
from haanji.gate import PolicyGate
from haanji.kb import KnowledgeBase
from haanji.ledger import CallLedger


@dataclass
class Runtime:
    bank: SimulatedCoreBanking
    kb: KnowledgeBase
    ledger: CallLedger
    sms_outbox: dict = field(default_factory=dict)   # simulated SMS: call_id -> last OTP sent to the phone

    @classmethod
    def create(cls, ledger_path: str | Path = ":memory:", bank: SimulatedCoreBanking | None = None,
               kb: KnowledgeBase | None = None) -> "Runtime":
        return cls(bank or SimulatedCoreBanking.load(), kb or KnowledgeBase(), CallLedger(ledger_path))

    def new_call(self, caller_mobile: str | None, fallback=None) -> CallEngine:
        gate = PolicyGate(self.bank, audit=self.ledger,
                          otp_delivery=lambda s, code: self.sms_outbox.__setitem__(s.call_id, code))
        if fallback is None and os.environ.get("HAANJI_NLU", "rules") == "hybrid":
            from haanji.dialogue.llm_nlu import LlmUnderstanding
            fallback = LlmUnderstanding()
        from haanji.dialogue.phrasing import Phraser
        from haanji.kb.select import CardSelector
        phraser, selector = Phraser(), CardSelector()
        return CallEngine(gate, self.kb, caller_mobile, audit=self.ledger, fallback=fallback,
                          phraser=phraser if phraser.enabled else None, selector=selector if selector.enabled else None)

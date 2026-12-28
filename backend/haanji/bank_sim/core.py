"""SIMULATED core banking system.

A stand-in for the bank's real systems, built over synthetic data (or the AU data package
when it arrives). Every response carries `source: SIMULATED_CBS` so nobody can mistake it
for a real integration.

Only the Policy Gate (`haanji.gate`) is allowed to call this module. The language model
never sees it directly.
"""
from __future__ import annotations

import copy
import itertools
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "SIMULATED_CBS"
DEFAULT_DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic" / "bank.json"

CHANNELS = ("ecom", "pos", "atm")
BLOCK_MODES = ("temporary", "permanent")


@dataclass
class ActionResult:
    ok: bool
    action: str
    ref_id: str | None = None
    detail: dict = field(default_factory=dict)
    error: str | None = None
    source: str = SOURCE
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class BankError(Exception):
    pass


class _OwnRecords(dict):
    """Customer records, copied from the shared bank the first time they are touched."""

    def __init__(self, shared: dict):
        super().__init__()
        self.shared = shared

    def __missing__(self, cif: str) -> dict:
        self[cif] = copy.deepcopy(self.shared[cif])
        return self[cif]


class SimulatedCoreBanking:
    def __init__(self, data: dict):
        # The date the data is treated as current (AU's sheet: due dates on both sides of any real
        # date). None for the synthetic set, which keeps its own relative dates.
        self.as_of: str | None = (data.get("_meta") or {}).get("as_of")
        self._customers = {c["cif_id"]: c for c in copy.deepcopy(data["customers"])}
        self._by_mobile = {c["mobile"]: c["cif_id"] for c in self._customers.values()}
        self._txns: dict[str, list[dict]] = {}
        for t in data["transactions"]:
            if self.as_of and t.get("date") and t["date"] > self.as_of:
                continue  # rows dated after "today" have not happened yet
            self._txns.setdefault(t["account_number"], []).append(t)
        self._ref = itertools.count(88213)
        self.fail_next_action = False  # test hook: simulate a backend failure

    @classmethod
    def load(cls, path: Path | None = None) -> "SimulatedCoreBanking":
        """HAANJI_BANK_DATA points at another data file (AU's imported package lives in the
        gitignored data/private/ folder); without it the synthetic look-alike is used."""
        if path is None and (url := os.environ.get("HAANJI_BANK_DATABASE_URL")):      # its own database, read-only login
            from .database import DatabaseCoreBanking
            return DatabaseCoreBanking(url)
        path = path or Path(os.environ.get("HAANJI_BANK_DATA") or DEFAULT_DATA)
        if not path.exists() and path == DEFAULT_DATA:
            from .synthetic import write
            write(path)
        return cls(json.loads(path.read_text()))

    # ---- lookups -------------------------------------------------------
    def cif_for_mobile(self, mobile: str) -> str | None:
        return self._by_mobile.get(mobile)

    def customer(self, cif: str) -> dict:
        try:
            return self._customers[cif]
        except KeyError:
            raise BankError("unknown customer") from None

    def accounts(self, cif: str) -> list[dict]:
        return copy.deepcopy(self.customer(cif)["savings_accounts"])

    def fixed_deposit(self, cif: str) -> dict | None:
        return copy.deepcopy(self.customer(cif)["fd"])

    def loan(self, cif: str) -> dict | None:
        return copy.deepcopy(self.customer(cif)["loan"])

    def credit_card(self, cif: str) -> dict | None:
        return copy.deepcopy(self.customer(cif)["credit_card"])

    def debit_card(self, cif: str) -> dict | None:
        return copy.deepcopy(self.customer(cif)["debit_card"])

    def transactions(self, cif: str, account_number: str, n: int | None = 5) -> list[dict]:
        owned = {a["account_number"] for a in self.customer(cif)["savings_accounts"]}
        if account_number not in owned:
            raise BankError("account does not belong to customer")
        rows = sorted(self._txns.get(account_number, []), key=lambda t: t["date"], reverse=True)
        return copy.deepcopy(rows if n is None else rows[:n])

    # ---- actions -------------------------------------------------------
    def _card(self, cif: str, kind: str, last4: str) -> dict:
        c = self.customer(cif)
        card = c["debit_card"] if kind == "debit" else c["credit_card"]
        if not card or card["last4"] != last4:
            raise BankError("card does not belong to customer")
        return card

    def _maybe_fail(self, action: str) -> ActionResult | None:
        if self.fail_next_action:
            self.fail_next_action = False
            return ActionResult(ok=False, action=action, error="core banking timeout")
        return None

    def block_card(self, cif: str, kind: str, last4: str, mode: str) -> ActionResult:
        if mode not in BLOCK_MODES:
            raise BankError("invalid block mode")
        if failed := self._maybe_fail("block_card"):
            return failed
        card = self._card(cif, kind, last4)
        if card["status"] == "PERM_BLOCKED":
            return ActionResult(ok=False, action="block_card", error="card already permanently blocked")
        card["status"] = "TEMP_BLOCKED" if mode == "temporary" else "PERM_BLOCKED"
        return ActionResult(ok=True, action="block_card", ref_id=f"BLK-{next(self._ref)}",
                            detail={"kind": kind, "last4": last4, "status": card["status"]})

    def unblock_card(self, cif: str, kind: str, last4: str) -> ActionResult:
        if failed := self._maybe_fail("unblock_card"):
            return failed
        card = self._card(cif, kind, last4)
        if card["status"] != "TEMP_BLOCKED":
            return ActionResult(ok=False, action="unblock_card", error=f"card is {card['status']}")
        card["status"] = "ACTIVE"
        return ActionResult(ok=True, action="unblock_card", ref_id=f"UBL-{next(self._ref)}",
                            detail={"kind": kind, "last4": last4, "status": "ACTIVE"})

    def create_lead(self, cif: str, product: str) -> ActionResult:
        if failed := self._maybe_fail("create_lead"):
            return failed
        self.customer(cif)
        return ActionResult(ok=True, action="create_lead", ref_id=f"LEAD-{next(self._ref)}", detail={"product": product})

    def set_channel(self, cif: str, last4: str, channel: str, enabled: bool) -> ActionResult:
        if channel not in CHANNELS:
            raise BankError("invalid channel")
        if failed := self._maybe_fail("set_channel"):
            return failed
        card = self._card(cif, "debit", last4)
        if card["status"] != "ACTIVE":
            return ActionResult(ok=False, action="set_channel", error=f"card is {card['status']}")
        card[channel] = enabled
        return ActionResult(ok=True, action="set_channel", ref_id=f"CHN-{next(self._ref)}",
                            detail={"last4": last4, "channel": channel, "enabled": enabled})


class CallBank(SimulatedCoreBanking):
    """The same simulated bank with its own copy of the customer records, so what one demo caller changes (a blocked
    card) never reaches another. Transactions and reference numbers stay shared: they are only read, or only counted."""

    def __init__(self, shared: SimulatedCoreBanking):
        self.shared = shared
        self.as_of, self._by_mobile = shared.as_of, shared._by_mobile
        self._txns, self._ref = shared._txns, shared._ref
        self._customers = _OwnRecords(shared._customers)

    @property
    def fail_next_action(self) -> bool:
        return self.shared.fail_next_action

    @fail_next_action.setter
    def fail_next_action(self, value: bool) -> None:
        self.shared.fail_next_action = value

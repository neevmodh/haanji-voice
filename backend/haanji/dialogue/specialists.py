"""Ten product specialists behind one HaanJi voice.

A specialist is a set: the requests it handles, the approved cards it speaks from, the actions it may ask the Policy Gate
for, and the bank team that takes over from it. They share one engine, one voice and one memory of the call. They are NOT
ten AI models: a switch costs no time and nothing is lost when the caller changes the topic.

The actions are enforced in the Policy Gate (`Session.scope`), not here: a specialist that asks for another's action is
refused, whatever the dialogue layer or a language model proposed.
"""
from __future__ import annotations

from dataclasses import dataclass

CARD_BLOCKS = frozenset({"block_card", "unblock_card"})
LEAD = frozenset({"create_lead"})                # the specialists that sell something


@dataclass(frozen=True)
class Specialist:
    id: str
    name: str
    department: str
    intents: frozenset = frozenset()
    actions: frozenset = frozenset()


# what each one handles, and a question to try: shown on the call page
ABOUT: dict[str, tuple[str, str]] = {
    "savings": ("Balance, recent transactions, savings interest and account types", "savings account ka interest rate kya hai"),
    "business": ("Current accounts and business loans", "current account ke baare mein batao"),
    "deposits": ("FD and recurring deposit rates, your own FD and its maturity", "2 saal ki FD par kitna byaj milega"),
    "debit_card": ("Debit card fees, benefits and status; online, shop and ATM use on or off", "debit card ki annual fee kitni hai"),
    "credit_card": ("Credit card fees, charges and your own dues", "credit card annual fee kitni hai"),
    "home_loan": ("Home loans and loans against property", "home loan ka interest rate kya hai"),
    "loans": ("Gold, vehicle and personal loans, and your own loan's EMI", "gold loan ka rate kya hai"),
    "investments": ("Mutual funds and the 3-in-1 account", "3 in 1 account kya hai"),
    "insurance": ("Health, life and term insurance", "health insurance ke baare mein batao"),
    "safety": ("Lost cards, shared codes and unknown payments; blocking and unblocking a card", "maine kisi ko OTP bata diya"),
}


SPECIALISTS: dict[str, Specialist] = {s.id: s for s in [
    Specialist("savings", "Savings accounts", "DEPOSITS", frozenset({"balance", "transactions", "relationship_summary"})),
    Specialist("business", "Current accounts and business", "DEPOSITS", actions=LEAD),
    Specialist("deposits", "Fixed deposits", "DEPOSITS", frozenset({"fd_info", "fd_maturity_amount"}), LEAD),
    Specialist("debit_card", "Debit cards", "CARDS", frozenset({"debit_card_status", "card_channel"}),
               frozenset({"set_card_channel"})),
    Specialist("credit_card", "Credit cards", "CARDS", frozenset({"credit_card_info"}), LEAD),
    Specialist("home_loan", "Home and property loans", "LOANS", actions=LEAD),
    Specialist("loans", "Vehicle, gold and personal loans", "LOANS", frozenset({"loan_info"}), LEAD),
    Specialist("investments", "Mutual funds and 3-in-1", "GRIEVANCE", actions=LEAD),
    Specialist("insurance", "Insurance", "GRIEVANCE", actions=LEAD),
    # a lost card is a safety matter for any card, so blocking has one owner
    Specialist("safety", "Fraud and safety", "FRAUD",
               frozenset({"block_card", "unblock_card", "fraud_report", "social_engineering"}), CARD_BLOCKS),
]}

_BY_INTENT = {i: s.id for s in SPECIALISTS.values() for i in s.intents}
_BY_CATEGORY = {"savings": "savings", "current": "business", "deposits": "deposits", "loans": "loans",
                "mutual_funds": "investments", "three_in_one": "investments", "insurance": "insurance",
                "rates": "savings", "faq": "savings"}
# cards whose category alone does not say whose they are
_BY_CARD = {"home_loan_rate": "home_loan", "home_loan_eligibility": "home_loan", "loan_against_property": "home_loan",
            "business_loan": "business", "business_term_loan": "business", "faq_pin_reset": "debit_card",
            "zenith_plus_card": "credit_card"}


def for_intent(intent: str) -> str | None:
    """The specialist for a request; None for talk that belongs to nobody (greeting, thanks, a person)."""
    return _BY_INTENT.get(intent)


def for_card(card: dict) -> str | None:
    """The specialist that speaks a knowledge card."""
    cid, category = card["id"], card["category"]
    if cid in _BY_CARD:
        return _BY_CARD[cid]
    if category == "cards":
        return "credit_card" if cid.startswith("credit_card") else "debit_card" if cid.startswith("debit_card") else None
    return _BY_CATEGORY.get(category)


def directory() -> list[dict]:
    """The ten as the call page shows them. The allowed actions are the ones the Policy Gate enforces."""
    return [{"id": s.id, "name": s.name, "handles": ABOUT[s.id][0], "try": ABOUT[s.id][1], "team": s.department,
             "actions": sorted(s.actions)} for s in SPECIALISTS.values()]

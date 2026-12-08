"""Synthetic customer data with the same shape as the AU UC3 data package.

The problem statement describes Customer_Master (100 customers) and Last_5_Transactions.
Until the real package arrives this generator produces look-alike data so every module
can be built and tested. All values are fictional.
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

FIRST = ["Ramesh", "Sunita", "Arjun", "Priya", "Mohit", "Kavita", "Imran", "Neha", "Suresh", "Anjali",
         "Vikram", "Pooja", "Rahul", "Meena", "Farhan", "Divya", "Harish", "Shalini", "Gaurav", "Rekha",
         "Kiran", "Deepak", "Sneha", "Manoj", "Asha"]
LAST = ["Sharma", "Verma", "Patel", "Meena", "Khan", "Gupta", "Choudhary", "Joshi", "Rathore", "Agarwal",
        "Singh", "Jain", "Mehta", "Yadav", "Desai"]

# Account type -> debit card type (mapping given in the problem statement).
ACCOUNT_TO_DEBIT_CARD = {
    "BSBDA": "RuPay Classic",
    "Vikaas": "RuPay Classic",
    "Digital": "RuPay Platinum",
    "Value": "Visa Gold",
    "Platinum": "Platinum Debit Card",
    "Royale": "Royale Debit Card",
}
CREDIT_CARD_TYPES = ["LIT", "Altura", "Altura Plus", "Vetta", "Zenith", "Ixigo AU"]

TXN_DESCRIPTIONS = {
    "D": ["UPI/Swiggy", "UPI/Zomato", "POS/Reliance Smart", "ATM WDL Jaipur", "NEFT/Rent", "UPI/Amazon",
          "BILL PAY/Electricity", "UPI/Paytm Recharge", "ECOM/Flipkart", "EMI/Loan"],
    "C": ["SALARY CREDIT", "UPI/From friend", "NEFT/Refund", "INT CREDIT", "IMPS/Transfer in"],
}


def _digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def generate(n_customers: int = 100, seed: int = 2026, today: date = date(2026, 12, 10)) -> dict:
    rng = random.Random(seed)
    customers, transactions = [], []
    used_mobiles: set[str] = set()
    for i in range(n_customers):
        mobile = "9" + _digits(rng, 9)
        while mobile in used_mobiles:
            mobile = "9" + _digits(rng, 9)
        used_mobiles.add(mobile)
        n_acc = rng.choices([1, 2, 3], weights=[55, 33, 12])[0]
        types = rng.sample(list(ACCOUNT_TO_DEBIT_CARD), n_acc)
        accounts = []
        for t in types:
            balance = round(rng.uniform(0, 800000) if t in ("Platinum", "Royale") else rng.uniform(0, 150000), 2)
            accounts.append({"account_number": "2" + _digits(rng, 15), "account_type": t, "balance": balance})
        c = {
            "cif_id": f"CIF{100000 + i}",
            "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "mobile": mobile,
            "savings_accounts": accounts,
            "fd": None,
            "loan": None,
            "debit_card": {
                "last4": _digits(rng, 4),
                "card_type": ACCOUNT_TO_DEBIT_CARD[types[0]],
                "linked_account": accounts[0]["account_number"],
                "ecom": rng.random() > 0.3,
                "pos": True,
                "atm": True,
                "status": "ACTIVE",
            },
            "credit_card": None,
        }
        if rng.random() < 0.6:
            principal = rng.choice([25000, 50000, 100000, 200000, 250000, 500000])
            c["fd"] = {
                "fd_balance": float(principal),
                "interest_rate": rng.choice([6.75, 7.0, 7.25, 7.5, 7.75]),
                "start_date": (today - timedelta(days=rng.randint(30, 500))).isoformat(),
                "maturity_date": (today + timedelta(days=rng.randint(10, 700))).isoformat(),
            }
        if rng.random() < 0.45:
            total = rng.choice([12, 24, 36, 48, 60])
            paid = rng.randint(1, total - 1)
            emi = float(rng.choice([2150, 4870, 8999, 12500, 18750]))
            c["loan"] = {
                "loan_type": rng.choice(["Personal Loan", "Home Loan", "Car Loan", "Business Loan"]),
                "loan_balance": round(emi * (total - paid) * 0.92, 2),
                "emi_amount": emi,
                "emis_paid": paid,
                "emis_left": total - paid,
                "emi_due_date": (today + timedelta(days=rng.randint(1, 28))).isoformat(),
            }
        if rng.random() < 0.55:
            limit = float(rng.choice([50000, 100000, 200000, 300000, 500000]))
            c["credit_card"] = {
                "last4": _digits(rng, 4),
                "card_type": rng.choice(CREDIT_CARD_TYPES),
                "outstanding": round(rng.uniform(0, limit * 0.7), 2),
                "credit_limit": limit,
                "bill_date": (today - timedelta(days=rng.randint(1, 20))).isoformat(),
                "due_date": (today + timedelta(days=rng.randint(1, 20))).isoformat(),
                "status": "ACTIVE",
            }
        customers.append(c)
        for acc in accounts:
            for k in range(5):
                kind = rng.choices(["D", "C"], weights=[75, 25])[0]
                transactions.append({
                    "account_number": acc["account_number"],
                    "date": (today - timedelta(days=k * rng.randint(1, 6) + 1)).isoformat(),
                    "description": rng.choice(TXN_DESCRIPTIONS[kind]),
                    "type": kind,
                    "amount": round(rng.uniform(50, 25000), 2),
                })
    return {
        "_meta": {
            "source": "SIMULATED",
            "note": "Synthetic look-alike of the AU UC3 data package. Fictional people and numbers.",
            "seed": seed,
        },
        "customers": customers,
        "transactions": transactions,
    }


def write(path: Path, **kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(generate(**kwargs), indent=1, ensure_ascii=False))
    return path


if __name__ == "__main__":
    out = write(Path(__file__).resolve().parents[3] / "data" / "synthetic" / "bank.json")
    print(f"wrote {out}")

"""Import AU's Inbound Voice Agent dummy data (Excel) into the simulator's JSON shape.

The package has Customer_Master (one row per customer, up to three savings accounts) and
Last_5_Transactions. We could not see the real file before it arrived, so column names are
matched by meaning, not exact spelling ("Mobile No.", "mobile number" and "MOBILE" all work).
The report lists every field it could not find, so a gap is visible on day one instead of
showing up as a wrong answer on a call.

    haanji import-bank AU_data.xlsx --out data/synthetic/bank.json
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from haanji.bank_sim.synthetic import ACCOUNT_TO_DEBIT_CARD


def _n(h) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


# field -> patterns on the normalised header. {i} stands for the account number 1..3.
SCALAR = {
    "name": [r"^(customer )?name$", r"customer name"],
    "mobile": [r"mobile", r"phone", r"contact"],
    "cif_id": [r"cif"],
    "fd_balance": [r"fd .*(balance|amount)", r"(fixed deposit|td) .*(balance|amount)"],
    "fd_rate": [r"fd .*(rate|interest)", r"(fixed deposit|td) .*(rate|interest)"],
    "fd_maturity": [r"fd .*maturity", r"(fixed deposit|td) .*maturity", r"maturity"],
    "loan_type": [r"loan type", r"type of loan"],
    "loan_balance": [r"loan .*(balance|outstanding)"],
    "emi_amount": [r"emi .*(amount|value)", r"^emi$", r"monthly emi"],
    "emis_paid": [r"emis? paid"],
    "emis_left": [r"emis? (left|remaining|pending)"],
    "emi_due": [r"emi .*due"],
    "debit_last4": [r"debit .*(last|4)"],
    "ecom": [r"e ?com"],
    "pos": [r"\bpos\b"],
    "atm": [r"\batm\b"],
    "credit_last4": [r"credit .*(last|4)"],
    "credit_type": [r"credit .*(card )?type", r"card type"],
    "outstanding": [r"outstanding"],
    "credit_limit": [r"limit"],
    "cc_due": [r"(cc|credit).*due", r"due date"],
    "cc_bill": [r"bill date", r"statement date"],
}
ACCT = {
    "number": [r"(account|acct|a c).*{i}.*(number|no)", r"(savings )?(account|acct) ?(number|no)? ?{i}$", r"account {i}$"],
    "type": [r"(account|acct).*{i}.*type", r"(savings )?(account|acct) type ?{i}$", r"type {i}$"],
    "balance": [r"(account|acct)?.*{i}.*balance", r"balance ?{i}$"],
}
TXN = {"account_number": [r"account", r"acct"], "date": [r"date"], "description": [r"desc", r"narration", r"particular"],
       "type": [r"credit.*debit", r"^(dr|cr)", r"type", r"c d"], "amount": [r"amount", r"amt"]}
REQUIRED = ["name", "mobile", "cif_id", "debit_last4"]


def _find(headers: dict[str, int], pats: list[str], taken: set[int]) -> int | None:
    for p in pats:
        for h, i in headers.items():
            if i not in taken and re.search(p, h):
                taken.add(i)
                return i
    return None


def _num(v) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(str(v).replace(",", "").replace("₹", "").replace("%", "").strip())
    except ValueError:
        return None


def _date(v) -> str | None:
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    s = str(v or "").strip()
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return s or None


def _on(v) -> bool:
    return str(v or "").strip().lower() in ("on", "enabled", "enable", "active", "yes", "y", "true", "1")


def _digits(v) -> str:
    return re.sub(r"\D", "", str(int(v)) if isinstance(v, float) else str(v or ""))


def _sheet(wb, *names: str):
    for ws in wb.worksheets:
        if any(n in _n(ws.title) for n in names):
            return ws
    return None


def convert(path: str | Path, as_of: str | None = None) -> tuple[dict, dict]:
    """Returns (bank_json, report). Raises ValueError if the sheets or required columns are missing.

    `as_of` (YYYY-MM-DD) is the date the data is treated as current. AU's sheet has due dates
    and maturities on both sides of any real date, so the simulator needs one fixed "today"."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    cm, tx = _sheet(wb, "customer"), _sheet(wb, "transaction", "txn")
    if cm is None:
        raise ValueError("no Customer_Master sheet found")
    rows = list(cm.iter_rows(values_only=True))
    headers = {_n(h): i for i, h in enumerate(rows[0]) if h is not None}
    taken: set[int] = set()
    col = {k: _find(headers, p, taken) for k, p in SCALAR.items()}
    accts = []
    for i in (1, 2, 3):
        accts.append({k: _find(headers, [p.format(i=i) for p in pats], taken) for k, pats in ACCT.items()})
    report = {"customers": 0, "transactions": 0,
              "missing": sorted(k for k, v in col.items() if v is None) +
              [f"account{i + 1}.{k}" for i, a in enumerate(accts) for k, v in a.items() if v is None and i == 0]}
    absent = [k for k in REQUIRED if col[k] is None]
    if absent:
        raise ValueError(f"required columns not found: {', '.join(absent)}; headers seen: {sorted(headers)}")

    def g(r, k):
        i = col.get(k)
        return r[i] if i is not None and i < len(r) else None

    customers = []
    for r in rows[1:]:
        if not any(r):
            continue
        accounts = []
        for a in accts:
            num = _digits(r[a["number"]]) if a["number"] is not None else ""
            if num:
                accounts.append({"account_number": num,
                                 "account_type": str(r[a["type"]]).strip() if a["type"] is not None else "Value",
                                 "balance": _num(r[a["balance"]]) or 0.0 if a["balance"] is not None else 0.0})
        atype = accounts[0]["account_type"] if accounts else ""
        fd = None
        if _num(g(r, "fd_balance")):
            fd = {"fd_balance": _num(g(r, "fd_balance")), "interest_rate": _num(g(r, "fd_rate")),
                  "start_date": None, "maturity_date": _date(g(r, "fd_maturity"))}
        loan = None
        if _num(g(r, "loan_balance")):
            loan = {"loan_type": str(g(r, "loan_type") or "Loan"), "loan_balance": _num(g(r, "loan_balance")),
                    "emi_amount": _num(g(r, "emi_amount")), "emis_paid": int(_num(g(r, "emis_paid")) or 0),
                    "emis_left": int(_num(g(r, "emis_left")) or 0), "emi_due_date": _date(g(r, "emi_due"))}
        cc = None
        if _digits(g(r, "credit_last4")):
            # 25 cards in AU's sheet have no type: keep it empty, never guess one
            cc = {"last4": _digits(g(r, "credit_last4"))[-4:], "card_type": str(g(r, "credit_type") or "").strip(),
                  "outstanding": _num(g(r, "outstanding")) or 0.0, "credit_limit": _num(g(r, "credit_limit")) or 0.0,
                  "bill_date": _date(g(r, "cc_bill")), "due_date": _date(g(r, "cc_due")), "status": "ACTIVE"}
        dc = None
        if _digits(g(r, "debit_last4")):
            # one debit card per customer; its type follows the first account (AU's mapping sheet)
            dc = {"last4": _digits(g(r, "debit_last4"))[-4:], "card_type": ACCOUNT_TO_DEBIT_CARD.get(atype, "RuPay Classic"),
                  "linked_account": accounts[0]["account_number"] if accounts else None,
                  "ecom": _on(g(r, "ecom")), "pos": _on(g(r, "pos")), "atm": _on(g(r, "atm")), "status": "ACTIVE"}
        customers.append({
            "cif_id": str(g(r, "cif_id")).strip(), "name": str(g(r, "name")).strip(),
            "mobile": _digits(g(r, "mobile"))[-10:], "savings_accounts": accounts, "fd": fd, "loan": loan,
            "debit_card": dc, "credit_card": cc})
    # Report one-based positions only. Even sheet and header text can be private.
    used = {cm.title: taken}
    txns = []
    if tx is not None:
        trows = list(tx.iter_rows(values_only=True))
        th = {_n(h): i for i, h in enumerate(trows[0]) if h is not None}
        tt: set[int] = set()
        tc = {k: _find(th, p, tt) for k, p in TXN.items()}
        used[tx.title] = tt
        report["missing"] += [f"transaction.{k}" for k, v in tc.items() if v is None]
        for r in trows[1:]:
            if not any(r) or tc["account_number"] is None:
                continue
            kind = str(r[tc["type"]] if tc["type"] is not None else "D").strip().upper()[:1]
            txns.append({"account_number": _digits(r[tc["account_number"]]), "date": _date(r[tc["date"]]) if tc["date"] is not None else None,
                         "description": str(r[tc["description"]] or "") if tc["description"] is not None else "",
                         "type": "C" if kind == "C" else "D",
                         "amount": _num(r[tc["amount"]]) or 0.0 if tc["amount"] is not None else 0.0})
    else:
        report["missing"].append("transactions sheet")
    report["unused_sheets"] = [i for i, name in enumerate(wb.sheetnames, 1) if name not in used]
    report["unused_columns"] = {
        i: [j for j, header in enumerate(next(ws.values, ()), 1)
            if header is not None and j - 1 not in used[ws.title]]
        for i, ws in enumerate(wb.worksheets, 1) if ws.title in used
    }
    wb.close()
    report["accounts"] = sum(len(c["savings_accounts"]) for c in customers)
    for field in ("debit_card", "fd", "loan", "credit_card"):
        report[field] = sum(c[field] is not None for c in customers)
    _mark_salary_accounts(customers, txns)
    future = sum(1 for t in txns if as_of and t["date"] and t["date"] > as_of)
    report.update(customers=len(customers), transactions=len(txns), future_dated_transactions=future,
                  no_debit_card=sum(1 for c in customers if c["debit_card"] is None),
                  untyped_credit_cards=sum(1 for c in customers if c["credit_card"] and not c["credit_card"]["card_type"]))
    bank = {"_meta": {"source": "SIMULATED", "origin": Path(path).name, "as_of": as_of,
                      "note": "Imported from AU's dummy data package; synthetic by AU's own statement."},
            "customers": customers, "transactions": txns}
    return bank, report


def _mark_salary_accounts(customers: list[dict], txns: list[dict]) -> None:
    """AU's sheet has no salary-account flag. An account is marked as the salary account only
    when salary credits arrive in exactly one of the customer's accounts (never a guess)."""
    salaried = {t["account_number"] for t in txns if "salary" in t["description"].lower()}
    for c in customers:
        hits = [a for a in c["savings_accounts"] if a["account_number"] in salaried]
        for a in c["savings_accounts"]:
            a["salary_account"] = len(hits) == 1 and a is hits[0]

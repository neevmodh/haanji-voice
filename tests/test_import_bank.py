from datetime import date

import pytest
from openpyxl import Workbook

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.importer import convert


def workbook(tmp_path, drop=()):
    wb = Workbook()
    ws = wb.active
    ws.title = "Customer_Master"
    head = ["Customer Name", "Mobile Number", "CIF ID", "Savings Account 1 Number", "Savings Account 1 Type",
            "Savings Account 1 Balance", "Savings Account 2 Number", "Savings Account 2 Type", "Savings Account 2 Balance",
            "FD Balance", "FD Interest Rate", "FD Maturity Date", "Loan Type", "Loan Balance", "EMI Amount",
            "EMIs Paid", "EMIs Left", "EMI Due Date", "Debit Card Last 4", "ECOM Status", "POS Status", "ATM Status",
            "Credit Card Last 4", "Credit Card Type", "Outstanding", "Credit Limit", "Credit Due Date", "Bill Date"]
    head = [h for h in head if h not in drop]
    ws.append(head)
    row = {"Customer Name": "Asha Rao", "Mobile Number": 9876543210, "CIF ID": "CIF1", "Savings Account 1 Number": 1111222233334444,
           "Savings Account 1 Type": "Royale", "Savings Account 1 Balance": "1,25,000.50", "Savings Account 2 Number": 5555666677778888,
           "Savings Account 2 Type": "Value", "Savings Account 2 Balance": 900, "FD Balance": 50000, "FD Interest Rate": 7.25,
           "FD Maturity Date": date(2027, 3, 1), "Loan Type": "Home Loan", "Loan Balance": 400000, "EMI Amount": 9000, "EMIs Paid": 5,
           "EMIs Left": 55, "EMI Due Date": "05-01-2027", "Debit Card Last 4": 4321, "ECOM Status": "ON", "POS Status": "Off",
           "ATM Status": "Enabled", "Credit Card Last 4": 8765, "Credit Card Type": "Vetta", "Outstanding": 1200, "Credit Limit": 100000,
           "Credit Due Date": date(2026, 12, 20), "Bill Date": date(2026, 12, 1)}
    ws.append([row[h] for h in head])
    t = wb.create_sheet("Last_5_Transactions")
    t.append(["Account Number", "Txn Date", "Description", "Credit/Debit", "Amount"])
    t.append([1111222233334444, date(2026, 12, 9), "UPI/Swiggy", "Debit", 350.5])
    t.append([1111222233334444, date(2026, 12, 8), "SALARY", "Credit", 90000])
    p = tmp_path / "au.xlsx"
    wb.save(p)
    return p


def test_import_maps_columns_by_meaning(tmp_path):
    bank, rep = convert(workbook(tmp_path))
    c = bank["customers"][0]
    assert rep["customers"] == 1 and rep["transactions"] == 2 and rep["missing"] == []
    assert c["mobile"] == "9876543210" and [a["account_number"][-4:] for a in c["savings_accounts"]] == ["4444", "8888"]
    assert c["savings_accounts"][0]["balance"] == 125000.5
    assert c["debit_card"] == {"last4": "4321", "card_type": "Royale Debit Card", "linked_account": "1111222233334444",
                               "ecom": True, "pos": False, "atm": True, "status": "ACTIVE"}
    assert c["fd"]["maturity_date"] == "2027-03-01" and c["loan"]["emi_due_date"] == "2027-01-05"
    assert c["credit_card"]["last4"] == "8765"
    assert [t["type"] for t in bank["transactions"]] == ["D", "C"]


def test_imported_data_runs_a_call(tmp_path):
    bank, _ = convert(workbook(tmp_path))
    sim = SimulatedCoreBanking(bank)
    assert sim.cif_for_mobile("9876543210") == "CIF1"


def test_missing_required_column_is_rejected_loudly(tmp_path):
    with pytest.raises(ValueError, match="Mobile|mobile"):
        convert(workbook(tmp_path, drop=("Mobile Number",)))


def test_optional_gaps_are_reported(tmp_path):
    _, rep = convert(workbook(tmp_path, drop=("EMIs Left",)))
    assert "emis_left" in rep["missing"]


def au_layout(tmp_path):
    """The column names exactly as AU's package spells them (values are made up)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Customer_Master"
    ws.append(["Customer Name", "Mobile No", "CIF ID", "Savings Acct 1", "Savings Acct 1 Type", "Balance 1",
               "Savings Acct 2", "Savings Acct 2 Type", "Balance 2", "Savings Acct 3", "Savings Acct 3 Type", "Balance 3",
               "FD Balance", "FD Interest Rate", "FD Maturity Date", "Loan Balance", "EMI Amount", "EMIs Paid",
               "EMIs Left", "Emi Due Date", "Debit Card Last4", "ECOM", "POS", "ATM", "Credit Card Last4",
               "Credit Card Type", "CC Outstanding", "CC Limit", "CC Due Date", "CC Bill Date"])
    ws.append(["Test One", 7000000001, "CIF9001", "90000000001", "Digital", 1000, "90000000002", "Value", 2000,
               None, None, None, 50000, "6.62%", "01-Mar-2026", 100000, 5000, 3, 9, date(2026, 6, 1),
               None, None, None, None, "0106", None, 1200, 50000, date(2027, 1, 5), "05-Dec-2026"])
    t = wb.create_sheet("Last_5_Transactions")
    t.append(["Account No", "Txn Date", "Txn Description", "Txn Type", "Amount"])
    t.append(["90000000002", "10-Nov-2026", "Salary Credit", "Credit", 40000])
    t.append(["90000000001", "12-Nov-2026", "UPI Transfer", "Debit", 300])
    t.append(["90000000001", "28-Dec-2026", "POS Purchase", "Debit", 999])
    p = tmp_path / "au_layout.xlsx"
    wb.save(p)
    return p


def test_au_layout_imports_every_field(tmp_path):
    bank, rep = convert(au_layout(tmp_path), as_of="2026-12-14")
    c = bank["customers"][0]
    assert rep["missing"] == ["loan_type"]  # AU's sheet has no loan type
    assert c["fd"]["interest_rate"] == 6.62  # "6.62%" must not be lost
    assert c["loan"]["emi_due_date"] == "2026-06-01" and c["credit_card"]["bill_date"] == "2026-12-05"
    assert c["debit_card"] is None  # no debit card: no empty card that could be "blocked"
    assert c["credit_card"]["card_type"] == ""  # untyped: never guessed
    assert [a["salary_account"] for a in c["savings_accounts"]] == [False, True]
    assert rep["future_dated_transactions"] == 1 and bank["_meta"]["as_of"] == "2026-12-14"


def test_as_of_hides_future_rows_and_flags_past_dates(tmp_path):
    from haanji.gate import PolicyGate
    from haanji.gate.policy import Tier
    bank, _ = convert(au_layout(tmp_path), as_of="2026-12-14")
    sim = SimulatedCoreBanking(bank)
    assert [t["amount"] for t in sim.transactions("CIF9001", "90000000001")] == [300.0]
    gate = PolicyGate(sim)
    s = gate.start_session("7000000001")
    assert gate.verify_knowledge(s, "0001").kind == "ALLOW"  # account ending works without a debit card
    s.tier = Tier.STRONG
    assert gate.request(s, "get_fixed_deposit").data["matured"] is True
    assert gate.request(s, "get_loan").data["due_passed"] is True
    assert gate.request(s, "get_credit_card").data["due_passed"] is False
    assert gate.request(s, "get_debit_card").data == {"has_debit_card": False}
    assert gate.request(s, "set_card_channel", {"channel": "ecom", "enabled": True}).kind == "DENIED"
    d = gate.request(s, "block_card", {"last4": "6712"})
    assert d.kind == "NEED_CLARIFICATION" and d.data["reason"] == "no such card" and d.data["asked"] == "6712"
    assert [o["last4"] for o in d.data["options"]] == ["0106"]


def test_call_on_au_layout_never_invents(tmp_path):
    from haanji.runtime import Runtime
    bank, _ = convert(au_layout(tmp_path), as_of="2026-12-14")
    rt = Runtime.create(bank=SimulatedCoreBanking(bank))
    eng = rt.new_call("7000000001")
    eng.greet()
    assert eng.handle("what is my FD status").move == "VERIFY"
    r = eng.handle("0001")
    assert "matured on 1 March 2026" in r.text  # past maturity said as past, not "matures"
    r = eng.handle("my account ending 0002 balance")
    assert "salary is credited" in r.text
    r = eng.handle("what is my account 4512 balance")
    assert "don't see an account ending 4512" in r.text and r.move == "CLARIFY"


def test_maturity_amount_without_start_date_is_said_as_an_estimate(tmp_path):
    """The brief's own follow-up ("how much will I receive from it?"). AU's sheet has no start date, so the amount is
    counted from today's balance and called an estimate; the exact figure stays with the app or the branch."""
    from haanji.runtime import Runtime
    bank, _ = convert(au_layout(tmp_path), as_of="2026-01-01")  # FD not yet matured
    rt = Runtime.create(bank=SimulatedCoreBanking(bank))
    eng = rt.new_call("7000000001")
    eng.greet()
    eng.handle("how much will I get at FD maturity")
    r = eng.handle("0001")
    assert "This is an estimate" in r.text and "app or your branch" in r.text


def test_compare_reports_unused_positions_and_never_writes(tmp_path, capsys, monkeypatch):
    import json
    from openpyxl import load_workbook
    from haanji.cli import main

    monkeypatch.chdir(tmp_path)
    path = workbook(tmp_path)
    wb = load_workbook(path)
    wb.active["AC1"] = "private column"
    wb.create_sheet("private sheet")
    wb.save(path)
    bank, report = convert(path, as_of="2026-12-14")
    assert report["unused_sheets"] == [3]
    assert report["unused_columns"] == {1: [29], 2: []}
    assert report["accounts"] == 2
    assert all(report[k] == 1 for k in ("debit_card", "credit_card", "loan", "fd"))
    dest = tmp_path / "bank.json"
    dest.write_text(json.dumps(bank))
    args = ["import-bank", str(path), "--compare", str(dest), "--as-of", "2026-12-14"]
    main(args)
    assert "private" not in capsys.readouterr().out
    bank["customers"][0]["loan"]["emi_amount"] += 1
    changed = json.dumps(bank)
    dest.write_text(changed)
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 1 and dest.read_text() == changed
    assert not (tmp_path / "data").exists()

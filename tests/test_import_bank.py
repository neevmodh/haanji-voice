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

import pytest

from haanji.bank_sim import BankError, SimulatedCoreBanking
from haanji.bank_sim.synthetic import ACCOUNT_TO_DEBIT_CARD, generate


@pytest.fixture()
def bank():
    return SimulatedCoreBanking(generate())


def test_synthetic_shape_matches_problem_statement():
    data = generate()
    assert len(data["customers"]) == 100
    assert data["_meta"]["source"] == "SIMULATED"
    for c in data["customers"]:
        assert 1 <= len(c["savings_accounts"]) <= 3
        first_type = c["savings_accounts"][0]["account_type"]
        assert c["debit_card"]["card_type"] == ACCOUNT_TO_DEBIT_CARD[first_type]


def test_generation_is_deterministic():
    assert generate() == generate()


def test_mobile_lookup(bank):
    c = next(iter(bank._customers.values()))
    assert bank.cif_for_mobile(c["mobile"]) == c["cif_id"]
    assert bank.cif_for_mobile("0000000000") is None


def test_transactions_only_for_own_account(bank):
    cifs = list(bank._customers)
    a, b = bank.customer(cifs[0]), bank.customer(cifs[1])
    rows = bank.transactions(a["cif_id"], a["savings_accounts"][0]["account_number"])
    assert 1 <= len(rows) <= 5
    with pytest.raises(BankError):
        bank.transactions(a["cif_id"], b["savings_accounts"][0]["account_number"])


def test_block_returns_reference_and_changes_state(bank):
    c = next(iter(bank._customers.values()))
    last4 = c["debit_card"]["last4"]
    r = bank.block_card(c["cif_id"], "debit", last4, "temporary")
    assert r.ok and r.ref_id.startswith("BLK-") and r.source == "SIMULATED_CBS"
    assert bank.debit_card(c["cif_id"])["status"] == "TEMP_BLOCKED"
    assert bank.unblock_card(c["cif_id"], "debit", last4).ok


def test_cannot_touch_someone_elses_card(bank):
    cifs = list(bank._customers)
    other = bank.customer(cifs[1])["debit_card"]["last4"]
    with pytest.raises(BankError):
        bank.block_card(cifs[0], "debit", other, "permanent")


def test_backend_failure_is_reported_not_hidden(bank):
    c = next(iter(bank._customers.values()))
    bank.fail_next_action = True
    r = bank.block_card(c["cif_id"], "debit", c["debit_card"]["last4"], "permanent")
    assert not r.ok and r.ref_id is None and r.error
    assert bank.debit_card(c["cif_id"])["status"] == "ACTIVE"


def test_channel_toggle(bank):
    c = next(iter(bank._customers.values()))
    r = bank.set_channel(c["cif_id"], c["debit_card"]["last4"], "ecom", False)
    assert r.ok and bank.debit_card(c["cif_id"])["ecom"] is False

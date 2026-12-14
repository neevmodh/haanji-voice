"""Kinds of request from AU's spec, in our own words (AU's exact wording stays in data/private/)."""
import pytest

from haanji.dialogue.nlu import parse


@pytest.mark.parametrize("text,intent", [
    # a charge or payment the caller doesn't recognise is fraud-first, card or account
    ("there's a 3,200 rupee charge on my card that I don't recognise", "fraud_report"),
    ("kal ka ek debit recognise nahi ho raha", "fraud_report"),
    ("मेरे card से ₹4,000 कटे जो मैंने नहीं किया", "fraud_report"),
    ("what is this 650 debit, I don't remember making it", "fraud_report"),
    # turning a temporarily blocked card back on is unblock, even though "blocked" is in the sentence
    ("I blocked my card last week, can you enable it again", "unblock_card"),
    ("maine card block kiya tha, dobara chalu kar do", "unblock_card"),
    ("कार्ड block किया था, क्या दोबारा चालू हो सकता है", "unblock_card"),
    # a card kept by an ATM is a block, not an ATM channel change
    ("the atm swallowed my card, block it", "block_card"),
    ("मेरा card ATM में फंस गया, block करो", "block_card"),
    # asking whether something is on is a status question; asking to change it is a channel change
    ("is contactless switched off on my debit card? payments keep getting declined", "debit_card_status"),
    ("card shop par decline ho raha hai, kya POS band hai", "debit_card_status"),
    ("which payments are currently enabled on my card", "debit_card_status"),
    ("going overseas soon, can I use my debit card internationally", "debit_card_status"),
    ("which debit card is linked to my main account", "debit_card_status"),
    ("debit card par online payment चालू कर दो", "card_channel"),
    ("keep international transactions disabled but online enabled", "card_channel"),
    ("contactless aur online दोनों बंद करो", "card_channel"),
    # credit card words beat "transaction" and "statement"
    ("what's my minimum amount due this cycle", "credit_card_info"),
    ("how much available credit limit is left", "credit_card_info"),
    ("when did my last card statement come and is the previous bill cleared", "credit_card_info"),
    # a whole-relationship question is the summary, even when it names EMIs or FDs
    ("give me a short summary of everything I hold with you", "relationship_summary"),
    ("what is the total across my savings and deposits", "relationship_summary"),
    ("total deposits aur total loans alag se batao", "relationship_summary"),
    ("is anything of mine lying inactive", "relationship_summary"),
    ("any EMI or bill or maturity coming up in the next 7 days", "relationship_summary"),
    ("अगले सात दिनों में कोई payment आने वाला है क्या", "relationship_summary"),
    # the caller's own FD
    ("I opened a deposit last year, is that fd still active", "fd_info"),
    ("rate on the fd ending 1234", "fd_info"),
    ("मेरी एक से ज्यादा FDs हैं, सबकी maturity बताओ", "fd_info"),
    # EMI counts and own-loan charges
    ("how many emis are done", "loan_info"),
    ("क्या मेरे loan पर कोई bounce charge लगा", "loan_info"),
    # account activity
    ("I sent 5,000 to my brother today, did he receive it", "transactions"),
    ("has my salary been credited", "transactions"),
    ("salary credit hui kya", "transactions"),
    ("did the refund come in", "transactions"),
    ("how much did I spend on UPI this month", "transactions"),
    ("इस महीने UPI से कितना खर्च हुआ", "transactions"),
    ("I was charged twice for one order", "transactions"),
    ("एक ही चीज़ के पैसे दो बार कटे", "transactions"),
    ("cash didn't come out of the atm but the money got debited", "transactions"),
    ("a minimum balance charge got deducted, please check", "transactions"),
])
def test_au_spec_kinds(text, intent):
    assert parse(text).intent == intent


@pytest.mark.parametrize("text,intent", [
    ("I don’t recognise this charge on my card", "fraud_report"),           # curly apostrophe, as typed on phones
    ("what’s this 300 debit, I don’t remember making it", "fraud_report"),
    ("अभी मेरे debit card पर कौन-कौन से payments enabled हैं", "debit_card_status"),
    ("क्या मैं इस card से विदेश में payment कर सकता हूँ", "debit_card_status"),
    ("उससे कितने पैसे मिलेंगे", "fd_maturity_amount"),
    ("will my fd renew automatically", "fd_info"),
])
def test_more_au_spec_kinds(text, intent):
    assert parse(text).intent == intent

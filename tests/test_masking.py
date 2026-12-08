from haanji.gate.masking import contains_secret_request, last4, mask_number, redact


def test_mask_and_last4():
    assert mask_number("2123 4567 8901 4521") == "XXXX4521"
    assert last4("2123456789014521") == "4521"


def test_redacts_otp_pin_cvv_spoken_or_typed():
    for text in ["my otp is 123456", "OTP 4 5 6 7 8 9", "pin hai 1234", "cvv: 987", "मेरा ओटीपी 556677 है"]:
        out = redact(text)
        assert "[REDACTED]" in out, text
        assert not any(ch.isdigit() for ch in out.split("[REDACTED]")[0][-3:])


def test_redacts_long_numbers_keeping_last4():
    out = redact("account 2123456789014521 aur phone 9876543210")
    assert "2123456789014521" not in out and "9876543210" not in out
    assert "[NUMBER-4521]" in out and "[NUMBER-3210]" in out


def test_short_amounts_survive():
    assert redact("mujhe 5000 rupaye chahiye") == "mujhe 5000 rupaye chahiye"


def test_detects_replies_that_ask_for_secrets():
    assert contains_secret_request("Please tell me your OTP")
    assert contains_secret_request("apna PIN bataiye")
    assert not contains_secret_request("Main kabhi aapka PIN nahi poochungi")

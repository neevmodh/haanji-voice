import pytest

from haanji.gate.consent import Answer, classify

YES = ["होय, करा", "हो", "હા, કરી દો", "ਹਾਂਜੀ ਕਰ ਦਿਓ", "হ্যাঁ, করে দিন", "ହଁ", "ஆமாம், செய்யுங்கள்", "అవును",
       "ಹೌದು ಮಾಡಿ", "അതെ", "aama", "avunu"]
NO = ["नाही", "नको, थांबा", "ના", "નહીં, રહેવા દો", "ਨਹੀਂ", "না", "ନାହିଁ", "வேண்டாம்", "వద్దు", "ಬೇಡ", "വേണ്ട",
      "nako", "vendaam"]
MIXED = ["होय नाही", "હા ના", "ஆமாம் இல்லை", "అవును కాదు"]


@pytest.mark.parametrize("u", YES)
def test_yes(u):
    assert classify(u) is Answer.YES


@pytest.mark.parametrize("u", NO)
def test_no(u):
    assert classify(u) is Answer.NO


@pytest.mark.parametrize("u", MIXED)
def test_yes_and_no_together_is_unclear(u):
    assert classify(u) is Answer.UNCLEAR


@pytest.mark.parametrize("u", ["கார்டு", "ಕಾರ್ಡ್", "card ka kya hua", "हरवले"])
def test_unrelated_is_unclear(u):
    assert classify(u) is Answer.UNCLEAR

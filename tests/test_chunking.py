from haanji.voice.chunking import first_and_rest


def test_first_sentence_then_rest():
    f, r = first_and_rest("Senior citizens ko 1 saal ke FD par 7.75 percent milta hai. Aur kuch madad karoon?")
    assert f.endswith("hai.") and r == "Aur kuch madad karoon?"


def test_short_opener_is_joined():
    f, r = first_and_rest("Ho gaya. Aapka card ab block hai. Reference number BLK-1.")
    assert f == "Ho gaya. Aapka card ab block hai." and r == "Reference number BLK-1."


def test_single_sentence_and_devanagari():
    assert first_and_rest("Namaste!") == ("Namaste!", "")
    f, r = first_and_rest("आपका बैलेंस ₹2,500 है। और कुछ?")
    assert f == "आपका बैलेंस ₹2,500 है।" and r == "और कुछ?"


def test_nothing_is_lost():
    t = "One. Two two two two two two two. Three three. Four!"
    f, r = first_and_rest(t)
    assert f"{f} {r}".split() == t.split()

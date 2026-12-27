"""The calculator: any time and amount the bank's table covers, computed by code. The table here is made up."""
import pytest
import yaml

from haanji.dialogue import fd_quote
from haanji.dialogue.calc import emi_estimate, rd_estimate, savings_interest
from haanji.kb.store import SAMPLE_KB, KnowledgeBase
from haanji.runtime import Runtime

TABLE = {"below": 30000000, "min_days": 7, "bands": [
    {"upto": [1, 15], "rate": "3.0", "senior": "3.5"}, {"upto": [6, 0], "rate": "5.0", "senior": "5.5"}, {"upto": [12, 0], "rate": "6.0", "senior": "6.5"},
    {"upto": [36, 0], "rate": "7.0", "senior": "7.5"}, {"upto": [120, 0], "rate": "6.5", "senior": "7.0"}]}


@pytest.fixture(scope="module")
def kb(tmp_path_factory):
    data = yaml.safe_load(SAMPLE_KB.read_text(encoding="utf-8"))
    data["meta"].update(fd_table=TABLE, regional_say=False)
    say = {k: "Up to {upto} percent" for k in ("en", "hinglish", "hi")}
    src = {"doc": "test", "section": "test"}
    data["cards"] = [c for c in data["cards"] if c["id"] not in ("home_loan_rate", "personal_loan_rate", "savings_interest_rate", "rd_rate")] + [
        {"id": "home_loan_rate", "category": "loans", "aliases": ["home loan"], "value": {"upto": "12", "min": "2", "max": "500", "rate": "12", "years": "20"}, "source": src, "say": say},
        {"id": "fd_basics", "category": "deposits", "aliases": ["about fixed deposits"], "value": {"upto": "7"}, "source": src, "say": say},
        {"id": "rd_rate", "category": "deposits", "aliases": ["recurring deposit"], "value": {"upto": "1", "min": "100"}, "source": src, "say": say},
        {"id": "savings_interest_rate", "category": "rates", "aliases": ["savings interest"], "source": src, "say": say,
         "value": {"upto": "9", "r1": "2", "up1": "3", "r2": "3", "up2": "5", "r3": "4", "up3": "10", "r4": "6", "up4": "25", "r5": "7", "up5": "100"}}]
    path = tmp_path_factory.mktemp("kb") / "kb.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return KnowledgeBase(path)


def talk(kb, *said):
    rt = Runtime.create(kb=kb)
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet("en")
    return [e.handle(q) for q in said]


@pytest.mark.parametrize("text, term", [("4 saal 6 mahine", (54, 0)), ("for 400 days", (0, 400)), ("dhai saal", (30, 0)), ("sadhe teen saal", (42, 0)), ("half year", (6, 0)),
    ("दो साल तीन महीने", (27, 0)), ("चार वर्षांसाठी", (48, 0)), ("પાંચ વર્ષ", (60, 0)), ("1.5 years", (18, 0)), ("2 weeks", (0, 14)), ("a year", (12, 0)), ("five and a half years", (66, 0)), ("a year and a half", (18, 0)), ("2 years and 3 months", (27, 0)), ("har mahine", None), ("batao na", None)])
def test_any_length_of_time_is_read(text, term):
    assert fd_quote.term_in(text) == term


@pytest.mark.parametrize("term, rate", [((0, 7), "3.0"), ((1, 15), "3.0"), ((1, 16), "5.0"), ((12, 0), "6.0"), ((0, 365), "6.0"), ((0, 366), "7.0"), ((36, 0), "7.0"), ((36, 1), "6.5"), ((120, 0), "6.5")])
def test_each_edge_of_the_table_has_its_own_rate(kb, term, rate):
    assert str(fd_quote.rate_for(kb, *term, False)[0]) == rate


@pytest.mark.parametrize("term", [(0, 6), (120, 1), (180, 0)])
def test_no_rate_outside_the_table(kb, term):
    assert fd_quote.rate_for(kb, *term, False) is None


def test_the_sums_against_known_answers():
    assert emi_estimate(3000000, 9, 20) == 26992                         # the usual textbook instalment
    assert fd_quote.grown(300000, fd_quote.Decimal("7"), 24, 0) == 344665
    assert fd_quote.grown(100000, fd_quote.Decimal("5"), 0, 73) == 101000  # simple interest: 73 days are a fifth of a year
    assert rd_estimate(1000, 0.0001, 12) == 12000
    slabs = [(300000, "2"), (500000, "3")]
    assert savings_interest(400000, slabs) == 9000 and savings_interest(600000, slabs) is None


@pytest.mark.parametrize("text, words", [
    ("5 lakh ki FD 4 saal 6 mahine ke liye kitna milega", ("4 saal 6 mahine", "6.5")), ("how much will 2 lakh become in 400 days in an FD", ("400 days", "7.0")),
    ("तीन लाख रुपये का सात साल में कितना?", ("7 साल", "6.5")), ("तीन लाखाचे साडेचार वर्षांत किती होतील?", ("4 वर्षे 6 महिन्यांसाठी", "6.5")), ("ત્રણ લાખના પાંચ વર્ષમાં કેટલા થાય?", ("5 વર્ષ", "6.5")),
    ("how much should I put in FD to get 10 lakh in 5 years", ("5 years", "₹10,00,000", "₹7,24,")), ("5000 har mahine 3 saal tak jama karu to kitna milega", ("₹1,80,000",)),
    ("4 lakh savings account mein rakhun to saal ka kitna byaj milega", ("₹9,000",)), ("4 crore ki FD 2 saal kitna milega", ("₹3,00,00,000",))])
def test_any_question_gets_its_own_sum(kb, text, words):
    r = talk(kb, text)[0]
    assert all(w in r.text for w in words), r.text


@pytest.mark.parametrize("text, words", [
    ("my mother is a senior citizen, 6 lakh for 7 years, what will she get", ("7 year", "7.0 percent")), ("I want to save 2000 every month for 4 years, how much will it be", ("₹96,000",)),
    ("45 lakh ka ghar ka loan, 18 saal, kist kitni banegi", ("18 saal", "12 percent")), ("house loan of 45 lakh for 18 years, monthly how much", ("18 years", "12 percent")),
    ("mujhe 7 saal baad 20 lakh chahiye, abhi kitna jama karun FD mein", ("rakhne honge", "₹20,00,000"))])
def test_wordings_that_first_went_wrong(kb, text, words):
    r = talk(kb, text)[0]
    assert all(w in r.text for w in words), r.text


def test_the_sum_can_be_changed_and_split(kb):
    fd = talk(kb, "5 lakh ki FD 2 saal kitna milega", "usme byaj kitna hai?", "aur 7 saal ke liye?", "nahi 8 lakh")
    assert "₹5,74,441" in fd[0].text and "₹74,441" in fd[1].text and "7 saal" in fd[2].text and "₹8,00,000" in fd[3].text and "7 saal" in fd[3].text
    emi = talk(kb, "home loan chahiye 30 lakh 20 saal ke liye, EMI kitni hogi", "mera rate 9 percent hai", "total kitna dena hoga")
    assert "12 percent" in emi[0].text and emi[0].citations and "₹26,992" in emi[1].text and "₹64,78,080" in emi[2].text


def test_the_banks_limits_are_kept(kb):
    r = talk(kb, "1 lakh FD 15 saal ke liye kitna milega", "10 saal")
    assert r[0].move == "CLARIFY" and "7 din" in r[0].text and "10 saal" in r[1].text and "₹1,00,000" in r[1].text
    assert "limit" in talk(kb, "home loan chahiye 1 lakh 5 saal ke liye, EMI kitni")[0].text


def test_the_callers_own_deposit_still_needs_the_check(kb):
    assert talk(kb, "meri FD 2 saal mein kitni ho jayegi")[0].move == "VERIFY"


@pytest.mark.parametrize("said", ["9 percent mila hai mujhe", "I was offered 9 percent", "मेरा रेट 9 प्रतिशत है"])
def test_the_rate_the_caller_was_given_replaces_the_highest(kb, said):
    assert "₹26,992" in talk(kb, "home loan chahiye 30 lakh 20 saal ke liye, EMI kitni hogi", said)[1].text


def test_the_highest_rate_is_said_and_the_callers_own_is_asked(kb):
    loan = "home loan chahiye 30 lakh 20 saal ke liye, EMI kitni hogi"
    first, bare = talk(kb, loan, "9")
    assert first.text.endswith("?") and first.move == "CLARIFY" and "₹26,992" in bare.text
    unknown = talk(kb, loan, "pata nahi")[1]
    assert "₹33,033" not in unknown.text and not unknown.text.endswith("pata nahi?")
    longer = talk(kb, loan, "aur 15 saal ke liye?", "9 percent")
    assert "15 saal" in longer[1].text and "12 percent" in longer[1].text and "₹30,428" in longer[2].text
    total = talk(kb, loan, "total byaj kitna dena padega?", "9 percent")
    assert "byaj hai" in total[1].text and "₹26,992" in total[2].text


@pytest.mark.parametrize("said, words", [("और साढ़े चार साल में?", ("4 साल 6 महीने", "₹3,00,000")), ("आणि सात वर्षांत किती मिळतील?", ("7", "₹3,00,000")), ("and in 5 years 8 months?", ("5 years 8 months",)),
    ("and for my mother, she is a senior citizen?", ("7.5 percent",)), ("aur senior citizen ko?", ("7.5 percent",))])
def test_the_next_question_is_about_the_same_deposit(kb, said, words):
    r = talk(kb, "तीन लाख रुपये का दो साल में कितना?", said)[1]
    assert r.move == "ANSWER" and all(w in r.text for w in words), r.text


@pytest.mark.parametrize("said", ["aur savings account ka byaj?", "और सेविंग्स अकाउंट का ब्याज?", "what about the interest on a savings account?", "home loan ka byaj kitna hai?"])
def test_interest_of_another_product_is_not_the_part_of_this_sum(kb, said):
    assert "44,665" not in talk(kb, "3 lakh ki FD 2 saal ke liye kitna milega?", said)[1].text


@pytest.mark.parametrize("said", ["usme byaj kitna hai?", "FD mein byaj kitna hai?", "how much of that is interest?"])
def test_interest_of_this_sum_is_still_told(kb, said):
    assert "44,665" in talk(kb, "3 lakh ki FD 2 saal ke liye kitna milega?", said)[1].text


def test_the_total_of_this_loan_is_still_told(kb):
    r = talk(kb, "ghar ka loan 35 lakh, 20 saal, kist kitni banegi", "8.5 percent", "is loan ka total kitna dena padega?")[2]
    assert "72,89,760" in r.text, r.text

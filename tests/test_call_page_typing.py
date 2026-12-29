"""The call page: words typed before the call starts begin the call instead of being dropped, and the streaming
path doesn't show the greeting a second time. Found in the browser test on 18 Dec 2026."""
from pathlib import Path

APP = Path("frontend/app.js").read_text()


def test_typing_before_a_call_starts_one():
    submit = APP[APP.index('$("typeForm").onsubmit'):]
    submit = submit[:submit.index("};")]
    assert "await startCall()" in submit and "!state.call || state.ended" in submit


def test_the_streamed_greeting_is_not_shown_twice():
    assert "state.greeted = state.call" in APP
    assert 'ev.move === "GREET" && state.greeted === state.call' in APP


def test_moves_used_earlier_in_the_call_stay_marked_and_reset_per_call():
    assert 'li.classList.add("seen")' in APP and 'classList.remove("on", "seen")' in APP


def test_landing_page_shows_only_the_live_languages_and_proven_figures():
    page = Path("site/index.html").read_text()
    assert 'class="langs full"' in page and 'coming soon' not in page.lower()
    assert "1.5 s" in page and "0.9 s" not in page and "0.62 s" not in page and "184/184" in page and "0.4–1.2 s" not in page


def test_filtered_cards_really_hide():
    """The journey filter sets `hidden`; a card's own display:flex used to override it, so nothing hid."""
    assert "[hidden] { display: none !important; }" in Path("site/assets/site.css").read_text()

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

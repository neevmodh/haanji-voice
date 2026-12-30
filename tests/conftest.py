"""Keep tests hermetic: never read the developer's .env or call real speech/LLM services."""
import os
import tempfile

os.environ["HAANJI_NO_DOTENV"] = "1"
for _k in ("SARVAM_API_KEY", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_REASONING_EFFORT", "HAANJI_NLU",
           "SARVAM_TTS_SPEAKER", "HAANJI_KB", "HAANJI_BANK_DATA", "HAANJI_PHRASING", "HAANJI_KB_SELECT", "PHRASING_TIMEOUT_S",
           "SARVAM_PHRASING_MODEL", "LLM_TIMEOUT_S", "HAANJI_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL",
           "HAANJI_SHARED_URL", "HAANJI_BANK_DATABASE_URL", "HAANJI_DB_READY", "HAANJI_SERVER_NAME"):
    os.environ.pop(_k, None)

# A ledger of their own: records left by earlier runs, or by a developer's calls, must not reach a test (or be added to).
os.environ["HAANJI_LEDGER"] = os.path.join(tempfile.mkdtemp(prefix="haanji-tests-"), "ledger.sqlite")

import pytest


@pytest.fixture(autouse=True)
def _fresh_socket_counts():
    """The limits per minute (calls, call sockets) count one visitor. In a test run every test is that visitor, so each starts at zero."""
    import sys
    api = sys.modules.get("haanji.api")
    if api:
        api._ws_open.clear()
        api._ws_hits.clear()
        api._hits.clear()
    yield

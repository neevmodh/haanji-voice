"""Keep tests hermetic: never read the developer's .env or call real speech/LLM services."""
import os
from pathlib import Path

import pytest

os.environ["HAANJI_NO_DOTENV"] = "1"
for _k in ("SARVAM_API_KEY", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_REASONING_EFFORT", "HAANJI_NLU",
           "SARVAM_TTS_SPEAKER", "HAANJI_KB", "HAANJI_BANK_DATA", "HAANJI_PHRASING", "HAANJI_KB_SELECT", "PHRASING_TIMEOUT_S",
           "SARVAM_PHRASING_MODEL", "LLM_TIMEOUT_S", "HAANJI_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(_k, None)


def pytest_addoption(parser):
    parser.addoption("--au-kb", metavar="PATH", help="Private fact cards for the AU integration tests only")


def _private_kb_path(root: Path, override: str | None) -> Path:
    path = Path(override).expanduser().resolve() if override is not None else root / "data/private/au_fact_cards.yaml"
    if not path.is_file():
        if override is not None:
            raise pytest.UsageError("--au-kb must point to an existing fact-card file")
        pytest.skip("AU's private knowledge cards are not in this checkout")
    return path


@pytest.fixture(scope="session")
def au_kb_path(pytestconfig):
    return _private_kb_path(pytestconfig.rootpath, pytestconfig.getoption("--au-kb"))

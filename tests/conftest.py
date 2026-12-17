"""Keep tests hermetic: never read the developer's .env or call real speech/LLM services."""
import os

os.environ["HAANJI_NO_DOTENV"] = "1"
for _k in ("SARVAM_API_KEY", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_REASONING_EFFORT", "HAANJI_NLU",
           "SARVAM_TTS_SPEAKER", "HAANJI_KB", "HAANJI_BANK_DATA", "HAANJI_PHRASING", "HAANJI_KB_SELECT", "PHRASING_TIMEOUT_S",
           "SARVAM_PHRASING_MODEL", "LLM_TIMEOUT_S", "HAANJI_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(_k, None)

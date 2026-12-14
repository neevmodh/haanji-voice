"""Keep tests hermetic: never read the developer's .env or call real speech/LLM services."""
import os

os.environ["HAANJI_NO_DOTENV"] = "1"
for _k in ("SARVAM_API_KEY", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_REASONING_EFFORT", "HAANJI_NLU",
           "SARVAM_TTS_SPEAKER", "HAANJI_KB", "HAANJI_BANK_DATA"):
    os.environ.pop(_k, None)

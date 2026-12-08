"""Load settings from the repo's .env file (gitignored) into the environment.

Values already set in the real environment win. Secrets are never printed or logged.
"""
from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def load_env(path: Path = ENV_FILE) -> None:
    if os.environ.get("HAANJI_NO_DOTENV") == "1" and path == ENV_FILE:
        return  # tests run without the developer's real keys
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)

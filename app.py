"""Vercel entrypoint: the HaanJi FastAPI app (site pages, live voice call screen and API)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from haanji.api import app  # noqa: E402,F401

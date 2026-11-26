"""The single-page web client served to phones and other computers (web/index.html)."""
from pathlib import Path

WEB_CLIENT = (Path(__file__).parent / "web" / "index.html").read_text(encoding="utf-8")

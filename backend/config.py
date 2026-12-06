"""Configuration constants and directory paths for Fake ID Card Detector."""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
FACES_DIR = UPLOADS_DIR / "faces"
CARDS_DIR = UPLOADS_DIR / "id_cards"
GENERATED_CARDS_DIR = UPLOADS_DIR / "generated_cards"
SCANS_DIR = DATA_DIR / "scans"
FRONTEND_DIR = BASE_DIR / "frontend"
DB_PATH = DATA_DIR / "fake_id_detector.db"
SECRET_KEY_PATH = DATA_DIR / ".session_secret"

ORG_RESET_KEY = os.environ.get("ORG_RESET_KEY", "123456")
TOKEN_TTL_SECONDS = int(os.environ.get("TOKEN_TTL_SECONDS", 60 * 60 * 12))


def ensure_directories() -> None:
    for d in (DATA_DIR, UPLOADS_DIR, FACES_DIR, CARDS_DIR, GENERATED_CARDS_DIR, SCANS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def get_session_secret() -> str:
    ensure_directories()
    env_secret = os.environ.get("SESSION_SECRET")
    if env_secret:
        return env_secret
    if SECRET_KEY_PATH.exists():
        return SECRET_KEY_PATH.read_text(encoding="utf-8").strip()
    secret = secrets.token_hex(32)
    SECRET_KEY_PATH.write_text(secret, encoding="utf-8")
    return secret

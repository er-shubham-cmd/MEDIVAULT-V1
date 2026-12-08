"""Environment-driven configuration for MediVault AI.

Never hardcodes API keys, database credentials, or signing secrets.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("MEDIVAULT_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

APP_ENV = os.getenv("APP_ENV", "development").lower()
APP_NAME = os.getenv("APP_NAME", "MediVault AI")
APP_URL = os.getenv("APP_URL", "http://localhost:8000")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8000").split(",")
    if origin.strip()
]

_dev_jwt_fallback = secrets.token_urlsafe(48)
_dev_signed_fallback = secrets.token_urlsafe(48)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or _dev_jwt_fallback
SIGNED_URL_SECRET = os.getenv("SIGNED_URL_SECRET") or _dev_signed_fallback

if APP_ENV == "production" and (
    not os.getenv("JWT_SECRET_KEY") or not os.getenv("SIGNED_URL_SECRET")
):
    raise RuntimeError(
        "JWT_SECRET_KEY and SIGNED_URL_SECRET must be explicitly configured in production."
    )

JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
SIGNED_URL_EXPIRE_SECONDS = int(os.getenv("SIGNED_URL_EXPIRE_SECONDS", "300"))
RATE_LIMIT_REQUESTS_PER_MINUTE = int(os.getenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "120"))

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'medivault.db'}")
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", str(DATA_DIR / "private_vault")))
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_SIZE_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB", "15")) * 1024 * 1024

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

ADMIN_BOOTSTRAP_EMAIL = os.getenv("ADMIN_BOOTSTRAP_EMAIL", "").strip()
ADMIN_BOOTSTRAP_PASSWORD = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "").strip()

MIGRATIONS_DIR = BASE_DIR / "database" / "migrations"

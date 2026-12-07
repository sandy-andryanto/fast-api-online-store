"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

"""Application settings, read once from the environment (a `.env` file is supported)."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_ENV = (os.getenv("APP_ENV") or "production").strip().lower()
IS_DEV = APP_ENV == "development"

DB_HOST = os.getenv("DB_HOST") or "localhost"
DB_PORT = int(os.getenv("DB_PORT") or 3306)
DB_NAME = os.getenv("DB_NAME")
DB_USERNAME = os.getenv("DB_USERNAME")
DB_PASSWORD = os.getenv("DB_PASSWORD") or ""

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = (os.getenv("ALGORITHM") or "HS256").strip().upper()
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES") or 60 * 24 * 7)

CORS_ORIGINS = [o.strip() for o in (os.getenv("CORS_ORIGINS") or "*").split(",") if o.strip()]

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def validate() -> None:
    """Fail fast with a readable message instead of a TypeError deep inside the app."""
    missing = [
        name
        for name, value in {
            "DB_NAME": DB_NAME,
            "DB_USERNAME": DB_USERNAME,
            "JWT_SECRET_KEY": JWT_SECRET_KEY,
        }.items()
        if not value
    ]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)} (see .env.example)")
    if ALGORITHM not in {"HS256", "HS384", "HS512"}:
        raise RuntimeError("ALGORITHM must be one of HS256, HS384 or HS512")

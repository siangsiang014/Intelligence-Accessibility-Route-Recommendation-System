"""Application configuration for the IARS Flask backend."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional in bare environments
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent

if load_dotenv is not None:
    load_dotenv(BASE_DIR / ".env")


class Config:
    """Default configuration loaded from environment variables."""

    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-only-change-in-production")
    DATABASE_PATH: str = os.environ.get(
        "DATABASE_PATH", str(BASE_DIR / "instance" / "iars.db")
    )
    ADMIN_USERNAME: str = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "admin123")
    MAX_SNAP_DISTANCE_M: float = float(os.environ.get("MAX_SNAP_DISTANCE_M", "100"))
    DATA_STALE_DAYS: int = int(os.environ.get("DATA_STALE_DAYS", "183"))
    DIFFICULT_SEGMENT_THRESHOLD: float = float(
        os.environ.get("DIFFICULT_SEGMENT_THRESHOLD", "2.0")
    )
    STRAIGHT_LINE_REJECT_TOLERANCE_M: float = float(
        os.environ.get("STRAIGHT_LINE_REJECT_TOLERANCE_M", "0.5")
    )

    # Cookie security defaults for admin sessions
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = os.environ.get("FLASK_ENV") == "production"
    JSON_SORT_KEYS: bool = False


class TestConfig(Config):
    """Isolated configuration for automated pytest runs."""

    TESTING: bool = True
    SECRET_KEY: str = "test-secret-key"
    DATABASE_PATH: str = ":memory:"
    SESSION_COOKIE_SECURE: bool = False

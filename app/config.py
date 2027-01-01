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


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


_IS_PRODUCTION = (
    os.environ.get("IARS_ENV", "").strip().lower() == "production"
    or os.environ.get("FLASK_ENV", "").strip().lower() == "production"
)


class Config:
    """Default configuration loaded from environment variables."""

    IS_PRODUCTION: bool = _IS_PRODUCTION
    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-only-change-in-production")
    DATABASE_PATH: str = os.environ.get(
        "DATABASE_PATH", str(BASE_DIR / "instance" / "iars.db")
    )
    ADMIN_USERNAME: str = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "admin123")
    AUTO_SEED_SAMPLE_GRAPH: bool = _env_bool("AUTO_SEED_SAMPLE_GRAPH", default=True)
    MAX_SNAP_DISTANCE_M: float = float(os.environ.get("MAX_SNAP_DISTANCE_M", "100"))
    DATA_STALE_DAYS: int = int(os.environ.get("DATA_STALE_DAYS", "183"))
    DIFFICULT_SEGMENT_THRESHOLD: float = float(
        os.environ.get("DIFFICULT_SEGMENT_THRESHOLD", "2.0")
    )
    STRAIGHT_LINE_REJECT_TOLERANCE_M: float = float(
        os.environ.get("STRAIGHT_LINE_REJECT_TOLERANCE_M", "0.5")
    )

    # Abuse & brute-force rate limits (per client IP sliding window)
    ADMIN_LOGIN_RATE_LIMIT: int = int(os.environ.get("ADMIN_LOGIN_RATE_LIMIT", "10"))
    ADMIN_LOGIN_RATE_WINDOW_S: int = int(
        os.environ.get("ADMIN_LOGIN_RATE_WINDOW_S", "300")
    )
    REPORT_SUBMIT_RATE_LIMIT: int = int(
        os.environ.get("REPORT_SUBMIT_RATE_LIMIT", "15")
    )
    REPORT_SUBMIT_RATE_WINDOW_S: int = int(
        os.environ.get("REPORT_SUBMIT_RATE_WINDOW_S", "300")
    )

    # Cookie security defaults for admin sessions (Flask 3 compatible)
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _env_bool(
        "SESSION_COOKIE_SECURE", default=_IS_PRODUCTION
    )
    JSON_SORT_KEYS: bool = False


class TestConfig(Config):
    """Isolated configuration for automated pytest runs."""

    TESTING: bool = True
    IS_PRODUCTION: bool = False
    AUTO_SEED_SAMPLE_GRAPH: bool = False
    SECRET_KEY: str = "test-secret-key"
    DATABASE_PATH: str = ":memory:"
    SESSION_COOKIE_SECURE: bool = False

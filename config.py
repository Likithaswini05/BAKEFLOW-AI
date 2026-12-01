"""Application configuration for BakeFlow AI."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
load_dotenv(BASE_DIR / ".env")


def normalize_database_url(url: str | None) -> str | None:
    """Normalize PostgreSQL URLs to explicitly use the installed psycopg2 driver.

    SQLAlchemy 2.1 defaults bare ``postgresql://`` URLs to ``psycopg`` (v3),
    whereas this project uses ``psycopg2-binary``. Converting ``postgres://``,
    ``postgresql://``, and ``postgresql+psycopg://`` to
    ``postgresql+psycopg2://`` prevents ``ModuleNotFoundError: No module named 'psycopg'``.
    """
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None

    for prefix in ("postgres://", "postgresql://", "postgresql+psycopg://"):
        if cleaned.startswith(prefix):
            return "postgresql+psycopg2://" + cleaned[len(prefix) :]
    return cleaned


class Config:
    """Base configuration loaded from environment variables with safe demo defaults."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-before-production")
    FLASK_ENV = os.environ.get("FLASK_ENV", "development")
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    TESTING = False

    # SQLAlchemy / Database settings
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    DEFAULT_SQLITE_PATH = INSTANCE_DIR / "bakeflow_dev.db"
    SQLALCHEMY_DATABASE_URI = (
        normalize_database_url(os.environ.get("DATABASE_URL"))
        or f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
    )

    # Secure session & cookie defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = True

    # Groq AI Assistant configuration
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    GROQ_TIMEOUT_SECONDS = int(os.environ.get("GROQ_TIMEOUT_SECONDS", "20"))
    CHAT_MAX_MESSAGE_LENGTH = 1000
    CHAT_RATE_LIMIT_MAX_REQUESTS = 15
    CHAT_RATE_LIMIT_WINDOW_SECONDS = 60

    # Fictional demo bakery metadata (customized via environment variables later)
    BAKERY_NAME = os.environ.get("BAKERY_NAME", "BakeFlow Demo Bakery")
    BAKERY_TAGLINE = os.environ.get(
        "BAKERY_TAGLINE",
        "Intelligence Behind Every Order. • AI-Powered Bakery Management Platform",
    )
    BAKERY_PHONE = os.environ.get("BAKERY_PHONE", "+1 (555) 014-8920")
    BAKERY_EMAIL = os.environ.get("BAKERY_EMAIL", "hello@bakeflow-demo.example")
    BAKERY_ADDRESS = os.environ.get(
        "BAKERY_ADDRESS",
        "245 Maple Sugar Lane, Sweetwater District (Fictional Demo Address)",
    )
    BAKERY_HOURS = os.environ.get(
        "BAKERY_HOURS", "Tue–Sun: 8:00 AM – 8:00 PM | Mon: Closed"
    )
    DEFAULT_CURRENCY = os.environ.get("DEFAULT_CURRENCY", "INR").strip() or "INR"


class DevelopmentConfig(Config):
    """Local development configuration."""

    DEBUG = True


class TestingConfig(Config):
    """Automated test configuration."""

    TESTING = True
    DEBUG = False
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GROQ_API_KEY = ""
    GROQ_MODEL = "llama-3.3-70b-versatile"


class ProductionConfig(Config):
    """Production configuration (expects PostgreSQL DATABASE_URL and strong SECRET_KEY)."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    PREFERRED_URL_SCHEME = "https"


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

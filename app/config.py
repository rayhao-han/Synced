import os
from datetime import timedelta
from sqlalchemy.pool import NullPool

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    CLEANUP_TOKEN = os.environ.get("CLEANUP_TOKEN", "dev-cleanup-token")
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(BASE_DIR, "..", "app.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=24)
    # Flask-Login remember cookie — keeps users signed in after the browser closes
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MB
    RATELIMIT_ENABLED = False  # disabled for local dev; re-enabled in DeploymentConfig
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
    APP_BASE_URL   = os.environ.get("APP_BASE_URL", "http://localhost:5000")

class DeploymentConfig(Config):
    RATELIMIT_ENABLED = True
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    # Neon (and some providers) give postgres:// — SQLAlchemy requires postgresql://
    _raw_db_url = os.environ.get("DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "..", "app.db"))
    SQLALCHEMY_DATABASE_URI = _raw_db_url.replace("postgres://", "postgresql://", 1)
    # NullPool is required for serverless: each function invocation gets its own connection,
    # there is no persistent process to hold a pool across requests
    SQLALCHEMY_ENGINE_OPTIONS = {"poolclass": NullPool}

class TestConfig(Config):
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    TESTING = True
    RATELIMIT_ENABLED = False
    WTF_CSRF_ENABLED = False

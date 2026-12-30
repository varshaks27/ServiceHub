import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

SECRET_KEY = os.getenv("SERVICEHUB_SECRET_KEY")
DEBUG = os.getenv("SERVICEHUB_DEBUG", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}
TESTING = False
MAX_CONTENT_LENGTH = 16 * 1024
SQLALCHEMY_DATABASE_URI = (
    os.getenv("SERVICEHUB_DATABASE_URI", "sqlite:///servicehub.db").strip()
    or "sqlite:///servicehub.db"
)
SQLALCHEMY_TRACK_MODIFICATIONS = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = (
    os.getenv("SESSION_COOKIE_SAMESITE", "Lax").strip() or "Lax"
)
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}
PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
CORS_ORIGINS = tuple(
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "SERVICEHUB_CORS_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500",
    ).split(",")
    if origin.strip()
)
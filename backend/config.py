import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def normalize_database_uri(uri: str | None, *, is_render: bool = False) -> str:
    normalized = (uri or "").strip()
    if not normalized:
        if is_render:
            raise RuntimeError(
                "SERVICEHUB_DATABASE_URI must be configured on Render."
            )
        return "sqlite:///servicehub.db"
    if is_render and normalized.lower().startswith("sqlite:"):
        raise RuntimeError(
            "Render requires a non-SQLite SERVICEHUB_DATABASE_URI."
        )
    if normalized.startswith("postgres://"):
        return "postgresql://" + normalized[len("postgres://"):]
    return normalized


def _session_cookie_secure(render_value: str | None, configured_value: str | None) -> bool:
    if (render_value or "").strip().lower() == "true":
        return True
    return (configured_value or "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _configured_cors_origins(
    configured_value: str | None,
    render_external_url: str | None,
    render_value: str | None,
) -> tuple[str, ...]:
    is_render = (render_value or "").strip().lower() == "true"
    value = (
        configured_value
        if configured_value is not None
        else (
            ""
            if is_render
            else (
                "http://127.0.0.1:5000,http://localhost:5000,"
                "http://127.0.0.1:5500,http://localhost:5500"
            )
        )
    )
    origins = [
        origin.strip().rstrip("/")
        for origin in value.split(",")
        if origin.strip()
    ]
    if not is_render:
        for origin in (
            "http://127.0.0.1:5000",
            "http://localhost:5000",
            "http://127.0.0.1:5500",
            "http://localhost:5500",
        ):
            if origin not in origins:
                origins.append(origin)
    render_origin = (render_external_url or "").strip().rstrip("/")
    if render_origin and render_origin not in origins:
        origins.append(render_origin)
    return tuple(origins)


RENDER = os.getenv("RENDER", "").strip().lower() == "true"
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
SECRET_KEY = os.getenv("SERVICEHUB_SECRET_KEY")
DEBUG = os.getenv("SERVICEHUB_DEBUG", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}
TESTING = False
MAX_CONTENT_LENGTH = 16 * 1024
SQLALCHEMY_DATABASE_URI = normalize_database_uri(
    os.getenv("SERVICEHUB_DATABASE_URI"),
    is_render=RENDER,
)
SQLALCHEMY_TRACK_MODIFICATIONS = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = (
    os.getenv("SESSION_COOKIE_SAMESITE", "Lax").strip() or "Lax"
)
SESSION_COOKIE_SECURE = _session_cookie_secure(
    os.getenv("RENDER"),
    os.getenv("SESSION_COOKIE_SECURE"),
)
PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
CORS_ORIGINS = _configured_cors_origins(
    os.getenv("SERVICEHUB_CORS_ORIGINS"),
    RENDER_EXTERNAL_URL,
    "true" if RENDER else None,
)
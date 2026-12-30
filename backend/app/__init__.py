from pathlib import Path, PurePosixPath
from typing import Any, Mapping
from urllib.parse import urlsplit

import click
from flask import Flask, abort, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

db = SQLAlchemy()

_UNSAFE_API_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_PUBLIC_FRONTEND_DIRECTORIES = frozenset(
    {"assets", "css", "fonts", "icons", "images", "img", "js"}
)
_PRIVATE_ASSET_SUFFIXES = frozenset(
    {
        ".db",
        ".db-shm",
        ".db-wal",
        ".env",
        ".key",
        ".pem",
        ".py",
        ".pyc",
        ".pyo",
        ".sqlite",
        ".sqlite-shm",
        ".sqlite-wal",
        ".sqlite3",
        ".sqlite3-shm",
        ".sqlite3-wal",
    }
)


def _normalized_origin(value: str, *, allow_path: bool = False) -> str | None:
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError:
        return None

    scheme = parsed.scheme.lower()
    hostname = parsed.hostname
    if (
        scheme not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or (not allow_path and (parsed.path not in {"", "/"} or parsed.query or parsed.fragment))
    ):
        return None

    hostname = hostname.lower()
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    default_port = 443 if scheme == "https" else 80
    if port is not None and port != default_port:
        hostname = f"{hostname}:{port}"
    return f"{scheme}://{hostname}"


def _origin_authority(value: str) -> tuple[str, int] | None:
    normalized = _normalized_origin(value)
    if normalized is None:
        return None
    parsed = urlsplit(normalized)
    default_port = 443 if parsed.scheme == "https" else 80
    return parsed.hostname or "", parsed.port or default_port


def _render_request_authority(value: str) -> tuple[str, int] | None:
    try:
        parsed = urlsplit(f"//{value}")
        port = parsed.port
    except ValueError:
        return None
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return None
    return parsed.hostname.lower(), port or 443


def _enable_sqlite_foreign_keys(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_app(config_overrides: Mapping[str, Any] | None = None) -> Flask:
    from . import models
    from .routes import api_bp

    instance_path = Path(__file__).resolve().parent.parent / "instance"
    instance_path.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__, instance_path=str(instance_path))

    # Resolve config.py from the backend directory, independent of the launch directory.
    config_path = Path(__file__).resolve().parent.parent / "config.py"
    app.config.from_pyfile(str(config_path))
    if config_overrides:
        app.config.update(config_overrides)

    secret_key = app.config.get("SECRET_KEY")
    if not isinstance(secret_key, str) or len(secret_key) < 32:
        raise RuntimeError(
            "Set SERVICEHUB_SECRET_KEY to a secret of at least 32 characters "
            "in backend/.env or the process environment."
        )

    db.init_app(app)
    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            event.listen(db.engine, "connect", _enable_sqlite_foreign_keys)

    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
    )

    app.register_blueprint(api_bp)

    frontend_directory = Path(__file__).resolve().parents[2] / "frontend"

    @app.before_request
    def validate_api_request_origin():
        if (
            not request.path.startswith("/api/")
            or request.method not in _UNSAFE_API_METHODS
        ):
            return None

        allowed_origins = {
            normalized
            for value in app.config["CORS_ORIGINS"]
            if (normalized := _normalized_origin(value)) is not None
        }
        if app.config.get("RENDER"):
            trusted_authorities = {
                authority
                for value in allowed_origins
                if (authority := _origin_authority(value)) is not None
            }
            if _render_request_authority(request.host) not in trusted_authorities:
                return jsonify(
                    status="error",
                    message="Request origin is not allowed.",
                ), 403

        origin_header = request.headers.get("Origin")
        if origin_header is not None:
            origin = _normalized_origin(origin_header)
        else:
            if request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
                origin = None
            else:
                referer = request.headers.get("Referer")
                origin = (
                    _normalized_origin(referer, allow_path=True)
                    if referer
                    else None
                )

        if origin not in allowed_origins:
            return jsonify(
                status="error",
                message="Request origin is not allowed.",
            ), 403
        return None

    @app.get("/")
    @app.get("/index.html")
    def frontend_index():
        return send_from_directory(frontend_directory, "index.html")

    @app.get("/<path:asset_path>")
    def frontend_asset(asset_path):
        parts = PurePosixPath(asset_path).parts
        asset_suffix = PurePosixPath(asset_path).suffix.lower()
        if (
            not parts
            or parts[0] not in _PUBLIC_FRONTEND_DIRECTORIES
            or any(part.startswith(".") or part == ".." for part in parts)
            or asset_suffix in _PRIVATE_ASSET_SUFFIXES
        ):
            abort(404)
        return send_from_directory(frontend_directory, asset_path)

    @app.cli.command("init-db")
    def init_db_command():
        db.create_all()
        click.echo(f"Initialized {len(models.__all__)} database tables.")

    @app.cli.command("seed-categories")
    def seed_categories_command():
        from .services.category_service import seed_default_categories

        try:
            added = seed_default_categories()
        except SQLAlchemyError as error:
            db.session.rollback()
            app.logger.error(
                "Category seeding failed (%s).",
                type(error).__name__,
            )
            raise click.ClickException(
                "Service categories could not be seeded."
            ) from error
        click.echo(f"Added {added} service categories.")

    @app.cli.command("seed-demo-data")
    @click.option(
        "--yes",
        "-y",
        is_flag=True,
        help="Seed without an interactive confirmation.",
    )
    def seed_demo_data_command(yes):
        from .services.category_service import DEFAULT_CATEGORIES
        from .services.demo_data_service import (
            DEMO_PROVIDERS,
            DEMO_SERVICES,
            DemoDataConflictError,
            seed_demo_data,
        )

        click.echo(
            "This command adds missing ServiceHub demo data "
            f"(up to {len(DEFAULT_CATEGORIES)} categories):"
        )
        for name, _ in DEFAULT_CATEGORIES:
            click.echo(f"  - {name}")
        click.echo(
            f"Up to {len(DEMO_PROVIDERS)} fictional approved provider accounts "
            f"and {len(DEMO_SERVICES)} illustrative sample service listings."
        )
        click.echo(
            "Listings are marked as demos with illustrative INR prices, not real "
            "customer offers. No customer accounts, bookings, or reviews are "
            "created. Existing records are never overwritten; identity conflicts "
            "abort the transaction."
        )
        click.echo(
            "Provider passwords are random, stored only as hashes, and never "
            "displayed."
        )
        if not yes and not click.confirm("Continue?", default=False):
            click.echo("Demo data seeding cancelled; no data was added.")
            return

        try:
            result = seed_demo_data()
        except DemoDataConflictError as error:
            raise click.ClickException(str(error)) from error
        except SQLAlchemyError as error:
            db.session.rollback()
            app.logger.error(
                "Demo data seeding failed (%s).",
                type(error).__name__,
            )
            raise click.ClickException(
                "Demo data could not be seeded."
            ) from error

        click.echo(
            "Added "
            f"{result['categories_added']} categories, "
            f"{result['providers_added']} demo providers, and "
            f"{result['services_added']} sample services."
        )

    @app.cli.command("create-admin")
    def create_admin_command():
        from .services.auth_service import (
            DuplicateEmailError,
            InputValidationError,
            create_admin_account,
        )

        payload = {
            "full_name": click.prompt("Full name"),
            "email": click.prompt("Email"),
            "phone": click.prompt("Phone"),
            "address": click.prompt("Address"),
            "password": click.prompt(
                "Password",
                hide_input=True,
                confirmation_prompt=True,
            ),
        }
        try:
            user = create_admin_account(payload)
        except (DuplicateEmailError, InputValidationError) as error:
            raise click.ClickException(str(error)) from error
        except SQLAlchemyError as error:
            db.session.rollback()
            app.logger.error(
                "Admin account creation failed (%s).",
                type(error).__name__,
            )
            raise click.ClickException(
                "The admin account could not be created."
            ) from error

        click.echo(f"Admin account created for {user.email}.")

    return app


def initialize_database(app: Flask) -> dict[str, int] | None:
    from .services.demo_data_service import (
        DemoDataConflictError,
        seed_demo_data,
    )

    with app.app_context():
        try:
            db.create_all()
            return seed_demo_data()
        except DemoDataConflictError as error:
            app.logger.warning(
                "Automatic demo-data seeding was skipped: %s",
                error,
            )
            return None
        except SQLAlchemyError as error:
            db.session.rollback()
            app.logger.error(
                "Automatic SQLite initialization failed (%s).",
                type(error).__name__,
            )
            raise
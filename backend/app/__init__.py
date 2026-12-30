from pathlib import Path
from typing import Any, Mapping

import click
from flask import Flask
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

db = SQLAlchemy()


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
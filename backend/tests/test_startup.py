import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]


class ApplicationStartupTests(unittest.TestCase):
    def test_web_entrypoint_initializes_and_seeds_its_configured_sqlite_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "servicehub-startup.db"
            environment = os.environ.copy()
            environment["SERVICEHUB_DATABASE_URI"] = (
                f"sqlite:///{database_path.as_posix()}"
            )
            environment["SERVICEHUB_SECRET_KEY"] = (
                "test-only-secret-key-with-at-least-32-characters"
            )
            environment["RENDER"] = "true"
            environment.pop("FLASK_RUN_FROM_CLI", None)
            script = """
import run
from sqlalchemy import func, inspect, select
from app import db
from app.models import Service, ServiceCategory, ServiceProvider

with run.app.app_context():
    assert set(inspect(db.engine).get_table_names()) == {
        "users", "service_providers", "service_categories",
        "services", "bookings", "reviews",
    }
    assert db.session.scalar(select(func.count(ServiceCategory.id))) == 10
    assert db.session.scalar(select(func.count(ServiceProvider.id))) == 4
    assert db.session.scalar(select(func.count(Service.id))) == 15
print("STARTUP_OK")
"""
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=BACKEND_DIRECTORY,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("STARTUP_OK", result.stdout)
            self.assertTrue(database_path.exists())

    def test_flask_cli_seeder_keeps_its_confirmation_before_writing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "servicehub-cli.db"
            environment = os.environ.copy()
            environment["SERVICEHUB_DATABASE_URI"] = (
                f"sqlite:///{database_path.as_posix()}"
            )
            environment["SERVICEHUB_SECRET_KEY"] = (
                "test-only-secret-key-with-at-least-32-characters"
            )
            environment["RENDER"] = "true"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "flask",
                    "--app",
                    "run",
                    "seed-demo-data",
                ],
                cwd=BACKEND_DIRECTORY,
                env=environment,
                input="n\n",
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("seeding cancelled", result.stdout.lower())
            self.assertFalse(database_path.exists())


if __name__ == "__main__":
    unittest.main()

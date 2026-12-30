import unittest

from config import (
    _configured_cors_origins,
    _session_cookie_secure,
    normalize_database_uri,
)


class DatabaseUriConfigurationTests(unittest.TestCase):
    def test_missing_or_blank_uri_defaults_to_local_sqlite(self):
        self.assertEqual(normalize_database_uri(None), "sqlite:///servicehub.db")
        self.assertEqual(normalize_database_uri("   "), "sqlite:///servicehub.db")

    def test_sqlite_uri_is_accepted_for_render(self):
        uri = "sqlite:///servicehub.db"
        self.assertEqual(normalize_database_uri(uri), uri)

    def test_non_sqlite_uri_is_rejected_without_exposing_it(self):
        uri = "postgresql://user:private-password@db.example.test/servicehub"

        with self.assertRaisesRegex(
            RuntimeError,
            "Only SQLite database URLs are supported",
        ) as error:
            normalize_database_uri(uri)

        self.assertNotIn("private-password", str(error.exception))
        self.assertNotIn(uri, str(error.exception))

    def test_custom_sqlite_uri_is_preserved(self):
        uri = "sqlite:////var/data/servicehub.db"
        self.assertEqual(normalize_database_uri(uri), uri)

    def test_render_forces_secure_session_cookie_without_changing_local_default(self):
        self.assertFalse(_session_cookie_secure(None, None))
        self.assertFalse(_session_cookie_secure(None, "false"))
        self.assertTrue(_session_cookie_secure(None, "true"))
        self.assertTrue(_session_cookie_secure("true", "false"))

    def test_render_external_url_is_added_to_trusted_origins(self):
        origins = _configured_cors_origins(
            "http://localhost:5500",
            "https://servicehub.onrender.com",
            "true",
        )
        self.assertEqual(
            origins,
            ("http://localhost:5500", "https://servicehub.onrender.com"),
        )

    def test_render_defaults_to_only_its_own_origin(self):
        origins = _configured_cors_origins(
            None,
            "https://servicehub.onrender.com",
            "true",
        )
        self.assertEqual(origins, ("https://servicehub.onrender.com",))

    def test_local_development_keeps_live_server_origins(self):
        origins = _configured_cors_origins(None, None, None)
        self.assertEqual(
            origins,
            (
                "http://127.0.0.1:5000",
                "http://localhost:5000",
                "http://127.0.0.1:5500",
                "http://localhost:5500",
            ),
        )


if __name__ == "__main__":
    unittest.main()

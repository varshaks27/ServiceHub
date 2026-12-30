import tempfile
import unittest
from pathlib import Path

from app import create_app, db
from app.models import User


class SingleOriginDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "servicehub-deployment-test.db"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
                "CORS_ORIGINS": (
                    "http://localhost:5000",
                    "http://localhost:5500",
                    "http://127.0.0.1:5000",
                    "http://127.0.0.1:5500",
                ),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.client = self.app.test_client()
        self.app.add_url_rule(
            "/api/test/origin",
            endpoint="test_origin_probe",
            view_func=lambda: ("accepted", 200),
            methods=["POST", "PUT", "PATCH", "DELETE"],
        )

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def test_root_and_frontend_assets_are_served(self):
        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("text/html", index.content_type)
        self.assertIn(b"ServiceHub", index.data)
        self.assertEqual(self.client.get("/index.html").status_code, 200)

        for path, content_type in (
            ("/css/style.css", "text/css"),
            ("/js/api.js", "javascript"),
            ("/js/app.js", "javascript"),
            ("/js/startup.mjs", "javascript"),
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(content_type, response.content_type)

    def test_frontend_routes_do_not_expose_private_files(self):
        for path in (
            "/.env",
            "/backend/config.py",
            "/instance/servicehub.db",
            "/assets/../../backend/config.py",
        ):
            with self.subTest(path=path):
                self.assertNotEqual(self.client.get(path).status_code, 200)

    def test_api_health_remains_available(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "success")

    def test_same_origin_and_configured_local_live_server_origins_are_allowed(self):
        for origin in (
            "http://localhost:5000",
            "http://localhost:5500",
            "http://127.0.0.1:5000",
            "http://127.0.0.1:5500",
        ):
            with self.subTest(origin=origin):
                response = self.client.post(
                    "/api/test/origin",
                    json={},
                    headers={"Origin": origin},
                )
                self.assertEqual(response.status_code, 200)

    def test_render_origin_requires_matching_configured_host(self):
        render_origin = "https://servicehub.onrender.com"
        self.app.config.update(
            RENDER=True,
            RENDER_EXTERNAL_URL=render_origin,
            CORS_ORIGINS=(render_origin,),
        )
        response = self.client.post(
            "/api/test/origin",
            json={},
            headers={
                "Origin": render_origin,
                "Host": "servicehub.onrender.com",
            },
        )
        self.assertEqual(response.status_code, 200)

        different_host = self.client.post(
            "/api/test/origin",
            json={},
            headers={
                "Origin": render_origin,
                "Host": "attacker.example",
            },
        )
        self.assertEqual(different_host.status_code, 403)

    def test_render_origin_rejects_different_ports(self):
        render_origin = "https://servicehub.onrender.com"
        self.app.config.update(
            RENDER=True,
            RENDER_EXTERNAL_URL=render_origin,
            CORS_ORIGINS=(render_origin,),
        )
        for origin, host in (
            ("https://servicehub.onrender.com:444", "servicehub.onrender.com"),
            (render_origin, "servicehub.onrender.com:444"),
        ):
            with self.subTest(origin=origin, host=host):
                response = self.client.post(
                    "/api/test/origin",
                    json={},
                    headers={"Origin": origin, "Host": host},
                )
                self.assertEqual(response.status_code, 403)

    def test_null_and_malformed_origins_are_rejected(self):
        render_origin = "https://servicehub.onrender.com"
        self.app.config.update(
            RENDER=True,
            RENDER_EXTERNAL_URL=render_origin,
            CORS_ORIGINS=(render_origin,),
        )
        for origin in (
            "null",
            "https://servicehub.onrender.com:bad-port",
            "https://servicehub.onrender.com/path",
        ):
            with self.subTest(origin=origin):
                response = self.client.post(
                    "/api/test/origin",
                    json={},
                    headers={
                        "Origin": origin,
                        "Host": "servicehub.onrender.com",
                    },
                )
                self.assertEqual(response.status_code, 403)

    def test_mismatched_origin_is_rejected_for_all_unsafe_methods(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                response = self.client.open(
                    "/api/test/origin",
                    method=method,
                    json={},
                    headers={"Origin": "https://attacker.example"},
                )
                self.assertEqual(response.status_code, 403)

    def test_missing_origin_uses_referer_or_is_rejected(self):
        accepted = self.client.post(
            "/api/test/origin",
            json={},
            headers={"Referer": "http://localhost:5000/account"},
        )
        self.assertEqual(accepted.status_code, 200)

        missing = self.client.post("/api/test/origin", json={})
        self.assertEqual(missing.status_code, 403)

        cross_site = self.client.post(
            "/api/test/origin",
            json={},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(cross_site.status_code, 403)

    def test_authenticated_state_change_still_rejects_cross_origin(self):
        with self.app.app_context():
            db.create_all()
            customer = User(
                full_name="Origin Test Customer",
                email="origin-customer@example.test",
                phone="555-0100",
                address="1 Test Road",
                role="customer",
            )
            customer.set_password("Secure-test-password-1")
            db.session.add(customer)
            db.session.commit()

        login = self.client.post(
            "/api/auth/login",
            json={
                "email": "origin-customer@example.test",
                "password": "Secure-test-password-1",
            },
            headers={"Origin": "http://localhost:5000"},
        )
        self.assertEqual(login.status_code, 200)

        response = self.client.patch(
            "/api/customer/profile",
            json={"full_name": "Changed Name"},
            headers={"Origin": "https://attacker.example"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()

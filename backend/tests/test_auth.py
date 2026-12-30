import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from app import create_app, db
from app.models import (
    Booking,
    Review,
    Service,
    ServiceCategory,
    ServiceProvider,
    User,
)
from app.services.auth_decorators import roles_required


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "servicehub-test.db"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
                "CORS_ORIGINS": ("http://localhost:5500",),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_ORIGIN"] = "http://localhost:5500"

        def customer_only():
            return {"status": "success"}, 200

        self.app.add_url_rule(
            "/api/test/customer-only",
            view_func=roles_required("customer")(customer_only),
        )

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def create_tables(self):
        with self.app.app_context():
            db.create_all()

    def register_customer(self, **overrides):
        payload = {
            "full_name": "Test Customer",
            "email": "customer@example.test",
            "phone": "+1 555 0100",
            "address": "100 Test Street",
            "password": "Secure-test-password-1",
        }
        payload.update(overrides)
        return self.client.post("/api/auth/register/customer", json=payload)

    def register_provider(self, **overrides):
        payload = {
            "full_name": "Test Provider",
            "email": "provider@example.test",
            "phone": "+1 555 0200",
            "address": "200 Test Street",
            "password": "Secure-test-password-2",
            "business_name": "Test Repairs",
            "description": "Home repair services for testing.",
            "experience_years": 5,
        }
        payload.update(overrides)
        return self.client.post("/api/auth/register/provider", json=payload)

    def login(self, email, password):
        return self.client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )

    def create_category(self, name="Electrical"):
        with self.app.app_context():
            category = ServiceCategory(name=name, description=f"{name} services.")
            db.session.add(category)
            db.session.commit()
            return category.id

    def approve_provider(self, email="provider@example.test"):
        with self.app.app_context():
            provider = db.session.scalar(
                select(ServiceProvider)
                .join(ServiceProvider.user)
                .where(User.email == email)
            )
            provider.approval_status = "approved"
            db.session.commit()
            return provider.id

    def service_payload(self, category_id, **overrides):
        payload = {
            "title": "Leaking pipe repair",
            "description": "Repair leaking pipes and fixtures.",
            "category_id": category_id,
            "price": "85.00",
            "duration_minutes": 60,
            "is_available": True,
        }
        payload.update(overrides)
        return payload

    def test_init_db_creates_all_six_tables_without_seed_data(self):
        result = self.app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0, result.output)
        with self.app.app_context():
            self.assertEqual(
                set(inspect(db.engine).get_table_names()),
                {
                    "users",
                    "service_providers",
                    "service_categories",
                    "services",
                    "bookings",
                    "reviews",
                },
            )
            self.assertEqual(db.session.scalar(select(db.func.count(User.id))), 0)
            self.assertEqual(
                db.session.execute(text("PRAGMA foreign_keys")).scalar_one(),
                1,
            )

    def test_customer_registration_hashes_password_and_ignores_role_input(self):
        self.create_tables()
        response = self.register_customer(role="admin")

        self.assertEqual(response.status_code, 201)
        user_data = response.get_json()["data"]["user"]
        self.assertEqual(user_data["role"], "customer")
        self.assertNotIn("password_hash", user_data)
        with self.app.app_context():
            user = db.session.scalar(select(User).where(User.email == "customer@example.test"))
            self.assertNotEqual(user.password_hash, "Secure-test-password-1")
            self.assertTrue(check_password_hash(user.password_hash, "Secure-test-password-1"))

    def test_duplicate_email_is_case_insensitive(self):
        self.create_tables()
        self.assertEqual(self.register_customer().status_code, 201)

        response = self.register_customer(email="CUSTOMER@example.test")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["status"], "error")

    def test_registration_validates_required_fields(self):
        self.create_tables()
        response = self.client.post(
            "/api/auth/register/customer",
            json={"full_name": "Missing details"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.get_json()["errors"])
        self.assertIn("password", response.get_json()["errors"])

    def test_provider_registration_creates_pending_provider_and_user(self):
        self.create_tables()
        response = self.register_provider()

        self.assertEqual(response.status_code, 201)
        user_data = response.get_json()["data"]["user"]
        self.assertEqual(user_data["role"], "provider")
        self.assertEqual(
            user_data["service_provider"]["approval_status"],
            "pending",
        )
        with self.app.app_context():
            user = db.session.scalar(
                select(User).where(User.email == "provider@example.test")
            )
            provider = db.session.scalar(
                select(ServiceProvider).where(ServiceProvider.user_id == user.id)
            )
            self.assertIsNotNone(provider)
            self.assertEqual(provider.user, user)

    def test_customer_dashboard_profile_and_provider_route_restriction(self):
        self.create_tables()
        self.assertEqual(self.register_customer().status_code, 201)
        self.assertEqual(self.client.get("/api/customer/dashboard").status_code, 401)
        self.assertEqual(
            self.login("customer@example.test", "Secure-test-password-1").status_code,
            200,
        )

        dashboard = self.client.get("/api/customer/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(
            dashboard.get_json()["data"]["available_service_count"],
            0,
        )
        updated = self.client.patch(
            "/api/customer/profile",
            json={"full_name": "Updated Customer", "phone": "+1 555 0199"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["data"]["user"]["full_name"], "Updated Customer")
        self.assertEqual(self.client.get("/api/provider/dashboard").status_code, 403)

    def test_provider_can_manage_owned_services_but_not_other_providers_services(self):
        self.create_tables()
        category_id = self.create_category()
        self.assertEqual(self.register_provider().status_code, 201)
        self.approve_provider()
        self.assertEqual(
            self.register_provider(
                email="other-provider@example.test",
                business_name="Other Repairs",
            ).status_code,
            201,
        )
        self.approve_provider("other-provider@example.test")
        self.assertEqual(
            self.login("provider@example.test", "Secure-test-password-2").status_code,
            200,
        )
        profile = self.client.patch(
            "/api/provider/profile",
            json={
                "business_name": "Updated Repairs",
                "description": "Updated service profile.",
                "experience_years": 8,
            },
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(
            profile.get_json()["data"]["provider"]["business_name"],
            "Updated Repairs",
        )

        created = self.client.post(
            "/api/provider/services",
            json=self.service_payload(category_id, provider_id=999),
        )
        self.assertEqual(created.status_code, 400)
        created = self.client.post(
            "/api/provider/services",
            json=self.service_payload(category_id),
        )
        self.assertEqual(created.status_code, 201)
        service_id = created.get_json()["data"]["service"]["id"]
        updated = self.client.patch(
            f"/api/provider/services/{service_id}",
            json={"title": "Updated pipe repair", "price": "95.00"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            updated.get_json()["data"]["service"]["title"],
            "Updated pipe repair",
        )
        self.assertEqual(
            len(self.client.get("/api/provider/services").get_json()["data"]["services"]),
            1,
        )

        self.client.post("/api/auth/logout", json={})
        self.assertEqual(
            self.login("other-provider@example.test", "Secure-test-password-2").status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/provider/services/{service_id}",
                json={"title": "Unauthorized edit"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/provider/services/{service_id}").status_code,
            404,
        )

    def test_pending_provider_can_create_draft_but_cannot_publish(self):
        self.create_tables()
        category_id = self.create_category()
        self.assertEqual(self.register_provider().status_code, 201)
        self.assertEqual(
            self.login("provider@example.test", "Secure-test-password-2").status_code,
            200,
        )

        rejected = self.client.post(
            "/api/provider/services",
            json=self.service_payload(category_id),
        )
        self.assertEqual(rejected.status_code, 403)
        draft = self.client.post(
            "/api/provider/services",
            json=self.service_payload(category_id, is_available=False),
        )
        self.assertEqual(draft.status_code, 201)
        service_id = draft.get_json()["data"]["service"]["id"]
        publish = self.client.patch(
            f"/api/provider/services/{service_id}",
            json={"is_available": True},
        )
        self.assertEqual(publish.status_code, 403)

    def test_catalog_search_category_filter_and_public_visibility(self):
        self.create_tables()
        electrical_id = self.create_category("Electrical")
        plumbing_id = self.create_category("Plumbing")
        self.assertEqual(self.register_provider().status_code, 201)
        self.approve_provider()
        self.assertEqual(
            self.login("provider@example.test", "Secure-test-password-2").status_code,
            200,
        )
        public = self.client.post(
            "/api/provider/services",
            json=self.service_payload(electrical_id),
        )
        self.assertEqual(public.status_code, 201)
        public_id = public.get_json()["data"]["service"]["id"]
        other_category = self.client.post(
            "/api/provider/services",
            json=self.service_payload(
                plumbing_id,
                title="Drain cleaning",
                description="Clean clogged drains.",
            ),
        )
        self.assertEqual(other_category.status_code, 201)
        unpublished = self.client.post(
            "/api/provider/services",
            json=self.service_payload(
                plumbing_id,
                title="Private drain service",
                is_available=False,
            ),
        )
        self.assertEqual(unpublished.status_code, 201)
        self.client.post("/api/auth/logout", json={})

        search = self.client.get("/api/services?q=leaking")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(
            [item["id"] for item in search.get_json()["data"]["services"]],
            [public_id],
        )
        filtered = self.client.get(f"/api/services?category_id={electrical_id}")
        self.assertEqual(
            [item["category"]["id"] for item in filtered.get_json()["data"]["services"]],
            [electrical_id],
        )
        unpublished_search = self.client.get("/api/services?q=private")
        self.assertEqual(unpublished_search.status_code, 200)
        self.assertEqual(
            unpublished_search.get_json()["data"]["services"],
            [],
        )
        details = self.client.get(f"/api/services/{public_id}")
        self.assertEqual(details.status_code, 200)
        self.assertEqual(
            details.get_json()["data"]["service"]["provider"]["business_name"],
            "Test Repairs",
        )

    def test_seed_categories_is_idempotent_and_public_categories_are_active(self):
        self.create_tables()
        runner = self.app.test_cli_runner()
        first = runner.invoke(args=["seed-categories"])
        second = runner.invoke(args=["seed-categories"])
        self.assertEqual(first.exit_code, 0, first.output)
        self.assertEqual(second.exit_code, 0, second.output)
        with self.app.app_context():
            self.assertEqual(
                db.session.scalar(select(db.func.count(ServiceCategory.id))),
                10,
            )
        response = self.client.get("/api/categories")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()["data"]["categories"]), 10)

    def test_service_booking_review_relationships_and_price_constraint(self):
        self.create_tables()
        self.assertEqual(self.register_customer().status_code, 201)
        self.assertEqual(self.register_provider().status_code, 201)

        with self.app.app_context():
            customer = db.session.scalar(
                select(User).where(User.email == "customer@example.test")
            )
            provider = db.session.scalar(
                select(ServiceProvider)
                .join(ServiceProvider.user)
                .where(User.email == "provider@example.test")
            )
            category = ServiceCategory(name="Repairs")
            service = Service(
                provider=provider,
                category=category,
                title="Test repair",
                description="Repair description",
                price=Decimal("75.00"),
                duration_minutes=60,
            )
            booking = Booking(
                customer=customer,
                service=service,
                scheduled_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
                total_price=Decimal("75.00"),
            )
            review = Review(
                booking=booking,
                customer=customer,
                provider=provider,
                rating=5,
                comment="Completed as expected.",
            )
            db.session.add_all([category, service, booking, review])
            db.session.commit()

            self.assertEqual(booking.service.provider.user, provider.user)
            self.assertEqual(booking.service.category.name, "Repairs")
            self.assertEqual(booking.review.rating, 5)
            self.assertEqual(review.provider, provider)

            invalid_service = Service(
                provider=provider,
                category=category,
                title="Invalid price",
                description="Must be rejected by the database constraint.",
                price=Decimal("-1.00"),
                duration_minutes=30,
            )
            db.session.add(invalid_service)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_login_me_logout_and_invalid_password(self):
        self.create_tables()
        self.assertEqual(self.register_customer().status_code, 201)

        bad_login = self.client.post(
            "/api/auth/login",
            json={
                "email": "customer@example.test",
                "password": "incorrect-password",
            },
        )
        self.assertEqual(bad_login.status_code, 401)

        login = self.client.post(
            "/api/auth/login",
            json={
                "email": "CUSTOMER@example.test",
                "password": "Secure-test-password-1",
            },
        )
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("password_hash", login.get_json()["data"]["user"])
        session_cookie = login.headers.get("Set-Cookie", "")
        self.assertIn("HttpOnly", session_cookie)
        self.assertIn("SameSite=Lax", session_cookie)
        self.assertNotIn("Secure", session_cookie)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

        logout = self.client.post("/api/auth/logout", json={})
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_inactive_account_cannot_log_in(self):
        self.create_tables()
        self.assertEqual(self.register_customer().status_code, 201)
        with self.app.app_context():
            user = db.session.scalar(select(User).where(User.email == "customer@example.test"))
            user.is_active = False
            db.session.commit()

        response = self.client.post(
            "/api/auth/login",
            json={
                "email": "customer@example.test",
                "password": "Secure-test-password-1",
            },
        )
        self.assertEqual(response.status_code, 401)

    def test_current_user_requires_login_and_role_decorator_enforces_role(self):
        self.create_tables()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(
            self.client.get("/api/test/customer-only").status_code,
            401,
        )
        self.assertEqual(self.register_provider().status_code, 201)
        self.client.post(
            "/api/auth/login",
            json={
                "email": "provider@example.test",
                "password": "Secure-test-password-2",
            },
        )
        self.assertEqual(
            self.client.get("/api/test/customer-only").status_code,
            403,
        )

        self.register_customer()
        self.client.post(
            "/api/auth/login",
            json={
                "email": "customer@example.test",
                "password": "Secure-test-password-1",
            },
        )
        self.assertEqual(
            self.client.get("/api/test/customer-only").status_code,
            200,
        )

    def test_create_admin_is_available_only_as_controlled_cli_command(self):
        self.create_tables()
        result = self.app.test_cli_runner().invoke(
            args=["create-admin"],
            input=(
                "Admin User\n"
                "admin@example.test\n"
                "+1 555 0300\n"
                "300 Test Street\n"
                "Secure-admin-password-3\n"
                "Secure-admin-password-3\n"
            ),
        )
        self.assertEqual(result.exit_code, 0, result.output)
        with self.app.app_context():
            admin = db.session.scalar(
                select(User).where(User.email == "admin@example.test")
            )
            self.assertEqual(admin.role, "admin")

    def test_credentials_cors_and_existing_health_endpoint(self):
        preflight = self.client.options(
            "/api/auth/login",
            headers={
                "Origin": "http://localhost:5500",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(
            preflight.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5500",
        )
        self.assertEqual(
            preflight.headers.get("Access-Control-Allow-Credentials"),
            "true",
        )
        denied_preflight = self.client.options(
            "/api/auth/login",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertIsNone(
            denied_preflight.headers.get("Access-Control-Allow-Origin")
        )

        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "status": "success",
                "message": "ServiceHub API is running",
            },
        )


if __name__ == "__main__":
    unittest.main()

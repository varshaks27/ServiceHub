import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, inspect, select

from app import create_app, db, initialize_database
from app.models import (
    Booking,
    Review,
    Service,
    ServiceCategory,
    ServiceProvider,
    User,
)
from app.services.category_service import DEFAULT_CATEGORIES
from app.services.demo_data_service import DEMO_PROVIDERS, DEMO_SERVICES


class DemoDataTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "servicehub-demo-test.db"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
                "CORS_ORIGINS": ("http://localhost:5500",),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.runner = self.app.test_cli_runner()
        result = self.runner.invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_ORIGIN"] = "http://localhost:5500"

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def _count(self, model):
        with self.app.app_context():
            return db.session.scalar(select(func.count(model.id)))

    def test_startup_creates_tables_and_seeds_idempotently(self):
        database_path = Path(self.temp_dir.name) / "servicehub-startup-test.db"
        startup_app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
                "CORS_ORIGINS": ("http://localhost:5500",),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        try:
            first = initialize_database(startup_app)
            self.assertEqual(
                first,
                {
                    "categories_added": 10,
                    "providers_added": 4,
                    "services_added": 15,
                },
            )
            with startup_app.app_context():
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

            second = initialize_database(startup_app)
            self.assertEqual(
                second,
                {
                    "categories_added": 0,
                    "providers_added": 0,
                    "services_added": 0,
                },
            )
            with startup_app.app_context():
                self.assertEqual(
                    db.session.scalar(select(func.count(ServiceCategory.id))),
                    10,
                )
                self.assertEqual(
                    db.session.scalar(select(func.count(ServiceProvider.id))),
                    4,
                )
                self.assertEqual(
                    db.session.scalar(select(func.count(Service.id))),
                    15,
                )
        finally:
            with startup_app.app_context():
                db.session.remove()
                db.engine.dispose()

    def test_startup_conflict_preserves_existing_data_and_keeps_app_available(self):
        database_path = Path(self.temp_dir.name) / "servicehub-conflict-startup.db"
        startup_app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
                "CORS_ORIGINS": ("http://localhost:5500",),
                "SESSION_COOKIE_SECURE": False,
            }
        )
        try:
            with startup_app.app_context():
                db.create_all()
                conflicting_user = User(
                    full_name="Existing Customer",
                    email=DEMO_PROVIDERS[0]["email"],
                    phone="555-0101",
                    address="Keep this existing address.",
                    role="customer",
                )
                conflicting_user.set_password("Existing-test-password-4")
                db.session.add(conflicting_user)
                db.session.commit()
                existing_user_id = conflicting_user.id
                existing_hash = conflicting_user.password_hash

            result = initialize_database(startup_app)
            self.assertIsNone(result)
            self.assertEqual(
                startup_app.test_client().get("/api/categories").status_code,
                200,
            )
            with startup_app.app_context():
                existing_user = db.session.get(User, existing_user_id)
                self.assertEqual(existing_user.address, "Keep this existing address.")
                self.assertEqual(existing_user.password_hash, existing_hash)
                self.assertEqual(
                    db.session.scalar(select(func.count(ServiceCategory.id))),
                    0,
                )
                self.assertEqual(
                    db.session.scalar(select(func.count(ServiceProvider.id))),
                    0,
                )
        finally:
            with startup_app.app_context():
                db.session.remove()
                db.engine.dispose()

    def test_seed_confirmation_is_idempotent_and_populates_public_catalog(self):
        cancelled = self.runner.invoke(
            args=["seed-demo-data"],
            input="n\n",
        )
        self.assertEqual(cancelled.exit_code, 0, cancelled.output)
        self.assertIn("10 categories", cancelled.output)
        self.assertIn("No customer accounts, bookings, or reviews", cancelled.output)
        self.assertEqual(self._count(ServiceCategory), 0)
        self.assertEqual(self._count(User), 0)

        first = self.runner.invoke(args=["seed-demo-data", "--yes"])
        self.assertEqual(first.exit_code, 0, first.output)
        self.assertIn("Added 10 categories, 4 demo providers, and 15 sample services.", first.output)
        self.assertEqual(self._count(ServiceCategory), 10)
        self.assertEqual(self._count(ServiceProvider), 4)
        self.assertEqual(self._count(User), 4)
        self.assertEqual(self._count(Service), 15)
        self.assertEqual(self._count(Booking), 0)
        self.assertEqual(self._count(Review), 0)

        with self.app.app_context():
            categories = list(db.session.scalars(select(ServiceCategory)))
            services = list(db.session.scalars(select(Service)))
            providers = list(db.session.scalars(select(ServiceProvider)))
            self.assertEqual(
                {category.name for category in categories},
                {name for name, _ in DEFAULT_CATEGORIES},
            )
            self.assertTrue(all(category.is_active for category in categories))
            self.assertTrue(
                all(provider.approval_status == "approved" for provider in providers)
            )
            self.assertTrue(
                all(
                    service.is_available
                    and service.description.startswith("DEMO SAMPLE:")
                    for service in services
                )
            )

        category_response = self.client.get("/api/categories")
        self.assertEqual(category_response.status_code, 200)
        categories_by_name = {
            item["name"]: item
            for item in category_response.get_json()["data"]["categories"]
        }
        self.assertEqual(set(categories_by_name), {name for name, _ in DEFAULT_CATEGORIES})

        service_response = self.client.get("/api/services")
        self.assertEqual(service_response.status_code, 200)
        service_items = service_response.get_json()["data"]["services"]
        self.assertEqual(len(service_items), len(DEMO_SERVICES))
        self.assertIn("BrightSpark Demo Electrical", {
            item["provider"]["business_name"] for item in service_items
        })

        search_response = self.client.get("/api/services?q=fan")
        self.assertEqual(search_response.status_code, 200)
        self.assertEqual(
            [item["title"] for item in search_response.get_json()["data"]["services"]],
            ["Ceiling fan installation"],
        )
        machine_response = self.client.get("/api/services?q=washing%20machine")
        self.assertEqual(
            [item["title"] for item in machine_response.get_json()["data"]["services"]],
            ["Washing machine repair diagnosis"],
        )

        electrical_id = categories_by_name["Electrical Services"]["id"]
        filtered_response = self.client.get(
            f"/api/services?category_id={electrical_id}"
        )
        filtered_services = filtered_response.get_json()["data"]["services"]
        self.assertEqual(filtered_response.status_code, 200)
        self.assertEqual(len(filtered_services), 3)
        self.assertTrue(
            all(item["category"]["name"] == "Electrical Services" for item in filtered_services)
        )

        provider_id = service_items[0]["provider"]["id"]
        provider_response = self.client.get(f"/api/providers/{provider_id}")
        self.assertEqual(provider_response.status_code, 200)
        provider = provider_response.get_json()["data"]["provider"]
        self.assertTrue(provider["services"])
        self.assertIn("Demo", provider["business_name"])

        self.assertEqual(
            self.client.get("/api/services?q=no-such-service").get_json()["data"]["services"],
            [],
        )
        self.assertEqual(
            self.client.get("/api/reviews").get_json()["data"]["reviews"],
            [],
        )

        second = self.runner.invoke(args=["seed-demo-data", "--yes"])
        self.assertEqual(second.exit_code, 0, second.output)
        self.assertIn("Added 0 categories, 0 demo providers, and 0 sample services.", second.output)
        self.assertEqual(self._count(ServiceCategory), 10)
        self.assertEqual(self._count(ServiceProvider), 4)
        self.assertEqual(self._count(Service), 15)

    def test_seed_preserves_existing_account_booking_and_review(self):
        with self.app.app_context():
            category = ServiceCategory(
                name="Existing custom category",
                description="Keep this category unchanged.",
            )
            customer = User(
                full_name="Existing Customer",
                email="existing.customer@example.test",
                phone="+91 00000 00100",
                address="Existing Customer Address",
                role="customer",
            )
            customer.set_password("Existing-test-password-1")
            provider_user = User(
                full_name="Existing Provider",
                email="existing.provider@example.test",
                phone="+91 00000 00101",
                address="Existing Provider Address",
                role="provider",
            )
            provider_user.set_password("Existing-test-password-2")
            provider = ServiceProvider(
                business_name="Existing Provider Business",
                description="Existing provider description.",
                experience_years=12,
                approval_status="approved",
            )
            provider_user.service_provider = provider
            service = Service(
                provider=provider,
                category=category,
                title="Existing custom service",
                description="Keep this service unchanged.",
                price=Decimal("1250.00"),
                duration_minutes=75,
                is_available=True,
            )
            booking = Booking(
                customer=customer,
                service=service,
                scheduled_at=datetime(2031, 1, 1, tzinfo=timezone.utc),
                status="completed",
                total_price=Decimal("1250.00"),
                customer_notes="Keep this booking unchanged.",
            )
            db.session.add_all([customer, provider_user, booking])
            db.session.flush()
            review = Review(
                booking=booking,
                customer=customer,
                provider=provider,
                rating=5,
                comment="Existing customer feedback.",
            )
            db.session.add(review)
            db.session.commit()
            customer_id = customer.id
            booking_id = booking.id
            review_id = review.id
            original_password_hash = customer.password_hash

        result = self.runner.invoke(args=["seed-demo-data", "--yes"])
        self.assertEqual(result.exit_code, 0, result.output)

        with self.app.app_context():
            customer = db.session.get(User, customer_id)
            booking = db.session.get(Booking, booking_id)
            review = db.session.get(Review, review_id)
            self.assertEqual(customer.full_name, "Existing Customer")
            self.assertEqual(customer.password_hash, original_password_hash)
            self.assertEqual(booking.status, "completed")
            self.assertEqual(booking.customer_notes, "Keep this booking unchanged.")
            self.assertEqual(booking.total_price, Decimal("1250.00"))
            self.assertEqual(review.comment, "Existing customer feedback.")
            self.assertEqual(review.rating, 5)
        self.assertEqual(self._count(Booking), 1)
        self.assertEqual(self._count(Review), 1)

    def test_conflicting_demo_email_aborts_without_partial_seed(self):
        with self.app.app_context():
            user = User(
                full_name="Unrelated Existing Customer",
                email=DEMO_PROVIDERS[0]["email"],
                phone="+91 00000 00200",
                address="Do not change this address.",
                role="customer",
            )
            user.set_password("Existing-test-password-3")
            db.session.add(user)
            db.session.commit()
            user_id = user.id
            password_hash = user.password_hash

        result = self.runner.invoke(args=["seed-demo-data", "--yes"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("conflicts with the fictional demo provider", result.output)
        self.assertEqual(self._count(ServiceCategory), 0)
        self.assertEqual(self._count(Service), 0)
        self.assertEqual(self._count(ServiceProvider), 0)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            self.assertEqual(user.full_name, "Unrelated Existing Customer")
            self.assertEqual(user.address, "Do not change this address.")
            self.assertEqual(user.password_hash, password_hash)


if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app import create_app, db
from app.models import Booking, Service, ServiceCategory, ServiceProvider, User
from app.services.auth_service import create_admin_account


class BookingAndAdminTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "servicehub-booking-test.db"
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-only-secret-key-with-at-least-32-characters",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
            "CORS_ORIGINS": ("http://localhost:5500",),
            "SESSION_COOKIE_SECURE": False,
        })
        self.client = self.create_test_client()
        self.other_client = self.create_test_client()
        with self.app.app_context():
            db.create_all()
            self.category = ServiceCategory(name="Electrical", description="Repairs.")
            db.session.add(self.category)
            db.session.commit()
            self.category_id = self.category.id
        self.register_customer(self.client, "customer@example.test")
        self.register_customer(self.other_client, "other@example.test")
        self.register_provider()
        with self.app.app_context():
            provider = db.session.scalar(select(ServiceProvider))
            provider.approval_status = "approved"
            db.session.commit()
            self.provider_id = provider.id
        self.provider_client = self.create_test_client()
        self.provider_client.post(
            "/api/auth/login",
            json={"email": "provider@example.test", "password": "Secure-test-password-2"},
        )
        response = self.provider_client.post(
            "/api/provider/services",
            json={
                "title": "Electrical repair",
                "description": "Safe home repairs.",
                "category_id": self.category_id,
                "price": "85.00",
                "duration_minutes": 60,
                "is_available": True,
            },
        )
        self.assertEqual(response.status_code, 201)
        self.service_id = response.get_json()["data"]["service"]["id"]
        self.login(self.client, "customer@example.test", "Secure-test-password-1")
        self.login(self.other_client, "other@example.test", "Secure-test-password-1")

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def register_customer(self, client, email):
        response = client.post("/api/auth/register/customer", json={
            "full_name": "Test Customer",
            "email": email,
            "phone": "+1 555 0100",
            "address": "100 Test Street",
            "password": "Secure-test-password-1",
        })
        self.assertEqual(response.status_code, 201)

    def create_test_client(self):
        client = self.app.test_client()
        client.environ_base["HTTP_ORIGIN"] = "http://localhost:5500"
        return client

    def register_provider(self):
        response = self.client.post("/api/auth/register/provider", json={
            "full_name": "Test Provider",
            "email": "provider@example.test",
            "phone": "+1 555 0200",
            "address": "200 Test Street",
            "password": "Secure-test-password-2",
            "business_name": "Test Repairs",
            "description": "Home repairs.",
            "experience_years": 5,
        })
        self.assertEqual(response.status_code, 201)

    def login(self, client, email, password):
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200)

    def future_time(self):
        return (datetime.now(timezone.utc) + timedelta(days=2)).replace(microsecond=0).isoformat()

    def create_booking(self, client=None, **overrides):
        payload = {
            "service_id": self.service_id,
            "scheduled_at": self.future_time(),
            "customer_notes": "Please call on arrival.",
        }
        payload.update(overrides)
        return (client or self.client).post("/api/customer/bookings", json=payload)

    def test_booking_creation_ownership_transitions_and_cancellation(self):
        self.assertEqual(self.create_test_client().post("/api/customer/bookings", json={}).status_code, 401)
        created = self.create_booking()
        self.assertEqual(created.status_code, 201)
        booking = created.get_json()["data"]["booking"]
        self.assertEqual(booking["total_price"], "85.00")
        self.assertEqual(booking["status"], "pending")
        booking_id = booking["id"]

        self.assertEqual(self.other_client.get(f"/api/customer/bookings/{booking_id}").status_code, 404)
        self.assertEqual(
            self.other_client.post(f"/api/customer/bookings/{booking_id}/cancel", json={}).status_code,
            404,
        )
        response = self.provider_client.patch(
            f"/api/provider/bookings/{booking_id}",
            json={"status": "accepted"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["booking"]["status"], "accepted")
        self.assertEqual(
            self.provider_client.patch(
                f"/api/provider/bookings/{booking_id}",
                json={"status": "completed"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.provider_client.patch(
                f"/api/provider/bookings/{booking_id}",
                json={"status": "rejected"},
            ).status_code,
            409,
        )
        cancelled = self.client.post(f"/api/customer/bookings/{booking_id}/cancel", json={})
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.get_json()["data"]["booking"]["status"], "cancelled")
        self.assertEqual(self.client.post(f"/api/customer/bookings/{booking_id}/cancel", json={}).status_code, 409)

    def test_booking_rejects_past_or_unavailable_service(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        self.assertEqual(self.create_booking(scheduled_at=past).status_code, 400)
        with self.app.app_context():
            service = db.session.get(Service, self.service_id)
            service.is_available = False
            db.session.commit()
        self.assertEqual(self.create_booking().status_code, 409)
        with self.app.app_context():
            service = db.session.get(Service, self.service_id)
            service.is_available = True
            category = db.session.get(ServiceCategory, self.category_id)
            category.is_active = False
            db.session.commit()
        self.assertEqual(self.create_booking().status_code, 409)

    def test_customer_cannot_book_a_service_they_own(self):
        with self.app.app_context():
            provider = db.session.get(ServiceProvider, self.provider_id)
            customer = db.session.scalar(select(User).where(User.email == "customer@example.test"))
            provider.user_id = customer.id
            db.session.commit()
        self.assertEqual(self.create_booking().status_code, 409)

    def test_completed_booking_review_duplicate_and_public_rating(self):
        created = self.create_booking()
        booking_id = created.get_json()["data"]["booking"]["id"]
        early_review = self.client.post(
            f"/api/customer/bookings/{booking_id}/review",
            json={"rating": 5, "comment": "Too early."},
        )
        self.assertEqual(early_review.status_code, 409)
        with self.app.app_context():
            booking = db.session.get(Booking, booking_id)
            booking.status = "completed"
            booking.scheduled_at = datetime.utcnow() - timedelta(days=1)
            db.session.commit()
        invalid = self.client.post(
            f"/api/customer/bookings/{booking_id}/review",
            json={"rating": 6, "comment": "Invalid."},
        )
        self.assertEqual(invalid.status_code, 400)
        review = self.client.post(
            f"/api/customer/bookings/{booking_id}/review",
            json={"rating": 5, "comment": "Excellent work."},
        )
        self.assertEqual(review.status_code, 201)
        duplicate = self.client.post(
            f"/api/customer/bookings/{booking_id}/review",
            json={"rating": 4, "comment": "Duplicate."},
        )
        self.assertEqual(duplicate.status_code, 409)
        public = self.client.get(f"/api/providers/{self.provider_id}").get_json()["data"]["provider"]
        self.assertEqual(public["review_count"], 1)
        self.assertEqual(public["average_rating"], 5.0)
        self.assertEqual(public["reviews"][0]["comment"], "Excellent work.")
        service_reviews = self.client.get(f"/api/services/{self.service_id}").get_json()["data"]["service"]["reviews"]
        self.assertEqual(service_reviews[0]["booking_id"], booking_id)
        latest = self.client.get("/api/reviews").get_json()["data"]["reviews"]
        self.assertEqual(latest[0]["booking_id"], booking_id)

    def test_customer_can_filter_upcoming_and_previous_bookings(self):
        future = self.create_booking()
        future_id = future.get_json()["data"]["booking"]["id"]
        previous = self.create_booking()
        previous_id = previous.get_json()["data"]["booking"]["id"]
        with self.app.app_context():
            booking = db.session.get(Booking, previous_id)
            booking.scheduled_at = datetime.utcnow() - timedelta(days=2)
            db.session.commit()
        upcoming = self.client.get("/api/customer/bookings?period=upcoming")
        previous_result = self.client.get("/api/customer/bookings?period=previous")
        self.assertEqual([item["id"] for item in upcoming.get_json()["data"]["bookings"]], [future_id])
        self.assertEqual([item["id"] for item in previous_result.get_json()["data"]["bookings"]], [previous_id])
        self.assertEqual(self.client.get("/api/customer/bookings?period=invalid").status_code, 400)

    def test_admin_only_management_and_moderation(self):
        ordinary = self.client.get("/api/admin/dashboard")
        self.assertEqual(ordinary.status_code, 403)
        with self.app.app_context():
            admin = create_admin_account({
                "full_name": "Admin",
                "email": "admin@example.test",
                "phone": "+1 555 0300",
                "address": "300 Test Street",
                "password": "Secure-admin-password-1",
            })
            admin_id = admin.id
        admin_client = self.create_test_client()
        self.login(admin_client, "admin@example.test", "Secure-admin-password-1")
        self.assertEqual(admin_client.get("/api/admin/dashboard").status_code, 200)
        self.assertEqual(
            admin_client.patch(
                f"/api/admin/providers/{self.provider_id}",
                json={"approval_status": "rejected"},
            ).status_code,
            200,
        )
        user_response = self.client.post("/api/customer/bookings", json={
            "service_id": self.service_id,
            "scheduled_at": self.future_time(),
            "customer_notes": "",
        })
        self.assertEqual(user_response.status_code, 409)
        self.assertEqual(
            admin_client.patch(
                f"/api/admin/users/{admin_id}",
                json={"is_active": False},
            ).status_code,
            409,
        )
        category_response = admin_client.post(
            "/api/admin/categories",
            json={"name": "Gardening", "description": "Outdoor care."},
        )
        self.assertEqual(category_response.status_code, 201)

    def test_admin_can_moderate_reviews_and_deactivate_users(self):
        created = self.create_booking()
        booking_id = created.get_json()["data"]["booking"]["id"]
        with self.app.app_context():
            booking = db.session.get(Booking, booking_id)
            booking.status = "completed"
            booking.scheduled_at = datetime.utcnow() - timedelta(days=1)
            db.session.commit()
        review = self.client.post(
            f"/api/customer/bookings/{booking_id}/review",
            json={"rating": 3, "comment": "Needs improvement."},
        )
        review_id = review.get_json()["data"]["review"]["id"]
        with self.app.app_context():
            admin = create_admin_account({
                "full_name": "Admin",
                "email": "moderator@example.test",
                "phone": "+1 555 0300",
                "address": "300 Test Street",
                "password": "Secure-admin-password-1",
            })
            customer_id = db.session.scalar(
                select(User.id).where(User.email == "other@example.test")
            )
        admin_client = self.create_test_client()
        self.login(admin_client, "moderator@example.test", "Secure-admin-password-1")
        removed = admin_client.delete(f"/api/admin/reviews/{review_id}")
        self.assertEqual(removed.status_code, 200)
        public = admin_client.get(f"/api/providers/{self.provider_id}").get_json()["data"]["provider"]
        self.assertEqual(public["review_count"], 0)
        deactivated = admin_client.patch(
            f"/api/admin/users/{customer_id}",
            json={"is_active": False},
        )
        self.assertEqual(deactivated.status_code, 200)
        self.assertEqual(self.other_client.get("/api/auth/me").status_code, 401)


if __name__ == "__main__":
    unittest.main()

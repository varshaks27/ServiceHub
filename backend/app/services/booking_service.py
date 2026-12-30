from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import Booking, Review, Service, ServiceCategory, ServiceProvider, User
from .auth_service import InputValidationError


class BookingConflictError(ValueError):
    pass


def _parse_scheduled_at(value):
    if not isinstance(value, str) or not value.strip():
        raise InputValidationError({"scheduled_at": "A booking date and time is required."})
    try:
        scheduled_at = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise InputValidationError({"scheduled_at": "Enter a valid ISO date and time."}) from error
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
    scheduled_at = scheduled_at.astimezone(timezone.utc)
    if scheduled_at <= datetime.now(timezone.utc):
        raise InputValidationError({"scheduled_at": "Booking date and time must be in the future."})
    return scheduled_at.replace(tzinfo=None)


def booking_to_dict(booking):
    service = booking.service
    provider = service.provider
    review = booking.review
    scheduled_at = booking.scheduled_at
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
    return {
        "id": booking.id,
        "customer_id": booking.customer_id,
        "status": booking.status,
        "scheduled_at": scheduled_at.isoformat(),
        "total_price": f"{booking.total_price:.2f}",
        "customer_notes": booking.customer_notes,
        "created_at": booking.created_at.isoformat() if booking.created_at else None,
        "service": {
            "id": service.id,
            "title": service.title,
            "duration_minutes": service.duration_minutes,
            "category": service.category.name,
        },
        "provider": {
            "id": provider.id,
            "business_name": provider.business_name,
            "user_id": provider.user_id,
        },
        "customer": {
            "id": booking.customer.id,
            "full_name": booking.customer.full_name,
        },
        "review": review_to_dict(review) if review else None,
    }


def review_to_dict(review):
    return {
        "id": review.id,
        "booking_id": review.booking_id,
        "customer_id": review.customer_id,
        "customer_name": review.customer.full_name,
        "provider_id": review.provider_id,
        "provider_name": review.provider.business_name,
        "rating": review.rating,
        "comment": review.comment,
        "created_at": review.created_at.isoformat() if review.created_at else None,
    }


def create_booking(customer, payload):
    allowed = {"service_id", "scheduled_at", "customer_notes"}
    unknown = set(payload) - allowed
    if unknown:
        raise InputValidationError({field: "This field cannot be provided." for field in unknown})
    errors = {}
    service_id = payload.get("service_id")
    if isinstance(service_id, bool) or not isinstance(service_id, int) or service_id <= 0:
        errors["service_id"] = "Select a valid service."
    notes = payload.get("customer_notes", "")
    if not isinstance(notes, str) or len(notes) > 5000:
        errors["customer_notes"] = "Notes must be text no longer than 5000 characters."
    if errors:
        raise InputValidationError(errors)
    scheduled_at = _parse_scheduled_at(payload.get("scheduled_at"))
    service = db.session.scalar(
        select(Service)
        .join(ServiceProvider, Service.provider_id == ServiceProvider.id)
        .join(User, ServiceProvider.user_id == User.id)
        .join(ServiceCategory, Service.category_id == ServiceCategory.id)
        .where(
            Service.id == service_id,
            Service.is_available.is_(True),
            ServiceProvider.approval_status == "approved",
            User.is_active.is_(True),
            ServiceCategory.is_active.is_(True),
        )
    )
    if service is None:
        raise BookingConflictError("This service is not currently available for booking.")
    if service.provider.user_id == customer.id:
        raise BookingConflictError("You cannot book your own service.")
    booking = Booking(
        customer_id=customer.id,
        service_id=service.id,
        scheduled_at=scheduled_at,
        status="pending",
        total_price=Decimal(service.price),
        customer_notes=notes.strip() or None,
    )
    db.session.add(booking)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return booking


def customer_bookings(customer, status=None, period=None):
    statement = select(Booking).where(Booking.customer_id == customer.id)
    if status:
        statement = statement.where(Booking.status == status)
    if period == "upcoming":
        statement = statement.where(Booking.scheduled_at >= datetime.utcnow())
    elif period == "previous":
        statement = statement.where(Booking.scheduled_at < datetime.utcnow())
    return list(db.session.scalars(statement.order_by(Booking.scheduled_at.desc(), Booking.id.desc())))


def provider_bookings(provider, status=None):
    statement = select(Booking).join(Service).where(Service.provider_id == provider.id)
    if status:
        statement = statement.where(Booking.status == status)
    return list(db.session.scalars(statement.order_by(Booking.scheduled_at.desc(), Booking.id.desc())))


def get_customer_booking(customer, booking_id):
    return db.session.scalar(
        select(Booking).where(Booking.id == booking_id, Booking.customer_id == customer.id)
    )


def get_provider_booking(provider, booking_id):
    return db.session.scalar(
        select(Booking).join(Service).where(
            Booking.id == booking_id,
            Service.provider_id == provider.id,
        )
    )


def change_customer_booking_status(booking, status):
    allowed = {
        "pending": {"cancelled"},
        "accepted": {"cancelled"},
    }
    if status not in allowed.get(booking.status, set()):
        raise BookingConflictError("This booking can no longer be cancelled.")
    if booking.scheduled_at <= datetime.utcnow():
        raise BookingConflictError("A booking cannot be cancelled after its scheduled time.")
    booking.status = status
    db.session.commit()
    return booking


def change_provider_booking_status(booking, status):
    transitions = {
        "pending": {"accepted", "rejected"},
        "accepted": {"completed"},
    }
    if status not in transitions.get(booking.status, set()):
        raise BookingConflictError("This booking status transition is not allowed.")
    if status == "completed" and booking.scheduled_at > datetime.utcnow():
        raise BookingConflictError("A booking can only be completed after its scheduled time.")
    booking.status = status
    db.session.commit()
    return booking


def create_review(customer, booking, rating, comment):
    if booking.status != "completed":
        raise BookingConflictError("Only completed bookings can be reviewed.")
    if booking.review is not None:
        raise BookingConflictError("This booking already has a review.")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise InputValidationError({"rating": "Rating must be an integer from 1 to 5."})
    if comment is not None and (not isinstance(comment, str) or len(comment) > 5000):
        raise InputValidationError({"comment": "Feedback must be text no longer than 5000 characters."})
    review = Review(
        booking_id=booking.id,
        customer_id=customer.id,
        provider_id=booking.service.provider_id,
        rating=rating,
        comment=comment.strip() if comment and comment.strip() else None,
    )
    db.session.add(review)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise BookingConflictError("This booking already has a review.") from error
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return review


def list_reviews(provider_id=None):
    statement = select(Review)
    if provider_id is not None:
        statement = statement.where(Review.provider_id == provider_id)
    return list(db.session.scalars(statement.order_by(Review.created_at.desc(), Review.id.desc())))

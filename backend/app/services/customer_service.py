from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import Booking, Service, ServiceCategory, ServiceProvider, User
from .auth_service import InputValidationError


def update_customer_profile(user, payload):
    allowed = {"full_name", "phone", "address"}
    errors = {
        key: "This field cannot be changed here."
        for key in payload
        if key not in allowed
    }
    values = {}
    for field, max_length in (
        ("full_name", 120),
        ("phone", 32),
        ("address", 500),
    ):
        if field in payload:
            value = payload[field]
            if not isinstance(value, str) or not value.strip():
                errors[field] = "This field is required."
            elif len(value.strip()) > max_length:
                errors[field] = f"Must be at most {max_length} characters."
            else:
                values[field] = value.strip()

    if errors:
        raise InputValidationError(errors)
    if not values:
        raise InputValidationError({"body": "Provide at least one field to update."})

    for field, value in values.items():
        setattr(user, field, value)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return user


def customer_dashboard_data(user):
    available_service_count = db.session.scalar(
        select(func.count(Service.id))
        .join(ServiceProvider, Service.provider_id == ServiceProvider.id)
        .join(ServiceCategory, Service.category_id == ServiceCategory.id)
        .join(User, ServiceProvider.user_id == User.id)
        .where(
            Service.is_available.is_(True),
            ServiceProvider.approval_status == "approved",
            ServiceCategory.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    booking_count = db.session.scalar(
        select(func.count(Booking.id)).where(Booking.customer_id == user.id)
    )
    upcoming_booking_count = db.session.scalar(
        select(func.count(Booking.id)).where(
            Booking.customer_id == user.id,
            Booking.status.in_(("pending", "accepted")),
        )
    )
    return {
        "user": user.to_public_dict(),
        "available_service_count": available_service_count or 0,
        "booking_count": booking_count or 0,
        "upcoming_booking_count": upcoming_booking_count or 0,
    }

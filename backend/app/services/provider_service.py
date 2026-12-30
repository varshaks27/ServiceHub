from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import Booking, Service, ServiceCategory, ServiceProvider, User
from .auth_service import InputValidationError


class ServicePublicationError(PermissionError):
    pass


class ServiceInUseError(ValueError):
    pass


def provider_to_dict(provider):
    return {
        "id": provider.id,
        "business_name": provider.business_name,
        "description": provider.description,
        "experience_years": provider.experience_years,
        "approval_status": provider.approval_status,
        "created_at": provider.created_at.isoformat() if provider.created_at else None,
        "updated_at": provider.updated_at.isoformat() if provider.updated_at else None,
        "user": provider.user.to_public_dict(),
    }


def update_provider_profile(provider, payload):
    allowed = {"business_name", "description", "experience_years"}
    errors = {
        key: "This field cannot be changed here."
        for key in payload
        if key not in allowed
    }
    values = {}

    for field, max_length in (("business_name", 160), ("description", 5000)):
        if field in payload:
            value = payload[field]
            if not isinstance(value, str) or not value.strip():
                errors[field] = "This field is required."
            elif len(value.strip()) > max_length:
                errors[field] = f"Must be at most {max_length} characters."
            else:
                values[field] = value.strip()

    if "experience_years" in payload:
        years = payload["experience_years"]
        if isinstance(years, bool) or not isinstance(years, int) or not 0 <= years <= 100:
            errors["experience_years"] = "Must be an integer from 0 to 100."
        else:
            values["experience_years"] = years

    if errors:
        raise InputValidationError(errors)
    if not values:
        raise InputValidationError({"body": "Provide at least one field to update."})

    for field, value in values.items():
        setattr(provider, field, value)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return provider


def _service_text(payload, field, max_length, errors, required=True):
    if field not in payload and not required:
        return None
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        errors[field] = "This field is required."
        return None
    value = value.strip()
    if len(value) > max_length:
        errors[field] = f"Must be at most {max_length} characters."
        return None
    return value


def _service_price(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError
    try:
        price = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError from error
    if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
        raise ValueError
    if price != price.quantize(Decimal("0.01")):
        raise ValueError
    return price.quantize(Decimal("0.01"))


def _validate_service_payload(payload, existing=None):
    allowed = {
        "title",
        "description",
        "category_id",
        "price",
        "duration_minutes",
        "is_available",
    }
    errors = {
        key: "This field cannot be changed here."
        for key in payload
        if key not in allowed
    }
    values = {}

    for field, max_length in (("title", 160), ("description", 5000)):
        if existing is None or field in payload:
            value = _service_text(payload, field, max_length, errors)
            if value is not None:
                values[field] = value

    if existing is None or "category_id" in payload:
        category_id = payload.get("category_id")
        if isinstance(category_id, bool) or not isinstance(category_id, int) or category_id <= 0:
            errors["category_id"] = "Select an active category."
        else:
            category = db.session.get(ServiceCategory, category_id)
            if category is None or not category.is_active:
                errors["category_id"] = "Select an active category."
            else:
                values["category_id"] = category.id

    if existing is None or "price" in payload:
        try:
            values["price"] = _service_price(payload.get("price"))
        except (InvalidOperation, ValueError):
            errors["price"] = "Must be a non-negative amount with at most two decimals."

    if existing is None or "duration_minutes" in payload:
        duration = payload.get("duration_minutes")
        if (
            isinstance(duration, bool)
            or not isinstance(duration, int)
            or not 1 <= duration <= 1440
        ):
            errors["duration_minutes"] = "Must be an integer from 1 to 1440."
        else:
            values["duration_minutes"] = duration

    if "is_available" in payload:
        is_available = payload["is_available"]
        if not isinstance(is_available, bool):
            errors["is_available"] = "Must be a boolean."
        else:
            values["is_available"] = is_available
    elif existing is None:
        values["is_available"] = False

    if errors:
        raise InputValidationError(errors)
    return values


def _save_service(service):
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return service


def _ensure_publishable(provider, category_id):
    if provider.approval_status != "approved":
        raise ServicePublicationError(
            "Only approved providers can publish services."
        )
    category = db.session.get(ServiceCategory, category_id)
    if category is None or not category.is_active:
        raise InputValidationError(
            {"category_id": "An active category is required for publication."}
        )


def create_service(provider, payload):
    values = _validate_service_payload(payload)
    if values["is_available"]:
        _ensure_publishable(provider, values["category_id"])
    service = Service(provider_id=provider.id, **values)
    db.session.add(service)
    return _save_service(service)


def update_service(provider, service, payload):
    if not payload:
        raise InputValidationError({"body": "Provide at least one field to update."})
    values = _validate_service_payload(payload, existing=service)
    is_available = values.get("is_available", service.is_available)
    if is_available:
        _ensure_publishable(provider, values.get("category_id", service.category_id))
    for field, value in values.items():
        setattr(service, field, value)
    return _save_service(service)


def delete_service(service):
    db.session.delete(service)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise ServiceInUseError(
            "This service cannot be deleted because it has booking records."
        ) from error
    except SQLAlchemyError:
        db.session.rollback()
        raise


def list_provider_services(provider):
    return list(
        db.session.scalars(
            select(Service)
            .where(Service.provider_id == provider.id)
            .order_by(Service.created_at.desc(), Service.id.desc())
        )
    )


def provider_service_to_dict(service):
    return {
        "id": service.id,
        "title": service.title,
        "description": service.description,
        "price": f"{service.price:.2f}",
        "duration_minutes": service.duration_minutes,
        "is_available": service.is_available,
        "category": {
            "id": service.category.id,
            "name": service.category.name,
            "is_active": service.category.is_active,
        },
        "created_at": service.created_at.isoformat() if service.created_at else None,
        "updated_at": service.updated_at.isoformat() if service.updated_at else None,
    }


def find_provider_service(provider, service_id):
    return db.session.scalar(
        select(Service).where(
            Service.id == service_id,
            Service.provider_id == provider.id,
        )
    )


def provider_dashboard_data(provider):
    service_count = db.session.scalar(
        select(func.count(Service.id)).where(Service.provider_id == provider.id)
    )
    published_count = db.session.scalar(
        select(func.count(Service.id)).where(
            Service.provider_id == provider.id,
            Service.is_available.is_(True),
        )
    )
    pending_booking_count = db.session.scalar(
        select(func.count(Booking.id))
        .join(Service, Booking.service_id == Service.id)
        .where(Service.provider_id == provider.id, Booking.status == "pending")
    )
    completed_booking_count = db.session.scalar(
        select(func.count(Booking.id))
        .join(Service, Booking.service_id == Service.id)
        .where(Service.provider_id == provider.id, Booking.status == "completed")
    )
    return {
        "provider": provider_to_dict(provider),
        "service_count": service_count or 0,
        "published_service_count": published_count or 0,
        "pending_booking_count": pending_booking_count or 0,
        "completed_booking_count": completed_booking_count or 0,
    }

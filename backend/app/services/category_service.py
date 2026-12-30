from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import ServiceCategory
from .auth_service import InputValidationError

DEFAULT_CATEGORIES = (
    ("Electrical Services", "Electrical inspections, repairs, installations, and safety checks."),
    ("Plumbing", "Tap, pipe, drainage, bathroom, and fixture repairs or installations."),
    ("Home Cleaning", "Regular, deep, kitchen, and move-in home cleaning."),
    ("AC Repair and Maintenance", "Air conditioner servicing, installation, and troubleshooting."),
    ("Painting", "Interior wall painting, touch-ups, and related preparation."),
    ("Carpentry", "Furniture repair, fittings, and small home woodwork projects."),
    ("Appliance Repair", "Diagnosis and repair for common household appliances."),
    ("Pest Control", "Household pest inspection and treatment services."),
    ("Gardening and Landscaping", "Garden maintenance, pruning, and small landscaping work."),
    ("Home Renovation", "Small renovation planning, repair, and improvement services."),
)


class DuplicateCategoryError(ValueError):
    pass


def category_to_dict(category):
    return {
        "id": category.id,
        "name": category.name,
        "description": category.description,
        "image": category.image,
        "is_active": category.is_active,
        "created_at": category.created_at.isoformat() if category.created_at else None,
    }


def list_categories(active_only=True):
    statement = select(ServiceCategory).order_by(func.lower(ServiceCategory.name))
    if active_only:
        statement = statement.where(ServiceCategory.is_active.is_(True))
    return list(db.session.scalars(statement))


def _validate_category_payload(payload, creating):
    allowed = {"name", "description", "image", "is_active"}
    errors = {
        key: "This field cannot be changed here."
        for key in payload
        if key not in allowed
    }
    values = {}

    if creating or "name" in payload:
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            errors["name"] = "This field is required."
        elif len(name.strip()) > 100:
            errors["name"] = "Must be at most 100 characters."
        else:
            values["name"] = name.strip()

    for field, max_length in (("description", 5000), ("image", 255)):
        if creating or field in payload:
            value = payload.get(field)
            if value is None:
                values[field] = None
            elif not isinstance(value, str):
                errors[field] = "Must be a string."
            elif len(value.strip()) > max_length:
                errors[field] = f"Must be at most {max_length} characters."
            else:
                values[field] = value.strip() or None

    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            errors["is_active"] = "Must be a boolean."
        else:
            values["is_active"] = payload["is_active"]
    elif creating:
        values["is_active"] = True

    if errors:
        raise InputValidationError(errors)
    if not values:
        raise InputValidationError({"body": "Provide at least one field to update."})
    return values


def _ensure_category_name_available(name, excluding_id=None):
    statement = select(ServiceCategory.id).where(
        func.lower(ServiceCategory.name) == name.casefold()
    )
    if excluding_id is not None:
        statement = statement.where(ServiceCategory.id != excluding_id)
    if db.session.scalar(statement) is not None:
        raise DuplicateCategoryError("A category with this name already exists.")


def create_category(payload):
    values = _validate_category_payload(payload, creating=True)
    _ensure_category_name_available(values["name"])
    category = ServiceCategory(**values)
    db.session.add(category)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise DuplicateCategoryError(
            "A category with this name already exists."
        ) from error
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return category


def update_category(category, payload):
    values = _validate_category_payload(payload, creating=False)
    if "name" in values:
        _ensure_category_name_available(values["name"], excluding_id=category.id)
    for field, value in values.items():
        setattr(category, field, value)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise DuplicateCategoryError(
            "A category with this name already exists."
        ) from error
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return category


def deactivate_category(category):
    category.is_active = False
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return category


def seed_default_categories():
    added = 0
    for name, description in DEFAULT_CATEGORIES:
        existing_id = db.session.scalar(
            select(ServiceCategory.id).where(
                func.lower(ServiceCategory.name) == name.casefold()
            )
        )
        if existing_id is None:
            db.session.add(
                ServiceCategory(
                    name=name,
                    description=description,
                    is_active=True,
                )
            )
            added += 1
    if added:
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise
    return added

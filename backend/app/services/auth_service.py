import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import ServiceProvider, User

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InputValidationError(ValueError):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("One or more fields are invalid.")


class DuplicateEmailError(ValueError):
    pass


def _required_string(payload, field, max_length, errors):
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        errors[field] = "This field is required."
        return None

    value = value.strip()
    if len(value) > max_length:
        errors[field] = f"Must be at most {max_length} characters."
        return None
    return value


def _common_registration_fields(payload):
    errors = {}
    values = {
        "full_name": _required_string(payload, "full_name", 120, errors),
        "email": _required_string(payload, "email", 255, errors),
        "phone": _required_string(payload, "phone", 32, errors),
        "address": _required_string(payload, "address", 500, errors),
    }

    email = values["email"]
    if email is not None:
        email = email.casefold()
        if not _EMAIL_PATTERN.fullmatch(email):
            errors["email"] = "Enter a valid email address."
        else:
            values["email"] = email

    password = payload.get("password")
    if not isinstance(password, str) or not password.strip():
        errors["password"] = "This field is required."
    elif len(password) < 8:
        errors["password"] = "Must be at least 8 characters."
    elif len(password) > 128:
        errors["password"] = "Must be at most 128 characters."
    else:
        values["password"] = password

    if errors:
        raise InputValidationError(errors)
    return values


def _ensure_email_available(email):
    existing_id = db.session.scalar(select(User.id).where(User.email == email))
    if existing_id is not None:
        raise DuplicateEmailError("An account with this email already exists.")


def _commit_registration(user, email):
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        existing_id = db.session.scalar(select(User.id).where(User.email == email))
        if existing_id is not None:
            raise DuplicateEmailError(
                "An account with this email already exists."
            ) from error
        raise
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return user


def register_customer(payload):
    values = _common_registration_fields(payload)
    _ensure_email_available(values["email"])

    user = User(
        full_name=values["full_name"],
        email=values["email"],
        phone=values["phone"],
        address=values["address"],
        role="customer",
    )
    user.set_password(values["password"])
    return _commit_registration(user, values["email"])


def register_provider(payload):
    values = _common_registration_fields(payload)
    errors = {}
    business_name = _required_string(payload, "business_name", 160, errors)
    description = _required_string(payload, "description", 5000, errors)
    experience_years = payload.get("experience_years")
    if (
        isinstance(experience_years, bool)
        or not isinstance(experience_years, int)
        or not 0 <= experience_years <= 100
    ):
        errors["experience_years"] = "Must be an integer from 0 to 100."
    if errors:
        raise InputValidationError(errors)

    _ensure_email_available(values["email"])
    user = User(
        full_name=values["full_name"],
        email=values["email"],
        phone=values["phone"],
        address=values["address"],
        role="provider",
    )
    user.set_password(values["password"])
    user.service_provider = ServiceProvider(
        business_name=business_name,
        description=description,
        experience_years=experience_years,
        approval_status="pending",
    )
    return _commit_registration(user, values["email"])


def create_admin_account(payload):
    values = _common_registration_fields(payload)
    _ensure_email_available(values["email"])

    user = User(
        full_name=values["full_name"],
        email=values["email"],
        phone=values["phone"],
        address=values["address"],
        role="admin",
    )
    user.set_password(values["password"])
    return _commit_registration(user, values["email"])


def authenticate_user(email, password):
    if not isinstance(email, str) or not isinstance(password, str):
        return None

    normalized_email = email.strip().casefold()
    user = db.session.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        return None

    if not user.check_password(password) or not user.is_active:
        return None
    return user


def user_profile(user):
    profile = user.to_public_dict()
    provider = user.service_provider
    if provider is not None:
        profile["service_provider"] = {
            "business_name": provider.business_name,
            "approval_status": provider.approval_status,
            "experience_years": provider.experience_years,
        }
    return profile

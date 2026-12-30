from flask import Blueprint, current_app, g, jsonify, request, session
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.services.auth_decorators import login_required
from app.services.auth_service import (
    DuplicateEmailError,
    InputValidationError,
    authenticate_user,
    register_customer,
    register_provider,
    user_profile,
)

auth_bp = Blueprint("auth", __name__)


def _error_response(message, status_code, errors=None):
    response = {"status": "error", "message": message}
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def _json_payload():
    if not request.is_json:
        return None
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


def _database_error_response(error):
    db.session.rollback()
    current_app.logger.error(
        "Authentication database operation failed (%s).",
        type(error).__name__,
    )
    return _error_response("The request could not be completed.", 500)


def _register(register_function, success_message):
    payload = _json_payload()
    if payload is None:
        return _error_response("A JSON object is required.", 400)

    try:
        user = register_function(payload)
    except InputValidationError as error:
        return _error_response(str(error), 400, error.errors)
    except DuplicateEmailError as error:
        return _error_response(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error_response(error)

    return jsonify(
        status="success",
        message=success_message,
        data={"user": user_profile(user)},
    ), 201


@auth_bp.post("/register/customer")
def customer_registration():
    return _register(register_customer, "Customer account created.")


@auth_bp.post("/register/provider")
def provider_registration():
    return _register(register_provider, "Provider account created.")


@auth_bp.post("/login")
def login():
    payload = _json_payload()
    if payload is None:
        return _error_response("A JSON object is required.", 400)

    email = payload.get("email")
    password = payload.get("password")
    if (
        not isinstance(email, str)
        or not email.strip()
        or not isinstance(password, str)
        or not password
    ):
        return _error_response("Email and password are required.", 400)
    if len(password) > 128:
        return _error_response("Password must be at most 128 characters.", 400)

    try:
        user = authenticate_user(email, password)
    except SQLAlchemyError as error:
        return _database_error_response(error)

    if user is None:
        session.clear()
        return _error_response("Invalid email or password.", 401)

    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    return jsonify(
        status="success",
        message="Login successful.",
        data={"user": user_profile(user)},
    ), 200


@auth_bp.post("/logout")
def logout():
    if _json_payload() is None:
        return _error_response("A JSON object is required.", 400)
    session.clear()
    return jsonify(status="success", message="Logged out."), 200


@auth_bp.get("/me")
@login_required
def current_user_profile():
    return jsonify(
        status="success",
        message="Current user retrieved.",
        data={"user": user_profile(g.current_user)},
    ), 200

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.services.auth_decorators import roles_required
from app.services.auth_service import InputValidationError
from app.services.customer_service import (
    customer_dashboard_data,
    update_customer_profile,
)

customer_bp = Blueprint("customer", __name__)


def _error(message, status_code, errors=None):
    response = {"status": "error", "message": message}
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def _database_error(error):
    db.session.rollback()
    current_app.logger.error(
        "Customer database operation failed (%s).",
        type(error).__name__,
    )
    return _error("The request could not be completed.", 500)


def _json_payload():
    if not request.is_json:
        return None
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


@customer_bp.get("/dashboard")
@roles_required("customer")
def customer_dashboard():
    try:
        data = customer_dashboard_data(g.current_user)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data=data), 200


@customer_bp.get("/profile")
@roles_required("customer")
def customer_profile():
    return jsonify(
        status="success",
        data={"user": g.current_user.to_public_dict()},
    ), 200


@customer_bp.patch("/profile")
@roles_required("customer")
def edit_customer_profile():
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    try:
        user = update_customer_profile(g.current_user, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        message="Profile updated.",
        data={"user": user.to_public_dict()},
    ), 200

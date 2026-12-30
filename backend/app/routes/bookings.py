from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.services.auth_decorators import roles_required
from app.services.auth_service import InputValidationError
from app.services.booking_service import (
    BookingConflictError,
    booking_to_dict,
    change_customer_booking_status,
    change_provider_booking_status,
    create_booking,
    create_review,
    customer_bookings,
    get_customer_booking,
    get_provider_booking,
    provider_bookings,
    review_to_dict,
)

booking_bp = Blueprint("bookings", __name__)
VALID_STATUSES = {"pending", "accepted", "rejected", "cancelled", "completed"}


def _error(message, status_code, errors=None):
    response = {"status": "error", "message": message}
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def _database_error(error):
    db.session.rollback()
    current_app.logger.error("Booking database operation failed (%s).", type(error).__name__)
    return _error("The request could not be completed.", 500)


def _payload():
    if not request.is_json:
        return None
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else None


def _status_filter():
    status = request.args.get("status")
    if status and status not in VALID_STATUSES:
        return None, _error("Unknown booking status.", 400)
    return status, None


@booking_bp.post("/customer/bookings")
@roles_required("customer")
def add_booking():
    payload = _payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    try:
        booking = create_booking(g.current_user, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except BookingConflictError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"booking": booking_to_dict(booking)}), 201


@booking_bp.get("/customer/bookings")
@roles_required("customer")
def list_customer_bookings():
    status, error = _status_filter()
    if error:
        return error
    period = request.args.get("period")
    if period and period not in {"upcoming", "previous"}:
        return _error("period must be upcoming or previous.", 400)
    try:
        bookings = customer_bookings(g.current_user, status, period)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"bookings": [booking_to_dict(item) for item in bookings]}), 200


@booking_bp.get("/customer/bookings/<int:booking_id>")
@roles_required("customer")
def customer_booking_detail(booking_id):
    booking = get_customer_booking(g.current_user, booking_id)
    if booking is None:
        return _error("Booking not found.", 404)
    return jsonify(status="success", data={"booking": booking_to_dict(booking)}), 200


@booking_bp.post("/customer/bookings/<int:booking_id>/cancel")
@roles_required("customer")
def cancel_booking(booking_id):
    booking = get_customer_booking(g.current_user, booking_id)
    if booking is None:
        return _error("Booking not found.", 404)
    try:
        booking = change_customer_booking_status(booking, "cancelled")
    except BookingConflictError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"booking": booking_to_dict(booking)}), 200


@booking_bp.post("/customer/bookings/<int:booking_id>/review")
@roles_required("customer")
def review_booking(booking_id):
    booking = get_customer_booking(g.current_user, booking_id)
    if booking is None:
        return _error("Booking not found.", 404)
    payload = _payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    if set(payload) - {"rating", "comment"}:
        return _error("Only rating and comment may be provided.", 400)
    try:
        review = create_review(g.current_user, booking, payload.get("rating"), payload.get("comment"))
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except BookingConflictError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"review": review_to_dict(review)}), 201


@booking_bp.get("/provider/bookings")
@roles_required("provider")
def list_provider_bookings():
    provider = g.current_user.service_provider
    if provider is None:
        return _error("Provider profile not found.", 404)
    status, error = _status_filter()
    if error:
        return error
    try:
        bookings = provider_bookings(provider, status)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"bookings": [booking_to_dict(item) for item in bookings]}), 200


@booking_bp.patch("/provider/bookings/<int:booking_id>")
@roles_required("provider")
def update_provider_booking(booking_id):
    provider = g.current_user.service_provider
    if provider is None:
        return _error("Provider profile not found.", 404)
    booking = get_provider_booking(provider, booking_id)
    if booking is None:
        return _error("Booking not found.", 404)
    payload = _payload()
    if payload is None or set(payload) != {"status"}:
        return _error("Provide a status field.", 400)
    try:
        booking = change_provider_booking_status(booking, payload["status"])
    except BookingConflictError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"booking": booking_to_dict(booking)}), 200

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from app.models import Booking, Review, Service, ServiceProvider, User
from app.services.auth_decorators import roles_required
from app.services.booking_service import booking_to_dict, review_to_dict
from app.services.provider_service import provider_service_to_dict

admin_bp = Blueprint("admin", __name__)
BOOKING_STATUSES = {"pending", "accepted", "rejected", "cancelled", "completed"}


def _error(message, code, errors=None):
    result = {"status": "error", "message": message}
    if errors:
        result["errors"] = errors
    return jsonify(result), code


def _database_error(error):
    db.session.rollback()
    current_app.logger.error("Admin database operation failed (%s).", type(error).__name__)
    return _error("The request could not be completed.", 500)


def _payload():
    if not request.is_json:
        return None
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else None


@admin_bp.get("/dashboard")
@roles_required("admin")
def dashboard():
    try:
        stats = {
            "customers": db.session.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0,
            "providers": db.session.scalar(select(func.count(User.id)).where(User.role == "provider")) or 0,
            "services": db.session.scalar(select(func.count(Service.id))) or 0,
            "bookings": db.session.scalar(select(func.count(Booking.id))) or 0,
            "pending_providers": db.session.scalar(
                select(func.count(ServiceProvider.id)).where(ServiceProvider.approval_status == "pending")
            ) or 0,
            "pending_bookings": db.session.scalar(
                select(func.count(Booking.id)).where(Booking.status == "pending")
            ) or 0,
            "reviews": db.session.scalar(select(func.count(Review.id))) or 0,
        }
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"stats": stats}), 200


@admin_bp.get("/providers")
@roles_required("admin")
def providers():
    status = request.args.get("status")
    if status and status not in {"pending", "approved", "rejected"}:
        return _error("Unknown provider approval status.", 400)
    statement = select(ServiceProvider).join(User)
    if status:
        statement = statement.where(ServiceProvider.approval_status == status)
    try:
        items = list(db.session.scalars(statement.order_by(ServiceProvider.created_at.desc())))
    except SQLAlchemyError as error:
        return _database_error(error)
    data = [
        {
            "id": item.id,
            "business_name": item.business_name,
            "description": item.description,
            "approval_status": item.approval_status,
            "experience_years": item.experience_years,
            "user": item.user.to_public_dict(),
        }
        for item in items
    ]
    return jsonify(status="success", data={"providers": data}), 200


@admin_bp.patch("/providers/<int:provider_id>")
@roles_required("admin")
def update_provider(provider_id):
    provider = db.session.get(ServiceProvider, provider_id)
    if provider is None:
        return _error("Provider not found.", 404)
    payload = _payload()
    if payload is None or set(payload) != {"approval_status"}:
        return _error("Provide approval_status.", 400)
    status = payload["approval_status"]
    if status not in {"approved", "rejected"}:
        return _error("Approval status must be approved or rejected.", 400)
    provider.approval_status = status
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"approval_status": provider.approval_status}), 200


@admin_bp.get("/users")
@roles_required("admin")
def users():
    role = request.args.get("role")
    active = request.args.get("active")
    if role and role not in {"customer", "provider", "admin"}:
        return _error("Unknown user role.", 400)
    if active and active not in {"true", "false"}:
        return _error("active must be true or false.", 400)
    statement = select(User)
    if role:
        statement = statement.where(User.role == role)
    if active:
        statement = statement.where(User.is_active.is_(active == "true"))
    try:
        items = list(db.session.scalars(statement.order_by(User.created_at.desc())))
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"users": [item.to_public_dict() for item in items]}), 200


@admin_bp.patch("/users/<int:user_id>")
@roles_required("admin")
def update_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return _error("User not found.", 404)
    payload = _payload()
    if payload is None or set(payload) != {"is_active"} or not isinstance(payload["is_active"], bool):
        return _error("Provide a boolean is_active field.", 400)
    if user.id == g.current_user.id and not payload["is_active"]:
        return _error("You cannot deactivate your own account.", 409)
    user.is_active = payload["is_active"]
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"user": user.to_public_dict()}), 200


@admin_bp.get("/services")
@roles_required("admin")
def services():
    try:
        items = list(db.session.scalars(select(Service).order_by(Service.created_at.desc())))
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"services": [
        {
            **provider_service_to_dict(item),
            "provider": {
                "id": item.provider.id,
                "business_name": item.provider.business_name,
                "approval_status": item.provider.approval_status,
                "user": item.provider.user.to_public_dict(),
            },
        }
        for item in items
    ]}), 200


@admin_bp.patch("/services/<int:service_id>")
@roles_required("admin")
def update_service(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return _error("Service not found.", 404)
    payload = _payload()
    if payload is None or set(payload) != {"is_available"} or not isinstance(payload["is_available"], bool):
        return _error("Provide a boolean is_available field.", 400)
    if payload["is_available"] and (
        service.provider.approval_status != "approved"
        or not service.category.is_active
        or not service.provider.user.is_active
    ):
        return _error("This service cannot be published until its provider and category are active.", 409)
    service.is_available = payload["is_available"]
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"service": provider_service_to_dict(service)}), 200


@admin_bp.delete("/services/<int:service_id>")
@roles_required("admin")
def delete_service(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return _error("Service not found.", 404)
    db.session.delete(service)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _error("A service with booking history cannot be deleted.", 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", message="Service deleted."), 200


@admin_bp.get("/bookings")
@roles_required("admin")
def bookings():
    status = request.args.get("status")
    if status and status not in BOOKING_STATUSES:
        return _error("Unknown booking status.", 400)
    statement = select(Booking)
    if status:
        statement = statement.where(Booking.status == status)
    try:
        items = list(db.session.scalars(statement.order_by(Booking.scheduled_at.desc())))
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"bookings": [booking_to_dict(item) for item in items]}), 200


@admin_bp.get("/reviews")
@roles_required("admin")
def reviews():
    try:
        items = list(db.session.scalars(select(Review).order_by(Review.created_at.desc())))
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data={"reviews": [review_to_dict(item) for item in items]}), 200


@admin_bp.delete("/reviews/<int:review_id>")
@roles_required("admin")
def moderate_review(review_id):
    review = db.session.get(Review, review_id)
    if review is None:
        return _error("Review not found.", 404)
    db.session.delete(review)
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", message="Review removed."), 200

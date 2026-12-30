from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import ServiceCategory
from app.services.auth_decorators import roles_required
from app.services.auth_service import InputValidationError
from app.services.catalog_service import (
    get_public_provider,
    get_public_service,
    list_public_reviews,
    list_public_services,
)
from app.services.booking_service import review_to_dict
from app.services.category_service import (
    DuplicateCategoryError,
    category_to_dict,
    create_category,
    deactivate_category,
    list_categories,
    update_category,
)

catalog_bp = Blueprint("catalog", __name__)


def _error(message, status_code, errors=None):
    response = {"status": "error", "message": message}
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def _database_error(error):
    db.session.rollback()
    current_app.logger.error(
        "Catalog database operation failed (%s).",
        type(error).__name__,
    )
    return _error("The request could not be completed.", 500)


def _json_payload():
    if not request.is_json:
        return None
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


@catalog_bp.get("/categories")
def active_categories():
    try:
        categories = list_categories(active_only=True)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"categories": [category_to_dict(category) for category in categories]},
    ), 200


@catalog_bp.get("/admin/categories")
@roles_required("admin")
def admin_categories():
    try:
        categories = list_categories(active_only=False)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"categories": [category_to_dict(category) for category in categories]},
    ), 200


@catalog_bp.post("/admin/categories")
@roles_required("admin")
def create_admin_category():
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    try:
        category = create_category(payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except DuplicateCategoryError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"category": category_to_dict(category)},
    ), 201


@catalog_bp.patch("/admin/categories/<int:category_id>")
@roles_required("admin")
def update_admin_category(category_id):
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    category = db.session.get(ServiceCategory, category_id)
    if category is None:
        return _error("Category not found.", 404)
    try:
        category = update_category(category, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except DuplicateCategoryError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"category": category_to_dict(category)},
    ), 200


@catalog_bp.delete("/admin/categories/<int:category_id>")
@roles_required("admin")
def deactivate_admin_category(category_id):
    category = db.session.get(ServiceCategory, category_id)
    if category is None:
        return _error("Category not found.", 404)
    try:
        category = deactivate_category(category)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"category": category_to_dict(category)},
    ), 200


@catalog_bp.get("/services")
def service_catalog():
    search = request.args.get("q", "").strip()
    if len(search) > 100:
        return _error("Search text must be at most 100 characters.", 400)

    raw_category_id = request.args.get("category_id")
    category_id = None
    if raw_category_id:
        try:
            category_id = int(raw_category_id)
        except ValueError:
            return _error("category_id must be a positive integer.", 400)
        if category_id <= 0:
            return _error("category_id must be a positive integer.", 400)

    try:
        services = list_public_services(
            category_id=category_id,
            search=search or None,
        )
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"services": services},
    ), 200


@catalog_bp.get("/reviews")
def public_reviews():
    try:
        reviews = list_public_reviews()
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"reviews": [review_to_dict(review) for review in reviews]},
    ), 200


@catalog_bp.get("/services/<int:service_id>")
def service_details(service_id):
    try:
        service = get_public_service(service_id)
    except SQLAlchemyError as error:
        return _database_error(error)
    if service is None:
        return _error("Service not found.", 404)
    return jsonify(status="success", data={"service": service}), 200


@catalog_bp.get("/providers/<int:provider_id>")
def provider_public_profile(provider_id):
    try:
        provider = get_public_provider(provider_id)
    except SQLAlchemyError as error:
        return _database_error(error)
    if provider is None:
        return _error("Provider not found.", 404)
    return jsonify(status="success", data={"provider": provider}), 200

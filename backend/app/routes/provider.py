from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.services.auth_decorators import roles_required
from app.services.auth_service import InputValidationError
from app.services.provider_service import (
    ServiceInUseError,
    ServicePublicationError,
    create_service,
    delete_service,
    find_provider_service,
    list_provider_services,
    provider_dashboard_data,
    provider_service_to_dict,
    provider_to_dict,
    update_provider_profile,
    update_service,
)

provider_bp = Blueprint("provider", __name__)


def _error(message, status_code, errors=None):
    response = {"status": "error", "message": message}
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def _database_error(error):
    db.session.rollback()
    current_app.logger.error(
        "Provider database operation failed (%s).",
        type(error).__name__,
    )
    return _error("The request could not be completed.", 500)


def _json_payload():
    if not request.is_json:
        return None
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


def _current_provider():
    return g.current_user.service_provider


@provider_bp.get("/dashboard")
@roles_required("provider")
def provider_dashboard():
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    try:
        data = provider_dashboard_data(provider)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", data=data), 200


@provider_bp.get("/profile")
@roles_required("provider")
def provider_profile():
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    return jsonify(
        status="success",
        data={"provider": provider_to_dict(provider)},
    ), 200


@provider_bp.patch("/profile")
@roles_required("provider")
def update_profile():
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    try:
        provider = update_provider_profile(provider, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        message="Provider profile updated.",
        data={"provider": provider_to_dict(provider)},
    ), 200


@provider_bp.get("/services")
@roles_required("provider")
def provider_services():
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    try:
        services = list_provider_services(provider)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        data={"services": [provider_service_to_dict(item) for item in services]},
    ), 200


@provider_bp.post("/services")
@roles_required("provider")
def add_service():
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    try:
        service = create_service(provider, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except ServicePublicationError as error:
        return _error(str(error), 403)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        message="Service created.",
        data={"service": provider_service_to_dict(service)},
    ), 201


@provider_bp.patch("/services/<int:service_id>")
@roles_required("provider")
def edit_service(service_id):
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    payload = _json_payload()
    if payload is None:
        return _error("A JSON object is required.", 400)
    service = find_provider_service(provider, service_id)
    if service is None:
        return _error("Service not found.", 404)
    try:
        service = update_service(provider, service, payload)
    except InputValidationError as error:
        return _error(str(error), 400, error.errors)
    except ServicePublicationError as error:
        return _error(str(error), 403)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(
        status="success",
        message="Service updated.",
        data={"service": provider_service_to_dict(service)},
    ), 200


@provider_bp.delete("/services/<int:service_id>")
@roles_required("provider")
def remove_service(service_id):
    provider = _current_provider()
    if provider is None:
        return _error("Provider profile not found.", 404)
    service = find_provider_service(provider, service_id)
    if service is None:
        return _error("Service not found.", 404)
    try:
        delete_service(service)
    except ServiceInUseError as error:
        return _error(str(error), 409)
    except SQLAlchemyError as error:
        return _database_error(error)
    return jsonify(status="success", message="Service deleted."), 200

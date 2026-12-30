from flask import Blueprint, jsonify

from .auth import auth_bp
from .admin import admin_bp
from .bookings import booking_bp
from .catalog import catalog_bp
from .customer import customer_bp
from .provider import provider_bp

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.get("/health")
def health():
    """Return a simple status response to verify that the API is available."""
    return jsonify(
        status="success",
        message="ServiceHub API is running",
    )


api_bp.register_blueprint(auth_bp, url_prefix="/auth")
api_bp.register_blueprint(catalog_bp)
api_bp.register_blueprint(customer_bp, url_prefix="/customer")
api_bp.register_blueprint(provider_bp, url_prefix="/provider")
api_bp.register_blueprint(booking_bp)
api_bp.register_blueprint(admin_bp, url_prefix="/admin")

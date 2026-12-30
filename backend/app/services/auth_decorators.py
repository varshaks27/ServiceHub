from functools import wraps

from flask import current_app, g, jsonify, session
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import User


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if isinstance(user_id, bool) or not isinstance(user_id, int):
            return jsonify(
                status="error",
                message="Authentication is required.",
            ), 401

        try:
            user = db.session.get(User, user_id)
        except SQLAlchemyError as error:
            db.session.rollback()
            current_app.logger.error(
                "Session user lookup failed (%s).",
                type(error).__name__,
            )
            return jsonify(
                status="error",
                message="The request could not be completed.",
            ), 500

        if user is None or not user.is_active:
            session.clear()
            return jsonify(
                status="error",
                message="Authentication is required.",
            ), 401

        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    if not allowed_roles or not set(allowed_roles).issubset(User.ROLES):
        raise ValueError("Provide one or more valid user roles.")

    def decorate(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.current_user.role not in allowed_roles:
                return jsonify(
                    status="error",
                    message="You do not have permission to access this resource.",
                ), 403
            return view(*args, **kwargs)

        return wrapped

    return decorate

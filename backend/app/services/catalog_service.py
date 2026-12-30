from sqlalchemy import func, or_, select

from app import db
from app.models import Review, Service, ServiceCategory, ServiceProvider, User
from .category_service import category_to_dict
from .booking_service import list_reviews, review_to_dict


def _provider_rating_subqueries():
    average_rating = (
        select(func.avg(Review.rating))
        .where(Review.provider_id == ServiceProvider.id)
        .correlate(ServiceProvider)
        .scalar_subquery()
    )
    review_count = (
        select(func.count(Review.id))
        .where(Review.provider_id == ServiceProvider.id)
        .correlate(ServiceProvider)
        .scalar_subquery()
    )
    return average_rating, review_count


def service_to_dict(service, category, provider, user, average_rating, review_count):
    return {
        "id": service.id,
        "title": service.title,
        "description": service.description,
        "price": f"{service.price:.2f}",
        "duration_minutes": service.duration_minutes,
        "is_available": service.is_available,
        "created_at": service.created_at.isoformat() if service.created_at else None,
        "updated_at": service.updated_at.isoformat() if service.updated_at else None,
        "category": category_to_dict(category),
        "provider": {
            "id": provider.id,
            "business_name": provider.business_name,
            "description": provider.description,
            "experience_years": provider.experience_years,
            "average_rating": (
                round(float(average_rating), 2)
                if average_rating is not None
                else None
            ),
            "review_count": review_count,
            "name": user.full_name,
        },
    }


def _public_service_rows(category_id=None, search=None, provider_id=None, service_id=None):
    average_rating, review_count = _provider_rating_subqueries()
    statement = (
        select(
            Service,
            ServiceCategory,
            ServiceProvider,
            User,
            average_rating,
            review_count,
        )
        .join(ServiceCategory, Service.category_id == ServiceCategory.id)
        .join(ServiceProvider, Service.provider_id == ServiceProvider.id)
        .join(User, ServiceProvider.user_id == User.id)
        .where(
            Service.is_available.is_(True),
            ServiceCategory.is_active.is_(True),
            ServiceProvider.approval_status == "approved",
            User.is_active.is_(True),
        )
    )
    if category_id is not None:
        statement = statement.where(Service.category_id == category_id)
    if provider_id is not None:
        statement = statement.where(Service.provider_id == provider_id)
    if service_id is not None:
        statement = statement.where(Service.id == service_id)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        statement = statement.where(
            or_(
                Service.title.ilike(pattern, escape="\\"),
                Service.description.ilike(pattern, escape="\\"),
            )
        )
    statement = statement.order_by(Service.created_at.desc(), Service.id.desc()).limit(100)
    return list(db.session.execute(statement))


def list_public_services(category_id=None, search=None):
    return [
        service_to_dict(*row)
        for row in _public_service_rows(category_id=category_id, search=search)
    ]


def get_public_service(service_id):
    rows = _public_service_rows(service_id=service_id)
    if not rows:
        return None
    service_data = service_to_dict(*rows[0])
    service_data["reviews"] = [
        review_to_dict(review)
        for review in list_reviews(rows[0][2].id)
    ]
    return service_data


def get_public_provider(provider_id):
    average_rating, review_count = _provider_rating_subqueries()
    row = db.session.execute(
        select(ServiceProvider, User, average_rating, review_count)
        .join(User, ServiceProvider.user_id == User.id)
        .where(
            ServiceProvider.id == provider_id,
            ServiceProvider.approval_status == "approved",
            User.is_active.is_(True),
        )
    ).first()
    if row is None:
        return None
    provider, user, average, count = row
    services = [
        service_to_dict(*service_row)
        for service_row in _public_service_rows(provider_id=provider.id)
    ]
    return {
        "id": provider.id,
        "business_name": provider.business_name,
        "description": provider.description,
        "experience_years": provider.experience_years,
        "average_rating": round(float(average), 2) if average is not None else None,
        "review_count": count,
        "name": user.full_name,
        "services": services,
        "reviews": [review_to_dict(review) for review in list_reviews(provider.id)],
    }


def list_public_reviews(limit=6):
    statement = (
        select(Review)
        .join(ServiceProvider, Review.provider_id == ServiceProvider.id)
        .join(User, ServiceProvider.user_id == User.id)
        .where(
            ServiceProvider.approval_status == "approved",
            User.is_active.is_(True),
        )
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit)
    )
    return list(db.session.scalars(statement))

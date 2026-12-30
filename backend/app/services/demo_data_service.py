import secrets
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models import Service, ServiceCategory, ServiceProvider, User
from .category_service import DEFAULT_CATEGORIES

DEMO_PROVIDERS = (
    {
        "full_name": "Aarav Sample",
        "email": "demo.electrical@example.test",
        "phone": "+91 00000 00001",
        "address": "Demo District, Example City, India",
        "business_name": "BrightSpark Demo Electrical",
        "description": (
            "Fictional demo provider for ServiceHub. Specializes in home wiring "
            "inspections, fan installations, and switch repairs."
        ),
        "experience_years": 8,
    },
    {
        "full_name": "Mira Demo",
        "email": "demo.plumbing@example.test",
        "phone": "+91 00000 00002",
        "address": "Sample Ward, Example City, India",
        "business_name": "ClearFlow Demo Plumbing",
        "description": (
            "Fictional demo provider for ServiceHub. Focuses on leak repairs, "
            "bathroom plumbing, and routine pipe maintenance."
        ),
        "experience_years": 6,
    },
    {
        "full_name": "Nila Example",
        "email": "demo.homecare@example.test",
        "phone": "+91 00000 00003",
        "address": "Demo Garden Block, Example City, India",
        "business_name": "Green & Clean Demo Home Care",
        "description": (
            "Fictional demo provider for ServiceHub. Offers home cleaning, "
            "garden care, and illustrative household pest treatments."
        ),
        "experience_years": 5,
    },
    {
        "full_name": "Dev Test",
        "email": "demo.repairs@example.test",
        "phone": "+91 00000 00004",
        "address": "Sample Market, Example City, India",
        "business_name": "HandyFix Demo Home Repairs",
        "description": (
            "Fictional demo provider for ServiceHub. Specializes in AC and "
            "appliance repair, carpentry, painting, and small renovations."
        ),
        "experience_years": 9,
    },
)

DEMO_SERVICES = (
    {
        "provider_email": "demo.electrical@example.test",
        "category": "Electrical Services",
        "title": "Electrical wiring inspection",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. A visual safety check of accessible home wiring, switches, "
            "and common connection points."
        ),
        "price": Decimal("899.00"),
        "duration_minutes": 60,
    },
    {
        "provider_email": "demo.electrical@example.test",
        "category": "Electrical Services",
        "title": "Ceiling fan installation",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Installation of one standard ceiling fan at an existing "
            "electrical point."
        ),
        "price": Decimal("650.00"),
        "duration_minutes": 45,
    },
    {
        "provider_email": "demo.electrical@example.test",
        "category": "Electrical Services",
        "title": "Switch and socket repair",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Inspection and repair of one faulty switch or socket."
        ),
        "price": Decimal("450.00"),
        "duration_minutes": 30,
    },
    {
        "provider_email": "demo.plumbing@example.test",
        "category": "Plumbing",
        "title": "Tap and pipe leakage repair",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Troubleshooting and minor repair for an accessible leaking "
            "tap or pipe connection."
        ),
        "price": Decimal("750.00"),
        "duration_minutes": 60,
    },
    {
        "provider_email": "demo.plumbing@example.test",
        "category": "Plumbing",
        "title": "Bathroom plumbing repair",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. A visit to inspect common bathroom fixture and drainage "
            "issues."
        ),
        "price": Decimal("1499.00"),
        "duration_minutes": 90,
    },
    {
        "provider_email": "demo.homecare@example.test",
        "category": "Home Cleaning",
        "title": "Deep home cleaning",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. A demonstration deep clean for a standard two-bedroom home."
        ),
        "price": Decimal("2999.00"),
        "duration_minutes": 240,
    },
    {
        "provider_email": "demo.homecare@example.test",
        "category": "Home Cleaning",
        "title": "Kitchen deep cleaning",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Detailed cleaning of accessible kitchen counters, cabinets, "
            "and appliance exteriors."
        ),
        "price": Decimal("1099.00"),
        "duration_minutes": 90,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "AC Repair and Maintenance",
        "title": "Split AC servicing",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Routine filter and unit inspection for one split air "
            "conditioner."
        ),
        "price": Decimal("999.00"),
        "duration_minutes": 75,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "AC Repair and Maintenance",
        "title": "Split AC installation",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Demonstration installation pricing for one standard split AC; "
            "equipment is not included."
        ),
        "price": Decimal("3499.00"),
        "duration_minutes": 180,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "Painting",
        "title": "Interior wall painting",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. A sample estimate for painting one small room; paint and "
            "materials are not included."
        ),
        "price": Decimal("4599.00"),
        "duration_minutes": 300,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "Carpentry",
        "title": "Furniture repair visit",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Inspection and minor adjustment for one household furniture "
            "item."
        ),
        "price": Decimal("899.00"),
        "duration_minutes": 90,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "Appliance Repair",
        "title": "Washing machine repair diagnosis",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Initial fault diagnosis for a household washing machine; "
            "parts are not included."
        ),
        "price": Decimal("1299.00"),
        "duration_minutes": 90,
    },
    {
        "provider_email": "demo.homecare@example.test",
        "category": "Pest Control",
        "title": "Household pest inspection and treatment",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. A fictional example treatment visit for common household "
            "pests."
        ),
        "price": Decimal("1599.00"),
        "duration_minutes": 120,
    },
    {
        "provider_email": "demo.homecare@example.test",
        "category": "Gardening and Landscaping",
        "title": "Garden maintenance visit",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. Basic pruning, cleanup, and care for a small home garden."
        ),
        "price": Decimal("1199.00"),
        "duration_minutes": 120,
    },
    {
        "provider_email": "demo.repairs@example.test",
        "category": "Home Renovation",
        "title": "Home renovation planning visit",
        "description": (
            "DEMO SAMPLE: Illustrative INR price only; this is not a real customer "
            "offer. An initial visit to discuss a small home improvement project."
        ),
        "price": Decimal("999.00"),
        "duration_minutes": 60,
    },
)


class DemoDataConflictError(ValueError):
    pass


def _validate_existing_provider(user, definition):
    provider = user.service_provider
    expected_user_fields = (
        "full_name",
        "email",
        "phone",
        "address",
    )
    expected_provider_fields = (
        "business_name",
        "description",
        "experience_years",
    )
    if (
        user.role != "provider"
        or not user.is_active
        or provider is None
        or provider.approval_status != "approved"
        or any(
            getattr(user, field) != definition[field]
            for field in expected_user_fields
        )
        or any(
            getattr(provider, field) != definition[field]
            for field in expected_provider_fields
        )
    ):
        raise DemoDataConflictError(
            f"Existing account {definition['email']} conflicts with the fictional "
            "demo provider. No existing account was changed."
        )
    return provider


def _validate_existing_service(service, definition, category):
    if (
        service.title != definition["title"]
        or service.description != definition["description"]
        or service.category_id != category.id
        or service.price != definition["price"]
        or service.duration_minutes != definition["duration_minutes"]
        or not service.is_available
    ):
        raise DemoDataConflictError(
            f"Existing service {definition['title']!r} conflicts with its demo "
            "listing. No existing service was changed."
        )


def _seed_demo_data():
    category_names = [name.casefold() for name, _ in DEFAULT_CATEGORIES]
    categories = {
        category.name.casefold(): category
        for category in db.session.scalars(
            select(ServiceCategory).where(
                func.lower(ServiceCategory.name).in_(category_names)
            )
        )
    }
    categories_added = 0
    for name, description in DEFAULT_CATEGORIES:
        key = name.casefold()
        category = categories.get(key)
        if category is not None:
            if not category.is_active:
                raise DemoDataConflictError(
                    f"Category {name!r} already exists but is inactive. "
                    "Reactivate it before seeding its demo listings."
                )
            continue
        category = ServiceCategory(
            name=name,
            description=description,
            is_active=True,
        )
        db.session.add(category)
        categories[key] = category
        categories_added += 1

    provider_emails = [
        definition["email"].casefold()
        for definition in DEMO_PROVIDERS
    ]
    existing_users = {
        user.email.casefold(): user
        for user in db.session.scalars(
            select(User).where(func.lower(User.email).in_(provider_emails))
        )
    }
    providers = {}
    providers_added = 0
    for definition in DEMO_PROVIDERS:
        email = definition["email"].casefold()
        user = existing_users.get(email)
        if user is not None:
            providers[email] = _validate_existing_provider(user, definition)
            continue

        user = User(
            full_name=definition["full_name"],
            email=definition["email"],
            phone=definition["phone"],
            address=definition["address"],
            role="provider",
            is_active=True,
        )
        user.set_password(secrets.token_urlsafe(48))
        provider = ServiceProvider(
            business_name=definition["business_name"],
            description=definition["description"],
            experience_years=definition["experience_years"],
            approval_status="approved",
        )
        user.service_provider = provider
        db.session.add(user)
        providers[email] = provider
        providers_added += 1

    db.session.flush()
    services_added = 0
    for definition in DEMO_SERVICES:
        provider = providers[definition["provider_email"]]
        category = categories[definition["category"].casefold()]
        matches = list(
            db.session.scalars(
                select(Service).where(
                    Service.provider_id == provider.id,
                    func.lower(Service.title) == definition["title"].casefold(),
                )
            )
        )
        if len(matches) > 1:
            raise DemoDataConflictError(
                f"Multiple existing services match {definition['title']!r}; "
                "no existing service was changed."
            )
        if matches:
            _validate_existing_service(matches[0], definition, category)
            continue
        db.session.add(
            Service(
                provider_id=provider.id,
                category_id=category.id,
                title=definition["title"],
                description=definition["description"],
                price=definition["price"],
                duration_minutes=definition["duration_minutes"],
                is_available=True,
            )
        )
        services_added += 1

    db.session.commit()

    return {
        "categories_added": categories_added,
        "providers_added": providers_added,
        "services_added": services_added,
    }


def seed_demo_data():
    try:
        return _seed_demo_data()
    except DemoDataConflictError:
        db.session.rollback()
        raise
    except SQLAlchemyError:
        db.session.rollback()
        raise

from app import db
from .timestamps import TimestampMixin


class Service(TimestampMixin, db.Model):
    __tablename__ = "services"

    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(
        db.Integer,
        db.ForeignKey("service_providers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("service_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    is_available = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint("price >= 0", name="ck_services_price"),
        db.CheckConstraint(
            "duration_minutes > 0",
            name="ck_services_duration_minutes",
        ),
        db.CheckConstraint("length(trim(title)) > 0", name="ck_services_title"),
    )

    provider = db.relationship("ServiceProvider", back_populates="services")
    category = db.relationship("ServiceCategory", back_populates="services")
    bookings = db.relationship("Booking", back_populates="service")

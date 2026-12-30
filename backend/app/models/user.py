from sqlalchemy.orm import validates
from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from .timestamps import TimestampMixin


class User(TimestampMixin, db.Model):
    __tablename__ = "users"
    ROLES = frozenset({"customer", "provider", "admin"})

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(32), nullable=False)
    address = db.Column(db.String(500), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="customer")
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint(
            "role IN ('customer', 'provider', 'admin')",
            name="ck_users_role",
        ),
        db.CheckConstraint("length(trim(full_name)) > 0", name="ck_users_full_name"),
    )

    service_provider = db.relationship(
        "ServiceProvider",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    bookings = db.relationship(
        "Booking",
        back_populates="customer",
        foreign_keys="Booking.customer_id",
    )
    reviews = db.relationship(
        "Review",
        back_populates="customer",
        foreign_keys="Review.customer_id",
    )

    @validates("email")
    def normalize_email(self, _, value):
        if not isinstance(value, str):
            raise ValueError("Email must be a string.")
        return value.strip().casefold()

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_public_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "address": self.address,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

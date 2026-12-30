from app import db
from .timestamps import TimestampMixin


class ServiceProvider(TimestampMixin, db.Model):
    __tablename__ = "service_providers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    business_name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    experience_years = db.Column(db.Integer, nullable=False, default=0)
    approval_status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        index=True,
    )

    __table_args__ = (
        db.CheckConstraint(
            "approval_status IN ('pending', 'approved', 'rejected')",
            name="ck_service_providers_approval_status",
        ),
        db.CheckConstraint(
            "experience_years >= 0 AND experience_years <= 100",
            name="ck_service_providers_experience_years",
        ),
        db.CheckConstraint(
            "length(trim(business_name)) > 0",
            name="ck_service_providers_business_name",
        ),
    )

    user = db.relationship("User", back_populates="service_provider")
    services = db.relationship("Service", back_populates="provider")
    reviews = db.relationship(
        "Review",
        back_populates="provider",
        foreign_keys="Review.provider_id",
    )

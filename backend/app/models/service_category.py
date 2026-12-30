from app import db
from .timestamps import CreatedAtMixin


class ServiceCategory(CreatedAtMixin, db.Model):
    __tablename__ = "service_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True, index=True)
    description = db.Column(db.Text)
    image = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint("length(trim(name)) > 0", name="ck_service_categories_name"),
    )

    services = db.relationship("Service", back_populates="category")

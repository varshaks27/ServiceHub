from app import db
from .timestamps import CreatedAtMixin


class Review(CreatedAtMixin, db.Model):
    __tablename__ = "reviews"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    provider_id = db.Column(
        db.Integer,
        db.ForeignKey("service_providers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)

    __table_args__ = (
        db.CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="ck_reviews_rating",
        ),
    )

    booking = db.relationship("Booking", back_populates="review")
    customer = db.relationship(
        "User",
        back_populates="reviews",
        foreign_keys=[customer_id],
    )
    provider = db.relationship(
        "ServiceProvider",
        back_populates="reviews",
        foreign_keys=[provider_id],
    )

from app import db
from .timestamps import TimestampMixin


class Booking(TimestampMixin, db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_id = db.Column(
        db.Integer,
        db.ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    total_price = db.Column(db.Numeric(10, 2), nullable=False)
    customer_notes = db.Column(db.Text)

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'cancelled', 'completed')",
            name="ck_bookings_status",
        ),
        db.CheckConstraint("total_price >= 0", name="ck_bookings_total_price"),
    )

    customer = db.relationship(
        "User",
        back_populates="bookings",
        foreign_keys=[customer_id],
    )
    service = db.relationship("Service", back_populates="bookings")
    review = db.relationship("Review", back_populates="booking", uselist=False)

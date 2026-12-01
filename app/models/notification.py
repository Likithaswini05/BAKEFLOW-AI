"""Notification model tracking outbound customer and owner alerts."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Notification(db.Model):
    """Notification log across website and WhatsApp channels."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel = db.Column(db.String(32), nullable=False, index=True)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(32), nullable=False, default="PENDING", index=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    customer = db.relationship("Customer", back_populates="notifications")
    order = db.relationship("Order", back_populates="notifications")

    def __repr__(self) -> str:
        return f"<Notification {self.channel} {self.status}>"

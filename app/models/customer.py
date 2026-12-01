"""Customer model shared across Website and WhatsApp channels."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Customer(db.Model):
    """Customer contact profile linked to conversations, orders, and notifications."""

    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(32), unique=True, nullable=True, index=True)
    email = db.Column(db.String(120), nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    orders = db.relationship(
        "Order", back_populates="customer", lazy="dynamic", cascade="all, delete-orphan"
    )
    conversations = db.relationship(
        "Conversation",
        back_populates="customer",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="customer",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Customer {self.name}>"

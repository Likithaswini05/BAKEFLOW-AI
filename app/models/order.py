"""Order model with status constants and order number generator."""

import secrets
from datetime import datetime, timezone
from decimal import Decimal

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def generate_order_number() -> str:
    """Generate a unique human-friendly order reference (e.g., BF-20261201-A1B2C3)."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    token_part = secrets.token_hex(3).upper()
    return f"BF-{date_part}-{token_part}"


class Order(db.Model):
    """Customer cake or bakery order requiring owner approval."""

    __tablename__ = "orders"
    __table_args__ = (
        db.CheckConstraint("total_amount >= 0", name="ck_order_total_nonneg"),
    )

    STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"
    STATUS_CONFIRMED = "CONFIRMED"
    STATUS_PREPARING = "PREPARING"
    STATUS_READY_FOR_PICKUP = "READY_FOR_PICKUP"
    STATUS_OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    STATUS_COMPLETED = "COMPLETED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_REJECTED = "REJECTED"

    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(
        db.String(32),
        unique=True,
        nullable=False,
        index=True,
        default=generate_order_number,
    )
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_type = db.Column(db.String(20), nullable=False, default="pickup", index=True)
    status = db.Column(
        db.String(32),
        nullable=False,
        default=STATUS_PENDING_APPROVAL,
        index=True,
    )
    event_date = db.Column(db.Date, nullable=True, index=True)
    preferred_time = db.Column(db.String(50), nullable=True)
    delivery_address = db.Column(db.Text, nullable=True)
    special_instructions = db.Column(db.Text, nullable=True)
    total_amount = db.Column(
        db.Numeric(10, 2), nullable=False, default=Decimal("0.00")
    )
    submission_token = db.Column(db.String(64), unique=True, nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    customer = db.relationship("Customer", back_populates="orders")
    items = db.relationship(
        "OrderItem",
        back_populates="order",
        lazy="joined",
        cascade="all, delete-orphan",
    )
    status_history = db.relationship(
        "OrderStatusHistory",
        back_populates="order",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="order",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Order {self.order_number} ({self.status})>"

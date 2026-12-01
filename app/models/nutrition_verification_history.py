"""NutritionVerificationHistory audit log model."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class NutritionVerificationHistory(db.Model):
    """Immutable audit log of nutrition calculation and verification status changes."""

    __tablename__ = "nutrition_verification_history"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("products.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    order_item_id = db.Column(
        db.Integer,
        db.ForeignKey("order_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    previous_status = db.Column(db.String(20), nullable=True)
    new_status = db.Column(db.String(20), nullable=False, index=True)
    changed_by = db.Column(db.String(120), nullable=False)
    reason = db.Column(db.Text, nullable=True)
    recipe_hash = db.Column(db.String(64), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    product = db.relationship("Product", back_populates="nutrition_history")
    order_item = db.relationship("OrderItem", back_populates="nutrition_history")

    def __repr__(self) -> str:
        return (
            f"<NutritionVerificationHistory {self.previous_status}->{self.new_status}>"
        )

"""OrderItem model storing line-item pricing and cake customization."""

from app.extensions import db


class OrderItem(db.Model):
    """Line item belonging to a customer order."""

    __tablename__ = "order_items"
    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_order_item_quantity_pos"),
        db.CheckConstraint("unit_price >= 0", name="ck_order_item_unit_price_nonneg"),
        db.CheckConstraint("subtotal >= 0", name="ck_order_item_subtotal_nonneg"),
    )

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    flavour = db.Column(db.String(100), nullable=True)
    size = db.Column(db.String(100), nullable=True)
    cake_type = db.Column(db.String(120), nullable=True)
    design_description = db.Column(db.Text, nullable=True)
    cake_message = db.Column(db.String(200), nullable=True)
    customization_notes = db.Column(db.Text, nullable=True)

    # Nutrition snapshot / status for standard & customized cake items
    nutrition_status = db.Column(
        db.String(20),
        nullable=False,
        default="NOT_AVAILABLE",
        server_default="NOT_AVAILABLE",
        index=True,
    )
    calories_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    sugar_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    protein_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    fat_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    nutrition_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    nutrition_notes = db.Column(db.Text, nullable=True)

    order = db.relationship("Order", back_populates="items")
    product = db.relationship("Product", back_populates="order_items")
    nutrition_history = db.relationship(
        "NutritionVerificationHistory",
        back_populates="order_item",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<OrderItem order={self.order_id} qty={self.quantity} subtotal={self.subtotal}>"

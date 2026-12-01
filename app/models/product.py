"""Product model for bakery menu items."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Product(db.Model):
    """Bakery product with verified decimal pricing."""

    __tablename__ = "products"
    __table_args__ = (
        db.UniqueConstraint("category_id", "name", name="uq_product_category_name"),
        db.CheckConstraint("base_price >= 0", name="ck_product_base_price_nonneg"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    base_price = db.Column(db.Numeric(10, 2), nullable=False)
    is_available = db.Column(db.Boolean, nullable=False, default=True, index=True)
    is_featured = db.Column(
        db.Boolean, nullable=False, default=False, server_default=db.false(), index=True
    )
    is_customizable = db.Column(
        db.Boolean, nullable=False, default=True, server_default=db.true()
    )
    available_flavours = db.Column(db.Text, nullable=True)
    available_sizes = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(255), nullable=True)

    # Nutrition verification fields (every new product defaults to NOT_AVAILABLE)
    NUTRITION_VERIFIED = "VERIFIED"
    NUTRITION_ESTIMATED = "ESTIMATED"
    NUTRITION_NOT_AVAILABLE = "NOT_AVAILABLE"

    nutrition_status = db.Column(
        db.String(20),
        nullable=False,
        default=NUTRITION_NOT_AVAILABLE,
        server_default=NUTRITION_NOT_AVAILABLE,
        index=True,
    )
    recipe_ingredients_json = db.Column(db.Text, nullable=True)
    servings_count = db.Column(db.Integer, nullable=True)
    serving_size_label = db.Column(db.String(100), nullable=True)
    calories_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    sugar_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    protein_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    fat_g_per_serving = db.Column(db.Numeric(8, 2), nullable=True)
    recipe_hash = db.Column(db.String(64), nullable=True)
    verified_recipe_hash = db.Column(db.String(64), nullable=True)
    nutrition_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    nutrition_verified_by = db.Column(db.String(120), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    category = db.relationship("ProductCategory", back_populates="products")
    order_items = db.relationship("OrderItem", back_populates="product", lazy="dynamic")
    nutrition_history = db.relationship(
        "NutritionVerificationHistory",
        back_populates="product",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    @property
    def flavours_list(self) -> list[str]:
        """Return configured flavours as a clean list."""
        if not self.available_flavours:
            return []
        return [item.strip() for item in self.available_flavours.split(",") if item.strip()]

    @property
    def sizes_list(self) -> list[str]:
        """Return configured sizes/weights as a clean list."""
        if not self.available_sizes:
            return []
        return [item.strip() for item in self.available_sizes.split(",") if item.strip()]

    def __repr__(self) -> str:
        return f"<Product {self.name} ({self.base_price})>"

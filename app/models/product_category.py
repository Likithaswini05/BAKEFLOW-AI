"""Product category model."""

from app.extensions import db


class ProductCategory(db.Model):
    """Menu category grouping bakery products."""

    __tablename__ = "product_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)

    products = db.relationship(
        "Product",
        back_populates="category",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ProductCategory {self.name}>"

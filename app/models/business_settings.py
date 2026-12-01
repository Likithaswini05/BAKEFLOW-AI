"""BusinessSettings model storing bakery operating details."""

from app.extensions import db


class BusinessSettings(db.Model):
    """Bakery-wide business settings shared across web, WhatsApp, and owner portal."""

    __tablename__ = "business_settings"

    id = db.Column(db.Integer, primary_key=True)
    business_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    address = db.Column(db.Text, nullable=False)
    opening_time = db.Column(db.String(20), nullable=False, default="08:00")
    closing_time = db.Column(db.String(20), nullable=False, default="20:00")
    currency = db.Column(
        db.String(10), nullable=False, default="INR", server_default="INR"
    )
    delivery_enabled = db.Column(db.Boolean, nullable=False, default=True)
    pickup_enabled = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<BusinessSettings {self.business_name}>"
